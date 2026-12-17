"""Local research-archive layout: logical names -> (container, member) inside the private archive.

The real archive file and member names are machine- and project-specific and are kept OUT of the
repository. They live in a local JSON file (see ``research_layout.example.json`` for the schema):

    BEYONDVIX_RESEARCH_LAYOUT=/path/to/research_layout.json

If the variable is unset, ``research_layout.json`` next to the research root (the parent folder of
``BEYONDVIX_RESEARCH_DIR`` or of ``BEYONDVIX_RESEARCH_ZIP``) is used. A missing or incomplete layout
raises ``LayoutError``; research mode never guesses member names and never falls back to synthetic data.

Schema::

    {"members": {"<logical name>": {"container": "<top-level zip or null>", "member": "<path>"}, ...}}

``container`` is a ZIP at the research root that holds ``member``; ``null`` means ``member`` is a
top-level file of the research root itself.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

ENV = "BEYONDVIX_RESEARCH_LAYOUT"
DEFAULT_NAME = "research_layout.json"

# Logical names the application itself needs (the reproduction tests use further, optional names).
REQUIRED = (
    "core_forecasts_historical",
    "core_forecasts_holdout",
    "fhs_forecasts",
    "archived_historical_block_bootstrap",
    "archived_holdout_primary_bootstrap",
    "archived_historical_comparison",
    "archived_holdout_comparison",
    "manifest",
)
OPTIONAL = ("regenerated_scores",)


class LayoutError(RuntimeError):
    pass


@dataclass(frozen=True)
class Entry:
    container: str | None
    member: str

    def label(self) -> str:
        return f"{self.container}!{self.member}" if self.container else self.member


class Layout:
    def __init__(self, entries: dict[str, Entry], path: Path) -> None:
        self.entries, self.path = entries, path

    def __contains__(self, name: str) -> bool:
        return name in self.entries

    def __getitem__(self, name: str) -> Entry:
        try:
            return self.entries[name]
        except KeyError:
            raise LayoutError(f"research layout {self.path.name} has no entry '{name}'") from None

    @classmethod
    def from_file(cls, path: Path, required: tuple[str, ...] = REQUIRED) -> Layout:
        if not path.is_file():
            raise LayoutError(
                f"Research layout file not found ({path.name}). Set {ENV} to a local JSON file mapping "
                "logical names to archive members (see research_layout.example.json)."
            )
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))["members"]
            entries = {
                str(k): Entry(v.get("container"), str(v["member"])) for k, v in raw.items()
            }
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LayoutError(f"research layout {path.name} is malformed: {exc}") from None
        for e in entries.values():
            for part in (e.container, e.member):
                if part is not None and _escapes(part):
                    raise LayoutError("research layout entries must be relative paths inside the research root")
        missing = [k for k in required if k not in entries]
        if missing:
            raise LayoutError(f"research layout {path.name} lacks required entries: {missing}")
        return cls(entries, path)


def _escapes(part: str) -> bool:
    """True for absolute paths (POSIX or Windows, incl. drive or UNC) and any '..' component."""
    w, p = PureWindowsPath(part), PurePosixPath(part)
    return p.is_absolute() or w.is_absolute() or bool(w.drive) or part.startswith(("\\", "/")) or ".." in w.parts


def layout_path(research_root: Path) -> Path:
    env = os.environ.get(ENV)
    return Path(env) if env else research_root.resolve().parent / DEFAULT_NAME


def load_layout(research_root: Path, required: tuple[str, ...] = REQUIRED) -> Layout:
    return Layout.from_file(layout_path(research_root), required)
