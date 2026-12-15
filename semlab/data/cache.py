"""The table cache: a loaded SemTable pickled under <workspace>/cache/tables (architecture.md section 4).

The key is the sha1 of `abspath|size|mtime_ns|loader version[;name map hash]|roles json`. A miss parses the csv and writes
the pickle through a temporary file and os.replace, so a reader never sees half a file. Only pickles this
program wrote are ever read."""
import hashlib
import os
import pickle
import threading
from typing import Optional, Sequence

from .errors import SemCsvError
from .schema import ColumnRoles, NameMap
from .semcsv import LOADER_VERSION, SemTable, load_sem_csv

PROTOCOL = 4


def table_cache_key(path: str, roles: Optional[ColumnRoles] = None,
                    missing_values: Sequence[float] = (-999.0,), names: Optional[NameMap] = None) -> str:
    ap = os.path.abspath(path)
    try:
        st = os.stat(ap)
    except OSError:
        raise SemCsvError("File not found: %s" % path)
    version = LOADER_VERSION
    mv = tuple(float(v) for v in missing_values)
    if mv != (-999.0,):
        version += ";mv=" + ",".join(repr(v) for v in mv)
    digest = names.digest() if names is not None else ""
    if digest:  # an empty map keeps the key it had before name maps existed
        version += ";names=" + digest
    text = "%s|%d|%d|%s|%s" % (ap, st.st_size, st.st_mtime_ns, version, roles.to_json() if roles else "")
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def table_cache_path(cache_dir: str, path: str, roles: Optional[ColumnRoles] = None,
                     missing_values: Sequence[float] = (-999.0,), names: Optional[NameMap] = None) -> str:
    return os.path.join(cache_dir, table_cache_key(path, roles, missing_values, names) + ".pkl")


def atomic_pickle(obj, target: str) -> None:
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (target, os.getpid(), threading.get_ident())
    try:
        with open(tmp, "wb") as fh:
            pickle.dump(obj, fh, protocol=PROTOCOL)
        try:
            os.replace(tmp, target)
        except PermissionError:
            # another thread holds the target open on Windows: its copy is the same table
            if not os.path.isfile(target):
                raise
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def read_cached(target: str) -> Optional[SemTable]:
    try:
        with open(target, "rb") as fh:
            obj = pickle.load(fh)
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError, ValueError, TypeError):
        return None
    return obj if isinstance(obj, SemTable) else None


def load_sem_cached(path: str, cache_dir: str, roles: Optional[ColumnRoles] = None,
                    missing_values: Sequence[float] = (-999.0,), cancel=None, progress=None,
                    names: Optional[NameMap] = None) -> SemTable:
    """The SemTable of `path`: from the cache when it is there, else parsed and written to the cache."""
    target = table_cache_path(cache_dir, path, roles, missing_values, names)
    if os.path.isfile(target):
        table = read_cached(target)
        if table is not None:
            if progress is not None:
                progress(1.0, "Read %s from the cache" % os.path.basename(path))
            return table
        try:
            os.remove(target)
        except OSError:
            pass
    table = load_sem_csv(path, roles=roles, missing_values=missing_values, cancel=cancel, progress=progress,
                         names=names)
    try:
        atomic_pickle(table, target)
    except OSError:
        pass  # a cache that cannot be written only costs time
    return table


def clear_table_cache(cache_dir: str) -> int:
    """Remove every cached table, and the members' facts kept beside them (W3-data-member-facts, the folder
    `facts`); returns how many files were removed."""
    n = 0
    for folder in (cache_dir, os.path.join(cache_dir, "facts")):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            if name.endswith(".pkl") or name.endswith(".tmp"):
                try:
                    os.remove(os.path.join(folder, name))
                    n += 1
                except OSError:
                    pass
    return n
