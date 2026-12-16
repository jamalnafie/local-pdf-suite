"""Progress registry: callers create a job id, processors tick it, UI polls it."""
from __future__ import annotations
import threading, time

_registry: dict[str, dict] = {}
_lock = threading.Lock()


def create() -> str:
    import uuid
    jid = uuid.uuid4().hex[:12]
    with _lock:
        _registry[jid] = {"stage": "starting", "percent": 0.0, "done": False, "created": time.time()}
    return jid


def set_progress(jid: str | None, stage: str, percent: float) -> None:
    if not jid:
        return
    with _lock:
        e = _registry.get(jid)
        if e:
            e["stage"], e["percent"] = stage, percent


def finish(jid: str | None) -> None:
    if not jid:
        return
    with _lock:
        e = _registry.get(jid)
        if e:
            e["stage"], e["percent"], e["done"] = "done", 100.0, True


def fail(jid: str | None, msg: str) -> None:
    if not jid:
        return
    with _lock:
        e = _registry.get(jid)
        if e:
            e.update(stage="failed", percent=100.0, done=True, error=msg)


def get(jid: str) -> dict | None:
    with _lock:
        e = _registry.get(jid)
        return dict(e) if e else None


def gc() -> None:
    now = time.time()
    with _lock:
        for k in [k for k, v in _registry.items() if now - v["created"] > 3600]:
            del _registry[k]
