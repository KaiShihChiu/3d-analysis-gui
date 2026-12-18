"""The eight tabs, in notebook order (Ctrl+1..8).

`TAB_SPECS` names each tab and, in `module`, the module that holds its class `Tab` (a TabBase). A tab
whose module is None, or cannot be imported yet, is shown as a placeholder. The module is imported
when the tab is first built, never at startup: tab modules import semlab.data, semlab.ml and
semlab.plot, which import pandas and numpy.
"""
import importlib
from typing import Any, List, NamedTuple, Optional

from semlab.ui.tabs.base import TabBase
from semlab.ui.tabs.placeholder import PlaceholderTab

TabSpec = NamedTuple("TabSpec", [("name", str), ("title", str), ("module", Optional[str]),
                                 ("purpose", str), ("holds", str)])

TAB_SPECS = [
    TabSpec("registry", "Registry", "semlab.ui.tabs.registry",
            "Say where the data is, see what was found, fix what was guessed.",
            "Sources and their scan, the files found (SEM csv, TEM csv, images), column roles, TEM "
            "datasets from a file or typed by hand."),
    TabSpec("features", "Features", "semlab.ui.tabs.features",
            "Look at SEM features across structures, per die and per wafer.",
            "The feature list with location groups; wafer map, across-structures lines, distributions, "
            "scatter; the position diagram of the current die."),
    TabSpec("alignment", "Alignment", "semlab.ui.tabs.alignment",
            "Find how the TEM structures map onto the SEM positions, and fix it by hand when needed.",
            "Die, feature, the rows and columns of the feature's positions, the ranked candidates with "
            "R2 and pair counts, the fit, the stored alignment of every location group."),
    TabSpec("model", "Model", "semlab.ui.tabs.model",
            "Fit TEM from SEM features with RidgeCV under LOFO, LODO and LOWO, and keep the result.",
            "Readiness checklist, features, validation schemes, selection, alphas; parity plot, "
            "selected features, residuals and folds of each run."),
    TabSpec("images", "Images", "semlab.ui.tabs.images",
            "See the SEM images by site and turn them into features.",
            "Image folders with their wafer, thumbnails, the viewer, and extraction of statistics, "
            "texture and PCA features (feature sets)."),
    TabSpec("imgfeat", "Image features", "semlab.ui.tabs.imgfeat",
            "Place the csv's positions on the SEM images, prove the placement, make features from them.",
            "The image folders, the placement of a csv by profiles (Grid or Lines between bars), its refinement and "
            "proof, and the position features against the csv's own features and TEM."),
    TabSpec("experiments", "Experiments", "semlab.ui.tabs.experiments",
            "The record: every model run, reopened, compared and annotated.",
            "The experiment table, detail of one run, comparison of several, export and delete."),
    TabSpec("models", "Models", "semlab.ui.tabs.models",
            "The models kept for use: their versions, history and the formula to copy (D-26).",
            "The registered models, the formula of a version in four styles with Copy and Check, the "
            "coefficients, the versions and their differences, the history, Predict with a version."),
]


def tab_names() -> List[str]:
    return [s.name for s in TAB_SPECS]


def create_tab(spec: TabSpec, app: Any, frame: Any) -> TabBase:
    """The tab object for `spec` (not built yet)."""
    if spec.module:
        try:
            mod = importlib.import_module(spec.module)
            return mod.Tab(app, frame)
        except ImportError as exc:
            app.set_status("%s tab not available yet (%s)" % (spec.title, exc), "warn")
    return PlaceholderTab(app, frame, spec.name, spec.title, spec.purpose, spec.holds)
