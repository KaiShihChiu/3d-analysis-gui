"""The fingerprint of image features and the image recipe (decision D-58, plan item W11-data-recipe; brief
docs/briefs/W11-image-recipe.md).

Everything that decides what a kept image feature MEANS, for one csv and care area, is one plain dict, the
FINGERPRINT, read from what the workspace already keeps (`Workspace.fingerprint_now`). It has a canonical text and a
digest of it, so two csv made by hand with the same settings give the same digest, whoever made them and whether or not
a recipe was named. A RECIPE is a fingerprint kept under a name, per care area, never edited in place.

The fingerprint (version 1) is {"version", "carearea", "structure", "channel", "placing", "refine", "features"}:

- structure: 'lines' | 'grid' (the kind of the refined points read) | 'placed' (the features read the placed points);
  channel: the channel the points were refined on ('' for 'placed');
- placing: roi_x, roi_y ((left, top, right, bottom) in pixels or None: the whole image) and image_size (the size they
  were drawn on) of the kind lines (None for the others), polarity_x, polarity_y (None when the refinement did not say),
  check (the check feature of the csv's accepted proof), pixel_nm (nanometres per pixel in use: the unit over the
  scale, three significant digits; the typed or automatic way it was found is not kept, only its result);
- refine: point ('peak' | 'centre', the point in use of the kind lines), strip_half, min_match, min_amp (least height),
  centre_level, smooth_px, x_pitch (the pitch TYPED, px; None: found, which is a result and not a setting), args (the
  refinement's own arguments when it kept them: the kind grid's polarity, window, rounds, min_match; the kind lines'
  window, rounds, centre_by, without the fields above; a set kept before W11 has none: {}). `n_under_match` and
  `n_under_height` (counts the job found) are results and are not in it;
- features: channels, norm, reference, refined_only, patch_nm and rois ({name: [x0, y0, x1, y1] nm}, the ROI set's
  boxes), pairs (the differences and ratios);
- pixel_mode (W12-data-depth, E-606; present only when known): '8-bit' | '16-bit' | ..., the pixel mode of the image
  files of the channels read (the features' channels and the refined one), as the files give it; all of one mode (a csv
  whose sites or channels differ is refused); the derived channel sumExternal carries the mode of its four sources. Image feature values are in the files' own gray units
  (0..255 against 0..65535), so a table made on one depth does not mean the same on the other.

BIT DEPTH UNKNOWN: a fingerprint kept before W12 (a table, a recipe, a model's copy) has no `pixel_mode` key. It is read as
"bit depth unknown" and agrees with either depth (`fingerprints_agree`: the depth is left out of both when one side lacks
it); its digest is the one it always had, because the key is left out of the text when not known, so nothing kept
before disagrees silently and no schema or version changes. Where both sides know the depth, a difference is a
difference: `differences` says "the images are 8-bit in the recipe and 16-bit on the csv", the recipe does not fit.

NOT in it, each csv's own: the placement's offset, direction and flip, a site's own offset, the proof, image files,
dates. Numbers are rounded to 9 significant digits and whole numbers are ints, so 0.5 and 0.50 (and 5 and 5.0) are one;
keys are sorted; NaN is None."""
import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .rois import SAY_KEYS

FINGERPRINT_VERSION = 1
DIGEST_LENGTH = 16
PIXEL_MODE = "pixel_mode"     # the fingerprint's key (and the field of the model's record, FeatureCheck, FingerprintNow)
SIG_DIGITS = 9
RECIPE_COLUMNS = ["name", "carearea", "digest", "made_from", "made_at", "made_by", "structure", "channels", "norm",
                  "n_rois", "n_tables", "n_uses"]
GATE_COLUMNS = ["site", "verdict", "reason", "score", "chance", "n", "lines_found", "lines_asked", "decided_by",
                "set_at", "stale"]
VERDICTS = ("passed", "skipped")
DECIDED_BY = ("gate", "user")
REFINE_FIELDS = (("point", "the point in use"), ("strip_half", "the strip half width"), ("min_match", "the least match"),
                 ("min_amp", "the least height"), ("centre_level", "the centre level"),
                 ("smooth_px", "the smoothing"), ("x_pitch", "the x pitch"))
