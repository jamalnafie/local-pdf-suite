"""Task registry: maps stable ids to on-disk upload/output files."""
from __future__ import annotations
import time
from pathlib import Path
from dataclasses import dataclass
from ..utils.storage import (new_id, safe_display_name, disk_path_for_upload,
                             OUTPUTS_DIR, UPLOADS_DIR, safe_display_name as _s)

_registry: dict[str, dict] = {}  # file_id -> {name, path, kind, task_id, created}


def add_upload(task_id: str, file_id: str, name: str, path: Path, kind: str | None) -> dict:
    rec = {"name": safe_display_name(name), "path": str(path), "kind": kind,
           "task_id": task_id, "created": time.time()}
    _registry[file_id] = rec
    return rec


def add_output(task_id: str, out_id: str, name: str, path: Path) -> dict:
    rec = {"name": safe_display_name(name), "path": str(path), "kind": "output",
           "task_id": task_id, "created": time.time()}
    _registry[out_id] = rec
    return rec


def get(file_id: str) -> dict | None:
    return _registry.get(file_id)


def list_files(task_id: str) -> list[dict]:
    out = []
    for fid, r in _registry.items():
        if r["task_id"] == task_id and r["kind"] != "output":
            out.append({"file_id": fid, **{k: r[k] for k in ("name", "kind")}})
    return out
