"""Settings files (architecture.md section 4).

- `~/.semlab/app.json` (`AppSettings`): the last workspace, recent workspaces, the window geometry.
- `<workspace>/settings.json` (`WorkspaceSettings`): the UI state of one workspace (splitter places,
  view options, per-dataset choices). Keys are dotted paths: `settings.get("features.view")`.

Both are read once at startup, before the window exists. Afterwards the Tk thread only changes the
dict in memory; `save_async` writes it in a thread job (the Tk thread never touches a file once the
window is up), and `save` is used at exit. Writes go through a temporary file and `os.replace`.

`SEMLAB_HOME` in the environment replaces `~/.semlab` (the tests use it).
"""
import copy
import json
import os
import threading
from typing import Any, Callable, Dict, List, Optional

APP_FILE = "app.json"
WORKSPACE_FILE = "settings.json"
MAX_RECENT = 8


def semlab_home() -> str:
    return os.environ.get("SEMLAB_HOME") or os.path.join(os.path.expanduser("~"), ".semlab")


def default_workspace() -> str:
    return os.path.join(semlab_home(), "default")


def write_text_atomic(path: str, text: str) -> None:
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _write_job(ctx: Any, path: str, text: str) -> str:
    """Thread job body of `save_async`."""
    write_text_atomic(path, text)
    return path


class JsonSettings(object):
    """A dict of dicts kept in one JSON file."""

    def __init__(self, path: str, defaults: Optional[Dict[str, Any]] = None) -> None:
        self.path = path
        self._data = copy.deepcopy(defaults) if defaults else {}   # type: Dict[str, Any]
        self.warning = ""
        self.version = 0                    # bumped on every change
        self._saved_version = 0
        self.on_change = None               # type: Optional[Callable[[str], None]]

    # -- file
    def load(self) -> "JsonSettings":
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._merge(self._data, data)
            else:
                self.warning = "%s does not hold an object; defaults used" % self.path
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            self.warning = "could not read %s: %s" % (self.path, exc)
        return self

    @staticmethod
    def _merge(into: Dict[str, Any], src: Dict[str, Any]) -> None:
        for k, v in src.items():
            if isinstance(v, dict) and isinstance(into.get(k), dict):
                JsonSettings._merge(into[k], v)
            else:
                into[k] = v

    def to_json(self) -> str:
        return json.dumps(self._data, indent=1, sort_keys=True)

    @property
    def dirty(self) -> bool:
        return self.version != self._saved_version

    def save(self) -> None:
        """Write now, on the calling thread (startup and exit only)."""
        write_text_atomic(self.path, self.to_json())
        self._saved_version = self.version

    def save_async(self, jobs: Any) -> Optional[Any]:
        """Write in a thread job of `jobs` (a JobManager); returns the handle, or None when clean."""
        if not self.dirty:
            return None
        text = self.to_json()
        version = self.version

        def done(_path: str) -> None:
            self._saved_version = max(self._saved_version, version)
        return jobs.submit(_write_job, self.path, text, name="Saving settings", key="settings:" + self.path,
                           on_done=done)

    # -- values
    def get(self, key: str, default: Any = None) -> Any:
        node = self._data      # type: Any
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return copy.deepcopy(node)

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        node = self._data
        for part in parts[:-1]:
            nxt = node.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                node[part] = nxt
            node = nxt
        if parts[-1] in node and node[parts[-1]] == value:
            return
        node[parts[-1]] = copy.deepcopy(value)
        self.version += 1
        if self.on_change is not None:
            self.on_change(key)

    def delete(self, key: str) -> None:
        parts = key.split(".")
        node = self._data
        for part in parts[:-1]:
            node = node.get(part)
            if not isinstance(node, dict):
                return
        if parts[-1] in node:
            del node[parts[-1]]
            self.version += 1
            if self.on_change is not None:
                self.on_change(key)

    def as_dict(self) -> Dict[str, Any]:
        return copy.deepcopy(self._data)


class AppSettings(JsonSettings):
    def __init__(self, path: Optional[str] = None) -> None:
        super(AppSettings, self).__init__(path or os.path.join(semlab_home(), APP_FILE),
                                          {"last_workspace": None, "recent_workspaces": [],
                                           "geometry": None})

    def remember_workspace(self, path: str) -> None:
        path = os.path.abspath(path)
        recent = [p for p in (self.get("recent_workspaces") or []) if p != path]   # type: List[str]
        self.set("recent_workspaces", ([path] + recent)[:MAX_RECENT])
        self.set("last_workspace", path)


class WorkspaceSettings(JsonSettings):
    def __init__(self, workspace: str) -> None:
        super(WorkspaceSettings, self).__init__(os.path.join(workspace, WORKSPACE_FILE),
                                                {"ui": {"tab": "registry"}, "splitters": {}})
        self.workspace = workspace
