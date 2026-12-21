"""One csv of a recipe, start to end, as one job (decision D-58, requirement R2; plan item W11-ml-recipe).

`apply_to_csv(CsvJob)` [process] runs, for the lines kind of structure (D-57), the steps a user does by hand on the Place
page, in the order of the brief: **place** (`fswlines.propose_lines`: the csv's grid laid on the image's lines and gaps,
a ROI per projection, a polarity per axis), **direction** (told by the spacings or by the placement score against the
check feature; not told: the csv is refused, nothing is guessed), the **pooled proof** (D-51: the check feature against
the ROI mean at the level-2 points, above its chance; this fails fast, before the refinement), **refine** (D-57, both
best points, the point in use as the recipe says), the pooled proof again at the refined points (what the store keeps as
the csv's proof), the **per-site gate** (`gate.site_gates`: a die whose own check fails is skipped, not the csv) and the
**position features** of the sites that passed (`posfeat.position_features`).

A csv that fails as a whole (nothing placed, the direction not told, the pooled proof not above chance, every site
skipped) returns `state` 'refused' with `stage` and `reason` in words instead of raising; `Cancelled` is raised when the
caller cancels (`cancel()` is asked between steps and inside them), `progress(fraction, text)` is told as it goes.

Everything the caller must store comes back: `fit` (the placement, the per-site offsets and the direction), `proof` (the
refined points' score), `refined` (the refinement result: `set_refined`), `gates` (the verdicts: `set_site_gates`),
`features` (the table of the sites that passed: `set_position_features`; the skipped sites have no rows). The image and
positions come in as arrays and frames; semlab.data is not imported (the arithmetic comes in as `profiles.arithmetic_of`).
"""
import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import fswlines as fl
from . import gate as gt
from . import profiles as pf
from . import refine as rf
from .errors import Cancelled, MlError
from .placescore import PlacementScore, ScoreJob, ScoreSite, placement_score
from .posfeat import FeatureJob, FeatureSite, PositionFeatures, RoiSet, position_features

STAGES = ("input", "place", "direction", "proof", "refine", "gate", "features")
STATES = ("done", "refused")


@dataclass(frozen=True)
class CsvSite:
    """One site of the csv in the care area: `positions` (site_positions' frame: WAFERXREL, WAFERYREL, ROW, COL, or n x 2
    csv units), `keys` (n, the positions' SRCROW: the feature table's key), `values` (n: the check feature at each
    position), `image` (2-D, the channel the lines are placed and refined on, data bar cut off; None: the site has no image
    of it), `images` (channel name -> 2-D image for the features; the refinement channel may be among them), `roi_x`,
    `roi_y` (this site's own ROIs; None: the job's). An image may be given as a function with no argument that returns
    the array (`lazyimg.image_of`): each step reads it where it needs it and lets it go with its loop over the sites, so
    the job holds one site's image at a time, not 90 (E-609; 16 MB each at 2000 x 2000)."""
    site: int
    positions: Any
    keys: np.ndarray
    values: np.ndarray
    image: Any = None
    images: Dict[str, Any] = field(default_factory=dict)
    roi_x: Optional[Tuple[int, int, int, int]] = None
    roi_y: Optional[Tuple[int, int, int, int]] = None


