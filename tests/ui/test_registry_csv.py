"""W15-ui-findings part D: the image folder's csv in the Registry (its details and its rows) and in the Folders pane.

One job and one list of choices (`folderpane.csv_choices` / `link_folders`); both places show the same thing after a
change in either (the bus event "images"). On the `fsw` fixture. Own workspace. Windows are App(test_mode=True).
"""
import sys
import unittest

from tests.ui.test_placing_lines import LinesApp


def say(text):
    sys.stderr.write("[regcsv] %s\n" % text)


class RegistryCsvTest(LinesApp):
    def image_rows(self, reg, folder=None):
        return [r for r in reg.table.rows if r[0] == "Image" and (folder is None or r[4] == folder)]

    def linked(self, folder):
        f = self.app.ws.image_folders()
        row = f.loc[f["folder"] == folder].iloc[0]
        did = row.iloc[5]
        return None if did is None or did != did else int(did)

    def open_registry_on_image(self):
        reg = self.app.tab("registry")
        self.app.select_tab("registry")
        reg.reload()
        self.idle()
        rows = self.image_rows(reg)
        self.assertTrue(rows, "no image rows listed")
        reg.act_select_file(rows[0][1])
        self.idle()
        st = reg.test_state()
        self.assertEqual(st["details"], "image", st.get("details"))
        return reg

    def test_1_the_details_show_and_set_the_csv_and_the_rows_say_it(self):
        feat = self.app.tab("imgfeat")
        reg = self.open_registry_on_image()
        st = reg.test_state()["image_folder_csv"]
        folder = reg.test_state()["image_folder"]["folder"]
        want = self.linked(folder)
        say("details csv box: %s; choices %s" % (st["shown"], st["choices"]))
        self.assertIn("none", st["choices"])
        self.assertIsNotNone(want, "the fixture's folder is linked by its path")
        self.assertTrue(st["shown"].endswith("(guess from the path)") or st["shown"] in st["choices"], st)
        self.assertTrue(all(r[2].startswith("->") for r in self.image_rows(reg)), self.image_rows(reg)[:2])
        # none, in the details
        self.assertTrue(reg.act_set_folder_csv("none"))
        self.idle()
        self.assertIsNone(self.linked(folder))
        self.assertEqual(reg.test_state()["image_folder_csv"]["shown"], "none")
        self.assertTrue(all(r[2] == "-> no csv" for r in self.image_rows(reg, folder)), self.image_rows(reg)[:2])
        # the Folders pane says the same
        feat.test_action("select_folders", folders=[folder])
        self.idle()
        self.assertEqual(feat.folders.csv_var.get(), "none")
        # a csv, in the details: the pane follows
        name = [c for c in reg.test_state()["image_folder_csv"]["choices"] if c != "none"][0]
        self.assertTrue(reg.act_set_folder_csv(name))
        self.idle()
        self.assertIsNotNone(self.linked(folder))
        self.assertEqual(reg.test_state()["image_folder_csv"]["shown"], name)
        self.assertEqual(feat.folders.csv_var.get(), name)
        self.assertTrue(all(r[2] == "-> " + name for r in self.image_rows(reg, folder)), self.image_rows(reg)[:2])
        self.assertEqual(self.app.errors, [])

    def test_2_a_change_in_the_folders_pane_shows_in_the_registry(self):
        feat = self.app.tab("imgfeat")
        reg = self.open_registry_on_image()
        folder = reg.test_state()["image_folder"]["folder"]
        feat.test_action("select_folders", folders=[folder])
        self.idle()
        self.assertTrue(feat.act_set_csv("none"))
        self.idle()
        self.assertIsNone(self.linked(folder))
        self.assertEqual(reg.test_state()["image_folder_csv"]["shown"], "none")
        self.assertTrue(all(r[2] == "-> no csv" for r in self.image_rows(reg, folder)))
        name = [c for c in feat.folders.csv_cb.cget("values") if c != "none"][0]
        self.assertTrue(feat.act_set_csv(name))
        self.idle()
        self.assertEqual(reg.test_state()["image_folder_csv"]["shown"], name)
        self.assertTrue(all(r[2] == "-> " + name for r in self.image_rows(reg, folder)))
        # the same choices in both places
        self.assertEqual(list(feat.folders.csv_cb.cget("values")), reg.test_state()["image_folder_csv"]["choices"])
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
