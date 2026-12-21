"""semlab.data: registry, loaders, positions, alignment and the modelling table. No tkinter.

Everything of contracts.md section 1 is importable from here."""
from .errors import AlignmentError, Cancelled, ConditionError, DataError, SemCsvError, TemCsvError, WorkspaceError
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
from .rows import WHERE_ATTR, filter_rows, same_where, where_json, where_of, where_words
from .images import (DEFAULT_IMAGE_PATTERNS, IMAGE_EXTENSIONS, SUM_EXTERNAL, SUM_EXTERNAL_OF, ImageFile, ImageName,
                     ImagePattern, channel_order, check_image_pattern, fold_channel, guess_wafer_from_path,
                     image_pixel_size, load_image_array, make_thumbnail, mean_of_images, parse_image_name, PixelSize,
                     preview_image_patterns, suggest_image_pattern, to_display_image)
from .placement import (Placement, ScaleCandidate, ScaleProposal, fit_two_points, image_centre, place,
                        placement_matrix, position_pitch, scale_candidates, site_centre, unplace)
from .refined import LINES_ARGS, POINTS, REFINED_VERSION, STRUCTURES, RefinedPoints, RefinedSite, refine_request
from .direction import HOWS, DirectionRecord, direction_request
from .proof import PROOF_VERSION, PlacementProof, ProofStatus, proof_request
from .schema import IMG_DX, IMG_DY, MOVE_FEATURES, image_feature_kind, is_position_feature
from .posfeat import POSFEAT_STORE_VERSION, RoiSetRecord, StoredPositionFeatures, roiset_digest
from .placement import NM_PER_UNIT, unit_nm_of
from .recipe import (FINGERPRINT_VERSION, GATE_COLUMNS, RECIPE_COLUMNS, FeatureCheck, FingerprintAgreement,
                     FingerprintNow, ImageRecipe, RecipeApplied, RecipeFit, RecipeHolds, canonical as fingerprint_text,
                     differences as fingerprint_differences, fingerprint_digest, fingerprint_depth, fingerprints_agree)
from .rois import PlacingChoice, RoiRecord
from .cache import clear_table_cache, load_sem_cached
from .store import ALL_SEM, STRUCTURE_GROUP, ScanSummary, SeriesChoice, Workspace
from .collfacts import CollectionFacts, CollectionPlan
from .labels import CsvLabels
from .tembyrow import TemRows

__all__ = [
    "DataError", "SemCsvError", "TemCsvError", "WorkspaceError", "AlignmentError", "Cancelled", "ConditionError",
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
    "filter_rows", "where_json", "where_of", "same_where", "where_words", "WHERE_ATTR", "SeriesChoice",
    "ImageFile", "ImageName", "parse_image_name", "guess_wafer_from_path", "load_image_array", "to_display_image",
    "make_thumbnail", "ImagePattern", "DEFAULT_IMAGE_PATTERNS", "IMAGE_EXTENSIONS", "check_image_pattern",
    "suggest_image_pattern", "preview_image_patterns", "fold_channel", "image_pixel_size", "PixelSize",
    "ScanSummary", "Workspace", "ALL_SEM", "STRUCTURE_GROUP","normalize_carearea", "CollectionFacts", "CollectionPlan", "CsvLabels",
    "load_sem_cached", "clear_table_cache",
    "SUM_EXTERNAL", "SUM_EXTERNAL_OF", "channel_order", "mean_of_images",
    "Placement", "ScaleCandidate", "ScaleProposal", "place", "unplace", "site_centre", "image_centre",
    "placement_matrix", "position_pitch", "scale_candidates", "fit_two_points",
    "RefinedPoints", "RefinedSite", "REFINED_VERSION", "refine_request", "IMG_DX", "IMG_DY", "MOVE_FEATURES",
    "PlacementProof", "ProofStatus", "PROOF_VERSION", "proof_request",
    "image_feature_kind", "is_position_feature", "POSFEAT_STORE_VERSION", "RoiSetRecord", "StoredPositionFeatures",
    "roiset_digest", "NM_PER_UNIT", "unit_nm_of",
    "POINTS", "STRUCTURES", "LINES_ARGS", "HOWS", "DirectionRecord", "direction_request", "TemRows",
    "FINGERPRINT_VERSION", "GATE_COLUMNS", "RECIPE_COLUMNS", "FeatureCheck", "FingerprintAgreement", "FingerprintNow",
    "ImageRecipe", "RecipeApplied", "RecipeFit", "RecipeHolds", "fingerprint_text", "fingerprint_differences",
    "fingerprint_digest", "fingerprint_depth", "fingerprints_agree", "PlacingChoice", "RoiRecord",
]