@dataclass(frozen=True)
class CsvJob:
    """`apply_to_csv`'s request: the csv's `name` (for the words), its `carearea`, `sites`, the file's `image_size`
    (width, height), the caller's `arith` (`profiles.arithmetic_of`), `unit_nm` (nm per csv unit), `check` (the check
    feature's name), `roiset` and `channels` and `norm`, `refined_only` (the features), `channel` (the refinement
    channel's name). What a recipe decides, as `ImageRecipe.job_arguments()` gives it: `roi_x`, `roi_y`, `polarity_x`,
    `polarity_y`, `pixel_sizes` (nm per pixel to snap the scale to; None: automatic), `x_pitch`, `smooth_px`,
    `strip_half`, `point`, `centre_by`, `min_match`, `min_amp`, `centre_level`, `window`, `rounds`. What is the csv's
    own and is found again: the direction (`sign_y`, `sign_x` only when the user fixes them). `expect_size` (the recipe's
    image size, width x height; None: not checked): a csv whose images are another size is refused before anything runs
    ("another image size"), as `Workspace.recipe_fits` does."""
    name: str
    carearea: str
    sites: List[CsvSite]
    image_size: Tuple[int, int]
    arith: pf.Arithmetic
    unit_nm: float
    check: str
    roiset: RoiSet
    channels: List[str]
    channel: str = ""
    norm: str = "raw"
    refined_only: bool = True
    roi_x: Optional[Tuple[int, int, int, int]] = None
    roi_y: Optional[Tuple[int, int, int, int]] = None
    polarity_x: str = "dark"
    polarity_y: str = "bright"
    pixel_sizes: Optional[Sequence[float]] = None
    x_pitch: Optional[float] = None
    smooth_px: Optional[float] = None
    strip_half: float = 4.0
    point: str = "peak"
    centre_by: str = "mean"
    min_match: Optional[float] = None
    min_amp: Optional[float] = None
    centre_level: Optional[float] = None
    window: float = rf.WINDOW
    rounds: int = rf.ROUNDS
    sign_y: Optional[float] = None
    sign_x: Optional[float] = None
    shuffles: int = gt.SHUFFLES
    seed: int = 0
    expect_size: Optional[Tuple[int, int]] = None      # the image size the recipe's ROIs were drawn on: another size refuses
    leave_out_y: Sequence[float] = ()                  # W15: the user's say on the lines and gaps (`fswlines.LinesJob`)
    shift_y: int = 0
    leave_out_x: Sequence[float] = ()
    shift_x: int = 0
    start_y: Optional[float] = None                    # W15 comb by hand (`fswlines.LinesJob`): a peak's place, the tooth on it (`start_row_*`) ...
    count_y: Optional[int] = None                      # ... and how many rows / columns keep a measured line or gap
    start_x: Optional[float] = None
    count_x: Optional[int] = None
    start_row_y: int = 0
    start_row_x: int = 0


@dataclass
class CsvResult:
    """What `apply_to_csv` returns. `state` 'done' | 'refused'; `stage` (where it stopped or 'features'), `reason` (words:
    why refused; else the sentence of the sites done and skipped), `fit` (`fswlines.LinesFit`, None before the placing),
    `proof_level2`, `proof` (`placescore.PlacementScore` at the level-2 points and at the refined points; None when not
    reached), `refined` (`refine.RefineResult`), `gates` (`gate.SiteGate` per site that was gated, in the job's order),
    `features` (`posfeat.PositionFeatures` of the sites that passed; None when refused), `sites_done`, `sites_skipped`
    ({site: reason}; the sites without an image are here too), `lines_found`, `lines_asked` (sums over the sites that
    were counted), `worst_site` (the gated site with the least margin of its score over its chance; None), `seconds`
    (per step and 'total'), `words`."""
    name: str
    carearea: str
    state: str
    stage: str
    reason: str
    fit: Optional[fl.LinesFit] = None
    proof_level2: Optional[PlacementScore] = None
    proof: Optional[PlacementScore] = None
    refined: Optional[Any] = None
    gates: List[gt.SiteGate] = field(default_factory=list)
    features: Optional[PositionFeatures] = None
    sites_done: List[int] = field(default_factory=list)
    sites_skipped: Dict[int, str] = field(default_factory=dict)
    lines_found: int = 0
    lines_asked: int = 0
    worst_site: Optional[int] = None
    seconds: Dict[str, float] = field(default_factory=dict)
    words: List[str] = field(default_factory=list)


