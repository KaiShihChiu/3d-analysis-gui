import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (TemCsvError, TemMapping, Workspace, format_die_label, load_sem_csv, load_tem_csv,
                         parse_die_label, sniff_csv, sniff_tem_csv, tem_grid_to_long, tem_long_to_grid)
from semlab.data.schema import MINUS_DASHES

LONG_COLS = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM"]

# contracts 1.4, D-23: the characters are built with chr() so the source stays ASCII and every dash is named
MINUS = chr(0x2212)
EN_DASH = chr(0x2013)


def _fullwidth(text):
    """ASCII digits, signs, comma and brackets as their full-width forms (U+FF01..U+FF5E)."""
    return "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in text)


def _uminus(text):
    return text.replace("-", MINUS)


# every usual way of writing die (3, -1) that main measured (D-23), and the Unicode ones that lost the sign
DIE_FORMS = [
    ("(3, -1)", (3, -1)), ("(3,-1)", (3, -1)), ("( 3 , -1 )", (3, -1)), ("3,-1", (3, -1)), ("3, -1", (3, -1)),
    ("3 -1", (3, -1)), ("3;-1", (3, -1)), ("3/-1", (3, -1)), ("3_-1", (3, -1)), ("3|-1", (3, -1)),
    ("X3Y-1", (3, -1)), ("X3_Y-1", (3, -1)), ("x=3 y=-1", (3, -1)), (" x3 y-1 ", (3, -1)), ("[3, -1]", (3, -1)),
    ("{3,-1}", (3, -1)), ("(+3, -1)", (3, -1)), ("+3,-1", (3, -1)), ("(3.0, -1.0)", (3, -1)),
    ("die 3 -1", (3, -1)), ("D(3,-1)", (3, -1)), ("(3, -1) center", (3, -1)), ("3\t-1", (3, -1)),
    # a dash glued to the second number is its sign; a dash with a space after it is a separator
    ("3-1", (3, -1)), ("-3-1", (-3, -1)), ("3 - 1", (3, 1)), ("3- 1", (3, 1)),
    ("(-3, -2)", (-3, -2)), ("(12, 7)", (12, 7)), ("(0, 0)", (0, 0)),
    # Unicode: the sign must survive (before W3 these read as (3, 1))
    ("(3, " + MINUS + "1)", (3, -1)), ("(3, " + EN_DASH + "1)", (3, -1)),
    ("(" + MINUS + "3, " + MINUS + "1)", (-3, -1)), ("X3Y" + MINUS + "1", (3, -1)), ("3" + MINUS + "1", (3, -1)),
    ("3," + MINUS + "1", (3, -1)), ("x=3 y=" + EN_DASH + "1", (3, -1)),
    (_fullwidth("3,-1"), (3, -1)), (_fullwidth("(3, -1)"), (3, -1)), (_fullwidth("X3Y-1"), (3, -1)),
    (_fullwidth("3") + "," + MINUS + "1", (3, -1)), ("3" + chr(0xA0) + "-1", (3, -1)),
] + [("(3, %s1)" % chr(c), (3, -1)) for c in MINUS_DASHES] + [("%s3;%s1" % (chr(c), chr(c)), (-3, -1))
                                                               for c in MINUS_DASHES]


class DieLabelTest(unittest.TestCase):
    def test_every_form(self):
        for text, want in DIE_FORMS:
            self.assertEqual(parse_die_label(text), want, ascii(text))

    def test_one_number_or_none_is_none(self):
        for text in ("", None, float("nan"), "3", "-3", MINUS + "3", _fullwidth("7"), "D12", "die", "A,B", 7,
                     "3.5,2", "x=" + MINUS + "3"):
            self.assertIsNone(parse_die_label(text), ascii(text))

    def test_lone_decimal_in_the_die_column(self):
        # contracts 1.4 (W2d): kept with the Unicode minus too
        self.assertEqual(parse_die_label("2.5"), (2, 5))
        self.assertEqual(parse_die_label(MINUS + "2.5"), (-2, 5))

    def test_format_round_trip(self):
        self.assertEqual(format_die_label(3, -1), "(3, -1)")
        self.assertEqual(format_die_label(np.int64(-12), np.int64(0)), "(-12, 0)")
        for x in (-31, -3, -1, 0, 1, 2, 47):
            for y in (-20, -1, 0, 1, 9, 30):
                self.assertEqual(parse_die_label(format_die_label(x, y)), (x, y))

    def test_forms(self):
        for text in ("3,-2", "X3Y-2", "(3,-2)", "3_-2", "3 -2", " x3 y-2 ", "3;-2", "3.0,-2.0", "+3,-2"):
            self.assertEqual(parse_die_label(text), (3, -2), text)
        for text in ("", None, float("nan"), "D12", "die", 7, "3.5,2"):
            self.assertIsNone(parse_die_label(text), text)
        # contracts 1.4 (W2d): a lone decimal in the die column reads as the two integers around the point;
        # the sniffer never guesses such a column as the die column
        self.assertEqual(parse_die_label("2.5"), (2, 5))
        self.assertEqual(parse_die_label("31.2"), (31, 2))
        self.assertEqual(parse_die_label("-3.0"), (-3, 0))
        self.assertEqual(parse_die_label((3, -2)), (3, -2))


class TemCsvTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_tem_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return p

    def test_wide_die_one_column(self):
        p = self.write("t.csv", 'die,T1,T2,T3,T4,T5,T6\n"2,-1",31.2,31.9,32.4,31.1,30.8,32.0\n'
                                '"3,-1",30.7,31.5,,30.9,30.2,31.6\n')
        sn = sniff_tem_csv(p)
        m = sn.mapping
        self.assertEqual((m.layout, m.die, m.structures), ("wide", "die", ["T1", "T2", "T3", "T4", "T5", "T6"]))
        m.default_lot, m.default_wafer = "LOT01", "W03"
        long = load_tem_csv(p, m)
        self.assertEqual(list(long.columns), LONG_COLS)
        self.assertEqual(len(long), 11)  # one empty cell skipped
        self.assertFalse(long["TEM"].isna().any())
        self.assertEqual(set(long["LOTID"]), {"LOT01"})
        d = long.loc[(long["XINDEX"] == 3) & (long["YINDEX"] == -1)]
        self.assertEqual(d["ORD"].tolist(), [0, 1, 3, 4, 5])
        self.assertEqual(long.attrs["warnings"], [])

    def test_die_label_column_found_by_values(self):
        p = self.write("t.csv", "where,A,B\nX2Y-1,1.0,2.0\nX3Y-1,1.5,2.5\n")
        m = sniff_tem_csv(p).mapping
        self.assertEqual((m.die, m.structures), ("where", ["A", "B"]))

    def test_wide_two_columns_with_lot(self):
        p = self.write("t.csv", "LOTID,WAFERID,XINDEX,YINDEX,T1,T2,T3,T4\nLOT01,W03,2,-1,31.2,31.9,32.4,31.1\n"
                                "LOT01,W03,3,-1,-999,31.0,32.0,31.0\n")
        m = sniff_tem_csv(p).mapping
        self.assertEqual((m.die, m.xindex, m.yindex, m.lot, m.wafer), (None, "XINDEX", "YINDEX", "LOTID", "WAFERID"))
        self.assertEqual(m.structures, ["T1", "T2", "T3", "T4"])
        long = load_tem_csv(p, m)
        self.assertEqual(len(long), 7)  # -999 skipped
        self.assertEqual(long["XINDEX"].dtype, np.int64)

    def test_long(self):
        p = self.write("t.csv", 'lot,wafer,die,structure,value\nLOT01,W03,"2,-1",T10,1\nLOT01,W03,"2,-1",T2,2\n'
                                'LOT01,W03,"2,-1",T1,3\n')
        m = sniff_tem_csv(p).mapping
        self.assertEqual((m.layout, m.structure, m.value, m.lot, m.wafer), ("long", "structure", "value", "lot", "wafer"))
        long = load_tem_csv(p, m)
        self.assertEqual(long["STRUCTURE"].tolist(), ["T1", "T2", "T10"])  # natural order
        self.assertEqual(long["ORD"].tolist(), [0, 1, 2])
        self.assertEqual(long.attrs["structures"], ["T1", "T2", "T10"])

    def test_one_value_per_die(self):
        p = self.write("t.csv", 'die,TEM\n"2,-1",31.6\n"3,-1",30.9\n')
        m = sniff_tem_csv(p).mapping
        self.assertEqual((m.layout, m.structures), ("wide", ["TEM"]))
        long = load_tem_csv(p, m)
        self.assertEqual(long["ORD"].tolist(), [0, 0])

    def test_duplicate_die_mean_and_warning(self):
        p = self.write("t.csv", 'die,T1,T2\n"2,-1",1,2\n"2,-1",3,\n')
        long = load_tem_csv(p, sniff_tem_csv(p).mapping)
        self.assertEqual(long.loc[long["STRUCTURE"] == "T1", "TEM"].tolist(), [2.0])
        self.assertEqual(long.loc[long["STRUCTURE"] == "T2", "TEM"].tolist(), [2.0])
        self.assertTrue(long.attrs["warnings"])
        self.assertIn("(2, -1)", long.attrs["warnings"][0])  # format_die_label (D-23)

    def test_errors(self):
        p = self.write("t.csv", 'die,T1\n"2,-1",1\n')
        with self.assertRaises(TemCsvError):
            load_tem_csv(p, TemMapping(die="die", structures=["T9"]))
        with self.assertRaises(TemCsvError):
            load_tem_csv(p, TemMapping(die="nope", structures=["T1"]))
        q = self.write("q.csv", "die,T1\nabc,1\n")
        with self.assertRaises(TemCsvError):
            load_tem_csv(q, TemMapping(die="die", structures=["T1"]))
        r = self.write("r.csv", 'die,T1\n"2,-1",x\n')
        with self.assertRaises(TemCsvError):
            load_tem_csv(r, TemMapping(die="die", structures=["T1"]))
        with self.assertRaises(TemCsvError):
            load_tem_csv(os.path.join(self.dir, "none.csv"), TemMapping(die="die", structures=["T1"]))

    def test_no_die(self):
        p = self.write("t.csv", "name,qty,price\napple,3,1.2\n")
        sn = sniff_tem_csv(p)
        self.assertIsNone(sn.mapping)
        self.assertTrue(sn.reason)

    DIES = ((-3, -2), (0, 0), (2, -1), (1, 3), (-1, 4))
    STYLES = (
        ("paren_space", lambda x, y: "(%d, %d)" % (x, y)),
        ("paren", lambda x, y: "(%d,%d)" % (x, y)),
        ("xy", lambda x, y: "X%dY%d" % (x, y)),
        ("comma", lambda x, y: "%d,%d" % (x, y)),
        ("semicolon", lambda x, y: "%d;%d" % (x, y)),
        ("unicode_minus", lambda x, y: _uminus("(%d, %d)" % (x, y))),
        ("en_dash", lambda x, y: ("%d,%d" % (x, y)).replace("-", EN_DASH)),
        ("fullwidth", lambda x, y: _fullwidth("(%d,%d)" % (x, y))),
    )

    def _style_csv(self, name, style, header="loc", encoding="utf-8"):
        lines = ["LOTID,WAFERID,%s,T1,T2,T3" % header]
        for x, y in self.DIES:
            die = style(x, y)
            die = '"%s"' % die if "," in die else die
            lines.append("LOT01,W01,%s,%.1f,%.1f,22.5" % (die, 20 + x, 21 + y))
        p = os.path.join(self.dir, "tem_%s.csv" % name)
        with open(p, "w", encoding=encoding, newline="") as fh:
            fh.write("\n".join(lines) + "\n")
        return p

    def test_sniff_and_load_every_style(self):
        """Each style, by content (column 'loc') and by name (column 'die'): the right dies, signs kept."""
        want = set(self.DIES)
        for name, style in self.STYLES:
            for header in ("loc", "die"):
                for enc in ("utf-8", "utf-8-sig"):
                    p = self._style_csv("%s_%s" % (name, header), style, header, enc)
                    sn = sniff_tem_csv(p)
                    self.assertIsNotNone(sn.mapping, "%s %s: %s" % (name, header, sn.reason))
                    self.assertEqual((sn.mapping.die, sn.mapping.structures), (header, ["T1", "T2", "T3"]), name)
                    self.assertEqual(sniff_csv(p).kind, "tem_csv", name)
                    long = load_tem_csv(p, sn.mapping)
                    self.assertEqual(set(zip(long["XINDEX"], long["YINDEX"])), want, name)
                    self.assertEqual(long.attrs["warnings"], [], name)
                    d = long.loc[(long["XINDEX"] == -3) & (long["STRUCTURE"] == "T1")]
                    self.assertEqual(d["TEM"].tolist(), [17.0], name)  # the values stay with their die

    def test_two_die_columns_as_text_with_unicode_minus(self):
        p = self.write("t.csv", "XINDEX,YINDEX,T1\n2,%s1,1.5\n%s3,%s2,%s0.5\n" % (MINUS, MINUS, EN_DASH, MINUS))
        m = sniff_tem_csv(p).mapping
        self.assertEqual((m.xindex, m.yindex, m.structures), ("XINDEX", "YINDEX", ["T1"]))
        long = load_tem_csv(p, m)
        self.assertEqual(sorted(zip(long["XINDEX"], long["YINDEX"], long["TEM"])), [(-3, -2, -0.5), (2, -1, 1.5)])
        self.assertEqual(long.attrs["warnings"], [])

    def test_unicode_minus_decimals_are_not_the_die_column(self):
        # a price column written with U+2212 is numbers, not die labels (contracts 1.4, E-27)
        p = self.write("t.csv", "price,T1\n%s2.50,1.0\n%s3.10,2.0\n" % (MINUS, MINUS))
        self.assertIsNone(sniff_tem_csv(p).mapping)

    def test_dash_between_numbers_is_named_in_the_reason(self):
        p = self.write("a.csv", "die,T1\n3-1,1.0\n4-2,2.0\n")
        sn = sniff_tem_csv(p)
        self.assertIn("'3-1' is read as (3, -1)", sn.reason)
        self.assertEqual(sorted(zip(load_tem_csv(p, sn.mapping)["XINDEX"], load_tem_csv(p, sn.mapping)["YINDEX"])),
                         [(3, -1), (4, -2)])
        q = self.write("b.csv", "die,T1\n3 - 1,1.0\n4 - 2,2.0\n")
        self.assertIn("'3 - 1' is read as (3, 1)", sniff_tem_csv(q).reason)
        r = self.write("c.csv", 'die,T1\n"(3, -1)",1.0\n"(4, -2)",2.0\n')
        self.assertNotIn("dash", sniff_tem_csv(r).reason)

    def test_editor_and_workspace_text_with_unicode_minus(self):
        grid = pd.DataFrame({"LOTID": ["L", "L"], "WAFERID": ["W", "W"], "XINDEX": ["2", MINUS + "3"],
                             "YINDEX": [EN_DASH + "1", "0"], "T1": [MINUS + "1.5", "2.0"]}, dtype=object)
        long = tem_grid_to_long(grid, ["T1"])
        self.assertEqual(sorted(zip(long["XINDEX"], long["YINDEX"], long["TEM"])), [(-3, 0, 2.0), (2, -1, -1.5)])
        ws = Workspace(os.path.join(self.dir, "ws"))
        try:
            vals = pd.DataFrame({"LOTID": ["L"], "WAFERID": ["W"], "XINDEX": [MINUS + "3"],
                                 "YINDEX": [_fullwidth("-2")], "STRUCTURE": ["T1"], "TEM": [MINUS + "0.5"]})
            tid = ws.create_tem_dataset("manual", vals, ["T1"])
            got = ws.tem_values(tid)
            self.assertEqual(list(zip(got["XINDEX"], got["YINDEX"], got["TEM"])), [(-3, -2, -0.5)])
        finally:
            ws.close()

    def test_sem_index_text_with_unicode_minus(self):
        """SEM XINDEX / YINDEX as text with U+2212: read with the sign (before W3 the rows were dropped)."""
        p = self.write("s.csv", "LOTID,WAFERID,XINDEX,YINDEX,WAFERXREL,WAFERYREL,F1\n"
                                "L,W,%s3,2,1.0,2.0,0.5\nL,W,4,%s1,1.5,2.5,%s0.25\nL,W,1,1,0.5,0.5,1.0\n"
                                % (MINUS, MINUS, MINUS))
        self.assertEqual(sniff_csv(p).kind, "sem_csv")
        t = load_sem_csv(p)
        self.assertEqual(t.n_dropped_rows, 0)
        self.assertEqual(list(zip(t.df["XINDEX"], t.df["YINDEX"])), [(-3, 2), (4, -1), (1, 1)])
        self.assertEqual(t.df["F1"].tolist(), [0.5, -0.25, 1.0])

    def test_mapping_json(self):
        m = TemMapping(die="d", structures=["T1", "T2"], default_lot="L")
        self.assertEqual(TemMapping.from_json(m.to_json()), m)


