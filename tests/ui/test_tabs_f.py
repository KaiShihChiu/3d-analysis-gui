"""W3-ui-tabs-f, section 1: what the owner reads, in words (counts, group keys, dropped columns, notes of
features the model does not use, the status bar's note, lines cut after a whole word)."""
import unittest

from tests.ui.helpers import background_root


class WordsTest(unittest.TestCase):
    def test_counts_of_one_are_singular(self):
        from semlab.ui.words import count
        self.assertEqual(count(1, "row"), "1 row")
        self.assertEqual(count(2, "row"), "2 rows")
        self.assertEqual(count(1250, "die"), "1,250 dies")
        self.assertEqual(count(1, "die"), "1 die")
        self.assertEqual(count(3, "csv"), "3 csv")
        self.assertEqual(count(2, "unseen wafer"), "2 unseen wafers")

    def test_group_keys_read_as_the_owner_reads_them(self):
        from semlab.ui.tabs.model_jobs import readable_keys
        self.assertEqual(readable_keys("worst held-out wafer (0.3973, LOT01|W02)"),
                         "worst held-out wafer (0.3973, LOT01 / W02)")
        self.assertNotIn("|", readable_keys("die LOT02|W01|3|-1 is far"))
        self.assertEqual(readable_keys("no key here"), "no key here")

    def test_many_dropped_columns_make_one_sentence(self):
        from semlab.ui.tabs.model_jobs import dropped_words
        cols = ["IMG_internal_%02d" % i for i in range(31)]
        dropped = dict((c, "missing 50 %") for c in cols)
        dropped["OVL_X"] = "constant"
        lines = dropped_words(dropped, {"name": "bse-sample", "columns": cols})
        self.assertEqual(lines[0], "Dropped: OVL_X (constant)")
        self.assertEqual(lines[1], "The 31 columns of image set bse-sample have no value for 50 % of the rows: "
                                   "left out (IMG_internal_00 ... IMG_internal_30)")
        self.assertEqual(len(lines), 2)

    def test_predict_notes_only_about_the_models_features(self):
        from semlab.ui.predict_jobs import model_notes
        notes = ["EDGE_RGH_L1, EDGE_LWR_L1 (G2, 2 features) are not measured at the TEM positions",
                 "OVL_X, OVL_Y have no value on 3 dies",
                 "GLR_FSW_L0 is outside its training range on LOT03|W02",
                 "12 rows of 3 sites refused"]
        out = model_notes(notes, ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_FSW_L1"],
                          ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_FSW_L1", "EDGE_RGH_L1", "EDGE_LWR_L1", "OVL_X", "OVL_Y"])
        self.assertEqual(out, ["GLR_FSW_L0 is outside its training range on LOT03 / W02", "12 rows of 3 sites refused"])

    def test_status_bar_note_says_how_many_and_where(self):
        from semlab.ui.app import collection_note_line
        long = "LOT01_W01, LOT01_W02, LOT02_W01: Column NOTE holds text (12 values): it is a column of the file"
        self.assertEqual(collection_note_line("All SEM csv", [long]), "All SEM csv: 1 note, click here to read it")
        self.assertEqual(collection_note_line("x", ["a", "b"]), "x: 2 notes, click here to read them")
        self.assertEqual(collection_note_line("x", ["short note"]), "x: short note")

    def test_the_few_dies_notes_say_what_was_read_and_that_nothing_changes(self):
        """W3-ui-few-dies: semlab.data's notes of a dies-with-TEM load, in the owner's words (the exact
        sentences of load_sem_collection, contracts 1.8)."""
        from semlab.ui.project import few_dies_words, is_few_dies_note
        kept = ("LOT01_W03, LOT02_W01: the location groups read otherwise on the dies with TEM alone, so every "
                "row of them is kept.")
        every = "The dies with TEM alone would read the position grid otherwise than the whole csv files: every row is read."
        other = "Feature X is left out: LOT02_W01 lacks it."
        self.assertTrue(is_few_dies_note(kept) and is_few_dies_note(every))
        self.assertFalse(is_few_dies_note(other))
        self.assertTrue(few_dies_words(kept).startswith("Training read every row of LOT01_W03, LOT02_W01, not only "
                                                        "the dies with TEM"))
        for w in (kept, every):
            self.assertIn("The tables are the same; only the reading took longer.", few_dies_words(w))
        self.assertIn("every row of every csv", few_dies_words(every))
        self.assertEqual(few_dies_words(other), other)


class WordCutTest(unittest.TestCase):
    def setUp(self):
        self.root = background_root("300x200")

    def tearDown(self):
        self.root.destroy()

    def test_a_line_is_cut_after_a_whole_word_with_more(self):
        from semlab.ui.widgets.tooltip import MORE, ellipsize_words
        import tkinter.font as tkfont
        f = tkfont.nametofont("TkDefaultFont")
        text = "The chosen alpha is the lowest of the grid (0.001, mean squared error 0.0412), so it needs no wider grid"
        width = f.measure(text) // 2
        cut = ellipsize_words(text, width)
        self.assertTrue(cut.endswith(MORE), cut)
        head = cut[:-len(MORE)]
        self.assertTrue(text.startswith(head), cut)
        self.assertEqual(text[len(head)], " ", cut)          # cut at a word's end, never inside one
        self.assertLessEqual(f.measure(cut), width)
        self.assertEqual(ellipsize_words("short", 500), "short")

    def test_baselines_line_is_short(self):
        import types
        import pandas as pd
        from semlab.ui.tabs.model_jobs import summary_lines
        res = types.SimpleNamespace(
            metrics={"r2": 0.9, "rmse": 0.8, "mae": 0.6}, ci=None, level="STR", scheme="LOWO", n_rows=100, cross=None,
            baselines=pd.DataFrame({"name": ["mean", "best_single:GLR_FSW_L0", "main_feature:GLR_FSW_L0"],
                                    "rmse": [4.01, 1.26, 1.26]}))
        _line, base, _cross = summary_lines(res)
        self.assertEqual(base, "GLR_FSW_L0 alone: RMSE 1.26;   no feature: RMSE 4.01")
        res.metrics["rmse"] = 1.3
        self.assertTrue(summary_lines(res)[1].endswith("   - the model does not beat GLR_FSW_L0 alone"))


if __name__ == "__main__":
    unittest.main()