_UNITS = {"strip_half": "px", "smooth_px": "px", "x_pitch": "px"}
_POINT_WORDS = {"peak": "the peak top", "centre": "the geometric centre"}
_NO_FINGERPRINT = ("they were kept before fingerprints existed: the settings they were made under are not known "
                   "(compute them again)")


def _number(v):
    """A number as the fingerprint keeps it: 9 significant digits, whole numbers as ints, NaN / inf as None."""
    if isinstance(v, bool):
        return v
    f = float(v)
    if not math.isfinite(f):
        return None
    r = float("%.*g" % (SIG_DIGITS, f))
    if r == 0:
        return 0
    if r == round(r) and abs(r) < 1e15:
        return int(r)
    return r


def canonical_value(v):
    """`v` as plain JSON-able data in the canonical form (see the module's text)."""
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, Mapping):
        return {str(k): canonical_value(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (list, tuple)):
        return [canonical_value(x) for x in v]
    if hasattr(v, "tolist"):
        return canonical_value(v.tolist())
    if isinstance(v, (int, float)) or type(v).__name__.startswith(("int", "float", "uint")):
        return _number(v)
    return str(v)


def canonical(fp: Optional[Mapping]) -> str:
    """The fingerprint's canonical text ('' for none): sorted keys, no blanks, numbers as `canonical_value`."""
    if not fp:
        return ""
    return json.dumps(canonical_value(fp), sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint_digest(fp: Optional[Mapping]) -> str:
    """The digest of a fingerprint: sha1 of its canonical text, 16 hex digits; '' for none."""
    text = canonical(fp)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:DIGEST_LENGTH] if text else ""


def build_fingerprint(carearea: str, structure: str, channel: str, placing: Mapping, refine: Mapping,
                      features: Mapping, pixel_mode: Optional[str] = None) -> Dict[str, Any]:
    """The fingerprint from its parts, in the canonical form (what is stored and hashed). `pixel_mode` ('16-bit'):
    left out of the fingerprint when empty or None (bit depth unknown: the digest is the one before W12)."""
    fp = {"version": FINGERPRINT_VERSION, "carearea": carearea, "structure": structure, "channel": channel,
          "placing": dict(placing), "refine": dict(refine), "features": dict(features)}
    if pixel_mode:
        fp[PIXEL_MODE] = str(pixel_mode)
    return canonical_value(fp)


def depth_word(mode: Optional[str]) -> str:
    """A Pillow pixel mode as the words of a bit depth: 'L' / 'P' '8-bit', 'I;16...' '16-bit', '1' '1-bit', 'I' '32-bit'
    (a 32-bit integer), 'F' '32-bit float'; colour and other modes as the mode itself."""
    m = str(mode or "")
    if m in ("L", "P", "LA", "La", "PA"):
        return "8-bit"
    if m.startswith("I;16"):
        return "16-bit"
    return {"1": "1-bit", "I": "32-bit", "F": "32-bit float"}.get(m, m or "unknown")


def fingerprint_depth(fp: Optional[Mapping]) -> str:
    """The pixel mode a fingerprint keeps ('8-bit' | '16-bit' | ...; '' for bit depth unknown)."""
    return str((fp or {}).get(PIXEL_MODE) or "")


def strip_depth(fp: Optional[Mapping]) -> Dict[str, Any]:
    """The fingerprint without its depth: what a fingerprint kept before W12 is (its digest is the old one)."""
    return {k: v for k, v in (fp or {}).items() if k != PIXEL_MODE}


def fingerprints_agree(a: Optional[Mapping], b: Optional[Mapping]) -> bool:
    """Whether two fingerprints are the same settings: equal canonical text, with the depth left out of both when one
    of them has none (bit depth unknown agrees with either). Two empty ones agree; one empty and one not do not."""
    a, b = a or {}, b or {}
    if bool(a) != bool(b):
        return False
    if fingerprint_depth(a) and fingerprint_depth(b):
        return canonical(a) == canonical(b)
    return canonical(strip_depth(a)) == canonical(strip_depth(b))


def depth_unknown_on(a: Optional[Mapping], b: Optional[Mapping]) -> bool:
    """One of two fingerprints (not empty) knows the bit depth and the other does not."""
    return bool(a) and bool(b) and bool(fingerprint_depth(a)) != bool(fingerprint_depth(b))


def depth_clash_words(name_a: str, depth_a: str, name_b: str, depth_b: str) -> str:
    """The sentence for two image files of one csv that are not of one pixel mode (the wording of `mean_of_images`)."""
    return "%s (%s) and %s (%s) differ: the images of one csv are all of one pixel mode, or no feature of them says " \
           "anything" % (name_a, depth_a, name_b, depth_b)


def from_text(text: str) -> Dict[str, Any]:
    """The fingerprint kept as text ({} for none)."""
    return json.loads(text) if text else {}


# ------------------------------------------------------------------------------------------- the words

def _t(v) -> str:
    if v is None:
        return "automatic"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float)):
        return "%g" % v
    return str(v)