class GridTest(unittest.TestCase):
    def test_round_trip(self):
        long = pd.DataFrame({"LOTID": ["L"] * 5, "WAFERID": ["W"] * 5, "XINDEX": [0, 0, 0, 1, 1],
                             "YINDEX": [0, 0, 0, 2, 2], "STRUCTURE": ["T1", "T2", "T3", "T1", "T3"],
                             "ORD": [0, 1, 2, 0, 2], "TEM": [1.0, 2.0, 3.0, 4.0, 5.0]})
        grid = tem_long_to_grid(long, ["T1", "T2", "T3"])
        self.assertEqual(list(grid.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "T1", "T2", "T3"])
        self.assertTrue(np.isnan(grid.loc[1, "T2"]))
        back = tem_grid_to_long(grid, ["T1", "T2", "T3"])
        pd.testing.assert_frame_equal(back[LONG_COLS].reset_index(drop=True), long[LONG_COLS],
                                      check_dtype=False)

    def test_empty(self):
        e = tem_long_to_grid(pd.DataFrame(columns=LONG_COLS), ["A", "B"])
        self.assertEqual(list(e.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "A", "B"])
        self.assertEqual(len(tem_grid_to_long(e, ["A", "B"])), 0)
        self.assertEqual(list(tem_grid_to_long(e, ["A", "B"]).columns), LONG_COLS)


if __name__ == "__main__":
    unittest.main()
