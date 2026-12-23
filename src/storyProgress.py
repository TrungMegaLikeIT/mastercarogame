"""Persistent Story Mode progress (unlocked and cleared stages)."""
import json
import os
from pathlib import Path

import assets
import settings

DEFAULT_FILE = Path(assets.ROOT) / "user_data" / "story.json"
_path = DEFAULT_FILE


def use_file(path=None):
    """Redirect progress storage (tests use a temp file; None restores default)."""
    global _path
    _path = DEFAULT_FILE if path is None else Path(path)


def _stage_count():
    return len(settings.STORY_STAGES)


def load():
    """Return sanitized progress: unlocked stage count and completed indices."""
    data = {}
    try:
        with open(_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    unlocked = data.get("unlocked", 1)
    if isinstance(unlocked, bool) or not isinstance(unlocked, int):
        unlocked = 1
    unlocked = max(1, min(unlocked, _stage_count() or 1))
    completed = data.get("completed", [])
    if not isinstance(completed, list):
        completed = []
    completed = sorted({
        index for index in completed
        if isinstance(index, int) and not isinstance(index, bool)
        and 0 <= index < _stage_count()
    })
    return {"unlocked": unlocked, "completed": completed}


def save(data):
    _path.parent.mkdir(parents=True, exist_ok=True)
    temp = _path.with_suffix(_path.suffix + ".part")
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(temp, _path)


def is_unlocked(index):
    return (
        isinstance(index, int)
        and 0 <= index < _stage_count()
        and index < load()["unlocked"]
    )


def is_completed(index):
    return index in load()["completed"]


def complete_stage(index):
    """Record a cleared stage and unlock the next one."""
    data = load()
    if index not in data["completed"]:
        data["completed"].append(index)
        data["completed"].sort()
    data["unlocked"] = min(_stage_count(), max(data["unlocked"], index + 2))
    save(data)
    return data
