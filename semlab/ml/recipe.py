"""A model remembers how its image features were made, and a prediction checks it (decision D-58, requirement R3 and the
owner's "Question 4"; plan item W11-ml-recipe, inbox E-578).

The store (`semlab.data`) gives every kept feature table a fingerprint (the settings that decide what an `IMG_` feature
means: the ROI set, the point, the norm, the refining arguments ...) and its digest, named by a recipe or not. This module
holds the model's side, as plain functions over what the caller hands in (semlab.ml does not import semlab.data):

- **Training** (`image_recipe_record`): a model trained with any `IMG_` feature keeps, per care area, the digest, the
  fingerprint text and the recipe's name (or ""). The caller hands in `Workspace.fingerprint_agreement(...)`'s answer for
  the csv trained on; when they do not all carry one digest the training is refused for the image features and the words name
  the csv that differ. The record lives on `FinalModel.image_recipes` (so on the experiment's model_json and the registry's
  copy). A model trained before this wave has none, and says so (`record_words`, `check_prediction`).
- **Prediction** (`check_prediction`): given the model and, per csv, `Workspace.features_ready(...)`'s answer, decide per csv:
  predict, or refuse with words naming the csv, the feature and what differs. A csv is predicted whole or not at all. A
  model without a digest predicts with a warning; the report (`predict_report(..., image_check=check)`) carries it, names the
  recipe and digest beside the model and lists the dies the gate left out.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .errors import MlError

IMAGE_PREFIX = "IMG_"


def image_features_of(features: Sequence[str]) -> List[str]:
    """The names among `features` that are image features (`IMG_...`), in order."""
    return [str(f) for f in features if str(f).upper().startswith(IMAGE_PREFIX)]


def _get(obj, name, default=None):
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _record_of(model) -> Dict[str, Dict[str, str]]:
    """The `image_recipes` of a FinalModel, of its dict (ModelVersion.model) or of a record itself, as {carearea: {digest,
    fingerprint, recipe}} ({} when the model has none)."""
    rec = _get(model, "image_recipes", None)
    if rec is None and isinstance(model, Mapping) and "features" not in model:
        rec = model
    out = {}
    for ca, v in dict(rec or {}).items():
        out[str(ca)] = {"digest": str(_get(v, "digest", "") or ""), "fingerprint": str(_get(v, "fingerprint", "") or ""),
                        "recipe": str(_get(v, "recipe", "") or "")}
        mode = _mode_text(_get(v, PIXEL_MODE, ""))
        if mode:                                   # absent on records kept before the bit depth was recorded
            out[str(ca)][PIXEL_MODE] = mode
    return out


PIXEL_MODE = "pixel_mode"      # the field builder-data writes (a text: the images' pixel mode, e.g. "L" 8-bit, "I;16" 16-bit)


def _mode_text(v) -> str:
    """A pixel mode as comparable text ('' when unknown): stripped and lower-cased; None, '' and 'unknown' are unknown."""
    s = str(v if v is not None else "").strip().lower()
    return "" if s in ("", "none", "unknown", "?") else s


@dataclass(frozen=True)
class TrainedUnder:
    """What the caller says of one care area's image features at training: `carearea`, `agreement`
    (`Workspace.fingerprint_agreement(dataset_ids, carearea, features)`'s answer: `ok`, `digest`, `words`), `fingerprint`
    (the digest's canonical text: `semlab.data.fingerprint_text(...)` of `Workspace.fingerprint_now(...).fingerprint`),
    `recipe` (the recipe's name when the digest is one's, else "")."""
    carearea: str
    agreement: Any
    fingerprint: str
    recipe: str = ""
    pixel_mode: str = ""


def image_recipe_record(features: Sequence[str], trained: Sequence[TrainedUnder]) -> Dict[str, Dict[str, str]]:
    """The record a model keeps (`FinalModel.image_recipes`): {carearea: {'digest', 'fingerprint', 'recipe'}} for the image
    features among `features`; {} when there is none. MlError (the words name the csv that differ) when the csv trained on do
    not all carry one digest in some care area, or when there is no answer for a care area the model trains on."""
    img = image_features_of(features)
    if not img:
        return {}
    if not trained:
        raise MlError("The model trains on image features (%s) and nothing says under which settings they were made: "
                      "ask the store for the fingerprints of the csv trained on." % ", ".join(img[:4]))
    out: Dict[str, Dict[str, str]] = {}
    for t in trained:
        ag = t.agreement
        if not bool(_get(ag, "ok", False)):
            raise MlError("Training with the image features (%s%s) of care area %s is refused: %s Make them again under "
                          "one recipe on every csv trained on, or leave the image features out." % (
                              ", ".join(img[:3]), " ..." if len(img) > 3 else "", t.carearea or "(none)",
                              str(_get(ag, "words", "") or "the csv do not carry one digest.")))
        digest = str(_get(ag, "digest", "") or "")
        if not digest:
            raise MlError("Training with image features of care area %s is refused: the csv agree but name no digest."
                          % (t.carearea or "(none)"))
        out[str(t.carearea)] = {"digest": digest, "fingerprint": str(t.fingerprint or ""), "recipe": str(t.recipe or "")}
        mode = _mode_text(t.pixel_mode)
        if mode:
            out[str(t.carearea)][PIXEL_MODE] = mode
    return out


def record_uses(record: Any) -> List[Tuple[str, str]]:
    """[(digest, carearea)] of a record, what `Workspace.register_digest_use(digest, used_by, carearea)` is called with
    after the model is registered (and `unregister_digest_use` when it is deleted)."""
    return [(v["digest"], ca) for ca, v in sorted(_record_of(record).items()) if v["digest"]]


def _named(ca: str, v: Mapping) -> str:
    return "%s (digest %s)" % (('recipe "%s"' % v["recipe"]) if v.get("recipe") else "no named recipe", v["digest"]) \
        + (" in care area %s" % ca if ca else "")


def record_words(model: Any) -> str:
    """One sentence for the model's record: which recipe and digest its image features were made under, or that it has no
    image features, or that it was trained before digests existed and its settings cannot be checked."""
    feats = list(_get(model, "features", None) or [])
    img = image_features_of(feats)
    if not img:
        return "The model uses no image features."
    rec = _record_of(model)
    if not rec:
        return ("The model uses image features (%s) but was trained before their settings were kept: it carries no digest, "
                "so whether a csv's features were made like its own cannot be checked." % ", ".join(img[:3]))
    return "Image features made under " + "; ".join(_named(ca, v) for ca, v in sorted(rec.items())) + "."


# --------------------------------------------------------------------------------------------------- prediction

@dataclass
class PredictionCheck:
    """`check_prediction`'s answer. `needs_image` (the model uses `IMG_` features), `ok` (every csv is predicted), `predict`
    (the csv to predict, whole), `refused` ({csv: words naming the csv, the feature and what differs}: not predicted at
    all), `warnings` (to carry into the report: the model has no digest ...), `named` (the recipe and digest beside the
    model, in words), `recipe`, `digest` (of the model's only care area, else ''), `left_out` ({csv: {site: reason}}: the
    dies the per-site gate left without image features; their rows are not predicted, see `rows_to_predict`),
    `left_out_words`, `words` (all of it, one sentence each)."""
    needs_image: bool
    ok: bool
    predict: List[str]
    refused: Dict[str, str]
    warnings: List[str]
    named: str
    recipe: str = ""
    digest: str = ""
    left_out: Dict[str, Dict[int, str]] = field(default_factory=dict)
    left_out_words: List[str] = field(default_factory=list)
    words: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Plain data for the report's `image` key."""
        return {"needs_image": bool(self.needs_image), "ok": bool(self.ok), "predict": list(self.predict),
                "refused": dict(self.refused), "named": str(self.named), "recipe": str(self.recipe),
                "digest": str(self.digest), "left_out": {k: {int(s): w for s, w in v.items()}
                                                         for k, v in self.left_out.items()},
                "left_out_words": list(self.left_out_words)}


def check_prediction(model: Any, checks: Mapping[str, Any], die_of_site: Optional[Mapping[str, Mapping[int, str]]] = None
                     ) -> PredictionCheck:
    """Decide, per csv, whether the model may be predicted on it. `model`: a `FinalModel` (or its dict:
    `ModelVersion.model`); `checks`: {csv name: `Workspace.features_ready(dataset_id, carearea, image_features, digest,
    fingerprint)`'s answer} for every csv the user asked for (a csv with no answer is refused: nothing was checked), the
    digest being the model's record for the csv's care area. `die_of_site`: {csv: {site: 'die (x, y)'}}, only for the
    words. Pure: it reads only these arguments.

    - a model with no image feature: every csv is predicted, nothing to check;
    - a csv whose answer is not ok is refused whole: `refused[csv]` says which csv, which features (the model's image
      features) and the answer's words (what differs: no features at all / other settings, the differences named / stale
      and why / kept before fingerprints existed);
    - a model that carries no digest (trained before this wave) predicts, with a warning that its settings cannot be
      checked; the csv's own answer is then 'unchecked' (ok); an answer that checks a model that has no record is taken
      as it is;
    - a model that has a digest but a csv whose answer is 'unchecked' (the caller left the digest out) is refused: that
      check proves nothing."""
    feats = list(_get(model, "features", None) or [])
    img = image_features_of(feats)
    names = list(checks.keys())
    if not img:
        return PredictionCheck(False, True, names, {}, [], "The model uses no image features.", words=[
            "The model uses no image features: nothing to check."])
    rec = _record_of(model)
    named = record_words(model)
    recipe = digest = ""
    if len(rec) == 1:
        (_ca, v), = rec.items()
        recipe, digest = v["recipe"], v["digest"]
    warnings: List[str] = []
    words: List[str] = [named]
    if not rec:
        warnings.append(named + " Its predictions on image features are used as they stand.")
    model_modes = {v[PIXEL_MODE] for v in rec.values() if v.get(PIXEL_MODE)}
    unknown: List[str] = []
    predict, refused = [], {}
    left_out: Dict[str, Dict[int, str]] = {}
    left_words: List[str] = []
    for csv in names:
        c = checks[csv]
        ok = bool(_get(c, "ok", False))
        kind = str(_get(c, "kind", "") or "")
        if ok and rec and kind == "unchecked":
            ok = False
            msg = ("the model has a digest but the csv's image features were not checked against it (no digest was passed "
                   "to the check)")
        else:
            msg = str(_get(c, "words", "") or ("the csv's image features are not ready (%s)" % (kind or "no answer")))
        if ok and rec:
            csv_mode = _mode_text(_get(c, PIXEL_MODE, ""))
            if model_modes and csv_mode and csv_mode not in model_modes:
                ok = False
                msg = ("the model was trained on images of pixel mode %s and this csv's images are of pixel mode %s: a model "
                       "does not predict images of another bit depth, make the model again on these images"
                       % (" / ".join(sorted(model_modes)), csv_mode))
            elif not (model_modes and csv_mode):
                unknown.append(csv)
        if ok:
            predict.append(csv)
            lo = dict(_get(c, "left_out", {}) or {})
            if lo:
                left_out[csv] = {int(s): str(w) for s, w in lo.items()}
                dies = (die_of_site or {}).get(csv, {})
                left_words.append("Csv %s: %d die%s left out by the per-site gate, with no image features and not predicted "
                                  "(%s)." % (csv, len(lo), "" if len(lo) == 1 else "s", "; ".join(
                                      "%s: %s" % (dies.get(int(s), "site %d" % int(s)), w)
                                      for s, w in sorted(lo.items())[:6]) + (" ..." if len(lo) > 6 else "")))
        else:
            what = _get(c, "missing", None) or img
            refused[csv] = "Csv %s is not predicted: the model needs the image feature%s %s%s. %s" % (
                csv, "" if len(what) == 1 else "s", ", ".join(str(f) for f in what[:4]), " ..." if len(what) > 4 else "",
                msg if msg.endswith(".") else msg + ".")
    unknown = [c for c in unknown if c in predict]
    if unknown:
        warnings.append("Bit depth unknown: %s not record the pixel mode of its images, so whether csv %s has images of the bit "
                        "depth the model was trained on cannot be checked (an 8-bit model on 16-bit images predicts nonsense)."
                        % ("the model's record does" if not model_modes else "the csv's answer does",
                           ", ".join(unknown[:4]) + (" ..." if len(unknown) > 4 else "")))
    words.extend(refused[c] for c in refused)
    words.extend(left_words)
    if len(refused):
        words.append("%d of %d csv %s predicted whole, %d refused whole: nothing is predicted from a mix." % (
            len(predict), len(names), "are" if len(predict) != 1 else "is", len(refused)))
    return PredictionCheck(True, not refused, predict, refused, warnings, named, recipe, digest, left_out, left_words, words)


def rows_to_predict(check: PredictionCheck, csv_names, sites) -> np.ndarray:
    """A boolean per row: True for a row of a csv the check predicts and of a site the gate did not leave out. `csv_names`
    and `sites` are the rows' csv name and SITE (arrays of the model table's rows, same length). A model with no image
    feature predicts every row whose csv is in `predict`."""
    csv = np.asarray(csv_names, dtype=object).astype(str)
    st = np.asarray(sites)
    keep = np.isin(csv, np.asarray(check.predict, dtype=object).astype(str))
    for name, lo in check.left_out.items():
        if lo:
            keep &= ~((csv == str(name)) & np.isin(st, np.asarray([int(s) for s in lo], dtype=st.dtype
                                                                   if st.dtype.kind in "iu" else np.int64)))
    return keep
