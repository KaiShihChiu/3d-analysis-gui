"""The workspace: a folder with the sqlite registry and the caches (contracts 1.8, architecture.md section 3).

One connection per thread (threading.local), WAL, busy timeout 5000 ms. Every write is one transaction
opened with BEGIN IMMEDIATE, so two writers wait for each other instead of failing on a lock upgrade."""
import datetime
import hashlib
import json
import math
import os
import pickle
import re
import sqlite3
import threading
import warnings
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .align import AlignmentSpec, resolve_alignments
from .tembyrow import TemRows, tem_on_rows
from .cache import atomic_pickle, load_sem_cached, table_cache_key
from .collfacts import COLLECTION_FACTS_VERSION, CollectionFacts, CollectionPlan, build_collection_facts
from PIL import Image

from .errors import Cancelled, DataError, ProgressThrottle, WorkspaceError, check_cancel
from .features import (FLAT_SHARE, GAP_RULE, GROUP_SHARE, LOCAL_FRAME, MEDIAN_RATIO, SPLIT_RATIO, WEAK_SPLIT_RATIO,
                       _combine_members, _member_labels, _slope_safe, add_local_coords, features_in_carearea, is_layout_note,
                       is_rider, location_groups, own_features, position_grid, rider_flags)
from .images import (DERIVED_CHANNELS, IMAGE_EXTENSIONS, ImageFile, SUM_EXTERNAL, SUM_EXTERNAL_OF, ImagePattern,
                     _builtin_channel, _ChannelSpelling, both_detector_words, channel_order, check_image_pattern,
                     derived_key, guess_wafer_from_path, image_pixel_size, load_image_array, mean_of_images,
                     parse_image_name, path_parts)
from .placement import Placement, ScaleProposal, place, position_pitch, scale_candidates, site_centre, unit_nm_of
from .recipe import canonical, fingerprint_digest, from_text, skipped_words
from .recipestore import (IMAGE_RECIPE_TABLE, RECIPE_USE_TABLE, SITE_GATE_TABLE, RecipeMixin)
from .posfeat import (BLOBS as PF_BLOBS, POSFEAT_STORE_VERSION, POSITION_SET_COLUMNS, ROI_SET_COLUMNS, RoiSetRecord,
                      StoredPositionFeatures, features_request, held_words, pack as pf_pack, refused_words,
                      roiset_digest, roiset_request, stale_words as pf_stale_words, table_digest, unpack as pf_unpack)
from .refined import (BLOBS, LEVEL2_BLOBS, LINES_ARGS, LINES_BLOBS, POINTS, REFINED_VERSION, RefinedPoints, RefinedSite, aligned, digest,
                      lines_info, other_moves, pack, point_digest, refine_request, unpack)
from .direction import DirectionRecord, direction_request, scores_of
from .rois import (PlacingChoice, RoiProposal, RoiRecord, changed_words as roi_changed_words, held_words as roi_held_words, roi_from,
                   roi_json, roi_of, say_empty, say_from, say_json, say_of, size_of, text_of as text_of_roi)
from .proof import (ACCEPTED_BY, PROOF_VERSION, PlacementProof, ProofStatus, accepted_words, changed_fields,
                    none_words, proof_request, same_way, stale_words)
from .schema import (DATASET, IMG_DX, IMG_DY, MOVE_FEATURES, WAFER_BY, WAFERID_CSV)
from .rows import (WHERE_ATTR, cells_in, check_facts_where, filter_rows, where_json, where_key, where_of, where_sets,
                   where_words)
from ._csvio import read_head
from .schema import (CAREAREA, COL, DIE_KEYS, KEY_COLUMNS, LOTID, ORD, RELATIVEID, ROW, SITE, WAFERRADIUS, WAFERXREL, WAFERYREL, SOURCE, SOURCEID, SRCROW, STRUCTURE, TEM,
                     WAFERID, XINDEX, XLOCAL, YINDEX, YLOCAL, ColumnRoles, NameMap, map_text, natural_key, normalize_carearea,
                     normalize_number_text, normalize_wafer_text, sort_careareas, to_float)
from .tem import LONG_COLUMNS, dataset_cells, format_die_label
from .semcsv import SemTable, _check_roles, rename_features, sniff_csv
from .errors import SemCsvError
from .labels import CsvLabels, clean_label, label_clash

SCHEMA_VERSION = "17"  # 17 (W14-data-rows-level2): `refine_site` gains the blob `level2_px` (the level-2 points the refined ones
#                       started from, n x 2 float64; empty on every site stored before: read back as NaN), added in place.
#                       Not in the set's digest and REFINED_VERSION is unchanged: no old set goes stale
#                       16 (W11-data-recipe, D-58): `position_feature` gains `fingerprint_json` / `fingerprint_digest` ('' on every
#                       table kept before: "no fingerprint") and `skipped_json` ('{}'), added in place; tables `image_recipe`
#                       (a named fingerprint per care area), `recipe_use` (models that use a digest) and `site_gate` (the
#                       per-site verdicts of a csv and care area). Nothing older changes
#                       15 (W10-data-rois, D-57, E-544): table `lines_roi` (the two placing ROIs per SEM csv and care area), one
#                       new table, nothing older changes
#                       14 (W10-data-two-points, D-57, E-541): `refine_set` gains `structure` ('grid' on every row stored
#                       before), `point` (the point in use of the kind lines: 'peak' | 'centre', '' for a grid set) and
#                       `lines_json` (the lines sentence and numbers); `refine_site` gains the blobs `peak_px`, `centre_px`,
#                       `line_kind`, `amp`, `alt_move_px`, `alt_move_units` (empty on a grid site); table `lines_direction`
#                       (per SEM csv and care area: the direction of the axes, decided once for every site). Columns added
#                       in place (constant defaults), one new table: every older row and key is kept
#                       13 (W8-data-pos-features, D-50 part C): tables `roi_set` (one ROI set per care area of the
#                       project, its dict as builder-ml's RoiSet.to_dict() gives it and its digest) and
#                       `position_feature` (per SEM csv and care area: the image features at the positions, float64
#                       bytes, with what they stood on: signature, ROI set digest, channels, norm, refined set digest,
#                       placement, site offsets, image file stamps per site and channel, the proof's time); column
#                       `unit_nm` of `placement` (nm per csv unit, NULL: not known; added in place). Nothing else changes
#                       12 (W8-data-placement-proof, D-51): table `placement_proof` (per SEM csv and care area: the
#                       accepted proof of its placement: check feature, channel, r, chance, n, ROI, norm, the map's
#                       flip and margin, who and when, and what it stood on: placement, site offsets, the csv's
#                       and the scored images' stamps, the refined set read); a new table only (CREATE TABLE IF NOT
#                       EXISTS on an older workspace, nothing else changes)
#                       11 (W8-data-refined-store, D-53): tables `refine_set` (per SEM csv, care area and channel:
#                       the best point, the placement the points stand on, who, when, the format version, the digest
#                       of the arrays) and `refine_site` (per site: its positions' SRCROW, refined pixel, move in
#                       pixels and csv units, match, found as bytes; the site's own offset and image file stamps);
#                       new tables only (CREATE TABLE IF NOT EXISTS on an older workspace, nothing else changes)
#                       10 (W8-data-placement, D-50 step 2): tables `placement` (per SEM csv and care area: scale x
#                       and y in pixels per csv unit, rotation, flip, offset of the site's centre from the image's
#                       centre, who and when) and `placement_site` (a site's own offset); new tables only (made by
#                       CREATE TABLE IF NOT EXISTS on an older workspace, nothing else changes)
#                       9 (W8-data-image-link, D-50): columns `dataset_id` (the SEM csv an image folder belongs to,
#                       NULL for none) and `dataset_source` ('none', 'path': proposed from the folder's lot and wafer,
#                       'user': set by hand, never replaced by a scan) of image_folder; added in place, NULL and
#                       'none' on every row stored before, then proposed as a scan would
#                       8 (W7-data-csv-label, D-49): column `label` of sem_dataset (the csv's display name, NULL for
#                       none; added in place, NULL on every row stored before). Display only: no load, key or cache
#                       reads it.
#                       7 (W6-data-scope-rows, D-48): column `where_json` of alignment, project_alignment and
#                       alignment_series (the condition the record was made under; '' on the rows stored before,
#                       as for every row), added in place
#                       6 (W5, D-41..D-46): tem_value.dataset in its key (table rebuilt), sem_collection.wafer_by
#                       (added, 'dataset' on the rows stored before: D-45), alignment_series (new table)
#                       2 (W2f): file kind 'image_unmatched' and kind_source; image channel free, detector
#                       3 (W3, D-25): sem_collection and sem_collection_member (new tables only)
#                       4 (W3, D-32): main_feature; column `feature` of alignment and project_alignment
#                       5 (W3, D-33): column `roles_source` of sem_dataset: 'scan' (proposed from the first
#                       rows; the load decides over the whole file) or 'user' (kept as set); NULL on a row
#                       stored before, told apart at its first load (`_roles_hand_set`)
ALL_SEM = 0           # the built-in collection: every SEM csv of the project (contracts 1.8, D-25)
ALL_SEM_NAME = "All SEM csv"
MAX_LISTED = 5        # dies named in one tem_coverage note
BATCH = 500
CSV_EXT = (".csv",)
IMAGE_EXT = tuple(IMAGE_EXTENSIONS)
USER_KINDS = ("sem_csv", "tem_csv", "other_csv")

FILE_TABLE = """CREATE TABLE IF NOT EXISTS file (
  id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id) ON DELETE CASCADE,
  path TEXT NOT NULL UNIQUE, folder TEXT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('sem_csv','tem_csv','image','image_unmatched','other_csv')),
  size INTEGER NOT NULL, mtime REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','missing','error')), error TEXT,
  kind_source TEXT NOT NULL DEFAULT 'scan' CHECK (kind_source IN ('scan','user')))"""
IMAGE_TABLE = """CREATE TABLE IF NOT EXISTS image (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  channel TEXT NOT NULL, site INTEGER NOT NULL, detector TEXT NOT NULL DEFAULT '')"""
# schema 3 (D-27): an alignment belongs to a care area (one landing energy); '?' marks a row stored before
# care areas were kept apart whose csv had several (listed, never resolved)
ALIGNMENT_TABLE = """CREATE TABLE IF NOT EXISTS alignment (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  sem_dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  carearea TEXT NOT NULL DEFAULT '', group_key TEXT NOT NULL, wafer_key TEXT NOT NULL DEFAULT '',
  spec_json TEXT NOT NULL, score_json TEXT, source TEXT NOT NULL CHECK (source IN ('auto','user')),
  updated_at TEXT NOT NULL, feature TEXT NOT NULL DEFAULT '', where_json TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (tem_dataset_id, sem_dataset_id, carearea, group_key, wafer_key))"""
PROJECT_ALIGNMENT_TABLE = """CREATE TABLE IF NOT EXISTS project_alignment (
  carearea TEXT NOT NULL DEFAULT '', group_key TEXT NOT NULL, spec_json TEXT NOT NULL,
  features_json TEXT NOT NULL, score_json TEXT,
  source TEXT NOT NULL CHECK (source IN ('auto','user')), updated_at TEXT NOT NULL,
  feature TEXT NOT NULL DEFAULT '', where_json TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (carearea, group_key))"""
# schema 4 (D-32): the feature an alignment was found with ('' for a pooled search) is the column `feature`
# of both tables above (added by ALTER TABLE to a schema 3 workspace); the main feature per TEM dataset and
# care area
MAIN_FEATURE_TABLE = """CREATE TABLE IF NOT EXISTS main_feature (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  carearea TEXT NOT NULL DEFAULT '', feature TEXT NOT NULL, set_at TEXT NOT NULL,
  PRIMARY KEY (tem_dataset_id, carearea))"""
UNKNOWN_CAREAREA = "?"
# schema 6 (D-42, D-46): a TEM value may name the SEM csv dataset it belongs to ('' for none); the name is in the
# key, so two csv of one lot and wafer keep their own values of a die (an older table is rebuilt, rows kept)
TEM_VALUE_TABLE = """CREATE TABLE IF NOT EXISTS tem_value (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  wafer_id INTEGER NOT NULL REFERENCES wafer(id), xindex INTEGER NOT NULL, yindex INTEGER NOT NULL,
  structure TEXT NOT NULL, value REAL NOT NULL, dataset TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (tem_dataset_id, wafer_id, xindex, yindex, structure, dataset))"""
# schema 6 (D-43): the series choice of the alignment search per TEM dataset and care area (axis 'row' or 'col',
# idx NULL for every series of the axis); no row is Auto
ALIGNMENT_SERIES_TABLE = """CREATE TABLE IF NOT EXISTS alignment_series (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  carearea TEXT NOT NULL DEFAULT '', axis TEXT NOT NULL CHECK (axis IN ('row','col')), idx INTEGER,
  set_at TEXT NOT NULL, where_json TEXT NOT NULL DEFAULT '', PRIMARY KEY (tem_dataset_id, carearea))"""
ALL_SEM_WAFER_BY = "all_sem_wafer_by"   # meta key: ALL_SEM's wafer_by (D-45)
# schema 9 (D-50): the SEM csv an image folder belongs to and how it came to it (added in place to an older table)
FOLDER_CSV_COLUMNS = ("dataset_id INTEGER REFERENCES sem_dataset(id) ON DELETE SET NULL",
                      "dataset_source TEXT NOT NULL DEFAULT 'none' CHECK (dataset_source IN ('none','path','user'))")
FOLDER_SOURCES = ("none", "path", "user")
LISTED_SITES = 20          # folder_coverage lists at most this many sites per list
# schema 10 (D-50 step 2, W8-data-placement): a placement per SEM csv and care area (semlab.data.placement: offset_x,
# offset_y from the image's centre to the site's centre, pixels), and a site's own offset added to it
PLACEMENT_TABLE = """CREATE TABLE IF NOT EXISTS placement (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  scale_x REAL NOT NULL, scale_y REAL NOT NULL, rotation REAL NOT NULL DEFAULT 0,
  flip TEXT NOT NULL DEFAULT 'none' CHECK (flip IN ('none','x','y')),
  offset_x REAL NOT NULL DEFAULT 0, offset_y REAL NOT NULL DEFAULT 0,
  set_by TEXT NOT NULL DEFAULT 'user', set_at TEXT NOT NULL, unit_nm REAL, PRIMARY KEY (dataset_id, carearea))"""
PLACEMENT_SITE_TABLE = """CREATE TABLE IF NOT EXISTS placement_site (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  site INTEGER NOT NULL, offset_x REAL NOT NULL, offset_y REAL NOT NULL,
  set_by TEXT NOT NULL DEFAULT 'user', set_at TEXT NOT NULL, PRIMARY KEY (dataset_id, carearea, site))"""
DERIVED_FOLDER = "derived"   # under the workspace's cache folder: derived channels (sumExternal); only the .npy of before (W11-data-sumex-size)
SUMEX_FOLDER = "sumex"       # under DERIVED_FOLDER (W11): <key>/SumEx_Site_<N>.tiff, the mean as an image file too
SUMEX_FILE = "SumEx_Site_%d.tiff"
SUMEX_COMPRESSION = "tiff_lzw"   # lossless, float32 round trip tested; see Workspace._save_sumex
PLACED_COLUMNS = ["image_x", "image_y"]   # placed_site's pixel columns (col, row of pixel centres)
# schema 11 (D-53, W8-data-refined-store): the refined points of a csv's positions per csv, care area and channel
# (semlab.data.refined): the set (the best point it was found with, the placement it stands on, who and when, the
# digest of its arrays) and per site its arrays (bytes: float64 / int64 / one byte per `found`, to the last bit),
# the site's own offset it stood on and its image files' stamps (path, size, mtime_ns)
REFINE_SET_TABLE = """CREATE TABLE IF NOT EXISTS refine_set (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL, best_col REAL NOT NULL, best_row REAL NOT NULL, placement_json TEXT NOT NULL,
  made_by TEXT NOT NULL DEFAULT '', version TEXT NOT NULL, set_at TEXT NOT NULL, digest TEXT NOT NULL,
  info_json TEXT NOT NULL DEFAULT '{}', structure TEXT NOT NULL DEFAULT 'grid', point TEXT NOT NULL DEFAULT '',
  lines_json TEXT NOT NULL DEFAULT '{}', UNIQUE (dataset_id, carearea, channel))"""
REFINE_SITE_TABLE = """CREATE TABLE IF NOT EXISTS refine_site (
  set_id INTEGER NOT NULL REFERENCES refine_set(id) ON DELETE CASCADE, site INTEGER NOT NULL, n INTEGER NOT NULL,
  offset_x REAL NOT NULL, offset_y REAL NOT NULL, files_json TEXT NOT NULL,
  srcrow BLOB NOT NULL, refined_px BLOB NOT NULL, move_px BLOB NOT NULL, move_units BLOB NOT NULL,
  match BLOB NOT NULL, found BLOB NOT NULL, peak_px BLOB NOT NULL DEFAULT x'', centre_px BLOB NOT NULL DEFAULT x'',
  line_kind BLOB NOT NULL DEFAULT x'', amp BLOB NOT NULL DEFAULT x'', alt_move_px BLOB NOT NULL DEFAULT x'',
  alt_move_units BLOB NOT NULL DEFAULT x'', level2_px BLOB NOT NULL DEFAULT x'', PRIMARY KEY (set_id, site))"""
# schema 14 (D-57, W10-data-two-points): the direction of a csv's axes against its image, one per SEM csv and care area
# (semlab.data.direction); scores_json [[sign_y, sign_x, |r|, chance]]
LINES_DIRECTION_TABLE = """CREATE TABLE IF NOT EXISTS lines_direction (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  sign_y REAL NOT NULL, sign_x REAL NOT NULL, decided_y INTEGER NOT NULL, decided_x INTEGER NOT NULL,
  decided_by TEXT NOT NULL, scores_json TEXT NOT NULL DEFAULT '[]', check_feature TEXT NOT NULL DEFAULT '',
  words TEXT NOT NULL DEFAULT '', made_by TEXT NOT NULL DEFAULT '', set_at TEXT NOT NULL,
  PRIMARY KEY (dataset_id, carearea))"""
# schema 15 (D-57, W10-data-rois, E-544): the two placing ROIs of a csv, one row per SEM csv and care area
# (semlab.data.rois); a ROI is 'left,top,right,bottom' in image pixels, '' for the whole image
LINES_ROI_TABLE = """CREATE TABLE IF NOT EXISTS lines_roi (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  roi_x TEXT NOT NULL DEFAULT '', roi_y TEXT NOT NULL DEFAULT '', image_w INTEGER NOT NULL, image_h INTEGER NOT NULL,
  taken_from TEXT NOT NULL DEFAULT '', made_by TEXT NOT NULL DEFAULT '', set_at TEXT NOT NULL,
  say_json TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (dataset_id, carearea))"""
# W15-data-store-say (E-664, no schema number moved): `say_json` = the user's say on the lines and gaps found in these
# ROIs ('' none; added in place to an older lines_roi); `placing_choice` = the feature the placing reads the positions of
# and whether rows / columns of one position are left out, per csv and care area (a table made by CREATE IF NOT EXISTS)
PLACING_CHOICE_TABLE = """CREATE TABLE IF NOT EXISTS placing_choice (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  by_feature TEXT NOT NULL DEFAULT '', leave_out_lone INTEGER NOT NULL DEFAULT 1, set_at TEXT NOT NULL,
  PRIMARY KEY (dataset_id, carearea))"""
REFINED_COLUMNS = ["refined_x", "refined_y", "refined_found"]   # placed_site(refined=...)'s columns
# schema 12 (D-51, W8-data-placement-proof): the accepted proof of a placement, one per SEM csv and care area
# (semlab.data.proof). flip_* NULL when no offset map was run. JSON: the placement and the care area's site offsets it
# stood on, the sites scored, the csv file's stamp [path, size, mtime_ns], the scored channel's image files' stamps
# per site, the rest of the score and map (info).
PLACEMENT_PROOF_TABLE = """CREATE TABLE IF NOT EXISTS placement_proof (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  check_feature TEXT NOT NULL, channel TEXT NOT NULL, r REAL NOT NULL, chance REAL NOT NULL, n INTEGER NOT NULL,
  roi_half_px INTEGER NOT NULL, norm TEXT NOT NULL,
  flip_rotation REAL, flip TEXT, flip_decided INTEGER, flip_margin REAL,
  accepted_by TEXT NOT NULL CHECK (accepted_by IN ('user','auto')), accepted_at TEXT NOT NULL,
  made_by TEXT NOT NULL DEFAULT '', points TEXT NOT NULL DEFAULT 'placed' CHECK (points IN ('placed','refined')),
  refined_channel TEXT NOT NULL DEFAULT '', refined_digest TEXT NOT NULL DEFAULT '',
  placement_json TEXT NOT NULL, site_offsets_json TEXT NOT NULL, sites_json TEXT NOT NULL, csv_json TEXT NOT NULL,
  files_json TEXT NOT NULL, info_json TEXT NOT NULL DEFAULT '{}', version TEXT NOT NULL,
  PRIMARY KEY (dataset_id, carearea))"""
PROOF_COLUMNS = ["dataset_id", "carearea", "check", "channel", "r", "chance", "n", "roi_half_px", "norm",
                 "flip_rotation", "flip", "flip_decided", "flip_margin", "accepted_by", "accepted_at", "made_by",
                 "points", "refined_channel", "n_sites", "version", "accepted", "stale"]   # placement_proofs()
# schema 13 (D-50 part C, W8-data-pos-features): one ROI set per care area for every csv of the project (the dict
# builder-ml's RoiSet.to_dict() gives, kept as given; its digest is RoiSet.digest()), and the image features at the
# positions per SEM csv and care area (semlab.data.posfeat): SRCROW, SITE as int64 bytes, the values as n x k float64
# bytes (C order), and what they stood on, so a change of any makes them stale
ROI_SET_TABLE = """CREATE TABLE IF NOT EXISTS roi_set (
  carearea TEXT PRIMARY KEY, roiset_json TEXT NOT NULL, digest TEXT NOT NULL, made_by TEXT NOT NULL DEFAULT '',
  set_at TEXT NOT NULL)"""
POSITION_FEATURE_TABLE = """CREATE TABLE IF NOT EXISTS position_feature (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  columns_json TEXT NOT NULL, n INTEGER NOT NULL, k INTEGER NOT NULL, sites_json TEXT NOT NULL,
  signature_json TEXT NOT NULL, roiset_digest TEXT NOT NULL, channels_json TEXT NOT NULL, norm TEXT NOT NULL,
  refined_digest TEXT NOT NULL DEFAULT '', unit_nm REAL, placement_json TEXT NOT NULL,
  site_offsets_json TEXT NOT NULL, files_json TEXT NOT NULL, proof_at TEXT NOT NULL DEFAULT '',
  made_by TEXT NOT NULL DEFAULT '', set_at TEXT NOT NULL, version TEXT NOT NULL, digest TEXT NOT NULL,
  srcrow BLOB NOT NULL, site BLOB NOT NULL, vals BLOB NOT NULL, fingerprint_json TEXT NOT NULL DEFAULT '',
  fingerprint_digest TEXT NOT NULL DEFAULT '', skipped_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (dataset_id, carearea))"""
POSITION_FEATURE_NEW_COLUMNS = ("fingerprint_json TEXT NOT NULL DEFAULT ''", "fingerprint_digest TEXT NOT NULL DEFAULT ''",
                                "skipped_json TEXT NOT NULL DEFAULT '{}'")     # schema 16, added in place to an older table

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source (
  id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, recursive INTEGER NOT NULL DEFAULT 1,
  added_at TEXT NOT NULL, last_scan_at TEXT);
""" + FILE_TABLE + """;
CREATE INDEX IF NOT EXISTS file_kind ON file(kind);
CREATE TABLE IF NOT EXISTS wafer (
  id INTEGER PRIMARY KEY, lot TEXT NOT NULL, wafer TEXT NOT NULL, UNIQUE (lot, wafer));
CREATE TABLE IF NOT EXISTS sem_dataset (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  name TEXT NOT NULL, roles_json TEXT, features_json TEXT, careareas_json TEXT,
  n_rows INTEGER, n_wafers INTEGER, n_dies INTEGER, n_sites INTEGER, summarised_at TEXT,
  roles_source TEXT, label TEXT);
CREATE TABLE IF NOT EXISTS sem_dataset_wafer (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  wafer_id INTEGER NOT NULL REFERENCES wafer(id), n_dies INTEGER, n_rows INTEGER,
  PRIMARY KEY (dataset_id, wafer_id));
CREATE TABLE IF NOT EXISTS tem_dataset (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, origin TEXT NOT NULL CHECK (origin IN ('file','manual')),
  file_id INTEGER REFERENCES file(id) ON DELETE SET NULL, mapping_json TEXT,
  structures_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
""" + TEM_VALUE_TABLE + """;
""" + ALIGNMENT_TABLE + """;
""" + PROJECT_ALIGNMENT_TABLE + """;
""" + IMAGE_TABLE + """;
CREATE TABLE IF NOT EXISTS image_folder (
  folder TEXT PRIMARY KEY, wafer_id INTEGER REFERENCES wafer(id),
  wafer_source TEXT NOT NULL DEFAULT 'none' CHECK (wafer_source IN ('none','path','user')),
  """ + FOLDER_CSV_COLUMNS[0] + """, """ + FOLDER_CSV_COLUMNS[1] + """);
CREATE TABLE IF NOT EXISTS sem_collection (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  wafer_by TEXT NOT NULL DEFAULT 'dataset');
CREATE TABLE IF NOT EXISTS sem_collection_member (
  collection_id INTEGER NOT NULL REFERENCES sem_collection(id) ON DELETE CASCADE,
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, PRIMARY KEY (collection_id, dataset_id));
""" + MAIN_FEATURE_TABLE + """;
""" + ALIGNMENT_SERIES_TABLE + """;
""" + PLACEMENT_TABLE + """;
""" + PLACEMENT_SITE_TABLE + """;
""" + REFINE_SET_TABLE + """;
""" + REFINE_SITE_TABLE + """;
""" + PLACEMENT_PROOF_TABLE + """;
""" + ROI_SET_TABLE + """;
""" + POSITION_FEATURE_TABLE + """;
""" + LINES_DIRECTION_TABLE + """;
""" + LINES_ROI_TABLE + """;
""" + PLACING_CHOICE_TABLE + """;
""" + IMAGE_RECIPE_TABLE + """;
""" + RECIPE_USE_TABLE + """;
""" + SITE_GATE_TABLE + """;
"""


@dataclass
class ScanSummary:
    source_id: int
    n_files: int = 0
    n_new: int = 0
    n_changed: int = 0
    n_missing: int = 0
    by_kind: Dict[str, int] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)   # e.g. a name read as SE that also says 'internal'
    sum_external: Optional[Dict[str, Any]] = None       # build_sum_external's report when scan_source took it (W11)


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _clean_json(obj):
    """NaN and infinities become None so the json is standard."""
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _same_number(a: str, b: str) -> bool:
    """D-29: two lot or wafer texts that read as the same whole number ('03' and '3'); equal texts too."""
    if a == b:
        return True
    try:
        fa, fb = float(normalize_number_text(a)), float(normalize_number_text(b))
    except ValueError:
        return False
    return math.isfinite(fa) and fa == fb and fa == int(fa)


def _wafer_text(lot: str, wafer: str) -> str:
    return "'%s'" % wafer if not lot else "'%s/%s'" % (lot, wafer)


def _dies_text(dies) -> str:
    shown = ", ".join(format_die_label(x, y) for x, y in dies[:MAX_LISTED])
    return shown + (" and %d more" % (len(dies) - MAX_LISTED) if len(dies) > MAX_LISTED else "")


def _loads_list(text) -> list:
    if not text:
        return []
    try:
        v = json.loads(text)
    except ValueError:
        return []
    return list(v) if isinstance(v, list) else []


# ------------------------------------------------- a collection read on the dies with TEM (W3-data-few-dies)

# W3-data-member-facts: what a member's facts files hold (_MemberFacts, _WholeFacts). A new field or another
# meaning moves it: the file's name and its content carry it, so an older file is never used and is rebuilt.
FACTS_VERSION = "4"         # 2: each group's rows kept as bits (the whole member's mask is not read again)
#                             3 (W8-data-refined-store, D-53): IMG_DX / IMG_DY ride on a group (features.is_rider),
#                             also when a csv holds such a column of its own: its labels and rows read otherwise
#                             4 (W8-data-pos-features, D-50 part C): the image features at the positions ride too
#                             (schema.is_position_feature), also a csv's own column spelled as one
FACTS_FOLDER = "facts"      # under the table cache; clear_table_cache empties it too

class _MemberFacts(object):
    """What the feature list of a collection needs from a member, without its rows (kept beside its table
    cache since W3-data-member-facts)."""

    def __init__(self, t: SemTable):
        self.version = FACTS_VERSION
        self.features = list(t.features)
        self.filled = {f for f in t.features if f in t.df.columns and bool(t.df[f].notna().any())}
        self.columns = set(t.df.columns)
        self.roles = t.roles


# W3-data-status-time: a member's keys file (_MemberKeys) has its own version: a new field or another meaning moves it
KEYS_VERSION = "1"


class _MemberKeys(object):
    """What tem_coverage's collection read keeps of a member, without the other rows (kept beside its table cache):
    `table` is the member's SemTable as loaded (features, roles, care areas, files, warnings, ...) whose df holds
    the key columns and SRCROW of the first row of each (LOTID, WAFERID, XINDEX, YINDEX, CAREAREA), in row order
    with the table's index. The wafer rules of a collection read the dies of each wafer, which these rows hold."""

    def __init__(self, table: SemTable):
        self.version = KEYS_VERSION
        self.table = table


def _keys_table(t: SemTable) -> SemTable:
    """`t` with its df cut to _MemberKeys' rows and columns (`t` itself is not changed)."""
    # the rows first, then the columns (238,000 rows hold about 360 such rows: the reindex of every row cost 7 ms)
    sub = [LOTID, WAFERID, XINDEX, YINDEX, CAREAREA]
    cols = KEY_COLUMNS + [SRCROW]
    if all(c in t.df.columns for c in sub):
        df = t.df.loc[~t.df.duplicated(sub).to_numpy()].reindex(columns=cols)
    else:
        df = t.df.reindex(columns=cols).drop_duplicates(sub)
    return replace(t, df=df, warnings=list(t.warnings), sources=list(t.sources))


# W5-data-meta-filter (D-44): a member's metadata counts file (_MemberMeta, `<table key>.meta.pkl` beside the
# keys file) has its own version: a new field or another meaning moves it (FACTS_VERSION and KEYS_VERSION do not)
META_VERSION = "1"
# the values of one metadata column are kept per (care area, lot, wafer) up to this many; a column with more is
# kept as its count of different values only (meta_values says it, a condition on it is not offered)
META_KEEP = 1000


class _MemberMeta(object):
    """What meta_values reads of a member, without its rows (kept beside its table cache): the member's features,
    columns and roles (which columns are metadata), `groups` [(care area, lot, wafer, rows)] of its own cells, and
    `counts` {metadata column: {group index: (values, counts)}} where the values are the cells' texts as
    rows.filter_rows compares them; `values` is None (and `counts` the number of different values) for a group
    holding more than META_KEEP. A group with no row of a column's value is not listed."""

    def __init__(self, t: SemTable):
        self.version = META_VERSION
        self.features = list(t.features)
        self.columns = set(t.df.columns)
        self.roles = t.roles
        cols = [c for c in t.roles.meta if c in self.columns and c not in set(t.features)]
        self.groups, self.counts = _meta_counts(t.df, cols)


def _meta_counts(df: pd.DataFrame, cols: Sequence[str]) -> Tuple[List[Tuple[str, str, str, int]], Dict[str, Dict]]:
    """(groups, counts) of `_MemberMeta` for the table `df` (each distinct value turned into text once)."""
    if not len(df):
        return [], {c: {} for c in cols}
    keys = []
    for c in (CAREAREA, LOTID, WAFERID):
        k, u = pd.factorize(df[c].astype(str) if c in df.columns else pd.Series([""] * len(df)), sort=True)
        keys.append((np.asarray(k, dtype=np.int64), [str(x) for x in u]))
    combo = (keys[0][0] * len(keys[1][1]) + keys[1][0]) * len(keys[2][1]) + keys[2][0]
    gcode, guniq = pd.factorize(combo, sort=True)
    gcode = np.asarray(gcode, dtype=np.int64)
    first = np.unique(gcode, return_index=True)[1]                  # the first row of each group, by code
    n_rows = np.bincount(gcode, minlength=len(guniq))
    groups = [(keys[0][1][keys[0][0][r]], keys[1][1][keys[1][0][r]], keys[2][1][keys[2][0][r]], int(n))
              for r, n in zip(first, n_rows)]
    counts = {}
    for c in cols:
        codes, uniq = pd.factorize(df[c], sort=False)
        codes = np.asarray(codes, dtype=np.int64)
        texts = [normalize_wafer_text(u) for u in uniq] + [""]      # the last: a missing cell
        tcode, tuniq = pd.factorize(pd.Series(texts, dtype=object), sort=False)
        tcode = np.asarray(tcode, dtype=np.int64)
        cell = tcode[np.where(codes >= 0, codes, len(uniq))]
        pair, cnt = np.unique(gcode * len(tuniq) + cell, return_counts=True)
        per = {}
        g_of, v_of = pair // len(tuniq), pair % len(tuniq)
        for gi in np.unique(g_of):
            m = g_of == gi
            if int(m.sum()) > META_KEEP:
                per[int(gi)] = (None, int(m.sum()))
            else:
                per[int(gi)] = ([str(tuniq[v]) for v in v_of[m]], [int(x) for x in cnt[m]])
        counts[c] = per
    return groups, counts


def _filled(t, f: str) -> bool:
    return f in t.filled if isinstance(t, _MemberFacts) else bool(t.df[f].notna().any())


def _columns(t) -> set:
    return t.columns if isinstance(t, _MemberFacts) else set(t.df.columns)


_XY_OFF = 2 ** 20


def _xy_codes(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """One integer per die index pair; -1 where an index is missing."""
    ok = np.isfinite(x) & np.isfinite(y)
    xi = np.where(ok, x, 0.0).astype(np.int64)
    yi = np.where(ok, y, 0.0).astype(np.int64)
    return np.where(ok, (xi + _XY_OFF) * (2 * _XY_OFF) + (yi + _XY_OFF), -1)


def _die_set(x: np.ndarray, y: np.ndarray) -> set:
    """The dies of the rows (x, y) as `set(zip(x, y))` compares them, without a tuple per row: a whole-number
    pair is one integer code (equal to the code of the same pair in any other member), another finite pair
    stays a pair, and a pair with a missing index (which equals no other) is left out."""
    if x.dtype.kind not in "iuf" or y.dtype.kind not in "iuf":
        return set(zip(x.tolist(), y.tolist()))
    xf, yf = x.astype(np.float64), y.astype(np.float64)
    fin = np.isfinite(xf) & np.isfinite(yf)
    whole = fin & (xf == np.floor(xf)) & (yf == np.floor(yf)) & (np.abs(xf) < _XY_OFF) & (np.abs(yf) < _XY_OFF)
    out = set(np.unique(_xy_codes(xf[whole], yf[whole])).tolist())
    rest = fin & ~whole
    if rest.any():
        out |= set(zip(xf[rest].tolist(), yf[rest].tolist()))
    return out


def _die_codes_by_wafer(dies: pd.DataFrame) -> Dict[Tuple[str, str], np.ndarray]:
    """(lot, wafer) as normalize_wafer_text spells them -> the sorted die codes of `dies`."""
    need = [LOTID, WAFERID, XINDEX, YINDEX]
    if not isinstance(dies, pd.DataFrame) or any(c not in dies.columns for c in need):
        raise WorkspaceError("dies is a frame with the columns %s." % ", ".join(need))
    d = dies[need].drop_duplicates()
    codes = _xy_codes(pd.to_numeric(d[XINDEX], errors="coerce").to_numpy(dtype=np.float64),
                      pd.to_numeric(d[YINDEX], errors="coerce").to_numpy(dtype=np.float64))
    keys = pd.DataFrame({"l": map_text(d[LOTID], normalize_wafer_text).to_numpy(),
                         "w": map_text(d[WAFERID], normalize_wafer_text).to_numpy()})
    out = {}
    for (lot, waf), idx in keys.groupby(["l", "w"], sort=False, observed=True).indices.items():
        out[(str(lot), str(waf))] = np.unique(codes[idx])
    return out


def _rows_on_dies(part: pd.DataFrame, want: Dict[Tuple[str, str], np.ndarray]) -> np.ndarray:
    """The rows of `part` on a die of `want` (lot and wafer compared as normalize_wafer_text spells them)."""
    sel = np.zeros(len(part), dtype=bool)
    if not len(part) or not want:
        return sel
    x = pd.to_numeric(part[XINDEX], errors="coerce").to_numpy(dtype=np.float64)
    y = pd.to_numeric(part[YINDEX], errors="coerce").to_numpy(dtype=np.float64)
    for (lot, waf), idx in part.groupby([LOTID, WAFERID], sort=False, observed=True).indices.items():
        codes = want.get((normalize_wafer_text(lot), normalize_wafer_text(waf)))
        if codes is not None:
            sel[idx] = np.isin(_xy_codes(x[idx], y[idx]), codes)
    return sel


def _n_wafers(df: pd.DataFrame) -> int:
    """How many (LOTID, WAFERID) a member's table holds: 0 or 1 without counting (both columns constant: one
    comparison per row), else the distinct pairs."""
    if not len(df):
        return 0
    lot, waf = df[LOTID].to_numpy(), df[WAFERID].to_numpy()
    if (lot == lot[0]).all() and (waf == waf[0]).all():
        return 1
    return int(len(df[[LOTID, WAFERID]].drop_duplicates()))


def _dataset_wafer(name: str, wafer: str, one: bool) -> str:
    """The wafer a member's (lot, wafer) is under wafer_by 'dataset' (D-41, D-45): the dataset name, or
    `<name>:<wafer id>` when the csv holds several (lot, wafer)."""
    return name if one else "%s:%s" % (name, wafer)


def _wafers_by_dataset(part: pd.DataFrame, name: str, one: bool, lean: bool = False) -> pd.DataFrame:
    """A member's rows under wafer_by 'dataset': WAFERID_CSV = the csv's own wafer cell (not in a `lean` read),
    WAFERID = `_dataset_wafer`; LOTID stays. `part` is the caller's own frame (changed and returned)."""
    waf = part[WAFERID].astype(str).to_numpy(dtype=object)
    if not lean:
        part[WAFERID_CSV] = waf
    if one:
        part[WAFERID] = np.full(len(part), name, dtype=object)
    else:
        part[WAFERID] = (name + ":") + waf      # elementwise on the object array (as _dataset_wafer spells it)
    return part


def _csv_base(name: str) -> str:
    n = str(name).strip().lower()
    return n[:-4] if n.endswith(".csv") else n


def _lot_wafer_words(lot: str, waf: str) -> str:
    return "wafer %s" % waf if not lot else "lot %s wafer %s" % (lot, waf)


def _match_tem_wafers(keys: Sequence[Tuple[str, str, str]], side: Dict[str, Any]
                      ) -> Dict[Tuple[str, str, str], Tuple[Optional[Tuple[str, str]], str, bool]]:
    """Each TEM (DATASET, LOTID, WAFERID) -> (the SEM side's (lot, wafer) or None, the note, whether it was matched
    through a csv dataset) (contracts 1.8, D-41, D-42, D-29). `side` is `Workspace._tem_side`'s. A row naming no
    csv on a side by lot and wafer ids (a collection by 'ids', or one csv) is matched exactly as tem_coverage did
    before W5: its exact text, else the one numerically equal wafer (D-29), with the same notes."""
    df = side["df"]
    by_dataset = bool(side["by_dataset"])
    cols = [SOURCE, LOTID, WAFERID] + ([WAFERID_CSV] if by_dataset else [])
    sw = df[cols].drop_duplicates()
    src = sw[SOURCE].astype(str).tolist()
    lots = sw[LOTID].astype(str).tolist()
    wafs = sw[WAFERID].astype(str).tolist()
    cwafs = sw[WAFERID_CSV].astype(str).tolist() if by_dataset else wafs
    sem = sorted(set(zip(lots, wafs)))
    sem_set = set(sem)
    n_sem = len(sem_set)
    members = {}     # name -> [(lot, the csv's wafer, the side's key)]
    for s, a, b, c in zip(src, lots, wafs, cwafs):
        if (a, c, (a, b)) not in members.setdefault(s, []):
            members[s].append((a, c, (a, b)))
    names = sorted(members)
    what = side["side"]

    def no_wafer_note(lot, waf):
        if not lot and not waf:
            return "TEM has no lot or wafer and %s has %d wafer%s" % (what, n_sem, "" if n_sem == 1 else "s")
        note = "no csv has this wafer"
        same = sorted(w for w in sem if w[1] == waf and w != (lot, waf))
        if not lot and len(same) == 1:
            note += " (TEM has no lot; %s/%s has this wafer name)" % same[0]
        return note

    def by_ids(lot, waf):
        if (lot, waf) in sem_set:
            return (lot, waf), "", False
        if lot or waf:
            same = [w for w in sem if _same_number(w[0], lot) and _same_number(w[1], waf)]
            if len(same) == 1:
                return same[0], "TEM wafer %s taken as csv wafer %s" % (_wafer_text(lot, waf), _wafer_text(*same[0])), False
            if len(same) > 1:
                return None, "no csv has this wafer; %s could each be meant, none is taken" % ", ".join(
                    _wafer_text(*w) for w in sorted(same)), False
        return None, no_wafer_note(lot, waf), False

    def by_csv_cells(lot, waf):
        # wafer_by 'dataset', no csv named: the one member whose csv holds (LOTID, WAFERID_CSV)
        for test, how in ((lambda a, c: a == lot and c == waf, ""),
                          (lambda a, c: (lot or waf) and _same_number(a, lot) and _same_number(c, waf), "D-29")):
            found = sorted({(k, s, a, c) for s in names for a, c, k in members[s] if test(a, c)})
            hits = sorted({h[0] for h in found})
            if len(hits) == 1:
                note = "" if not how else "TEM wafer %s taken as wafer %s of the csv %s" % (
                    _wafer_text(lot, waf), _wafer_text(found[0][2], found[0][3]), found[0][1])
                return hits[0], note, True
            if len(hits) > 1:
                # the csv that hold it are named, so the window can offer Assign to csv (main's ruling, W5)
                return None, "%s is in %d csv: %s" % (_lot_wafer_words(lot, waf), len(hits),
                                                      ", ".join(sorted({h[1] for h in found}))), True
        if not lot and not waf and n_sem == 1:
            return sem[0], "", True       # a TEM file with no lot and no wafer: the collection's only wafer
        return None, no_wafer_note(lot, waf), True

    def find_member(ds):
        for test in (lambda n: n == ds, lambda n: n.lower() == ds.lower(), lambda n: _csv_base(n) == _csv_base(ds)):
            hit = [n for n in names if test(n)]
            if len(hit) == 1:
                return hit[0], ""
            if len(hit) > 1:
                return None, "TEM names the csv '%s' and %d csv answer to it (%s): none is taken" % (
                    ds, len(hit), ", ".join(hit))
        if side.get("one_csv"):
            return None, "TEM names the csv '%s', not %s" % (ds, names[0] if names else what)
        return None, "TEM names the csv '%s' and no member has that name" % ds

    def in_member(name, lot, waf):
        ws = members[name]
        if len(ws) == 1:
            return ws[0][2], "", True
        exact = [k for a, c, k in ws if a == lot and c == waf]
        if len(exact) == 1:
            return exact[0], "", True
        same = [(k, a, c) for a, c, k in ws if (lot or waf) and _same_number(a, lot) and _same_number(c, waf)]
        if len(same) == 1:
            return same[0][0], "TEM wafer %s taken as wafer %s of the csv %s" % (
                _wafer_text(lot, waf), _wafer_text(same[0][1], same[0][2]), name), True
        return None, "TEM names the csv '%s', which holds %d wafers, and none is %s" % (
            name, len(ws), _lot_wafer_words(lot, waf)), True

    out = {}
    for ds, lot, waf in keys:
        ds, lot, waf = str(ds), str(lot), str(waf)
        if ds:
            name, note = find_member(ds)
            out[(ds, lot, waf)] = in_member(name, lot, waf) if name is not None else (None, note, True)
        elif by_dataset:
            out[(ds, lot, waf)] = by_csv_cells(lot, waf)
        else:
            out[(ds, lot, waf)] = by_ids(lot, waf)
    return out


def _canon(labels: Sequence[Optional[int]]) -> tuple:
    """A partition of features as a tuple that does not depend on the label numbers."""
    seen, out = {}, []
    for lab in labels:
        out.append(None if lab is None else seen.setdefault(lab, len(seen)))
    return tuple(out)


def _median_count(codes: np.ndarray) -> Optional[float]:
    if len(codes) == 0:
        return None
    return float(np.median(np.unique(codes, return_counts=True)[1]))


def _one_to_one(a: np.ndarray, b: np.ndarray) -> bool:
    """True when the (ROW, COL) labels `a` and `b` of the same points name the same cells (numbers aside)."""
    pairs = np.unique(np.hstack([a, b]), axis=0)
    return len(pairs) == len(np.unique(a, axis=0)) == len(np.unique(b, axis=0))


def _die_site_codes(part: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, int]:
    """(die code, site code, number of site codes) of each row of `part`."""
    die = part.groupby(DIE_KEYS, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    if SITE in part.columns:
        site = pd.factorize(pd.to_numeric(part[SITE], errors="coerce").fillna(-1).to_numpy())[0].astype(np.int64)
    else:
        site = np.zeros(len(part), dtype=np.int64)
    return die, site, int(site.max()) + 1 if len(site) else 1


def _feature_mask(part: pd.DataFrame, feats: Sequence[str]) -> np.ndarray:
    return part[list(feats)].notna().to_numpy() if len(feats) else np.zeros((len(part), 0), dtype=bool)


class _WholeFacts(object):
    """What the guard of `load_sem_collection(dies=)` reads from a member's whole rows (W3-data-member-facts),
    kept with the member's table cache so a warm load does not read the whole member again:

    - `labels`: the member's location groups (D-35 `_member_labels`), one label per feature;
    - `filled`: the features with a value on its rows (D-31, the care area's features);
    - `groups`: per group (feature indexes, median rows per die, median rows per die and site, its rows as
      np.packbits, grid), where grid is None for one point per die, else ((n_rows, n_cols), the (ROW, COL) of
      each of the group's rows in row order, int16 or int32);
    - `pitch`, `shift`: add_local_coords' die pitch on the whole member and the minimum it took off XLOCAL and
      YLOCAL (None without a finite value), so the kept rows get the whole member's local coordinates exactly;
    - `n_rows`: the member's rows (after the care area and the wafer rules)."""

    def __init__(self, labels, filled, groups, pitch, shift, n_rows):
        self.version = FACTS_VERSION
        self.labels = labels
        self.filled = filled
        self.groups = groups
        self.pitch = pitch
        self.shift = shift
        self.n_rows = n_rows


def _small_ints(a: np.ndarray) -> np.ndarray:
    if len(a) == 0 or (int(a.min()) >= -32768 and int(a.max()) <= 32767):
        return a.astype(np.int16)
    return a.astype(np.int32)


def _member_facts(part: pd.DataFrame, feats: Sequence[str]) -> _WholeFacts:
    """The whole member's facts (see _WholeFacts): its groups, their medians and their grids."""
    mask = _feature_mask(part, feats)
    riders = rider_flags(feats)
    lab = _member_labels(mask, riders)
    die, site, n_site = _die_site_codes(part)
    members = {}
    for j, g in enumerate(lab):
        if g is not None:
            members.setdefault(g, []).append(j)
    local, pitch, shift, groups = None, None, (None, None), []
    for idx in members.values():
        own = [j for j in idx if riders is None or not riders[j]] or idx    # D-53: a group's rows are its own
        m = mask[:, own].any(axis=1)
        md, ms = _median_count(die[m]), _median_count((die * n_site + site)[m])
        bits = np.packbits(m)
        if md == 1.0:
            groups.append((tuple(idx), md, ms, bits, None))    # one point per die: no grid to read
            continue
        if local is None:
            local, pitch = add_local_coords(part[[WAFERXREL, WAFERYREL] + DIE_KEYS])
            shift = tuple(_local_shift(part[c].to_numpy(dtype=np.float64), part[i].to_numpy(dtype=np.float64), p)
                          for c, i, p in ((WAFERXREL, XINDEX, pitch.pitch_x), (WAFERYREL, YINDEX, pitch.pitch_y)))
        gw, grid_w = position_grid(local.loc[m])
        groups.append((tuple(idx), md, ms, bits, ((grid_w.n_rows, grid_w.n_cols),
                                                  _small_ints(gw[[ROW, COL]].to_numpy(dtype=np.int64)))))
    filled = [f for j, f in enumerate(feats) if bool(mask[:, j].any())]
    return _WholeFacts(lab, filled, groups, pitch, shift, len(part))


def _local_shift(w: np.ndarray, i: np.ndarray, p: float) -> Optional[float]:
    """The minimum add_local_coords takes off one axis (the same operations, so the same number)."""
    v = w - p * i
    return float(np.nanmin(v)) if np.isfinite(v).any() else None


# W11-data-mixed-units (E-594): csv written in different units (um and mm) in one collection are compared in one.
UNIT_STEP = 1000.0          # the ratio of two csv units the owner names (um, mm: NM_PER_UNIT)
UNIT_LOG_TOL = 0.25         # a die-pitch ratio within this of a power of 1000 (in log10) reads as that power


def _pitch_hint(keys: pd.DataFrame) -> float:
    """A csv's die pitch in its own unit, roughly (0.0 when it cannot be measured): the slope of the position on the
    die index over the first row of each die in the care area with most dies, both axes together. Only the order of
    magnitude is read from it (units differ by 1000), so the first rows' own offsets in the die do not matter."""
    if keys is None or not len(keys) or CAREAREA not in keys.columns:
        return 0.0
    area = keys[CAREAREA].astype(str)
    top = area.value_counts().index[0]
    d = keys.loc[(area == top).to_numpy()]
    px = abs(_slope_safe(d[XINDEX].to_numpy(dtype=np.float64), d[WAFERXREL].to_numpy(dtype=np.float64)))
    py = abs(_slope_safe(d[YINDEX].to_numpy(dtype=np.float64), d[WAFERYREL].to_numpy(dtype=np.float64)))
    return float(math.hypot(px, py))


def _scale_positions(part: pd.DataFrame, factor: float, lean: bool) -> pd.DataFrame:
    """`part` with the positions of one csv multiplied by `factor` (a copy; `part` itself when the factor is 1). The
    moves IMG_DX / IMG_DY are lengths in csv units too; a lean frame holds indicators in their place."""
    if factor == 1.0:
        return part
    cols = [c for c in (WAFERXREL, WAFERYREL, WAFERRADIUS) + (() if lean else MOVE_FEATURES) if c in part.columns]
    return part.assign(**{c: part[c].to_numpy(dtype=np.float64) * factor for c in cols})


def _kept_local(part: pd.DataFrame, rows: np.ndarray, facts: _WholeFacts) -> pd.DataFrame:
    """add_local_coords' output for the rows `rows` of `part`, as on the whole member (its pitch and shift)."""
    out = part.loc[rows, [WAFERXREL, WAFERYREL] + DIE_KEYS].copy()
    for c, i, p, s, name in ((WAFERXREL, XINDEX, facts.pitch.pitch_x, facts.shift[0], XLOCAL),
                             (WAFERYREL, YINDEX, facts.pitch.pitch_y, facts.shift[1], YLOCAL)):
        v = out[c].to_numpy(dtype=np.float64) - p * out[i].to_numpy(dtype=np.float64)
        out[name] = v - s if s is not None else v
    return out


_POS = "_member_row"   # a `dies=` load: each row's place in its member's table while the rules run
# D-48 (W6-data-scope-rows): a keys read under a condition marks each (die, care area) row whether the die has a row
# the condition keeps there (`_KEPT`), reading the csv's own wafer cell (`_WCSV`) against the member's dies file; a
# facts read keeps the test of a condition on a feature column's values while its rows are indicators (`_LEAN_PRE`)
_KEPT = "_where_kept"
_WCSV = "_csv_wafer"
_LEAN_PRE = "_where_pre"
# D-48: a member's dies file (`<table key>.dies.pkl`, _MemberDies, beside its keys and meta files) has its own version
DIES_VERSION = "1"
# the condition columns a dies row is told apart by: the same on every row of a (die, care area)
_DIE_CONSTANT = (LOTID, WAFERID, XINDEX, YINDEX, CAREAREA, WAFERID_CSV, SOURCE, SOURCEID)


class _MemberDies(object):
    """What tem_coverage(where=) reads of a member, without its rows (D-48): `df`, each distinct (CAREAREA, LOTID,
    WAFERID, XINDEX, YINDEX) of the csv's own cells with each combination of its metadata columns' texts (as
    rows.filter_rows compares them) found on its rows; a metadata column of more than META_KEEP different texts in
    the csv is left out (`columns` names those kept)."""

    def __init__(self, t: SemTable):
        self.version = DIES_VERSION
        df = t.df
        cols = [c for c in t.roles.meta if c in df.columns and c not in set(t.features)]
        keep = {}
        for c in cols:
            codes, uniq = pd.factorize(df[c], sort=False)
            texts = np.array([normalize_wafer_text(u) for u in uniq] + [""], dtype=object)
            if len(set(texts.tolist())) > META_KEEP:
                continue
            keep[c] = texts[np.where(np.asarray(codes) >= 0, np.asarray(codes), len(uniq))]
        out = pd.DataFrame({CAREAREA: df[CAREAREA].astype(str).to_numpy(dtype=object) if CAREAREA in df.columns
                            else np.full(len(df), "", dtype=object),
                            LOTID: df[LOTID].astype(str).to_numpy(dtype=object),
                            WAFERID: df[WAFERID].astype(str).to_numpy(dtype=object),
                            XINDEX: pd.to_numeric(df[XINDEX]).to_numpy(dtype=np.int64),
                            YINDEX: pd.to_numeric(df[YINDEX]).to_numpy(dtype=np.int64)})
        for c, v in keep.items():
            out[c] = v
        self.columns = list(keep)
        self.df = out.drop_duplicates().reset_index(drop=True)


def _src_mask(src: pd.DataFrame, feats: Sequence[str], pos: np.ndarray) -> np.ndarray:
    """_feature_mask of `src` reindexed to `feats`, at the rows `pos` (a feature `src` lacks: no value)."""
    mask = np.zeros((len(pos), len(feats)), dtype=bool)
    for j, f in enumerate(feats):
        if f in src.columns:
            mask[:, j] = pd.notna(src[f].to_numpy()[pos])
    return mask


def _with_values(keys: pd.DataFrame, src: pd.DataFrame, pos: np.ndarray, cols: Sequence[str]) -> pd.DataFrame:
    """The rows `pos` of `src` reindexed to `cols`, with the key columns of `keys` (the same rows, as the wafer
    rules left them): what `src.reindex(columns=cols)` then the same row selection gives."""
    vals = src.iloc[pos].reindex(columns=[c for c in cols if c not in keys.columns]).reset_index(drop=True)
    out = pd.concat([keys.reset_index(drop=True), vals], axis=1)
    return out[list(cols)]


def _where_rows(part: pd.DataFrame, src: Optional[pd.DataFrame], sets: Dict[str, set], name: str,
                did: int) -> np.ndarray:
    """W5-data-meta-filter: the mask of the rows of a member's `part` that meet the condition `sets`
    (`rows.where_sets`), as `rows.filter_rows` reads the stacked rows: a column of `part` (WAFERID as the
    collection spells it, WAFERID_CSV the csv's cell), else of `src` at `part[_POS]` (a `dies=` load copies the
    other columns later), SOURCE and SOURCEID the member's; a column the member lacks is empty ('')."""
    keep = np.ones(len(part), dtype=bool)
    for col, allowed in sets.items():
        if col == SOURCE or col == SOURCEID:
            if normalize_wafer_text(name if col == SOURCE else int(did)) not in allowed:
                keep[:] = False
            continue
        if col in part.columns:
            keep &= cells_in(part[col], allowed)
        elif src is not None and col in src.columns and _POS in part.columns:
            keep &= cells_in(src[col].to_numpy()[part[_POS].to_numpy()], allowed)
        elif "" not in allowed:
            keep[:] = False
    return keep


def _where_text(sets: Dict[str, set]) -> str:
    return " and ".join("%s in (%s)" % (c, ", ".join(sorted(v))) for c, v in sorted(sets.items()))


def _groups_on_rows(part: pd.DataFrame, feats: Sequence[str], sel: np.ndarray, facts: Optional[_WholeFacts] = None,
                    kept_mask: Optional[np.ndarray] = None):
    """(the member's group labels over all its rows (D-35 `_member_labels`), whether the rows `sel` read the
    same groups, the whole member's grids). The same groups: the same features in each group and none lost;
    for each group the same median count of rows per die and per site (its kind and layout, D-31); and the
    same grid cell for cell (contracts 1.3: the tolerances come from the gaps between the points, and fewer
    dies can read other gaps). The grids: {feature indexes: ((n_rows, n_cols), (ROW, COL) per row of `part`,
    -2 off the group)} for the groups with more than one point per die.

    W3-data-member-facts: the whole member is read from `facts` (its cached _WholeFacts; computed here when
    None); only the kept rows are read again. `kept_mask`: the features' cells with a value on the rows `sel`
    (read from `part` when None)."""
    if facts is None:
        facts = _member_facts(part, feats)
    lab = facts.labels
    partial = bool(sel.any()) and not bool(sel.all())
    if partial:
        if kept_mask is None:
            kept_mask = _feature_mask(part.loc[sel], feats)
        riders = rider_flags(feats)
        if riders is None:
            same = _canon(_member_labels(kept_mask)) == _canon(lab)
        else:
            # D-53: the groups of the features of the csv decide; a rider (a move, filled at the refined positions
            # only) may be absent from the kept rows without changing a group
            kept_lab = _member_labels(kept_mask, riders)
            same = _canon([v for v, r in zip(kept_lab, riders) if not r]) == \
                _canon([v for v, r in zip(lab, riders) if not r])
    else:
        same = True
    if same and partial:
        die_k, site_k, n_site_k = _die_site_codes(part.loc[sel])
    grids = {}
    for idx, md, ms, bits, grid in facts.groups:
        m = np.unpackbits(bits, count=len(part)).astype(bool)
        if same and partial:
            mk = m[sel]
            if md != _median_count(die_k[mk]) or ms != _median_count((die_k * n_site_k + site_k)[mk]):
                same = False
        if grid is None:
            continue
        size, rc_m = grid
        rc = np.full((len(part), 2), -2, dtype=np.int64)
        rc[m] = rc_m
        grids[idx] = (size, rc)
        if same and partial and (sel & m).any():
            gk, grid_k = position_grid(_kept_local(part, sel & m, facts))
            if size != (grid_k.n_rows, grid_k.n_cols) or \
                    not _one_to_one(rc[sel & m], gk[[ROW, COL]].to_numpy(dtype=np.int64)):
                same = False
    return lab, same, grids


def _stack_matches_facts(out: pd.DataFrame, feats: Sequence[str], facts: CollectionFacts) -> bool:
    """True when the stack of the kept rows `out` reads what the whole collection reads (W3-data-align-facts):
    the same feature list, the same location groups (features, kind, layout) and, for every group of kind
    'series', the same grid size and the same ROW and COL at every kept point (the builders run add_local_coords
    and position_grid on `out`; the whole stack's numbers come from `facts`). Exact, where the check before it
    compared each member's grid and took the largest member's grid size for the stack's."""
    if list(facts.features) != list(feats):
        return False
    if not len(out):
        return True
    local = add_local_coords(out)[0]
    groups = location_groups(local, feats)

    def sig(gs):
        # D-53: a group is told by its own features; riders (moves at the refined positions only) may be absent
        # from the kept rows, and a group of riders alone is no position of the csv's features
        return sorted((g.key, tuple(own_features(g.features)), g.kind, g.layout) for g in gs
                      if any(not is_rider(f) for f in g.features))

    if sig(groups) != sig(facts.groups):
        return False
    whole = None
    for g in groups:
        if g.kind != "series":
            continue      # one position per die: the builders read the die's value, no cell
        pm = local[list(g.features)].notna().any(axis=1).to_numpy()
        if not pm.any():
            continue
        gk, grid_k = position_grid(local.loc[pm])
        grid_w = facts.group_grid(g.key)
        if (grid_k.n_rows, grid_k.n_cols) != (grid_w.n_rows, grid_w.n_cols):
            return False
        if whole is None:
            whole = facts.local(out[[WAFERXREL, WAFERYREL, XINDEX, YINDEX]])
        gw, _ = facts.group_points(whole.loc[pm], g.key)
        if not (np.array_equal(gk[ROW].to_numpy(), gw[ROW].to_numpy())
                and np.array_equal(gk[COL].to_numpy(), gw[COL].to_numpy())):
            return False
        sources = [grid_w] + [facts.grid(f) for f in g.features if f in facts.filled]
        if not _anchors_resolve_alike(sources, grid_w, grid_k):
            return False
    return True


def _anchors_resolve_alike(sources, grid_w, grid_k) -> bool:
    """True when every alignment anchored on a grid of `sources` (the whole collection's grids: each series,
    forward, offsets -1 .. m) resolves on the kept stack's grid `grid_k` to the same row or column and offset as
    on the whole stack's `grid_w` (resolve_spec, contracts 1.5: the builders resolve a stored spec on their own
    grid, whose die-relative coordinates come from the kept dies' pitch; a kept stack whose dies lie on one
    die row cannot measure the pitch across it and would place every anchor elsewhere)."""
    import functools
    from dataclasses import replace as _replace
    from .align import AlignmentError, AlignmentSpec, _anchor_at, _series_coords, resolve_spec
    if not grid_w.has_origin:
        return True          # no anchor can be made: specs are read in the grid's numbers, compared above
    if not grid_k.has_origin:
        return False
    fast = []
    for gr in (grid_w, grid_k):
        c = _replace(gr)
        c.series_cells = functools.lru_cache(maxsize=None)(gr.series_cells)
        fast.append(c)
    gw, gk = fast
    done = set()
    for src in sources:
        if id(src) in done:
            continue
        done.add(id(src))
        for axis, index, cells in src.all_series(2):
            try:
                coords = _series_coords(src, axis, index)
            except AlignmentError:
                continue
            m = len(cells)
            for o in range(-1, m + 1):
                spec = AlignmentSpec("series", axis, index, False, o, anchor=_anchor_at(coords, o))
                try:
                    a = resolve_spec(spec, gw)
                    a = (a.index, a.offset)
                except AlignmentError:
                    a = None
                try:
                    b = resolve_spec(spec, gk)
                    b = (b.index, b.offset)
                except AlignmentError:
                    b = None
                if a != b:
                    return False
    return True


# D-50 (W8-data-image-link): what the image viewer reads of one site, per row of the csv in one care area
SITE_COLUMNS = [SRCROW, LOTID, WAFERID, XINDEX, YINDEX, SITE, CAREAREA, WAFERXREL, WAFERYREL, XLOCAL, YLOCAL, "group",
                ROW, COL]
SITE_BOOKS = 3     # books kept in memory per Workspace (each: one csv's rows of one care area, every feature)
# W15-data-grid-rows: `group=STRUCTURE_GROUP` of the site calls = the rows of the structure group with most points (never a
# site average); `group=None` = every row of the site, as before; any other string = a group's key
STRUCTURE_GROUP = "structure"


class _SiteBook(object):
    """One csv's rows of one care area as `Workspace.site_positions` gives them, sorted by SITE (stable: the csv's
    row order inside a site), with `spans` {site: (first, stop)}; built once from the collection facts and the table
    cache, then sliced. Kept in memory only (no file): it is rebuilt from the caches when the process starts again."""

    def __init__(self, df: pd.DataFrame, features: List[str], facts: CollectionFacts) -> None:
        self.df = df
        self.features = list(features)
        self.facts = facts           # W9-data-tem-by-row: the groups and grids the rows' ROW / COL are cells of
        sites = df[SITE].to_numpy(dtype=np.int64)
        uniq, first = np.unique(sites, return_index=True)
        stops = list(first[1:]) + [len(sites)]
        self.spans = {int(s): (int(a), int(b)) for s, a, b in zip(uniq, first, stops)}
        self.groups = [(g.key, g.name, g.layout) for g in facts.groups]
        self._lone = {}              # W15-data-lone-rows: ("f", feature) / ("g", group key) -> _Lone
        self._cuts = {}              # feature -> (rows with a value, their ROW, their COL on the feature's own grid)
        self.n_points = {g.key: int(g.n_rows) for g in facts.groups}
        self.pitch = (float(facts.pitch.pitch_x), float(facts.pitch.pitch_y))
        # the owner's scale question (D-50 answers): the spacing of neighbouring positions of each group's grid, x
        # (columns) and y (rows), in the csv's own units (median step between the grid's centres; NaN for a grid
        # of one column or one row). No unit is guessed here.
        self.spacing = {}
        for g in facts.groups:
            try:
                grid = facts.group_grid(g.key)
            except DataError:
                continue
            self.spacing[g.key] = (_step(grid.col_centers), _step(grid.row_centers))


def _feature_cut(book: _SiteBook, feature: str, ca: str):
    """W15-data-by-feature: the book's rows where `feature` has a value and their ROW / COL on that feature's own
    grid (`CollectionFacts.feature_grid`: what the Features tab reads), as full-length arrays (-1 where no value)."""
    hit = book._cuts.get(feature)
    if hit is None:
        mask = book.df[feature].notna().to_numpy()
        if not mask.any():
            raise DataError("Feature %s has no value in care area %s." % (feature, ca or "(none)"))
        slim = book.df[[LOTID, WAFERID, XINDEX, YINDEX, SITE, CAREAREA, WAFERXREL, WAFERYREL, feature]]
        pts, _grid = book.facts.feature_grid(slim, feature)
        row = np.full(len(mask), -1, dtype=np.int64)
        col = np.full(len(mask), -1, dtype=np.int64)
        row[mask] = pts[ROW].to_numpy(dtype=np.int64)
        col[mask] = pts[COL].to_numpy(dtype=np.int64)
        hit = (mask, row, col)
        book._cuts[feature] = hit
    return hit


# W15-data-lone-rows: a row (column) of the placing grid is "lone" when the typical site holds exactly ONE point on it
# while the typical row (column) is full: the median over the grid's rows (columns) of the per-site count is at least
# LONE_FULL. Counted per (site, label) over the rows the group / feature reads, then the median over the sites that have
# the label; no other rule, no threshold on "few": a row of two points is never lone. A grid sparse everywhere (the
# median row holds fewer than LONE_FULL points) has no full row: nothing is left out and the words say so.
LONE_FULL = 3


class _Lone(object):
    """What the lone-row rule found on one set of rows of a book (kept per book and choice): `drop` (full-length
    boolean: the rows on a lone row or column), `keep`, `row`, `col` (full-length: the rows left, ROW / COL numbered
    0.. on what stays; -1 for none), `rows` / `cols` (lists of (n before: the rows that stay below it)), `words_none`."""

    def __init__(self, drop, keep, row, col, rows, cols, words_none):
        self.drop, self.keep, self.row, self.col = drop, keep, row, col
        self.rows, self.cols, self.words_none = rows, cols, words_none


def _typical_counts(site_code: np.ndarray, lab: np.ndarray) -> pd.Series:
    """The median over the sites that have the label of the points a site holds on it: Series indexed by label."""
    if not len(lab):
        return pd.Series([], dtype=np.float64)
    n = int(lab.max()) + 1
    key = site_code.astype(np.int64) * n + lab.astype(np.int64)
    uk, cnt = np.unique(key, return_counts=True)
    return pd.Series(cnt.astype(np.float64)).groupby((uk % n).astype(np.int64), observed=True).median()


def _lone_cut(book: _SiteBook, ck, keep: np.ndarray, row: np.ndarray, col: np.ndarray) -> _Lone:
    hit = book._lone.get(ck)
    if hit is not None:
        return hit
    valid = keep & (row >= 0) & (col >= 0)
    sites = book.df[SITE].to_numpy(dtype=np.int64)
    _u, code = np.unique(sites, return_inverse=True)
    lone = {}
    typ = {}
    for name, lab in (("row", row), ("col", col)):
        t = _typical_counts(code[valid], lab[valid])
        typ[name] = float(np.median(t.to_numpy())) if len(t) else 0.0
        lone[name] = ([int(i) for i in t.index[t.to_numpy() == 1.0]] if typ[name] >= LONE_FULL else [])
    drop = np.zeros(len(keep), dtype=bool)
    if lone["row"]:
        drop |= valid & np.isin(row, lone["row"])
    if lone["col"]:
        drop |= valid & np.isin(col, lone["col"])
    kept = keep & ~drop
    ok = kept & (row >= 0) & (col >= 0)
    new = {}
    below = {}
    for name, lab in (("row", row), ("col", col)):
        uniq = np.unique(lab[ok])
        arr = np.full(len(keep), -1, dtype=np.int64)
        arr[ok] = np.searchsorted(uniq, lab[ok])
        new[name] = arr
        below[name] = [(int(l), int(np.searchsorted(uniq, l)), int(len(uniq))) for l in lone[name]]
    if lone["row"] or lone["col"]:
        none = ""
    elif max(typ["row"], typ["col"]) < LONE_FULL:
        none = ("Nothing left out: the grid has no full row or column (the typical row holds %d positions in a site, "
                "the typical column %d; a row or column of one is left out only where the others hold %d or more)." % (
                    int(typ["row"]), int(typ["col"]), LONE_FULL))
    else:
        none = "Nothing left out: no row or column of the grid holds a single position."
    hit = _Lone(drop, kept, new["row"], new["col"], below["row"], below["col"], none)
    book._lone[ck] = hit
    return hit


def _lone_words(info: _Lone, n: int) -> str:
    """The sentence of what was left out of one site: the places in the numbering of the rows that stay."""
    if not (info.rows or info.cols):
        return info.words_none
    if not n:
        return "No position of this site is on a row or column of its own."

    def place(kind, below, total):
        if below <= 0:
            return "before %s 0" % kind
        if below >= total:
            return "after %s %d" % (kind, total - 1)
        return "between %ss %d and %d" % (kind, below - 1, below)
    parts = ["a row of its own, %s" % place("row", b, t) for _l, b, t in info.rows]
    parts += ["a column of its own, %s" % place("column", b, t) for _l, b, t in info.cols]
    return "%d position%s on %s: left out." % (n, "" if n == 1 else "s", " and ".join(parts))


def _step(centres) -> float:
    c = np.sort(np.asarray(centres, dtype=np.float64))
    c = c[np.isfinite(c)]
    return float(np.median(np.diff(c))) if len(c) > 1 else float("nan")


class SeriesChoice(tuple):
    """The stored series choice of the alignment search (`Workspace.alignment_series`): the tuple (axis, index),
    equal to the plain tuple, with `where` (the condition it was made under, {column: values}; {} for every row) and
    `where_differs` (whether that is not the condition it was read with), D-48."""

    def __new__(cls, axis: str, index: Optional[int], where: Optional[Dict[str, List[str]]] = None,
                where_differs: bool = False):
        out = tuple.__new__(cls, (axis, index))
        out.where = dict(where or {})
        out.where_differs = bool(where_differs)
        return out

    def __getnewargs__(self):
        return (self[0], self[1], self.where, self.where_differs)


class Workspace(RecipeMixin):
    def __init__(self, root: str) -> None:
        self.root = os.path.abspath(root)
        self.db_path = os.path.join(self.root, "semlab.sqlite")
        self.cache_dir = os.path.join(self.root, "cache")
        self.tables_dir = os.path.join(self.cache_dir, "tables")
        self.thumbs_dir = os.path.join(self.cache_dir, "thumbs")
        try:
            for d in (self.root, self.cache_dir, self.tables_dir, self.thumbs_dir,
                      os.path.join(self.root, "experiments")):
                os.makedirs(d, exist_ok=True)
        except OSError as e:
            raise WorkspaceError("The workspace folder %s cannot be created: %s" % (self.root, e))
        self._local = threading.local()
        # D-50: site_positions' books, (dataset, table key, care area, wafer rule) -> _SiteBook, the last SITE_BOOKS
        self._site_books = OrderedDict()     # type: OrderedDict
        self._books_lock = threading.Lock()
        self._site_lists = {}                # dataset id -> (table key, {site: care areas}), for site_positions
        try:
            self._conn().executescript(SCHEMA)
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be set up: %s" % (self.db_path, e))
        self._migrate()
        with self._write() as con:
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('created_at', ?)", (_now(),))
            # version 3 only adds tables (made above by CREATE TABLE IF NOT EXISTS): an older number is raised
            row = con.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
            try:
                older = int(row[0]) < int(SCHEMA_VERSION)
            except (TypeError, ValueError):
                older = True
            if older:
                con.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (SCHEMA_VERSION,))

    def _migrate(self) -> None:
        """A workspace made before W2f: rebuild `file` (kind 'image_unmatched', kind_source) and `image`
        (any channel, detector) keeping every row and id (the sqlite table-rebuild procedure)."""
        con = self._conn()

        def sql_of(table):
            row = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
            return row[0] if row and row[0] else ""

        need_file = "image_unmatched" not in sql_of("file")
        need_image = "detector" not in sql_of("image")
        self._migrate_careareas(con, sql_of)
        self._migrate_feature_column(con)
        self._migrate_w5(con, sql_of)
        self._migrate_where_column(con)
        self._migrate_label_column(con)
        self._migrate_folder_csv(con)
        self._migrate_unit_column(con)
        self._migrate_lines_columns(con)
        self._migrate_fingerprint_columns(con)
        self._migrate_level2_column(con)
        self._migrate_say_column(con)
        if not (need_file or need_image):
            return
        try:
            con.execute("PRAGMA foreign_keys=OFF")
            with self._write() as c:
                if need_file:
                    c.execute(FILE_TABLE.replace("CREATE TABLE IF NOT EXISTS file (", "CREATE TABLE file_w2f ("))
                    c.execute("INSERT INTO file_w2f(id, source_id, path, folder, name, kind, size, mtime, status, "
                              "error) SELECT id, source_id, path, folder, name, kind, size, mtime, status, error "
                              "FROM file")
                    c.execute("DROP TABLE file")
                    c.execute("ALTER TABLE file_w2f RENAME TO file")
                    c.execute("CREATE INDEX IF NOT EXISTS file_kind ON file(kind)")
                if need_image:
                    c.execute(IMAGE_TABLE.replace("CREATE TABLE IF NOT EXISTS image (", "CREATE TABLE image_w2f ("))
                    c.execute("INSERT INTO image_w2f(id, file_id, channel, site) SELECT id, file_id, channel, site "
                              "FROM image")
                    c.execute("DROP TABLE image")
                    c.execute("ALTER TABLE image_w2f RENAME TO image")
                c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    def _migrate_feature_column(self, con) -> None:
        """Schema 4 (D-32): `alignment` and `project_alignment` gain `feature` (the feature an alignment was
        found with; '' for the rows stored before, as for a pooled search). A column with a constant default
        is added in place: every row and key is kept."""
        try:
            for table in ("alignment", "project_alignment"):
                cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table).fetchall()]
                if cols and "feature" not in cols:
                    with self._write() as c:
                        c.execute("ALTER TABLE %s ADD COLUMN feature TEXT NOT NULL DEFAULT ''" % table)
            # schema 5 (D-33): who set a csv's roles; NULL on the rows stored before
            cols = [r[1] for r in con.execute("PRAGMA table_info(sem_dataset)").fetchall()]
            if cols and "roles_source" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE sem_dataset ADD COLUMN roles_source TEXT")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_where_column(self, con) -> None:
        """Schema 7 (D-48): `alignment`, `project_alignment` and `alignment_series` gain `where_json`, the condition
        the record was made under ('' on every stored row: they were made on every row). A column with a constant
        default is added in place: every row and key is kept."""
        try:
            for table in ("alignment", "project_alignment", "alignment_series"):
                cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table).fetchall()]
                if cols and "where_json" not in cols:
                    with self._write() as c:
                        c.execute("ALTER TABLE %s ADD COLUMN where_json TEXT NOT NULL DEFAULT ''" % table)
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_label_column(self, con) -> None:
        """Schema 8 (D-49): `sem_dataset` gains `label`, the csv's display name (NULL on every stored row: none).
        Added in place: every row, id and key is kept; nothing else is written."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(sem_dataset)").fetchall()]
            if cols and "label" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE sem_dataset ADD COLUMN label TEXT")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_folder_csv(self, con) -> None:
        """Schema 9 (D-50): `image_folder` gains `dataset_id` (NULL) and `dataset_source` ('none'), added in place
        (every row and folder kept); then each folder is proposed its csv as a scan would (`_propose_folder_csv`:
        a folder whose lot and wafer name exactly one summarised csv)."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(image_folder)").fetchall()]
            if cols and "dataset_id" not in cols:
                with self._write() as c:
                    for col in FOLDER_CSV_COLUMNS:
                        c.execute("ALTER TABLE image_folder ADD COLUMN %s" % col)
                    self._propose_folder_csv(c)
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_unit_column(self, con) -> None:
        """Schema 13 (W8-data-pos-features): `placement` gains `unit_nm` (nm per csv unit; NULL on every stored row:
        not known). Added in place: every row and key is kept, nothing placed goes stale."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(placement)").fetchall()]
            if cols and "unit_nm" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE placement ADD COLUMN unit_nm REAL")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_lines_columns(self, con) -> None:
        """Schema 14 (W10-data-two-points, D-57): `refine_set` gains `structure` ('grid' on every stored row), `point`
        ('') and `lines_json` ('{}'); `refine_site` gains the lines blobs (empty). Added in place with constant
        defaults: every row, key and digest is kept, a stored set reads as before."""
        want = {"refine_set": ["structure TEXT NOT NULL DEFAULT 'grid'", "point TEXT NOT NULL DEFAULT ''",
                               "lines_json TEXT NOT NULL DEFAULT '{}'"],
                "refine_site": ["%s BLOB NOT NULL DEFAULT x''" % b for b in LINES_BLOBS]}
        try:
            for table, adds in want.items():
                cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table).fetchall()]
                for add in adds:
                    if cols and add.split()[0] not in cols:
                        with self._write() as c:
                            c.execute("ALTER TABLE %s ADD COLUMN %s" % (table, add))
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_level2_column(self, con) -> None:
        """Schema 17 (W14-data-rows-level2): `refine_site` gains `level2_px` (empty on every stored site: read back as
        NaN). Added in place with a constant default: every row, key and digest is kept, no set goes stale."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(refine_site)").fetchall()]
            if cols and "level2_px" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE refine_site ADD COLUMN level2_px BLOB NOT NULL DEFAULT x''")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_say_column(self, con) -> None:
        """W15-data-store-say: `lines_roi` gains `say_json` ('' on every stored row: no say). Added in place with a
        constant default: every row and key is kept, no recipe, digest or refined set changes (the schema number stays)."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(lines_roi)").fetchall()]
            if cols and "say_json" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE lines_roi ADD COLUMN say_json TEXT NOT NULL DEFAULT ''")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_fingerprint_columns(self, con) -> None:
        """Schema 16 (W11-data-recipe, D-58): `position_feature` gains `fingerprint_json` and `fingerprint_digest` ('' on
        every stored table: kept before fingerprints, read as "no fingerprint", never guessed) and `skipped_json`
        ('{}': no site left out). Added in place with constant defaults: every table, key and digest is kept."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(position_feature)").fetchall()]
            for add in POSITION_FEATURE_NEW_COLUMNS:
                if cols and add.split()[0] not in cols:
                    with self._write() as c:
                        c.execute("ALTER TABLE position_feature ADD COLUMN %s" % add)
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_w5(self, con, sql_of) -> None:
        """Schema 6: `sem_collection` gains `wafer_by` ('dataset' on every stored row: D-45, a collection stored
        before is by dataset); `tem_value` gains `dataset` in its key ('' on every stored row: D-42), rebuilt with
        every row kept (the sqlite table-rebuild procedure)."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(sem_collection)").fetchall()]
            if cols and "wafer_by" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE sem_collection ADD COLUMN wafer_by TEXT NOT NULL DEFAULT 'dataset'")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        if "dataset" in [r[1] for r in con.execute("PRAGMA table_info(tem_value)").fetchall()]:
            return
        try:
            con.execute("PRAGMA foreign_keys=OFF")
            with self._write() as c:
                c.execute(TEM_VALUE_TABLE.replace("CREATE TABLE IF NOT EXISTS tem_value (",
                                                  "CREATE TABLE tem_value_w5 ("))
                c.execute("INSERT INTO tem_value_w5(tem_dataset_id, wafer_id, xindex, yindex, structure, value, dataset) "
                          "SELECT tem_dataset_id, wafer_id, xindex, yindex, structure, value, '' FROM tem_value")
                c.execute("DROP TABLE tem_value")
                c.execute("ALTER TABLE tem_value_w5 RENAME TO tem_value")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    def _migrate_careareas(self, con, sql_of) -> None:
        """Schema 3 (D-27): `alignment` and `project_alignment` gain `carearea` in their key. An old row takes
        the care area of its csv when the csv's summary lists exactly one (the project's: when the summarised
        SEM csv together have exactly one); otherwise '?', kept and listed but never resolved."""
        need_pair = "carearea" not in sql_of("alignment")
        need_project = "carearea" not in sql_of("project_alignment")
        if not (need_pair or need_project):
            return

        def only(texts):
            areas = set()
            for t in texts:
                areas.update(str(a) for a in _loads_list(t))
            return areas

        try:
            con.execute("PRAGMA foreign_keys=OFF")
            with self._write() as c:
                if need_pair:
                    c.execute(ALIGNMENT_TABLE.replace("CREATE TABLE IF NOT EXISTS alignment (",
                                                      "CREATE TABLE alignment_w3 ("))
                    by_ds = {}
                    for did, ca_json in c.execute("SELECT id, careareas_json FROM sem_dataset").fetchall():
                        areas = only([ca_json]) if ca_json else set()
                        by_ds[int(did)] = areas.pop() if len(areas) == 1 else UNKNOWN_CAREAREA
                    rows = c.execute("SELECT tem_dataset_id, sem_dataset_id, group_key, wafer_key, spec_json, "
                                     "score_json, source, updated_at FROM alignment").fetchall()
                    c.executemany("INSERT INTO alignment_w3(tem_dataset_id, sem_dataset_id, carearea, group_key, "
                                  "wafer_key, spec_json, score_json, source, updated_at) "
                                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                  [(r[0], r[1], by_ds.get(int(r[1]), UNKNOWN_CAREAREA)) + tuple(r[2:]) for r in rows])
                    c.execute("DROP TABLE alignment")
                    c.execute("ALTER TABLE alignment_w3 RENAME TO alignment")
                if need_project:
                    c.execute(PROJECT_ALIGNMENT_TABLE.replace("CREATE TABLE IF NOT EXISTS project_alignment (",
                                                              "CREATE TABLE project_alignment_w3 ("))
                    texts = [r[0] for r in c.execute("SELECT careareas_json FROM sem_dataset").fetchall()]
                    areas = only([t for t in texts if t]) if texts and all(texts) else set()
                    ca = areas.pop() if len(areas) == 1 else UNKNOWN_CAREAREA
                    c.execute("INSERT INTO project_alignment_w3(carearea, group_key, spec_json, features_json, "
                              "score_json, source, updated_at) SELECT ?, group_key, spec_json, features_json, "
                              "score_json, source, updated_at FROM project_alignment", (ca,))
                    c.execute("DROP TABLE project_alignment")
                    c.execute("ALTER TABLE project_alignment_w3 RENAME TO project_alignment")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    # ------------------------------------------------------------------------------------ connections

    def _conn(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            try:
                con = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None, check_same_thread=True)
                con.execute("PRAGMA busy_timeout=5000")
                con.execute("PRAGMA journal_mode=WAL")
                con.execute("PRAGMA synchronous=NORMAL")
                con.execute("PRAGMA foreign_keys=ON")
            except sqlite3.Error as e:
                raise WorkspaceError("The workspace database %s cannot be opened: %s" % (self.db_path, e))
            self._local.con = con
        return con

    def close(self) -> None:
        con = getattr(self._local, "con", None)
        if con is not None:
            try:
                con.close()
            finally:
                self._local.con = None

    @contextmanager
    def _write(self):
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as e:
            raise WorkspaceError("The workspace database is busy or locked: %s" % e)
        try:
            yield con
            con.execute("COMMIT")
        except BaseException as e:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if isinstance(e, sqlite3.IntegrityError):
                raise WorkspaceError("The change conflicts with the workspace: %s" % e)
            if isinstance(e, sqlite3.Error):
                raise WorkspaceError("Workspace database error: %s" % e)
            raise

    def _query(self, sql: str, params: Sequence[Any] = ()) -> List[tuple]:
        try:
            return self._conn().execute(sql, tuple(params)).fetchall()
        except sqlite3.Error as e:
            raise WorkspaceError("Workspace database error: %s" % e)

    def _one(self, sql: str, params: Sequence[Any] = ()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    def _frame(self, sql: str, params: Sequence[Any], columns: List[str]) -> pd.DataFrame:
        rows = self._query(sql, params)
        if not rows:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in columns})
        return pd.DataFrame.from_records(rows, columns=columns)

    def _need(self, table: str, id_: int, what: str):
        row = self._one("SELECT id FROM %s WHERE id = ?" % table, (int(id_),))
        if row is None:
            raise WorkspaceError("There is no %s with id %s." % (what, id_))

    @staticmethod
    def _wafer_id(con, lot: str, wafer: str) -> int:
        lot, wafer = str(lot).strip(), str(wafer).strip()
        con.execute("INSERT OR IGNORE INTO wafer(lot, wafer) VALUES (?, ?)", (lot, wafer))
        return int(con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (lot, wafer)).fetchone()[0])

    # ---------------------------------------------------------------------------------------- sources

    def add_source(self, path: str, recursive: bool = True) -> int:
        ap = os.path.abspath(str(path))
        with self._write() as con:
            row = con.execute("SELECT id FROM source WHERE path = ?", (ap,)).fetchone()
            if row is not None:
                return int(row[0])
            cur = con.execute("INSERT INTO source(path, recursive, added_at) VALUES (?, ?, ?)",
                              (ap, 1 if recursive else 0, _now()))
            return int(cur.lastrowid)

    def remove_source(self, source_id: int) -> None:
        self._need("source", source_id, "source")
        with self._write() as con:
            con.execute("DELETE FROM source WHERE id = ?", (int(source_id),))
            con.execute("DELETE FROM image_folder WHERE folder NOT IN "
                        "(SELECT f.folder FROM image i JOIN file f ON f.id = i.file_id)")

    def sources(self) -> pd.DataFrame:
        df = self._frame("SELECT s.id, s.path, s.recursive, s.added_at, s.last_scan_at, "
                         "(SELECT COUNT(*) FROM file f WHERE f.source_id = s.id AND f.status != 'missing') "
                         "FROM source s ORDER BY s.id", (),
                         ["id", "path", "recursive", "added_at", "last_scan_at", "n_files"])
        if len(df):
            df["recursive"] = df["recursive"].astype(bool)
        return df

    def _walk(self, root: str, recursive: bool, cancel) -> List[str]:
        found = []
        if recursive:
            for folder, dirs, files in os.walk(root):
                check_cancel(cancel)
                dirs.sort()
                for f in sorted(files):
                    if f.lower().endswith(CSV_EXT + IMAGE_EXT):
                        found.append(os.path.join(folder, f))
        else:
            for f in sorted(os.listdir(root)):
                p = os.path.join(root, f)
                if f.lower().endswith(CSV_EXT + IMAGE_EXT) and os.path.isfile(p):
                    found.append(p)
        return found

    def _image_channels(self, con=None) -> List[str]:
        """The channel spellings registered in the image table, the first registered (lowest id) first."""
        sql = "SELECT channel FROM image GROUP BY channel ORDER BY MIN(id)"
        rows = con.execute(sql).fetchall() if con is not None else self._query(sql)
        return [str(r[0]) for r in rows]

    def _fold_image_channels(self, con) -> int:
        """D-37: rows of one channel in two spellings (a workspace from before the fold, or files of other
        sources not read again) take the one spelling: the built-in's, else the first registered. Returns the
        number of spellings replaced."""
        spell, n = _ChannelSpelling(), 0
        for ch in self._image_channels(con):
            to = spell(ch)
            if to == ch:
                continue
            builtin = _builtin_channel(to)
            if builtin is not None:
                con.execute("UPDATE image SET channel = ?, detector = CASE WHEN detector = '' THEN ? ELSE detector "
                            "END WHERE channel = ?", (to, builtin[1], ch))
            else:
                con.execute("UPDATE image SET channel = ? WHERE channel = ?", (to, ch))
            n += 1
        return n

    def _classify(self, path: str, names: Optional[NameMap] = None,
                  patterns: Optional[Sequence[ImagePattern]] = None, channels: Sequence[str] = ()
                  ) -> Tuple[str, str, Optional[str], Optional[ColumnRoles], Optional[Any]]:
        """(kind, status, error, roles, image name) from the name and, for a csv, its first lines. An image
        file no pattern matches is kept as 'image_unmatched' (not an error: a pattern added later reads it)."""
        low = path.lower()
        if low.endswith(IMAGE_EXT):
            name = parse_image_name(os.path.basename(path), patterns, os.path.dirname(path), channels)
            if name is None:
                return "image_unmatched", "ok", None, None, None
            return "image", "ok", None, None, name
        sn = sniff_csv(path, n_rows=20, names=names)
        if sn.kind == "other_csv" and sn.reason.startswith("cannot be read"):
            return "other_csv", "error", sn.reason, None, None
        return sn.kind, "ok", None, sn.roles, None

    def scan_source(self, source_id: int, cancel=None, progress=None, sum_external: bool = False) -> ScanSummary:
        """Walk the source, register its files. `sum_external=True` (W11) then takes sumExternal of every site of its
        image folders that has its four Topography images and writes `SumEx_Site_<N>.tiff` (build_sum_external), in
        the same job after the scan is stored: progress and cancel go on, and `summary.sum_external` holds its report."""
        row = self._one("SELECT path, recursive FROM source WHERE id = ?", (int(source_id),))
        if row is None:
            raise WorkspaceError("There is no source with id %s." % source_id)
        root, recursive = row[0], bool(row[1])
        report = ProgressThrottle(progress)
        summary = ScanSummary(source_id=int(source_id))
        known = {r[0]: (r[1], r[2], r[3], r[4], r[5], r[6]) for r in self._query(
            "SELECT path, id, size, mtime, kind, status, kind_source FROM file WHERE source_id = ?",
            (int(source_id),))}
        names = self.name_map()
        patterns = self.image_patterns()
        channels = self._image_channels()
        owned_elsewhere = {r[0] for r in self._query(
            "SELECT path FROM file WHERE source_id != ?", (int(source_id),))}
        if not os.path.isdir(root):
            with self._write() as con:
                cur = con.execute("UPDATE file SET status = 'missing' WHERE source_id = ? AND status != 'missing'",
                                  (int(source_id),))
                summary.n_missing = int(cur.rowcount or 0)
                con.execute("UPDATE source SET last_scan_at = ? WHERE id = ?", (_now(), int(source_id)))
            summary.errors.append("The folder %s does not exist (or cannot be read)." % root)
            return summary
        report(0.0, "Listing %s" % root, force=True)
        try:
            paths = self._walk(root, recursive, cancel)
        except OSError as e:
            summary.errors.append("The folder %s cannot be listed: %s" % (root, e))
            paths = []
        total = max(1, len(paths))
        seen = set()
        known_wafers = [(r[0], r[1]) for r in self._query("SELECT lot, wafer FROM wafer")]
        for start in range(0, len(paths), BATCH):
            check_cancel(cancel)
            batch = []
            for p in paths[start:start + BATCH]:
                ap = os.path.abspath(p)
                if ap in owned_elsewhere:
                    continue
                seen.add(ap)
                try:
                    st = os.stat(ap)
                except OSError as e:
                    summary.errors.append("%s: %s" % (ap, e))
                    continue
                prev = known.get(ap)
                changed = prev is None or prev[1] != st.st_size or abs(float(prev[2]) - st.st_mtime) > 1e-6 \
                    or prev[4] != "ok"
                if prev is not None and not changed:
                    kind = prev[3]
                    summary.by_kind[kind] = summary.by_kind.get(kind, 0) + 1
                    summary.n_files += 1
                    continue
                kind, status, err, roles, img = self._classify(ap, names, patterns, channels)
                if prev is not None and prev[5] == "user" and prev[3] in USER_KINDS and ap.lower().endswith(CSV_EXT):
                    # the user's word on this file holds; a SEM csv keeps its stored roles
                    kind, status, err = prev[3], "ok", None
                    roles = None
                if err:
                    summary.errors.append("%s: %s" % (ap, err))
                if img is not None and img.detector == "SE" and both_detector_words(ap):
                    summary.warnings.append("%s holds both Internal and Topography: read as SE (%s)."
                                            % (os.path.basename(ap), img.channel))
                batch.append((ap, st.st_size, st.st_mtime, kind, status, err, roles, img, prev))
                summary.by_kind[kind] = summary.by_kind.get(kind, 0) + 1
                summary.n_files += 1
                if prev is None:
                    summary.n_new += 1
                elif prev[3] != kind or prev[1] != st.st_size or abs(float(prev[2]) - st.st_mtime) > 1e-6:
                    summary.n_changed += 1
            if batch:
                with self._write() as con:
                    for item in batch:
                        self._upsert_file(con, int(source_id), item, known_wafers)
            report(min(len(paths), start + BATCH) / float(total), "Scanned %d of %d files"
                   % (min(len(paths), start + BATCH), len(paths)))
        gone = [known[p][0] for p in known if p not in seen and known[p][4] != "missing"]
        with self._write() as con:
            for i in range(0, len(gone), BATCH):
                part = gone[i:i + BATCH]
                con.execute("UPDATE file SET status = 'missing' WHERE id IN (%s)" % ",".join("?" * len(part)), part)
            con.execute("UPDATE source SET last_scan_at = ? WHERE id = ?", (_now(), int(source_id)))
            self._fold_image_channels(con)
            self._propose_folder_csv(con)
        summary.n_missing = len(gone)
        report(1.0, "Scanned %d files" % summary.n_files, force=True)
        if sum_external:      # W11: after the scan is stored (its result stands whatever happens here)
            try:
                got = self.build_sum_external(source_id=int(source_id), cancel=cancel, progress=progress)
                summary.sum_external = got
                summary.warnings.extend(got["warnings"])
                if got["lacking"]:
                    summary.warnings.append("%s not written for %d site(s) lacking a Topography image." % (
                        SUM_EXTERNAL, len(got["lacking"])))
            except Cancelled:
                summary.warnings.append("%s was cancelled: the sites not done are taken when first read." % SUM_EXTERNAL)
            except (DataError, WorkspaceError) as e:
                summary.errors.append("%s: %s" % (SUM_EXTERNAL, e))
        return summary

    def _upsert_file(self, con, source_id: int, item, known_wafers) -> None:
        ap, size, mtime, kind, status, err, roles, img, prev = item
        folder, name = os.path.dirname(ap), os.path.basename(ap)
        if prev is None:
            cur = con.execute("INSERT INTO file(source_id, path, folder, name, kind, size, mtime, status, error) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (source_id, ap, folder, name, kind, int(size), float(mtime), status, err))
            file_id = int(cur.lastrowid)
        else:
            file_id = int(prev[0])
            con.execute("UPDATE file SET kind = ?, size = ?, mtime = ?, status = ?, error = ? WHERE id = ?",
                        (kind, int(size), float(mtime), status, err, file_id))
        # SEM dataset
        ds = con.execute("SELECT id, roles_json FROM sem_dataset WHERE file_id = ?", (file_id,)).fetchone()
        if kind == "sem_csv":
            if ds is None:
                base = os.path.splitext(name)[0]
                nm, k = base, 1
                while con.execute("SELECT 1 FROM sem_dataset WHERE name = ?", (nm,)).fetchone() is not None:
                    k += 1
                    nm = "%s (%d)" % (base, k)
                con.execute("INSERT INTO sem_dataset(file_id, name, roles_json, roles_source) VALUES (?, ?, ?, ?)",
                            (file_id, nm, roles.to_json() if roles else None, "scan"))
            else:
                keep = None
                if ds[1] and roles is not None:
                    try:
                        old = ColumnRoles.from_json(ds[1])
                        cols = set(roles.key_columns()) | set(roles.features) | set(roles.meta)
                        if set(old.key_columns()) | set(old.features) | set(old.meta) <= cols:
                            keep = ds[1]
                    except (DataError, ValueError, TypeError):
                        keep = None
                new_roles = (keep or roles.to_json()) if roles is not None else ds[1]
                con.execute("UPDATE sem_dataset SET roles_json = ?, features_json = NULL, careareas_json = NULL, "
                            "n_rows = NULL, n_wafers = NULL, n_dies = NULL, n_sites = NULL, summarised_at = NULL "
                            "WHERE id = ?", (new_roles, int(ds[0])))
                if roles is not None and keep is None:   # the scan's new proposal replaces the stored roles
                    con.execute("UPDATE sem_dataset SET roles_source = 'scan' WHERE id = ?", (int(ds[0]),))
                con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(ds[0]),))
        elif ds is not None:
            con.execute("DELETE FROM sem_dataset WHERE id = ?", (int(ds[0]),))
        # image
        con.execute("DELETE FROM image WHERE file_id = ?", (file_id,))
        if kind == "image" and img is not None:
            con.execute("INSERT INTO image(file_id, channel, site, detector) VALUES (?, ?, ?, ?)",
                        (file_id, img.channel, int(img.site), img.detector or ""))
            self._image_folder(con, folder, img, known_wafers)

    def _image_folder(self, con, folder: str, img, known_wafers) -> None:
        """The folder row of an image: lot and wafer a pattern read win over a guess, never over the user."""
        row = con.execute("SELECT wafer_source FROM image_folder WHERE folder = ?", (folder,)).fetchone()
        if img is not None and img.lot and img.wafer:
            if row is None or row[0] != "user":
                wid = self._wafer_id(con, img.lot, img.wafer)
                con.execute("INSERT OR REPLACE INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, ?, 'path')",
                            (folder, wid))
            return
        if row is None:
            guess = guess_wafer_from_path(folder, known_wafers)
            if guess is not None:
                wid = self._wafer_id(con, guess[0], guess[1])
                con.execute("INSERT INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, ?, 'path')",
                            (folder, wid))
            else:
                con.execute("INSERT INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, NULL, 'none')",
                            (folder,))

    @staticmethod
    def _propose_folder_csv(con) -> int:
        """D-50: each folder the user has not linked is proposed the SEM csv its lot and wafer name, when exactly one
        csv (summarised, its file not missing) holds that lot and wafer: dataset_source 'path'. A proposal is taken
        back ('none') when its csv is gone, when a second csv holds the folder's wafer too, or when its csv's summary
        no longer holds that wafer. A folder the user linked ('user', a csv or none) is never changed here. Returns
        the number of folders changed."""
        by_wafer, held = {}, {}
        for wid, did in con.execute("SELECT sw.wafer_id, sw.dataset_id FROM sem_dataset_wafer sw JOIN sem_dataset d "
                                    "ON d.id = sw.dataset_id JOIN file f ON f.id = d.file_id "
                                    "WHERE f.status != 'missing'").fetchall():
            by_wafer.setdefault(int(wid), set()).add(int(did))
            held.setdefault(int(did), set()).add(int(wid))
        gone = {int(r[0]) for r in con.execute("SELECT d.id FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                                               "WHERE f.status = 'missing'").fetchall()}
        n = 0
        for folder, wid, did, src in con.execute("SELECT folder, wafer_id, dataset_id, dataset_source FROM "
                                                 "image_folder WHERE dataset_source != 'user'").fetchall():
            names = by_wafer.get(int(wid), set()) if wid is not None else set()
            new = (None, "none")
            if len(names) == 1:
                new = (next(iter(names)), "path")
            elif (src == "path" and did is not None and wid is not None and not names and int(did) not in held
                  and int(did) not in gone):
                new = (int(did), "path")    # its csv is not summarised now (changed, read again later): kept
            if (None if did is None else int(did), str(src)) != new:
                con.execute("UPDATE image_folder SET dataset_id = ?, dataset_source = ? WHERE folder = ?",
                            (new[0], new[1], folder))
                n += 1
        return n

    def files(self, kind: Optional[str] = None) -> pd.DataFrame:
        cols = ["id", "source_id", "path", "folder", "name", "kind", "size", "mtime", "status", "error"]
        sql = "SELECT %s FROM file" % ", ".join(cols)
        params = []
        if kind is not None:
            sql += " WHERE kind = ?"
            params.append(kind)
        return self._frame(sql + " ORDER BY path", params, cols)

    # ----------------------------------------------------------------------------------- SEM datasets

    def sem_datasets(self) -> pd.DataFrame:
        """One row per SEM csv, by name: id, file_id, name (the csv's own name: its identity), path, n_rows,
        n_wafers, n_dies, n_sites, n_features, careareas, status, label (D-49: its display name, '' for none)."""
        cols = ["id", "file_id", "name", "path", "n_rows", "n_wafers", "n_dies", "n_sites", "n_features",
                "careareas", "status", "label"]
        rows = self._query("SELECT d.id, d.file_id, d.name, f.path, d.n_rows, d.n_wafers, d.n_dies, d.n_sites, "
                           "d.features_json, d.roles_json, d.careareas_json, f.status, d.label "
                           "FROM sem_dataset d JOIN file f ON f.id = d.file_id ORDER BY d.name")
        out = []
        for r in rows:
            feats = _loads_list(r[8])
            if not feats and r[9]:
                try:
                    feats = ColumnRoles.from_json(r[9]).features
                except (DataError, ValueError, TypeError):
                    feats = []
            out.append((r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], len(feats), _loads_list(r[10]), r[11],
                        str(r[12] or "")))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    # D-49 (W7-data-csv-label): a display name per SEM csv, for reading only (semlab/data/labels.py)

    def set_sem_label(self, dataset_id: int, label: Optional[str]) -> str:
        """Give SEM csv `dataset_id` the display name `label` (stripped), or clear it with None or "" (blanks only
        too). Returns the display name stored ('' when cleared). Refused with WorkspaceError, naming the other csv:
        a display name another csv has, or another csv's own name (compared with case and inner blanks folded:
        `labels.label_key`); a line break or control character inside. The csv's own name stays its identity:
        nothing is rebuilt, no cache or facts file is touched, no number changes. [any thread]"""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        text = clean_label(label)
        with self._write() as con:
            if text:
                rows = con.execute("SELECT id, name, label FROM sem_dataset").fetchall()
                clash = label_clash(text, int(dataset_id), [(int(r[0]), str(r[1]), r[2]) for r in rows])
                if clash:
                    raise WorkspaceError(clash)
            con.execute("UPDATE sem_dataset SET label = ? WHERE id = ?", (text or None, int(dataset_id)))
        return text

    def csv_labels(self, collection_id: Optional[int] = None, dataset_id: Optional[int] = None) -> CsvLabels:
        """The display names of a collection's members (ALL_SEM when neither id is given; one csv alone with
        `dataset_id`, its wafers named as load_sem_dataset names them), in one call: `CsvLabels` (datasets, names,
        wafers, sources, wafer(lot, wafer), dataset(id)). Four queries, whatever the number of wafers; no csv row is
        read and nothing is summarised (a member not summarised gives its display name, not its wafers, as `wafers()`
        gives none for it; `collection_careareas` summarises them). [any thread]"""
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("csv_labels reads a collection or a dataset, not both.")
        cid = self.one_csv_collection(dataset_id) if dataset_id is not None else \
            (ALL_SEM if collection_id is None else int(collection_id))
        members = self._members(cid)
        ids = [d for d, _ in members]
        labels, cells = {}, {}
        for i in range(0, len(ids), BATCH):
            part = ids[i:i + BATCH]
            marks = ", ".join("?" * len(part))
            for did, text in self._query("SELECT id, label FROM sem_dataset WHERE id IN (%s)" % marks, part):
                labels[int(did)] = str(text or "")
            for did, lot, waf in self._query("SELECT sw.dataset_id, w.lot, w.wafer FROM sem_dataset_wafer sw JOIN "
                                             "wafer w ON w.id = sw.wafer_id WHERE sw.dataset_id IN (%s) "
                                             "ORDER BY w.lot, w.wafer" % marks, part):
                cells.setdefault(int(did), []).append((str(lot), str(waf)))
        return CsvLabels(self._wafer_by(cid), members, labels, cells)

    def _sem_row(self, dataset_id: int):
        row = self._one("SELECT f.path, d.roles_json FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                        "WHERE d.id = ?", (int(dataset_id),))
        if row is None:
            raise WorkspaceError("There is no SEM dataset with id %s." % dataset_id)
        roles = None
        if row[1]:
            try:
                roles = ColumnRoles.from_json(row[1])
            except (DataError, ValueError, TypeError):
                roles = None
        return row[0], roles

    def _roles_hand_set(self, dataset_id: int, path: str, roles: Optional[ColumnRoles]) -> bool:
        """D-33: True when the stored roles are the user's ('user'), False when the scan proposed them. A row
        stored before schema 5 has no word: its roles are the user's unless they equal what the scan proposes
        for the file now (the scan reads 20 rows with the project's names); the answer is stored."""
        row = self._one("SELECT roles_source FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        source = row[0] if row else None
        if source in ("user", "scan"):
            return source == "user"
        if roles is None:
            return False
        sn = sniff_csv(path, n_rows=20, names=self.name_map())
        hand = sn.roles is None or sn.roles.to_json() != roles.to_json()
        try:
            with self._write() as con:
                con.execute("UPDATE sem_dataset SET roles_source = ? WHERE id = ?",
                            ("user" if hand else "scan", int(dataset_id)))
        except WorkspaceError:
            pass
        return hand

    def _sem_cache_key(self, dataset_id: int) -> Tuple[str, Optional[ColumnRoles], bool, str, NameMap]:
        """(path, stored roles, whether the user set them, the key of its table cache, the name map). D-53: when
        IMG_DX / IMG_DY of stored refined points enter the csv's table (`_refined_used`), the key carries their
        signature (`<table key>.img<hash>`), so every file named by it (facts, keys, summaries, the site books) is
        that of the table with those moves; a csv without refined points keeps its key. D-50 part C: so do its stored
        image features at the positions (`_image_state`); a csv with neither keeps its key."""
        path, roles = self._sem_row(dataset_id)
        hand = self._roles_hand_set(dataset_id, path, roles)
        names = self.name_map()
        key = table_cache_key(path, roles if hand else None, names=names)
        sig = self._image_state(int(dataset_id))[0]
        return path, roles, hand, (key + ".img" + sig if sig else key), names

    def load_sem(self, dataset_id: int, cancel=None, progress=None) -> SemTable:
        """The csv of a SEM dataset. Roles the user set are kept as they are; roles the scan proposed are
        decided again by the load over the whole file (D-33) and the stored roles follow the load. D-53: the moves
        of the csv's stored refined points (those not stale) are its features IMG_DX and IMG_DY (csv units; missing,
        as -999 reads, at every other row), after its own features (`Workspace.set_refined`)."""
        return self._load_sem_keyed(dataset_id, cancel, progress)[0]

    def _load_sem_keyed(self, dataset_id: int, cancel=None, progress=None, _raw: bool = False
                        ) -> Tuple[SemTable, str]:
        """load_sem and the key of the table cache it read (W3-data-member-facts: a member's facts go with it).
        `_raw`: the csv's own table, without the moves (summarise_sem: the csv's features)."""
        path, roles, hand, key, names = self._sem_cache_key(dataset_id)
        table = load_sem_cached(path, self.tables_dir, roles=roles if hand else None, cancel=cancel,
                                progress=progress, names=names)
        row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        table.sources = [(int(dataset_id), str(row[0]) if row else "")]  # each read unpickles its own copy
        if not hand and (roles is None or table.roles.to_json() != roles.to_json()):
            try:
                with self._write() as con:
                    con.execute("UPDATE sem_dataset SET roles_json = ?, features_json = CASE WHEN features_json IS "
                                "NULL THEN NULL ELSE ? END WHERE id = ? AND COALESCE(roles_source, '') != 'user'",
                                (table.roles.to_json(), json.dumps(list(table.features)), int(dataset_id)))
            except WorkspaceError:
                pass  # the table is right either way; the stored roles follow at the next load
        base = key.split(".img")[0]
        if _raw:
            return table, base
        # D-53: the moves read once more with their points (the key told the same state unless a set was stored or
        # an image touched in between: the key then follows the moves the table holds); D-50 part C: the image
        # features at the positions likewise, after the moves
        sig, used, tabs = self._image_state(int(dataset_id), read=True)
        if used:
            table = self._with_moves(table, used)
        if tabs:
            table = self._with_position_features(table, tabs)
        return table, (base + ".img" + sig if sig else base)

    # W3-data-member-facts: two small files beside a member's table cache, under tables/facts, named by the
    # table's key (path, size, mtime, loader version, name map, roles) and, for the facts, by what else they
    # depend on. Either one unreadable or of another version is built again; it only costs time.

    def _facts_path(self, name: str) -> str:
        return os.path.join(self.tables_dir, FACTS_FOLDER, name + ".pkl")

    @staticmethod
    def _read_facts(target: str, kind, version: str = FACTS_VERSION) -> Any:
        try:
            with open(target, "rb") as fh:
                obj = pickle.load(fh)
        except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError, ValueError, TypeError):
            return None
        return obj if isinstance(obj, kind) and getattr(obj, "version", None) == version else None

    def _write_facts(self, target: str, obj) -> None:
        try:
            atomic_pickle(obj, target)
        except OSError:
            pass  # facts that cannot be kept are read again at the next load

    def _member_summary(self, dataset_id: int) -> Tuple[_MemberFacts, Optional[str]]:
        """Pass 1 of a `dies=` load: what the feature list needs of a member, from its summary file when the
        table cache is unchanged, else from the table (and the summary is written)."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".summary")
        got = self._read_facts(target, _MemberFacts) if os.path.isfile(target) else None
        if got is not None:
            return got, key
        t, key = self._load_sem_keyed(dataset_id)
        got = _MemberFacts(t)
        self._write_facts(self._facts_path(key + ".summary"), got)
        return got, key

    def _member_keys(self, dataset_id: int, cancel=None) -> Tuple[SemTable, str]:
        """`_load_sem_keyed` with one row per (die, care area) of the member (its first) and the key columns and
        SRCROW only (W3-data-status-time): from its keys file when the table cache is unchanged, else from the
        table (and the file is written). What tem_coverage's collection read keeps of a member is the same."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".keys")
        got = self._read_facts(target, _MemberKeys, KEYS_VERSION) if os.path.isfile(target) else None
        if got is None:
            t, key = self._load_sem_keyed(dataset_id, cancel=cancel)
            got = self._keep_member_keys(key, t, force=True)
            self._keep_member_meta(key, t)
        table = replace(got.table, warnings=list(got.table.warnings))
        row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        table.sources = [(int(dataset_id), str(row[0]) if row else "")]
        return table, key

    def _keep_member_keys(self, key: Optional[str], t: SemTable, force: bool = False) -> Optional["_MemberKeys"]:
        """Write the member's keys file from its whole table `t` (as `_load_sem_keyed` returned it) when it is not
        there yet (`force`: always build it); the other loads of a member call it, so tem_coverage reads it warm."""
        if key is None:
            return None
        target = self._facts_path(key + ".keys")
        if not force and os.path.isfile(target):
            return None
        got = _MemberKeys(_keys_table(t))
        self._write_facts(target, got)
        return got

    def _member_meta(self, dataset_id: int) -> "_MemberMeta":
        """A member's metadata counts (W5-data-meta-filter) from its meta file when the table cache is unchanged,
        else from the table (and the file is written): meta_values reads only these."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".meta")
        got = self._read_facts(target, _MemberMeta, META_VERSION) if os.path.isfile(target) else None
        if got is None:
            t, key = self._load_sem_keyed(dataset_id)
            got = self._keep_member_meta(key, t, force=True)
            if got is None:
                got = _MemberMeta(t)
        return got

    def _keep_member_meta(self, key: Optional[str], t: SemTable, force: bool = False) -> Optional["_MemberMeta"]:
        """Write the member's meta file from its whole table `t` when it is not there yet (`force`: always); every
        collection load of a member calls it beside `_keep_member_keys`, so meta_values reads it warm."""
        if key is None:
            return None
        target = self._facts_path(key + ".meta")
        if not force and os.path.isfile(target):
            return None
        got = _MemberMeta(t)
        self._write_facts(target, got)
        return got

    def _member_dies(self, dataset_id: int) -> "_MemberDies":
        """A member's dies file (D-48) when the table cache is unchanged, else from the table (and written)."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".dies")
        got = self._read_facts(target, _MemberDies, DIES_VERSION) if os.path.isfile(target) else None
        if got is None:
            t, key = self._load_sem_keyed(dataset_id)
            got = self._keep_member_dies(key, t, force=True) or _MemberDies(t)
        return got

    def _keep_member_dies(self, key: Optional[str], t: SemTable, force: bool = False) -> Optional["_MemberDies"]:
        """Write the member's dies file from its whole table `t` when it is not there yet (`force`: always); every
        collection load of a member calls it beside the keys and meta files, so tem_coverage(where=) reads it warm."""
        if key is None:
            return None
        target = self._facts_path(key + ".dies")
        if not force and os.path.isfile(target):
            return None
        got = _MemberDies(t)
        self._write_facts(target, got)
        return got

    def _keys_where(self, did: int, name: str, part: pd.DataFrame, sets: Dict[str, set]) -> np.ndarray:
        """D-48: for each (die, care area) row of a member's keys `part` (with `_WCSV`, the csv's own wafer cell),
        whether the die has a row there that meets `sets`. A condition column that is the same on every row of a
        die (lot, wafer, die, care area, WAFERID_CSV, SOURCE, SOURCEID) is read on `part`; a metadata column from the
        member's dies file (each die's combinations of values, so two columns are met on one row); another column
        (one that varies inside a die, or a metadata column of too many values) from the member's rows."""
        on_part = {c: s for c, s in sets.items() if c in _DIE_CONSTANT}
        keep = _where_rows(part, None, on_part, name, did) if on_part else np.ones(len(part), dtype=bool)
        rest = {c: s for c, s in sets.items() if c not in _DIE_CONSTANT}
        if not rest or not keep.any():
            return keep
        d = self._member_dies(did)
        if all(c in d.columns for c in rest):
            src = d.df
        else:
            t = self._load_sem_keyed(did)[0]
            src = t.df.reindex(columns=[CAREAREA, LOTID, WAFERID, XINDEX, YINDEX] + list(rest))
            src = src.assign(**{CAREAREA: src[CAREAREA].astype(str), LOTID: src[LOTID].astype(str),
                                WAFERID: src[WAFERID].astype(str)})
        m = np.ones(len(src), dtype=bool)
        for c, s in rest.items():
            m &= cells_in(src[c], s) if c in src.columns else np.full(len(src), "" in s, dtype=bool)
        kept = src.loc[m, [CAREAREA, LOTID, WAFERID, XINDEX, YINDEX]].drop_duplicates()
        kept = kept.astype({XINDEX: np.int64, YINDEX: np.int64}).assign(_hit=True)
        probe = pd.DataFrame({CAREAREA: part[CAREAREA].astype(str).to_numpy(dtype=object),
                              LOTID: part[LOTID].astype(str).to_numpy(dtype=object),
                              WAFERID: part[_WCSV].to_numpy(dtype=object),
                              XINDEX: pd.to_numeric(part[XINDEX]).to_numpy(dtype=np.int64),
                              YINDEX: pd.to_numeric(part[YINDEX]).to_numpy(dtype=np.int64)})
        hit = probe.merge(kept, on=[CAREAREA, LOTID, WAFERID, XINDEX, YINDEX], how="left")["_hit"]
        return keep & hit.notna().to_numpy()

    def _whole_facts(self, key: Optional[str], part: pd.DataFrame, feats: Sequence[str], carearea: Optional[str],
                     dropped: Sequence[Tuple[str, str]], renamed: str, whole, where: Optional[list] = None
                     ) -> _WholeFacts:
        """The member's _WholeFacts from its facts file, else computed on its whole rows (`whole()`: `part`
        with its feature columns) and kept. The file's name holds the table's key, the care area, the feature
        list, the wafers the wafer rules left out, the name an unnamed wafer took, the rows and the numbers the
        groups and grids depend on; `where` (`rows.where_key`, W5-data-meta-filter): the facts of the rows a
        condition keeps (the name of a load without one is unchanged)."""
        if key is None:
            return _member_facts(whole(), feats)
        text = json.dumps([key, FACTS_VERSION, carearea, list(feats), sorted([list(w) for w in dropped]), renamed,
                           int(len(part)), GROUP_SHARE, SPLIT_RATIO, WEAK_SPLIT_RATIO, MEDIAN_RATIO, FLAT_SHARE]
                          + [["gap rule", GAP_RULE]] + ([["where", where]] if where else []))
        target = self._facts_path(key + "." + hashlib.sha1(text.encode("utf-8")).hexdigest()[:16])
        got = self._read_facts(target, _WholeFacts) if os.path.isfile(target) else None
        if got is not None and got.n_rows == len(part) and len(got.labels) == len(feats):
            return got
        got = _member_facts(whole(), feats)
        self._write_facts(target, got)
        return got

    # W11-data-mixed-units (E-594): the unit of each csv of a collection, so that positions are compared in one unit

    def _unit_factors(self, collection_id: int, dids: Optional[Sequence[int]] = None
                      ) -> Tuple[Dict[int, float], List[str]]:
        """({dataset id: factor}, words) for the members `dids` (default: every member that reads) of a collection:
        the factor that multiplies a csv's WAFERXREL, WAFERYREL and WAFERRADIUS (and IMG_DX, IMG_DY) so that every csv
        is in the finest unit of the collection (mm among um: 1000); a csv at factor 1 is not listed, {} when the
        units agree. Where each unit comes from: the csv unit kept with each member's placement (`placement.unit_nm`,
        the owner's) when every member has one; else the die pitch of each csv (a mm csv's is a thousandth of a um
        csv's: a ratio within UNIT_LOG_TOL of a power of 1000 in log10 reads as that power, anything else as the same
        unit). A member whose die pitch cannot be measured (fewer than two die indexes on both axes) and has no kept
        unit is read as written, and `words` says so when the others were converted. Never changes a member's own
        table, only the stack's positions; `words` is what the load says of it. [thread]"""
        names = dict((int(d), str(n)) for d, n in self._members(collection_id))
        ids = [int(d) for d in (dids if dids is not None else names)]
        if len(ids) < 2:
            return {}, []
        stamps = []
        for d in ids:
            try:
                stamps.append((d, names.get(d, ""), self._sem_cache_key(d)[3]))
            except (DataError, OSError, ValueError, KeyError):
                continue            # a member that does not read gives no row to compare
        stored = {}
        for d, u in self._query("SELECT dataset_id, unit_nm FROM placement WHERE unit_nm IS NOT NULL"):
            stored.setdefault(int(d), set()).add(float(u))
        stored = dict((d, next(iter(s))) for d, s in stored.items() if len(s) == 1)
        got = [s[0] for s in stamps]
        memo = self.__dict__.setdefault("_unit_memo", {})
        memo_key = (tuple(stamps), tuple(sorted((d, stored[d]) for d in got if d in stored)))
        hit = memo.get(memo_key)
        if hit is not None:
            return dict(hit[0]), list(hit[1])
        factors, words = {}, []
        if len(got) >= 2:
            hints = {}
            for d in got:
                try:
                    hints[d] = _pitch_hint(self._member_keys(d)[0].df)
                except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError):
                    hints[d] = 0.0
            known = dict((d, h) for d, h in hints.items() if h > 0.0)
            top = max(known.values()) if known else 0.0
            by_pitch = {}
            for d, h in known.items():
                lg = math.log10(top / h)
                k = int(round(lg / 3.0))
                if k > 0 and abs(lg - 3.0 * k) <= UNIT_LOG_TOL:
                    by_pitch[d] = UNIT_STEP ** k
            if all(d in stored for d in got):
                lo = min(stored[d] for d in got)
                factors = dict((d, stored[d] / lo) for d in got if stored[d] != lo)
                how = "the csv unit kept with its placement: %s nm per unit against %s"
                said = dict((d, (stored[d], lo)) for d in got)
                other = dict((d, by_pitch.get(d, 1.0)) for d in known)
                if any(abs(other[d] - factors.get(d, 1.0)) > 1e-9 * other[d] for d in known):
                    words.append("The units kept with the placements and the die pitches of the csv disagree (%s): the "
                                 "kept units are used." % "; ".join(
                                     "%s %.4g nm per unit, die pitch %.4g" % (names.get(d, str(d)), stored[d], hints[d])
                                     for d in got))
            else:
                factors = by_pitch
                how = "the die pitch read from the csv, no unit is kept with every placement: %.4g against %.4g"
                said = dict((d, (hints[d], top)) for d in got)
            by = {}
            for d in got:
                if d in factors:
                    by.setdefault(factors[d], []).append(d)
            for f, ds in sorted(by.items()):
                words.insert(0, "%s: written in a unit %g times larger than the finest of the collection (%s): their "
                                "positions (WAFERXREL, WAFERYREL, WAFERRADIUS, IMG_DX, IMG_DY) are multiplied by %g, so "
                                "that every csv is compared in one unit." % (
                                    ", ".join(names.get(d, str(d)) for d in ds), f, how % said[ds[0]], f))
            lost = [d for d in got if hints[d] <= 0.0 and d not in stored]
            if factors and lost and not all(d in stored for d in got):
                words.append("%s: the die pitch cannot be measured and no unit is kept with %s placement, so %s read "
                             "as written." % (", ".join(names.get(d, str(d)) for d in lost),
                                              "its" if len(lost) == 1 else "their",
                                              "its positions are" if len(lost) == 1 else "their positions are"))
        if len(memo) > 64:
            memo.clear()
        memo[memo_key] = (dict(factors), list(words))
        return factors, words

    # W3-data-align-facts: the whole collection's facts for the alignment, one small file per (members, care area,
    # feature rule), beside the members' facts

    def _collection_facts_name(self, collection_id: int, features: str, carearea: Optional[str],
                               where: Any = None) -> str:
        """The facts file's name: a hash of the format version, the members in order (id, dataset name, the key
        of its table cache: path, size, mtime, LOADER_VERSION, name map, roles), the feature rule, the care area
        and the constants the groups and grids depend on. The wafer rules' outcome, the feature list and the care
        area's features are decided from these, so they are named through them. `where` (D-48; a mapping or a
        `where_key` list): the condition the facts are built under, in the name when there is one."""
        if where is None or isinstance(where, Mapping):
            wk = where_key(where_sets(where))
        else:
            wk = where_key(where_sets(dict((str(c), list(v)) for c, v in where)))     # a where_key list
        members = []
        for did, name in self._members(collection_id):
            try:
                key = self._sem_cache_key(did)[3]
            except (DataError, OSError, ValueError, KeyError) as e:
                key = "error: %s" % e
            members.append([int(did), str(name), key])
        from .align import ONE_CELL
        scale = self._unit_factors(collection_id)[0]       # E-594: csv of other units are read in one (not in the name when none)
        text = json.dumps([COLLECTION_FACTS_VERSION, members, features, carearea, GROUP_SHARE, SPLIT_RATIO,
                           WEAK_SPLIT_RATIO, MEDIAN_RATIO, FLAT_SHARE, ONE_CELL, self._wafer_by(collection_id)]
                          + [["gap rule", GAP_RULE]] + ([["where", wk]] if wk else [])
                          + ([["units", sorted(scale.items())]] if scale else []))
        return "collection." + hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]

    def collection_facts(self, collection_id: int, carearea: Optional[str] = None, features: str = "union",
                         cancel=None, progress=None, where: Optional[Dict[str, Sequence[str]]] = None
                         ) -> CollectionFacts:
        """What the alignment reads from every die of a collection (contracts 1.5, 1.8; W3-data-align-facts):
        the stack's die pitch and local shift, its location groups, each feature's and each group's position
        grid with its clusters' lower bounds, every die, as `load_sem_collection(collection_id, features,
        carearea=carearea)` followed by add_local_coords, features_in_carearea and location_groups would read
        them. Kept in cache/tables/facts (about 0.1 to 1 MB); a file that does not read, or of another format,
        is built again (one pass over the members, a feature column held as float32 1/NaN).
        `where` (D-48): the facts of the rows the condition keeps, as `load_sem_collection(..., where=where)` then
        those steps read them (the condition applied before anything is computed, as the care area is): their own
        file (the condition is in its name), built once; `facts.where` says it. No row kept raises
        WorkspaceError as the load does. [thread]"""
        if features not in ("common", "union"):
            raise WorkspaceError("features is 'common' or 'union', not %r." % (features,))
        if carearea is not None:
            carearea = normalize_carearea(carearea)
        sets = where_sets(where)
        name = self._collection_facts_name(collection_id, features, carearea, where=sets)
        target = self._facts_path(name)
        got = None
        if os.path.isfile(target):
            try:
                with open(target, "rb") as fh:
                    got = pickle.load(fh)
            except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError, ValueError, TypeError,
                    IndexError, KeyError):
                got = None
        if isinstance(got, CollectionFacts) and getattr(got, "version", None) == COLLECTION_FACTS_VERSION:
            return got
        lean = self._load_collection(collection_id, features, cancel, progress, carearea, None, False, _lean=True,
                                     _where=sets or None)
        check_cancel(cancel)
        meta = list(lean.df.attrs.pop("meta", []))
        ints = list(lean.df.attrs.pop("int_columns", []))
        plan = lean.df.attrs.pop("plan", {})
        got = build_collection_facts(lean.df, lean.features)
        got.union = list(plan.get("union", lean.features))
        got.roles = plan.get("roles", lean.roles)
        got.n_members = int(plan.get("n_members", len(lean.sources)))
        got.files = dict(plan.get("files", {}))
        got.n_dropped = dict(plan.get("n_dropped", {}))
        got.source_names = dict(plan.get("source_names", lean.source_names))
        got.drop_wafers = dict(plan.get("drop_wafers", {}))
        got.unit_scale = dict(plan.get("unit_scale", {}))
        got.key = name
        got.where = where_key(sets)
        got.wafer_by = self._wafer_by(collection_id)
        got.carearea = carearea
        # W6-data-sample: a group whose csv read different grids is said on the collection too
        got.warnings = list(lean.warnings) + [n for g in got.groups for n in g.notes if is_layout_note(n)]
        got.sources = list(lean.sources)
        got.careareas = list(lean.careareas)
        got.meta = meta
        got.int_columns = ints
        del lean
        self._write_facts(target, got)
        return got

    def collection_die_rows(self, collection_id: int, dies: pd.DataFrame, carearea: Optional[str] = None,
                            features: str = "union", facts: Optional[CollectionFacts] = None,
                            where: Optional[Dict[str, Sequence[str]]] = None) -> pd.DataFrame:
        """The rows of a few dies as `load_sem_collection(collection_id, features, carearea=carearea).df` holds
        them (W3-data-align-facts: the Alignment tab draws a die it shows), read from the table cache of the
        members those dies come from only, without the guards of a `dies=` load: the same rows in the same order
        and the same values; LOTID, WAFERID, CAREAREA and SOURCE are categorical of their own categories. A die
        the collection does not hold gives no row. `facts`: the collection's facts when the caller has them.
        `where` (D-48): only the rows the condition keeps (`load_sem_collection(..., where=where).df`'s rows of
        those dies; `df.attrs[rows.WHERE_ATTR]` says it); `facts` then those of `collection_facts(..., where=)`
        (any other, every row's included, raises ConditionError naming both: W6-data-where-tidy)."""
        sets = where_sets(where)
        if facts is None:
            facts = self.collection_facts(collection_id, carearea=carearea, features=features, where=sets or None)
        check_facts_where(facts, sets, "collection_die_rows")
        need = [LOTID, WAFERID, XINDEX, YINDEX]
        if not isinstance(dies, pd.DataFrame) or any(c not in dies.columns for c in need):
            raise WorkspaceError("dies is a frame with the columns %s." % ", ".join(need))
        cols = KEY_COLUMNS + list(facts.features) + list(facts.meta) + [SRCROW]
        dies = self._dies_as_collection(collection_id, dies)       # TEM in the csv's spelling too
        d = dies[need].drop_duplicates().astype({LOTID: str, WAFERID: str})
        d = d.assign(**{XINDEX: pd.to_numeric(d[XINDEX]), YINDEX: pd.to_numeric(d[YINDEX])})
        hit = facts.dies.merge(d, on=need, how="inner")
        names = dict(self._members(collection_id))
        by_dataset = getattr(facts, "wafer_by", "dataset") == "dataset"
        rename_empty = len(names) > 1 and not by_dataset
        unit_scale = getattr(facts, "unit_scale", {}) or {}      # E-594: the factors the facts were built with
        parts = []
        for sid in pd.unique(hit[SOURCEID]):
            mine = hit.loc[hit[SOURCEID] == sid, need]
            t = self._load_sem_keyed(int(sid))[0]
            mset = set(t.features)
            src = t.df
            one = _n_wafers(src) <= 1
            if carearea is not None:
                src = src.loc[(src[CAREAREA].astype(str) == str(carearea)).to_numpy()]
            lot = src[LOTID].astype(str).to_numpy()
            waf = src[WAFERID].astype(str).to_numpy()
            waf_csv = waf
            if by_dataset:
                name = names.get(int(sid), "")
                waf = np.full(len(waf), name, dtype=object) if one else (name + ":") + waf.astype(object)
            elif rename_empty:
                waf = np.where((lot == "") & (waf == ""), names.get(int(sid), ""), waf)
            key = pd.DataFrame({LOTID: lot, WAFERID: waf, XINDEX: pd.to_numeric(src[XINDEX]).to_numpy(),
                                YINDEX: pd.to_numeric(src[YINDEX]).to_numpy()})
            on = key.merge(mine.assign(_hit=True), on=need, how="left")["_hit"].fillna(False).to_numpy(dtype=bool)
            part = src.loc[on]
            not_feat = [f for f in facts.features if f not in mset and f in part.columns]
            if not_feat:
                part = part.drop(columns=not_feat)
            part = _scale_positions(part.reindex(columns=cols), unit_scale.get(int(sid), 1.0), False)    # E-594
            part[WAFERID] = waf[on]
            if by_dataset:
                part[WAFERID_CSV] = waf_csv[on].astype(object)
            part[SOURCE] = names.get(int(sid), "")
            part[SOURCEID] = np.int64(sid)
            parts.append(part)
        if parts:
            out = pd.concat(parts, ignore_index=True, sort=False)
        else:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in cols + [SOURCE, SOURCEID]})
        if sets:
            lack = [c for c in sets if c not in out.columns]
            if lack:
                raise DataError("where names %s, which the rows of the SEM collection do not have (its metadata "
                                "columns: %s)." % (", ".join(lack), ", ".join(facts.meta) if facts.meta else "none"))
            # D-48: the rows the condition keeps, as the load keeps them (each row tested as the stack spells it)
            out = filter_rows(out, sets).reset_index(drop=True)
        for c in facts.int_columns:
            if c in out.columns and len(out):
                out[c] = out[c].astype(np.int64)
        for c in facts.features:
            if out[c].dtype != np.float64:
                out[c] = out[c].astype(np.float64)
        for c in (SOURCE, LOTID, WAFERID, CAREAREA):
            out[c] = out[c].astype("category")
        return out

    # W3-data-collection-plan (E-251, E-252; D-39): predicting a collection one csv at a time

    def collection_plan(self, collection_id: int, carearea: Optional[str] = None, features: str = "union",
                        cancel=None, progress=None, where: Optional[Dict[str, Sequence[str]]] = None
                        ) -> CollectionPlan:
        """What the collection decides on its whole members (CollectionPlan), from its facts (contracts 1.8: kept
        in cache/tables/facts, named by the members' table keys, so a changed csv, name map or roles gives a new
        plan). Warm: no csv row is read. Cold: one pass over the members builds the facts and leaves each member's
        table cache, so `load_sem_member` reads the cache. `carearea=None`: the collection's only care area
        (DataError naming them when it has several). `where` (D-48): the plan of the rows the condition keeps
        (`collection_facts(..., where=)`); `plan.where` says it, and `load_sem_member(plan, ...)` takes the same
        condition. [thread]"""
        if carearea is None:
            cas = list(self.collection_careareas(collection_id)) or [""]
            if len(cas) > 1:
                raise DataError("The SEM collection has %d care areas (%s): a prediction is of one care area (D-27), "
                                "pass carearea=." % (len(cas), ", ".join(a if a else "(none)" for a in cas)))
            carearea = cas[0]
        facts = self.collection_facts(collection_id, carearea=normalize_carearea(carearea), features=features,
                                      cancel=cancel, progress=progress, where=where)
        plan = CollectionPlan(facts, collection_id)
        # D-49: the members' display names as of this call (read here, never part of the facts)
        plan.labels = dict(self.csv_labels(collection_id).datasets)
        return plan

    def load_sem_member(self, plan: CollectionPlan, dataset_id: int, cancel=None, progress=None,
                        where: Optional[Dict[str, Sequence[str]]] = None) -> Optional[SemTable]:
        """One member's rows as the stacked collection holds them (`load_sem_collection(plan.collection_id,
        features, carearea=plan.carearea).df`, the rows with SOURCEID == dataset_id, index from 0): the stack's
        columns (a feature the member lacks, or holds as text, is NaN), the care area's rows, an empty lot and
        wafer named after the dataset, the wafer rules' rows left out, SOURCE and SOURCEID, the same dtypes. The
        SemTable's features, roles and source_names are the plan's, `careareas` the plan's one, `sources` and
        `files` this member's, `warnings` empty. None when the member gives no row. `where` (W5-data-meta-filter):
        only the rows `rows.filter_rows(df, where)` keeps (the stack's `load_sem_collection(..., where=)` rows of
        this member; the plan, its features among them, stays the whole collection's); None when none is
        left. D-48: a plan made under a condition (`collection_plan(..., where=)`) takes that condition only
        (another, or none, raises DataError); `df.attrs[rows.WHERE_ATTR]` says the condition. [thread]"""
        import dataclasses
        sets = where_sets(where)
        check_facts_where(plan, sets, "load_sem_member")
        if sets:
            lack = [c for c in sets if c not in set(plan.columns) | {SOURCE, SOURCEID}]
            if lack:
                raise DataError("where names %s, which the rows of the SEM collection do not have (its metadata "
                                "columns: %s)." % (", ".join(lack), ", ".join(plan.meta) if plan.meta else "none"))
        names = dict(plan.sources)
        if int(dataset_id) not in names:
            return None
        name = names[int(dataset_id)]
        area = str(plan.carearea if plan.carearea is not None else "")
        t = self.load_sem(int(dataset_id), cancel=cancel, progress=progress)
        mine = set(t.features)
        not_feat = [f for f in plan.union if f not in mine and f in t.df.columns]
        src = t.df.drop(columns=not_feat) if not_feat else t.df
        by_dataset = getattr(plan, "wafer_by", "dataset") == "dataset"
        n_csv_wafers = _n_wafers(src) if by_dataset else 0
        part = src.reindex(columns=KEY_COLUMNS + list(plan.union) + list(plan.meta) + [SRCROW])
        sel = (part[CAREAREA].astype(str) == area).to_numpy()
        if not sel.any():
            return None
        if not sel.all():
            part = part.loc[sel].reset_index(drop=True)
        if by_dataset:
            part = _wafers_by_dataset(part, name, n_csv_wafers <= 1)
        elif plan.n_members > 1:
            empty = ((part[LOTID] == "") & (part[WAFERID] == "")).to_numpy()
            if empty.any():
                part.loc[empty, WAFERID] = name
        drop = plan.drop_wafers.get(int(dataset_id)) or set()
        if drop:
            lab = list(zip(part[LOTID].astype(str), part[WAFERID].astype(str)))
            keep = np.array([w not in drop for w in lab], dtype=bool)
            part = part.loc[keep]
        if not len(part):
            return None
        gone = [c for c in part.columns if c not in plan.columns]
        part = part.drop(columns=gone).reset_index(drop=True)
        part = _scale_positions(part, getattr(plan, "unit_scale", {}).get(int(dataset_id), 1.0), False)   # E-594
        part[SOURCE] = name
        part[SOURCEID] = np.int64(dataset_id)
        if sets:
            wkeep = np.ones(len(part), dtype=bool)
            for col, allowed in sets.items():
                wkeep &= cells_in(part[col], allowed)
            if not wkeep.any():
                return None
            if not wkeep.all():
                part = part.loc[wkeep].reset_index(drop=True)
        for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW):
            if c in part.columns and part[c].dtype != np.int64 and not part[c].isna().any():
                part[c] = part[c].astype(np.int64)
        for c in plan.features:
            if part[c].dtype != np.float64:
                part[c] = part[c].astype(np.float64)
        for c in (SOURCE, LOTID, WAFERID, CAREAREA):
            part[c] = part[c].astype("category")
        if sets:
            part.attrs[WHERE_ATTR] = where_key(sets)
        return dataclasses.replace(t, path="", df=part, roles=plan.roles, features=list(plan.features),
                                   careareas=[area], n_dropped_rows=plan.n_dropped.get(int(dataset_id), 0),
                                   warnings=[], source_names=dict(plan.source_names), sources=[(int(dataset_id), name)],
                                   files=[plan.files.get(int(dataset_id), ("", -1, -1))])

    def summarise_sem(self, dataset_id: int, cancel=None, progress=None) -> None:
        # the csv's own table: its stored features are the file's (D-53's moves are the workspace's, not stored here)
        table = self._load_sem_keyed(dataset_id, cancel=cancel, progress=progress, _raw=True)[0]
        check_cancel(cancel)
        df = table.df
        per_wafer = df.groupby([LOTID, WAFERID], sort=True, observed=True).agg(n_rows=(XINDEX, "size"))
        dies = df[DIE_KEYS].drop_duplicates()
        per_wafer["n_dies"] = dies.groupby([LOTID, WAFERID], observed=True).size()
        sites = df.loc[df[SITE] >= 0, [LOTID, WAFERID, SITE]].drop_duplicates()
        with self._write() as con:
            con.execute("UPDATE sem_dataset SET roles_json = ?, features_json = ?, careareas_json = ?, n_rows = ?, "
                        "n_wafers = ?, n_dies = ?, n_sites = ?, summarised_at = ? WHERE id = ?",
                        (table.roles.to_json(), json.dumps(list(table.features)), json.dumps(list(table.careareas)),
                         int(len(df)), int(len(per_wafer)), int(len(dies)), int(len(sites)), _now(), int(dataset_id)))
            con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(dataset_id),))
            for (lot, waf), r in per_wafer.iterrows():
                wid = self._wafer_id(con, lot, waf)
                con.execute("INSERT INTO sem_dataset_wafer(dataset_id, wafer_id, n_dies, n_rows) VALUES (?, ?, ?, ?)",
                            (int(dataset_id), wid, int(r["n_dies"]), int(r["n_rows"])))
            self._reguess_folders(con)

    def _reguess_folders(self, con) -> None:
        """The lot and wafer of each folder not set by hand, guessed from its path again now that more lots and wafers
        are known: a folder with none takes a guess; a folder whose guess named its wafer only (made while fewer were
        known: qa's `placed`, images/LOT06/W01 took LOT05/W01 while only LOT05's csv were summarised, W8) takes the
        guess made now, or none when the path no longer tells one. A guess that named both the lot and the wafer of
        the path stays, and so does a lot and wafer the images' own names gave (a pattern with {lot} and {wafer}).
        Then each folder is proposed its csv (`_propose_folder_csv`)."""
        known = [(r[0], r[1]) for r in con.execute("SELECT lot, wafer FROM wafer").fetchall()]
        patterns = None
        for folder, wid, src, lot, waf in con.execute(
                "SELECT fo.folder, fo.wafer_id, fo.wafer_source, w.lot, w.wafer FROM image_folder fo LEFT JOIN wafer w "
                "ON w.id = fo.wafer_id WHERE fo.wafer_source IN ('none', 'path')").fetchall():
            guess = guess_wafer_from_path(folder, known)
            if src == "none":
                if guess is not None:
                    wid = self._wafer_id(con, guess[0], guess[1])
                    con.execute("UPDATE image_folder SET wafer_id = ?, wafer_source = 'path' WHERE folder = ?",
                                (wid, folder))
                continue
            now = None if wid is None else (str(lot), str(waf))
            if guess == now:
                continue
            parts = path_parts(folder)
            if now is not None and now[0] and now[0].lower() in parts and now[1].lower() in parts:
                continue                       # the path names both: the guess was not of the wafer alone
            row = con.execute("SELECT f.name FROM file f JOIN image i ON i.file_id = f.id WHERE f.folder = ? "
                              "ORDER BY f.id LIMIT 1", (folder,)).fetchone()
            if row is not None:
                if patterns is None:
                    patterns = self.image_patterns()
                name = parse_image_name(str(row[0]), patterns, folder)
                if name is not None and name.lot and name.wafer:
                    continue                   # the images' names give the lot and wafer: not a guess
            if guess is None:
                con.execute("UPDATE image_folder SET wafer_id = NULL, wafer_source = 'none' WHERE folder = ?",
                            (folder,))
            else:
                con.execute("UPDATE image_folder SET wafer_id = ?, wafer_source = 'path' WHERE folder = ?",
                            (self._wafer_id(con, guess[0], guess[1]), folder))
        self._propose_folder_csv(con)

    def set_sem_roles(self, dataset_id: int, roles: ColumnRoles) -> None:
        self._need("sem_dataset", dataset_id, "SEM dataset")
        with self._write() as con:
            con.execute("UPDATE sem_dataset SET roles_json = ?, roles_source = 'user', features_json = NULL, "
                        "careareas_json = NULL, n_rows = NULL, n_wafers = NULL, n_dies = NULL, n_sites = NULL, "
                        "summarised_at = NULL WHERE id = ?", (roles.to_json(), int(dataset_id)))
            con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(dataset_id),))

    def wafers(self, dataset_id: Optional[int] = None) -> pd.DataFrame:
        cols = [LOTID, WAFERID, "n_dies", "n_rows"]
        if dataset_id is not None:
            self._need("sem_dataset", dataset_id, "SEM dataset")
            return self._frame("SELECT w.lot, w.wafer, sw.n_dies, sw.n_rows FROM sem_dataset_wafer sw "
                               "JOIN wafer w ON w.id = sw.wafer_id WHERE sw.dataset_id = ? ORDER BY w.lot, w.wafer",
                               (int(dataset_id),), cols)
        return self._frame("SELECT w.lot, w.wafer, SUM(sw.n_dies), SUM(sw.n_rows) FROM wafer w "
                           "LEFT JOIN sem_dataset_wafer sw ON sw.wafer_id = w.id GROUP BY w.id ORDER BY w.lot, w.wafer",
                           (), cols)

    # ----------------------------------------------------------------------------------- TEM datasets

    def tem_datasets(self) -> pd.DataFrame:
        cols = ["id", "name", "origin", "path", "structures", "n_values", "n_dies", "n_wafers", "updated_at"]
        rows = self._query(
            "SELECT t.id, t.name, t.origin, COALESCE(f.path, ''), t.structures_json, "
            "(SELECT COUNT(*) FROM tem_value v WHERE v.tem_dataset_id = t.id), "
            "(SELECT COUNT(*) FROM (SELECT DISTINCT wafer_id, xindex, yindex, dataset FROM tem_value v "
            "  WHERE v.tem_dataset_id = t.id)), "
            "(SELECT COUNT(*) FROM (SELECT DISTINCT wafer_id, dataset FROM tem_value v WHERE v.tem_dataset_id = t.id)), "
            "t.updated_at "
            "FROM tem_dataset t LEFT JOIN file f ON f.id = t.file_id ORDER BY t.name")
        out = [(r[0], r[1], r[2], r[3], _loads_list(r[4]), r[5], r[6], r[7], r[8]) for r in rows]
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    @staticmethod
    def _prepare_values(values: pd.DataFrame, structures: Sequence[str]) -> Tuple[pd.DataFrame, List[str]]:
        need = [LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, TEM]
        missing = [c for c in need if c not in values.columns]
        if missing:
            raise WorkspaceError("The TEM values lack the column%s %s." % ("s" if len(missing) > 1 else "",
                                                                          ", ".join(missing)))
        v = values[need].copy()
        # D-42: the csv dataset a row names; a frame without the column names none
        v[DATASET] = dataset_cells(values[DATASET]) if DATASET in values.columns else ""
        # to_float: a value or die number handed as text with U+2212 keeps its sign (D-23)
        v[TEM] = to_float(v[TEM])
        v[XINDEX] = to_float(v[XINDEX])
        v[YINDEX] = to_float(v[YINDEX])
        v = v.loc[v[TEM].notna() & v[XINDEX].notna() & v[YINDEX].notna()]
        v[LOTID] = map_text(v[LOTID], normalize_wafer_text)   # D-29: '3.0' is '3'
        v[WAFERID] = map_text(v[WAFERID], normalize_wafer_text)
        v[STRUCTURE] = v[STRUCTURE].astype(str).str.strip()
        v[XINDEX] = v[XINDEX].astype(np.int64)
        v[YINDEX] = v[YINDEX].astype(np.int64)
        v = v.groupby([LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, DATASET], as_index=False, sort=False,
                      observed=True)[TEM].mean()
        structs = [str(s) for s in structures]
        extra = sorted(set(v[STRUCTURE].tolist()) - set(structs), key=natural_key)
        return v, structs + extra

    def _insert_values(self, con, tem_id: int, v: pd.DataFrame) -> None:
        wafer_ids = {}
        for lot, waf in v[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None):
            wafer_ids[(lot, waf)] = self._wafer_id(con, lot, waf)
        wid = [wafer_ids[k] for k in zip(v[LOTID].tolist(), v[WAFERID].tolist())]
        rows = list(zip([int(tem_id)] * len(v), wid, v[XINDEX].astype(int).tolist(), v[YINDEX].astype(int).tolist(),
                        v[STRUCTURE].tolist(), v[TEM].astype(float).tolist(), v[DATASET].astype(str).tolist()))
        con.executemany("INSERT INTO tem_value(tem_dataset_id, wafer_id, xindex, yindex, structure, value, dataset) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)

    def create_tem_dataset(self, name: str, values: pd.DataFrame, structures: Sequence[str],
                           origin: str = "manual", file_id: Optional[int] = None,
                           mapping=None) -> int:
        name = str(name).strip()
        if not name:
            raise WorkspaceError("A TEM dataset needs a name.")
        if origin not in ("file", "manual"):
            raise WorkspaceError("The origin of a TEM dataset is 'file' or 'manual', not %r." % (origin,))
        if file_id is not None:
            self._need("file", file_id, "file")
        v, structs = self._prepare_values(values, structures)
        now = _now()
        with self._write() as con:
            if con.execute("SELECT 1 FROM tem_dataset WHERE name = ?", (name,)).fetchone() is not None:
                raise WorkspaceError("A TEM dataset named %s exists already." % name)
            cur = con.execute("INSERT INTO tem_dataset(name, origin, file_id, mapping_json, structures_json, "
                              "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (name, origin, int(file_id) if file_id is not None else None,
                               mapping.to_json() if mapping is not None else None, json.dumps(structs), now, now))
            tem_id = int(cur.lastrowid)
            self._insert_values(con, tem_id, v)
        return tem_id

    def tem_values(self, tem_dataset_id: int) -> pd.DataFrame:
        row = self._one("SELECT structures_json FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))
        if row is None:
            raise WorkspaceError("There is no TEM dataset with id %s." % tem_dataset_id)
        structs = [str(s) for s in _loads_list(row[0])]
        rows = self._query("SELECT w.lot, w.wafer, v.xindex, v.yindex, v.structure, v.value, v.dataset FROM tem_value v "
                           "JOIN wafer w ON w.id = v.wafer_id WHERE v.tem_dataset_id = ?", (int(tem_dataset_id),))
        extra = sorted({r[4] for r in rows} - set(structs), key=natural_key)
        structs = structs + extra
        order = {s: i for i, s in enumerate(structs)}
        out = pd.DataFrame({
            LOTID: pd.Series([r[0] for r in rows], dtype=object),
            WAFERID: pd.Series([r[1] for r in rows], dtype=object),
            XINDEX: pd.Series([r[2] for r in rows], dtype=np.int64),
            YINDEX: pd.Series([r[3] for r in rows], dtype=np.int64),
            STRUCTURE: pd.Series([r[4] for r in rows], dtype=object),
            ORD: pd.Series([order[r[4]] for r in rows], dtype=np.int64),
            TEM: pd.Series([r[5] for r in rows], dtype=np.float64),
            DATASET: pd.Series([r[6] for r in rows], dtype=object),
        })
        # D-42: DATASET last ('' on every row stored before or read without the column); a csv's rows together
        out = out.sort_values([DATASET] + DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
        out.attrs["structures"] = structs
        out.attrs["warnings"] = []
        return out

    def replace_tem_values(self, tem_dataset_id: int, values: pd.DataFrame,
                           structures: Optional[Sequence[str]] = None) -> None:
        row = self._one("SELECT structures_json FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))
        if row is None:
            raise WorkspaceError("There is no TEM dataset with id %s." % tem_dataset_id)
        base = list(structures) if structures is not None else _loads_list(row[0])
        v, structs = self._prepare_values(values, base)
        with self._write() as con:
            con.execute("DELETE FROM tem_value WHERE tem_dataset_id = ?", (int(tem_dataset_id),))
            self._insert_values(con, int(tem_dataset_id), v)
            con.execute("UPDATE tem_dataset SET structures_json = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(structs), _now(), int(tem_dataset_id)))

    def rename_tem_dataset(self, tem_dataset_id: int, name: str) -> None:
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        name = str(name).strip()
        if not name:
            raise WorkspaceError("A TEM dataset needs a name.")
        with self._write() as con:
            row = con.execute("SELECT id FROM tem_dataset WHERE name = ?", (name,)).fetchone()
            if row is not None and int(row[0]) != int(tem_dataset_id):
                raise WorkspaceError("A TEM dataset named %s exists already." % name)
            con.execute("UPDATE tem_dataset SET name = ?, updated_at = ? WHERE id = ?",
                        (name, _now(), int(tem_dataset_id)))

    def delete_tem_dataset(self, tem_dataset_id: int) -> None:
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        with self._write() as con:
            con.execute("DELETE FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))

    # ------------------------------------------------------------------------------------- alignments

    @staticmethod
    def _wafer_key(wafer: Optional[Tuple[str, str]]) -> str:
        if wafer is None:
            return ""
        return "%s|%s" % (str(wafer[0]).strip(), str(wafer[1]).strip())

    # care areas (D-27): carearea=None means the csv's (collection's, project's) only care area

    def _dataset_careareas(self, dataset_id: int) -> List[str]:
        """The care areas of one SEM dataset, from its summary (summarised now when it is not yet)."""
        row = self._one("SELECT careareas_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        if row is None:
            raise WorkspaceError("There is no SEM dataset with id %s." % dataset_id)
        if row[0] is None:
            self.summarise_sem(dataset_id)
            row = self._one("SELECT careareas_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        return sort_careareas(normalize_carearea(a) for a in _loads_list(row[0] if row else None))

    @staticmethod
    def _pick_carearea(carearea: Optional[str], areas: Sequence[str], what: str) -> str:
        if carearea is not None:
            ca = normalize_carearea(carearea)  # D-29: 1, "1" and 1.0 are one care area
            if ca == UNKNOWN_CAREAREA:
                raise WorkspaceError("'?' marks alignments stored before care areas were kept apart; it is not "
                                     "a care area.")
            return ca
        areas = sort_careareas(normalize_carearea(a) for a in areas)
        if len(areas) > 1:
            raise DataError("%s has %d care areas (%s): an alignment belongs to one care area, pass carearea="
                            % (what, len(areas), ", ".join(a if a else "(none)" for a in areas)))
        return areas[0] if areas else ""

    def _sem_carearea(self, sem_dataset_id: int, carearea: Optional[str]) -> str:
        if carearea is not None:
            return self._pick_carearea(carearea, [], "")
        row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(sem_dataset_id),))
        return self._pick_carearea(None, self._dataset_careareas(sem_dataset_id),
                                   "The csv %s" % (row[0] if row else sem_dataset_id))

    def _project_carearea(self, carearea: Optional[str]) -> str:
        """None: the project's only care area over its summarised SEM csv (else over its stored alignments)."""
        if carearea is not None:
            return self._pick_carearea(carearea, [], "")
        # every SEM csv counts (one not summarised yet is summarised now, through the cache), so the answer
        # does not change as summaries arrive; a csv that does not load has no care area to offer
        areas = set()
        for (did,) in self._query("SELECT d.id FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                                  "WHERE f.status != 'missing'"):
            try:
                areas.update(self._dataset_careareas(int(did)))
            except DataError:
                continue
        return self._pick_carearea(None, areas, "The project")

    def save_alignment(self, tem_dataset_id: int, sem_dataset_id: int, group_key: str,
                       spec: AlignmentSpec, score: Optional[Dict[str, Any]] = None,
                       source: str = "user", wafer: Optional[Tuple[str, str]] = None,
                       carearea: Optional[str] = None, feature: str = "",
                       where: Optional[Dict[str, Sequence[str]]] = None) -> None:
        """`feature` (D-32): the feature the alignment was found with, '' for a pooled search. `where` (D-48): the
        condition of the rows it was found on (None: every row), kept with it (`alignment_rows` gives it back)."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        self._need("sem_dataset", sem_dataset_id, "SEM dataset")
        if source not in ("auto", "user"):
            raise WorkspaceError("The source of an alignment is 'auto' or 'user', not %r." % (source,))
        ca = self._sem_carearea(sem_dataset_id, carearea)
        score_json = json.dumps(_clean_json(score)) if score is not None else None
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO alignment(tem_dataset_id, sem_dataset_id, carearea, group_key, "
                        "wafer_key, spec_json, score_json, source, updated_at, feature, where_json) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(tem_dataset_id), int(sem_dataset_id), ca, str(group_key), self._wafer_key(wafer),
                         spec.to_json(), score_json, source, _now(), str(feature or ""), where_json(where)))

    def delete_alignment(self, tem_dataset_id: int, sem_dataset_id: int, group_key: str,
                         wafer: Optional[Tuple[str, str]] = None, carearea: Optional[str] = None) -> None:
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        self._need("sem_dataset", sem_dataset_id, "SEM dataset")
        ca = self._sem_carearea(sem_dataset_id, carearea)
        with self._write() as con:
            con.execute("DELETE FROM alignment WHERE tem_dataset_id = ? AND sem_dataset_id = ? AND carearea = ? "
                        "AND group_key = ? AND wafer_key = ?",
                        (int(tem_dataset_id), int(sem_dataset_id), ca, str(group_key), self._wafer_key(wafer)))

    def alignments(self, tem_dataset_id: int, sem_dataset_id: int, carearea: Optional[str] = None
                   ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]:
        """(this pair's own alignments by group key, overrides by wafer), of one care area (D-27). The wafers of
        the overrides are spelled as `load_sem_dataset` spells the csv's wafers (W5-data-single-csv: ALL_SEM's rule),
        whichever spelling they were stored under (the csv's own cells, or a collection's by dataset)."""
        defaults, stored = self._stored_alignments(tem_dataset_id, sem_dataset_id, carearea)
        if not stored:
            return defaults, stored
        by_dataset = self._wafer_by(ALL_SEM) == "dataset"
        name = str(self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(sem_dataset_id),))[0])
        cells = self._member_wafers(sem_dataset_id)
        one = len(cells) <= 1
        cset = set(cells)
        overrides = {}
        for w, specs in self._overrides_as_cells(stored, name, cells).items():
            # a key naming no wafer of the csv stays as stored (it reaches no row either way)
            key = (w[0], _dataset_wafer(name, w[1], one)) if by_dataset and w in cset else w
            overrides.setdefault(key, {}).update(specs)
        return defaults, overrides

    @staticmethod
    def _overrides_as_cells(stored: Dict[Tuple[str, str], Dict[str, AlignmentSpec]], name: str,
                            cells: Sequence[Tuple[str, str]]) -> Dict[Tuple[str, str], Dict[str, AlignmentSpec]]:
        """Stored overrides of one csv by the csv's own (lot, wafer) cells: a key stored in a collection's spelling by
        dataset (`name`, or `name:<wafer id>`) goes to the csv's wafer it names; a key of the csv's cells stays and
        wins over the same wafer stored the other way; a key naming no wafer of the csv stays as stored."""
        cset = set(cells)
        one = len(cells) <= 1
        out, exact = {}, {}
        for (lot, w), specs in stored.items():
            lot, w = str(lot), str(w)
            if (lot, w) in cset:
                exact.setdefault((lot, w), {}).update(specs)
                continue
            key = (lot, w)
            if w == name and one and cells:
                key = (lot, cells[0][1]) if (lot, cells[0][1]) in cset else cells[0]
            elif w.startswith(name + ":") and (lot, w[len(name) + 1:]) in cset:
                key = (lot, w[len(name) + 1:])
            out.setdefault(key, {}).update(specs)
        for key, specs in exact.items():
            out.setdefault(key, {}).update(specs)       # the csv's own spelling last: it wins
        return out

    def _stored_alignments(self, tem_dataset_id: int, sem_dataset_id: int, carearea: Optional[str] = None
                           ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]:
        """alignments() as stored: the overrides by the wafer key they were saved under."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        self._need("sem_dataset", sem_dataset_id, "SEM dataset")
        ca = self._sem_carearea(sem_dataset_id, carearea)
        rows = self._query("SELECT group_key, wafer_key, spec_json FROM alignment WHERE tem_dataset_id = ? "
                           "AND sem_dataset_id = ? AND carearea = ? ORDER BY group_key, wafer_key",
                           (int(tem_dataset_id), int(sem_dataset_id), ca))
        defaults, overrides = {}, {}
        for key, wkey, spec in rows:
            try:
                s = AlignmentSpec.from_json(spec)
            except (ValueError, TypeError):
                continue
            if wkey == "":
                defaults[key] = s
            else:
                lot, _, waf = wkey.partition("|")
                overrides.setdefault((lot, waf), {})[key] = s
        return defaults, overrides

    def alignment_rows(self, tem_dataset_id: int, sem_dataset_id: int, carearea: Optional[str] = None,
                       where: Optional[Dict[str, Sequence[str]]] = None) -> pd.DataFrame:
        """The stored alignments of one care area with score and source, plus the rows kept under '?' (stored
        before care areas were kept apart: the UI says "align again"); columns `carearea`, `feature`, then (D-48)
        `where`, the condition it was found under ({column: values}, {} for every row), and `where_differs`,
        whether that is not the condition `where` of this read (None: every row). An alignment found under
        another condition is given back, marked, never left out."""
        cols = ["group_key", "wafer_key", "spec", "score", "source", "updated_at", "carearea", "feature", "where",
                "where_differs"]
        ca = self._sem_carearea(sem_dataset_id, carearea)
        now = where_of(where)
        rows = self._query("SELECT group_key, wafer_key, spec_json, score_json, source, updated_at, carearea, "
                           "feature, where_json FROM alignment WHERE tem_dataset_id = ? AND sem_dataset_id = ? "
                           "AND carearea IN (?, ?) ORDER BY carearea = ?, group_key, wafer_key",
                           (int(tem_dataset_id), int(sem_dataset_id), ca, UNKNOWN_CAREAREA, UNKNOWN_CAREAREA))
        out = [(r[0], r[1], AlignmentSpec.from_json(r[2]), json.loads(r[3]) if r[3] else None, r[4], r[5], r[6],
                r[7] or "", where_of(r[8]), where_of(r[8]) != now) for r in rows]
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=bool if c == "where_differs" else object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    # ----------------------------------------------------------------- collections of SEM csv (D-25)

    def _members(self, collection_id: int) -> List[Tuple[int, str]]:
        """(dataset id, name) of a collection's members, in member order. ALL_SEM: every SEM csv whose file
        is not missing, by name. A one-csv id (`one_csv_collection`, < 0): that dataset alone."""
        if int(collection_id) < 0:
            did = -int(collection_id)
            self._need("sem_dataset", did, "SEM dataset")
            rows = self._query("SELECT id, name FROM sem_dataset WHERE id = ?", (did,))
        elif int(collection_id) == ALL_SEM:
            rows = self._query("SELECT d.id, d.name FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                               "WHERE f.status != 'missing' ORDER BY d.name, d.id")
        else:
            self._need("sem_collection", collection_id, "SEM collection")
            rows = self._query("SELECT d.id, d.name FROM sem_collection_member m JOIN sem_dataset d "
                               "ON d.id = m.dataset_id WHERE m.collection_id = ? ORDER BY m.position, d.id",
                               (int(collection_id),))
        return [(int(r[0]), str(r[1])) for r in rows]

    @staticmethod
    def _check_wafer_by(wafer_by) -> str:
        w = str(wafer_by).strip().lower() if wafer_by is not None else ""
        if w not in WAFER_BY:
            raise WorkspaceError("wafer_by is %s, not %r." % (" or ".join("'%s'" % x for x in WAFER_BY), wafer_by))
        return w

    def _wafer_by(self, collection_id: int) -> str:
        """What a wafer of the collection is (D-41, D-45): 'dataset' (the default, also for ALL_SEM and a
        collection stored before) or 'ids'. One csv picked alone (a one-csv id) follows ALL_SEM's rule."""
        if int(collection_id) <= ALL_SEM:
            got = self._meta(ALL_SEM_WAFER_BY)
        else:
            row = self._one("SELECT wafer_by FROM sem_collection WHERE id = ?", (int(collection_id),))
            got = row[0] if row else None
        return got if got in WAFER_BY else WAFER_BY[0]

    def sem_collections(self) -> pd.DataFrame:
        """id, name, members, n_members, n_wafers, n_dies, n_rows, builtin, wafer_by; ALL_SEM first, then by name.
        The counts come from the members' summaries; None while a member is not summarised. Under wafer_by
        'dataset' each member's (lot, wafer) is a wafer of its own (D-41, D-45)."""
        cols = ["id", "name", "members", "n_members", "n_wafers", "n_dies", "n_rows", "builtin", "wafer_by"]
        n_rows = {int(r[0]): r[1] for r in self._query("SELECT id, n_rows FROM sem_dataset")}
        per_wafer = {}
        for did, lot, waf, nd in self._query("SELECT sw.dataset_id, w.lot, w.wafer, sw.n_dies FROM sem_dataset_wafer sw "
                                             "JOIN wafer w ON w.id = sw.wafer_id"):
            per_wafer.setdefault(int(did), []).append((str(lot), str(waf), int(nd or 0)))
        out = []
        named = [(ALL_SEM, ALL_SEM_NAME, True)] + [
            (int(r[0]), str(r[1]), False) for r in self._query("SELECT id, name FROM sem_collection ORDER BY name")]
        for cid, name, builtin in named:
            members = [m[0] for m in self._members(cid)]
            by = self._wafer_by(cid)
            if members and all(n_rows.get(m) is not None for m in members):
                wafers = set()
                n_d = 0
                for m in members:
                    for lot, waf, nd in per_wafer.get(m, []):
                        if by == "dataset":
                            wafers.add(("#%d" % m, lot, waf))
                        else:
                            # an empty lot and wafer is the member's own wafer (load_sem_collection names it)
                            wafers.add((lot, waf) if (lot or waf) or len(members) == 1 else ("#%d" % m, ""))
                        n_d += nd
                counts = (len(wafers), n_d, int(sum(int(n_rows[m]) for m in members)))
            elif not members:
                counts = (0, 0, 0)
            else:
                counts = (None, None, None)
            out.append((cid, name, members, len(members)) + counts + (builtin, by))
        return pd.DataFrame.from_records(out, columns=cols)

    def _check_members(self, dataset_ids: Sequence[int]) -> List[int]:
        ids = []
        for d in dataset_ids:
            d = int(d)
            if d not in ids:
                self._need("sem_dataset", d, "SEM dataset")
                ids.append(d)
        return ids

    def _collection_name(self, con, name: str, own_id: Optional[int]) -> str:
        name = str(name).strip()
        if not name:
            raise WorkspaceError("A SEM collection needs a name.")
        if name.lower() == ALL_SEM_NAME.lower():
            raise WorkspaceError("%s is the built-in collection's name." % ALL_SEM_NAME)
        row = con.execute("SELECT id FROM sem_collection WHERE name = ?", (name,)).fetchone()
        if row is not None and (own_id is None or int(row[0]) != int(own_id)):
            raise WorkspaceError("A SEM collection named %s exists already." % name)
        return name

    @staticmethod
    def _set_members(con, collection_id: int, ids: Sequence[int]) -> None:
        con.execute("DELETE FROM sem_collection_member WHERE collection_id = ?", (int(collection_id),))
        con.executemany("INSERT INTO sem_collection_member(collection_id, dataset_id, position) VALUES (?, ?, ?)",
                        [(int(collection_id), int(d), i) for i, d in enumerate(ids)])

    def create_sem_collection(self, name: str, dataset_ids: Sequence[int], wafer_by: str = "dataset") -> int:
        """`wafer_by` (D-41, D-45): 'dataset' (each csv is a wafer, named after it) or 'ids' (lot + wafer id)."""
        ids = self._check_members(dataset_ids)
        wafer_by = self._check_wafer_by(wafer_by)
        now = _now()
        with self._write() as con:
            name = self._collection_name(con, name, None)
            cur = con.execute("INSERT INTO sem_collection(name, created_at, updated_at, wafer_by) VALUES (?, ?, ?, ?)",
                              (name, now, now, wafer_by))
            cid = int(cur.lastrowid)
            self._set_members(con, cid, ids)
        return cid

    def set_sem_collection(self, collection_id: int, name: Optional[str] = None,
                           dataset_ids: Optional[Sequence[int]] = None, wafer_by: Optional[str] = None) -> None:
        """ALL_SEM takes `wafer_by` only (kept in the workspace's meta table)."""
        w = self._check_wafer_by(wafer_by) if wafer_by is not None else None
        if int(collection_id) == ALL_SEM:
            if name is not None or dataset_ids is not None:
                raise WorkspaceError("The built-in collection %s cannot be changed but for wafer_by." % ALL_SEM_NAME)
            if w is not None:
                with self._write() as con:
                    con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (ALL_SEM_WAFER_BY, w))
            return
        self._need("sem_collection", collection_id, "SEM collection")
        ids = self._check_members(dataset_ids) if dataset_ids is not None else None
        with self._write() as con:
            if name is not None:
                con.execute("UPDATE sem_collection SET name = ? WHERE id = ?",
                            (self._collection_name(con, name, collection_id), int(collection_id)))
            if ids is not None:
                self._set_members(con, collection_id, ids)
            if w is not None:
                con.execute("UPDATE sem_collection SET wafer_by = ? WHERE id = ?", (w, int(collection_id)))
            con.execute("UPDATE sem_collection SET updated_at = ? WHERE id = ?", (_now(), int(collection_id)))

    def delete_sem_collection(self, collection_id: int) -> None:
        if int(collection_id) == ALL_SEM:
            raise WorkspaceError("The built-in collection %s cannot be deleted." % ALL_SEM_NAME)
        self._need("sem_collection", collection_id, "SEM collection")
        with self._write() as con:
            con.execute("DELETE FROM sem_collection WHERE id = ?", (int(collection_id),))

    def load_sem_collection(self, collection_id: int, features: str = "common",
                            cancel=None, progress=None, carearea: Optional[str] = None,
                            dies: Optional[pd.DataFrame] = None,
                            facts: Optional[CollectionFacts] = None,
                            where: Optional[Dict[str, Sequence[str]]] = None) -> SemTable:
        """The members' rows stacked in member order, as one SemTable (contracts 1.8, D-25).

        `df` gains SOURCE (the member's dataset name) and SOURCEID (its id). A wafer is (LOTID, WAFERID):
        a member with an empty lot and wafer takes its dataset name as WAFERID when the collection has more
        than one member; a wafer held by two members keeps both only when their dies do not overlap,
        else the later member's rows of that wafer are left out. Every such case is in `warnings`.
        `carearea` (D-27): keep the rows of that care area only; a member without it gives no row and is
        named. None keeps every care area (`careareas` is then the union over the members).

        `dies` (W3-data-few-dies): a frame with LOTID, WAFERID, XINDEX, YINDEX (the TEM values will do):
        keep only the rows of these dies, member by member before the stack. Everything above, the feature
        list, the care area's features and the members' location groups are decided on the whole members;
        when a member's groups read otherwise on its kept dies, that member is kept whole, and when the
        groups of the stack would differ, every row is kept (one warning says so). None keeps every row.

        `facts` with `dies` (W3-data-facts-grid): this collection's CollectionFacts for this care area and feature
        rule (`collection_facts`; WorkspaceError when they are of another state of it). The caller builds its
        tables with them (`build_model_table(..., facts=)`, which reads the groups, grids and local coordinates
        from them), so only the rows of the dies are kept, always: no member is kept whole and no load reads
        every row. Without `dies`, `facts` is not used.

        `where` (W5-data-meta-filter, D-44; contracts 1.6 "Rows kept by metadata"): {column: values}, the rows
        `rows.filter_rows` keeps, applied member by member where the care area is (after the wafer rules), so a
        `dies=` load stays a few-row load. A condition keeps rows, not positions: the feature list, the care
        area's features (D-31) and the wafer rules are the whole collection's. D-48: `facts` with a condition are
        `collection_facts(..., where=)` of the same condition (W6-data-where-tidy: any other, every row's
        included, raises ConditionError, a ValueError naming both); the groups, grids and die pitch are then the
        kept rows'. With `dies` and no `facts` the guard reads each member's
        groups on the rows the condition keeps, and falls back to `load_sem_collection(..., where=where)`. A
        column the stack does not have raises DataError naming it; no row left raises WorkspaceError. A member
        whose rows the condition all removes is still in `sources`."""
        return self._load_collection(collection_id, features, cancel, progress, carearea, dies, False,
                                     _facts=facts if dies is not None else None, _where=where)

    # W5-data-single-csv: one csv picked alone is a collection of one (contracts 1.8, D-41, D-45)

    def one_csv_collection(self, dataset_id: int) -> int:
        """The collection id of one SEM csv picked alone: a collection of that one member under ALL_SEM's wafer rule,
        which every collection method takes (load_sem_collection, collection_facts, collection_plan,
        load_sem_member, collection_die_rows, collection_careareas, collection_alignments, tem_for, tem_coverage).
        It is `-dataset_id` (ALL_SEM is 0, a stored collection > 0); it is not listed by sem_collections and cannot be
        changed or deleted."""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        return -int(dataset_id)

    def load_sem_dataset(self, dataset_id: int, features: str = "common", cancel=None, progress=None,
                         carearea: Optional[str] = None, dies: Optional[pd.DataFrame] = None,
                         facts: Optional[CollectionFacts] = None,
                         where: Optional[Dict[str, Sequence[str]]] = None) -> SemTable:
        """One SEM csv as the window shows it: `load_sem_collection(one_csv_collection(dataset_id), ...)`, a collection
        of one member under ALL_SEM's wafer rule (W5-data-single-csv). Under 'dataset' WAFERID is the dataset's name
        (`<name>:<wafer id>` for a csv of several wafers) and the csv's own cell is in WAFERID_CSV, as the same csv
        inside ALL_SEM or any collection by dataset; under 'ids' the file's cells. `df` has SOURCE and SOURCEID, the
        key columns are categorical; `carearea`, `dies`, `facts` (`collection_facts(one_csv_collection(id))`) and
        `where` as on load_sem_collection. `path` is the csv's. A csv that does not load raises as load_sem does.
        `load_sem` and the table cache keep the file's cells. [thread]"""
        cid = self.one_csv_collection(dataset_id)
        table = self.load_sem_collection(cid, features=features, cancel=cancel, progress=progress, carearea=carearea,
                                         dies=dies, facts=facts, where=where)
        table.path = self._sem_row(dataset_id)[0]
        return table

    # W5-data-meta-filter (D-44; contracts 1.6 "Rows kept by metadata"): the values a condition can take, and each
    # csv's columns and roles, without reading rows

    def meta_values(self, column: str, collection_id: Optional[int] = None, dataset_id: Optional[int] = None,
                    carearea: Optional[str] = None, limit: int = 200) -> pd.DataFrame:
        """The values of a metadata column over a collection's rows (ALL_SEM when neither id is given; one csv
        alone with `dataset_id`, as load_sem_dataset reads it), with their row counts: columns `value` (the text
        `rows.filter_rows` compares) and `n_rows`, most rows first (then by value). `carearea`: that care area's
        rows only; None: every care area. The counts are those of `load_sem_collection(..., carearea=).df[column]`
        (the wafer rules' rows left out), read from each member's meta file (`<table key>.meta.pkl` beside its
        member facts, written by every collection load), never from its rows; a member whose file is missing is
        read once to write it. A column with more than `limit` different values is said, not listed: no row,
        `attrs["more"]` its count of values (at least) and `attrs["note"]` the sentence; else `attrs["more"]` is 0
        and `attrs["note"]` ''. The metadata columns are the stack's: the first member's metadata that every member
        has and no member holds as a feature, and WAFERID_CSV under wafer_by 'dataset'; another column raises
        DataError naming them.
        D-48 (W6-data-scope-rows): the column `n_csv` says in how many csv (members) each value lies, among the
        rows counted; `attrs["n_csv"]` is the number of csv with a row counted and `attrs["constant_in_csv"]` whether
        the column holds one value in each of them (a missing cell being the value ''), so that a condition on it
        keeps or leaves whole csv (with one csv per wafer: a choice of csv). From the same meta files. [thread]"""
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("meta_values reads a collection or a dataset, not both.")
        cid = self.one_csv_collection(dataset_id) if dataset_id is not None else \
            (ALL_SEM if collection_id is None else int(collection_id))
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            raise WorkspaceError("limit is a whole number, not %r." % (limit,))
        if limit < 1:
            raise WorkspaceError("limit is at least 1, not %d." % limit)
        ca = normalize_carearea(carearea) if carearea is not None else None
        members = self._members(cid)
        if not members:
            raise WorkspaceError("The SEM collection has no member.")
        one_csv = int(cid) < 0
        metas, failed = [], []
        for did, name in members:
            try:
                metas.append((did, name, self._member_meta(did)))
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                if one_csv:
                    raise
                failed.append("%s: %s" % (name, e))
        if not metas:
            raise WorkspaceError("No member of the SEM collection loads: %s" % "; ".join(failed))
        by_dataset = self._wafer_by(cid) == "dataset"
        feats = set()
        for _, _, m in metas:
            feats.update(m.features)
        first = metas[0][2]
        meta = [c for c in first.roles.meta if all(c in m.columns for _, _, m in metas) and c not in feats
                and c != WAFERID_CSV]
        if by_dataset:
            meta.append(WAFERID_CSV)
        col = str(column)
        if col not in meta:
            raise DataError("%s is not a metadata column of the SEM collection (its metadata columns: %s)."
                            % (col, ", ".join(meta) if meta else "none"))
        rename_empty = len(members) > 1 and not by_dataset
        drops = {}
        if rename_empty:
            # wafer_by 'ids': the rows of a wafer held twice are left out as the load leaves them, decided on the
            # members' keys files (one row per die and care area), in the care area asked
            try:
                self._load_collection(cid, "union", None, None, ca, None, True, _drops=drops)
            except WorkspaceError:
                drops = {}
        total, too_many = {}, 0
        in_csv = {}          # D-48: value -> the csv (members) holding it in the rows counted
        csv_values = {}      # member -> the values of its rows counted (None: more than META_KEEP in a group)
        for did, name, m in metas:
            per = m.counts.get(col, {})
            gone = drops.get(int(did), set())
            for gi, (g_ca, lot, waf, n) in enumerate(m.groups):
                if ca is not None and g_ca != ca:
                    continue
                k = ("", name) if rename_empty and (lot, waf) == ("", "") else (lot, waf)
                if k in gone:
                    continue
                if col == WAFERID_CSV:
                    v = normalize_wafer_text(waf)
                    total[v] = total.get(v, 0) + int(n)
                    in_csv.setdefault(v, set()).add(int(did))
                    if csv_values.get(int(did), set()) is not None:
                        csv_values.setdefault(int(did), set()).add(v)
                    continue
                if gi not in per:
                    continue
                vals, cnts = per[gi]
                if vals is None:
                    too_many = max(too_many, int(cnts))
                    csv_values[int(did)] = None
                    continue
                for v, c in zip(vals, cnts):
                    total[v] = total.get(v, 0) + int(c)
                    in_csv.setdefault(v, set()).add(int(did))
                    if csv_values.get(int(did), set()) is not None:
                        csv_values.setdefault(int(did), set()).add(v)
        n_values = max(len(total), too_many)
        constant = bool(csv_values) and all(v is not None and len(v) <= 1 for v in csv_values.values())
        if too_many or n_values > limit:
            out = pd.DataFrame({"value": pd.Series([], dtype=object), "n_rows": pd.Series([], dtype=np.int64),
                                "n_csv": pd.Series([], dtype=np.int64)})
            out.attrs["more"] = int(n_values)
            out.attrs["note"] = "%s has more than %d different values: it is not offered as a condition." % (
                col, limit if n_values > limit else META_KEEP)
            out.attrs["constant_in_csv"] = False
            out.attrs["n_csv"] = len(csv_values)
            return out
        items = sorted(total.items(), key=lambda kv: (-kv[1], kv[0]))
        out = pd.DataFrame({"value": pd.Series([k for k, _ in items], dtype=object),
                            "n_rows": pd.Series([v for _, v in items], dtype=np.int64),
                            "n_csv": pd.Series([len(in_csv.get(k, ())) for k, _ in items], dtype=np.int64)})
        out.attrs["more"] = 0
        out.attrs["note"] = ""
        out.attrs["constant_in_csv"] = constant
        out.attrs["n_csv"] = len(csv_values)
        return out

    def sem_roles(self, dataset_ids: Sequence[int]) -> Dict[int, Tuple[List[str], Optional[ColumnRoles]]]:
        """E-337: {dataset id: (its csv's header columns in order, its stored roles)} with no row read: the header
        line of each file (`sniff_csv(...).columns`; [] when the file cannot be read now) and the roles the
        workspace keeps (`set_sem_roles`, or the scan's, which a load replaces by what it decides: after a load
        they are `load_sem(id).roles`); None when none are stored. An id that is no SEM dataset raises
        WorkspaceError. [thread]"""
        out = {}
        for did in dataset_ids:
            path, roles = self._sem_row(int(did))
            try:
                cols = list(read_head(path, 0)[0])
            except (OSError, ValueError, UnicodeError):
                cols = []
            out[int(did)] = ([str(c) for c in cols], roles)
        return out

    def _load_collection(self, collection_id: int, features: str, cancel, progress, carearea: Optional[str],
                         dies: Optional[pd.DataFrame], _keys_only: bool, _lean: bool = False,
                         _facts: Optional[CollectionFacts] = None, _where=None,
                         _drops: Optional[Dict[int, set]] = None) -> SemTable:
        """load_sem_collection; `_keys_only` (tem_coverage, every care area, no `dies`): the same rules, with the
        key columns only (KEY_COLUMNS, SRCROW, SOURCE, SOURCEID), no feature column and one row per (die, care
        area) of each member (its first).
        `_lean` (collection_facts, no `dies`): the same rows, features and warnings, each feature column float32
        1.0 where the member has a value and NaN where not, no meta column (`df.attrs["meta"]` names them).
        `_where`: load_sem_collection's `where`; with `_lean` (collection_facts(where=), D-48) the rows it keeps;
        with `_keys_only` (tem_coverage(where=), D-48) the (die, care area) rows of the dies with a row it keeps,
        read from each member's dies file (`_member_dies`). `_drops` (meta_values, with `_keys_only`, which then
        takes a care area): filled with {member id: the (lot, wafer) the wafer rules left out, as the rows spell
        them}."""
        sets = where_sets(_where)
        if (_keys_only or _lean) and dies is not None:
            raise WorkspaceError("A collection read for its keys or facts takes no dies.")
        if _keys_only and carearea is not None and _drops is None:
            raise WorkspaceError("A collection read for its keys takes no care area and no dies.")
        if features not in ("common", "union"):
            raise WorkspaceError("features is 'common' or 'union', not %r." % (features,))
        if carearea is not None:
            carearea = normalize_carearea(carearea)
        if _facts is not None:
            if not isinstance(_facts, CollectionFacts):
                raise WorkspaceError("facts is a CollectionFacts (collection_facts), not %s." % type(_facts).__name__)
            if _facts.key != self._collection_facts_name(collection_id, features, carearea,
                                                         where=getattr(_facts, "where", None)):
                raise WorkspaceError("The facts given are not this collection's for care area %s and features=%r as "
                                     "its csv files stand now: read them again with collection_facts."
                                     % (carearea or "(none)", features))
            check_facts_where(_facts, sets, "load_sem_collection")     # D-48: never facts of another condition
        if dies is not None:
            dies = self._dies_as_collection(collection_id, dies)    # TEM in the csv's spelling too
        want = _die_codes_by_wafer(dies) if dies is not None else None
        members = self._members(collection_id)
        one_csv = int(collection_id) < 0
        report = ProgressThrottle(progress)
        check_cancel(cancel)
        if not members:
            raise WorkspaceError("The SEM collection has no member.")
        steps = float(len(members) * 2)
        tables, failed = [], []
        for i, (did, name) in enumerate(members):
            check_cancel(cancel)
            report(i / steps, "Reading %s (%d of %d)" % (name, i + 1, len(members)))
            try:
                # only what the feature list needs is kept (from its summary file when the table cache is
                # unchanged, W3-data-member-facts); the rows are read again one member at a time below (warm:
                # from the cache), so the whole members are never held together (W3-data-few-dies for `dies`;
                # W3-data-member-facts for every load: 20 members of 238k rows held 2.0 GB before the stack)
                t = self._member_summary(did)[0]
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                if one_csv:
                    raise      # one csv picked alone fails as load_sem fails
                failed.append("%s is left out: %s" % (name, e))
                continue
            tables.append((did, name, t))
        if not tables:
            raise WorkspaceError("No member of the SEM collection loads: %s" % "; ".join(failed))
        warnings = list(failed)
        # W11-data-mixed-units (E-594): csv written in different units are compared in one: each member's positions
        # are multiplied by its factor where it joins the stack (its own table, facts and caches stay in its unit)
        unit_scale, unit_words = ({}, []) if _keys_only else self._unit_factors(collection_id, [d for d, _, _ in tables])
        warnings.extend(unit_words)
        # the features
        first = list(tables[0][2].features)
        if features == "common":
            have = [set(t.features) for _, _, t in tables]
            feats = [f for f in first if all(f in h for h in have)]
            seen = set(feats)
            for _, _, t in tables:
                for f in t.features:
                    if f not in seen:
                        seen.add(f)
                        if not any(f in t2.features and _filled(t2, f) for _, _, t2 in tables):
                            continue  # no value where it is a feature (a NOTE empty here, text there): nothing lost
                        lack = [n for _, n, t2 in tables if f not in t2.features]
                        warnings.append("Feature %s is left out: %s lack%s it." % (
                            f, ", ".join(lack), "s" if len(lack) == 1 else ""))
        else:
            feats = list(first)
            for _, _, t in tables[1:]:
                feats += [f for f in t.features if f not in feats]
        fset = set(feats)
        meta = [c for c in tables[0][2].roles.meta if all(c in _columns(t) for _, _, t in tables)
                and c in _columns(tables[0][2]) and c not in fset and c != WAFERID_CSV]
        wafer_by = self._wafer_by(collection_id)
        by_dataset = wafer_by == "dataset"
        if by_dataset:
            meta = meta + [WAFERID_CSV]     # D-41, D-45: the csv's own wafer cell
        if sets:
            # W5-data-meta-filter: a condition names columns of the stack (its metadata above all)
            have = set(KEY_COLUMNS) | set(feats) | set(meta) | {SRCROW, SOURCE, SOURCEID}
            lack = [c for c in sets if c not in have]
            if lack:
                raise DataError("where names %s, which the rows of the SEM collection do not have (its metadata "
                                "columns: %s)." % (", ".join(lack), ", ".join(meta) if meta else "none"))
        rename_empty = len(members) > 1 and not by_dataset
        held = {}       # (lot, wafer) -> (member name, set of (x, y))
        parts, sources, nameless, without, files = [], [], [], [], []
        several = []     # wafer_by 'dataset': (member, its wafers) of a csv holding several
        msgs = {}
        n_dropped = 0
        careareas = set()
        source_names = {}
        ca_filled = set()     # with `dies`: the features with a value in the care area, over the whole members
        labels_whole, labels_kept, kept_whole = [], [], []
        # `_lean` (W3-data-collection-plan): what predicting one csv at a time needs of every member that loads
        plan_files, plan_ndrop, plan_names, plan_drop = {}, {}, {}, {}
        for i, (did, name, t) in enumerate(tables):
            check_cancel(cancel)
            dropped, renamed = [], ""
            report((len(members) + i) / steps, "Reading %s%s (%d of %d)" % (
                "the dies with TEM of " if want is not None else "", name, i + 1, len(tables)))
            try:
                if _keys_only:
                    # W3-data-status-time: one row per (die, care area) from the member's keys file (warm: the
                    # whole table is not read; 20 x 238k rows took 1.6 s here); the rules below keep the same rows
                    t, key = self._member_keys(did, cancel=cancel)
                else:
                    t, key = self._load_sem_keyed(did, cancel=cancel)
                    self._keep_member_keys(key, t)
                    self._keep_member_meta(key, t)      # W5-data-meta-filter: meta_values reads it warm
                    self._keep_member_dies(key, t)      # D-48: tem_coverage(where=) reads it warm
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                if one_csv:
                    raise
                warnings.append("%s is left out: %s" % (name, e))
                continue
            if _lean:
                plan_files[int(did)] = t.files[0] if t.files else ("", -1, -1)
                plan_ndrop[int(did)] = int(t.n_dropped_rows)
                for k, v in t.source_names.items():
                    plan_names.setdefault(k, v)
                plan_drop[int(did)] = dropped     # filled by the wafer rules below
            # one copy, the final column order; a feature the member lacks comes as NaN (features="union"),
            # also when the member has that column as text (meta, E-131)
            mine = set(t.features)
            not_feat = [f for f in feats if f not in mine and f in t.df.columns]
            src = t.df.drop(columns=not_feat) if not_feat else t.df
            cols = KEY_COLUMNS + ([WAFERID_CSV] if _keys_only and by_dataset else [] if _keys_only
                                  else feats + meta) + [SRCROW]
            n_csv_wafers = _n_wafers(src) if by_dataset else 0    # over every care area of the member
            if _lean:
                ind = np.full((len(src), len(feats)), np.nan, dtype=np.float32)
                for j, f in enumerate(feats):
                    if f in src.columns:
                        ind[src[f].notna().to_numpy(), j] = 1.0
                # W3-data-facts-grid: RELATIVEID and WAFERRADIUS are not read by the facts (76 MB of the build's
                # peak at 20 csv of 238,000 rows)
                kcols = [c for c in KEY_COLUMNS if c not in (RELATIVEID, WAFERRADIUS)]
                # D-48: the columns a condition names come along until it is applied (then dropped)
                lean_extra = [c for c in sets if c in src.columns and c not in kcols and c not in feats
                              and c != SRCROW]
                part = pd.concat([src.reindex(columns=kcols),
                                  pd.DataFrame(ind, columns=list(feats), index=src.index),
                                  src.reindex(columns=[SRCROW] + lean_extra)], axis=1)
                fconds = [c for c in sets if c in feats]       # a feature named: its values, not where it has one
                if fconds:
                    pre = np.ones(len(src), dtype=bool)
                    for c in fconds:
                        pre &= cells_in(src[c], sets[c]) if c in src.columns else ("" in sets[c])
                    part[_LEAN_PRE] = pre
                    lean_extra.append(_LEAN_PRE)
                if WAFERID_CSV in sets and by_dataset:
                    lean_extra.append(WAFERID_CSV)          # made by _wafers_by_dataset below
                del ind
                src = None
            elif want is None:
                part = src.reindex(columns=cols)
                src = None
            else:
                # W3-data-member-facts: the rules below read the key columns only; the features are copied for
                # the rows kept (`_POS` carries each row's place in `src`)
                part = src.reindex(columns=KEY_COLUMNS + [SRCROW])
                part[_POS] = np.arange(len(src), dtype=np.int64)
            t.df = None      # the member's own table is not held while the next one is read
            if carearea is not None:
                sel = (part[CAREAREA].astype(str) == str(carearea)).to_numpy()
                if not sel.any():
                    without.append(name)
                    continue
                if not sel.all():
                    part = part.loc[sel].reset_index(drop=True)
            if _keys_only and sets:
                part[_WCSV] = part[WAFERID].astype(str).to_numpy(dtype=object)    # the csv's own wafer cell
            if by_dataset:
                # D-41, D-45: the member is its wafer, named after it (one per (lot, wafer) of a csv holding several)
                part = _wafers_by_dataset(part, name, n_csv_wafers <= 1, lean=_lean and WAFERID_CSV not in sets)
                renamed = "wafer_by=dataset:%s:%d" % (name, min(n_csv_wafers, 2))
                if n_csv_wafers > 1:
                    several.append((name, n_csv_wafers))
            elif rename_empty:
                empty = ((part[LOTID] == "") & (part[WAFERID] == "")).to_numpy()
                if empty.any():
                    part.loc[empty, WAFERID] = name
                    nameless.append(name)
                    renamed = name
            keep = np.ones(len(part), dtype=bool)
            xs, ys = part[XINDEX].to_numpy(), part[YINDEX].to_numpy()
            # the rule of a wafer held twice (wafer_by 'ids'); by dataset no two members are one wafer
            for (lot, waf), idx in ({} if by_dataset else
                                    part.groupby([LOTID, WAFERID], sort=True, observed=True).indices).items():
                dies = _die_set(xs[idx], ys[idx])
                if (lot, waf) in held:
                    other, odies = held[(lot, waf)]
                    common = dies & odies
                    label = "%s/%s" % (lot, waf)
                    if common:
                        keep[idx] = False
                        dropped.append((str(lot), str(waf)))
                        warnings.append("Wafer %s is in both %s and %s with %d die(s) in common: the rows of %s for "
                                        "that wafer are left out; set the collection's wafers to one per csv if "
                                        "these are different wafers." % (label, other, name, len(common), name))
                    else:
                        warnings.append("Wafer %s is split over %s and %s (no die in common): both are kept."
                                        % (label, other, name))
                        held[(lot, waf)] = ("%s, %s" % (other, name), odies | dies)
                else:
                    held[(lot, waf)] = (name, dies)
            if not keep.all():
                part = part.loc[keep].copy()
            if _keys_only:
                # W3-data-align-facts: tem_coverage reads which dies each wafer holds in each care area, and from
                # which member: one row per (die, care area) of a member (the 20 x 238k set held 1.15 GB here)
                part = part.drop_duplicates([LOTID, WAFERID, XINDEX, YINDEX, CAREAREA])
            if _drops is not None:
                _drops[int(did)] = {(str(a), str(b)) for a, b in dropped}
            if len(part) == 0:
                continue
            # W5-data-meta-filter: the rows a condition keeps, where the care area is (after the wafer rules, which
            # are decided on the whole member: a condition keeps rows, not wafers)
            if _keys_only and sets:
                # D-48 (tem_coverage(where=)): every (die, care area) row stays, marked whether the die has a row the
                # condition keeps there
                part[_KEPT] = self._keys_where(did, name, part, sets)
                part = part.drop(columns=[_WCSV])
                wkeep = None
            elif _lean and sets:
                wkeep = _where_rows(part, None, {c: s for c, s in sets.items() if c not in feats}, name, did)
                if _LEAN_PRE in part.columns:
                    wkeep &= part[_LEAN_PRE].to_numpy(dtype=bool)
                part = part.drop(columns=[c for c in lean_extra if c in part.columns])
            else:
                wkeep = _where_rows(part, src, sets, name, did) if sets else None
            if want is not None and _facts is not None:
                # W3-data-facts-grid: the groups and grids are the collection's facts' (the caller builds with
                # them), so no member is read whole and no check runs: the rows of the dies, nothing else
                if wkeep is not None and not wkeep.all():
                    part = part.loc[wkeep]
                pos = part.pop(_POS).to_numpy()
                sel = _rows_on_dies(part, want) if len(part) else np.zeros(0, dtype=bool)
                part = _with_values(part.loc[sel], src, pos[sel], cols) if sel.any() else None
                src = None
            elif want is not None:
                pos = part.pop(_POS).to_numpy()
                facts = self._whole_facts(key, part, feats, carearea, dropped, renamed,
                                          lambda: _with_values(part, src, pos, cols))
                if carearea is not None:
                    ca_filled.update(facts.filled)      # D-31 on the whole member, also under a condition
                if wkeep is not None and not wkeep.any():
                    part = None                 # the condition keeps no row: no row, but the member counts as read
                else:
                    if wkeep is not None and not wkeep.all():
                        # the guard reads the member's groups on the rows the condition keeps, as a load with that
                        # condition and no `dies` reads them (its own facts file: the condition is in its name)
                        part, pos = part.loc[wkeep].reset_index(drop=True), pos[wkeep]
                        facts = self._whole_facts(key, part, feats, carearea, dropped, renamed,
                                                  lambda: _with_values(part, src, pos, cols), where=where_key(sets))
                    sel = _rows_on_dies(part, want)
                    lab_w, same, _grids = _groups_on_rows(part, feats, sel, facts, _src_mask(src, feats, pos[sel]))
                    labels_whole.append(lab_w)
                    if not same or sel.any():
                        if not same:
                            kept_whole.append(name)   # its groups read otherwise on the kept dies: every row stays
                            part = _with_values(part, src, pos, cols)
                        else:
                            part = _with_values(part.loc[sel], src, pos[sel], cols)
                        labels_kept.append(lab_w)
                    else:
                        part = None                 # no die with TEM: no row, but the member counts as read
                src = None
            elif wkeep is not None:
                if carearea is not None:
                    ca_filled.update(features_in_carearea(part, feats))   # D-31 on the whole member
                if not wkeep.all():
                    part = part.loc[wkeep] if wkeep.any() else None
            if part is not None:
                part = _scale_positions(part, unit_scale.get(int(did), 1.0), _lean)
                part[SOURCE] = name
                part[SOURCEID] = np.int64(did)
                parts.append(part)
            sources.append((did, name))
            files.append(t.files[0] if t.files else ("", -1, -1))
            n_dropped += int(t.n_dropped_rows)
            careareas.update(str(c) for c in t.careareas)
            for k, v in t.source_names.items():
                source_names.setdefault(k, v)
            for w in t.warnings:
                msgs.setdefault(w, []).append(name)
        if without:
            warnings.append("%s ha%s no row in care area %s: no row from %s." % (
                ", ".join(without), "s" if len(without) == 1 else "ve", carearea or "(none)",
                "it" if len(without) == 1 else "them"))
        if nameless:
            warnings.append("%s ha%s no lot or wafer: %s rows take the dataset name as WAFERID." % (
                ", ".join(nameless), "s" if len(nameless) == 1 else "ve", "its" if len(nameless) == 1 else "their"))
        for name, k in several:
            warnings.append("%s holds %d wafers (lot and wafer): each is a wafer of its own, named %s:<wafer id>."
                            % (name, k, name))
        for w, names in msgs.items():
            warnings.append("%s: %s" % (", ".join(names), w))
        if want is not None:
            if not parts and sources:
                raise WorkspaceError("No member of the SEM collection has a row on the dies given%s%s." % (
                    " in care area %s" % (carearea or "(none)") if carearea is not None else "",
                    " that meets %s" % _where_text(sets) if sets else ""))
            if _facts is None and \
                    _combine_members(labels_whole, len(feats)) != _combine_members(labels_kept, len(feats)):
                # a member without a die with TEM tells two features apart that the others hold together (or
                # the reverse): the stack of the kept dies would group them otherwise, so every row is read
                whole = self.load_sem_collection(collection_id, features, cancel, progress, carearea, where=_where)
                whole.warnings.append("The dies with TEM alone would group the features otherwise than the "
                                      "whole csv files: every row is read.")
                return whole
            if kept_whole:
                warnings.append("%s: the location groups read otherwise on the dies with TEM alone, so every "
                                "row of %s is kept." % (", ".join(kept_whole), "it" if len(kept_whole) == 1 else "them"))
        report(0.99, "Stacking %d csv" % len(parts))
        union = list(feats)      # the feature list before D-31 (the columns are read with it)
        if parts:
            out = pd.concat(parts, ignore_index=True, sort=False) if len(parts) > 1 else parts[0].reset_index(drop=True)
        elif sets and sources:
            raise WorkspaceError("No row of the SEM collection%s meets %s." % (
                " in care area %s" % (carearea or "(none)") if carearea is not None else "", _where_text(sets)))
        else:
            raise WorkspaceError("No member of the SEM collection has a row left%s." % (
                " in care area %s" % (carearea or "(none)") if carearea is not None else ""))
        if carearea is not None:
            careareas = {str(carearea)}
            # D-31: a feature with no value in this care area belongs to another landing energy (decided on
            # the whole members when `dies` or a condition keeps only some rows)
            if _facts is not None:
                ca_filled = set(_facts.filled)    # the same features: the facts' stack is every row of the members
            kept = feats if _keys_only else features_in_carearea(out, feats) if want is None and not sets else \
                [f for f in feats if f in ca_filled]     # a keys read (meta_values' care area) holds no feature
            if len(kept) < len(feats):
                empty = [f for f in feats if f not in kept]
                out = out.drop(columns=empty)
                warnings.append("%d feature(s) have no value in care area %s and are not offered: %s."
                                % (len(empty), carearea or "(none)", ", ".join(empty[:10])
                                   + (" ..." if len(empty) > 10 else "")))
                feats = kept
        if want is not None:
            # W3-data-align-facts: the stack of the kept dies must read the whole collection's groups and grids
            # (contracts 1.3: the tolerances come from the gaps between the points, and a member without a die
            # with TEM still moves them); exact against the collection's facts, built once and kept
            # D-48: under a condition the stack it must read alike is the rows the condition keeps
            facts = _facts if _facts is not None else self.collection_facts(collection_id, carearea=carearea,
                                                                            features=features, cancel=cancel,
                                                                            where=_where)
            # W3-data-collection-plan (decision on E-260): the kept rows carry the whole collection's local frame
            # (its die pitch and shift), so add_local_coords and the grids' origin read the whole collection's
            # numbers on them, also when the kept dies lie on one die row
            out.attrs[LOCAL_FRAME] = (float(facts.pitch.pitch_x), float(facts.pitch.pitch_y),
                                      None if facts.shift[0] is None else float(facts.shift[0]),
                                      None if facts.shift[1] is None else float(facts.shift[1]))
            if _facts is None and not _stack_matches_facts(out, feats, facts):
                whole = self.load_sem_collection(collection_id, features, cancel, progress, carearea, where=_where)
                whole.warnings.append("The dies with TEM alone would read the position grid otherwise than the "
                                      "whole csv files: every row is read.")
                return whole
        for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW):
            if c in out.columns and out[c].dtype != np.int64 and not out[c].isna().any():
                out[c] = out[c].astype(np.int64)
        if _lean:
            out.attrs["meta"] = list(meta)
            out.attrs["int_columns"] = [c for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW)
                                        if c in out.columns and out[c].dtype == np.int64]
            out.attrs["plan"] = {"unit_scale": dict(unit_scale),
                                 "union": union, "roles": tables[0][2].roles, "n_members": len(members),
                                 "files": plan_files, "n_dropped": plan_ndrop, "source_names": plan_names,
                                 "drop_wafers": {d: {(str(a), str(b)) for a, b in w} for d, w in plan_drop.items()}}
        for c in ([] if (_keys_only or _lean) else feats):
            if out[c].dtype != np.float64:
                out[c] = out[c].astype(np.float64)
        if sets and not _keys_only:
            out.attrs[WHERE_ATTR] = where_key(sets)      # D-48: the rows say the condition they were read under
        # the text keys repeat on every row: categorical keeps one copy of each (262 -> 142 MB at 20
        # members of 30,000 rows); the builders read them through astype(str), the groupbys of this package
        # pass observed=True (pandas 2.0 would add unobserved combinations)
        for c in (SOURCE, LOTID, WAFERID, CAREAREA):
            out[c] = out[c].astype("category")
        report(1.0, "Read %d csv: %d rows" % (len(parts), len(out)), force=True)
        return SemTable(path="", df=out, roles=tables[0][2].roles, features=feats,
                        careareas=sort_careareas(careareas) or [""], n_dropped_rows=n_dropped, warnings=warnings,
                        source_names=source_names, sources=sources, files=files)

    def _member_wafers(self, dataset_id: int) -> List[Tuple[str, str]]:
        """The wafers of one SEM dataset from its summary (summarised now when it is not yet)."""
        row = self._one("SELECT summarised_at FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        if row is not None and row[0] is None:
            try:
                self.summarise_sem(dataset_id)
            except DataError:
                return []
        w = self.wafers(dataset_id)
        return [(str(a), str(b)) for a, b in zip(w[LOTID], w[WAFERID])]

    def collection_careareas(self, collection_id: int) -> List[str]:
        """The care areas of a collection: the union over its members (summaries; summarised when needed)."""
        areas = set()
        for did, _name in self._members(collection_id):
            try:
                areas.update(self._dataset_careareas(did))
            except DataError:
                continue  # a member that does not load has no care area to offer
        return sort_careareas(areas)

    def collection_alignments(self, tem_dataset_id: int, collection_id: int, carearea: Optional[str] = None
                              ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]:
        """What `alignments()` returns, for a whole collection and one care area: no defaults (the project's
        alignment is every csv's default), and each member's own alignments as overrides of its wafers,
        under the wafers' own overrides. A wafer two members share takes the earlier member's."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        members = self._members(collection_id)
        ca = self._pick_carearea(carearea, self.collection_careareas(collection_id) if carearea is None else [],
                                 "The collection")
        by_dataset = self._wafer_by(collection_id) == "dataset"
        rename_empty = len(members) > 1
        overrides = {}
        for did, name in members:
            own, by_wafer = self._stored_alignments(tem_dataset_id, did, carearea=ca)
            if not own and not by_wafer:
                continue
            cells = self._member_wafers(did)
            one = len(cells) <= 1
            # W5-data-single-csv: a key stored in either spelling (the csv's cells, or by dataset) is the csv's wafer
            by_wafer = self._overrides_as_cells(by_wafer, name, cells) if by_wafer else by_wafer

            def key(w, name=name, one=one):
                if by_dataset:   # D-41, D-45: the collection's wafer of the csv's (lot, wafer)
                    return (str(w[0]), _dataset_wafer(name, str(w[1]), one))
                return ("", name) if rename_empty and tuple(w) == ("", "") else tuple(w)

            wafers = cells if own else []
            for w in wafers + [w for w in by_wafer if w not in wafers]:
                spec = dict(own)
                spec.update(by_wafer.get(w, {}))
                target = overrides.setdefault(key(w), {})
                for k, s in spec.items():
                    target.setdefault(k, s)
        return {}, overrides

    def _tem_side(self, collection_id: Optional[int], dataset_id: Optional[int], where: Any = None) -> Dict[str, Any]:
        """The SEM side TEM is matched to (tem_for, tem_coverage): `df` one row per (die, care area) with
        DIE_KEYS, CAREAREA, SOURCE (and WAFERID_CSV for a collection by dataset), from the keys files. `where`
        (D-48, tem_coverage): `df` also has `_KEPT`, whether the die has a row there the condition keeps."""
        extra = [_KEPT] if where_sets(where) else []
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("TEM is matched to a collection or a dataset, not both.")
        if collection_id is not None and int(collection_id) < 0:
            collection_id, dataset_id = None, -int(collection_id)
        if dataset_id is not None:
            # W5-data-single-csv: one csv is a collection of one under ALL_SEM's rule, spelled as load_sem_dataset
            # spells it; the dies of each care area only, from the member's keys file (W3-data-status-time)
            cid = self.one_csv_collection(dataset_id)
            by_dataset = self._wafer_by(cid) == "dataset"
            t = self._load_collection(cid, "common", None, None, None, None, True, _where=where)
            name = t.sources[0][1] if t.sources else ""
            df = t.df[DIE_KEYS + [CAREAREA, SOURCE] + ([WAFERID_CSV] if by_dataset else []) + extra]
            return {"df": df, "what": "The csv %s" % (name or dataset_id), "side": "the csv",
                    "by_dataset": by_dataset, "one_csv": True}
        cid = ALL_SEM if collection_id is None else collection_id
        by_dataset = self._wafer_by(cid) == "dataset"
        # the same rows under the same rules, without the feature columns (W3-data-member-facts: the 20 x 238k
        # collection of every care area held 3.8 GB here for its keys)
        t = self._load_collection(cid, "common", None, None, None, None, True, _where=where)
        df = t.df[DIE_KEYS + [CAREAREA, SOURCE] + ([WAFERID_CSV] if by_dataset else []) + extra]
        return {"df": df, "what": "The collection", "side": "the collection", "by_dataset": by_dataset,
                "one_csv": False}

    def _dies_as_collection(self, collection_id: int, dies: pd.DataFrame) -> pd.DataFrame:
        """`dies` (LOTID, WAFERID, XINDEX, YINDEX, optional DATASET) as the collection spells its wafers, for `dies=`
        and collection_die_rows: under wafer_by 'dataset' a die given in the csv's own spelling (a tem_values frame
        as callers passed it before W5) goes to the member's wafer by the matching of tem_for; a die already in the
        collection's spelling stays; a die that matches nothing is left out. Under 'ids': `dies` as given."""
        need = [LOTID, WAFERID, XINDEX, YINDEX]
        if not isinstance(dies, pd.DataFrame) or any(c not in dies.columns for c in need):
            raise WorkspaceError("dies is a frame with the columns %s." % ", ".join(need))
        if self._wafer_by(collection_id) != "dataset" or not len(dies):
            return dies
        names = [n for _, n in self._members(collection_id)]
        nset = set(names)
        waf = dies[WAFERID].astype(str)
        ds = dies[DATASET].astype(str).str.strip() if DATASET in dies.columns else pd.Series("", index=dies.index)
        # already the collection's spelling (a member's name, or name:id): no keys file is read
        mine = waf.isin(nset) | waf.map(lambda w: any(w.startswith(n + ":") for n in names))
        if bool(mine.all()) and not bool((ds != "").any()):
            return dies
        side = self._tem_side(collection_id, None)
        sem = set(zip(side["df"][LOTID].astype(str), side["df"][WAFERID].astype(str)))
        lot = dies[LOTID].astype(str)
        keys = pd.DataFrame({DATASET: ds.to_numpy(), LOTID: lot.to_numpy(), WAFERID: waf.to_numpy()})
        todo = [k for k in keys.drop_duplicates().itertuples(index=False, name=None)
                if k[0] != "" or (k[1], k[2]) not in sem]
        match = _match_tem_wafers(todo, side) if todo else {}
        lot_new = lot.to_numpy(dtype=object).copy()
        waf_new = waf.to_numpy(dtype=object).copy()
        ok = np.ones(len(dies), dtype=bool)
        for k, idx in keys.groupby([DATASET, LOTID, WAFERID], sort=False, observed=True).indices.items():
            hit = match.get(tuple(k))
            if hit is None:
                continue                   # already the collection's spelling
            if hit[0] is None:
                ok[idx] = False
            else:
                lot_new[idx] = hit[0][0]
                waf_new[idx] = hit[0][1]
        out = pd.DataFrame({LOTID: lot_new, WAFERID: waf_new, XINDEX: dies[XINDEX].to_numpy(),
                            YINDEX: dies[YINDEX].to_numpy()})
        return out.loc[ok].reset_index(drop=True)

    def tem_for(self, tem_dataset_id: int, collection_id: Optional[int] = None,
                dataset_id: Optional[int] = None) -> pd.DataFrame:
        """The TEM dataset's long form (LONG_COLUMNS) with LOTID and WAFERID as the SEM side spells them
        (contracts 1.8, D-41, D-42, D-46): a collection (ALL_SEM by default) or one csv (`dataset_id`). A row
        naming a csv (DATASET) goes to that member's wafer (told apart by the row's lot and wafer when it holds
        several); a row naming none goes by lot and wafer (under wafer_by 'dataset' to the one member whose csv
        holds them). A row that matches nothing is left out and listed in `attrs["unmatched"]`: (dataset, lot,
        wafer, x, y, why) per die, as tem_coverage's notes say. Nothing is matched by guess. [thread]"""
        tem = self.tem_values(tem_dataset_id)
        side = self._tem_side(collection_id, dataset_id)
        keys = tem[[DATASET, LOTID, WAFERID]].drop_duplicates()
        match = _match_tem_wafers(list(keys.itertuples(index=False, name=None)), side)
        n = len(tem)
        lot_new = tem[LOTID].to_numpy(dtype=object).copy()
        waf_new = tem[WAFERID].to_numpy(dtype=object).copy()
        ok = np.zeros(n, dtype=bool)
        why = np.full(n, "", dtype=object)
        for k, idx in tem.groupby([DATASET, LOTID, WAFERID], sort=False, observed=True).indices.items():
            key, text, _ = match[tuple(k)]
            if key is None:
                why[idx] = text
            else:
                ok[idx] = True
                lot_new[idx] = key[0]
                waf_new[idx] = key[1]
        out = tem[LONG_COLUMNS].copy()
        # the dtype of tem_values' columns (pandas 3: str, not object)
        out[LOTID] = pd.Series(lot_new, index=out.index, dtype=tem[LOTID].dtype)
        out[WAFERID] = pd.Series(waf_new, index=out.index, dtype=tem[WAFERID].dtype)
        # two TEM wafers given for one csv wafer: a die and structure given twice keeps the first (never a mean of
        # two files' values) and the others are listed
        if ok.any():
            first = out.loc[ok].duplicated(DIE_KEYS + [STRUCTURE], keep="first").to_numpy()
            twice = np.zeros(n, dtype=bool)
            twice[np.flatnonzero(ok)[first]] = True
            why[twice] = "the die is given twice for csv wafer " + np.array(
                [_wafer_text(a, b) for a, b in zip(lot_new[twice], waf_new[twice])], dtype=object)
            ok &= ~twice
        unmatched = []
        if (~ok).any():
            off = pd.DataFrame({DATASET: tem[DATASET].to_numpy()[~ok], LOTID: tem[LOTID].to_numpy()[~ok],
                                WAFERID: tem[WAFERID].to_numpy()[~ok], XINDEX: tem[XINDEX].to_numpy()[~ok],
                                YINDEX: tem[YINDEX].to_numpy()[~ok], "why": why[~ok]}).drop_duplicates()
            unmatched = [(str(a), str(b), str(c), int(x), int(y), str(w)) for a, b, c, x, y, w in
                         off.itertuples(index=False, name=None)]
        res = out.loc[ok].sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
        res.attrs["structures"] = list(tem.attrs.get("structures", []))
        res.attrs["warnings"] = []
        res.attrs["unmatched"] = unmatched
        return res

    def assign_tem(self, tem_dataset_id: int, sem_dataset_id: Optional[int], rows: Optional[pd.DataFrame] = None
                   ) -> int:
        """Set DATASET of a stored TEM dataset's rows to the SEM csv dataset's name (D-46): every row, or the rows
        of the dies in `rows` (LOTID, WAFERID, XINDEX, YINDEX) or of the names in `rows[DATASET]`.
        `sem_dataset_id=None` clears it. A value of the same die and structure already under that name is
        replaced. Returns the rows changed."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        if sem_dataset_id is None:
            name = ""
        else:
            row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(sem_dataset_id),))
            if row is None:
                raise WorkspaceError("There is no SEM dataset with id %s." % sem_dataset_id)
            name = str(row[0])
        where, params = "tem_dataset_id = ? AND dataset != ?", [int(tem_dataset_id), name]
        sel = None
        if rows is not None:
            if not isinstance(rows, pd.DataFrame):
                raise WorkspaceError("rows is a frame with LOTID, WAFERID, XINDEX, YINDEX, or with DATASET.")
            if all(c in rows.columns for c in DIE_KEYS):
                d = rows[DIE_KEYS].drop_duplicates()
                sel = [("die", (normalize_wafer_text(a), normalize_wafer_text(b), int(x), int(y)))
                       for a, b, x, y in d.itertuples(index=False, name=None)]
            elif DATASET in rows.columns:
                sel = [("dataset", str(s)) for s in sorted(set(dataset_cells(rows[DATASET])))]
            else:
                raise WorkspaceError("rows is a frame with LOTID, WAFERID, XINDEX, YINDEX, or with DATASET.")
        n = 0
        with self._write() as con:
            if sel is None:
                cur = con.execute("UPDATE OR REPLACE tem_value SET dataset = ? WHERE " + where, [name] + params)
                n += max(int(cur.rowcount), 0)
            else:
                for kind, v in sel:
                    if kind == "dataset":
                        cur = con.execute("UPDATE OR REPLACE tem_value SET dataset = ? WHERE " + where +
                                          " AND dataset = ?", [name] + params + [v])
                    else:
                        w = con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (v[0], v[1])).fetchone()
                        if w is None:
                            continue
                        cur = con.execute("UPDATE OR REPLACE tem_value SET dataset = ? WHERE " + where +
                                          " AND wafer_id = ? AND xindex = ? AND yindex = ?",
                                          [name] + params + [int(w[0]), v[2], v[3]])
                    n += max(int(cur.rowcount), 0)
            if n:
                con.execute("UPDATE tem_dataset SET updated_at = ? WHERE id = ?", (_now(), int(tem_dataset_id)))
        return n

    def tem_coverage(self, tem_dataset_id: int, collection_id: Optional[int] = None,
                     dataset_id: Optional[int] = None, carearea: Optional[str] = None,
                     where: Optional[Dict[str, Sequence[str]]] = None) -> pd.DataFrame:
        """The die-level alignment (contracts 1.8, D-25): one row per wafer of the TEM dataset and of the SEM
        side (a collection, ALL_SEM by default, or one dataset), with why a TEM die is not matched. A die is
        matched when the csv has rows of it in `carearea` (D-27; None: the only care area, else DataError).
        A TEM wafer with no csv wafer of its exact text takes the numerically equal one when exactly one is
        (D-29), with a note. `attrs["warnings"]` names members without the care area.
        `where` (D-48): a die is matched, and counted in n_sem_dies, when it has a row there that the condition
        keeps (read from each member's keys and dies files, no row read when they are warm); a TEM die measured
        there with no such row is noted "has no row where ..."; the wafers are matched as without it (a condition
        keeps rows, not wafers). `attrs["where"]` says the condition (`rows.where_key`)."""
        cols = [LOTID, WAFERID, "SOURCE", "n_tem_dies", "n_matched", "unmatched", "n_sem_dies", "note"]
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("tem_coverage takes a collection or a dataset, not both.")
        tem = self.tem_values(tem_dataset_id)
        warnings = []
        sets = where_sets(where)
        sd_ = self._tem_side(collection_id, dataset_id, where=sets or None)
        df, what, side = sd_["df"], sd_["what"], sd_["side"]
        areas = sort_careareas(df[CAREAREA].unique().tolist())
        ca = self._pick_carearea(carearea, areas, what)
        if dataset_id is None:
            lacking = sorted(set(df[SOURCE].unique()) - set(df.loc[df[CAREAREA] == ca, SOURCE].unique()))
            if lacking:
                warnings.append("%s ha%s no row in care area %s." % (", ".join(lacking),
                                                                    "s" if len(lacking) == 1 else "ve", ca or "(blank)"))
        all_dies, sem_dies, sem_src = {}, {}, {}
        alld = df[DIE_KEYS + [SOURCE]].drop_duplicates()
        for (lot, waf), g in alld.groupby([LOTID, WAFERID], sort=True, observed=True):
            all_dies[(lot, waf)] = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
            sem_src[(lot, waf)] = ", ".join(sorted(set(g[SOURCE].astype(str))))
            sem_dies[(lot, waf)] = set()
        in_ca = (df[CAREAREA] == ca).to_numpy()
        ca_dies = {}      # D-48: the dies measured in the care area, with or without a row the condition keeps
        if sets:
            ind = df.loc[in_ca, DIE_KEYS].drop_duplicates()
            for (lot, waf), g in ind.groupby([LOTID, WAFERID], sort=True, observed=True):
                ca_dies[(lot, waf)] = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
            in_ca = in_ca & df[_KEPT].to_numpy(dtype=bool)
        ind = df.loc[in_ca, DIE_KEYS].drop_duplicates()
        for (lot, waf), g in ind.groupby([LOTID, WAFERID], sort=True, observed=True):
            sem_dies[(lot, waf)] = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
        rows = []
        tdies = tem[DIE_KEYS + [DATASET]].drop_duplicates()
        used = set()
        groups = [(k, g) for k, g in tdies.groupby([DATASET, LOTID, WAFERID], sort=True, observed=True)]
        match = _match_tem_wafers([k for k, _ in groups], sd_)
        for (ds, lot, waf), g in groups:
            td = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
            key, prefix, as_sem = match[(ds, lot, waf)]
            if key is None:
                rows.append((lot, waf, "", len(td), 0, sorted(td), 0, prefix))
                continue
            used.add(key)
            sd = sem_dies[key]
            unmatched = sorted(td - sd)
            notes = [prefix] if prefix else []
            if as_sem:      # matched through a csv dataset (D-41, D-42): the row is the csv's wafer
                lot, waf = key
            absent = [d for d in unmatched if d not in all_dies[key]]
            kept_out = [d for d in unmatched if d in ca_dies.get(key, ())] if sets else []
            other = [d for d in unmatched if d in all_dies[key] and d not in set(kept_out)]
            if absent:
                notes.append("wafer found, die%s %s %s not in it" % ("s" if len(absent) > 1 else "", _dies_text(absent),
                                                                    "are" if len(absent) > 1 else "is"))
            if other:
                notes.append("die%s %s %s not measured in %s" % ("s" if len(other) > 1 else "", _dies_text(other),
                                                                "were" if len(other) > 1 else "was", ca or "(blank)"))
            if kept_out:
                notes.append("die%s %s ha%s no row where %s" % ("s" if len(kept_out) > 1 else "", _dies_text(kept_out),
                                                               "ve" if len(kept_out) > 1 else "s", where_words(sets)))
            rows.append((lot, waf, sem_src[key], len(td), len(td) - len(unmatched), unmatched, len(sd),
                         "; ".join(notes)))
        for w in sorted(w for w in sem_dies if w not in used):
            rows.append((w[0], w[1], sem_src[w], 0, 0, [], len(sem_dies[w]), "no TEM die on this wafer"))
        if not rows:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        else:
            out = pd.DataFrame.from_records(rows, columns=cols)
            for c in ("n_tem_dies", "n_matched", "n_sem_dies"):
                out[c] = out[c].astype(np.int64)
        out.attrs["warnings"] = warnings
        out.attrs["carearea"] = ca
        if sets:
            out.attrs["where"] = where_key(sets)
        return out

    # W9-data-tem-by-row (E-535, brief W9-tem-correlations): TEM on the rows of one csv, under the alignment in use

    def tem_by_row(self, tem_dataset_id: Optional[int], dataset_id: int, carearea: Optional[str] = None,
                   where: Optional[Dict[str, Sequence[str]]] = None) -> pd.Series:
        """The TEM value of each row of SEM csv `dataset_id` in care area `carearea` (None: the csv's only one), under
        the alignment in use: a Series named 'TEM' indexed by SRCROW (the csv's 0-based data row, sorted; every row of
        the care area is in it), NaN where the row is paired with no TEM value (no TEM at its die, its position
        outside the series, a blank TEM cell, a group with no alignment). The alignment in use is what the tables read
        (`resolve_alignments`: this csv's own for each location group, else the project's; a wafer's override first);
        it is never searched here. A series alignment pairs a TEM structure with the series' cell and every csv row at
        that cell takes its value; one value per die (or a group of one value per die) gives each row of the die the
        mean of the die's TEM values. The TEM is `tem_for(tem_dataset_id, dataset_id=)`: only the csv's own wafers.
        `attrs`: dataset_id, tem_dataset_id, carearea, `reason` ('' when TEM reaches some row; else why none:
        "No TEM is chosen." (tem_dataset_id None), "No alignment is in use ..." , "The TEM dataset has no value for
        this csv ..." (TEM of another csv, with the why of `tem_for`'s unmatched), "The alignment in use places no TEM
        value on a row of this csv ..."), `n` (rows with a value), `n_rows`, `alignment` [(group key, label,
        origin)], `warnings` (an alignment that is not on this csv's grid, ...). The positions of the rows come from
        the csv's site book (the collection facts and table cache; at most SITE_BOOKS kept in memory), so a call after
        the first for a csv and care area costs a TEM read, the stored alignments and one merge. `where` (D-48,
        W14-data-rows-level2): {column: values}, the scope's rows condition; only the rows of the care area that
        `load_sem_dataset(dataset_id, carearea=, where=)` keeps are in the Series, in `n` and in `n_rows` (the TEM is
        paired on the whole csv as before, then the rows left out are dropped); a column the rows lack raises DataError
        and a condition that keeps no row WorkspaceError, as that load does. None or {}: every row of the care area.
        `attrs["where"]` says the condition (`rows.where_key`, [] for none). [thread]"""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        ca = self._csv_carearea(dataset_id, carearea)
        sets = where_sets(where)
        kept = self._kept_srcrows(dataset_id, ca, sets)
        book = self._site_book(int(dataset_id), ca)
        src = book.df[SRCROW].to_numpy(dtype=np.int64)
        order = np.argsort(src, kind="mergesort")
        values = np.full(len(src), np.nan)
        reason, used, warnings, unmatched = "", [], [], []
        if tem_dataset_id is None:
            reason = "No TEM is chosen."
        else:
            self._need("tem_dataset", tem_dataset_id, "TEM dataset")
            pair, overrides = self.alignments(int(tem_dataset_id), int(dataset_id), carearea=ca)
            groups = [g for g in book.facts.groups if g.layout != "site"]
            resolved = resolve_alignments(groups, self.project_alignments(carearea=ca), pair)
            specs = {k: r.spec for k, r in resolved.items()}
            used = [(k, r.spec.label(), r.origin) for k, r in resolved.items()]
            used += [("%s/%s" % w, s.label(), "wafer") for w, d in sorted(overrides.items()) for s in d.values()]
            name = self._csv_name(dataset_id) or str(dataset_id)
            if not specs and not any(overrides.values()):
                reason = ("No alignment is in use for csv %s in care area %s: align the TEM series first."
                          % (name, ca or "(none)"))
            else:
                tem = self.tem_for(int(tem_dataset_id), dataset_id=int(dataset_id))
                unmatched = list(tem.attrs.get("unmatched", []))
                if not len(tem):
                    why = sorted({u[5] for u in unmatched})
                    reason = ("The TEM dataset has no value for the wafers of csv %s (it is of another csv or wafer)%s"
                              % (name, ": " + "; ".join(why[:3]) if why else "."))
                else:
                    values = tem_on_rows(book.df, groups, book.facts.group_grid, specs, overrides, tem, warnings)
                    if not np.isfinite(values).any():
                        reason = ("The alignment in use places no TEM value on a row of csv %s in care area %s%s"
                                  % (name, ca or "(none)", " (" + warnings[0] + ")" if warnings else "."))
        srt, vals = src[order], values[order]
        if kept is not None:                          # W14-data-rows-level2 (D-48): the rows the condition keeps only
            sel = np.isin(srt, kept)
            srt, vals = srt[sel], vals[sel]
            if not reason and tem_dataset_id is not None and not np.isfinite(vals).any():
                reason = ("The alignment in use places no TEM value on a row of csv %s in care area %s where %s."
                          % (self._csv_name(dataset_id) or str(dataset_id), ca or "(none)", where_words(sets)))
        out = pd.Series(vals, index=pd.Index(srt, name=SRCROW), name=TEM, dtype=np.float64)
        out.attrs.update({"dataset_id": int(dataset_id), "tem_dataset_id": None if tem_dataset_id is None else int(tem_dataset_id),
                          "carearea": ca, "reason": reason, "n": int(np.isfinite(vals).sum()), "n_rows": int(len(srt)),
                          "alignment": used, "warnings": warnings, "unmatched": unmatched, "where": where_key(sets)})
        return out

    def _kept_srcrows(self, dataset_id: int, ca: str, sets: Dict[str, set]) -> Optional[np.ndarray]:
        """W14-data-rows-level2 (D-48): the SRCROW of the csv's rows in care area `ca` that the condition `sets` keeps,
        read as every other read of the csv reads it (`load_sem_dataset(..., where=)`): a column the rows lack raises
        DataError, a condition that keeps no row WorkspaceError. None for no condition."""
        if not sets:
            return None
        t = self.load_sem_dataset(int(dataset_id), carearea=ca, where=sets)
        return np.unique(pd.to_numeric(t.df[SRCROW]).to_numpy(dtype=np.int64))

    def tem_common_rows(self, tem_dataset_id: Optional[int], dataset_id: int, columns: Sequence[str],
                        carearea: Optional[str] = None, where: Optional[Dict[str, Sequence[str]]] = None) -> TemRows:
        """The rows of csv `dataset_id` (care area `carearea`, None: the csv's only one) where every column of `columns`
        and TEM (`tem_by_row`) have a value: a `TemRows` with `rows` (indexed by SRCROW; the columns, then 'TEM'), `n`,
        `reason`, `counts` and `with_tem` per column (and `counts['TEM']`). A column is a feature of the csv (the
        site book's values) or one of the kept image features at the positions (`position_features`: the table in use;
        one that is stale or not kept raises WorkspaceError saying so). `n` 0 gives `reason`: why there is no TEM
        ("No TEM is chosen.", no alignment in use, TEM of another csv: `tem_by_row`'s), else that no row has a value in
        every column. `where` (D-48, W14-data-rows-level2): {column: values}, the scope's rows condition, read as
        `tem_by_row(where=)` reads it: the rows it drops are not in `rows`, `n`, `counts` or `with_tem`; a column the
        rows lack raises DataError, a condition that keeps no row WorkspaceError. `TemRows.where` says the condition
        (`rows.where_key`, [] for none; `where_words` in words). [thread]"""
        cols = [str(c) for c in columns]
        if not cols:
            raise WorkspaceError("columns names at least one column.")
        if TEM in cols or len(set(cols)) != len(cols):
            raise WorkspaceError("columns are different names of the csv's features or image features, never 'TEM' itself.")
        tem = self.tem_by_row(tem_dataset_id, dataset_id, carearea, where=where)
        ca = tem.attrs["carearea"]
        book = self._site_book(int(dataset_id), ca)
        csv_cols = [c for c in cols if c in book.features]
        other = [c for c in cols if c not in book.features]
        series = {}
        if csv_cols:
            b = book.df.set_index(SRCROW)
            for c in csv_cols:
                series[c] = b[c]
        if other:
            pf = self.position_features(int(dataset_id), ca, include_stale=False)
            if pf is None:
                raise WorkspaceError("No image features are kept at the positions of care area %s (%s asked)."
                                     % (ca or "(none)", ", ".join(other)))
            if pf.stale:
                raise WorkspaceError("The image features kept at the positions do not hold: %s" % pf.stale)
            lack = [c for c in other if c not in pf.columns]
            if lack:
                raise WorkspaceError("The csv has no feature %s, and the image features kept hold none of them."
                                     % ", ".join(lack))
            t = pf.table.drop_duplicates(SRCROW).set_index(SRCROW)
            for c in other:
                series[c] = t[c]
        frame = pd.DataFrame({c: series[c].reindex(tem.index).to_numpy(dtype=np.float64) for c in cols}, index=tem.index)
        frame[TEM] = tem.to_numpy()
        has = np.isfinite(frame.to_numpy(dtype=np.float64))
        counts = {c: int(has[:, i].sum()) for i, c in enumerate(cols + [TEM])}
        with_tem = {c: int((has[:, i] & has[:, -1]).sum()) for i, c in enumerate(cols)}
        keep = has.all(axis=1)
        reason = tem.attrs["reason"]
        if not keep.any() and not reason:
            reason = ("No row has a value in all of %s and TEM (rows with TEM: %d; with TEM and each column: %s)."
                      % (", ".join(cols), counts[TEM], ", ".join("%s %d" % (c, with_tem[c]) for c in cols)))
        return TemRows(frame.loc[keep], int(keep.sum()), reason, cols, counts, with_tem, list(tem.attrs["alignment"]),
                       list(tem.attrs["warnings"]), list(tem.attrs.get("where") or []))

    def append_tem_values(self, tem_dataset_id: int, values: pd.DataFrame) -> pd.DataFrame:
        """Add another file's long-form rows to a TEM dataset (one TEM csv per wafer). Structure names must
        be the dataset's (a file may hold fewer); a die already present is replaced. Returns the dataset's
        values (`tem_values`) with `attrs["warnings"]` naming the replaced dies."""
        row = self._one("SELECT structures_json FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))
        if row is None:
            raise WorkspaceError("There is no TEM dataset with id %s." % tem_dataset_id)
        structs = [str(s) for s in _loads_list(row[0])]
        v, all_structs = self._prepare_values(values, structs)
        new = [s for s in all_structs if s not in structs]
        if new:
            raise WorkspaceError("The values have structure%s %s, which the TEM dataset (%s) does not have." % (
                "s" if len(new) > 1 else "", ", ".join(new), ", ".join(structs)))
        warnings = []
        with self._write() as con:
            # D-42: a die of one csv dataset is not a die of another (the same lot, wafer and die of two csv)
            dies = v[DIE_KEYS + [DATASET]].drop_duplicates()
            replaced = []
            for lot, waf, x, y, ds in dies.itertuples(index=False, name=None):
                w = con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (lot, waf)).fetchone()
                if w is None:
                    continue
                cur = con.execute("DELETE FROM tem_value WHERE tem_dataset_id = ? AND wafer_id = ? AND xindex = ? "
                                  "AND yindex = ? AND dataset = ?", (int(tem_dataset_id), int(w[0]), int(x), int(y),
                                                                     str(ds)))
                if cur.rowcount and cur.rowcount > 0:
                    replaced.append("%s%s/%s %s" % ("%s: " % ds if ds else "", lot, waf, format_die_label(x, y)))
            self._insert_values(con, int(tem_dataset_id), v)
            con.execute("UPDATE tem_dataset SET updated_at = ? WHERE id = ?", (_now(), int(tem_dataset_id)))
        if replaced:
            warnings.append("%d die%s already in the dataset replaced: %s" % (
                len(replaced), "s were" if len(replaced) > 1 else " was",
                ", ".join(replaced[:20]) + (" ..." if len(replaced) > 20 else "")))
        out = self.tem_values(tem_dataset_id)
        out.attrs["warnings"] = warnings
        return out

    def guess_tem_wafer(self, path: str) -> Tuple[Optional[Tuple[str, str]], str]:
        """(lot, wafer) for a TEM file without lot or wafer columns, from its folders and the words of its
        file name against the wafers of the project's SEM csv, as the image folders do; with the reason."""
        known = [(str(a), str(b)) for a, b in self._query(
            "SELECT DISTINCT w.lot, w.wafer FROM sem_dataset_wafer sw JOIN wafer w ON w.id = sw.wafer_id "
            "ORDER BY w.lot, w.wafer") if a or b]
        if not known:
            return None, "the project knows no wafer yet (summarise the SEM csv first)"
        folder, base = os.path.split(os.path.abspath(str(path)))
        stem = os.path.splitext(base)[0]
        words = [p for p in re.split(r"[\s_.\-]+", stem) if p]
        guess = guess_wafer_from_path("/".join([folder.replace("\\", "/"), stem] + words), known)
        if guess is None:
            return None, "no single known wafer is named in the file's folders or name"
        return guess, "%s/%s is named in the file's path" % guess

    # ------------------------------------------------------------------------ the project's alignments

    def save_project_alignment(self, group_key: str, spec: AlignmentSpec, features: Sequence[str],
                               score: Optional[Dict[str, Any]] = None, source: str = "user",
                               carearea: Optional[str] = None, feature: str = "",
                               where: Optional[Dict[str, Sequence[str]]] = None) -> None:
        """Store (or replace) the alignment of one location group for the whole project, in one care area.
        `feature` (D-32): the feature it was found with, '' for a pooled search. `where` (D-48): the condition of
        the rows it was found on (None: every row), kept with it (`project_alignment_rows` gives it back)."""
        if source not in ("auto", "user"):
            raise WorkspaceError("The source of an alignment is 'auto' or 'user', not %r." % (source,))
        if not str(group_key):
            raise WorkspaceError("A project alignment needs a group key.")
        ca = self._project_carearea(carearea)
        score_json = json.dumps(_clean_json(score)) if score is not None else None
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO project_alignment(carearea, group_key, spec_json, features_json, "
                        "score_json, source, updated_at, feature, where_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (ca, str(group_key), spec.to_json(), json.dumps([str(f) for f in features]), score_json,
                         source, _now(), str(feature or ""), where_json(where)))

    def delete_project_alignment(self, group_key: str, carearea: Optional[str] = None) -> None:
        """Remove the project's alignment of one group in one care area (no error when there is none)."""
        ca = self._project_carearea(carearea)
        with self._write() as con:
            con.execute("DELETE FROM project_alignment WHERE carearea = ? AND group_key = ?", (ca, str(group_key)))

    def project_alignments(self, carearea: Optional[str] = None) -> Dict[str, Tuple[AlignmentSpec, List[str]]]:
        """group key -> (spec, the group's feature names when it was stored), of one care area (D-27)."""
        ca = self._project_carearea(carearea)
        out = {}
        for key, spec, feats in self._query("SELECT group_key, spec_json, features_json FROM project_alignment "
                                            "WHERE carearea = ? ORDER BY group_key", (ca,)):
            try:
                out[key] = (AlignmentSpec.from_json(spec), [str(f) for f in _loads_list(feats)])
            except (ValueError, TypeError):
                continue
        return out

    def project_alignment_rows(self, carearea: Optional[str] = None,
                               where: Optional[Dict[str, Sequence[str]]] = None) -> pd.DataFrame:
        """The project alignments of one care area with features, score and source, plus the rows kept under
        '?' (stored before care areas were kept apart); columns `carearea`, `feature`, then (D-48) `where` and
        `where_differs` as on alignment_rows."""
        cols = ["group_key", "spec", "features", "score", "source", "updated_at", "carearea", "feature", "where",
                "where_differs"]
        ca = self._project_carearea(carearea)
        now = where_of(where)
        rows = self._query("SELECT group_key, spec_json, features_json, score_json, source, updated_at, carearea, "
                           "feature, where_json FROM project_alignment WHERE carearea IN (?, ?) "
                           "ORDER BY carearea = ?, group_key", (ca, UNKNOWN_CAREAREA, UNKNOWN_CAREAREA))
        out = [(r[0], AlignmentSpec.from_json(r[1]), _loads_list(r[2]), json.loads(r[3]) if r[3] else None,
                r[4], r[5], r[6], r[7] or "", where_of(r[8]), where_of(r[8]) != now) for r in rows]
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=bool if c == "where_differs" else object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    # ------------------------------------------------------------------- the main feature (D-32)

    def set_main_feature(self, tem_dataset_id: int, feature: Optional[str], carearea: Optional[str] = None) -> None:
        """The feature that measures what this TEM dataset measures, in one care area (the project's name,
        after the name map); None or '' clears it. `carearea=None` as on the alignment methods: the
        project's only care area, else DataError."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        ca = self._project_carearea(carearea)
        with self._write() as con:
            if feature is None or not str(feature).strip():
                con.execute("DELETE FROM main_feature WHERE tem_dataset_id = ? AND carearea = ?",
                            (int(tem_dataset_id), ca))
            else:
                con.execute("INSERT OR REPLACE INTO main_feature(tem_dataset_id, carearea, feature, set_at) "
                            "VALUES (?, ?, ?, ?)", (int(tem_dataset_id), ca, str(feature).strip(), _now()))

    def main_feature(self, tem_dataset_id: int, carearea: Optional[str] = None) -> Optional[str]:
        """The stored main feature of a TEM dataset in one care area, None when none is set."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        ca = self._project_carearea(carearea)
        row = self._one("SELECT feature FROM main_feature WHERE tem_dataset_id = ? AND carearea = ?",
                        (int(tem_dataset_id), ca))
        return str(row[0]) if row else None

    # ------------------------------------------------------- the series choice of the alignment search (D-43)

    def set_alignment_series(self, tem_dataset_id: int, carearea: Optional[str],
                             only: Optional[Tuple[str, Optional[int]]],
                             where: Optional[Dict[str, Sequence[str]]] = None) -> None:
        """What every automatic search of this TEM dataset in this care area keeps to (search_alignment's `only`):
        ('row', None) rows only, ('col', None) columns only, ('row', r) / ('col', c) one series; None is Auto.
        `carearea=None` as on the main feature: the project's only care area, else DataError. `where` (D-48): the
        condition of the rows whose grid the choice was made on (a series number is a place on that grid)."""
        from .align import check_only
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        only = check_only(only)
        ca = self._project_carearea(carearea)
        with self._write() as con:
            if only is None:
                con.execute("DELETE FROM alignment_series WHERE tem_dataset_id = ? AND carearea = ?",
                            (int(tem_dataset_id), ca))
            else:
                con.execute("INSERT OR REPLACE INTO alignment_series(tem_dataset_id, carearea, axis, idx, set_at, "
                            "where_json) VALUES (?, ?, ?, ?, ?, ?)",
                            (int(tem_dataset_id), ca, only[0], only[1], _now(), where_json(where)))

    def alignment_series(self, tem_dataset_id: int, carearea: Optional[str] = None,
                         where: Optional[Dict[str, Sequence[str]]] = None) -> Optional["SeriesChoice"]:
        """The stored series choice (set_alignment_series), None for Auto. D-48: a SeriesChoice, the tuple
        (axis, index) as before (equal to the plain tuple) with `.where`, the condition it was made under ({} for
        every row), and `.where_differs`, whether that is not `where` (None: every row)."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        ca = self._project_carearea(carearea)
        row = self._one("SELECT axis, idx, where_json FROM alignment_series WHERE tem_dataset_id = ? AND carearea = ?",
                        (int(tem_dataset_id), ca))
        if row is None:
            return None
        return SeriesChoice(str(row[0]), None if row[1] is None else int(row[1]), where_of(row[2]),
                            where_of(row[2]) != where_of(where))

    def main_features(self) -> pd.DataFrame:
        """Every stored main feature: tem_dataset_id, tem_name, carearea, feature, set_at (by name, care area)."""
        cols = ["tem_dataset_id", "tem_name", "carearea", "feature", "set_at"]
        rows = self._query("SELECT m.tem_dataset_id, t.name, m.carearea, m.feature, m.set_at FROM main_feature m "
                           "JOIN tem_dataset t ON t.id = m.tem_dataset_id ORDER BY t.name, m.carearea")
        if not rows:
            return pd.DataFrame({c: pd.Series([], dtype=np.int64 if c == "tem_dataset_id" else object) for c in cols})
        out = pd.DataFrame.from_records([tuple(r) for r in rows], columns=cols)
        out["tem_dataset_id"] = out["tem_dataset_id"].astype(np.int64)
        if len(out):
            order = sort_careareas(out["carearea"].unique().tolist())
            rank = {a: i for i, a in enumerate(order)}
            out = out.assign(_r=out["carearea"].map(rank)).sort_values(["tem_name", "_r"], kind="mergesort")
            out = out.drop(columns="_r").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------- the project's names (D-15)

    def _meta(self, key: str) -> Optional[str]:
        row = self._one("SELECT value FROM meta WHERE key = ?", (key,))
        return row[0] if row else None

    def name_map(self) -> NameMap:
        """The project's name map (an empty map when none was saved)."""
        text = self._meta("name_map")
        try:
            return NameMap.from_json(text) if text else NameMap()
        except DataError:
            return NameMap()

    def save_name_map(self, names: NameMap) -> None:
        """Store the map, register csv files it turns into SEM csv files, and mark for reload (summary
        cleared) the SEM datasets whose feature names it changes. Reads csv headers only."""
        if names is None:
            names = NameMap()
        try:
            names.check()
        except DataError as e:
            raise WorkspaceError(str(e))
        old = self.name_map()
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('name_map', ?)", (names.to_json(),))
        rows = self._query("SELECT f.id, f.path, f.size, f.mtime, f.kind, f.status, f.kind_source, d.id, d.roles_json "
                           "FROM file f LEFT JOIN sem_dataset d ON d.file_id = f.id "
                           "WHERE f.kind IN ('sem_csv', 'tem_csv', 'other_csv') AND f.status = 'ok'")
        known_wafers = [(r[0], r[1]) for r in self._query("SELECT lot, wafer FROM wafer")]
        upserts, reload_ids = [], []
        for fid, path, size, mtime, kind, status, ksrc, ds_id, roles_json in rows:
            if ksrc == "scan" and kind != "sem_csv":
                sn = sniff_csv(path, n_rows=20, names=names)
                if sn.kind == "sem_csv":  # found through the key aliases
                    upserts.append((path, size, mtime, "sem_csv", "ok", None, sn.roles, None,
                                    (fid, size, mtime, kind, status)))
                continue
            if ds_id is None or not roles_json:
                continue
            try:
                feats = ColumnRoles.from_json(roles_json).features
            except (DataError, ValueError, TypeError):
                continue
            try:
                same = rename_features(feats, old) == rename_features(feats, names)
            except DataError:
                same = False
            if not same:
                reload_ids.append(int(ds_id))
        with self._write() as con:
            for item in upserts:
                src = con.execute("SELECT source_id FROM file WHERE id = ?", (item[-1][0],)).fetchone()[0]
                self._upsert_file(con, int(src), item, known_wafers)
            for ds_id in reload_ids:
                con.execute("UPDATE sem_dataset SET features_json = NULL, careareas_json = NULL, n_rows = NULL, "
                            "n_wafers = NULL, n_dies = NULL, n_sites = NULL, summarised_at = NULL WHERE id = ?",
                            (ds_id,))
                con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (ds_id,))

    def image_patterns(self) -> List[ImagePattern]:
        """The project's image patterns, without the defaults."""
        text = self._meta("image_patterns")
        out = []
        for d in _loads_list(text):
            if isinstance(d, dict):
                out.append(ImagePattern.from_dict(d))
        return out

    def save_image_patterns(self, patterns: Sequence[ImagePattern]) -> ScanSummary:
        """Store the patterns and read again the names of every registered image file and of the files kept
        as 'image_unmatched'. No folder is walked; the summary counts files whose reading changed."""
        patterns = list(patterns or [])
        bad = []
        for i, p in enumerate(patterns):
            why = check_image_pattern(p)
            if why:
                bad.append("pattern %d (%s): %s" % (i + 1, getattr(p, "template", p), why))
        if bad:
            raise WorkspaceError("Image pattern%s cannot be used: %s" % ("s" if len(bad) > 1 else "", "; ".join(bad)))
        summary = ScanSummary(source_id=0)
        rows = self._query("SELECT f.id, f.folder, f.name, f.kind, f.status, i.channel, i.site, i.detector "
                           "FROM file f LEFT JOIN image i ON i.file_id = f.id "
                           "WHERE f.kind IN ('image', 'image_unmatched')")
        upd_kind, upd_img, ins_img, del_img, touched = [], [], [], [], []
        channels = self._image_channels()   # D-37: a spelling already registered stays the channel's spelling
        for fid, folder, name, kind, status, ch, site, det in rows:
            img = parse_image_name(name, patterns, folder, channels)
            new_kind = "image" if img is not None else "image_unmatched"
            if status != "missing":
                summary.n_files += 1
                summary.by_kind[new_kind] = summary.by_kind.get(new_kind, 0) + 1
            if img is not None and img.detector == "SE" and both_detector_words(name):
                summary.warnings.append("%s holds both Internal and Topography: read as SE (%s)." % (name, img.channel))
            changed = new_kind != kind or status == "error"
            if new_kind != kind or status == "error":
                upd_kind.append((new_kind, int(fid)))
            if img is None:
                if ch is not None:
                    del_img.append((int(fid),))
                    changed = True
            elif ch is None:
                ins_img.append((int(fid), img.channel, int(img.site), img.detector or ""))
                touched.append((folder, img))
                changed = True
            elif (ch, int(site), det or "") != (img.channel, int(img.site), img.detector or ""):
                upd_img.append((img.channel, int(img.site), img.detector or "", int(fid)))
                touched.append((folder, img))
                changed = True
            elif img.lot and img.wafer:
                touched.append((folder, img))
            if changed:
                summary.n_changed += 1
        known_wafers = [(r[0], r[1]) for r in self._query("SELECT lot, wafer FROM wafer")]
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('image_patterns', ?)",
                        (json.dumps([p.to_dict() for p in patterns]),))
            con.executemany("UPDATE file SET kind = ?, status = 'ok', error = NULL WHERE id = ?", upd_kind)
            con.executemany("DELETE FROM image WHERE file_id = ?", del_img)
            con.executemany("UPDATE image SET channel = ?, site = ?, detector = ? WHERE file_id = ?", upd_img)
            con.executemany("INSERT INTO image(file_id, channel, site, detector) VALUES (?, ?, ?, ?)", ins_img)
            done = set()
            for folder, img in touched:
                key = (folder, img.lot, img.wafer)
                if key in done:
                    continue
                done.add(key)
                self._image_folder(con, folder, img, known_wafers)
            self._fold_image_channels(con)
            self._propose_folder_csv(con)
        return summary

    def set_file_kind(self, file_id: int, kind: str, roles: Optional[ColumnRoles] = None) -> None:
        """The user's word on a csv the scan classed otherwise: 'sem_csv' (with roles, or roles found through
        the name map), 'tem_csv' or 'other_csv'. Later scans keep it."""
        row = self._one("SELECT path, name, kind FROM file WHERE id = ?", (int(file_id),))
        if row is None:
            raise WorkspaceError("There is no file with id %s." % file_id)
        path, name, old_kind = row
        if kind not in USER_KINDS:
            raise WorkspaceError("A file's kind is one of %s, not %r." % (", ".join(USER_KINDS), kind))
        if not str(path).lower().endswith(CSV_EXT):
            raise WorkspaceError("%s is not a csv file." % name)
        source = "user" if roles is not None else "scan"   # D-33: roles given here are the user's
        if kind == "sem_csv":
            sn = sniff_csv(path, n_rows=20, names=self.name_map())
            if roles is None:
                roles = sn.roles
                if roles is None:
                    raise WorkspaceError("%s: say which columns are X, Y, XINDEX and YINDEX (%s)." % (name, sn.reason))
            try:
                _check_roles(roles, sn.columns)
            except SemCsvError as e:
                raise WorkspaceError("%s: %s" % (name, e))
        with self._write() as con:
            con.execute("UPDATE file SET kind = ?, kind_source = 'user', status = CASE WHEN status = 'missing' "
                        "THEN status ELSE 'ok' END, error = NULL WHERE id = ?", (kind, int(file_id)))
            ds = con.execute("SELECT id FROM sem_dataset WHERE file_id = ?", (int(file_id),)).fetchone()
            if kind == "sem_csv":
                if ds is None:
                    base = os.path.splitext(name)[0]
                    nm, k = base, 1
                    while con.execute("SELECT 1 FROM sem_dataset WHERE name = ?", (nm,)).fetchone() is not None:
                        k += 1
                        nm = "%s (%d)" % (base, k)
                    con.execute("INSERT INTO sem_dataset(file_id, name, roles_json, roles_source) VALUES (?, ?, ?, ?)",
                                (int(file_id), nm, roles.to_json(), source))
                else:
                    con.execute("UPDATE sem_dataset SET roles_json = ?, roles_source = ?, features_json = NULL, "
                                "careareas_json = NULL, n_rows = NULL, n_wafers = NULL, n_dies = NULL, n_sites = NULL, "
                                "summarised_at = NULL WHERE id = ?", (roles.to_json(), source, int(ds[0])))
                    con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(ds[0]),))
            elif ds is not None:
                con.execute("DELETE FROM sem_dataset WHERE id = ?", (int(ds[0]),))

    # ----------------------------------------------------------------------------------------- images

    def images(self, lot: Optional[str] = None, wafer: Optional[str] = None,
               channel: Optional[str] = None, dataset_id: Optional[int] = None) -> pd.DataFrame:
        """The registered images (files not missing), by folder, site and channel: columns id, path, folder, name,
        channel, site, LOTID, WAFERID (the folder's lot and wafer, '' for none), detector. `lot`, `wafer`: of the
        folder (the Images tab's filter before D-50, kept); `channel` (any case); `dataset_id` (D-50): the images
        of the folders linked to that SEM csv (`set_folder_csv`, or proposed), the call to use since W8."""
        cols = ["id", "path", "folder", "name", "channel", "site", LOTID, WAFERID, "detector"]
        sql = ("SELECT i.id, f.path, f.folder, f.name, i.channel, i.site, COALESCE(w.lot, ''), COALESCE(w.wafer, ''), "
               "i.detector FROM image i JOIN file f ON f.id = i.file_id "
               "LEFT JOIN image_folder fo ON fo.folder = f.folder LEFT JOIN wafer w ON w.id = fo.wafer_id "
               "WHERE f.status != 'missing'")
        params = []
        if lot is not None:
            sql += " AND COALESCE(w.lot, '') = ?"
            params.append(str(lot))
        if wafer is not None:
            sql += " AND COALESCE(w.wafer, '') = ?"
            params.append(str(wafer))
        if channel is not None:
            sql += " AND i.channel = ? COLLATE NOCASE"   # D-37: one channel whatever its case
            params.append(str(channel))
        if dataset_id is not None:
            sql += " AND fo.dataset_id = ?"
            params.append(int(dataset_id))
        df = self._frame(sql + " ORDER BY f.folder, i.site, i.channel", params, cols)
        if len(df):
            df["site"] = df["site"].astype(np.int64)
        return df

    def image_folders(self) -> pd.DataFrame:
        """One row per image folder: folder, n_images (files not missing), LOTID, WAFERID, wafer_source (the lot and
        wafer of before D-50: 'none', 'path', 'user'), then (D-50, schema 9) the SEM csv it belongs to: dataset_id
        (int, or None for none), dataset_name (the csv's own name, '' for none), dataset_label (its display name of
        D-49, '' for none) and dataset_source ('none', 'path': proposed from the folder's lot and wafer, 'user': set
        with `set_folder_csv`, a csv or none). [any thread]"""
        cols = ["folder", "n_images", LOTID, WAFERID, "wafer_source", "dataset_id", "dataset_name", "dataset_label",
                "dataset_source"]
        rows = self._query("SELECT fo.folder, (SELECT COUNT(*) FROM image i JOIN file f ON f.id = i.file_id "
                           "WHERE f.folder = fo.folder AND f.status != 'missing'), COALESCE(w.lot, ''), "
                           "COALESCE(w.wafer, ''), fo.wafer_source, d.id, COALESCE(d.name, ''), COALESCE(d.label, ''), "
                           "fo.dataset_source FROM image_folder fo LEFT JOIN wafer w ON w.id = fo.wafer_id "
                           "LEFT JOIN sem_dataset d ON d.id = fo.dataset_id ORDER BY fo.folder")
        if not rows:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        df = pd.DataFrame.from_records(rows, columns=cols)
        df["dataset_id"] = pd.Series([None if v is None or v != v else int(v) for v in df["dataset_id"]],
                                     dtype=object, index=df.index)
        return df

    def set_folder_wafer(self, folder: str, lot: str, wafer: str) -> None:
        """The lot and wafer of an image folder, by hand (wafer_source 'user'). Kept for the Images tab as it is
        before D-50: the link of a folder to its csv is `set_folder_csv` (a folder not linked by hand is proposed
        the csv its new lot and wafer name)."""
        with self._write() as con:
            row = con.execute("SELECT 1 FROM image_folder WHERE folder = ?", (folder,)).fetchone()
            if row is None:
                raise WorkspaceError("There is no image folder %s in the workspace." % folder)
            wid = self._wafer_id(con, lot, wafer)
            con.execute("UPDATE image_folder SET wafer_id = ?, wafer_source = 'user' WHERE folder = ?", (wid, folder))
            self._propose_folder_csv(con)

    # D-50 (W8-data-image-link): an image folder belongs to a SEM csv; inside the link an image finds its rows by SITE

    def set_folder_csv(self, folder: str, dataset_id: Optional[int], proposal: bool = False) -> Tuple[Optional[int], str]:
        """Link the image folder `folder` to SEM csv `dataset_id` by hand (dataset_source 'user'); None: the folder
        belongs to no csv, also by hand. Either is kept by every later scan, summary and wafer change. `proposal`:
        the folder goes back to what the path proposes (`dataset_id` is not read): the csv its lot and wafer name
        ('path') or none ('none'). Returns (dataset id or None, dataset_source) as stored. A folder or csv the
        workspace does not hold raises WorkspaceError. Nothing else is written. [any thread]"""
        if not proposal and dataset_id is not None:
            self._need("sem_dataset", dataset_id, "SEM dataset")
        with self._write() as con:
            if con.execute("SELECT 1 FROM image_folder WHERE folder = ?", (folder,)).fetchone() is None:
                raise WorkspaceError("There is no image folder %s in the workspace." % folder)
            if proposal:
                con.execute("UPDATE image_folder SET dataset_id = NULL, dataset_source = 'none' WHERE folder = ?",
                            (folder,))
                self._propose_folder_csv(con)
            else:
                con.execute("UPDATE image_folder SET dataset_id = ?, dataset_source = 'user' WHERE folder = ?",
                            (None if dataset_id is None else int(dataset_id), folder))
            row = con.execute("SELECT dataset_id, dataset_source FROM image_folder WHERE folder = ?",
                              (folder,)).fetchone()
        return (None if row[0] is None else int(row[0])), str(row[1])

    def _folder_link(self, folder: str, dataset_id: Optional[int]) -> int:
        row = self._one("SELECT dataset_id FROM image_folder WHERE folder = ?", (folder,))
        if row is None:
            raise WorkspaceError("There is no image folder %s in the workspace." % folder)
        if dataset_id is None:
            if row[0] is None:
                raise WorkspaceError("The image folder %s belongs to no SEM csv: link it first (set_folder_csv)."
                                     % folder)
            dataset_id = int(row[0])
        self._need("sem_dataset", dataset_id, "SEM dataset")
        return int(dataset_id)

    def csv_sites(self, dataset_id: int) -> pd.DataFrame:
        """The sites of SEM csv `dataset_id`: one row per (LOTID, WAFERID, SITE) as the file's cells say (SITE >= 0;
        a csv without a site column has none), with `careareas` (the sorted care areas the site has rows in). Read
        from the csv's keys file (`<table key>.keys.pkl`, one row per die and care area, no row of the csv) when its
        summary's n_sites says those rows hold every site (one site per die, the owner's data); else (several sites
        in a die, or no summary) from its table cache, the whole table. `attrs["sites_from"]` says which ('keys' or
        'table'). A csv not summarised is summarised first (that reads its table once). [thread]"""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        row = self._one("SELECT n_sites FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        if row is None or row[0] is None:
            self.summarise_sem(dataset_id)
            row = self._one("SELECT n_sites FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        n_sites = int(row[0]) if row and row[0] is not None else -1
        df = self._member_keys(dataset_id)[0].df
        out = self._site_rows(df)
        source = "keys"
        if len(out) != n_sites:
            out = self._site_rows(self.load_sem(dataset_id).df)
            source = "table"
        out.attrs["sites_from"] = source
        return out

    @staticmethod
    def _site_rows(df: pd.DataFrame) -> pd.DataFrame:
        cols = [LOTID, WAFERID, SITE, "careareas"]
        if SITE not in df.columns or not len(df):
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        site = pd.to_numeric(df[SITE], errors="coerce").to_numpy(dtype=np.float64)
        keep = np.isfinite(site) & (site >= 0)
        lot = df[LOTID].astype(str).to_numpy()[keep] if LOTID in df.columns else np.full(int(keep.sum()), "")
        waf = df[WAFERID].astype(str).to_numpy()[keep] if WAFERID in df.columns else np.full(int(keep.sum()), "")
        ca = df[CAREAREA].astype(str).to_numpy()[keep] if CAREAREA in df.columns else np.full(int(keep.sum()), "")
        part = pd.DataFrame({LOTID: lot, WAFERID: waf, SITE: site[keep].astype(np.int64), CAREAREA: ca})
        held = {}      # (lot, wafer, site) -> its care areas (a loop over the distinct rows: sites x care areas)
        for lo, wa, si, c in part.drop_duplicates().itertuples(index=False):
            held.setdefault((lo, wa, int(si)), set()).add(normalize_carearea(c))
        keys = sorted(held, key=lambda k: (natural_key(k[0]), natural_key(k[1]), k[2]))
        return pd.DataFrame({LOTID: [k[0] for k in keys], WAFERID: [k[1] for k in keys],
                             SITE: np.array([k[2] for k in keys], dtype=np.int64),
                             "careareas": [sort_careareas(held[k]) for k in keys]}, columns=cols)

    def folder_coverage(self, folder: str, dataset_id: Optional[int] = None) -> pd.DataFrame:
        """What the link of image folder `folder` to its SEM csv covers (D-50), per channel, in one call: the csv the
        folder belongs to, or `dataset_id` (a csv the user is about to pick). Rows: channel '' and carearea '' (every
        image against every site of the csv) first, then each channel in name order (carearea ''), then each care
        area of the csv (channel '': every image against the sites with rows in that care area); columns
        - channel, carearea, n_images (the folder's images, files not missing), n_sites (distinct sites of those
          images);
        - n_matched: those sites the csv has; n_lacking, lacking: sites of the images the csv lacks (the count, and
          a list of at most LISTED_SITES, ascending);
        - n_no_image, no_image: sites of the csv with no image (of that channel): the count and the first
          LISTED_SITES.
        A site is a SITE number: the csv's sites are those of every care area and wafer it holds (`csv_sites`, the
        keys file when it holds every site). `attrs`: dataset_id, n_csv_sites, sites_from ('keys' or 'table'),
        careareas (the csv's), n_wafers, n_shared_sites and shared_sites (site numbers with rows under two or more
        care areas, the first LISTED_SITES: named, never resolved by a guess), note ('' or sentences: a csv without
        sites, a csv of several wafers whose site numbers may name a site on each, shared site numbers). [thread]"""
        did = self._folder_link(folder, dataset_id)
        sites = self.csv_sites(did)
        csv_set = np.unique(sites[SITE].to_numpy(dtype=np.int64)) if len(sites) else np.array([], dtype=np.int64)
        rows = self._query("SELECT i.channel, i.site FROM image i JOIN file f ON f.id = i.file_id "
                           "WHERE f.folder = ? AND f.status != 'missing'", (folder,))
        ch = np.array([str(r[0]) for r in rows], dtype=object)
        st = np.array([int(r[1]) for r in rows], dtype=np.int64)
        out = []
        areas_of = {}       # site number -> its care areas over the csv's wafers
        for s, a in zip(sites[SITE].tolist(), sites["careareas"].tolist()):
            areas_of.setdefault(int(s), set()).update(a)
        areas = sort_careareas({a for v in areas_of.values() for a in v})

        def one(name: str, area: str, mask: np.ndarray, csv_part: np.ndarray):
            img_sites = np.unique(st[mask])
            matched = np.isin(img_sites, csv_part)
            lacking = img_sites[~matched]
            without = csv_part[~np.isin(csv_part, img_sites)]
            out.append({"channel": name, "carearea": area, "n_images": int(mask.sum()), "n_sites": int(len(img_sites)),
                        "n_matched": int(matched.sum()), "n_lacking": int(len(lacking)),
                        "lacking": [int(x) for x in lacking[:LISTED_SITES]], "n_no_image": int(len(without)),
                        "no_image": [int(x) for x in without[:LISTED_SITES]]})
        every = np.ones(len(st), dtype=bool)
        one("", "", every, csv_set)
        # the channels are those the folder's images have (no fixed list: a derived channel may join them later)
        for c in sorted(set(ch.tolist()), key=lambda s: (s.lower(), s)):
            one(c, "", ch == c, csv_set)
        for a in areas:      # D-50 answers: one folder holds every care area; a site's care area is its rows'
            one("", a, every, np.array(sorted(s for s, v in areas_of.items() if a in v), dtype=np.int64))
        df = pd.DataFrame(out, columns=["channel", "carearea", "n_images", "n_sites", "n_matched", "n_lacking",
                                        "lacking", "n_no_image", "no_image"])
        n_wafers = int(len(sites[[LOTID, WAFERID]].drop_duplicates())) if len(sites) else 0
        shared = sorted(s for s, v in areas_of.items() if len(v) > 1)
        notes = []
        if not len(sites):
            notes.append("The csv has no site numbers: no image finds its rows.")
        if n_wafers > 1:
            notes.append("The csv holds %d wafers: a site number may name a site on each of them." % n_wafers)
        if shared:
            notes.append("%d site number%s of the csv %s rows under more than one care area (%s%s): such a site is "
                         "counted under each, and its positions are read for a care area named." % (
                             len(shared), "" if len(shared) == 1 else "s", "has" if len(shared) == 1 else "have",
                             ", ".join(str(s) for s in shared[:LISTED_SITES]),
                             " and %d more" % (len(shared) - LISTED_SITES) if len(shared) > LISTED_SITES else ""))
        df.attrs.update({"dataset_id": did, "n_csv_sites": int(len(csv_set)), "sites_from": sites.attrs["sites_from"],
                         "careareas": areas, "n_wafers": n_wafers, "n_shared_sites": len(shared),
                         "shared_sites": shared[:LISTED_SITES], "note": " ".join(notes)})
        return df

    def site_positions(self, dataset_id: int, site: int, carearea: Optional[str] = None,
                       features: Optional[Sequence[str]] = None, group: Optional[str] = None,
                       by_feature: Optional[str] = None, leave_out_lone: bool = False) -> pd.DataFrame:
        """The positions of one site of SEM csv `dataset_id` in one care area, for the image viewer (D-50): one row
        per csv row of that site, in the csv's row order, with the columns SITE_COLUMNS (SRCROW, LOTID, WAFERID,
        XINDEX, YINDEX, SITE, CAREAREA, WAFERXREL, WAFERYREL: the physical position, XLOCAL, YLOCAL: in the die,
        `group`: the key of the location group the row is a point of ('' for none), ROW, COL: its cell on that
        group's grid, -1 for none) and then the values of `features` (in the order asked). The rows, wafer
        spelling and numbers are those the tables read: `load_sem_dataset(dataset_id, features="union",
        carearea=)`'s rows, XLOCAL / YLOCAL / groups / grids of `collection_facts(one_csv_collection(dataset_id))`
        (add_local_coords and location_groups on the whole csv in that care area). A row that is a point of two
        groups takes the first, a structure group before a site-average one.
        `carearea` (the owner, D-50: one folder holds every care area of a wafer; a site's care area is that of the
        csv rows with its SITE): None is the care area the site's rows have (`csv_sites`); a site whose rows are
        under two or more care areas is not guessed: DataError naming them (pass carearea=). A site the csv (or the
        care area) does not hold gives no row (`attrs["note"]` says it). A feature the csv does not have raises
        WorkspaceError. `attrs`: dataset_id, carearea (the one read), site, groups [(key, name, layout)], pitch (x,
        y: the die pitch), spacing {group key: (x, y)} (the step between neighbouring positions of the group's grid,
        NaN for one column or row), extent (x, y: max minus min of WAFERXREL and WAFERYREL over the site's rows, NaN
        for none), note. Every length is in the csv's own units: no unit is guessed.
        `group` (W15-data-grid-rows): None is every row of the site (a site-average point included, as a point of its
        own one-point group); `STRUCTURE_GROUP` the rows of the structure group (layout 'grid' or 'line') with the most points
        in the care area (`structure_groups`; a tie: the first), never a site average's; a group's key that group's
        rows (DataError for a key the csv lacks in the care area and for a site-average group). Then the frame holds
        only those rows, in the same order and with the same columns; attrs `group` (the key; None for every row, ''
        when the care area has no structure group: no row, `note` says it), `dropped` (the site's rows left out) and
        the others as above (`extent` of the rows given). Placing, refining, proof and the position features stand
        on the structure group's rows; the ROW and COL of its rows are its grid's.
        `by_feature` (W15-data-by-feature; not with `group`, DataError): the rows where that feature has a value, with
        ROW and COL of that feature's own grid (what the Features tab reads: a feature never has a site average's
        point among its rows unless the csv writes a value there). attrs `feature`, `group` None, `dropped`.
        `leave_out_lone` (W15-data-lone-rows; False: as before, `lone_note` ''; needs `group` or `by_feature`, else
        DataError): a row or column of the grid that holds one point in the typical site while the typical row or
        column holds LONE_FULL (3) or more is left out, and ROW / COL are numbered 0.. on what stays (a feature with the
        site average's 601st value: 0..29 and 0..19). Counted over the rows read, per (site, ROW) and (site, COL): a
        label is lone when the median over the sites that have it of the points on it is exactly 1 and the median
        over the labels of that count is >= 3: two points on a row are never lone, and a grid sparse everywhere (no
        full row) leaves nothing out. attrs `lone_note` (the sentence: "1 position on a row of its own, between rows 14
        and 15: left out." / "Nothing left out: ..." / "No position of this site is on a row or column of its own."),
        `lone_points` [(SRCROW, WAFERXREL, WAFERYREL)] of this site's rows left out (for a faint dot), `dropped` counts
        them too. The refined reads and `placed_site` / `propose_scales` take the same keyword and the same rows.
        Cost: the first call for a csv and care area builds its book from the caches (the collection facts and the
        table cache; cold, the csv is read and the facts built, as the Alignment tab's first read); later calls of
        any site slice it (SITE_BOOKS books are kept in memory, per Workspace). [thread]"""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        want = [str(f) for f in (features or [])]
        if carearea is not None:
            ca = self._pick_carearea(carearea, [], "")
        else:
            areas = self._site_careareas(int(dataset_id)).get(int(site), [])
            if len(areas) > 1:
                raise DataError("Site %d of the csv has rows under %d care areas (%s): it is not guessed which, pass "
                                "carearea=." % (int(site), len(areas), ", ".join(a if a else "(none)" for a in areas)))
            if not areas:
                out = pd.DataFrame({c: pd.Series([], dtype=object) for c in SITE_COLUMNS + want})
                out.attrs.update({"dataset_id": int(dataset_id), "carearea": "", "site": int(site), "groups": [],
                                  "pitch": (float("nan"), float("nan")), "spacing": {},
                                  "extent": (float("nan"), float("nan")), "group": None if group is None else "",
                                  "dropped": 0, "note": "The csv has no row of site %d." % int(site)})
                return out
            ca = areas[0]
        book = self._site_book(int(dataset_id), ca)
        lack = [f for f in want if f not in book.features]
        if lack:
            raise WorkspaceError("The csv has no feature %s (in care area %s)." % (", ".join(lack), ca or "(none)"))
        key, gnote, cut = self._row_cut(book, group, by_feature, ca, leave_out_lone)
        span = book.spans.get(int(site))
        cols = SITE_COLUMNS + want
        dropped = 0
        lone_words, lone_points = "", []
        if span is None:
            out = book.df.iloc[0:0][cols].copy()
            note = "The csv has no row of site %d in care area %s." % (int(site), ca or "(none)")
        else:
            out = book.df.iloc[span[0]:span[1]][cols].reset_index(drop=True)
            note = ""
            if cut is not None:
                keep, crow, ccol = cut[0][span[0]:span[1]], cut[1], cut[2]
                dropped = int((~keep).sum())
                if crow is not None:
                    out[ROW] = crow[span[0]:span[1]]
                    out[COL] = ccol[span[0]:span[1]]
                if cut[3] is not None:
                    dr = cut[3].drop[span[0]:span[1]]
                    lone_points = [(int(a), float(b), float(c)) for a, b, c in zip(
                        out.loc[dr, SRCROW], out.loc[dr, WAFERXREL], out.loc[dr, WAFERYREL])]
                    lone_words = _lone_words(cut[3], len(lone_points))
                out = out.loc[keep].reset_index(drop=True)
        if leave_out_lone and span is None and cut is not None and cut[3] is not None:
            lone_words = _lone_words(cut[3], 0)
        note = note or gnote
        if len(out):
            x, y = out[WAFERXREL].to_numpy(), out[WAFERYREL].to_numpy()
            extent = (float(np.nanmax(x) - np.nanmin(x)), float(np.nanmax(y) - np.nanmin(y)))
        else:
            extent = (float("nan"), float("nan"))
        out.attrs.update({"dataset_id": int(dataset_id), "carearea": ca, "site": int(site),
                          "groups": list(book.groups), "pitch": book.pitch, "spacing": dict(book.spacing),
                          "extent": extent, "group": key, "feature": by_feature, "dropped": dropped, "note": note,
                          "lone_note": lone_words, "lone_points": lone_points})
        return out

    def _row_cut(self, book: _SiteBook, group: Optional[str], by_feature: Optional[str], ca: str,
                 leave_out_lone: bool = False):
        """(group key or None, note, cut): `cut` is None for every row, else (rows kept as a full-length boolean array
        of the book, ROW, COL full-length arrays or None where the group's own labels stand, the `_Lone` or None).
        One rule for `site_positions` and the refined reads, so their rows line up. `leave_out_lone` (W15-data-lone-rows)
        cuts the rows on a lone row or column of those rows and numbers ROW / COL on what stays."""
        if leave_out_lone and group is None and by_feature is None:
            raise DataError("Leaving out rows and columns of one position needs the positions of one feature "
                            "(by_feature=) or one group (group=): the labels of every row are not one grid.")
        if by_feature is not None:
            if group is not None:
                raise DataError("Name a group or a feature to read the positions of, not both.")
            f = str(by_feature)
            if f not in book.features:
                raise WorkspaceError("The csv has no feature %s (in care area %s)." % (f, ca or "(none)"))
            mask, row, col = _feature_cut(book, f, ca)
            if leave_out_lone:
                lone = _lone_cut(book, ("f", f), mask, row, col)
                return None, "", (lone.keep, lone.row, lone.col, lone)
            return None, "", (mask, row, col, None)
        key, note = self._group_choice(book, group, ca)
        if key is None:
            return None, note, None
        keep = book.df["group"].to_numpy(dtype=object) == key if key else np.zeros(len(book.df), dtype=bool)
        if leave_out_lone and key:
            lone = _lone_cut(book, ("g", key), keep, book.df[ROW].to_numpy(dtype=np.int64),
                             book.df[COL].to_numpy(dtype=np.int64))
            return key, note, (lone.keep, lone.row, lone.col, lone)
        return key, note, (keep, None, None, None)

    def structure_features(self, dataset_id: int, carearea: Optional[str] = None) -> pd.DataFrame:
        """W15-data-by-feature: the features of SEM csv `dataset_id` in one care area for the choice of the feature
        whose positions a page reads (`site_positions(by_feature=)`): columns feature, group (key), layout of its
        group, n_points (rows with a value, over every site), n_rows, n_cols (its own grid's), chosen. The one
        chosen: among the features of structure groups (layout 'grid' or 'line') the commonest number of points (a
        column that also carries a site average, or any other stray row, has one more than its neighbours), the
        smaller number on a tie, the first in the csv's column order among those. attrs: carearea, chosen (the name,
        '' for none). [thread]"""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        ca = self._csv_carearea(dataset_id, carearea)
        book = self._site_book(int(dataset_id), ca)
        layout_of = {g.key: g.layout for g in book.facts.groups}
        rows = []
        for g in book.facts.groups:
            for f in g.features:
                if f in book.features:
                    n = int(book.df[f].notna().sum())
                    try:
                        grid = book.facts.grid(f)
                        nr, nc = int(grid.n_rows), int(grid.n_cols)
                    except DataError:
                        nr = nc = 0
                    rows.append((f, g.key, layout_of[g.key], n, nr, nc))
        out = pd.DataFrame(rows, columns=["feature", "group", "layout", "n_points", "n_rows", "n_cols"])
        out["chosen"] = False
        chosen = ""
        s = out[out["layout"] != "site"]
        if len(s):
            counts = s["n_points"].value_counts()
            top = counts.max()
            n_best = min(int(c) for c in counts.index[counts == top])
            chosen = str(s.loc[s["n_points"] == n_best, "feature"].iloc[0])
            out.loc[out["feature"] == chosen, "chosen"] = True
        out.attrs.update({"dataset_id": int(dataset_id), "carearea": ca, "chosen": chosen})
        return out

    @staticmethod
    def _structure_key(book: _SiteBook) -> str:
        """The key of the structure group with the most points of the book's care area ('' when it has none); a tie
        goes to the first of the groups' order."""
        best, top = "", -1
        for key, _name, layout in book.groups:
            if layout != "site" and book.n_points.get(key, 0) > top:
                best, top = key, book.n_points.get(key, 0)
        return best

    def _group_choice(self, book: _SiteBook, group: Optional[str], ca: str) -> Tuple[Optional[str], str]:
        """(the group key the rows are cut to, a note): None for every row; STRUCTURE_GROUP the structure group with most
        points ('' and its words when the care area has none); a key that group (DataError: a key the csv lacks, a
        site-average group)."""
        if group is None:
            return None, ""
        if group == STRUCTURE_GROUP:
            key = self._structure_key(book)
            if key:
                return key, ""
            return "", ("The csv has no structure group in care area %s: its positions are site averages only, there "
                        "is no grid to place." % (ca or "(none)"))
        for key, name, layout in book.groups:
            if key == group:
                if layout == "site":
                    raise DataError("Group %s (%s) of care area %s is a site average: it has one position a site and "
                                    "is never a grid to place; choose a structure group." % (
                                        name, key, ca or "(none)"))
                return key, ""
        raise DataError("The csv has no group %r in care area %s (it has %s)." % (
            group, ca or "(none)", ", ".join("%s" % k for k, _n, _l in book.groups) or "none"))

    def structure_groups(self, dataset_id: int, carearea: Optional[str] = None) -> pd.DataFrame:
        """W15-data-grid-rows: the location groups of SEM csv `dataset_id` in one care area (`carearea` None: the
        csv's only one, DataError naming them when it has two), for the choice of the group a placement stands on:
        columns key, name ('G1' ...), layout ('grid', 'line', 'site'), n_points (the csv's rows of the group in the
        care area, over every site), positions_per_die and chosen (True for the one `site_positions(group=STRUCTURE_GROUP)`
        reads: the structure group with most points; none when the care area has no structure group). In the facts'
        order. attrs: dataset_id, carearea, chosen (its key, '' for none). [thread]"""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        ca = self._csv_carearea(dataset_id, carearea)
        book = self._site_book(int(dataset_id), ca)
        chosen = self._structure_key(book)
        ppd = {g.key: int(g.positions_per_die) for g in book.facts.groups}
        out = pd.DataFrame({"key": [g[0] for g in book.groups], "name": [g[1] for g in book.groups],
                            "layout": [g[2] for g in book.groups],
                            "n_points": [book.n_points.get(g[0], 0) for g in book.groups],
                            "positions_per_die": [ppd.get(g[0], 0) for g in book.groups]},
                           columns=["key", "name", "layout", "n_points", "positions_per_die"])
        out["chosen"] = [bool(chosen) and g[0] == chosen for g in book.groups]
        out.attrs.update({"dataset_id": int(dataset_id), "carearea": ca, "chosen": chosen})
        return out

    def _site_careareas(self, dataset_id: int) -> Dict[int, List[str]]:
        """{site number: its care areas over every wafer of the csv} from `csv_sites`, kept in memory per table key
        (site_positions without a care area reads it at each call)."""
        key = self._sem_cache_key(dataset_id)[3]
        with self._books_lock:
            hit = self._site_lists.get(dataset_id)
        if hit is not None and hit[0] == key:
            return hit[1]
        sites = self.csv_sites(dataset_id)
        got = {}     # type: Dict[int, set]
        for s, areas in zip(sites[SITE].tolist(), sites["careareas"].tolist()):
            got.setdefault(int(s), set()).update(areas)
        out = {s: sort_careareas(a) for s, a in got.items()}
        with self._books_lock:
            self._site_lists[dataset_id] = (key, out)
        return out

    def _site_book(self, dataset_id: int, ca: str) -> _SiteBook:
        cid = self.one_csv_collection(dataset_id)
        key = (dataset_id, self._sem_cache_key(dataset_id)[3], ca, self._wafer_by(cid), GAP_RULE)
        with self._books_lock:
            hit = self._site_books.get(key)
            if hit is not None:
                self._site_books.move_to_end(key)
                return hit
        facts = self.collection_facts(cid, carearea=ca)
        rows = self.collection_die_rows(cid, facts.dies[DIE_KEYS], carearea=ca, facts=facts)
        local = facts.local(rows)
        n = len(local)
        grp = np.full(n, "", dtype=object)
        r_of = np.full(n, -1, dtype=np.int64)
        c_of = np.full(n, -1, dtype=np.int64)
        done = np.zeros(n, dtype=bool)
        order = [g for g in facts.groups if g.layout != "site"] + [g for g in facts.groups if g.layout == "site"]
        for g in order:                          # a loop over the groups (a few)
            fs = [f for f in g.features if f in local.columns]
            if not fs or not n:
                continue
            m = local[fs].notna().any(axis=1).to_numpy() & ~done
            if not m.any():
                continue
            pts, _grid = facts.group_points(local.loc[m, [XLOCAL, YLOCAL]], g.key)
            grp[m] = g.key
            r_of[m] = pts[ROW].to_numpy(dtype=np.int64)
            c_of[m] = pts[COL].to_numpy(dtype=np.int64)
            done |= m
        data = {}
        for c in SITE_COLUMNS:
            if c == "group":
                data[c] = grp
            elif c == ROW:
                data[c] = r_of
            elif c == COL:
                data[c] = c_of
            elif c in (LOTID, WAFERID, CAREAREA):
                data[c] = local[c].astype(str).to_numpy(dtype=object) if c in local.columns else np.full(n, "", object)
            elif c in (SRCROW, XINDEX, YINDEX, SITE):
                v = pd.to_numeric(local[c], errors="coerce") if c in local.columns else pd.Series(np.full(n, -1))
                data[c] = v.fillna(-1).to_numpy().astype(np.int64)
            else:
                data[c] = local[c].to_numpy(dtype=np.float64)
        feats = [f for f in facts.features if f in local.columns]
        for f in feats:
            data[f] = local[f].to_numpy(dtype=np.float64)
        df = pd.DataFrame(data, columns=SITE_COLUMNS + feats)
        df = df.iloc[np.argsort(df[SITE].to_numpy(), kind="mergesort")].reset_index(drop=True)
        book = _SiteBook(df, feats, facts)
        with self._books_lock:
            self._site_books[key] = book
            self._site_books.move_to_end(key)
            while len(self._site_books) > SITE_BOOKS:
                self._site_books.popitem(last=False)
        return book

    # D-50 step 2 (W8-data-placement): the placement of a csv's positions on its images, per csv and care area; the
    # proposals (never stored by the program); the derived channel sumExternal. The arithmetic is semlab.data.placement.

    def _csv_carearea(self, dataset_id: int, carearea: Optional[str]) -> str:
        """The care area a placement of csv `dataset_id` is kept under: `carearea` spelled once (D-29), checked against
        the csv's summary when it has one; None: the csv's only care area (DataError naming them when it has two)."""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        row = self._one("SELECT careareas_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        areas = [normalize_carearea(a) for a in _loads_list(row[0] if row else None)]
        ca = self._pick_carearea(carearea, areas, "The csv")
        if carearea is not None and row is not None and row[0] and ca not in areas:
            raise WorkspaceError("The csv has no care area %s (it has %s)." % (
                ca or "(none)", ", ".join(a if a else "(none)" for a in sort_careareas(areas)) or "none"))
        return ca

    def _site_carearea(self, dataset_id: int, site: int, carearea: Optional[str]) -> str:
        """The care area of site `site` as site_positions reads it: `carearea` when given, else the one its rows have
        (DataError naming them when they have two or more; '' when the csv has no row of it)."""
        if carearea is not None:
            return self._csv_carearea(dataset_id, carearea)
        self._need("sem_dataset", dataset_id, "SEM dataset")
        areas = self._site_careareas(int(dataset_id)).get(int(site), [])
        if len(areas) > 1:
            raise DataError("Site %d of the csv has rows under %d care areas (%s): it is not guessed which, pass "
                            "carearea=." % (int(site), len(areas), ", ".join(a if a else "(none)" for a in areas)))
        return areas[0] if areas else ""

    def set_placement(self, dataset_id: int, carearea: Optional[str], placement: Placement,
                      set_by: str = "user", unit_nm=None) -> Placement:
        """Store `placement` for SEM csv `dataset_id` and care area `carearea` (None: the csv's only one), replacing
        the one stored; the sites' own offsets stay. `set_by` (free text: 'user', 'two points', ...) and the time are
        stored with it. The csv unit (W8-data-pos-features): `unit_nm` ('um', 'mm' or nanometres per csv unit), else
        `placement.unit_nm` (a scale candidate's placement carries its unit), else the one stored before for this csv
        and care area (a two-point fit knows no unit), else none (None). Returns the placement as stored, its
        `unit_nm` included. DataError for a placement that cannot be used (a scale not positive, a flip not 'none',
        'x' or 'y', a unit not one). The program never calls this by itself (D-50). [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        if unit_nm is not None:
            unit = unit_nm_of(unit_nm)
        elif getattr(placement, "unit_nm", None) is not None:
            unit = unit_nm_of(placement.unit_nm)
        else:
            row = self._one("SELECT unit_nm FROM placement WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
            unit = None if row is None or row[0] is None else float(row[0])
        p = Placement(float(placement.scale_x), float(placement.scale_y), float(placement.rotation), str(placement.flip),
                      float(placement.offset_x), float(placement.offset_y), str(set_by or "user"), _now(), unit).check()
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO placement(dataset_id, carearea, scale_x, scale_y, rotation, flip, "
                        "offset_x, offset_y, set_by, set_at, unit_nm) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(dataset_id), ca, p.scale_x, p.scale_y, p.rotation, p.flip, p.offset_x, p.offset_y,
                         p.set_by, p.set_at, p.unit_nm))
        return p

    def placement(self, dataset_id: int, carearea: Optional[str] = None) -> Optional[Placement]:
        """The placement stored for SEM csv `dataset_id` and care area `carearea` (None: the csv's only one), or None
        when none is stored. Its `unit_nm` is nanometres per csv unit (None when not stored), so `p.matrix()` (pixels
        per csv unit) and `p.unit_nm` come in one call, as the ROIs in nm need them. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        row = self._one("SELECT scale_x, scale_y, rotation, flip, offset_x, offset_y, set_by, set_at, unit_nm FROM "
                        "placement WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
        if row is None:
            return None
        return Placement(float(row[0]), float(row[1]), float(row[2]), str(row[3]), float(row[4]), float(row[5]),
                         str(row[6]), str(row[7]), None if row[8] is None else float(row[8]))

    def set_placement_unit(self, dataset_id: int, carearea: Optional[str], unit_nm) -> Placement:
        """Keep the csv unit of the stored placement of SEM csv `dataset_id` and care area `carearea` ('um', 'mm' or
        nanometres per csv unit; None: not known) without touching its numbers or time: nothing placed goes stale.
        WorkspaceError when no placement is stored. Returns the placement as stored. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        unit = None if unit_nm is None else unit_nm_of(unit_nm)
        with self._write() as con:
            n = con.execute("UPDATE placement SET unit_nm = ? WHERE dataset_id = ? AND carearea = ?",
                            (unit, int(dataset_id), ca)).rowcount
        if not n:
            raise WorkspaceError("The csv has no placement stored in care area %s: store one first." % (ca or "(none)"))
        return self.placement(dataset_id, ca)

    def placements(self, dataset_id: Optional[int] = None) -> pd.DataFrame:
        """Every stored placement (of csv `dataset_id`, or of all): columns dataset_id, carearea, scale_x, scale_y,
        rotation, flip, offset_x, offset_y, set_by, set_at, n_site_offsets (sites with an offset of their own), unit_nm
        (nanometres per csv unit, None when not known). [any thread]"""
        cols = ["dataset_id", "carearea", "scale_x", "scale_y", "rotation", "flip", "offset_x", "offset_y", "set_by",
                "set_at", "n_site_offsets", "unit_nm"]
        sql = ("SELECT p.dataset_id, p.carearea, p.scale_x, p.scale_y, p.rotation, p.flip, p.offset_x, p.offset_y, "
               "p.set_by, p.set_at, (SELECT COUNT(*) FROM placement_site s WHERE s.dataset_id = p.dataset_id AND "
               "s.carearea = p.carearea), p.unit_nm FROM placement p")
        params = []
        if dataset_id is not None:
            sql += " WHERE p.dataset_id = ?"
            params.append(int(dataset_id))
        return self._frame(sql + " ORDER BY p.dataset_id, p.carearea", params, cols)

    def clear_placement(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Remove the placement of SEM csv `dataset_id` and care area `carearea` (None: the csv's only one) and its
        sites' own offsets. Returns whether one was stored. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM placement WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca)).rowcount
            con.execute("DELETE FROM placement_site WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
        return bool(n)

    def set_site_offset(self, dataset_id: int, site: int, offset: Sequence[float], carearea: Optional[str] = None,
                        set_by: str = "user") -> Tuple[float, float]:
        """Site `site` of SEM csv `dataset_id` keeps an offset of its own (x, y pixels, added to its care area's
        placement offset: a stage shift). `carearea`: None is the site's own, as site_positions reads it. The care
        area must have a stored placement (WorkspaceError otherwise). Returns the offset stored. [thread]"""
        try:
            ox, oy = float(offset[0]), float(offset[1])
        except (TypeError, ValueError, IndexError):
            raise DataError("A site's offset is (x, y) in pixels, not %r." % (offset,))
        if not (math.isfinite(ox) and math.isfinite(oy)):
            raise DataError("A site's offset is (x, y) in pixels, not %r." % (offset,))
        ca = self._site_carearea(dataset_id, site, carearea)
        with self._write() as con:
            if con.execute("SELECT 1 FROM placement WHERE dataset_id = ? AND carearea = ?",
                           (int(dataset_id), ca)).fetchone() is None:
                raise WorkspaceError("The csv has no placement stored in care area %s: store one before a site's own "
                                     "offset." % (ca or "(none)"))
            con.execute("INSERT OR REPLACE INTO placement_site(dataset_id, carearea, site, offset_x, offset_y, set_by, "
                        "set_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (int(dataset_id), ca, int(site), ox, oy,
                                                                str(set_by or "user"), _now()))
        return ox, oy

    def clear_site_offset(self, dataset_id: int, site: int, carearea: Optional[str] = None) -> bool:
        """Site `site` goes back to its care area's placement. Returns whether it had an offset. [thread]"""
        ca = self._site_carearea(dataset_id, site, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM placement_site WHERE dataset_id = ? AND carearea = ? AND site = ?",
                            (int(dataset_id), ca, int(site))).rowcount
        return bool(n)

    def site_offsets(self, dataset_id: int, carearea: Optional[str] = None) -> pd.DataFrame:
        """The sites of SEM csv `dataset_id` and care area `carearea` (None: the csv's only one) with an offset of
        their own: columns site, offset_x, offset_y, set_by, set_at, by site. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        df = self._frame("SELECT site, offset_x, offset_y, set_by, set_at FROM placement_site WHERE dataset_id = ? "
                         "AND carearea = ? ORDER BY site", (int(dataset_id), ca),
                         ["site", "offset_x", "offset_y", "set_by", "set_at"])
        if len(df):
            df["site"] = df["site"].astype(np.int64)
        return df

    def _site_offset(self, dataset_id: int, ca: str, site: int) -> Tuple[float, float]:
        row = self._one("SELECT offset_x, offset_y FROM placement_site WHERE dataset_id = ? AND carearea = ? AND "
                        "site = ?", (int(dataset_id), ca, int(site)))
        return (0.0, 0.0) if row is None else (float(row[0]), float(row[1]))

    def placed_site(self, dataset_id: int, site: int, carearea: Optional[str] = None,
                    features: Optional[Sequence[str]] = None, image_size: Optional[Sequence[int]] = None,
                    placement: Optional[Placement] = None, site_offset: Optional[Sequence[float]] = None,
                    refined=False, group: Optional[str] = None, by_feature: Optional[str] = None,
                    leave_out_lone: bool = False) -> pd.DataFrame:
        """`site_positions(dataset_id, site, carearea, features)` with the pixel of each position on the site's image:
        columns image_x, image_y (col, row of pixel centres; `placement.place`). `placement`: the stored one of the
        site's care area by default (WorkspaceError when none is stored); `site_offset`: the site's stored one by
        default ((0, 0) for none); `image_size` (width, height): the size of the site's image in the csv's folders
        by default (its header only). The reference point is `site_centre` of every row of the site in that care
        area. attrs: those of site_positions, and placement, site_offset, centre, image_size, proof (D-51: the
        ProofStatus of the stored placement of that care area, as placement_accepted gives it; image features of
        these pixels are taken only when `attrs["proof"].accepted` and the placement used is the stored one).
        `refined` (D-53): True (the set IMG_DX / IMG_DY read) or a channel's name adds the columns refined_x,
        refined_y (the refined pixel of each position, as stored: the level-2 point where not found; NaN without a
        stored point) and refined_found, and attrs["refined"] = {channel, best_point, set_at, stale}; a stale set or
        site gives NaN and False there, its words in attrs["refined"]["stale"] (never used silently); nothing stored:
        NaN, False and attrs["refined"] None. `group` (W15-data-grid-rows): as `site_positions`: None every row,
        STRUCTURE_GROUP the structure group's rows or a group's key; the reference point is then `site_centre` of those rows
        (the same point as of every row where the other groups lie inside their extent), and the refined columns
        follow the same rows. [thread]"""
        pos = self.site_positions(dataset_id, site, carearea=carearea, features=features, group=group, by_feature=by_feature,
                                  leave_out_lone=leave_out_lone)
        ca = pos.attrs["carearea"]
        if placement is None:
            placement = self.placement(dataset_id, ca)
            if placement is None:
                raise WorkspaceError("The csv has no placement stored in care area %s: store one, or pass placement= "
                                     "(propose_scales gives a start)." % (ca or "(none)"))
        if site_offset is None:
            site_offset = self._site_offset(dataset_id, ca, site)
        if image_size is None:
            image_size = self._image_size(self._site_files(int(site), dataset_id=int(dataset_id)), int(site))
        out = pos.copy()
        out.attrs = dict(pos.attrs)
        if len(pos):
            centre = site_centre(pos)
            px = place(pos, placement, image_size, centre, site_offset)
        else:
            centre = (float("nan"), float("nan"))
            px = np.zeros((0, 2))
        out[PLACED_COLUMNS[0]] = px[:, 0]
        out[PLACED_COLUMNS[1]] = px[:, 1]
        out.attrs.update({"placement": placement, "site_offset": (float(site_offset[0]), float(site_offset[1])),
                          "centre": centre, "image_size": (int(image_size[0]), int(image_size[1])),
                          "proof": self._proof_status(int(dataset_id), ca)})
        if refined is not False and refined is not None:
            n = len(out)
            rx, ry, rf = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, dtype=bool)
            rp = self.refined_points(dataset_id, ca, channel=None if refined is True else str(refined),
                                     sites=[int(site)], align=False)
            info = None
            if rp is not None:
                r = rp.sites.get(int(site))
                stale = rp.stale or (r.stale if r is not None else "")
                info = {"channel": rp.channel, "best_point": rp.best_point, "set_at": rp.set_at, "stale": stale}
                if r is not None and not stale and n:
                    a = aligned(r, out[SRCROW].to_numpy(dtype=np.int64))
                    rx, ry, rf = a.refined_px[:, 0], a.refined_px[:, 1], a.found
            out[REFINED_COLUMNS[0]] = rx
            out[REFINED_COLUMNS[1]] = ry
            out[REFINED_COLUMNS[2]] = rf
            out.attrs["refined"] = info
        return out

    @staticmethod
    def _image_size(files: pd.DataFrame, site: int) -> Tuple[int, int]:
        """(width, height) of the first readable file of `files` (the header only)."""
        from PIL import Image
        for p in files["path"]:
            try:
                with Image.open(p) as img:
                    return int(img.size[0]), int(img.size[1])
            except Exception:  # noqa: BLE001 - Pillow raises many types; the next file is tried
                continue
        raise WorkspaceError("Site %d has no readable image in the csv's folders: pass image_size=." % int(site))

    def propose_scales(self, dataset_id: int, site: int, carearea: Optional[str] = None, image: Optional[str] = None,
                       nm_per_px=None, unit: Optional[str] = None, group: Optional[str] = None,
                       by_feature: Optional[str] = None, leave_out_lone: bool = False) -> ScaleProposal:
        """The scale candidates for site `site` of SEM csv `dataset_id` (D-50 answer 2; `placement.scale_candidates`),
        never stored: the site's positions in its care area (as site_positions reads them, every row), the image
        `image` (a path) or else the site's files in the csv's folders (the first that states a pixel size in its
        tags, else the first: the channels of a site share one frame, D-50 answer 4), its size from its header and
        its pixel size from its tags (`image_pixel_size`); `nm_per_px` typed by the user and `unit` ('um', 'mm')
        chosen by the user narrow them (both: exactly one). Each candidate's placement puts the site's centre on the
        image's centre. No image content is read. WorkspaceError when the site has no image and none is given;
        DataError when it has no position. `group` (W15-data-grid-rows): as `site_positions` (None every row; STRUCTURE_GROUP
        the structure group's rows: the extent and pitch of the grid, not those of a site average among them). [thread]"""
        pos = self.site_positions(dataset_id, site, carearea=carearea, group=group, by_feature=by_feature,
                                  leave_out_lone=leave_out_lone)
        if not len(pos):
            raise DataError(pos.attrs.get("note") or "The csv has no row of site %d." % int(site))
        if image is None:
            files = self._site_files(int(site), dataset_id=int(dataset_id))
            if not len(files):
                raise WorkspaceError("Site %d has no image in the folders of the csv: link a folder (set_folder_csv) "
                                     "or pass image=." % int(site))
            chosen = None
            for p in files["path"]:
                try:
                    ps = image_pixel_size(p)
                except DataError:
                    continue
                if chosen is None:
                    chosen = (p, ps)
                if ps.known:
                    chosen = (p, ps)
                    break
            if chosen is None:
                raise WorkspaceError("Site %d has no readable image in the csv's folders." % int(site))
            image, ps = chosen
        else:
            ps = image_pixel_size(image)
        size = self._image_size(pd.DataFrame({"path": [image]}), int(site))
        return scale_candidates(pos, size, pixel_size=ps, nm_per_px=nm_per_px, unit=unit, pitch=position_pitch(pos))

    # sumExternal (D-50 answer 4): the mean of a site's four Topography images, a channel listed after the file
    # channels, read by read_channel as a file channel is, kept under cache/derived (key: the four files' path, size,
    # mtime and images.DERIVED_VERSION)

    def _site_files(self, site: Optional[int], dataset_id: Optional[int] = None,
                    folder: Optional[str] = None, source_id: Optional[int] = None) -> pd.DataFrame:
        """The image files (not missing) of site `site` (None: every site) in the folders of csv `dataset_id`, or in
        `folder`, or (neither) in every folder: columns folder, site, channel, path, by folder, site, channel."""
        sql = ("SELECT f.folder, i.site, i.channel, f.path FROM image i JOIN file f ON f.id = i.file_id "
               "LEFT JOIN image_folder fo ON fo.folder = f.folder WHERE f.status != 'missing'")
        params = []
        if dataset_id is not None and folder is not None:
            raise WorkspaceError("Name the csv or the folder of a site's images, not both.")
        if source_id is not None:
            sql += " AND f.source_id = ?"
            params.append(int(source_id))
        if dataset_id is not None:
            self._need("sem_dataset", dataset_id, "SEM dataset")
            sql += " AND fo.dataset_id = ?"
            params.append(int(dataset_id))
        elif folder is not None:
            sql += " AND f.folder = ?"
            params.append(str(folder))
        if site is not None:
            sql += " AND i.site = ?"
            params.append(int(site))
        df = self._frame(sql + " ORDER BY f.folder, i.site, i.channel, f.path", params,
                         ["folder", "site", "channel", "path"])
        if len(df):
            df["site"] = df["site"].astype(np.int64)
        return df

    def image_channels(self, dataset_id: Optional[int] = None, folder: Optional[str] = None) -> List[str]:
        """The channels of the images in the folders of csv `dataset_id`, or in `folder`, or (neither) of every
        image, in D-15's order (`images.channel_order`: internal, topo<N>, other file channels), then sumExternal
        when a site there has the four Topography images (topo1..topo4; a site is a folder's site when no csv is
        named). A file channel spelled sumExternal (a project's pattern) is listed once, as the file's. [any thread]"""
        files = self._site_files(None, dataset_id=dataset_id, folder=folder)
        chans = sorted(set(str(c) for c in files["channel"]), key=channel_order) if len(files) else []
        if SUM_EXTERNAL not in chans and len(files):
            group = ["site"] if dataset_id is not None else ["folder", "site"]
            topo = files.loc[files["channel"].isin(list(SUM_EXTERNAL_OF))]
            if len(topo) and int(topo.groupby(group, observed=True)["channel"].nunique().max()) == len(SUM_EXTERNAL_OF):
                chans.append(SUM_EXTERNAL)
        return chans

    def site_channels(self, site: int, dataset_id: Optional[int] = None, folder: Optional[str] = None
                      ) -> pd.DataFrame:
        """The channels of site `site` in the folders of csv `dataset_id`, or in `folder`: one row per file (channel
        order of D-15), then sumExternal. Columns channel, path ('' for a derived channel), derived, available
        (whether read_channel can read it: a file channel held by one file; sumExternal when the four Topography
        images are there, one file each), cached (sumExternal's mean already in the workspace cache; True for a
        file), missing (sumExternal: the Topography channels the site lacks), note ('' or one sentence). [thread]"""
        files = self._site_files(int(site), dataset_id=dataset_id, folder=folder)
        counts = files["channel"].value_counts().to_dict() if len(files) else {}
        rows = []
        order = sorted(range(len(files)), key=lambda i: (channel_order(str(files["channel"].iloc[i])),
                                                        str(files["path"].iloc[i])))
        for i in order:
            ch, p = str(files["channel"].iloc[i]), str(files["path"].iloc[i])
            two = counts.get(ch, 0) > 1
            rows.append({"channel": ch, "path": p, "derived": False, "available": not two, "cached": True,
                         "missing": [], "note": ("%d files of channel %s for site %d: name the folder" % (
                             counts[ch], ch, int(site))) if two else ""})
        if SUM_EXTERNAL not in counts:
            got = self._sum_external_files(files, int(site))
            have = got[0] is not None and os.path.isfile(self._sumex_path(got[0], int(site)))
            rows.append({"channel": SUM_EXTERNAL, "derived": True, "available": got[0] is not None,
                         "path": self._sumex_path(got[0], int(site)) if have else "",
                         "cached": have or (got[0] is not None and os.path.isfile(self._derived_path(got[0]))),
                         "missing": got[1], "note": got[2]})
        return pd.DataFrame(rows, columns=["channel", "path", "derived", "available", "cached", "missing", "note"])

    @staticmethod
    def _sum_external_files(files: pd.DataFrame, site: int) -> Tuple[Optional[List[str]], List[str], str]:
        """(the four Topography files in topo1..topo4 order, or None; the channels missing; a note) of one site."""
        by = {}
        for ch, p in zip(files["channel"], files["path"]):
            by.setdefault(str(ch), []).append(str(p))
        missing = [c for c in SUM_EXTERNAL_OF if c not in by]
        if missing:
            return None, missing, "Site %d has no %s: it lacks %s (the mean of %s)." % (
                site, SUM_EXTERNAL, ", ".join(missing), ", ".join(SUM_EXTERNAL_OF))
        two = [c for c in SUM_EXTERNAL_OF if len(by[c]) > 1]
        if two:
            return None, [], "Site %d has %s twice or more (%s): name the folder." % (
                site, ", ".join(two), "; ".join(os.path.basename(p) for c in two for p in by[c]))
        return [by[c][0] for c in SUM_EXTERNAL_OF], [], ""

    def _derived_path(self, paths: Sequence[str]) -> str:
        return os.path.join(self.cache_dir, DERIVED_FOLDER, derived_key(SUM_EXTERNAL, paths) + ".npy")

    def _sumex_path(self, paths: Sequence[str], site: int) -> str:
        """W11: the image file of a site's sumExternal, `SumEx_Site_<site>.tiff` (a float32 tiff: exact, the values
        of the .npy), in the workspace's derived folder under the key of the four files, never in the data folders."""
        return os.path.join(self.cache_dir, DERIVED_FOLDER, SUMEX_FOLDER, derived_key(SUM_EXTERNAL, paths),
                            SUMEX_FILE % int(site))

    def _keep_file(self, out: str, write) -> None:
        """`write(fh)` into a temp file beside `out`, then os.replace (a reader never sees half a file)."""
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = "%s.%d.%d.tmp" % (out, os.getpid(), threading.get_ident())
        try:
            with open(tmp, "wb") as fh:
                write(fh)
            try:
                os.replace(tmp, out)
            except PermissionError:
                if not os.path.isfile(out):
                    raise
        except OSError as e:
            raise WorkspaceError("sumExternal cannot be kept in %s: %s" % (os.path.dirname(out), e))
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _sumex_unit(self, paths: Sequence[str], site: int) -> str:
        """The marker of a site's four files (their paths only, not size or mtime): it holds the key whose files are
        the current ones, so the files of an older key can be found and removed (W11-data-sumex-size)."""
        text = "\n".join([str(int(site))] + [os.path.abspath(p) for p in paths])
        return os.path.join(self.cache_dir, DERIVED_FOLDER, SUMEX_FOLDER, hashlib.sha1(text.encode("utf-8")).hexdigest()
                            + ".current")

    def _remove_own(self, path: str, warns: Optional[List[str]]) -> None:
        """Remove one of our own derived files (never a path outside the workspace's derived folder); a failure is a
        warning (appended to `warns`, else a RuntimeWarning), not an error."""
        top = os.path.abspath(os.path.join(self.cache_dir, DERIVED_FOLDER)) + os.sep
        if not os.path.abspath(path).startswith(top) or not os.path.isfile(path):
            return
        try:
            os.remove(path)
        except OSError as e:
            text = "%s: the old file %s was not removed: %s" % (SUM_EXTERNAL, path, e)
            if warns is not None:
                warns.append(text)
            else:
                warnings.warn(text, RuntimeWarning)
            return
        if os.path.basename(os.path.dirname(os.path.dirname(path))) == SUMEX_FOLDER:
            try:
                os.rmdir(os.path.dirname(path))          # the key's folder, when it is empty now
            except OSError:
                pass

    def _sumex_current(self, paths: Sequence[str], site: int, key: str, warns: Optional[List[str]]) -> None:
        """Make `key` the current one of this site's four files; remove what an older key left (its tiff and its
        .npy). Only our own files under the derived folder."""
        marker = self._sumex_unit(paths, site)
        old = ""
        try:
            with open(marker, "r") as fh:
                old = fh.read().strip()
        except OSError:
            pass
        if old == key:
            return
        if re.fullmatch(r"[0-9a-f]{40}", old or ""):
            self._remove_own(os.path.join(self.cache_dir, DERIVED_FOLDER, SUMEX_FOLDER, old, SUMEX_FILE % int(site)), warns)
            self._remove_own(os.path.join(self.cache_dir, DERIVED_FOLDER, old + ".npy"), warns)
        try:
            self._keep_file(marker, lambda fh: fh.write(key.encode("ascii")))
        except WorkspaceError as e:
            text = "%s: the note of the current file was not kept: %s" % (SUM_EXTERNAL, e)
            if warns is not None:
                warns.append(text)
            else:
                warnings.warn(text, RuntimeWarning)

    @staticmethod
    def _save_sumex(fh, arr: np.ndarray) -> None:
        """The mean as a float32 tiff, LZW compressed (lossless; Pillow's libtiff mode F takes tiff_lzw and
        tiff_adobe_deflate, both round-trip exactly; LZW writes 9x faster for 10 % more bytes). The file holds the
        mean itself, not a coded value."""
        img = Image.fromarray(np.ascontiguousarray(arr, dtype=np.float32))
        img.save(fh, format="TIFF", compression=SUMEX_COMPRESSION)
        del img

    def _sum_external(self, paths: Sequence[str], site: int, warns: Optional[List[str]] = None
                      ) -> Tuple[np.ndarray, bool]:
        """(sumExternal of the four files, whether it was computed now). W11-data-sumex-size: one file per site, the
        tiff `_sumex_path` (float32, LZW), is the values' source. A workspace of before keeps working: a site with the
        old .npy and no tiff reads the .npy and gets its tiff; one with both reads the tiff. Once the tiff is on disk
        the old .npy of that key is removed (own file; a failure is a warning). The files of an older key of the same
        four paths (a Topography file changed) are removed when the new key's tiff stands."""
        tiff, npy = self._sumex_path(paths, int(site)), self._derived_path(paths)
        arr, fresh = None, False
        if os.path.isfile(tiff):
            try:
                got = load_image_array(tiff)
                if got.ndim == 2 and got.dtype == np.float32:
                    arr = got
            except DataError:
                pass                                   # unreadable: taken again and written over
        have_tiff = arr is not None
        if arr is None and os.path.isfile(npy):
            try:
                got = np.load(npy, allow_pickle=False)
                if got.ndim == 2 and got.dtype == np.float32:
                    arr = got
            except (OSError, ValueError):
                pass
        if arr is None:
            arr, fresh = mean_of_images(paths), True
        if not have_tiff:
            self._keep_file(tiff, lambda fh: self._save_sumex(fh, arr))
        self._remove_own(npy, warns)
        self._sumex_current(paths, int(site), os.path.basename(os.path.dirname(tiff)), warns)
        return arr, fresh

    def read_channel(self, site: int, channel: str, dataset_id: Optional[int] = None, folder: Optional[str] = None,
                     crop_bottom: int = 0) -> np.ndarray:
        """The image of channel `channel` of site `site` in the folders of csv `dataset_id`, or in `folder`, as a 2-D
        float32 array in the file's gray units (`load_image_array`; `crop_bottom` rows cut off). sumExternal is read
        the same way: the mean of the site's four Topography images (float32, exact for 8 and 16-bit files: see
        images.mean_of_images), taken on the first read and kept in the workspace cache, read back from there while
        none of the four files changes. DataError: a channel the site lacks, two files of one channel (name the
        folder), sumExternal of a site lacking a Topography image (the message names it). Call it in a job: a first
        sumExternal reads four files. [thread]"""
        if dataset_id is None and folder is None:
            raise WorkspaceError("Name the csv (dataset_id=) or the folder (folder=) of the site's images.")
        files = self._site_files(int(site), dataset_id=dataset_id, folder=folder)
        ch = str(channel)
        own = files.loc[files["channel"].str.lower() == ch.lower()] if len(files) else files
        if ch in DERIVED_CHANNELS and not len(own):
            paths, _missing, note = self._sum_external_files(files, int(site))
            if paths is None:
                raise DataError(note)
            arr = self._sum_external(paths, int(site))[0]
        else:
            if not len(own):
                raise DataError("Site %d has no image of channel %s here." % (int(site), ch))
            if len(own) > 1:
                raise DataError("Site %d has %d files of channel %s (%s): name the folder." % (
                    int(site), len(own), ch, "; ".join(str(p) for p in own["path"])))
            return load_image_array(str(own["path"].iloc[0]), crop_bottom=crop_bottom)
        crop = int(crop_bottom or 0)
        if crop > 0:
            if crop >= arr.shape[0]:
                raise DataError("Cropping %d rows leaves nothing of %s (%d rows)." % (crop, SUM_EXTERNAL, arr.shape[0]))
            arr = arr[:-crop]
        return np.ascontiguousarray(arr)

    def image_file(self, site: int, channel: str, dataset_id: Optional[int] = None, folder: Optional[str] = None,
                   crop_bottom: int = 0) -> ImageFile:
        """W12-data-derived-path (E-620): a picklable `ImageFile` for the image `read_channel` would read, nothing read
        now (one query and a file check): calling it gives the same float32 array (`crop_bottom` rows cut off), in any
        process, without the workspace. A file channel: its file. sumExternal: the site's `SumEx_Site_<N>.tiff` of the
        four files as they are now, which must be on disk (the scan with sum_external, or `build_sum_external`, wrote it);
        it is never computed here: a missing or stale one (a Topography file changed, so the key moved) is a DataError
        saying so. Same refusals as read_channel for a channel the site lacks, two files, a site lacking a Topography
        image. [thread]"""
        if dataset_id is None and folder is None:
            raise WorkspaceError("Name the csv (dataset_id=) or the folder (folder=) of the site's images.")
        files = self._site_files(int(site), dataset_id=dataset_id, folder=folder)
        ch = str(channel)
        own = files.loc[files["channel"].str.lower() == ch.lower()] if len(files) else files
        crop = int(crop_bottom or 0)
        if ch in DERIVED_CHANNELS and not len(own):
            paths, _missing, note = self._sum_external_files(files, int(site))
            if paths is None:
                raise DataError(note)
            tiff = self._sumex_path(paths, int(site))
            if not os.path.isfile(tiff):
                raise DataError("%s of site %d is not kept for the files it is now the mean of (a Topography file is new or "
                                "changed, or it was never taken): take it with the scan of the source with sum_external, "
                                "or build_sum_external." % (SUM_EXTERNAL, int(site)))
            return ImageFile(tiff, crop, SUM_EXTERNAL)
        if not len(own):
            raise DataError("Site %d has no image of channel %s here." % (int(site), ch))
        if len(own) > 1:
            raise DataError("Site %d has %d files of channel %s (%s): name the folder." % (
                int(site), len(own), ch, "; ".join(str(p) for p in own["path"])))
        return ImageFile(str(own["path"].iloc[0]), crop)

    def build_sum_external(self, dataset_id: Optional[int] = None, folder: Optional[str] = None,
                           sites: Optional[Sequence[int]] = None, cancel=None, progress=None,
                           source_id: Optional[int] = None) -> Dict[str, Any]:
        """Take sumExternal of every site (or of `sites`) in the folders of csv `dataset_id`, or in `folder`, or of
        every image folder of source `source_id` (W11: a site is then a folder's site), that lacks it in the cache,
        and write each one's image file `SumEx_Site_<N>.tiff` (see `_sumex_path`): a job ahead of the viewer and the
        feature extraction. Returns {"computed": n, "cached": n, "lacking": {site: note}} (a site without its four
        Topography images, or with one twice; with `source_id` the key is "<folder>|<site>"; "warnings": files of an
        older key that could not be removed). One file a site (the tiff, LZW float32): the .npy of before is removed
        once the tiff stands, and the files of an older key of the same four paths when one of them changed. [thread]"""
        if dataset_id is None and folder is None and source_id is None:
            raise WorkspaceError("Name the csv (dataset_id=), the folder (folder=) or the source (source_id=) of the "
                                 "images.")
        files = self._site_files(None, dataset_id=dataset_id, folder=folder, source_id=source_id)
        if source_id is not None:                       # a source holds many folders: a site of each is its own
            units = sorted(set((str(f), int(s)) for f, s in zip(files["folder"], files["site"]))) if len(files) else []
        else:
            units = [(None, s) for s in sorted(set(int(s) for s in files["site"]))] if len(files) else []
        if sites is not None:
            keep = set(int(s) for s in sites)
            units = [u for u in units if u[1] in keep] + [(None, s) for s in sorted(keep - set(u[1] for u in units))]
        report = ProgressThrottle(progress)
        out = {"computed": 0, "cached": 0, "lacking": {}, "warnings": []}
        for i, (fold, s) in enumerate(units):           # a loop over sites (files)
            check_cancel(cancel)
            at = files.loc[files["site"] == s] if fold is None else files.loc[(files["site"] == s) & (files["folder"] == fold)]
            paths, _missing, note = self._sum_external_files(at, s)
            key = s if fold is None else "%s|%d" % (fold, s)
            if paths is None:
                out["lacking"][key] = note
            elif self._sum_external(paths, s, out["warnings"])[1]:
                out["computed"] += 1
            else:
                out["cached"] += 1
            report((i + 1) / float(max(1, len(units))), "%s of site %d" % (SUM_EXTERNAL, s))
        report(1.0, "%s: %d sites" % (SUM_EXTERNAL, len(units)), force=True)
        return out

    # D-53 (W8-data-refined-store, E-473): the refined points of a csv's positions, per csv, care area and channel
    # (semlab.data.refined). A set stands on the placement stored when it was set, each site on its own offset and its
    # image files then (path, size, mtime_ns): a change of either makes them stale, which every read says, and a stale
    # point is never read as a feature or beside the placed ones. IMG_DX / IMG_DY (the moves in csv units) enter the
    # csv's table from the set the care area uses: the latest one not stale (`refined_sets()["used"]`).

    _REFINE_COLS = ("id, carearea, channel, best_col, best_row, placement_json, made_by, version, set_at, digest, "
                    "info_json, structure, point, lines_json")

    @staticmethod
    def _placement_fields(p) -> list:
        return [float(p[0]), float(p[1]), float(p[2]), str(p[3]), float(p[4]), float(p[5])]

    @staticmethod
    def _stamps(paths: Sequence[str]) -> List[list]:
        out = []
        for p in paths:
            try:
                st = os.stat(p)
                out.append([str(p), int(st.st_size), int(st.st_mtime_ns)])
            except OSError:
                out.append([str(p), -1, -1])
        return out

    def _channel_paths(self, rows: Sequence[Tuple[str, str]], channel: str, site: int) -> List[str]:
        """The files read_channel reads for `channel` of one site: its own file(s) (the name in any case), else for
        sumExternal the four Topography files; [] for none."""
        own = sorted(p for c, p in rows if str(c).lower() == str(channel).lower())
        if own or channel not in DERIVED_CHANNELS:
            return own
        files = pd.DataFrame({"channel": [c for c, _ in rows], "path": [p for _, p in rows]})
        return list(self._sum_external_files(files, int(site))[0] or [])

    def _site_image_rows(self, dataset_id: int, sites: Sequence[int]) -> Dict[int, List[Tuple[str, str]]]:
        """{site: [(channel, path)]} of the image files (not missing) of `sites` in the folders of csv `dataset_id`."""
        want = sorted(set(int(s) for s in sites))
        out = {s: [] for s in want}       # type: Dict[int, List[Tuple[str, str]]]
        for i in range(0, len(want), BATCH):
            part = want[i:i + BATCH]
            for s, c, p in self._query(
                    "SELECT i.site, i.channel, f.path FROM image i JOIN file f ON f.id = i.file_id JOIN image_folder fo "
                    "ON fo.folder = f.folder WHERE f.status != 'missing' AND fo.dataset_id = ? AND i.site IN (%s)"
                    % ", ".join("?" * len(part)), [int(dataset_id)] + part):
                out[int(s)].append((str(c), str(p)))
        return out

    def _refine_sets(self, dataset_id: int, carearea: Optional[str] = None, channel: Optional[str] = None,
                     load: Optional[str] = None, sites: Optional[Sequence[int]] = None) -> List[RefinedPoints]:
        """The stored sets of csv `dataset_id` (of one care area / channel when named), each with its staleness, its
        sites' staleness and whether IMG_DX / IMG_DY read it (decided over every set of its care area, so a care
        area named reads the same answer). `load`: 'used' reads the arrays of the used sets' sites not stale, 'all'
        those of every set (of `sites` when given); None reads no array (RefinedSite with empty arrays)."""
        rows = self._query("SELECT " + self._REFINE_COLS + " FROM refine_set WHERE dataset_id = ? ORDER BY carearea, "
                           "set_at, id", (int(dataset_id),))
        if not rows:
            return []
        ids = [int(r[0]) for r in rows]
        srows = self._query("SELECT set_id, site, n, offset_x, offset_y, files_json FROM refine_site WHERE set_id IN "
                            "(%s) ORDER BY set_id, site" % ", ".join("?" * len(ids)), ids)
        pl_now = {str(r[0]): self._placement_fields(r[1:]) for r in self._query(
            "SELECT carearea, scale_x, scale_y, rotation, flip, offset_x, offset_y FROM placement WHERE dataset_id = ?",
            (int(dataset_id),))}
        off_now = {(str(r[0]), int(r[1])): (float(r[2]), float(r[3])) for r in self._query(
            "SELECT carearea, site, offset_x, offset_y FROM placement_site WHERE dataset_id = ?", (int(dataset_id),))}
        roi_now = {str(r.carearea): r for r in self._roi_records(int(dataset_id))}
        imgs = self._site_image_rows(int(dataset_id), [int(r[1]) for r in srows])
        by_set = {}
        for sid, site, n, ox, oy, fj in srows:
            by_set.setdefault(int(sid), []).append((int(site), int(n), float(ox), float(oy), fj))
        out = []
        for sid, ca, ch, bc, br, pj, mb, ver, at, dg, ij, structure, point, lj in rows:
            pdict = json.loads(pj)
            then = [pdict["scale_x"], pdict["scale_y"], pdict["rotation"], pdict["flip"], pdict["offset_x"],
                    pdict["offset_y"]]
            now = pl_now.get(str(ca))
            area = str(ca) or "(none)"
            if now is None:
                why = "the placement of care area %s was cleared after the points were found (%s)" % (area, at)
            elif now != self._placement_fields(then):
                why = "the placement of care area %s changed after the points were found (%s)" % (area, at)
            else:
                why = ""
            if not why and str(structure or "grid") == "lines":          # D-57: the ROIs it was read with
                then_rois = (json.loads(lj or "{}").get("rois"))
                if then_rois is not None:
                    why = roi_changed_words(str(ca), at, then_rois, roi_now.get(str(ca)))
            rp = RefinedPoints(int(dataset_id), str(ca), str(ch), (float(bc), float(br)),
                               Placement(float(pdict["scale_x"]), float(pdict["scale_y"]), float(pdict["rotation"]),
                                         str(pdict["flip"]), float(pdict["offset_x"]), float(pdict["offset_y"]),
                                         str(pdict.get("set_by", "")), str(pdict.get("set_at", ""))),
                               {}, str(at), str(mb), str(ver), json.loads(ij or "{}"), str(dg), why)
            rp.set_id = int(sid)
            rp.structure = str(structure or "grid")
            if rp.structure == "lines":
                raw = json.loads(lj or "{}")
                rp.point = str(point)
                rp.lines = lines_info(raw)
                rp.point_set_at = str(raw.get("point_set_at") or at)
                rp.other_digest = point_digest(str(raw.get("base_digest", "")),
                                               POINTS[1 - POINTS.index(rp.point)] if rp.point in POINTS else "")
            for site, n, ox, oy, fj in by_set.get(int(sid), []):       # a loop over the set's sites
                rp.site_offsets[site] = (ox, oy)
                rp.n_positions[site] = n
                w = ""
                if off_now.get((str(ca), site), (0.0, 0.0)) != (ox, oy):
                    w = "site %d's own offset changed after the points were found (%s)" % (site, at)
                else:
                    stamps = self._stamps(self._channel_paths(imgs.get(site, []), str(ch), site))
                    if stamps != json.loads(fj):
                        then_paths = {p: (sz, mt) for p, sz, mt in json.loads(fj)}
                        moved = [os.path.basename(p) for p, sz, mt in stamps if then_paths.get(p) != (sz, mt)]
                        gone = [os.path.basename(p) for p in then_paths if p not in {q for q, _, _ in stamps}]
                        w = "site %d's %s image files changed after the points were found (%s): %s" % (
                            site, ch, at, ", ".join((moved + ["%s gone" % g for g in gone])[:4]) or "another file")
                rp.sites[site] = RefinedSite(site, np.zeros(0, np.int64), np.zeros((0, 2)), np.zeros((0, 2)),
                                             np.zeros((0, 2)), np.zeros(0), np.zeros(0, bool), np.zeros(0, bool), w)
            out.append(rp)
        for ca in sorted(set(rp.carearea for rp in out)):       # the used set of each care area
            good = [rp for rp in out if rp.carearea == ca and not rp.stale and
                    any(not s.stale for s in rp.sites.values())]
            if good:
                use = max(good, key=lambda rp: (rp.set_at, rp.set_id))
                use.used = True
                st = self._proof_status(int(dataset_id), ca)            # D-51: features from an accepted placement
                if not st.accepted:
                    use.refused = st.words
                elif st.proof.points == "refined" and st.proof.refined_channel != use.channel:
                    use.refused = ("The placement score of care area %s was read at the refined points of channel "
                                   "%s, not at those of channel %s: score it at them; image features are not "
                                   "taken from them (D-51)." % (ca or "(none)", st.proof.refined_channel,
                                                                 use.channel))
        if carearea is not None:
            out = [rp for rp in out if rp.carearea == carearea]
        if channel is not None:
            out = [rp for rp in out if rp.channel == channel]
        if load is not None:
            want = None if sites is None else set(int(s) for s in sites)
            for rp in out:                                        # a loop over the sets (a few)
                if load == "used" and (not rp.used or rp.refused):
                    continue
                take = [s for s, r in rp.sites.items() if (want is None or s in want)
                        and (load == "all" or not (rp.stale or r.stale))]
                if not take:
                    continue
                got = self._query("SELECT site, n, " + ", ".join(BLOBS + LINES_BLOBS + LEVEL2_BLOBS) + " FROM refine_site WHERE "
                                  "set_id = ? AND site IN (%s)" % ", ".join("?" * len(take)), [rp.set_id] + take)
                point0 = str((rp.lines or {}).get("point0", ""))
                for r in got:
                    rp.sites[int(r[0])] = unpack(int(r[0]), int(r[1]), r[2:], rp.sites[int(r[0])].stale, rp.point,
                                                 point0)
            if want is not None:
                for rp in out:
                    rp.sites = {s: r for s, r in rp.sites.items() if s in want}
        return out

    def _refined_used(self, dataset_id: int, points: bool = False) -> Tuple[str, List[RefinedPoints]]:
        """(the signature of the csv's refinement state, its sets): '' and [] for a csv without a stored set. The
        signature changes with any set stored, cleared, gone stale or used otherwise, so the table key it joins
        (`_sem_cache_key`) names the table with those moves. `points`: the used sets' arrays read (sites not stale)."""
        sets = self._refine_sets(int(dataset_id), load="used" if points else None)
        if not sets:
            return "", []
        state = [[rp.carearea, rp.channel, rp.digest, bool(rp.used), rp.stale != "",
                  sorted([s, r.stale != ""] for s, r in rp.sites.items()), rp.refused != "", rp.structure, rp.point]
                 for rp in sets]            # D-57: the kind and the point in use too (a table of the table cache says them)
        return hashlib.sha1(json.dumps(state).encode("utf-8")).hexdigest()[:12], sets

    @staticmethod
    def _with_moves(table: SemTable, sets: Sequence[RefinedPoints]) -> SemTable:
        """D-53: `table` with the features IMG_DX and IMG_DY (after its own): the used sets' moves in csv units at the
        rows of their found positions (SRCROW, in the set's care area), NaN elsewhere (a position not found, not
        refined, of a stale site or set). A csv holding a column of that name keeps its own (said in the warnings).
        A stale set is said in the warnings. D-51: a used set whose care area has no accepted placement (`refused`)
        gives nothing, its words in the warnings; none left: the table is the csv's own."""
        df = table.df
        for rp in sets:
            stale = rp.stale_sites()
            if stale:
                why = rp.stale or "; ".join(stale[s] for s in sorted(stale)[:3])
                table.warnings.append("The refined points of care area %s (channel %s) are stale on %d of %d sites "
                                      "(%s): %s and %s are not read there; refine again." % (
                                          rp.carearea or "(none)", rp.channel, len(stale), len(rp.sites), why,
                                          IMG_DX, IMG_DY))
            if rp.used and rp.refused:
                table.warnings.append("%s and %s of care area %s are not offered: %s" % (
                    IMG_DX, IMG_DY, rp.carearea or "(none)", rp.refused))
        sets = [rp for rp in sets if rp.used and not rp.refused]       # D-51: an accepted placement only
        if not sets:
            return table
        own = [c for c in MOVE_FEATURES if c in df.columns]
        if own:
            table.warnings.append("The csv has a column %s of its own: the moves of its refined points are not "
                                  "offered under that name." % ", ".join(own))
            return table
        n = len(df)
        dx, dy = np.full(n, np.nan), np.full(n, np.nan)
        src = pd.to_numeric(df[SRCROW], errors="coerce").fillna(-1).to_numpy(dtype=np.int64) if n else \
            np.zeros(0, dtype=np.int64)
        order = np.argsort(src, kind="mergesort")
        keys = src[order]
        cas = df[CAREAREA].astype(str).to_numpy() if CAREAREA in df.columns else np.full(n, "", dtype=object)
        for rp in sets:
            if not rp.used:
                continue
            for s, r in rp.sites.items():                       # a loop over the used set's sites
                if r.stale or not len(r.srcrow):
                    continue
                ok = r.found & np.isfinite(r.move_units).all(axis=1)
                want = r.srcrow[ok]
                if not len(want) or not n:
                    continue
                pos = np.minimum(np.searchsorted(keys, want), n - 1)
                hit = keys[pos] == want
                rows = order[pos[hit]]
                same = cas[rows] == rp.carearea
                rows = rows[same]
                mv = r.move_units[ok][hit][same]
                dx[rows] = mv[:, 0]
                dy[rows] = mv[:, 1]
        df[IMG_DX] = dx
        df[IMG_DY] = dy
        # D-57: which point the moves are of, per care area ('peak' | 'centre' for the kind lines, '' for a grid set)
        df.attrs["image_moves"] = {rp.carearea: {"structure": rp.structure, "point": rp.point} for rp in sets}
        table.features = list(table.features) + list(MOVE_FEATURES)
        return table

    def set_refined(self, dataset_id: int, carearea: Optional[str], result, channel: Optional[str] = None,
                    placement: Optional[Placement] = None, site_offsets: Optional[Mapping[int, Sequence[float]]] = None,
                    made_by: str = "", typed: Optional[Mapping[str, Any]] = None) -> RefinedPoints:
        """Keep the refined points of SEM csv `dataset_id`, care area `carearea` (None: the csv's only one) and the
        channel they were found on, replacing the ones stored for that csv, care area and channel (another care area
        or channel is not touched). `typed` (E-590; the kind lines): the settings as typed (smooth_px with None for
        automatic, polarity_x, polarity_y, x_pitch, min_match, min_amp, centre_level; `refined.refine_request` says
        which), kept in place of what the result says it used: the fingerprint and so a recipe carry them, and a batch
        that passes the same ones makes the same digest. `result`: builder-ml's RefineResult or a mapping of the same names
        (semlab.data.refined says the exact shape); every site's `keys` are its positions' SRCROW, rows of that site
        in that care area as site_positions gives them (DataError otherwise, naming the site). `channel`: the
        result's own by default. `placement`: the one the points were found on, by default the one stored (a
        WorkspaceError when none is; one other than the stored one makes the set stale at once, as a later change of
        the stored one does); `site_offsets` {site: (x, y)}: those used, by default each site's stored one.
        Kept with them: the best point, the placement and offsets, each site's image files of that channel (path,
        size, mtime_ns), the time, `made_by` (the caller's words, e.g. 'semlab.ml.refine 1') and REFINED_VERSION.
        Returns the set as `refined_points(..., align=False)` reads it. [thread]"""
        req = refine_request(result, channel=channel, typed=typed)
        ca = self._csv_carearea(dataset_id, carearea)
        if placement is None:
            placement = self.placement(dataset_id, ca)
            if placement is None:
                raise WorkspaceError("The csv has no placement stored in care area %s: the refined points stand on "
                                     "one; store it first, or pass placement=." % (ca or "(none)"))
        p = Placement(float(placement.scale_x), float(placement.scale_y), float(placement.rotation),
                      str(placement.flip), float(placement.offset_x), float(placement.offset_y),
                      str(getattr(placement, "set_by", "") or ""), str(getattr(placement, "set_at", "") or "")).check()
        book = self._site_book(int(dataset_id), ca)
        rows_all = book.df[SRCROW].to_numpy(dtype=np.int64)
        for s in req.sites:                                       # a loop over the sites
            span = book.spans.get(int(s.site))
            if span is None:
                raise DataError("The csv has no row of site %d in care area %s." % (s.site, ca or "(none)"))
            bad = ~np.isin(s.srcrow, rows_all[span[0]:span[1]])
            if bad.any():
                raise DataError("Site %d: %d of its %d keys are not rows of the site in care area %s (first: SRCROW "
                                "%d): the keys are site_positions' SRCROW." % (
                                    s.site, int(bad.sum()), len(s.srcrow), ca or "(none)", int(s.srcrow[bad][0])))
        so = self.site_offsets(dataset_id, ca)
        stored_offs = dict(zip(so["site"].tolist(), zip(so["offset_x"].tolist(), so["offset_y"].tolist())))
        imgs = self._site_image_rows(int(dataset_id), [s.site for s in req.sites])
        packed, site_rows = [], []
        lines = req.lines
        matrix = p.matrix() if lines is not None else None
        for s in req.sites:
            if site_offsets is not None and int(s.site) in site_offsets:
                off = site_offsets[int(s.site)]
                off = (float(off[0]), float(off[1]))
            else:
                off = tuple(float(v) for v in stored_offs.get(int(s.site), (0.0, 0.0)))
            b = pack(s, other_moves(s, req.point, matrix) if lines is not None else None)
            packed.append((int(s.site), b))
            files = self._stamps(self._channel_paths(imgs.get(int(s.site), []), req.channel, int(s.site)))
            site_rows.append((int(s.site), len(s.srcrow), off[0], off[1], json.dumps(files)) +
                             tuple(sqlite3.Binary(b[k]) for k in BLOBS + LINES_BLOBS + LEVEL2_BLOBS))
        dg = digest(req.channel, req.best_point, packed, lines)
        at = _now()
        if lines is not None:                          # D-57: the base digest, then the one with the point in use
            lines = dict(lines, base_digest=dg, point_set_at=at)
            if "rois" not in lines:                    # W10-data-rois: the ROIs kept now are those it was read with
                kept = self.rois(dataset_id, ca)
                lines["rois"] = {"x": None if kept is None or kept.roi_x is None else list(kept.roi_x),
                                 "y": None if kept is None or kept.roi_y is None else list(kept.roi_y)}
            dg = point_digest(dg, req.point)
        pj = json.dumps({"scale_x": p.scale_x, "scale_y": p.scale_y, "rotation": p.rotation, "flip": p.flip,
                         "offset_x": p.offset_x, "offset_y": p.offset_y, "set_by": p.set_by, "set_at": p.set_at})
        with self._write() as con:
            old = con.execute("SELECT id FROM refine_set WHERE dataset_id = ? AND carearea = ? AND channel = ?",
                              (int(dataset_id), ca, req.channel)).fetchone()
            if old is not None:
                con.execute("DELETE FROM refine_site WHERE set_id = ?", (int(old[0]),))
                con.execute("DELETE FROM refine_set WHERE id = ?", (int(old[0]),))
            cur = con.execute("INSERT INTO refine_set(dataset_id, carearea, channel, best_col, best_row, placement_json, "
                              "made_by, version, set_at, digest, info_json, structure, point, lines_json) VALUES "
                              "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (int(dataset_id), ca, req.channel, req.best_point[0], req.best_point[1], pj,
                               str(made_by or ""), REFINED_VERSION, at, dg, json.dumps(req.info), req.structure,
                               req.point, json.dumps(lines if lines is not None else {})))
            sid = int(cur.lastrowid)
            con.executemany("INSERT INTO refine_site(set_id, site, n, offset_x, offset_y, files_json, " +
                            ", ".join(BLOBS + LINES_BLOBS + LEVEL2_BLOBS) + ") VALUES (?, ?, ?, ?, ?, ?" + ", ?" * 13 + ")",
                            [(sid,) + r for r in site_rows])
        return self.refined_points(dataset_id, ca, channel=req.channel, align=False)

    def refined_points(self, dataset_id: int, carearea: Optional[str] = None, channel: Optional[str] = None,
                       sites: Optional[Sequence[int]] = None, align: bool = True,
                       group: Optional[str] = None, by_feature: Optional[str] = None,
                       leave_out_lone: bool = False) -> Optional[RefinedPoints]:
        """The refined points stored for SEM csv `dataset_id`, care area `carearea` (None: the csv's only one) and
        `channel` (None: the set IMG_DX / IMG_DY read, else the latest stored), or None when none is stored. Every
        site's arrays (of `sites` when given), stale ones too: `stale` (the set) and each site's `stale` say why
        they are not to be used. `align`: each site's arrays in site_positions(dataset_id, site, carearea)'s row
        order (a position without a stored point: NaN, found False, stored False); else in the stored order.
        `by_feature` (W15-data-by-feature): likewise the rows of `site_positions(..., by_feature=)`.
        `group` (W15-data-grid-rows): the rows `align` follows are those of `site_positions(..., group=group)` (None:
        every row; STRUCTURE_GROUP: the structure group's); the points are kept by SRCROW, so a set stored over every row
        of a site reads over the structure rows and a set stored over those reads over every row (the rest without a
        stored point): no set goes stale by this. Floats come back to the last bit. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        sets = self._refine_sets(int(dataset_id), carearea=ca, channel=channel, load="all", sites=sites)
        if not sets:
            return None
        rp = next((r for r in sets if r.used), None) if channel is None else sets[0]
        if rp is None:
            rp = max(sets, key=lambda r: (r.set_at, r.set_id))
        if align and rp.sites:
            book = self._site_book(int(dataset_id), ca)
            _key, _note, cut = self._row_cut(book, group, by_feature, ca, leave_out_lone)
            rows_all = book.df[SRCROW].to_numpy(dtype=np.int64)
            in_group = None if cut is None else cut[0]
            for s, r in list(rp.sites.items()):
                span = book.spans.get(int(s), (0, 0))
                rows = rows_all[span[0]:span[1]]
                if in_group is not None:
                    rows = rows[in_group[span[0]:span[1]]]
                rp.sites[s] = aligned(r, rows)
        return rp

    def refined_site(self, dataset_id: int, site: int, carearea: Optional[str] = None,
                     channel: Optional[str] = None, group: Optional[str] = None,
                     by_feature: Optional[str] = None, leave_out_lone: bool = False) -> pd.DataFrame:
        """One site's refined points as a frame in site_positions' row order (`group`: that of
        `site_positions(..., group=group)`, W15-data-grid-rows): SRCROW, refined_x, refined_y (pixels),
        dx_px, dy_px, dx_units, dy_units (the move from the csv's position), match, found, stored (the position has a
        stored point). `carearea`: None is the site's own (as site_positions). attrs: channel, best_point, set_at,
        made_by, version, stale ('' or why: the set's or the site's), placement, site_offset; an empty frame with
        attrs stale '' and channel None when nothing is stored. [thread]"""
        ca = self._site_carearea(dataset_id, site, carearea)
        cols = [SRCROW, "refined_x", "refined_y", "dx_px", "dy_px", "dx_units", "dy_units", "match", "found", "stored"]
        rp = self.refined_points(dataset_id, ca, channel=channel, sites=[int(site)], group=group, by_feature=by_feature,
                                 leave_out_lone=leave_out_lone)
        r = rp.sites.get(int(site)) if rp is not None else None
        if r is None:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
            out.attrs.update({"channel": None if rp is None else rp.channel, "stale": "", "carearea": ca})
            return out
        out = pd.DataFrame({SRCROW: r.srcrow, "refined_x": r.refined_px[:, 0], "refined_y": r.refined_px[:, 1],
                            "dx_px": r.move_px[:, 0], "dy_px": r.move_px[:, 1], "dx_units": r.move_units[:, 0],
                            "dy_units": r.move_units[:, 1], "match": r.match, "found": r.found, "stored": r.stored},
                           columns=cols)
        out.attrs.update({"channel": rp.channel, "best_point": rp.best_point, "set_at": rp.set_at,
                          "made_by": rp.made_by, "version": rp.version, "stale": rp.stale or r.stale,
                          "placement": rp.placement, "site_offset": rp.site_offsets.get(int(site), (0.0, 0.0)),
                          "carearea": ca, "structure": rp.structure, "point": rp.point})
        return out

    def refined_lines_site(self, dataset_id: int, site: int, carearea: Optional[str] = None,
                           channel: Optional[str] = None, group: Optional[str] = None,
                           by_feature: Optional[str] = None, leave_out_lone: bool = False) -> pd.DataFrame:
        """D-57: one site of a refinement of the kind `lines` as a frame in site_positions' row order (`group`: that of
        `site_positions(..., group=group)`, W15-data-grid-rows): SRCROW,
        peak_x, peak_y, centre_x, centre_y (pixels: both point sets), gap_px (centre_y minus peak_y, + : the centre
        lies below), kind (of line; -1 none), amp, match, found, stored, and `used_x`, `used_y` (the point in use).
        attrs: channel, point, strip_half, stale, carearea, structure. A set of the kind grid or none stored: an empty
        frame with attrs structure '' (grid) or None. [thread]"""
        ca = self._site_carearea(dataset_id, site, carearea)
        cols = [SRCROW, "peak_x", "peak_y", "centre_x", "centre_y", "gap_px", "kind", "amp", "match", "found", "stored",
                "used_x", "used_y"]
        rp = self.refined_points(dataset_id, ca, channel=channel, sites=[int(site)], group=group, by_feature=by_feature,
                                 leave_out_lone=leave_out_lone)
        r = rp.sites.get(int(site)) if rp is not None else None
        if r is None or rp.structure != "lines" or r.peak_px is None:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
            out.attrs.update({"channel": None if rp is None else rp.channel, "stale": "", "carearea": ca,
                              "structure": None if rp is None else rp.structure, "point": ""})
            return out
        out = pd.DataFrame({SRCROW: r.srcrow, "peak_x": r.peak_px[:, 0], "peak_y": r.peak_px[:, 1],
                            "centre_x": r.centre_px[:, 0], "centre_y": r.centre_px[:, 1],
                            "gap_px": r.centre_px[:, 1] - r.peak_px[:, 1], "kind": r.line_kind, "amp": r.amp,
                            "match": r.match, "found": r.found, "stored": r.stored,
                            "used_x": r.refined_px[:, 0], "used_y": r.refined_px[:, 1]}, columns=cols)
        out.attrs.update({"channel": rp.channel, "point": rp.point, "strip_half": rp.lines.get("strip_half"),
                          "stale": rp.stale or r.stale, "carearea": ca, "structure": "lines",
                          "set_at": rp.set_at, "point_set_at": rp.point_set_at, "digest": rp.digest,
                          # W10-data-column-offsets: this site's column offsets (None: stored without) and the arguments
                          "columns": (rp.lines.get("columns") or {}).get(int(site)),
                          "args": {k: rp.lines.get(k) for k in LINES_ARGS}})
        return out

    def _lines_set(self, dataset_id: int, carearea: Optional[str], channel: Optional[str]) -> RefinedPoints:
        """The set of the kind lines of csv `dataset_id` and care area (the one IMG_DX / IMG_DY read, else the latest),
        no arrays. DataError when none is stored or it is of the kind grid."""
        ca = self._csv_carearea(dataset_id, carearea)
        sets = self._refine_sets(int(dataset_id), carearea=ca, channel=channel)
        if not sets:
            raise DataError("No refined points are stored for care area %s." % (ca or "(none)"))
        rp = next((r for r in sets if r.used), None) if channel is None else sets[0]
        rp = rp or max(sets, key=lambda r: (r.set_at, r.set_id))
        if rp.structure != "lines":
            raise DataError("The refined points of channel %s in care area %s are of the kind grid: they have one point "
                            "only." % (rp.channel, ca or "(none)"))
        return rp

    def set_refined_point(self, dataset_id: int, carearea: Optional[str], point: str,
                          channel: Optional[str] = None) -> RefinedPoints:
        """D-57: switch the point in use of the refined points of the kind `lines` of csv `dataset_id`, care area
        `carearea` (None: the csv's only one) and `channel` (None: the set IMG_DX / IMG_DY read, else the latest):
        `point` 'peak' (the line's peak top) or 'centre' (its geometric centre). A write of one field of the set (and of
        its digest): no job is run again, no array is rewritten. What is read back as `refined_px`, the moves
        IMG_DX / IMG_DY and `placed_site(refined=...)` is the new point's; the csv's table (its key carries the digest)
        is loaded again; the image features at the positions read at the other point go stale, and hold again when the
        point is put back (the digest is the same). The same point again changes nothing. DataError: another word,
        no refined points, a set of the kind grid. Returns the set as `refined_points(..., align=False)` reads it.
        [thread]"""
        if point not in POINTS:
            raise DataError("The point in use is one of %s, not %r." % (", ".join(POINTS), point))
        rp = self._lines_set(dataset_id, carearea, channel)
        if rp.point != point:
            raw = json.loads(self._one("SELECT lines_json FROM refine_set WHERE id = ?", (rp.set_id,))[0])
            raw["point_set_at"] = _now()
            with self._write() as con:
                con.execute("UPDATE refine_set SET point = ?, digest = ?, lines_json = ? WHERE id = ?",
                            (point, point_digest(str(raw["base_digest"]), point), json.dumps(raw), rp.set_id))
        return self.refined_points(dataset_id, rp.carearea, channel=rp.channel, align=False)

    def image_move_points(self, dataset_id: int) -> Dict[str, str]:
        """D-57: which point IMG_DX / IMG_DY of csv `dataset_id` are of, per care area: {carearea: 'peak' | 'centre'}
        for a set of the kind lines, '' for a grid set (the geometric centre or the point the user named); only the care
        areas whose moves the csv's table offers (the used set, its placement accepted, D-51). The loaded table says it
        too: `df.attrs["image_moves"]` = {carearea: {"structure", "point"}}. [thread]"""
        return {rp.carearea: rp.point for rp in self._refine_sets(int(dataset_id)) if rp.used and not rp.refused}

    def _point_changed(self, dataset_id: int, carearea: str, old_digest: str) -> str:
        """'' or the words of a switch of the point in use: the set of the kind lines that `old_digest` was the digest of
        with the other point in use (what a table or proof read at it stands on)."""
        if not old_digest:
            return ""
        for r in self._query("SELECT channel, point, lines_json FROM refine_set WHERE dataset_id = ? AND carearea = ? "
                             "AND structure = 'lines'", (int(dataset_id), carearea)):
            base = str(json.loads(r[2] or "{}").get("base_digest", ""))
            for was in POINTS:
                if was != r[1] and point_digest(base, was) == old_digest:
                    return "the point in use of the refined points of channel %s was %s, it is %s now" % (r[0], was,
                                                                                                          r[1])
        return ""

    def refined_sets(self, dataset_id: Optional[int] = None) -> pd.DataFrame:
        """Every stored refinement (of csv `dataset_id`, or of all): columns dataset_id, carearea, channel, best_col,
        best_row, n_sites, n_positions, set_at, made_by, version, stale ('' or why the set is not used), n_stale_sites,
        used (IMG_DX / IMG_DY read it once its care area's placement is accepted), refused ('' or why they do not
        now: D-51, the words of placement_accepted). [thread]"""
        cols = ["dataset_id", "carearea", "channel", "best_col", "best_row", "n_sites", "n_positions", "set_at",
                "made_by", "version", "stale", "n_stale_sites", "used", "refused", "structure", "point"]
        ids = [int(dataset_id)] if dataset_id is not None else \
            [int(r[0]) for r in self._query("SELECT DISTINCT dataset_id FROM refine_set ORDER BY dataset_id")]
        out = []
        for did in ids:                                           # a loop over the csv with a set
            for rp in self._refine_sets(did):
                out.append((did, rp.carearea, rp.channel, rp.best_point[0], rp.best_point[1], len(rp.sites),
                            int(sum(rp.n_positions.values())), rp.set_at, rp.made_by, rp.version, rp.stale,
                            len(rp.stale_sites()), bool(rp.used), rp.refused, rp.structure, rp.point))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    def clear_refined(self, dataset_id: int, carearea: Optional[str] = None, channel: Optional[str] = None) -> int:
        """Remove the refined points of SEM csv `dataset_id` and care area `carearea` (None: the csv's only one), of
        `channel` (None: every channel of that care area). Returns the number of sets removed. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        sql, params = "SELECT id FROM refine_set WHERE dataset_id = ? AND carearea = ?", [int(dataset_id), ca]
        if channel is not None:
            sql += " AND channel = ?"
            params.append(str(channel))
        with self._write() as con:
            ids = [int(r[0]) for r in con.execute(sql, params).fetchall()]
            for sid in ids:
                con.execute("DELETE FROM refine_site WHERE set_id = ?", (sid,))
                con.execute("DELETE FROM refine_set WHERE id = ?", (sid,))
        return len(ids)

    # D-51 (W8-data-placement-proof, E-481): the accepted proof of a placement, per csv and care area
    # (semlab.data.proof). It stands on the placement and the care area's site offsets stored when it was accepted, the
    # csv file and the scored channel's image files of the scored sites then (path, size, mtime_ns), and the refined
    # set it read (its digest); a change of any makes it stale, which every read says. IMG_DX / IMG_DY are taken only
    # from a care area whose proof holds (`RefinedPoints.refused` says why not); every other caller of image-position
    # features asks `placement_accepted` and shows its words.

    _PROOF_SELECT = ("SELECT dataset_id, carearea, check_feature, channel, r, chance, n, roi_half_px, norm, "
                     "flip_rotation, flip, flip_decided, flip_margin, accepted_by, accepted_at, made_by, points, "
                     "refined_channel, refined_digest, placement_json, site_offsets_json, sites_json, csv_json, "
                     "files_json, info_json, version FROM placement_proof")

    def _csv_stamp(self, dataset_id: int) -> list:
        """[path, size, mtime_ns] of the SEM csv's file now ([path, -1, -1] when it cannot be read)."""
        row = self._one("SELECT f.path FROM sem_dataset d JOIN file f ON f.id = d.file_id WHERE d.id = ?",
                        (int(dataset_id),))
        return self._stamps([str(row[0])])[0] if row is not None else ["", -1, -1]

    def _proof_of(self, row) -> PlacementProof:
        """A PlacementProof from a row of _PROOF_SELECT, with its staleness (decided now)."""
        (did, ca, chk, ch, r, chance, n, half, norm, frot, flip, fdec, fmar, by, at, mb, points, rch, rdg, pj, oj, sj,
         cj, fj, ij, ver) = row
        pd_ = json.loads(pj)
        then = [pd_["scale_x"], pd_["scale_y"], pd_["rotation"], pd_["flip"], pd_["offset_x"], pd_["offset_y"]]
        offs = {int(k): (float(v[0]), float(v[1])) for k, v in json.loads(oj).items()}
        p = PlacementProof(int(did), str(ca), str(chk), str(ch), float(r), float(chance), int(n), int(half), str(norm),
                           None if flip is None else (float(frot), str(flip)), None if fdec is None else bool(fdec),
                           float("nan") if fmar is None else float(fmar), str(by), str(at), str(mb), str(points),
                           str(rch), str(rdg),
                           Placement(float(then[0]), float(then[1]), float(then[2]), str(then[3]), float(then[4]),
                                     float(then[5]), str(pd_.get("set_by", "")), str(pd_.get("set_at", ""))),
                           offs, tuple(int(s) for s in json.loads(sj)), json.loads(ij or "{}"), str(ver))
        why = []
        if p.version != PROOF_VERSION:
            why.append("it was kept in another form (version %s, now %s)" % (p.version, PROOF_VERSION))
        now = self._one("SELECT scale_x, scale_y, rotation, flip, offset_x, offset_y FROM placement WHERE "
                        "dataset_id = ? AND carearea = ?", (p.dataset_id, p.carearea))
        if now is None:
            why.append("the placement was cleared after it was accepted")
        else:
            moved = changed_fields(self._placement_fields(then), self._placement_fields(now))
            if moved:
                why.append("the placement's %s changed after it was accepted" % ", ".join(moved))
        offs_now = {int(s): (float(x), float(y)) for s, x, y in self._query(
            "SELECT site, offset_x, offset_y FROM placement_site WHERE dataset_id = ? AND carearea = ?",
            (p.dataset_id, p.carearea))}
        diff = sorted(s for s in set(offs_now) | set(offs) if offs_now.get(s) != offs.get(s))
        if diff:
            why.append("the own offset of site%s %s was set, changed or cleared after it was accepted" % (
                "s" if len(diff) > 1 else "", ", ".join(str(s) for s in diff[:6]) + (" ..." if len(diff) > 6 else "")))
        csv_then, csv_now = json.loads(cj), self._csv_stamp(p.dataset_id)
        if list(csv_now) != list(csv_then):
            why.append("the csv file %s %s" % (os.path.basename(str(csv_then[0])),
                                               "is gone" if csv_now[1] < 0 else "changed after it was accepted"))
        files_then = json.loads(fj)
        imgs = self._site_image_rows(p.dataset_id, list(p.sites))
        touched = []
        for s in p.sites:                                     # a loop over the scored sites
            stamps = self._stamps(self._channel_paths(imgs.get(s, []), p.channel, s))
            old = files_then.get(str(s), [])
            if stamps != old:
                was = {q: (sz, mt) for q, sz, mt in old}
                is_ = {q: (sz, mt) for q, sz, mt in stamps}
                here = ["%s %s" % (os.path.basename(q), "new" if q not in was else
                                   ("gone" if sz < 0 else "changed")) for q, (sz, mt) in sorted(is_.items())
                        if was.get(q) != (sz, mt)]
                here += ["%s gone" % os.path.basename(q) for q in sorted(was) if q not in is_]
                touched += here or ["site %d's files" % s]
        if touched:
            why.append("the %s images it read changed: %s" % (p.channel, ", ".join(touched[:4]) +
                                                               (" ..." if len(touched) > 4 else "")))
        if p.points == "refined":
            got = self._one("SELECT digest FROM refine_set WHERE dataset_id = ? AND carearea = ? AND channel = ?",
                            (p.dataset_id, p.carearea, p.refined_channel))
            if got is None:
                why.append("the refined points of channel %s it read were cleared" % p.refined_channel)
            elif str(got[0]) != p.refined_digest:
                moved = self._point_changed(p.dataset_id, p.carearea, p.refined_digest)
                why.append(moved or "the refined points of channel %s it read were stored again" % p.refined_channel)
        p.stale = "; ".join(why)
        return p

    def _proof_status(self, dataset_id: int, ca: str) -> ProofStatus:
        row = self._one(self._PROOF_SELECT + " WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
        if row is None:
            return ProofStatus(int(dataset_id), ca, False, "none", none_words(ca))
        p = self._proof_of(row)
        if p.stale:
            return ProofStatus(int(dataset_id), ca, False, "stale", stale_words(ca, p.accepted_at, p.stale), p.stale, p)
        return ProofStatus(int(dataset_id), ca, True, "accepted", accepted_words(p), "", p)

    def set_placement_proof(self, dataset_id: int, carearea: Optional[str], score, offset_map=None,
                            accepted_by: str = "user", channel: Optional[str] = None, refined=None,
                            placement: Optional[Placement] = None,
                            site_offsets: Optional[Mapping[int, Sequence[float]]] = None,
                            made_by: str = "") -> PlacementProof:
        """Keep `score` (builder-ml's PlacementScore or a mapping of its names; semlab.data.proof says the shape) as
        the accepted proof of the placement of SEM csv `dataset_id` in care area `carearea` (None: the csv's only
        one), with `offset_map` (its OffsetMap or a mapping; None when no map was run), replacing the one kept.
        `accepted_by`: 'user' or 'auto' (automatic: refused with a DataError when |r| is not above chance or the map
        decided another turn or flip than the placement's; the user may accept either, D-51). `channel`: the score's
        own by default. `refined`: None or False (the score read the csv's positions placed), True (the refined
        points IMG_DX / IMG_DY would read, else the latest set) or a channel's name: the set it read, kept by its
        digest (WorkspaceError for none, DataError for a stale one). `placement`: the one scored, by default the one
        stored (WorkspaceError when none is; one other than the stored one is stale at once); `site_offsets` {site:
        (x, y)}: those used where they differ from the stored ones. Kept with it: the care area's site offsets, the
        csv file's stamp and the scored sites' image files of the channel (path, size, mtime_ns), the time, `made_by`
        and PROOF_VERSION. DataError: a check feature the csv does not have, a site without a row in the care area.
        Returns the proof as `placement_proof` reads it. [thread]"""
        req = proof_request(score, offset_map, channel)
        by = str(accepted_by or "").strip().lower()
        if by not in ACCEPTED_BY:
            raise DataError("A placement is accepted by 'user' or 'auto', not %r." % (accepted_by,))
        ca = self._csv_carearea(dataset_id, carearea)
        if placement is None:
            placement = self.placement(dataset_id, ca)
            if placement is None:
                raise WorkspaceError("The csv has no placement stored in care area %s: a score proves a stored "
                                     "placement; store it first, or pass placement=." % (ca or "(none)"))
        p = Placement(float(placement.scale_x), float(placement.scale_y), float(placement.rotation),
                      str(placement.flip), float(placement.offset_x), float(placement.offset_y),
                      str(getattr(placement, "set_by", "") or ""), str(getattr(placement, "set_at", "") or "")).check()
        row = self._one("SELECT features_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        feats = _loads_list(row[0]) if row is not None and row[0] else []
        if feats and req.check not in feats and req.check not in MOVE_FEATURES:
            raise DataError("The check feature %s is not a feature of the csv." % req.check)
        book = self._site_book(int(dataset_id), ca)
        lacking = [s for s in req.sites if s not in book.spans]
        if lacking:
            raise DataError("The csv has no row of site%s %s in care area %s." % (
                "s" if len(lacking) > 1 else "", ", ".join(str(s) for s in lacking[:6]), ca or "(none)"))
        if by == "auto":
            if not abs(req.r) > req.chance:
                raise DataError("A placement is accepted automatically only above chance: %s r %.3f, chance %.3f. "
                                "The user may accept it." % (req.check, req.r, req.chance))
            if req.flip is not None and req.flip_decided and not same_way(req.flip, p):
                raise DataError("The offset map decided %s turned %g, the placement is %s turned %g: it is not "
                                "accepted automatically." % (req.flip[1], req.flip[0], p.flip, p.rotation))
        points, rch, rdg = "placed", "", ""
        if refined is not None and refined is not False:
            sets = self._refine_sets(int(dataset_id), carearea=ca, channel=None if refined is True else str(refined))
            if not sets:
                raise WorkspaceError("No refined points of %s are stored in care area %s." % (
                    "any channel" if refined is True else "channel %s" % refined, ca or "(none)"))
            rp = (next((r for r in sets if r.used), None) if refined is True else sets[0]) or \
                max(sets, key=lambda r: (r.set_at, r.set_id))
            if rp.stale:
                raise DataError("The refined points of channel %s are stale (%s): refine again before a score is "
                                "accepted at them." % (rp.channel, rp.stale))
            points, rch, rdg = "refined", rp.channel, rp.digest
        so = self.site_offsets(dataset_id, ca)
        offs = {int(s): [float(x), float(y)] for s, x, y in zip(so["site"], so["offset_x"], so["offset_y"])}
        for s, v in (site_offsets or {}).items():
            offs[int(s)] = [float(v[0]), float(v[1])]
        imgs = self._site_image_rows(int(dataset_id), list(req.sites))
        files = {str(s): self._stamps(self._channel_paths(imgs.get(s, []), req.channel, s)) for s in req.sites}
        pj = json.dumps({"scale_x": p.scale_x, "scale_y": p.scale_y, "rotation": p.rotation, "flip": p.flip,
                         "offset_x": p.offset_x, "offset_y": p.offset_y, "set_by": p.set_by, "set_at": p.set_at})
        margin = req.flip_margin if math.isfinite(req.flip_margin) else None
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO placement_proof(dataset_id, carearea, check_feature, channel, r, "
                        "chance, n, roi_half_px, norm, flip_rotation, flip, flip_decided, flip_margin, accepted_by, "
                        "accepted_at, made_by, points, refined_channel, refined_digest, placement_json, "
                        "site_offsets_json, sites_json, csv_json, files_json, info_json, version) VALUES "
                        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(dataset_id), ca, req.check, req.channel, req.r, req.chance, req.n, req.roi_half_px,
                         req.norm, None if req.flip is None else req.flip[0], None if req.flip is None else req.flip[1],
                         None if req.flip_decided is None else int(req.flip_decided), margin, by, _now(),
                         str(made_by or ""), points, rch, rdg, pj,
                         json.dumps({str(k): v for k, v in sorted(offs.items())}), json.dumps(list(req.sites)),
                         json.dumps(self._csv_stamp(int(dataset_id))), json.dumps(files), json.dumps(req.info),
                         PROOF_VERSION))
        return self.placement_proof(dataset_id, ca)

    def placement_proof(self, dataset_id: int, carearea: Optional[str] = None) -> Optional[PlacementProof]:
        """The proof kept for the placement of SEM csv `dataset_id` in care area `carearea` (None: the csv's only
        one), or None; its `stale` says why it no longer holds ('' when it holds). [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        row = self._one(self._PROOF_SELECT + " WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
        return None if row is None else self._proof_of(row)

    def placement_accepted(self, dataset_id: int, carearea: Optional[str] = None) -> ProofStatus:
        """D-51, the one call before any image-position feature is handed out: whether the placement of SEM csv
        `dataset_id` in care area `carearea` (None: the csv's only one) is accepted with a proof that still holds.
        ProofStatus: `accepted` (its truth value), `state` ('accepted', 'none', 'stale'), `words` (the sentence to
        show: what was accepted, or "No placement score accepted for care area LE500: ..." / why it no longer
        holds), `stale`, `proof`. Reads one row and stats the csv and the scored images' files. [thread]"""
        return self._proof_status(int(dataset_id), self._csv_carearea(dataset_id, carearea))

    def placement_proofs(self, dataset_id: Optional[int] = None) -> pd.DataFrame:
        """Every kept proof (of csv `dataset_id`, or of all): columns dataset_id, carearea, check, channel, r, chance,
        n, roi_half_px, norm, flip_rotation, flip, flip_decided, flip_margin (None / NaN without a map),
        accepted_by, accepted_at, made_by, points, refined_channel, n_sites, version, accepted (it holds), stale
        ('' or why not). [thread]"""
        sql, params = self._PROOF_SELECT, []
        if dataset_id is not None:
            sql += " WHERE dataset_id = ?"
            params.append(int(dataset_id))
        out = []
        for row in self._query(sql + " ORDER BY dataset_id, carearea", params):     # a loop over the proofs
            p = self._proof_of(row)
            out.append((p.dataset_id, p.carearea, p.check, p.channel, p.r, p.chance, p.n, p.roi_half_px, p.norm,
                        None if p.flip is None else p.flip[0], None if p.flip is None else p.flip[1], p.flip_decided,
                        p.flip_margin, p.accepted_by, p.accepted_at, p.made_by, p.points, p.refined_channel,
                        len(p.sites), p.version, not p.stale, p.stale))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in PROOF_COLUMNS})
        return pd.DataFrame.from_records(out, columns=PROOF_COLUMNS)

    def clear_placement_proof(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Remove the proof of the placement of SEM csv `dataset_id` in care area `carearea` (None: the csv's only
        one): its image features are refused from then on. Returns whether one was kept. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM placement_proof WHERE dataset_id = ? AND carearea = ?",
                            (int(dataset_id), ca)).rowcount
        return bool(n)

    # D-50 part C (W8-data-pos-features, E-491): the ROI set per care area (one for every csv of the project) and the
    # image features at the positions per csv and care area (semlab.data.posfeat). A table stands on the accepted
    # proof of its care area's placement (D-51), the placement and the site offsets of its sites, the refined set it
    # read (its digest), the ROI set (its digest) and each image file read (path, size, mtime_ns per site and
    # channel): a change of any makes it stale, which every read says, and a stale table is never offered as features.
    # Putting the same state back makes it hold again. Loads carry a table that holds as csv features of the group of
    # their positions (the rider rule of IMG_DX / IMG_DY, `features.is_rider`).

    def _roi_carearea(self, carearea: Optional[str], d: Optional[Mapping] = None) -> str:
        """The care area of an ROI set: `carearea` spelled once (D-29); None: the set's own, else the project's only
        one. DataError when the set names another care area."""
        own = str(d.get("carearea", "") or "").strip() if d is not None else ""
        if carearea is None:
            ca = self._pick_carearea(own, [], "") if own else self._project_carearea(None)
        else:
            ca = self._pick_carearea(carearea, [], "")
        if own and normalize_carearea(own) != ca:
            raise DataError("The ROI set is that of care area %s, not of %s." % (own, ca or "(none)"))
        return ca

    def set_roi_set(self, carearea: Optional[str], roiset, made_by: str = "") -> RoiSetRecord:
        """Keep `roiset` (builder-ml's RoiSet, or its `to_dict()`) as the ROI set of care area `carearea` (None: the
        set's own care area), for every csv of the project, replacing the one kept. Kept as given, so
        `RoiSet.from_dict(ws.roi_set(ca))` is the set and the record's `digest` its `RoiSet.digest()`. A feature table
        made with another set goes stale (not removed); the same set put back makes it hold again. DataError: a set
        that cannot be kept (posfeat.roiset_request), a set of another care area. [any thread]"""
        d = roiset_request(roiset)
        ca = self._roi_carearea(carearea, d)
        dg = roiset_digest(d)
        at = _now()
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO roi_set(carearea, roiset_json, digest, made_by, set_at) VALUES "
                        "(?, ?, ?, ?, ?)", (ca, json.dumps(d), dg, str(made_by or ""), at))
        return RoiSetRecord(ca, d, dg, at, str(made_by or ""))

    def roi_set_record(self, carearea: Optional[str] = None) -> Optional[RoiSetRecord]:
        """The ROI set kept for care area `carearea` (None: the project's only one) with its digest, time and who, or
        None. [any thread]"""
        ca = self._roi_carearea(carearea)
        row = self._one("SELECT roiset_json, digest, set_at, made_by FROM roi_set WHERE carearea = ?", (ca,))
        if row is None:
            return None
        return RoiSetRecord(ca, json.loads(row[0]), str(row[1]), str(row[2]), str(row[3]))

    def roi_set(self, carearea: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """The ROI set of care area `carearea` (None: the project's only one) as its dict (`RoiSet.from_dict` reads
        it), or None when none is kept. [any thread]"""
        rec = self.roi_set_record(carearea)
        return None if rec is None else rec.roiset

    def roi_sets(self) -> pd.DataFrame:
        """Every kept ROI set: columns carearea, digest, n_rois, rois (the names, ', '), reference, n_pairs, patch_nm
        ((w, h) nm), set_at, made_by, n_tables (feature tables made with it), n_other_tables (tables of the care area
        made with another set: stale). [any thread]"""
        out = []
        for ca, rj, dg, at, mb in self._query("SELECT carearea, roiset_json, digest, set_at, made_by FROM roi_set "
                                              "ORDER BY carearea"):
            d = json.loads(rj)
            same = self._one("SELECT COUNT(*) FROM position_feature WHERE carearea = ? AND roiset_digest = ?",
                             (ca, dg))[0]
            other = self._one("SELECT COUNT(*) FROM position_feature WHERE carearea = ? AND roiset_digest != ?",
                              (ca, dg))[0]
            out.append((str(ca), str(dg), len(d.get("rois", [])), ", ".join(str(r["name"]) for r in d.get("rois", [])),
                        str(d.get("reference", "") or ""), len(d.get("pairs", []) or []),
                        tuple(d.get("patch_nm", []) or ()), str(at), str(mb), int(same), int(other)))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in ROI_SET_COLUMNS})
        return pd.DataFrame.from_records(out, columns=ROI_SET_COLUMNS)

    def clear_roi_set(self, carearea: Optional[str] = None) -> bool:
        """Remove the ROI set of care area `carearea` (None: the project's only one): every feature table made with it
        goes stale (kept; the same set put back makes them hold). Returns whether one was kept. [any thread]"""
        ca = self._roi_carearea(carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM roi_set WHERE carearea = ?", (ca,)).rowcount
        return bool(n)

    _PF_META = ("dataset_id, carearea, columns_json, n, k, sites_json, signature_json, roiset_digest, channels_json, "
                "norm, refined_digest, unit_nm, placement_json, site_offsets_json, files_json, proof_at, made_by, "
                "set_at, version, digest, fingerprint_json, fingerprint_digest, skipped_json")

    def _pf_of(self, row, channels: Optional[Sequence[str]] = None, norm: Optional[str] = None
               ) -> StoredPositionFeatures:
        """A StoredPositionFeatures from a row of _PF_META (no table), with its staleness decided now; `channels`,
        `norm`: what the reader wants (another list or norm: stale, said)."""
        (did, ca, cj, n, k, sj, sgj, rdg, chj, nm, refd, unit, pj, oj, fj, pat, mb, at, ver, dg, fpj, fpd, skj) = row
        pdct = json.loads(pj)
        then = [pdct["scale_x"], pdct["scale_y"], pdct["rotation"], pdct["flip"], pdct["offset_x"], pdct["offset_y"]]
        offs = {int(s): (float(v[0]), float(v[1])) for s, v in json.loads(oj).items()}
        t = StoredPositionFeatures(int(did), str(ca), [str(c) for c in json.loads(cj)],
                                   tuple(int(s) for s in json.loads(sj)), int(n), json.loads(sgj), str(rdg),
                                   [str(c) for c in json.loads(chj)], str(nm), str(refd),
                                   None if unit is None else float(unit), Placement.from_dict(pdct), offs, str(pat),
                                   str(mb), str(at), str(ver), str(dg), files=json.loads(fj))
        t.fingerprint = from_text(str(fpj or ""))
        t.fingerprint_digest = str(fpd or "")
        t.skipped = {int(s): str(w) for s, w in json.loads(skj or "{}").items()}
        area = t.carearea or "(none)"
        why = []
        if t.version != POSFEAT_STORE_VERSION:
            why.append("they were kept in another form (version %s, now %s)" % (t.version, POSFEAT_STORE_VERSION))
        now = self._one("SELECT scale_x, scale_y, rotation, flip, offset_x, offset_y, unit_nm FROM placement WHERE "
                        "dataset_id = ? AND carearea = ?", (t.dataset_id, t.carearea))
        if now is None:
            why.append("the placement was cleared after they were made")
        else:
            moved = changed_fields(self._placement_fields(then), self._placement_fields(now))
            if moved:
                why.append("the placement's %s changed after they were made" % ", ".join(moved))
            if now[6] is not None and t.unit_nm is not None and float(now[6]) != t.unit_nm:
                why.append("the placement's csv unit is %g nm now, %g nm when they were made" % (float(now[6]),
                                                                                              t.unit_nm))
        offs_now = {int(s): (float(x), float(y)) for s, x, y in self._query(
            "SELECT site, offset_x, offset_y FROM placement_site WHERE dataset_id = ? AND carearea = ?",
            (t.dataset_id, t.carearea))}
        diff = [s for s in t.sites if offs_now.get(s, (0.0, 0.0)) != offs.get(s, (0.0, 0.0))]
        if diff:
            why.append("the own offset of site%s %s was set, changed or cleared after they were made" % (
                "s" if len(diff) > 1 else "", ", ".join(str(s) for s in diff[:6]) + (" ..." if len(diff) > 6 else "")))
        roi = self._one("SELECT digest FROM roi_set WHERE carearea = ?", (t.carearea,))
        if roi is None:
            why.append("the ROI set of care area %s was cleared" % area)
        elif str(roi[0]) != t.roiset_digest:
            why.append("the ROI set of care area %s changed after they were made" % area)
        if t.refined and self._one("SELECT 1 FROM refine_set WHERE dataset_id = ? AND carearea = ? AND digest = ?",
                                   (t.dataset_id, t.carearea, t.refined)) is None:
            why.append(self._point_changed(t.dataset_id, t.carearea, t.refined) or
                       "the refined points they were read at were stored again or cleared")
        if t.refined:                                         # D-57: the point of the kind lines they were read at
            for r in self._query("SELECT point, lines_json, set_at FROM refine_set WHERE dataset_id = ? AND carearea = ? AND "
                                 "structure = 'lines'", (t.dataset_id, t.carearea)):
                raw = json.loads(r[1] or "{}")
                base = str(raw.get("base_digest", ""))
                t.refined_point = next((q for q in POINTS if point_digest(base, q) == t.refined), t.refined_point)
                if t.refined_point and raw.get("rois") is not None and point_digest(base, t.refined_point) == t.refined:
                    w = roi_changed_words(t.carearea, str(r[2]), raw["rois"], self.rois(t.dataset_id, t.carearea))
                    if w:                                 # W10-data-rois: the points it reads were found with other ROIs
                        why.append(w.replace("after the points were found", "after the points they read were found"))
        imgs = self._site_image_rows(t.dataset_id, list(t.sites))
        touched = []
        for s in t.sites:                                     # a loop over the sites read
            old = t.files.get(str(s), {})
            for ch in t.channels:                             # a loop over the channels read
                stamps = self._stamps(self._channel_paths(imgs.get(s, []), ch, s))
                was = old.get(ch, [])
                if stamps == was:
                    continue
                w = {q: (sz, mt) for q, sz, mt in was}
                i = {q: (sz, mt) for q, sz, mt in stamps}
                here = ["%s %s" % (os.path.basename(q), "new" if q not in w else ("gone" if sz < 0 else "changed"))
                        for q, (sz, mt) in sorted(i.items()) if w.get(q) != (sz, mt)]
                here += ["%s gone" % os.path.basename(q) for q in sorted(w) if q not in i]
                touched += here or ["site %d's %s files" % (s, ch)]
        if touched:
            why.append("the images they read changed: %s" % (", ".join(touched[:4]) +
                                                               (" ..." if len(touched) > 4 else "")))
        if channels is not None and [str(c) for c in channels] != t.channels:
            why.append("they were made on the channels %s, not %s" % (", ".join(t.channels),
                                                                     ", ".join(str(c) for c in channels)))
        if norm is not None and str(norm) != t.norm:
            why.append("they were made with the norm %s, not %s" % (t.norm, norm))
        st = self._proof_status(t.dataset_id, t.carearea)
        if not st.accepted:
            why.append("the placement score is not accepted now (D-51: %s)" % (
                st.stale or "none is kept for care area %s" % area))
        gate_now = self._skipped_now(t.dataset_id, t.carearea)             # W11: the per-site gate it was made under
        if set(gate_now) != set(t.skipped):
            more = sorted(set(gate_now) - set(t.skipped))
            less = sorted(set(t.skipped) - set(gate_now))
            why.append("the per-site gate changed after they were made (%s)" % "; ".join(
                (["site%s %s skipped now" % ("s" if len(more) > 1 else "", ", ".join(str(s) for s in more))] if more else []) +
                (["site%s %s no longer skipped" % ("s" if len(less) > 1 else "", ", ".join(str(s) for s in less))]
                 if less else [])))
        t.stale = "; ".join(why)
        t.words = pf_stale_words(t.carearea, t.set_at, t.stale) if t.stale else held_words(t)
        return t

    def _pf_table(self, t: StoredPositionFeatures) -> pd.DataFrame:
        """The stored arrays of `t` as its table (SRCROW, SITE, columns), floats to the last bit."""
        row = self._one("SELECT " + ", ".join(PF_BLOBS) + " FROM position_feature WHERE dataset_id = ? AND "
                        "carearea = ?", (t.dataset_id, t.carearea))
        src, site, vals = pf_unpack(t.n_rows, len(t.columns), row)
        out = pd.DataFrame(vals, columns=list(t.columns))
        out.insert(0, SITE, site)
        out.insert(0, SRCROW, src)
        return out

    def _posfeat_used(self, dataset_id: int, values: bool = False) -> Tuple[str, List[StoredPositionFeatures]]:
        """(the signature of the csv's position-feature state, its tables with their staleness): '' and [] for a csv
        without a stored table. The signature changes with a table stored, cleared or going stale or holding again.
        `values`: the tables that hold read with their arrays."""
        rows = self._query("SELECT " + self._PF_META + " FROM position_feature WHERE dataset_id = ? ORDER BY carearea",
                           (int(dataset_id),))
        if not rows:
            return "", []
        tabs = [self._pf_of(r) for r in rows]
        state = [[t.carearea, t.digest, t.stale != ""] for t in tabs]
        if values:
            for t in tabs:
                if not t.stale:
                    t.table = self._pf_table(t)
        return hashlib.sha1(json.dumps(state).encode("utf-8")).hexdigest()[:12], tabs

    def _image_state(self, dataset_id: int, read: bool = False
                     ) -> Tuple[str, List[RefinedPoints], List[StoredPositionFeatures]]:
        """(the signature of what the workspace adds to the csv's table, the refined sets, the position-feature
        tables): the refined points' signature alone when no feature table is stored (a csv's key as before
        W8-data-pos-features), '' when neither is. `read`: the arrays read (the used sets', the tables that hold)."""
        rsig, sets = self._refined_used(int(dataset_id), points=read)
        psig, tabs = self._posfeat_used(int(dataset_id), values=read)
        if not psig:
            return rsig, sets, tabs
        return hashlib.sha1(("%s|%s" % (rsig, psig)).encode("utf-8")).hexdigest()[:12], sets, tabs

    @staticmethod
    def _with_position_features(table: SemTable, tabs: Sequence[StoredPositionFeatures]) -> SemTable:
        """D-50 part C: `table` with the image features at the positions of the tables that hold (after its own
        features and the moves), each value at the row of its SRCROW in the table's care area, NaN elsewhere (a
        position not read, of another site or care area). A table that does not hold gives nothing and its words in
        the warnings; a csv holding a column of such a name keeps its own (said)."""
        df = table.df
        for t in tabs:
            if t.stale:
                table.warnings.append(refused_words(t.carearea, t.stale))
            elif t.skipped:                                   # W11: dies the per-site gate left out (no rows, so no values)
                table.warnings.append(skipped_words(t.carearea, len(t.sites), t.skipped))
        good =[t for t in tabs if not t.stale and t.table is not None]
        if not good:
            return table
        cols = []
        for t in good:
            cols += [c for c in t.columns if c not in cols]
        own = [c for c in cols if c in df.columns]
        if own:
            table.warnings.append("The csv has a column %s of its own: the image features at the positions of that "
                                  "name are not offered." % ", ".join(own[:5] + (["..."] if len(own) > 5 else [])))
            cols = [c for c in cols if c not in own]
        if not cols:
            return table
        n = len(df)
        at = {c: j for j, c in enumerate(cols)}
        vals = np.full((n, len(cols)), np.nan)
        src = pd.to_numeric(df[SRCROW], errors="coerce").fillna(-1).to_numpy(dtype=np.int64) if n else \
            np.zeros(0, dtype=np.int64)
        order = np.argsort(src, kind="mergesort")
        keys = src[order]
        cas = df[CAREAREA].astype(str).to_numpy() if CAREAREA in df.columns else np.full(n, "", dtype=object)
        for t in good:                                        # a loop over the care areas' tables
            want = t.table[SRCROW].to_numpy(dtype=np.int64)
            if not len(want) or not n:
                continue
            pos = np.minimum(np.searchsorted(keys, want), n - 1)
            hit = keys[pos] == want
            rows = order[pos[hit]]
            same = cas[rows] == t.carearea
            mine = [c for c in t.columns if c in at]
            src_vals = t.table[mine].to_numpy(dtype=np.float64)[hit][same]
            vals[np.ix_(rows[same], [at[c] for c in mine])] = src_vals
        add = pd.DataFrame(vals, columns=cols, index=df.index)
        out = pd.concat([df, add], axis=1)
        out.attrs = dict(df.attrs)
        table.df = out
        table.features = list(table.features) + cols
        return table

    def set_position_features(self, dataset_id: int, carearea: Optional[str], table, signature=None, refined=None,
                              made_by: str = "") -> StoredPositionFeatures:
        """Keep the image features at the positions of SEM csv `dataset_id` in care area `carearea` (None: the csv's
        only one): `table` (PositionFeatures.table: SRCROW, SITE, features) and `signature` (PositionFeatures.signature,
        required), replacing the table kept for that csv and care area. `refined`: the refined set's digest the
        features were read at (RefinedPoints.digest; True: the set IMG_DX / IMG_DY read; a channel's name: that
        channel's set), None for the placed points. `made_by`: the caller's words ('semlab.ml.posfeat 1').
        Refused (D-51): no accepted placement score of the care area (DataError with placement_accepted's words).
        Also DataError: no table or signature of the shapes (posfeat.features_request), a row that is not a row of
        its SITE in the care area (site_positions' SRCROW), a column the csv has of its own, a matrix other than the
        stored placement's, a unit other than the stored one, a refined set not stored or stale; WorkspaceError: no
        ROI set kept for the care area, or one other than the signature's (its roiset_digest). Kept with it: the
        signature, the placement, the site offsets of its sites, the image files read (path, size, mtime_ns per site
        and channel of the signature; sumExternal: its four Topography files), the proof's time, the time,
        POSFEAT_STORE_VERSION and a digest of the arrays. Returns the table as `position_features` reads it.
        [thread]"""
        req = features_request(table, signature)
        ca = self._csv_carearea(dataset_id, carearea)
        st = self._proof_status(int(dataset_id), ca)
        if not st.accepted:
            raise DataError("Image features at the positions are kept only from an accepted placement (D-51): %s"
                            % st.words)
        pl = self.placement(dataset_id, ca)
        if req.matrix is not None:
            a = pl.matrix()
            if not np.allclose(req.matrix, a, rtol=1e-9, atol=1e-12 * float(np.abs(a).max())):
                raise DataError("The features were read on another placement (matrix %s) than the one stored for care "
                                "area %s (%s): compute them on the stored placement." % (
                                    np.round(req.matrix, 6).tolist(), ca or "(none)", np.round(a, 6).tolist()))
        unit = req.unit_nm if req.unit_nm is not None else pl.unit_nm
        if req.unit_nm is not None and pl.unit_nm is not None and abs(req.unit_nm - pl.unit_nm) > 1e-9 * pl.unit_nm:
            raise DataError("The features were read with %g nm per csv unit, the placement of care area %s is in %g "
                            "nm per unit." % (req.unit_nm, ca or "(none)", pl.unit_nm))
        roi = self._one("SELECT digest, roiset_json FROM roi_set WHERE carearea = ?", (ca,))
        if roi is None:
            raise WorkspaceError("No ROI set is kept for care area %s: keep it (set_roi_set) before its features."
                                 % (ca or "(none)"))
        skipped = self._skipped_for_store(int(dataset_id), ca)      # W11: the per-site gate (D-58): no rows for a skipped site
        if skipped:
            keep = ~np.isin(req.site, np.array(sorted(skipped), dtype=np.int64))
            if not keep.any():
                raise DataError("Every site of the table is skipped by the per-site gate of care area %s (%s): there is "
                                "nothing to keep." % (ca or "(none)", "; ".join("site %d: %s" % (s, w) for s, w in
                                                                              sorted(skipped.items())[:4])))
            if not keep.all():
                req.srcrow, req.site = req.srcrow[keep], req.site[keep]
                req.values = np.ascontiguousarray(req.values[keep])
        if str(roi[0]) != req.roiset_digest:
            raise WorkspaceError("The features were made with another ROI set (%s) than the one kept for care area %s "
                                 "(%s): keep that set or compute them again." % (req.roiset_digest, ca or "(none)",
                                                                                 roi[0]))
        row = self._one("SELECT features_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        feats = set(_loads_list(row[0]) if row is not None and row[0] else [])
        clash = [c for c in req.columns if c in feats]
        if clash:
            raise DataError("The csv has a column %s of its own: rename the ROIs or channels." % ", ".join(clash[:5]))
        refd = ""
        rp = None
        if refined is not None and refined is not False:
            sets = self._refine_sets(int(dataset_id), carearea=ca)
            if refined is True:
                rp = next((r for r in sets if r.used), None)
            else:
                rp = next((r for r in sets if r.digest == str(refined)), None) or \
                    next((r for r in sets if r.channel == str(refined)), None)
            if rp is None:
                raise DataError("No refined points %sare stored in care area %s." % (
                    "" if refined is True else "%s " % refined, ca or "(none)"))
            if rp.stale or rp.stale_sites():
                raise DataError("The refined points of channel %s are stale (%s): refine again before the features "
                                "are kept." % (rp.channel, rp.stale or "; ".join(rp.stale_sites().values())))
            refd = rp.digest
        book = self._site_book(int(dataset_id), ca)
        b_src = book.df[SRCROW].to_numpy(dtype=np.int64)
        b_site = book.df[SITE].to_numpy(dtype=np.int64)
        order = np.argsort(b_src, kind="mergesort")
        keys = b_src[order]
        if len(keys):
            pos = np.minimum(np.searchsorted(keys, req.srcrow), len(keys) - 1)
            ok = keys[pos] == req.srcrow
            ok[ok] = b_site[order[pos[ok]]] == req.site[ok]
        else:
            ok = np.zeros(len(req.srcrow), dtype=bool)
        if not ok.all():
            i = int(np.flatnonzero(~ok)[0])
            raise DataError("%d of the table's %d rows are not rows of their site in care area %s (first: SRCROW %d, "
                            "SITE %d): the keys are site_positions' SRCROW." % (
                                int((~ok).sum()), len(ok), ca or "(none)", int(req.srcrow[i]), int(req.site[i])))
        sites = sorted(set(int(s) for s in req.site))
        so = self.site_offsets(dataset_id, ca)
        offs = {int(s): [float(x), float(y)] for s, x, y in zip(so["site"], so["offset_x"], so["offset_y"])
                if int(s) in set(sites)}
        imgs = self._site_image_rows(int(dataset_id), sites)
        files = {str(s): {ch: self._stamps(self._channel_paths(imgs.get(s, []), ch, s)) for ch in req.channels}
                 for s in sites}
        blobs = pf_pack(req)
        dg = table_digest(req.columns, blobs)
        fp = self._fingerprint_for(int(dataset_id), ca, Placement(pl.scale_x, pl.scale_y, pl.rotation, pl.flip,
                                                                  pl.offset_x, pl.offset_y, unit_nm=unit), rp,
                                   req.channels, req.norm, str(req.signature.get("reference", "") or ""),
                                   bool(req.signature.get("refined_only", False)), json.loads(roi[1]), sites=sites)
        pj = json.dumps({"scale_x": pl.scale_x, "scale_y": pl.scale_y, "rotation": pl.rotation, "flip": pl.flip,
                         "offset_x": pl.offset_x, "offset_y": pl.offset_y, "set_by": pl.set_by, "set_at": pl.set_at,
                         "unit_nm": unit})
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO position_feature(dataset_id, carearea, columns_json, n, k, sites_json, "
                        "signature_json, roiset_digest, channels_json, norm, refined_digest, unit_nm, placement_json, "
                        "site_offsets_json, files_json, proof_at, made_by, set_at, version, digest, " +
                        ", ".join(PF_BLOBS) + ", fingerprint_json, fingerprint_digest, skipped_json) VALUES (" +
                        ", ".join("?" * 26) + ")",
                        (int(dataset_id), ca, json.dumps(req.columns), int(len(req.srcrow)), len(req.columns),
                         json.dumps(sites), json.dumps(req.signature), req.roiset_digest, json.dumps(req.channels),
                         req.norm, refd, unit, pj, json.dumps({str(k): v for k, v in sorted(offs.items())}),
                         json.dumps(files), str(st.proof.accepted_at if st.proof is not None else ""),
                         str(made_by or ""), _now(), POSFEAT_STORE_VERSION, dg) +
                        tuple(sqlite3.Binary(blobs[b]) for b in PF_BLOBS) +
                        (canonical(fp), fingerprint_digest(fp),
                         json.dumps({str(s): w for s, w in sorted(skipped.items())})))
        return self.position_features(dataset_id, ca, include_stale=True)

    def position_features(self, dataset_id: int, carearea: Optional[str] = None,
                          channels: Optional[Sequence[str]] = None, norm: Optional[str] = None,
                          include_stale: bool = False) -> Optional[StoredPositionFeatures]:
        """The image features at the positions kept for SEM csv `dataset_id` and care area `carearea` (None: the csv's
        only one), or None when none is kept. A table that does not hold reads as none: `table` None, `stale` and
        `words` say why (the reasons of set_position_features; also the channel list or norm when `channels` /
        `norm` are given and differ), its truth value False; `include_stale` reads its table anyway (to show what
        was kept). Floats come back to the last bit. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        row = self._one("SELECT " + self._PF_META + " FROM position_feature WHERE dataset_id = ? AND carearea = ?",
                        (int(dataset_id), ca))
        if row is None:
            return None
        t = self._pf_of(row, channels=channels, norm=norm)
        if include_stale or not t.stale:
            t.table = self._pf_table(t)
        return t

    def position_feature_sets(self, dataset_id: Optional[int] = None) -> pd.DataFrame:
        """Every kept feature table (of csv `dataset_id`, or of all): columns dataset_id, carearea, n_rows, n_sites,
        n_features, channels (', '), norm, roiset_digest, refined ('' or the refined set's digest), unit_nm, made_by,
        set_at, version, stale ('' or why it does not hold), used (the loads offer it: it holds), fingerprint (the digest
        it was made under, '' for a table kept before fingerprints existed), n_skipped (sites the per-site gate left out).
        [thread]"""
        sql, params = "SELECT " + self._PF_META + " FROM position_feature", []
        if dataset_id is not None:
            sql += " WHERE dataset_id = ?"
            params.append(int(dataset_id))
        out = []
        for row in self._query(sql + " ORDER BY dataset_id, carearea", params):     # a loop over the tables
            t = self._pf_of(row)
            out.append((t.dataset_id, t.carearea, t.n_rows, len(t.sites), len(t.columns), ", ".join(t.channels),
                        t.norm, t.roiset_digest, t.refined, t.unit_nm, t.made_by, t.set_at, t.version, t.stale,
                        not t.stale, t.fingerprint_digest, len(t.skipped)))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in POSITION_SET_COLUMNS})
        return pd.DataFrame.from_records(out, columns=POSITION_SET_COLUMNS)

    def clear_position_features(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Remove the image features at the positions of SEM csv `dataset_id` and care area `carearea` (None: the
        csv's only one). Returns whether a table was kept. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM position_feature WHERE dataset_id = ? AND carearea = ?",
                            (int(dataset_id), ca)).rowcount
        return bool(n)

    # D-57 (W10-data-two-points, E-541; the owner's second round, point 4): the direction of a csv's axes against its
    # image, ONE fact per csv and care area, decided once and used for every site (semlab.data.direction).

    def set_direction(self, dataset_id: int, carearea: Optional[str], direction, made_by: str = "") -> DirectionRecord:
        """Keep the direction of SEM csv `dataset_id` in care area `carearea` (None: the csv's only one), replacing the
        one kept: builder-ml's `Direction` or a mapping of its names (sign_y, sign_x, decided_y, decided_x, by, scores,
        check, words; semlab.data.direction says the exact shape). `by`: 'spacings', 'score', 'user' or 'cannot tell'
        (builder-ml's 'given' is kept as 'user', its '' as 'cannot tell'). DataError: a sign other than +1 / -1, another
        `by`. Returns it as `direction` reads it. [thread]"""
        d = direction_request(direction)
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO lines_direction(dataset_id, carearea, sign_y, sign_x, decided_y, "
                        "decided_x, decided_by, scores_json, check_feature, words, made_by, set_at) VALUES "
                        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(dataset_id), ca, d["sign_y"], d["sign_x"], int(d["decided_y"]), int(d["decided_x"]),
                         d["by"], json.dumps(d["scores"]), d["check"], d["words"], str(made_by or ""), _now()))
        return self.direction(dataset_id, ca)

    def direction(self, dataset_id: int, carearea: Optional[str] = None) -> Optional[DirectionRecord]:
        """The direction kept for SEM csv `dataset_id` and care area `carearea` (None: the csv's only one) as a
        `DirectionRecord` (sign_y, sign_x, decided_y, decided_x, `decided`, `by`, `scores` {(sign_y, sign_x): (|r|,
        chance)}, check, words, set_at, made_by; `signs()` the pair to hand a job, None for an axis not decided), or
        None when none is kept. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        r = self._one("SELECT sign_y, sign_x, decided_y, decided_x, decided_by, scores_json, check_feature, words, "
                      "set_at, made_by FROM lines_direction WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
        if r is None:
            return None
        return DirectionRecord(int(dataset_id), ca, float(r[0]), float(r[1]), bool(r[2]), bool(r[3]), str(r[4]),
                               scores_of(r[5]), str(r[6]), str(r[7]), str(r[8]), str(r[9]))

    def clear_direction(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Remove the direction kept for SEM csv `dataset_id` and care area `carearea` (None: the csv's only one).
        Returns whether one was kept. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM lines_direction WHERE dataset_id = ? AND carearea = ?",
                            (int(dataset_id), ca)).rowcount
        return bool(n)

    # D-57 (W10-data-rois, E-544; the owner's third round: "keep them; other csv can share this ROI too"): the two placing
    # ROIs of a csv (x projection, y projection), per csv and care area (semlab.data.rois).

    _ROI_COLS = "dataset_id, carearea, roi_x, roi_y, image_w, image_h, taken_from, made_by, set_at, say_json"

    @staticmethod
    def _roi_row(r) -> RoiRecord:
        say = say_from(str(r[9] or ""))
        rec = RoiRecord(int(r[0]), str(r[1]), roi_from(r[2]), roi_from(r[3]), (int(r[4]), int(r[5])), str(r[8]),
                        str(r[7]), str(r[6]), "", **say)
        rec.words = roi_held_words(rec)
        return rec

    def _roi_records(self, dataset_id: int) -> List[RoiRecord]:
        return [self._roi_row(r) for r in self._query("SELECT " + self._ROI_COLS + " FROM lines_roi WHERE dataset_id = ?",
                                                      (int(dataset_id),))]

    def _csv_name(self, dataset_id: int) -> str:
        r = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        return "" if r is None else str(r[0])

    def _csv_image_size(self, dataset_id: int) -> Optional[Tuple[int, int]]:
        """(width, height) of the first readable image of the csv's folders, or None."""
        files = self._site_files(None, dataset_id=int(dataset_id))
        if not len(files):
            return None
        try:
            return self._image_size(files, 0)
        except WorkspaceError:
            return None

    def _roi_size(self, dataset_id: int, image_size) -> Tuple[int, int]:
        if image_size is not None:
            return size_of(image_size)
        got = self._csv_image_size(dataset_id)
        if got is None:
            raise WorkspaceError("The csv has no readable image in its folders: pass image_size= (width, height).")
        return got

    def _put_rois(self, con, dataset_id: int, ca: str, roi_x, roi_y, size: Tuple[int, int], made_by: str,
                  taken_from: str, say: Optional[Dict[str, Any]] = None) -> None:
        """Write the ROIs of a csv and care area. `say` None: the user's say kept with them stays when these are the
        same ROIs on the same image size, and is dropped when a ROI or the size changes (W15-data-store-say); a say
        given is written as it is."""
        if say is None:
            old = con.execute("SELECT roi_x, roi_y, image_w, image_h, say_json FROM lines_roi WHERE dataset_id = ? AND "
                              "carearea = ?", (int(dataset_id), ca)).fetchone()
            same = old is not None and (old[0], old[1], int(old[2]), int(old[3])) == (
                roi_json(roi_x), roi_json(roi_y), int(size[0]), int(size[1]))
            text = str(old[4] or "") if same else ""
        else:
            text = say_json(say)
        con.execute("INSERT OR REPLACE INTO lines_roi(dataset_id, carearea, roi_x, roi_y, image_w, image_h, taken_from, "
                    "made_by, set_at, say_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (int(dataset_id), ca, roi_json(roi_x), roi_json(roi_y), size[0], size[1], taken_from,
                     str(made_by or ""), _now(), text))

    def set_say(self, dataset_id: int, carearea: Optional[str] = None, leave_out_y: Sequence[float] = (),
                shift_y: int = 0, leave_out_x: Sequence[float] = (), shift_x: int = 0,
                start_y: Optional[float] = None, start_row_y: int = 0, count_y: Optional[int] = None,
                start_x: Optional[float] = None, start_row_x: int = 0, count_x: Optional[int] = None) -> RoiRecord:
        """W15-data-store-say (E-664): keep the user's say on the found lines and gaps with the placing ROIs of SEM csv
        `dataset_id` and care area `carearea` (None: the csv's only one), replacing the say kept: `leave_out_y`,
        `leave_out_x` (places of found lines / gaps to leave out: floats, pixels from the middle of the program's own
        comb, as `LinesJob`), `shift_y`, `shift_x` (whole lines / gaps, within +-40) and, W15-data-store-comb (the comb set
        by hand, as `LinesJob`): per axis `start_y` / `start_x` (a place in pixels, or None), `start_row_y` / `start_row_x`
        (whole number >= 0, default 0) and `count_y` / `count_x` (whole number >= 1, or None). The numbers come back exactly (floats to
        the last bit, in the order given). Nothing given = no say (same as `clear_say`). The ROIs themselves and their
        time are not touched; a stored say is dropped by `set_rois` / `copy_rois` / `take_rois` when they change a ROI
        or the image size they were drawn on, by `set_placing_choice` when it changes the feature or the lone-row
        choice, and by `clear_say` (call it when the polarity changes). WorkspaceError: no ROIs kept for the csv
        and care area yet (`set_rois` with None, None keeps "the whole image"); DataError: not numbers within the
        limits. Refined points read with other ROIs go stale as before; a say alone marks none. Returns the record as
        `rois` reads it. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        say = say_of(leave_out_y, shift_y, leave_out_x, shift_x, start_y, start_row_y, count_y, start_x, start_row_x, count_x)
        with self._write() as con:
            n = con.execute("UPDATE lines_roi SET say_json = ? WHERE dataset_id = ? AND carearea = ?",
                            (say_json(say), int(dataset_id), ca)).rowcount
        if not n:
            raise WorkspaceError("The csv keeps no placing ROIs in care area %s: keep them (set_rois; None, None is the "
                                 "whole image) before the say on their lines." % (ca or "(none)"))
        return self.rois(dataset_id, ca)

    def clear_say(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Drop the user's say kept with the placing ROIs of csv `dataset_id` and care area `carearea` (the ROIs stay).
        Returns whether a say was kept. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("UPDATE lines_roi SET say_json = '' WHERE dataset_id = ? AND carearea = ? AND say_json != ''",
                            (int(dataset_id), ca)).rowcount
        return bool(n)

    def placing_choice(self, dataset_id: int, carearea: Optional[str] = None) -> PlacingChoice:
        """W15-data-store-say: what the user chose for the positions the placing reads of csv `dataset_id` in care area
        `carearea` (None: the only one): `by_feature` ('' none chosen: take `structure_features(...).attrs["chosen"]`, or
        `group=STRUCTURE_GROUP` when that is '') and `leave_out_lone` (default True: the owner's "leave out rows and
        columns of one point" is on), `kept` (False: nothing stored, the defaults), `set_at`. The feature name is not
        checked against the csv here (a re-read csv may no longer have it: check against `structure_features`). [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        r = self._one("SELECT by_feature, leave_out_lone, set_at FROM placing_choice WHERE dataset_id = ? AND carearea = ?",
                      (int(dataset_id), ca))
        if r is None:
            return PlacingChoice(int(dataset_id), ca, "", True, False, "")
        return PlacingChoice(int(dataset_id), ca, str(r[0]), bool(r[1]), True, str(r[2]))

    def set_placing_choice(self, dataset_id: int, carearea: Optional[str] = None, by_feature: Optional[str] = None,
                           leave_out_lone: Optional[bool] = None) -> PlacingChoice:
        """Keep the feature the placing reads the positions of (`by_feature`; '' clears the choice) and whether rows and
        columns of one position are left out (`leave_out_lone`); None leaves that one as it is. A choice that changes
        either one drops the say kept with the csv's ROIs in this care area (the lines asked for are other ones then:
        `clear_say`'s effect). Returns the choice. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        now = self.placing_choice(dataset_id, ca)
        feat = now.by_feature if by_feature is None else str(by_feature)
        lone = now.leave_out_lone if leave_out_lone is None else bool(leave_out_lone)
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO placing_choice(dataset_id, carearea, by_feature, leave_out_lone, set_at) "
                        "VALUES (?, ?, ?, ?, ?)", (int(dataset_id), ca, feat, 1 if lone else 0, _now()))
            if (feat, lone) != (now.by_feature, now.leave_out_lone):
                con.execute("UPDATE lines_roi SET say_json = '' WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca))
        return self.placing_choice(dataset_id, ca)

    def clear_placing_choice(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Forget the stored placing choice (the defaults apply again; the say is not touched). Returns whether one was
        kept. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM placing_choice WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca)).rowcount
        return bool(n)

    def set_rois(self, dataset_id: int, carearea: Optional[str], roi_x, roi_y, image_size=None,
                 made_by: str = "") -> RoiRecord:
        """Keep the two placing ROIs of SEM csv `dataset_id` in care area `carearea` (None: the csv's only one), replacing
        the ones kept. `roi_x`, `roi_y`: (left, top, right, bottom) in image pixels, None for no ROI of that projection
        (the whole image); `image_size` (width, height): the size of the image they were drawn on (default: the first
        readable image of the csv's folders). DataError: a ROI that is not four whole numbers, has no area or reaches
        outside the image. Refined points of the kind lines that were read with other ROIs go stale (their words say
        so). Returns the record as `rois` reads it. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        size = self._roi_size(dataset_id, image_size)
        rx, ry = roi_of(roi_x, size, "x projection"), roi_of(roi_y, size, "y projection")
        with self._write() as con:
            self._put_rois(con, dataset_id, ca, rx, ry, size, made_by, "")
        return self.rois(dataset_id, ca)

    def rois(self, dataset_id: int, carearea: Optional[str] = None) -> Optional[RoiRecord]:
        """The ROIs kept for SEM csv `dataset_id` and care area `carearea` (None: the csv's only one) as a `RoiRecord`
        (roi_x, roi_y, image_size, set_at, made_by, taken_from, words), or None when none are kept. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        r = self._one("SELECT " + self._ROI_COLS + " FROM lines_roi WHERE dataset_id = ? AND carearea = ?",
                      (int(dataset_id), ca))
        return None if r is None else self._roi_row(r)

    def clear_rois(self, dataset_id: int, carearea: Optional[str] = None) -> bool:
        """Remove the ROIs kept for SEM csv `dataset_id` and care area `carearea` (None: the csv's only one); refined
        points of the kind lines read with them go stale. Returns whether ROIs were kept. [any thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        with self._write() as con:
            n = con.execute("DELETE FROM lines_roi WHERE dataset_id = ? AND carearea = ?", (int(dataset_id), ca)).rowcount
        return bool(n)

    def _csv_by_name(self, ref) -> int:
        if isinstance(ref, (int, np.integer)) and not isinstance(ref, bool):
            self._need("sem_dataset", int(ref), "SEM dataset")
            return int(ref)
        found = [int(r[0]) for r in self._query("SELECT id FROM sem_dataset WHERE name = ? OR (label != '' AND label = ?) "
                                                "ORDER BY id", (str(ref), str(ref)))]
        if not found:
            raise WorkspaceError("There is no SEM csv named %r." % (ref,))
        if len(found) > 1:
            raise WorkspaceError("%d SEM csv are named %r: name one by its id." % (len(found), ref))
        return found[0]

    def copy_rois(self, dataset_id: int, carearea: Optional[str], to: Sequence, to_carearea: Optional[str] = None,
                  made_by: str = "") -> List[RoiRecord]:
        """Copy the ROIs kept for csv `dataset_id` and care area `carearea` to the csv named in `to` (names, labels or
        ids; the same care area unless `to_carearea` says another), replacing the ones they keep; each copy remembers the
        csv it came from (`taken_from`). WorkspaceError (nothing is written): none kept here, an unknown or twice-named
        csv, a csv without that care area. The image size stays the one the ROIs were drawn on; a csv whose images
        have another size is told in the copy's `words`. Returns the copies in the order of `to` (the source itself is
        left out). [thread]"""
        src = self.rois(dataset_id, carearea)
        if src is None:
            raise WorkspaceError("The csv keeps no ROIs in care area %s: draw or set them first." % (
                self._csv_carearea(dataset_id, carearea) or "(none)"))
        targets = []
        for ref in list(to):                                           # a loop over the csv named
            tid = self._csv_by_name(ref)
            if tid != int(dataset_id) and tid not in [t for t, _ in targets]:
                targets.append((tid, self._csv_carearea(tid, src.carearea if to_carearea is None else to_carearea)))
        name = self._csv_name(dataset_id)
        with self._write() as con:
            for tid, ca in targets:
                self._put_rois(con, tid, ca, src.roi_x, src.roi_y, src.image_size, made_by, name)
        out = []
        for tid, ca in targets:                                        # a loop over the csv written
            rec = self.rois(tid, ca)
            own = self._csv_image_size(tid)
            if own is not None and tuple(own) != tuple(src.image_size):
                rec.words += " The images of csv %s are %d x %d, not the %d x %d the ROIs were drawn on." % (
                    self._csv_name(tid), own[0], own[1], src.image_size[0], src.image_size[1])
            out.append(rec)
        return out

    def propose_rois(self, dataset_id: int, carearea: Optional[str] = None, image_size=None) -> RoiProposal:
        """What the project offers csv `dataset_id` in care area `carearea` (None: its only one) when it keeps no ROIs: the
        ROIs of another csv of the same care area drawn on an image of the csv's own size (`image_size`, default read
        from its images), the newest, as a `RoiProposal` (`state`: 'own' it has its own, 'proposed', 'none' kept by no
        other csv, 'other size' kept only on images of another size, 'no image' its size is not known; `record`, `from_name`,
        `from_dataset_id`, `others`, `words`). Never stored: `take_rois` does. [thread]"""
        ca = self._csv_carearea(dataset_id, carearea)
        area = ca or "(none)"
        own = self.rois(dataset_id, ca)
        if own is not None:
            return RoiProposal(int(dataset_id), ca, "own", own.image_size, own, None, "", [],
                               "The csv keeps its own ROIs in care area %s; nothing is proposed. %s" % (area, own.words))
        size = size_of(image_size) if image_size is not None else self._csv_image_size(dataset_id)
        rows = self._query("SELECT " + ", ".join("r." + c.strip() for c in self._ROI_COLS.split(",")) + ", d.name FROM "
                           "lines_roi r JOIN sem_dataset d ON d.id = r.dataset_id WHERE r.carearea = ? AND r.dataset_id "
                           "!= ? ORDER BY r.set_at DESC, r.rowid DESC", (ca, int(dataset_id)))
        recs = [(self._roi_row(r), str(r[10])) for r in rows]
        if size is None:
            return RoiProposal(int(dataset_id), ca, "no image", (0, 0), None, None, "", [],
                               "The csv has no readable image: its size is not known, so no ROIs are proposed "
                               "(pass image_size=).")
        same = [(r, n) for r, n in recs if tuple(r.image_size) == tuple(size)]
        if same:
            r, n = same[0]
            return RoiProposal(int(dataset_id), ca, "proposed", size, r, r.dataset_id, n, [],
                               "Csv %s keeps ROIs in care area %s on images of the same size (%d x %d): x projection %s, "
                               "y projection %s. They are not kept for this csv until taken." % (
                                   n, area, size[0], size[1], text_of_roi(r.roi_x), text_of_roi(r.roi_y)))
        if recs:
            others = [(n, tuple(r.image_size)) for r, n in recs]
            return RoiProposal(int(dataset_id), ca, "other size", size, None, None, "", others,
                               "No ROIs are proposed: the csv's images are %d x %d, and the ROIs kept in care area %s "
                               "were drawn on images of another size (%s)." % (
                                   size[0], size[1], area, "; ".join("csv %s: %d x %d" % (n, s[0], s[1])
                                                                    for n, s in others[:4])))
        return RoiProposal(int(dataset_id), ca, "none", size, None, None, "", [],
                           "No other csv of the project keeps ROIs in care area %s." % area)

    def take_rois(self, dataset_id: int, carearea: Optional[str] = None, image_size=None,
                  made_by: str = "") -> RoiRecord:
        """Keep for csv `dataset_id` the ROIs `propose_rois` offers it (the csv named in the record's `taken_from`).
        WorkspaceError, with the proposal's words, when it offers none (the csv has its own, none exist, another size).
        [thread]"""
        prop = self.propose_rois(dataset_id, carearea, image_size)
        if not prop.proposed:
            raise WorkspaceError(prop.words)
        with self._write() as con:
            self._put_rois(con, dataset_id, prop.carearea, prop.record.roi_x, prop.record.roi_y, prop.image_size,
                           made_by, prop.from_name)
        return self.rois(dataset_id, prop.carearea)
