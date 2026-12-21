"""The workspace's side of the image recipe (decision D-58, plan item W11-data-recipe): the fingerprint of what a kept
image feature means (`fingerprint_now`; stored with every feature table `set_position_features` keeps), the named
recipes per care area (`keep_recipe`, `recipes`, `recipe`, `rename_recipe`, `delete_recipe`, `register_digest_use`),
putting a recipe on a csv in pieces a batch job calls (`recipe_fits`, `apply_recipe`, `recipe_holds`), the per-site gate
(`set_site_gates`, `site_gates`, ...: a die that fails is skipped, not the wafer) and what a model needs at prediction
(`features_ready`, `fingerprint_agreement`). The words and the pure part are `semlab.data.recipe`.

`RecipeMixin` is the base of `store.Workspace`: it uses the workspace's own `_one`, `_query`, `_write`, `placement`,
`rois`, `_refine_sets` and so on, and imports nothing of the store."""
import datetime
import json
import os
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

import pandas as pd

from .errors import DataError, WorkspaceError
from .placement import Placement
from .posfeat import StoredPositionFeatures, roiset_digest
from .rois import say_empty
from .recipe import (DECIDED_BY, GATE_COLUMNS, RECIPE_COLUMNS, VERDICTS, FeatureCheck, FingerprintAgreement,
                     FingerprintNow, ImageRecipe, RecipeApplied, RecipeFit, RecipeHolds, build_fingerprint, canonical,
                     depth_clash_words, depth_unknown_on, depth_word, differences, fingerprint_depth, fingerprint_digest,
                     fingerprints_agree, from_text, strip_depth, verdict_words)

NAME_MAX = 60
IMAGE_RECIPE_TABLE = """CREATE TABLE IF NOT EXISTS image_recipe (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE, carearea TEXT NOT NULL DEFAULT '',
  digest TEXT NOT NULL, fingerprint_json TEXT NOT NULL, payload_json TEXT NOT NULL,
  made_from TEXT NOT NULL DEFAULT '', made_from_id INTEGER REFERENCES sem_dataset(id) ON DELETE SET NULL,
  made_at TEXT NOT NULL, made_by TEXT NOT NULL DEFAULT '')"""
RECIPE_USE_TABLE = """CREATE TABLE IF NOT EXISTS recipe_use (
  digest TEXT NOT NULL, used_by TEXT NOT NULL, carearea TEXT NOT NULL DEFAULT '', registered_at TEXT NOT NULL,
  PRIMARY KEY (digest, used_by))"""
SITE_GATE_TABLE = """CREATE TABLE IF NOT EXISTS site_gate (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  site INTEGER NOT NULL, verdict TEXT NOT NULL CHECK (verdict IN ('passed','skipped')), reason TEXT NOT NULL DEFAULT '',
  score REAL, chance REAL, n INTEGER, lines_found INTEGER, lines_asked INTEGER,
  decided_by TEXT NOT NULL CHECK (decided_by IN ('gate','user')), proof_at TEXT NOT NULL DEFAULT '',
  made_by TEXT NOT NULL DEFAULT '', set_at TEXT NOT NULL, PRIMARY KEY (dataset_id, carearea, site))"""
_RECIPE_COLS = ("id, name, carearea, digest, fingerprint_json, payload_json, made_from, made_from_id, made_at, "
                "made_by")
_GATE_COLS = "site, verdict, reason, score, chance, n, lines_found, lines_asked, decided_by, proof_at, set_at"
_REFINE_KEYS = ("strip_half", "min_match", "min_amp", "centre_level", "smooth_px", "x_pitch")


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _opt_float(v):
    if v is None:
        return None
    f = float(v)
    return f if f == f and abs(f) != float("inf") else None


def _opt_int(v):
    return None if v is None else int(v)


def _get(obj, name, default=None):
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


