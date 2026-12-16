"""File/session storage for PageForge. Everything stays under backend/storage."""
from __future__ import annotations

import os, re, sqlite3, time, uuid, threading
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]  # .../backend
STORAGE_DIR = BACKEND_ROOT / "storage"
UPLOADS_DIR = STORAGE_DIR / "uploads"
OUTPUTS_DIR = STORAGE_DIR / "outputs"
DB_PATH = BACKEND_ROOT / "history.db"

MAX_UPLOAD_BYTES = 300 * 1024 * 1024
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._\-\u00C0-\u02FD ]")

_id_lock = threading.Lock()


def new_id(prefix: str = "") -> str:
    with _id_lock:
        return f"{prefix}{uuid.uuid4().hex[:16]}"


def safe_display_name(name: str) -> str:
    name = os.path.basename(name or "file").strip() or "file"
    name = SAFE_NAME_RE.sub("_", name)[:120]
    return name


def disk_path_for_upload(task_id: str, file_id: str) -> Path:
    d = UPLOADS_DIR / task_id
    return d / f"{file_id}.bin"


def register_history(db_path: str | Path, tool: str, task_id: str,
                     status: str, files: int, bytes_in: int, bytes_out: int,
                     duration_s: float) -> None:
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE IF NOT EXISTS history("
                "id INTEGER PRIMARY KEY, ts REAL, tool TEXT, task_id TEXT,"
                "status TEXT, files INTEGER, bytes_in INTEGER,"
                "bytes_out INTEGER, duration_s REAL)")
    con.execute("INSERT INTO history VALUES(NULL,?,?,?,?,?,?,?,?)",
                (time.time(), tool, task_id, status, files, bytes_in, bytes_out, duration_s))
    con.commit(); con.close()


def read_history(limit: int = 50) -> list[dict]:
    if not DB_PATH.exists():
        return []
    con = sqlite3.connect(str(DB_PATH))
    cur = con.execute("SELECT ts,tool,task_id,status,files,bytes_in,bytes_out,duration_s"
                      " FROM history ORDER BY id DESC LIMIT ?", (limit,))
    cols = ["ts", "tool", "task_id", "status", "files", "bytes_in", "bytes_out", "duration_s"]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def cleanup_older_than(seconds: float) -> int:
    """Delete session directories older than `seconds`. Returns count removed."""
    removed = 0
    now = time.time()
    for base in (UPLOADS_DIR, OUTPUTS_DIR):
        if not base.exists():
            continue
        for d in base.iterdir():
            try:
                if now - d.stat().st_mtime > seconds:
                    import shutil
                    shutil.rmtree(d, ignore_errors=True)
                    removed += 1
            except OSError:
                pass
    return removed


def ensure_dirs() -> None:
    for p in (STORAGE_DIR, UPLOADS_DIR, OUTPUTS_DIR):
        p.mkdir(parents=True, exist_ok=True)