def _score_sites(fit: fl.LinesFit, sites: Sequence[CsvSite], points: Sequence[np.ndarray],
                 found: Optional[Sequence[np.ndarray]] = None) -> List[ScoreSite]:
    out = []
    for i, (s, pts) in enumerate(zip(sites, points)):
        vals = np.asarray(s.values, dtype=np.float64).reshape(-1, 1)
        out.append(ScoreSite(int(s.site), s.image, np.asarray(pts, dtype=np.float64), vals,
                             None if found is None else found[i], None, np.asarray(s.keys)))
    return out


def _pitches(fit: fl.LinesFit, used: Sequence[int]) -> Tuple[float, float]:
    """(x pitch = the gaps' period, y pitch = the lines' pair period) in pixels, from the combs the csv was laid with
    (median over the sites; what `refine_positions` takes as `pitch_px`)."""
    px, py = [], []
    for i in used:
        c = fit.combs[i]
        if c is None:
            continue
        cy, cx = c
        ys = cy.peak_of_row[np.isfinite(cy.peak_of_row)]
        xs = cx.peak_of_row[np.isfinite(cx.peak_of_row)]
        if len(ys) > 2:
            py.append(float(np.median(np.abs(ys[2:] - ys[:-2]))))
        if len(xs) > 1:
            px.append(float(np.median(np.abs(np.diff(xs)))))
    if not px or not py:
        raise MlError("The csv's combs give no pitch to refine with.")
    return float(np.median(px)), float(np.median(py))


def _refuse(res: CsvResult, stage: str, reason: str, t0: float) -> CsvResult:
    res.state, res.stage, res.reason = "refused", stage, reason
    res.words.append("Csv %s is refused at the %s: %s" % (res.name, stage, reason))
    res.seconds["total"] = time.perf_counter() - t0
    return res


