"""Display names of SEM csv (decision D-49, W7-data-csv-label; contracts 1.8 "Display names").

A SEM csv (`sem_dataset`) may carry a display name: free text for reading only. The csv's own name stays its
identity (TEM matching, keys, caches, facts, stored alignments, records and saved files); nothing here is read by
a load, a cache key or a facts file, so giving, changing or clearing a display name changes no number.
`Workspace.set_sem_label` stores one, `Workspace.sem_datasets()["label"]` lists them, `Workspace.csv_labels`
gives a whole collection's in one call (a `CsvLabels`)."""
from typing import Dict, List, Optional, Sequence, Tuple

from .errors import WorkspaceError


def clean_label(label) -> str:
    """The display name as stored: the text stripped; None or "" (or blanks only) is '' (no display name). A
    line break, tab or other control character inside raises WorkspaceError (a display name is one line)."""
    if label is None:
        return ""
    if not isinstance(label, str):
        raise WorkspaceError("A display name is text, not %r." % (label,))
    text = label.strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise WorkspaceError("A display name is one line of text: %r holds a line break or a control character."
                             % (text,))
    return text


def label_key(text: str) -> str:
    """What two display names are compared by (two the reader could not tell apart are one): blanks inside folded
    to one space, case folded."""
    return " ".join(str(text).split()).casefold()


class CsvLabels(object):
    """The display names of a collection's members (or of one csv alone), read in one call
    (`Workspace.csv_labels`) from the workspace only: no csv row is read.

    - `datasets`: {dataset id: display name}, the members that have one;
    - `names`: {dataset id: the csv's own name (`sem_dataset.name`)}, every member, in member order;
    - `wafers`: {(LOTID, WAFERID) as the collection's rows name the wafer: display name}, for each wafer of a member
      with a display name: the display name itself when the csv holds one wafer, `<display name>:<wafer id>` when it
      holds several (as `<name>:<wafer id>` is formed under wafer_by 'dataset'); under wafer_by 'ids' a wafer two
      members hold takes the first member's, as the load keeps it;
    - `sources`: {(LOTID, WAFERID) as the collection names it: (dataset id, the csv's own name, its lot cell, its
      wafer cell)} for every wafer of the members (the tooltip's words);
    - `wafer_by`: the collection's rule.
    The wafers come from the members' summaries (`Workspace.wafers(dataset_id)`, written by `summarise_sem`, which
    `collection_careareas` runs for a member that has none); a member not summarised yet has no wafer in `wafers` or
    `sources` (as it has none in `Workspace.wafers`), but its display name is in `datasets`."""

    def __init__(self, wafer_by: str, names: Sequence[Tuple[int, str]], labels: Dict[int, str],
                 cells: Dict[int, List[Tuple[str, str]]]) -> None:
        self.wafer_by = str(wafer_by)
        self.names = {int(d): str(n) for d, n in names}          # type: Dict[int, str]
        self.datasets = {int(d): str(t) for d, t in labels.items() if t}   # type: Dict[int, str]
        self.wafers = {}                                          # type: Dict[Tuple[str, str], str]
        self.sources = {}                                         # type: Dict[Tuple[str, str], Tuple[int, str, str, str]]
        by_dataset = self.wafer_by == "dataset"
        several_members = len(self.names) > 1
        for did, name in self.names.items():
            own = cells.get(did, [])
            one = len(own) <= 1
            text = self.datasets.get(did, "")
            for lot, waf in own:
                if by_dataset:     # D-41, D-45: store._dataset_wafer
                    key = (lot, name if one else "%s:%s" % (name, waf))
                elif several_members and (lot, waf) == ("", ""):
                    key = ("", name)
                else:
                    key = (lot, waf)
                if key in self.sources:   # 'ids': the first member holding a wafer keeps it
                    continue
                self.sources[key] = (did, name, lot, waf)
                if text:
                    self.wafers[key] = text if one else "%s:%s" % (text, waf)

    def wafer(self, lot, wafer) -> str:
        """The display name of a wafer as the collection names it; '' when its csv has none."""
        return self.wafers.get((str(lot), str(wafer)), "")

    def dataset(self, dataset_id) -> str:
        """The display name of a member csv; '' when it has none."""
        try:
            return self.datasets.get(int(dataset_id), "")
        except (TypeError, ValueError):
            return ""

    def __repr__(self) -> str:
        return "CsvLabels(%d csv, %d with a display name, wafer_by %r)" % (
            len(self.names), len(self.datasets), self.wafer_by)


def label_clash(text: str, dataset_id: int, rows: Sequence[Tuple[int, str, Optional[str]]]) -> Optional[str]:
    """The refusal's words when `text` (cleaned, not '') cannot be the display name of `dataset_id`: another csv's
    display name, or another csv's own name (D-49); None when it can. `rows`: (id, name, label) of every SEM csv."""
    key = label_key(text)
    for did, name, other in rows:
        if int(did) == int(dataset_id):
            continue
        if other and label_key(other) == key:
            return ("The display name %r is already that of csv %s (its display name %r): two csv cannot share a "
                    "display name." % (text, name, other))
    for did, name, other in rows:
        if int(did) != int(dataset_id) and label_key(name) == key:
            return ("The display name %r is the name of csv %s: a display name cannot be another csv's own name."
                    % (text, name))
    return None