def _roi_text(r) -> str:
    return "the whole image" if r is None else "(%s)" % ", ".join("%g" % v for v in r)


def _box_size(b) -> str:
    return "%g x %g" % (b[2] - b[0], b[3] - b[1])


def _box_at(b) -> str:
    return "x %g to %g, y %g to %g" % (b[0], b[2], b[1], b[3])


def _both(what: str, a: str, b: str, there: str, here: str) -> str:
    return "%s is %s %s and %s %s" % (what, a, there, b, here)


def differences(then: Optional[Mapping], now: Optional[Mapping], there: str = "there", here: str = "here"
                ) -> List[str]:
    """What differs between two fingerprints, field by field, in words: "the ROI 'strip' is 9 x 1 nm there and 15 x 3
    nm here", "the point in use is the peak top there and the geometric centre here". `then` / `now`: fingerprints
    (a mapping; an empty one or None is "none kept"). Equal fingerprints: []."""
    then, now = then or {}, now or {}
    if not then and not now:
        return []
    if not then:
        return ["the features %s were kept before fingerprints existed: their settings are not known" % there]
    if not now:
        return ["no settings are kept %s" % here]
    out = []                                                  # type: List[str]

    def pair(what, a, b, text=_t):
        if canonical_value(a) != canonical_value(b):
            out.append(_both(what, text(a), text(b), there, here))

    pair("the care area", then.get("carearea"), now.get("carearea"), lambda v: v or "(none)")
    pair("the kind of points", then.get("structure"), now.get("structure"))
    pair("the refined channel", then.get("channel"), now.get("channel"), lambda v: v or "(none)")
    p, q = then.get("placing") or {}, now.get("placing") or {}
    pair("the x projection ROI", p.get("roi_x"), q.get("roi_x"), _roi_text)
    pair("the y projection ROI", p.get("roi_y"), q.get("roi_y"), _roi_text)
    pair("the image size the placing ROIs were drawn on", p.get("image_size"), q.get("image_size"),
         lambda v: "none" if v is None else "%g x %g" % tuple(v))
    pair("the x polarity", p.get("polarity_x"), q.get("polarity_x"), lambda v: "not kept" if v is None else v)
    pair("the y polarity", p.get("polarity_y"), q.get("polarity_y"), lambda v: "not kept" if v is None else v)
    for key, what in (("leave_out_y", "the lines left out"), ("leave_out_x", "the gaps left out")):
        pair(what, p.get(key), q.get(key), lambda v: ", ".join("%g" % x for x in v) if v else "none")
    for key, what in (("shift_y", "the lines' shift"), ("shift_x", "the gaps' shift")):
        pair(what, p.get(key), q.get(key), lambda v: "%d" % v if v else "none")
    for ax, noun in (("y", "lines"), ("x", "gaps")):             # W15-data-store-comb
        pair("the %s' start" % noun, p.get("start_" + ax), q.get("start_" + ax),
             lambda v: "the program's own" if v is None else "%g" % v)
        pair("the row the %s' start sits on" % noun, p.get("start_row_" + ax) or 0, q.get("start_row_" + ax) or 0,
             lambda v: "%d" % (v + 1))
        pair("the number of %s used" % noun, p.get("count_" + ax), q.get("count_" + ax),
             lambda v: "all" if v is None else "%d" % v)
    pair("the feature whose positions were read", p.get("by_feature"), q.get("by_feature"), lambda v: v or "none chosen")
    pair("leaving out rows and columns of one position", bool(p.get("leave_out_lone")), bool(q.get("leave_out_lone")),
         lambda v: "on" if v else "off")
    pair("the check feature", p.get("check"), q.get("check"), lambda v: v or "none")
    pair("the pixel size", p.get("pixel_nm"), q.get("pixel_nm"), lambda v: "unknown" if v is None else "%g nm" % v)
    da, db = fingerprint_depth(then), fingerprint_depth(now)
    if da and db and da != db:
        out.append("the images are %s %s and %s %s" % (da, there, db, here))
    r, s = then.get("refine") or {}, now.get("refine") or {}
    for key, what in REFINE_FIELDS:
        if key == "point":
            pair(what, r.get(key), s.get(key), lambda v: _POINT_WORDS.get(v, v or "none"))
        else:
            pair(what, r.get(key), s.get(key), lambda v, k=key: _t(v) + ("" if v is None or k not in _UNITS else " px"))
    ra, sa = r.get("args") or {}, s.get("args") or {}
    for k in sorted(set(ra) | set(sa)):
        if k not in ra or k not in sa:        # kept on one side only (a set kept before W11 keeps none)
            out.append("the refining argument %s was not kept %s and is %s %s" % (
                k, there, _t(sa[k]), here) if k not in ra else "the refining argument %s is %s %s and was not kept %s" % (
                k, _t(ra[k]), there, here))
        else:
            pair("the refining argument %s" % k, ra.get(k), sa.get(k))
    a, b = then.get("features") or {}, now.get("features") or {}
    pair("the set of channels read", a.get("channels"), b.get("channels"), lambda v: ", ".join(v or []) or "none")
    pair("the norm", a.get("norm"), b.get("norm"), lambda v: v or "none")
    pair("the reference ROI", a.get("reference"), b.get("reference"), lambda v: v or "none")
    pair("the features' points", a.get("refined_only"), b.get("refined_only"),
         lambda v: "the refined points only" if v else "the refined where found, else the placed")
    pair("the patch", a.get("patch_nm"), b.get("patch_nm"), lambda v: "none" if v is None else "%g x %g nm" % tuple(v))
    ba, bb = a.get("rois") or {}, b.get("rois") or {}
    for name in sorted(set(ba) | set(bb)):
        if name not in bb:
            out.append("the ROI '%s' (%s nm) is %s only" % (name, _box_size(ba[name]), there))
        elif name not in ba:
            out.append("the ROI '%s' (%s nm) is %s only" % (name, _box_size(bb[name]), here))
        elif canonical_value(ba[name]) != canonical_value(bb[name]):
            if _box_size(ba[name]) != _box_size(bb[name]):
                out.append(_both("the ROI '%s'" % name, _box_size(ba[name]) + " nm", _box_size(bb[name]) + " nm",
                                 there, here))
            else:
                out.append("the ROI '%s' (%s nm) lies at %s nm %s and at %s nm %s" % (
                    name, _box_size(ba[name]), _box_at(ba[name]), there, _box_at(bb[name]), here))
    pa = {tuple(x) for x in (a.get("pairs") or [])}
    pb = {tuple(x) for x in (b.get("pairs") or [])}
    for x in sorted(pa - pb):
        out.append("the difference and ratio of %s and %s is made %s only" % (x[0], x[1], there))
    for x in sorted(pb - pa):
        out.append("the difference and ratio of %s and %s is made %s only" % (x[0], x[1], here))
    if out and depth_unknown_on(then, now):
        out.append("bit depth unknown %s" % (there if not da else here))
    if not out and not fingerprints_agree(then, now):
        out.append("the settings differ in a way these words do not name (version %s %s, %s %s)" % (
            then.get("version"), there, now.get("version"), here))
    return out


