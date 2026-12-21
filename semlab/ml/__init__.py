"""semlab.ml: RidgeCV under leave-one-group-out validation (LOFO by site, LODO by die, LOWO by wafer),
automatic feature selection, unsupervised image features and the experiment record.

No tkinter and no import of semlab.data, semlab.plot, semlab.runtime or semlab.ui: this package takes
DataFrames with the canonical column names, arrays and plain lists (docs/spec/contracts.md section 2).
"""
from .errors import Cancelled, MlError
from .select import SelectionConfig, select_features
from .validate import (DEFAULT_ALPHAS, LEVELS, SCHEMES, CrossLevel, FinalModel, FoldBatch, FoldResult,
                       LevelComparison, PreparedData, ReferenceCheck, ValidationConfig, ValidationResult, combine,
                       compare_levels, die_keys, fit_final_model, group_labels, make_fold_batches, predict,
                       predict_report, prepare_xy, run_fold_batch, run_validation)
from .combos import (CombinationConfig, count_combinations, evaluate_combinations, make_combination_batches,
                     rank_combinations, run_combination_batch)
from .permute import (PermutationResult, make_permutation_batches, observed_r2, permutation_result,
                      permutation_test, run_permutation_batch)
from .curve import (WaferCurveBatch, make_wafer_curve_batches, run_wafer_curve_batch, wafer_curve,
                    wafer_curve_result)
from .imgfeat import (STAT_NAMES, ImageFeatureConfig, ImageFeatureResult, PcaResult,
                      assemble_image_features, extract_image_features, fit_pca, image_stats,
                      image_vector, site_feature_table)
from .profiles import (Arithmetic, CombFit, CsvAxis, OneScale, Orientation, Peaks, Pin, PitchScale, Profiles,
                       SiteFit, SiteInput, SitesFit, SitesJob, arithmetic_of, candidate_scales, comb_fit, csv_axes,
                       csv_axis, fit_sites, grid_points, one_scale, pin, profile_peaks, propose_orientation,
                       roi_profiles, scale_from_pitch, shared_turn)
from .refine import (MeanStructure, RefinedSite, RefineJob, RefineResult, RefineSite, mean_structure,
                     refine_positions)
from .fswlines import (AxisReading, Direction, LinePeaks, LinesFit, LinesJob, LinesSite, RigidComb, lay_axis, line_peaks,
                       propose_lines, read_curve, relay_lines, rigid_comb, x_gaps, y_profile)
from .fswrefine import LinesPoints, LinesResult, MeanLine, job_kinds, line_kinds
from .gate import GateSite, SiteGate, gate_words, rect_means, site_gates, site_score
from .recipe import (PredictionCheck, TrainedUnder, check_prediction, image_features_of, image_recipe_record,
                     record_uses, record_words, rows_to_predict)
from .compare import Comparison, compare_with_images, variant_features
from .csvjob import CsvJob, CsvResult, CsvSite, apply_to_csv
from .placescore import (FeatureScore, MapSite, OffsetMap, OffsetMapJob, PlacementScore, ScoreJob, ScoreSite,
                         SiteScore, box_means, offset_map, placement_score, roi_half_of, roi_means)
from .posfeat import (CorrelationJob, CorrelationTable, FeatureJob, FeatureSite, PositionFeatures, RoiBox,
                      RoiPixels, RoiSet, correlation_table, feature_names, jump_table, position_features,
                      roi_from_pixels)
from .experiments import ExperimentRecord, ExperimentStore
from .expgroups import ExperimentGroup, GroupEffect, rows_digest
from .formula import STYLES, coefficient_table, evaluate_formula, formula
from .registry import STAGES, ModelRegistry, ModelVersion

__all__ = [
    "MlError", "Cancelled",
    "SCHEMES", "DEFAULT_ALPHAS", "group_labels", "SelectionConfig", "ValidationConfig", "PreparedData",
    "prepare_xy", "FoldBatch", "FoldResult", "FinalModel", "ValidationResult", "ReferenceCheck", "make_fold_batches",
    "run_fold_batch", "fit_final_model", "combine", "run_validation", "predict",
    "LEVELS", "CrossLevel", "LevelComparison", "compare_levels", "die_keys", "predict_report",
    "CombinationConfig", "count_combinations", "make_combination_batches", "run_combination_batch",
    "evaluate_combinations", "rank_combinations",
    "PermutationResult", "permutation_test", "run_permutation_batch", "make_permutation_batches",
    "observed_r2", "permutation_result",
    "wafer_curve", "make_wafer_curve_batches", "run_wafer_curve_batch", "wafer_curve_result", "WaferCurveBatch",
    "select_features",
    "ImageFeatureConfig", "STAT_NAMES", "image_stats", "image_vector", "PcaResult", "fit_pca",
    "ImageFeatureResult", "extract_image_features", "assemble_image_features", "site_feature_table",
    "ExperimentRecord", "ExperimentStore", "ExperimentGroup", "GroupEffect", "rows_digest",
    "Arithmetic", "arithmetic_of", "Profiles", "roi_profiles", "Peaks", "profile_peaks", "CsvAxis", "csv_axis",
    "csv_axes", "PitchScale", "scale_from_pitch", "Orientation", "propose_orientation", "shared_turn", "CombFit",
    "comb_fit", "OneScale", "one_scale", "candidate_scales",
    "Pin", "pin", "grid_points", "SiteInput", "SitesJob", "SiteFit", "SitesFit", "fit_sites",
    "RefineSite", "RefineJob", "MeanStructure", "RefinedSite", "RefineResult", "mean_structure", "refine_positions",
    "ScoreSite", "ScoreJob", "FeatureScore", "SiteScore", "PlacementScore", "placement_score", "MapSite",
    "OffsetMapJob", "OffsetMap", "offset_map", "box_means", "roi_means", "roi_half_of",
    "RoiBox", "RoiSet", "RoiPixels", "roi_from_pixels", "feature_names", "FeatureSite", "FeatureJob",
    "PositionFeatures", "position_features", "jump_table", "CorrelationJob", "CorrelationTable", "correlation_table",
    "LinesSite", "LinesJob", "LinesFit", "Direction", "RigidComb", "LinePeaks", "propose_lines", "rigid_comb",
    "AxisReading", "lay_axis", "relay_lines",
    "line_peaks", "read_curve", "x_gaps", "y_profile", "LinesPoints", "LinesResult", "MeanLine", "line_kinds", "job_kinds",
    "GateSite", "SiteGate", "site_gates", "site_score", "rect_means", "gate_words", "PredictionCheck", "TrainedUnder",
    "check_prediction", "image_features_of", "image_recipe_record", "record_uses", "record_words", "rows_to_predict",
    "Comparison", "compare_with_images", "variant_features", "CsvJob", "CsvResult", "CsvSite", "apply_to_csv",
    "STAGES", "ModelVersion", "ModelRegistry", "STYLES", "formula", "coefficient_table", "evaluate_formula",
]