class RecipeMixin(object):
    # ------------------------------------------------------------------------------------ the fingerprint

    def _image_depth(self, dataset_id: int, ca: str, channels: Sequence[str], sites: Optional[Sequence[int]] = None) -> str:
        """The pixel mode ('8-bit', '16-bit', ...) of the image files of csv `dataset_id` for `channels` over `sites` (None:
        every site of the care area; headers only, kept per file stamp); '' when no file is readable (bit depth unknown).
        The derived sumExternal carries the mode of its four sources. DataError, naming the two files, when the files are not
        all of one pixel mode (the sites of a wafer, the channels of a site, the four sources of a sumExternal). [thread]"""
        from .images import image_mode
        chans = []                                      # type: List[str]
        for c in channels:
            if c and str(c) not in chans:
                chans.append(str(c))
        if not chans:
            return ""
        if sites is None:
            sites = sorted(s for s, areas in self._site_careareas(int(dataset_id)).items() if ca in areas)
        imgs = self._site_image_rows(int(dataset_id), sites)
        first = None                                    # (label, depth) of the first file read
        for ch in chans:                                # a loop over the channels
            for s in sorted(imgs):                      # a loop over the sites
                for p in self._channel_paths(imgs[s], ch, s):
                    mode = image_mode(p)
                    if mode is None:
                        continue
                    d = depth_word(mode)
                    label = "%s (site %d)" % (os.path.basename(p), s)
                    if first is None:
                        first = (label, d)
                    elif d != first[1]:
                        raise DataError("%s." % depth_clash_words(first[0], first[1], label, d))
        return "" if first is None else first[1]

    def _fingerprint_for(self, dataset_id: int, ca: str, placement: Optional[Placement], rp, channels: Sequence[str],
                         norm: Optional[str], reference: str, refined_only: bool,
                         roiset: Optional[Mapping], sites: Optional[Sequence[int]] = None) -> Dict[str, Any]:
        """The fingerprint (semlab.data.recipe) of csv `dataset_id` in care area `ca` from what is kept now, read at
        the refined set `rp` (None: the placed points), with the features' `channels`, `norm`, `reference`,
        `refined_only` and the ROI set's dict `roiset` (None: none kept: {}). `sites`: the sites whose image files tell
        the bit depth (default: every site of the care area)."""
        if roiset is None:
            return {}
        depth = self._image_depth(dataset_id, ca, list(channels) + ([rp.channel] if rp is not None and rp.channel else []),
                                  sites)
        lines = rp is not None and rp.structure == "lines"
        rois = self.rois(dataset_id, ca) if lines else None
        st = self._proof_status(int(dataset_id), ca)
        check = st.proof.check if st.proof is not None else ""
        if not check:
            d = self.direction(dataset_id, ca)
            check = d.check if d is not None else ""
        pixel = None
        if placement is not None and placement.unit_nm is not None:
            pixel = float("%.3g" % (float(placement.unit_nm) * 0.5 * (1.0 / float(placement.scale_x) +
                                                                     1.0 / float(placement.scale_y))))
        info = (rp.lines or {}) if lines else {}
        placing = {"roi_x": None if rois is None or rois.roi_x is None else list(rois.roi_x),
                   "roi_y": None if rois is None or rois.roi_y is None else list(rois.roi_y),
                   "image_size": None if rois is None else list(rois.image_size),
                   "polarity_x": info.get("polarity_x"), "polarity_y": info.get("polarity_y"),
                   "check": check or "", "pixel_nm": pixel}
        if rois is not None:
            # W15-data-store-say: the user's say on the lines and gaps is part of what the placing meant, but only when
            # there is one (a key is left out when empty / 0, so a fingerprint made without a say keeps the digest it had)
            sy = rois.say()
            for k in ("leave_out_y", "leave_out_x"):
                if sy[k]:
                    placing[k] = sorted(sy[k])
            for k in ("shift_y", "shift_x"):
                if sy[k]:
                    placing[k] = sy[k]
            # W15-data-store-comb: the same for the comb set by hand: a key only when set (start / count not None, start row
            # over 0), so no fingerprint made before moves
            for ax in ("y", "x"):
                if sy["start_" + ax] is not None:
                    placing["start_" + ax] = sy["start_" + ax]
                if sy["start_row_" + ax]:
                    placing["start_row_" + ax] = sy["start_row_" + ax]
                if sy["count_" + ax] is not None:
                    placing["count_" + ax] = sy["count_" + ax]
        # W15-data-choice-print: the positions the placing read (which feature's, whether rows and columns of one point
        # were left out) are part of what it meant, but only from a choice kept and only where it differs from what a
        # fingerprint made before implied (no choice = every row of the csv): so no digest made before moves
        ch = self.placing_choice(dataset_id, ca)
        if ch.kept:
            if ch.by_feature:
                placing["by_feature"] = ch.by_feature
            if ch.leave_out_lone:
                placing["leave_out_lone"] = True
        refine = {"point": rp.point if lines else None, "args": {}}
        for k in _REFINE_KEYS:
            refine[k] = info.get(k) if lines else None
        if rp is not None:
            args = dict((rp.info or {}).get("args") or {})
            if lines:
                # W11-data-lines-args: what the job ran with that is not already a field of its own (the window, the
                # rounds, how the centre is taken); strip_half, min_match, ... are fields above, so each is said once.
                # `n_under_match` / `n_under_height` are results, `x_pitch` is the typed one (None: found), never in it.
                args = {k: v for k, v in args.items() if k not in _REFINE_KEYS}
            refine["args"] = args
        boxes = {str(r["name"]): [r["x0"], r["y0"], r["x1"], r["y1"]] for r in roiset.get("rois", [])}
        features = {"channels": [str(c) for c in channels], "norm": norm, "reference": reference or "",
                    "refined_only": bool(refined_only), "patch_nm": roiset.get("patch_nm"), "rois": boxes,
                    "pairs": sorted([str(a), str(b)] for a, b in (roiset.get("pairs") or []))}
        return build_fingerprint(ca, "placed" if rp is None else rp.structure, "" if rp is None else rp.channel,
                                 placing, refine, features, depth)

    def _pf_row(self, dataset_id: int, ca: str, channels=None, norm=None) -> Optional[StoredPositionFeatures]:
        """The kept table's metadata with its staleness (no arrays), or None."""
        row = self._one("SELECT " + self._PF_META + " FROM position_feature WHERE dataset_id = ? AND carearea = ?",
                        (int(dataset_id), ca))
        return None if row is None else self._pf_of(row, channels=channels, norm=norm)

    def fingerprint_now(self, dataset_id: int, carearea: Optional[str] = None, channels: Optional[Sequence[str]] = None,
                        norm: Optional[str] = None) -> FingerprintNow:
        """The settings of csv `dataset_id` in care area `carearea` (None: the csv's only one) as they are now, read
        from what the workspace keeps (the care area's ROI set, the csv's placing ROIs, the refined set the next
        features would read or the kept table read, the accepted proof's check feature, the placement's pixel size),
        their digest, and whether the kept feature table was made under them (`FingerprintNow`). `channels`, `norm`:
        what the features are read with (default: the kept table's; none kept: no channels, norm None, so the digest is
        of the settings the table would be compared with). Nothing is read from an image or a table's arrays: a few
        small queries. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        t = self._pf_row(dataset_id, ca)
        roi = self._one("SELECT roiset_json FROM roi_set WHERE carearea = ?", (ca,))
        roiset = None if roi is None else json.loads(roi[0])
        sig = t.signature if t is not None else {}
        chans = list(channels) if channels is not None else list(t.channels if t is not None else [])
        nrm = norm if norm is not None else (t.norm if t is not None else None)
        sets = self._refine_sets(int(dataset_id), carearea=ca)
        rp = None
        if t is not None and t.refined:
            rp = next((r for r in sets if r.digest == t.refined), None)
        if rp is None and not (t is not None and not t.refined):
            rp = next((r for r in sets if r.used), None)
        now = self._fingerprint_for(int(dataset_id), ca, self.placement(dataset_id, ca), rp, chans, nrm,
                                    str(sig.get("reference", "") or ""), bool(sig.get("refined_only", False)), roiset,
                                    sites=None if t is None else list(t.sites))
        dg = fingerprint_digest(now)
        area = ca or "(none)"
        if t is None:
            return FingerprintNow(int(dataset_id), ca, now, dg, False, "", {}, "", False, [],
                                  "No image features are kept for csv %s in care area %s; the settings now are %s." % (
                                      self._csv_name(dataset_id), area, dg or "not complete (no ROI set)"),
                                  fingerprint_depth(now))
        under = t.fingerprint_digest
        diffs = differences(t.fingerprint, now, "when they were made", "now") if under else []
        same = bool(under) and fingerprints_agree(t.fingerprint, now)
        if not under:
            words = ("The image features of csv %s in care area %s have no fingerprint: they were kept before "
                     "fingerprints existed; compute them again." % (self._csv_name(dataset_id), area))
        elif t.stale:
            words = t.words
        elif not same:
            words = ("The image features of csv %s in care area %s were made under other settings than the ones kept "
                     "now: %s." % (self._csv_name(dataset_id), area, "; ".join(diffs) or "they differ"))
        else:
            words = "The image features of csv %s in care area %s were made under the settings kept now (%s)." % (
                self._csv_name(dataset_id), area, dg if under == dg else under)
            if depth_unknown_on(t.fingerprint, now):
                words += " Bit depth unknown: the table was kept before the images' depth was."
        return FingerprintNow(int(dataset_id), ca, now, dg, True, under, dict(t.fingerprint), t.stale,
                              same and not t.stale, diffs, words, fingerprint_depth(now))

    # ------------------------------------------------------------------------------------------ the recipes

    @staticmethod
    def _recipe_name(name) -> str:
        nm = " ".join(str(name or "").split())
        if not nm:
            raise DataError("A recipe has a name.")
        if len(nm) > NAME_MAX:
            raise DataError("A recipe's name is at most %d characters, not %d." % (NAME_MAX, len(nm)))
        return nm

    def _recipe_of(self, row) -> ImageRecipe:
        rid, name, ca, dg, fj, pj, mf, mfid, mat, mby = row
        n_tables = self._one("SELECT COUNT(*) FROM position_feature WHERE carearea = ? AND fingerprint_digest = ?",
                             (str(ca), str(dg)))[0]
        n_uses = self._one("SELECT COUNT(*) FROM recipe_use WHERE digest = ?", (str(dg),))[0]
        return ImageRecipe(int(rid), str(name), str(ca), str(dg), json.loads(fj), json.loads(pj), str(mf),
                           None if mfid is None else int(mfid), str(mat), str(mby), int(n_tables), int(n_uses))

    def keep_recipe(self, name: str, dataset_id: int, carearea: Optional[str] = None, made_by: str = "") -> ImageRecipe:
        """Keep the settings the image features of csv `dataset_id` in care area `carearea` (None: its only one) were
        made under as the recipe `name` (one care area per recipe; a name is kept once, any case). The csv must hold
        everything: a kept feature table that holds and was made under the settings kept now (DataError, with the
        reason in words, otherwise: none kept, kept before fingerprints, stale, settings changed since). A recipe is
        never changed in place: another setting is another recipe; a second recipe with a digest already kept in the
        care area is refused (naming the first). Returns it as `recipe` reads it. [thread]"""
        nm = self._recipe_name(name)
        ca = self._csv_carearea(dataset_id, carearea)
        fn = self.fingerprint_now(dataset_id, ca)
        if not fn.has_table:
            raise DataError("The csv keeps no image features in care area %s: compute them before keeping a recipe." % (
                ca or "(none)"))
        if not fn.table_digest:
            raise DataError(fn.words)
        if fn.stale:
            raise DataError("The image features of care area %s no longer hold (%s): compute them again before keeping "
                            "a recipe." % (ca or "(none)", fn.stale))
        if not fn.made_under_these:
            raise DataError(fn.words)
        if self._one("SELECT 1 FROM image_recipe WHERE name = ?", (nm,)) is not None:
            raise DataError("A recipe named %r is kept: a recipe is never changed in place, give the new one another "
                            "name." % nm)
        same = self._one("SELECT name FROM image_recipe WHERE carearea = ? AND digest = ?", (ca, fn.digest))
        if same is not None:
            raise DataError("These settings are already kept as the recipe %r (care area %s)." % (str(same[0]),
                                                                                                 ca or "(none)"))
        rec = self.roi_set_record(ca)
        rois = self.rois(dataset_id, ca) if fn.fingerprint.get("structure") == "lines" else None
        payload = {"roiset": rec.roiset, "rois": None if rois is None else {
            "x": None if rois.roi_x is None else list(rois.roi_x), "y": None if rois.roi_y is None else list(rois.roi_y),
            "image_size": list(rois.image_size)}}
        if rois is not None and not say_empty(rois.say()):       # W15-data-store-say: exact numbers, as the csv keeps them
            sy = rois.say()
            payload["rois"]["say"] = {"leave_out_y": list(rois.leave_out_y), "shift_y": int(rois.shift_y),
                                      "leave_out_x": list(rois.leave_out_x), "shift_x": int(rois.shift_x)}
            for ax in ("y", "x"):                  # W15-data-store-comb: only what is set (a payload made before has none)
                if sy["start_" + ax] is not None:
                    payload["rois"]["say"]["start_" + ax] = sy["start_" + ax]
                if sy["start_row_" + ax]:
                    payload["rois"]["say"]["start_row_" + ax] = sy["start_row_" + ax]
                if sy["count_" + ax] is not None:
                    payload["rois"]["say"]["count_" + ax] = sy["count_" + ax]
        with self._write() as con:
            con.execute("INSERT INTO image_recipe(name, carearea, digest, fingerprint_json, payload_json, made_from, "
                        "made_from_id, made_at, made_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (nm, ca, fn.digest, canonical(fn.fingerprint), json.dumps(payload), self._csv_name(dataset_id),
                         int(dataset_id), _now(), str(made_by or "")))
        return self.recipe(nm)

    def recipe(self, name: str) -> Optional[ImageRecipe]:
        """The recipe called `name` (any case), or None. [any thread]"""
        row = self._one("SELECT " + _RECIPE_COLS + " FROM image_recipe WHERE name = ?", (str(name or "").strip(),))
        return None if row is None else self._recipe_of(row)

    def recipe_for_digest(self, digest: str, carearea: Optional[str] = None) -> Optional[ImageRecipe]:
        """The recipe with this digest (in care area `carearea` when given), or None. [any thread]"""
        sql, params = "SELECT " + _RECIPE_COLS + " FROM image_recipe WHERE digest = ?", [str(digest or "")]
        if carearea is not None:
            sql += " AND carearea = ?"
            params.append(self._roi_carearea(carearea))
        row = self._one(sql + " ORDER BY id", params)
        return None if row is None else self._recipe_of(row)

    def recipes(self, carearea: Optional[str] = None) -> pd.DataFrame:
        """The kept recipes (of care area `carearea`, or all): columns RECIPE_COLUMNS = name, carearea, digest, made_from
        (the csv's name), made_at, made_by, structure, channels (', '), norm, n_rois, n_tables (kept feature tables
        carrying the digest), n_uses (models registered with it). [any thread]"""
        sql, params = "SELECT " + _RECIPE_COLS + " FROM image_recipe", []
        if carearea is not None:
            sql += " WHERE carearea = ?"
            params.append(self._roi_carearea(carearea))
        out = []
        for row in self._query(sql + " ORDER BY carearea, name", params):          # a loop over the recipes
            r = self._recipe_of(row)
            f = r.fingerprint.get("features") or {}
            out.append((r.name, r.carearea, r.digest, r.made_from, r.made_at, r.made_by, r.fingerprint.get("structure"),
                        ", ".join(f.get("channels") or []), f.get("norm"), len(f.get("rois") or {}), r.n_tables,
                        r.n_uses))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in RECIPE_COLUMNS})
        return pd.DataFrame.from_records(out, columns=RECIPE_COLUMNS)

    def rename_recipe(self, name: str, new_name: str) -> ImageRecipe:
        """Rename a recipe (its digest and settings do not change). DataError: no such recipe, the new name kept already
        or not a name. [thread]"""
        r = self.recipe(name)
        if r is None:
            raise DataError("There is no recipe named %r." % (name,))
        nm = self._recipe_name(new_name)
        if nm.lower() != r.name.lower() and self._one("SELECT 1 FROM image_recipe WHERE name = ?", (nm,)) is not None:
            raise DataError("A recipe named %r is kept." % nm)
        with self._write() as con:
            con.execute("UPDATE image_recipe SET name = ? WHERE id = ?", (nm, r.id))
        return self.recipe(nm)

    def recipe_users(self, recipe: Union[str, ImageRecipe]) -> Dict[str, List[str]]:
        """Who uses a recipe's digest: {'tables': [names of the csv whose kept feature table carries it],
        'models': [the names registered with `register_digest_use`]}. [any thread]"""
        r = self.recipe(recipe) if isinstance(recipe, str) else recipe
        if r is None:
            raise DataError("There is no recipe named %r." % (recipe,))
        tables = [str(x[0]) for x in self._query(
            "SELECT d.name FROM position_feature p JOIN sem_dataset d ON d.id = p.dataset_id WHERE p.carearea = ? AND "
            "p.fingerprint_digest = ? ORDER BY d.name", (r.carearea, r.digest))]
        models = [str(x[0]) for x in self._query("SELECT used_by FROM recipe_use WHERE digest = ? ORDER BY used_by",
                                                 (r.digest,))]
        return {"tables": tables, "models": models}

    def delete_recipe(self, name: str) -> bool:
        """Delete the recipe `name`, only when no kept feature table carries its digest and no model is registered with
        it (DataError saying which, otherwise). Returns whether one was kept. [thread]"""
        r = self.recipe(name)
        if r is None:
            return False
        use = self.recipe_users(r)
        if use["tables"] or use["models"]:
            raise DataError("The recipe %r cannot be deleted: %s." % (r.name, "; ".join(
                (["the image features of %s carry its digest" % ", ".join(use["tables"][:5]) +
                  (" ..." if len(use["tables"]) > 5 else "")] if use["tables"] else []) +
                (["models use it (%s)" % ", ".join(use["models"][:5]) + (" ..." if len(use["models"]) > 5 else "")]
                 if use["models"] else []))))
        with self._write() as con:
            con.execute("DELETE FROM image_recipe WHERE id = ?", (r.id,))
        return True

    def register_digest_use(self, digest: str, used_by: str, carearea: Optional[str] = None) -> None:
        """Register that `used_by` (a model's name or id as text) uses the fingerprint `digest` (a recipe's or a table's
        own): a recipe with that digest cannot then be deleted. Registering twice is one registration. [thread]"""
        dg = str(digest or "").strip()
        who = str(used_by or "").strip()
        if not dg or not who:
            raise DataError("A digest use names the digest and who uses it.")
        ca = "" if carearea is None else self._roi_carearea(carearea)
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO recipe_use(digest, used_by, carearea, registered_at) VALUES (?, ?, ?, ?)",
                        (dg, who, ca, _now()))

    def unregister_digest_use(self, digest: str, used_by: str) -> bool:
        """Take a registration back (a model deleted). Returns whether one was kept. [thread]"""
        with self._write() as con:
            n = con.execute("DELETE FROM recipe_use WHERE digest = ? AND used_by = ?", (str(digest or "").strip(),
                                                                                       str(used_by or "").strip())).rowcount
        return bool(n)

    def digest_uses(self, digest: Optional[str] = None) -> pd.DataFrame:
        """The registrations (of one digest, or all): columns digest, used_by, carearea, registered_at, recipe (the
        recipe's name with that digest, '' for none). [any thread]"""
        sql, params = "SELECT digest, used_by, carearea, registered_at FROM recipe_use", []
        if digest is not None:
            sql += " WHERE digest = ?"
            params.append(str(digest))
        rows = []
        for dg, who, ca, at in self._query(sql + " ORDER BY digest, used_by", params):
            r = self.recipe_for_digest(dg)
            rows.append((str(dg), str(who), str(ca), str(at), "" if r is None else r.name))
        cols = ["digest", "used_by", "carearea", "registered_at", "recipe"]
        if not rows:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(rows, columns=cols)

    # ---------------------------------------------------------------------------- a recipe put on a csv

    def _as_recipe(self, recipe: Union[str, ImageRecipe]) -> ImageRecipe:
        r = self.recipe(recipe) if isinstance(recipe, str) else recipe
        if r is None:
            raise DataError("There is no recipe named %r." % (recipe,))
        return r

    def _depth_misfit(self, r: ImageRecipe, dataset_id: int) -> Optional[RecipeFit]:
        """A refusing `RecipeFit` (kind 'bit depth') when the images of csv `dataset_id` are not of the depth the recipe
        was made on (or are not of one depth), else None. A recipe made before W12 knows no depth: it fits either."""
        want = fingerprint_depth(r.fingerprint)
        if not want:
            return None
        name = self._csv_name(dataset_id)
        f = r.fingerprint.get("features") or {}
        try:
            have = self._image_depth(dataset_id, r.carearea, list(f.get("channels") or []) + [r.fingerprint.get("channel")])
        except DataError as e:
            return RecipeFit(False, "bit depth", "The images of csv %s are not of one pixel mode (%s): the recipe %r "
                             "cannot be put on it." % (name, e, r.name))
        if have and have != want:
            return RecipeFit(False, "bit depth", "The images of csv %s are %s, the recipe %r was made on %s images: the "
                             "image features would be on another scale; keep another recipe made on %s images." % (
                                 name, have, r.name, want, have))
        return None

    def recipe_fits(self, recipe: Union[str, ImageRecipe], dataset_id: int) -> RecipeFit:
        """Whether `recipe` (its name or the record) can be put on csv `dataset_id`: the csv has the recipe's care area
        and, when the recipe holds ROIs drawn on an image, the csv's images are of that size (the first readable image
        of its folders; a header read). Never raises for a refusal: `ok`, `kind` ('ok', 'carearea', 'image size', 'no
        image') and `words`. [thread]"""
        r = self._as_recipe(recipe)
        try:
            self._csv_carearea(dataset_id, r.carearea)
        except (WorkspaceError, DataError) as e:
            return RecipeFit(False, "carearea", "The recipe %r is of care area %s and csv %s does not have it: %s" % (
                r.name, r.carearea or "(none)", self._csv_name(dataset_id), e))
        bad = self._depth_misfit(r, dataset_id)
        if bad is not None:
            return bad
        rois = r.payload.get("rois")
        want = None if rois is None else tuple(int(v) for v in rois["image_size"])
        if want is None:
            return RecipeFit(True, "ok", "The recipe %r holds no ROIs drawn on an image: any image size fits." % r.name)
        size = self._csv_image_size(dataset_id)
        if size is None:
            return RecipeFit(False, "no image", "The csv %s has no readable image: the recipe %r was drawn on %d x %d "
                             "images, its size cannot be checked." % (self._csv_name(dataset_id), r.name, want[0], want[1]),
                             None, want)
        if tuple(size) != want:
            return RecipeFit(False, "image size", "The images of csv %s are %d x %d, the recipe %r's ROIs were drawn on "
                             "%d x %d images: they would not fall on the same places; draw them on this csv and keep "
                             "another recipe." % (self._csv_name(dataset_id), size[0], size[1], r.name, want[0], want[1]),
                             tuple(size), want)
        return RecipeFit(True, "ok", "The images of csv %s are %d x %d, as the recipe %r's ROIs were drawn on." % (
            self._csv_name(dataset_id), size[0], size[1], r.name), tuple(size), want)

    def apply_recipe(self, recipe: Union[str, ImageRecipe], dataset_id: int, made_by: str = "",
                     replace_roi_set: bool = True) -> RecipeApplied:
        """Put on csv `dataset_id` what the store keeps of `recipe`: its placing ROIs (the kind lines; written only when
        they differ, so a csv that has them keeps their time) and the care area's ROI set (project-wide: one per care
        area, so another kept set is replaced, and kept tables made with it go stale; `replace_roi_set=False` refuses
        instead). The csv's own things (placement, offset, direction, flip, site offsets, proof, images) are not
        touched. What the store cannot hold before the refinement runs (the refine arguments, polarities, norm, channels
        and the check feature) comes back in `RecipeApplied.arguments` (`ImageRecipe.job_arguments()`) for the job.
        DataError (nothing written): `recipe_fits` says no, or the ROI set is another one and `replace_roi_set` is
        False. [thread]"""
        r = self._as_recipe(recipe)
        fit = self.recipe_fits(r, dataset_id)
        if not fit.ok:
            raise DataError(fit.words)
        ca = r.carearea
        want = r.payload["roiset"]
        wd = roiset_digest(want)
        have = self._one("SELECT digest FROM roi_set WHERE carearea = ?", (ca,))
        differs = have is None or str(have[0]) != wd
        replaced = have is not None and differs
        if replaced and not replace_roi_set:
            raise DataError("Care area %s keeps another ROI set than the recipe %r's, and other csv's features stand on "
                            "it: it was not replaced." % (ca or "(none)", r.name))
        # W15-data-choice-print: the csv takes the recipe's placing choice; a feature it lacks refuses, nothing written yet
        want_ch = r.choice()
        if want_ch["by_feature"]:
            have_f = set(str(v) for v in self.structure_features(dataset_id, ca)["feature"])
            if want_ch["by_feature"] not in have_f:
                raise DataError("Csv %s has no feature %s in care area %s, whose positions the recipe %r read: it was not "
                                "put on the csv." % (self._csv_name(dataset_id), want_ch["by_feature"], ca or "(none)", r.name))
        stale = 0
        if differs:
            self.set_roi_set(ca, want, made_by=made_by)
            stale = int(self._one("SELECT COUNT(*) FROM position_feature WHERE carearea = ? AND roiset_digest != ? "
                                  "AND dataset_id != ?", (ca, wd, int(dataset_id)))[0]) if replaced else 0
        cur_ch = self.placing_choice(dataset_id, ca)
        if (cur_ch.by_feature, cur_ch.leave_out_lone and cur_ch.kept) != (want_ch["by_feature"], want_ch["leave_out_lone"]):
            if want_ch["by_feature"] or want_ch["leave_out_lone"]:
                self.set_placing_choice(dataset_id, ca, by_feature=want_ch["by_feature"],
                                        leave_out_lone=want_ch["leave_out_lone"])
            else:
                self.clear_placing_choice(dataset_id, ca)
        rois_set = False
        pr = r.payload.get("rois")
        if pr is not None:
            size = tuple(int(v) for v in pr["image_size"])
            rx = None if pr["x"] is None else tuple(int(v) for v in pr["x"])
            ry = None if pr["y"] is None else tuple(int(v) for v in pr["y"])
            cur = self.rois(dataset_id, ca)
            if cur is None or cur.pair() != (rx, ry) or tuple(cur.image_size) != size:
                self.set_rois(dataset_id, ca, rx, ry, image_size=size, made_by=made_by)
                rois_set = True
            # W15-data-store-say: the csv takes the recipe's say with its ROIs (a recipe made before has none: empty)
            want_say = r.say()
            if self.rois(dataset_id, ca).say() != want_say:
                self.set_say(dataset_id, ca, **want_say)
        rois_words = ("its placing ROIs written" if rois_set else
                      "the placing ROIs were already its own" if pr is not None else "no placing ROIs to write")
        set_words = ("the care area's ROI set replaced (%d kept tables of other csv are stale now)" % stale if replaced
                     else "the care area's ROI set written" if differs else "the care area's ROI set was already its own")
        words = "Recipe %r put on csv %s (care area %s): %s; %s." % (r.name, self._csv_name(dataset_id), ca or "(none)",
                                                                    rois_words, set_words)
        return RecipeApplied(int(dataset_id), ca, r.name, r.digest, rois_set, replaced, stale, r.job_arguments(), words)

    def recipe_holds(self, recipe: Union[str, ImageRecipe], dataset_id: int) -> RecipeHolds:
        """Whether csv `dataset_id` already holds the recipe's features: a kept table in the recipe's care area that holds
        (not stale) and carries the recipe's digest: then nothing needs computing. Otherwise `kind` says why: 'none' (no
        table), 'before' (kept before fingerprints), 'stale' (its own reason), 'other' (another digest, `differences`
        in words: the recipe's settings 'in the recipe', the csv's 'on the csv'). [thread]"""
        r = self._as_recipe(recipe)
        ca = self._csv_carearea(dataset_id, r.carearea)
        name = self._csv_name(dataset_id)
        t = self._pf_row(dataset_id, ca)
        if t is None:
            return RecipeHolds(False, "none", "Csv %s keeps no image features in care area %s." % (name, ca or "(none)"))
        if not t.fingerprint_digest:
            return RecipeHolds(False, "before", "The image features of csv %s were kept before fingerprints existed: their "
                               "settings are not known." % name)
        if t.fingerprint_digest != r.digest and not fingerprints_agree(r.fingerprint, t.fingerprint):
            d = differences(r.fingerprint, t.fingerprint, "in the recipe", "on the csv")
            return RecipeHolds(False, "other", "The image features of csv %s were made under other settings than the "
                               "recipe %r: %s." % (name, r.name, "; ".join(d) or "they differ"), d)
        if t.stale:
            return RecipeHolds(False, "stale", t.words)
        return RecipeHolds(True, "ok", "Csv %s already holds the features of the recipe %r (%d features, made %s)." % (
            name, r.name, len(t.columns), t.set_at))

    # -------------------------------------------------------------------------------------- the per-site gate

    def _skipped_now(self, dataset_id: int, ca: str) -> Dict[int, str]:
        return {int(s): str(w) for s, w in self._query(
            "SELECT site, reason FROM site_gate WHERE dataset_id = ? AND carearea = ? AND verdict = 'skipped' "
            "ORDER BY site", (int(dataset_id), ca))}

    def _proof_time(self, dataset_id: int, ca: str) -> str:
        st = self._proof_status(int(dataset_id), ca)
        return "" if st.proof is None else str(st.proof.accepted_at)

    def _gate_stale(self, dataset_id: int, ca: str) -> str:
        """'' or why the kept per-site gate stands on another proof than the one kept now."""
        then = {str(r[0]) for r in self._query("SELECT DISTINCT proof_at FROM site_gate WHERE dataset_id = ? AND "
                                               "carearea = ?", (int(dataset_id), ca))}
        then.discard("")
        if not then:
            return ""
        now = self._proof_time(dataset_id, ca)
        if now in then and len(then) == 1:
            return ""
        return ("the pooled proof of care area %s was accepted at %s, the gate was made on the one of %s: run the gate "
                "again" % (ca or "(none)", now or "no time (none kept)", ", ".join(sorted(then))))

    def _skipped_for_store(self, dataset_id: int, ca: str) -> Dict[int, str]:
        why = self._gate_stale(dataset_id, ca)
        if why:
            raise DataError("The per-site gate of care area %s stands on an older proof: %s." % (ca or "(none)", why))
        return self._skipped_now(dataset_id, ca)

    @staticmethod
    def _gate_row(g, site_default=None):
        site = _get(g, "site", site_default)
        try:
            site = int(site)
        except (TypeError, ValueError):
            raise DataError("A gate row names its site (a whole number), not %r." % (site,))
        verdict = _get(g, "verdict", None)
        if verdict is None:
            p = _get(g, "passed", None)
            if p is None:
                raise DataError("Site %d: the gate row has a verdict ('passed' or 'skipped') or `passed`." % site)
            verdict = "passed" if p else "skipped"
        verdict = str(verdict).strip().lower()
        if verdict not in VERDICTS:
            raise DataError("Site %d: the verdict is 'passed' or 'skipped', not %r." % (site, verdict))
        reason = str(_get(g, "reason", "") or "").strip()
        if verdict == "skipped" and not reason:
            raise DataError("Site %d: a skipped site gives its reason in words." % site)
        by = str(_get(g, "decided_by", "gate") or "gate").strip().lower()
        if by not in DECIDED_BY:
            raise DataError("Site %d: decided_by is 'gate' or 'user', not %r." % (site, by))
        return (site, verdict, reason, _opt_float(_get(g, "score")), _opt_float(_get(g, "chance")), _opt_int(_get(g, "n")),
                _opt_int(_get(g, "lines_found")), _opt_int(_get(g, "lines_asked")), by)

    def set_site_gates(self, dataset_id: int, carearea: Optional[str], gates: Sequence, made_by: str = "") -> pd.DataFrame:
        """Keep the per-site verdicts of csv `dataset_id` in care area `carearea` (None: its only one), beside the csv's
        pooled proof (which stays the first gate), replacing every verdict kept for that csv and care area. `gates`: one
        mapping or object per site with `site`, `verdict` ('passed' | 'skipped'; or `passed`, a bool), `reason` (words;
        needed for a skipped site), `score`, `chance`, `n`, `lines_found`, `lines_asked` (numbers, None when not
        measured) and `decided_by` ('gate' by default, or 'user'). Each is kept with the time of the proof it stands on:
        a feature table is kept only while that proof is the one kept (`set_position_features` says it otherwise), and a
        table made before goes stale when the set of skipped sites changes. DataError: a site the csv has no rows of in
        the care area, a site twice, a verdict or decided_by not one of the words, a skipped site without a reason.
        Returns `site_gates`. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        rows = [self._gate_row(g) for g in list(gates)]
        sites = [r[0] for r in rows]
        if len(set(sites)) != len(sites):
            raise DataError("Site %d is in the gate twice." % next(s for s in sites if sites.count(s) > 1))
        have = {s for s, areas in self._site_careareas(int(dataset_id)).items() if ca in areas}
        bad = [s for s in sites if s not in have]
        if bad:
            raise DataError("The csv has no row of site%s %s in care area %s." % ("s" if len(bad) > 1 else "",
                                                                                 ", ".join(str(s) for s in bad[:6]),
                                                                                 ca or "(none)"))
        proof_at, at = self._proof_time(dataset_id, ca), _now()
        with self._write() as con:
            con.execute("DELETE FROM site_gate WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
            con.executemany("INSERT INTO site_gate(dataset_id, carearea, site, verdict, reason, score, chance, n, "
                            "lines_found, lines_asked, decided_by, proof_at, made_by, set_at) VALUES "
                            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            [(int(dataset_id), ca) + r + (proof_at, str(made_by or ""), at) for r in rows])
        return self.site_gates(dataset_id, ca)

    def set_site_verdict(self, dataset_id: int, site: int, verdict: str, reason: str = "",
                         carearea: Optional[str] = None, decided_by: str = "user", made_by: str = "") -> pd.DataFrame:
        """Set one site's verdict (the user lets a skipped site pass, or skips one the gate passed), keeping its
        numbers when it has a row; `decided_by` 'user' by default. Returns `site_gates`. Same refusals as
        `set_site_gates`. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        old = {int(r[0]): r for r in self._query("SELECT " + _GATE_COLS + " FROM site_gate WHERE dataset_id = ? AND "
                                                 "carearea = ?", (int(dataset_id), ca))}
        prev = old.get(int(site))
        g = {"site": site, "verdict": verdict, "reason": reason, "decided_by": decided_by}
        if prev is not None:
            g.update(score=prev[3], chance=prev[4], n=prev[5], lines_found=prev[6], lines_asked=prev[7])
        new = self._gate_row(g)
        have = {s for s, areas in self._site_careareas(int(dataset_id)).items() if ca in areas}
        if new[0] not in have:
            raise DataError("The csv has no row of site %d in care area %s." % (new[0], ca or "(none)"))
        proof_at = self._proof_time(dataset_id, ca)
        if old and self._gate_stale(dataset_id, ca):
            raise DataError("The per-site gate of care area %s stands on an older proof: run the gate again." % (
                ca or "(none)"))
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO site_gate(dataset_id, carearea, site, verdict, reason, score, chance, n, "
                        "lines_found, lines_asked, decided_by, proof_at, made_by, set_at) VALUES "
                        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(dataset_id), ca) + new + (proof_at, str(made_by or ""), _now()))
        return self.site_gates(dataset_id, ca)

    def site_gates(self, dataset_id: int, carearea: Optional[str] = None) -> pd.DataFrame:
        """The per-site verdicts kept for csv `dataset_id` in care area `carearea` (None: its only one), one row per site:
        columns GATE_COLUMNS = site, verdict ('passed' | 'skipped'), reason, score, chance, n, lines_found, lines_asked,
        decided_by ('gate' | 'user'), set_at, stale ('' or why the gate stands on another proof than the one kept now).
        attrs: carearea, words (one sentence: how many sites are skipped and why), skipped {site: reason}. An empty
        frame (with the columns) when none is kept. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        why = self._gate_stale(dataset_id, ca)
        rows = [(int(r[0]), str(r[1]), str(r[2]), r[3], r[4], r[5], r[6], r[7], str(r[8]), str(r[10]), why)
                for r in self._query("SELECT " + _GATE_COLS + " FROM site_gate WHERE dataset_id = ? AND carearea = ? "
                                     "ORDER BY site", (int(dataset_id), ca))]
        if not rows:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in GATE_COLUMNS})
        else:
            out = pd.DataFrame.from_records(rows, columns=GATE_COLUMNS)
        out.attrs.update({"carearea": ca, "skipped": {int(r[0]): r[2] for r in rows if r[1] == "skipped"},
                          "words": verdict_words([{"site": r[0], "verdict": r[1], "reason": r[2]} for r in rows]) +
                          ((" Stale: %s." % why) if why else "")})
        return out

    def skipped_sites(self, dataset_id: int, carearea: Optional[str] = None) -> Dict[int, str]:
        """{site: reason} of the sites the kept per-site gate skips (empty: none kept or none skipped). [any thread]"""
        return self._skipped_now(dataset_id, self._csv_carearea(dataset_id, carearea))

    def clear_site_gates(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Remove the per-site verdicts of csv `dataset_id` and care area `carearea`; a kept feature table that left sites
        out goes stale (the same gate put back makes it hold). Returns whether any was kept. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM site_gate WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca)).rowcount
        return bool(n)

    def missing_image_gates(self, dataset_id: int, carearea: Optional[str], channel: str) -> List[Dict[str, Any]]:
        """Gate rows (mappings for `set_site_gates`, decided_by 'gate', verdict 'skipped') for the sites of csv
        `dataset_id` in care area `carearea` that have no image of `channel` in the csv's image folders: for the derived
        channel sumExternal, a site that lacks one of its four Topography files has no SumEx (the others stay). The
        caller merges them with its own verdicts. [thread]"""
        from .images import DERIVED_CHANNELS, SUM_EXTERNAL_OF
        ca = self._csv_carearea(dataset_id, carearea)
        sites = sorted(s for s, areas in self._site_careareas(int(dataset_id)).items() if ca in areas)
        imgs = self._site_image_rows(int(dataset_id), sites)
        out = []
        for s in sites:                                                         # a loop over the sites
            rows = imgs.get(s, [])
            if channel in DERIVED_CHANNELS:
                files = pd.DataFrame({"channel": [c for c, _ in rows], "path": [p for _, p in rows]})
                got, missing, note = self._sum_external_files(files, s)
                if got is not None:
                    continue
                reason = ("no %s: the %s image of site %d is missing" % (channel, ", ".join(missing), s) if missing
                          else note)
            else:
                if self._channel_paths(rows, channel, s):
                    continue
                reason = "no %s image of site %d" % (channel, s)
            out.append({"site": s, "verdict": "skipped", "reason": reason, "decided_by": "gate"})
        return out

    # ------------------------------------------------------------------------- what a model needs at prediction

    def _fingerprint_of_digest(self, digest: str) -> Dict[str, Any]:
        """A fingerprint kept under `digest` (a recipe's, else a kept table's), {} when none is found."""
        r = self.recipe_for_digest(digest)
        if r is not None:
            return r.fingerprint
        row = self._one("SELECT fingerprint_json FROM position_feature WHERE fingerprint_digest = ? LIMIT 1", (str(digest),))
        return from_text(row[0]) if row is not None else {}

    def features_ready(self, dataset_id: int, carearea: Optional[str], features: Sequence[str], digest: str = "",
                       fingerprint: Optional[Mapping] = None) -> FeatureCheck:
        """`_features_ready` (below) with `pixel_mode`: the pixel mode of the csv's kept image features ('' when unknown). [thread]"""
        out = self._features_ready(dataset_id, carearea, features, digest, fingerprint)
        t = self._pf_row(dataset_id, self._csv_carearea(dataset_id, carearea))
        out.pixel_mode = "" if t is None else fingerprint_depth(t.fingerprint)
        return out

    def _features_ready(self, dataset_id: int, carearea: Optional[str], features: Sequence[str], digest: str = "",
                        fingerprint: Optional[Mapping] = None) -> FeatureCheck:
        """What a model needs at prediction: whether csv `dataset_id` holds the IMG_ features `features` in care area
        `carearea` (None: its only one) made under the fingerprint `digest` the model was trained under (`fingerprint`:
        the model's own copy of it, for the words; else found through a recipe or a table with that digest). `ok` or
        `kind` + `words`: 'no features' (none kept, or not these names: `missing`), 'before' (kept before fingerprints
        existed), 'other fingerprint' (`differences` in words, the model's settings 'there', the csv's 'here'), 'stale' (the
        table's own reason), 'unchecked' (ok: the model carries no digest, said). `left_out` {site: reason}: the sites
        the kept table has no rows for (also when ok). [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        name, area = self._csv_name(dataset_id), ca or "(none)"
        want = [str(f) for f in features]
        t = self._pf_row(dataset_id, ca)
        if t is None:
            return FeatureCheck(False, "no features", "Csv %s keeps no image features in care area %s: %s." % (
                name, area, ", ".join(want[:4]) + (" ..." if len(want) > 4 else "")), int(dataset_id), ca,
                missing=want)
        miss = [f for f in want if f not in t.columns]
        left = dict(t.skipped)
        if miss:
            return FeatureCheck(False, "no features", "Csv %s keeps no image feature %s in care area %s (it keeps %d "
                                "others)." % (name, ", ".join(miss[:4]) + (" ..." if len(miss) > 4 else ""), area,
                                              len(t.columns)), int(dataset_id), ca, missing=miss, left_out=left)
        dg = str(digest or "")
        if dg and not t.fingerprint_digest:
            return FeatureCheck(False, "before", "The image features of csv %s were kept before fingerprints existed: "
                                "they cannot be shown to be made like the model's; compute them again." % name,
                                int(dataset_id), ca, left_out=left)
        there = None
        if dg and dg != t.fingerprint_digest:
            there = dict(fingerprint) if fingerprint else self._fingerprint_of_digest(dg)
            if there:
                agree = fingerprints_agree(there, t.fingerprint)
            else:       # the model's settings are not kept: a digest made before W12 is the table's without its depth
                agree = dg == fingerprint_digest(strip_depth(t.fingerprint)) and bool(fingerprint_depth(t.fingerprint))
        else:
            agree = True
        if not agree:
            d = differences(there, t.fingerprint, "in the model", "on csv %s" % name) if there else []
            extra = (" They are also stale: %s." % t.stale) if t.stale else ""
            return FeatureCheck(False, "other fingerprint", "The image features of csv %s were made under other settings "
                                "(%s) than the model's (%s): %s.%s" % (
                                    name, t.fingerprint_digest, dg, "; ".join(d) if d else "the model's settings are not "
                                    "kept here, so the differences cannot be named", extra),
                                int(dataset_id), ca, d, left_out=left)
        if t.stale:
            return FeatureCheck(False, "stale", t.words, int(dataset_id), ca, left_out=left)
        if not dg:
            return FeatureCheck(True, "unchecked", "The model carries no fingerprint: whether the image features of csv "
                                "%s were made under the same settings cannot be checked." % name, int(dataset_id), ca,
                                left_out=left)
        gone = (" %d sites are left out by the per-site gate (%s)." % (len(left), "; ".join(
            "site %d: %s" % (s, w) for s, w in sorted(left.items())[:4]))) if left else ""
        if dg != t.fingerprint_digest:      # they agree only because one side keeps no bit depth
            gone += " Bit depth unknown: %s." % ("the model was made before the images' depth was kept"
                                                 if fingerprint_depth(t.fingerprint) else
                                                 "the image features were kept before the images' depth was")
        return FeatureCheck(True, "ok", "The image features of csv %s were made under the model's settings (%s).%s" % (
            name, dg, gone), int(dataset_id), ca, left_out=left)

    def fingerprint_agreement(self, dataset_ids: Sequence[int], carearea: Optional[str] = None,
                              features: Optional[Sequence[str]] = None) -> FingerprintAgreement:
        """Whether the csv `dataset_ids` hold their image features (those named in `features`, else any) under one
        digest, for a training that must not mix settings: `ok` and `digest`, else `words` naming the csv that differ
        and what differs from the first csv's. A csv with no table (or without the names) is 'none', one kept before
        fingerprints 'before', one that does not hold 'stale'. [thread]"""
        kinds, digs, fps, names = {}, {}, {}, {}
        for did in [int(d) for d in dataset_ids]:                                # a loop over the csv
            ca = self._csv_carearea(did, carearea)
            names[did] = self._csv_name(did)
            t = self._pf_row(did, ca)
            if t is None or (features is not None and any(f not in t.columns for f in features)):
                kinds[did] = "none"
            elif not t.fingerprint_digest:
                kinds[did] = "before"
            elif t.stale:
                kinds[did] = "stale"
            else:
                kinds[did] = "ok"
                digs[did], fps[did] = t.fingerprint_digest, t.fingerprint
        bad = [d for d, k in kinds.items() if k != "ok"]
        parts = []
        if bad:
            what = {"none": "keep no such image features", "before": "kept theirs before fingerprints existed",
                    "stale": "have image features that no longer hold"}
            for k in ("none", "before", "stale"):
                who = [names[d] for d in bad if kinds[d] == k]
                if who:
                    parts.append("csv %s %s" % (", ".join(who[:5]) + (" ..." if len(who) > 5 else ""), what[k]))
        ok_ids = [d for d in kinds if kinds[d] == "ok"]
        first = ok_ids[0] if ok_ids else None
        for d in ok_ids:                    # the first that knows its bit depth is the one the others are compared to
            if fingerprint_depth(fps[d]):
                first = d
                break
        unknown = [names[d] for d in ok_ids if not fingerprint_depth(fps[d])] if any(
            fingerprint_depth(fps[d]) for d in ok_ids) else []
        if first is not None:
            other = [d for d in ok_ids if d != first and not fingerprints_agree(fps[first], fps[d])]
            for d in other:
                parts.append("csv %s was made under other settings than csv %s: %s" % (
                    names[d], names[first], "; ".join(differences(fps[first], fps[d], "on " + names[first],
                                                                  "on " + names[d])) or "they differ"))
        if not parts and first is not None:
            return FingerprintAgreement(True, digs[first], kinds, "All %d csv hold their image features under one "
                                        "digest (%s).%s" % (len(kinds), digs[first], (
                                            " Bit depth unknown for csv %s (kept before the images' depth was)." % (
                                                ", ".join(unknown[:5]) + (" ..." if len(unknown) > 5 else ""))
                                            if unknown else "")), fingerprint_depth(fps[first]))
        return FingerprintAgreement(False, "", kinds, "; ".join(parts) + "." if parts else "No csv given.")