# -------------------------------------------------------------------------------------- what the store gives

@dataclass
class FingerprintNow:
    """`Workspace.fingerprint_now`: the settings of csv `dataset_id` in `carearea` as they are now (`fingerprint`,
    `digest`; `fingerprint` {} and `digest` '' when the csv keeps no ROI set), and the kept feature table's: `has_table`,
    `table_digest` / `table_fingerprint` (the settings it was made under; '' / {} for none or a table kept before
    fingerprints), `stale` (the table's own reason, '' when it holds), `made_under_these` (a table is kept, holds, and
    carries this digest), `differences` (words: now against the table's, empty when it was made under these) and
    `words` (one sentence)."""
    dataset_id: int
    carearea: str
    fingerprint: Dict[str, Any]
    digest: str
    has_table: bool
    table_digest: str
    table_fingerprint: Dict[str, Any]
    stale: str
    made_under_these: bool
    differences: List[str]
    words: str
    pixel_mode: str = ""      # the images' pixel mode now ('8-bit' | '16-bit' | ...; '' unknown), as the fingerprint keeps it


@dataclass
class ImageRecipe:
    """A kept recipe (`Workspace.keep_recipe`, `recipe`). `fingerprint`, `digest`: what it stands for; `payload`: what
    putting it on a csv needs exactly (`roiset`: the ROI set's dict as kept, `rois`: {x, y, image_size} of the kind
    lines); `made_from` (the csv's name), `made_from_id` (None when that csv is gone), `made_at`, `made_by`;
    `n_tables` (kept feature tables carrying the digest), `n_uses` (models registered as using it)."""
    id: int
    name: str
    carearea: str
    digest: str
    fingerprint: Dict[str, Any]
    payload: Dict[str, Any]
    made_from: str
    made_from_id: Optional[int]
    made_at: str
    made_by: str
    n_tables: int = 0
    n_uses: int = 0

    @property
    def pixel_mode(self) -> str:
        """The pixel mode of the images the recipe was made on ('' for a recipe kept before W12: unknown)."""
        return fingerprint_depth(self.fingerprint)

    def say(self) -> Dict[str, Any]:
        """The user's say kept with the recipe's placing ROIs (W15-data-store-say), under `CsvJob`'s keys (`rois.SAY_KEYS`):
        leave_out_y, leave_out_x (tuples of floats), shift_y, shift_x (ints) and (W15-data-store-comb) start_y, start_x
        (float or None), start_row_y, start_row_x (int >= 0), count_y, count_x (int >= 1 or None); empty / 0 / None for a
        recipe made before, or without lines."""
        s = ((self.payload.get("rois") or {}).get("say")) or {}
        out = {}
        for ax in ("y", "x"):
            st, ct = s.get("start_" + ax), s.get("count_" + ax)
            out["leave_out_" + ax] = tuple(float(v) for v in s.get("leave_out_" + ax) or ())
            out["shift_" + ax] = int(s.get("shift_" + ax) or 0)
            out["start_" + ax] = None if st is None else float(st)
            out["start_row_" + ax] = int(s.get("start_row_" + ax) or 0)
            out["count_" + ax] = None if ct is None else int(ct)
        return {k: out[k] for k in SAY_KEYS}

    def choice(self) -> Dict[str, Any]:
        """The placing choice the recipe was made under (W15-data-choice-print): {"by_feature": str, "leave_out_lone":
        bool}; '' / False for a recipe made before, or with no choice kept (every row of the csv). Not part of
        `job_arguments()` (CsvJob takes no such keys); `Workspace.apply_recipe` puts it on the csv."""
        pl = self.fingerprint.get("placing") or {}
        return {"by_feature": str(pl.get("by_feature") or ""), "leave_out_lone": bool(pl.get("leave_out_lone"))}

    def job_arguments(self) -> Dict[str, Any]:
        """What a batch job needs beyond what `apply_recipe` puts in the store, as plain data: structure, channel,
        point, the refine arguments (strip_half, min_match, min_amp, centre_level, smooth_px, x_pitch, args), the
        polarities, check feature, nm per pixel, and the features' channels, norm, reference, refined_only, `roiset`
        (exact), and (W15-data-store-say) the user's say leave_out_y, leave_out_x, shift_y, shift_x and (W15-data-store-comb)
        start_*, start_row_*, count_* under `CsvJob`'s keys, ten in all (`CsvJob(**arguments)` takes them as they are)."""
        fp = self.fingerprint
        out = {"structure": fp.get("structure"), "channel": fp.get("channel"), "carearea": self.carearea}
        out.update(dict(fp.get("refine") or {}))
        pl = fp.get("placing") or {}
        out.update({"polarity_x": pl.get("polarity_x"), "polarity_y": pl.get("polarity_y"), "check": pl.get("check"),
                    "nm_per_px": pl.get("pixel_nm")})
        f = fp.get("features") or {}
        out.update({"channels": list(f.get("channels") or []), "norm": f.get("norm"), "reference": f.get("reference"),
                    "refined_only": f.get("refined_only"), "roiset": self.payload.get("roiset"),
                    PIXEL_MODE: fingerprint_depth(fp)})
        out.update(self.say())
        return out