def apply_to_csv(job: CsvJob, cancel=None, progress=None) -> CsvResult:
    """[process] One csv of a recipe from placing to features (the module says how). `cancel`, `progress`: plain callables
    (cancel() True stops with Cancelled; progress(fraction, text)). Raises MlError for a request that cannot be run at all
    (no site, a polarity that is not a word); a csv whose own data fail it is returned refused, with the reason."""
    t0 = time.perf_counter()
    res = CsvResult(job.name, job.carearea, "done", "input", "")

    def tell(f, text):
        if progress is not None:
            progress(float(min(1.0, max(0.0, f))), text)

    def stop():
        if cancel is not None and cancel():
            raise Cancelled("The csv %s was cancelled." % job.name)

    if not job.sites:
        raise MlError("No site to apply the recipe to.")
    if not job.check:
        raise MlError("The recipe names no check feature: the gate has nothing to score against.")
    if job.expect_size is not None and tuple(int(v) for v in job.image_size) != tuple(int(v) for v in job.expect_size):
        return _refuse(res, "input", "another image size: the csv's images are %d x %d, the recipe's ROIs were drawn on "
                       "%d x %d." % (tuple(int(v) for v in job.image_size) + tuple(int(v) for v in job.expect_size)), t0)
    imaged = [s for s in job.sites if s.image is not None]
    for s in job.sites:
        if s.image is None:
            res.sites_skipped[int(s.site)] = "no image of the channel %s" % (job.channel or "to refine on")
    if not imaged:
        return _refuse(res, "input", "no site has an image to read.", t0)
    # ------------------------------------------------------------------------------------ place and direction
    t = time.perf_counter()
    tell(0.0, "csv %s: placing" % job.name)
    lj = fl.LinesJob([fl.LinesSite(int(s.site), s.image, s.positions, np.asarray(s.values, dtype=np.float64), s.roi_x,
                                   s.roi_y) for s in imaged], tuple(job.image_size), job.arith, job.roi_x, job.roi_y,
                     job.polarity_x, job.polarity_y, job.sign_y, job.sign_x, job.check, job.pixel_sizes, fl.SCORE_SHUFFLES,
                     job.seed, job.x_pitch, True, job.smooth_px, job.leave_out_y, job.shift_y, job.leave_out_x,
                     job.shift_x, job.start_y, job.count_y, job.start_x, job.count_x, job.start_row_y, job.start_row_x)
    fit = fl.propose_lines(lj, cancel, None)
    res.fit = fit
    res.seconds["place"] = time.perf_counter() - t
    res.words.extend(fit.words)
    tell(0.25, "csv %s: placed" % job.name)
    stop()
    fitted = [i for i, sf in enumerate(fit.sites) if sf.ok or np.isfinite(np.asarray(sf.offset, dtype=float)).all()]
    fitted = [i for i in fitted if fit.combs[i] is not None]
    if fit.placement is None or not fitted:
        return _refuse(res, "place", "no site could be placed: %s" % "; ".join(w for w in fit.words if "not fitted" in w)
                       or "the image shows no lines.", t0)
    d = fit.direction
    if not (d.decided_y and d.decided_x):
        return _refuse(res, "direction", d.words, t0)
    for i in range(len(imaged)):
        if i not in fitted:
            res.sites_skipped[int(imaged[i].site)] = fit.sites[i].words.split(": ", 1)[-1]
    used = [imaged[i] for i in fitted]
    # ------------------------------------------------------------------------------------ the pooled proof, level 2
    t = time.perf_counter()
    pitch = _pitches(fit, fitted)
    half = fl.SCORE_HALF                                   # the pooled proof's box (square, as the direction's score)
    gridded = any(fit.grid_counts[i] is not None and any(fit.grid_counts[i]) for i in fitted)
    # W15: a position placed by the grid is not read by the proofs: the same positions as before, so the same chance
    p2 = placement_score(ScoreJob(_score_sites(fit, used, [fit.sites[i].grid_px for i in fitted],
                                               [fit.measured[i] for i in fitted] if gridded else None), [job.check], pitch,
                                  job.check, half, "site", job.shuffles, job.seed, job.channel), cancel)
    res.proof_level2 = p2
    res.seconds["proof"] = time.perf_counter() - t
    tell(0.35, "csv %s: proof %.2f against chance %.2f" % (job.name, p2.score, p2.chance))
    if not p2.above:
        return _refuse(res, "proof", "the score %.2f is not above chance %.2f over %d positions of %d sites (the placement "
                       "does not follow the check feature %s)" % (p2.score if p2.score == p2.score else 0.0, p2.chance,
                                                                  p2.n, len(used), job.check), t0)
    stop()
    # ------------------------------------------------------------------------------------ refine
    t = time.perf_counter()
    rsites = []
    for i, s in zip(fitted, used):
        sf = fit.sites[i]
        xy = pf._xy(s.positions)
        csv_px = np.asarray(job.arith.place(xy, fit.placement, tuple(job.image_size), job.arith.site_centre(xy),
                                            sf.offset), dtype=np.float64)
        rsites.append(rf.RefineSite(int(s.site), s.image, sf.grid_px, csv_px, np.asarray(s.keys), fit.rows[i],
                                    fit.measured[i] if gridded else None))
    rj = rf.RefineJob(rsites, pitch, matrix=fit.placement.matrix(), channel=job.channel, rounds=job.rounds,
                      window=job.window, min_match=job.min_match, kind="lines", strip_half=job.strip_half,
                      point=job.point, centre_by=job.centre_by, min_amp=job.min_amp, centre_level=job.centre_level,
                      smooth_px=job.smooth_px, polarity_x=job.polarity_x, polarity_y=job.polarity_y,
                      x_pitch=job.x_pitch)

    def refine_progress(f, text):
        tell(0.35 + 0.4 * f, "csv %s: %s" % (job.name, text))
    try:
        ref = rf.refine_positions(rj, cancel, refine_progress)
    except Cancelled:
        raise
    except MlError as e:
        return _refuse(res, "refine", str(e), t0)
    res.refined = ref
    res.seconds["refine"] = time.perf_counter() - t
    stop()
    # ------------------------------------------------------------------------------------ proof at the refined points
    t = time.perf_counter()
    pts = [r.refined_px for r in ref.sites]
    fnd = [r.found for r in ref.sites]
    p3 = placement_score(ScoreJob(_score_sites(fit, used, pts, fnd), [job.check], pitch, job.check, half, "site",
                                  job.shuffles, job.seed, job.channel), cancel)
    res.proof = p3
    res.seconds["proof"] += time.perf_counter() - t
    if not p3.above:
        return _refuse(res, "proof", "after the refinement the score %.2f is not above chance %.2f over %d positions of %d "
                       "sites" % (p3.score if p3.score == p3.score else 0.0, p3.chance, p3.n, len(used)), t0)
    # ------------------------------------------------------------------------------------ the per-site gate
    t = time.perf_counter()
    tell(0.8, "csv %s: the per-site gate" % job.name)
    gsites = [gt.GateSite(int(s.site), s.image, r.refined_px, np.asarray(s.values, dtype=np.float64), r.found,
                          fit.used_counts[i] if fit.used_counts and fit.used_counts[i] is not None else fit.counts[i],
                          (np.isfinite(fit.sites[i].grid_px).all(axis=1) & ~fit.measured[i]) if gridded else None,
                          fit.grid_counts[i] if gridded else None)
              for i, s, r in zip(fitted, used, ref.sites)]
    gates = gt.site_gates(gsites, gt.ROI_HALF, job.shuffles, job.seed, cancel)
    res.gates = gates
    res.seconds["gate"] = time.perf_counter() - t
    res.words.append(gt.gate_words(gates))
    for g in gates:
        if not g.passed:
            res.sites_skipped[g.site] = g.reason
        if g.lines_found is not None:
            res.lines_found += int(g.lines_found)
            res.lines_asked += int(g.lines_asked)
    margin = [(g.score - g.chance if g.score == g.score and g.chance == g.chance else -1e9, g.site) for g in gates]
    res.worst_site = min(margin)[1] if margin else None
    keep = [g.site for g in gates if g.passed]
    res.sites_done = keep
    if not keep:
        return _refuse(res, "gate", "every site was skipped (%s)" % gt.gate_words(gates), t0)
    stop()
    # ------------------------------------------------------------------------------------ the features
    t = time.perf_counter()
    fsites = []
    for i, s, r in zip(fitted, used, ref.sites):
        if int(s.site) not in keep:
            continue
        imgs = dict(s.images) if s.images else {}
        fsites.append(FeatureSite(int(s.site), np.asarray(s.keys), np.asarray(fit.sites[i].grid_px, dtype=np.float64),
                                  r.refined_px, r.found, imgs))

    def feature_progress(f, text):
        tell(0.85 + 0.15 * f, "csv %s: %s" % (job.name, text))
    try:
        res.features = position_features(FeatureJob(fsites, list(job.channels), job.roiset, fit.placement.matrix(),
                                                    job.unit_nm, True, job.norm, job.refined_only, job.name), cancel,
                                         feature_progress)
    except Cancelled:
        raise
    except MlError as e:
        return _refuse(res, "features", str(e), t0)
    res.seconds["features"] = time.perf_counter() - t
    res.stage = "features"
    n_skip = len(res.sites_skipped)
    res.reason = "%d of %d sites done%s" % (len(keep), len(job.sites), "" if not n_skip else ", %d skipped (%s)" % (
        n_skip, "; ".join("site %d: %s" % (k, v) for k, v in sorted(res.sites_skipped.items())[:4])))
    res.seconds["total"] = time.perf_counter() - t0
    tell(1.0, "csv %s: done" % job.name)
    return res
