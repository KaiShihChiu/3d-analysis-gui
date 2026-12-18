"""predict_job refuses a model that uses image features at the positions (or the moves) the target's load does not offer
now (W8-ui-posfeat-rest; the `pos_gone` refusal of semlab/ui/predict_jobs.py): with the words the load gave, or the way
to get them back, and before any image set is looked for. No window and no workspace: the load and the model are
stand-ins, so only the refusal is under test."""
import unittest
from unittest import mock


class _Ctx(object):
    def progress(self, f=None, m=""):
        pass

    def check(self):
        pass

    def cancelled(self):
        return False


class _Model(object):
    level = "STR"

    def __init__(self, features):
        self.features = list(features)

    @classmethod
    def from_dict(cls, d):
        return cls(d["features"])


class _Base(object):
    """What prepare_table gives: a csv in the model's care area with `features` on offer."""

    def __init__(self, features, warnings=()):
        self.features = list(features)
        self.warnings = list(warnings)
        self.name = "LOT07_W01"
        self.area = "LE500"
        self.sources = []


class PosGoneTest(unittest.TestCase):
    def refusal(self, model_features, base):
        from semlab.ui import predict_jobs as pj
        info = {"model": {"features": model_features}, "carearea": "LE500", "tem_id": 1, "level": "STR"}
        with mock.patch("semlab.ml.FinalModel", _Model), \
                mock.patch("semlab.ui.project.prepare_table", lambda *a, **k: base):
            with self.assertRaises(pj.Refused) as cm:
                pj.predict_job(_Ctx(), object(), object(), object(), info, 5)
        return cm.exception

    def test_a_position_feature_the_load_lacks_is_refused_with_the_way_back(self):
        exc = self.refusal(["GLR_FSW_L0", "IMG_internal_core_mean"], _Base(["GLR_FSW_L0"]))
        self.assertIn("IMG_internal_core_mean", exc.text)
        self.assertIn("LOT07_W01", exc.text)
        self.assertIn("accept the placement and compute them again", exc.text)
        self.assertNotIn("GLR_FSW_L0", exc.text)         # the csv's own feature is on offer: not named

    def test_the_moves_are_refused_like_the_position_features(self):
        exc = self.refusal(["IMG_DX", "IMG_DY"], _Base([]))
        self.assertIn("IMG_DX", exc.text)
        self.assertIn("IMG_DY", exc.text)

    def test_the_loads_own_words_replace_the_way_back(self):
        why = "Image features at the positions of care area LE500 no longer hold: the ROI set changed."
        exc = self.refusal(["IMG_internal_core_mean"], _Base([], [why, "another note"]))
        self.assertIn(why, exc.text)
        self.assertNotIn("another note", exc.text)
        self.assertNotIn("compute them again", exc.text)

    def test_more_than_three_are_cut_with_dots(self):
        names = ["IMG_internal_core_mean", "IMG_internal_core_std", "IMG_internal_bg_mean", "IMG_topo1_bg_mean"]
        exc = self.refusal(names, _Base([]))
        self.assertIn("IMG_internal_core_mean, IMG_internal_core_std, IMG_internal_bg_mean, ...", exc.text)
        self.assertNotIn("IMG_topo1_bg_mean", exc.text)

    def test_the_refusal_names_no_csv_and_no_fix(self):
        exc = self.refusal(["IMG_internal_core_mean"], _Base([]))
        self.assertEqual((exc.csv, exc.fix), ("", ""))

    def test_features_the_load_offers_are_not_refused_here(self):
        """The refusal is for the missing ones only: with every position feature on offer the job goes on to the next
        step (here the stand-in has no rows, so it stops later, never with this text)."""
        from semlab.ui import predict_jobs as pj
        info = {"model": {"features": ["IMG_internal_core_mean"]}, "carearea": "LE500", "tem_id": 1, "level": "STR"}
        base = _Base(["IMG_internal_core_mean"])
        with mock.patch("semlab.ml.FinalModel", _Model), mock.patch("semlab.ui.project.prepare_table",
                                                                    lambda *a, **k: base):
            try:
                pj.predict_job(_Ctx(), object(), object(), object(), info, 5)
            except Exception as exc:  # noqa: BLE001 - later steps need a real table
                self.assertNotIn("image features at the positions", str(exc))


if __name__ == "__main__":
    unittest.main()