@dataclass
class RecipeFit:
    """`Workspace.recipe_fits`: whether the recipe can be put on the csv. `kind`: 'ok', 'carearea' (the csv lacks the
    recipe's care area), 'bit depth' (the csv's images are of another depth than the recipe's, 8 against 16-bit, or
    not all of one depth; a recipe kept before W12 knows none and fits either), 'image size' (the csv's images are not
    the size the ROIs were drawn on), 'no image' (no readable image to tell the size), 'no recipe'. `words` say it; `csv_size`, `recipe_size` ((w, h) or None)."""
    ok: bool
    kind: str
    words: str
    csv_size: Optional[Sequence[int]] = None
    recipe_size: Optional[Sequence[int]] = None


@dataclass
class RecipeApplied:
    """`Workspace.apply_recipe`: what was put on the csv. `rois_set` (the placing ROIs written), `roi_set_replaced`
    (the project's ROI set of the care area was another one and is now the recipe's), `n_tables_stale` (kept feature
    tables of other csv in the care area made with the replaced set: stale now, they hold again if it is put back),
    `arguments` (the recipe's `job_arguments()` for the batch job), `words`."""
    dataset_id: int
    carearea: str
    recipe: str
    digest: str
    rois_set: bool
    roi_set_replaced: bool
    n_tables_stale: int
    arguments: Dict[str, Any]
    words: str


