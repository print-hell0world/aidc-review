from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path

from .io import append_jsonl


def pseudonym(value: str) -> str:
    if value.startswith("anon-"):
        return value
    return "anon-" + hashlib.sha256(value.strip().encode("utf-8")).hexdigest()[:12]


def append_audit(run_dir: Path, target_id: str, action: str, before, after, reviewer: str, active_seconds: float, comment: str = "") -> dict:
    if active_seconds < 0:
        raise ValueError("active_seconds must be non-negative")
    event = {
        "event_id": f"audit-{time.time_ns()}",
        "target_id": target_id,
        "action": action,
        "before": before,
        "after": after,
        "reviewer_id": pseudonym(reviewer),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "active_seconds": active_seconds,
        "comment": comment,
    }
    append_jsonl(run_dir / "audit.jsonl", event)
    return event
