"""W4-ui-budgets item 5: the columns of the Features tab's wafer maps ("All wafers"), no window."""
import unittest


class MapGridTest(unittest.TestCase):
    def grid(self, n, w, h, cw=188, ch=200):
        from semlab.ui.tabs.features import Tab
        return Tab.map_grid(n, w, h, cw, ch)

    def test_six_maps_at_1280x775_at_125_percent_take_three_columns(self):
        # the pane of the D15 log: four columns left each map 161 px wide ("Too small")
        self.assertEqual(self.grid(6, 660, 480), (3, 2, False))

    def test_the_largest_smaller_side_wins(self):
        self.assertEqual(self.grid(6, 1400, 430), (6, 1, False))     # wide and short: one row
        self.assertEqual(self.grid(6, 420, 1300), (1, 6, False))     # 420 x 216 beats 210 x 433
        self.assertEqual(self.grid(6, 460, 1300), (2, 3, False))     # 230 x 433 beats 460 x 216
        self.assertEqual(self.grid(1, 660, 480), (1, 1, False))

    def test_the_rows_scroll_when_no_column_count_fits(self):
        self.assertEqual(self.grid(25, 660, 480), (3, 9, True))
        self.assertEqual(self.grid(6, 150, 300), (1, 6, True))       # narrower than a cell: one column

    def test_no_maps(self):
        self.assertEqual(self.grid(0, 660, 480), (0, 0, False))


if __name__ == "__main__":
    unittest.main()