@dataclass
class RecipeHolds:
    """`Workspace.recipe_holds`: whether the csv already holds the recipe's features (a kept table that holds and
    carries the recipe's digest): `holds`; else `kind` ('none', 'stale', 'before', 'other') and `words`."""
    holds: bool
    kind: str
    words: str
    differences: List[str] = field(default_factory=list)


@dataclass
class FeatureCheck:
    """`Workspace.features_ready`: whether csv `dataset_id` holds the image features a model needs, made under the digest
    it was trained under. `ok`; `kind`: 'ok', 'unchecked' (the model carries no digest: ok, said), 'no features' (none
    kept or not those names), 'other fingerprint', 'stale', 'before' (kept before fingerprints existed); `words`;
    `differences` (the words of `differences()`, model's settings 'there', csv's 'here'); `missing` (the feature names
    not in the kept table); `left_out` {site: reason} (sites the kept table has no rows for)."""
    ok: bool
    kind: str
    words: str
    dataset_id: int = 0
    carearea: str = ""
    differences: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    left_out: Dict[int, str] = field(default_factory=dict)
    pixel_mode: str = ""      # the pixel mode of the csv's kept image features ('' unknown: kept before W12 or none kept)


@dataclass
class FingerprintAgreement:
    """`Workspace.fingerprint_agreement`: whether the csv named hold their features under one digest. `ok`, `digest`
    (the common one, '' when not), `kinds` {dataset_id: 'ok' | 'none' | 'stale' | 'before' | 'other'}, `words` (which csv
    differ and how: the first csv's settings against each other's)."""
    ok: bool
    digest: str
    kinds: Dict[int, str]
    words: str
    pixel_mode: str = ""      # the pixel mode the csv agree on ('' unknown)


def skipped_words(carearea: str, n_kept: int, skipped: Mapping[int, str]) -> str:
    """The load's words for the sites a kept table has no rows for: "Image features of care area LE500: 1 of 4 sites
    are left out by the per-site gate (site 3: score at chance); their dies have no image features."."""
    items = sorted(skipped.items())
    return "Image features of care area %s: %d of %d sites %s left out by the per-site gate (%s); their dies have no " \
           "image features." % (carearea or "(none)", len(items), len(items) + int(n_kept),
                                "is" if len(items) == 1 else "are",
                                "; ".join("site %d: %s" % (s, w) for s, w in items[:6]) +
                                (" ..." if len(items) > 6 else ""))


def verdict_words(sites: Sequence[Mapping], careareas: str = "") -> str:
    """One sentence for a list of gate rows (mappings with site, verdict, reason)."""
    skipped = [s for s in sites if s["verdict"] == "skipped"]
    if not sites:
        return "No per-site gate is kept."
    if not skipped:
        return "All %d sites pass the per-site gate." % len(sites)
    return "%d of %d sites are skipped by the per-site gate: %s." % (
        len(skipped), len(sites), "; ".join("site %d (%s)" % (s["site"], s["reason"]) for s in skipped[:6]) +
        (" ..." if len(skipped) > 6 else ""))
