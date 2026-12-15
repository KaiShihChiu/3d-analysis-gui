"""semlab.data: registry, loaders, positions, alignment and the modelling table. No tkinter.

Everything of contracts.md section 1 is importable from here."""
from .errors import AlignmentError, Cancelled, DataError, SemCsvError, TemCsvError, WorkspaceError
from .schema import ColumnRoles, NameMap, detect_roles, normalize_carearea
from .semcsv import CsvSniff, SemTable, load_sem_csv, preview_names, rename_features, sniff_csv
from .features import (DiePitch, LocationGroup, PositionGrid, add_local_coords, die_aggregate,
                       expand_careareas, feature_points, features_in_carearea, label_groups, location_groups,
                       position_grid, series_table)
from .tem import (TemMapping, TemSniff, format_die_label, load_tem_csv, parse_die_label, sniff_tem_csv,
                  tem_grid_to_long, tem_long_to_grid)
from .align import (AlignmentResult, AlignmentSpec, Candidate, ResolvedAlignment, SeriesAnchor, alignment_pairs,
                    anchor_spec, chance_r2, resolve_alignments, resolve_spec, search_alignment,
                    suggest_main_feature)
from .dataset import (LEVELS, ModelTable, build_die_table, build_model_table, build_predict_table,
                      join_site_features)
from .inference import inference_output, write_inference_csv
from .rows import filter_rows
from .images import (DEFAULT_IMAGE_PATTERNS, IMAGE_EXTENSIONS, ImageName, ImagePattern, check_image_pattern,
                     fold_channel, guess_wafer_from_path, load_image_array, make_thumbnail, parse_image_name,
                     preview_image_patterns, suggest_image_pattern, to_display_image)
from .cache import clear_table_cache, load_sem_cached
from .store import ALL_SEM, ScanSummary, Workspace
from .collfacts import CollectionFacts, CollectionPlan

__all__ = [
    "DataError", "SemCsvError", "TemCsvError", "WorkspaceError", "AlignmentError", "Cancelled",
    "ColumnRoles", "detect_roles", "CsvSniff", "sniff_csv", "SemTable", "load_sem_csv",
    "NameMap", "rename_features", "preview_names",
    "expand_careareas", "LocationGroup", "location_groups", "DiePitch", "add_local_coords",
    "PositionGrid", "position_grid", "feature_points", "die_aggregate", "series_table",
    "features_in_carearea", "label_groups", "inference_output", "write_inference_csv",
    "TemMapping", "TemSniff", "parse_die_label", "sniff_tem_csv", "load_tem_csv", "tem_long_to_grid",
    "tem_grid_to_long", "format_die_label",
    "AlignmentSpec", "Candidate", "AlignmentResult", "search_alignment", "alignment_pairs",
    "ResolvedAlignment", "resolve_alignments", "chance_r2", "suggest_main_feature",
    "SeriesAnchor", "anchor_spec", "resolve_spec",
    "ModelTable", "build_model_table", "join_site_features", "LEVELS", "build_die_table", "build_predict_table",
    "filter_rows",
    "ImageName", "parse_image_name", "guess_wafer_from_path", "load_image_array", "to_display_image",
    "make_thumbnail", "ImagePattern", "DEFAULT_IMAGE_PATTERNS", "IMAGE_EXTENSIONS", "check_image_pattern",
    "suggest_image_pattern", "preview_image_patterns", "fold_channel",
    "ScanSummary", "Workspace", "ALL_SEM", "normalize_carearea", "CollectionFacts", "CollectionPlan",
    "load_sem_cached", "clear_table_cache",
]
