"""Persistent Story Mode campaign progress (script position, bonds, endings)."""
import copy
import json
import os
from pathlib import Path

import assets
import settings
from items import ITEMS_BY_KEY

DEFAULT_FILE = Path(assets.ROOT) / "user_data" / "story.json"
_path = DEFAULT_FILE
_ENDINGS = ("false", "true", "bad")


def use_file(path=None):
    """Redirect progress storage (tests use a temp file; None restores default)."""
    global _path
    _path = DEFAULT_FILE if path is None else Path(path)


def _clean_int(value, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int):
        return minimum
    return max(minimum, value)


def _clean_bonds(value):
    source = value if isinstance(value, dict) else {}
    return {
        name: _clean_int(source.get(name, 0))
        for name in settings.STORY_BOND_ORDER
    }


def _clean_flags(value):
    source = value if isinstance(value, dict) else {}
    return {
        str(key): bool(flag)
        for key, flag in source.items()
        if isinstance(key, str) and isinstance(flag, bool)
    }


def _clean_items(value):
    source = value if isinstance(value, list) else []
    return sorted({
        key for key in source
        if isinstance(key, str) and key in ITEMS_BY_KEY
    })


def _clean_completed(value):
    source = value if isinstance(value, list) else []
    return sorted({
        key for key in source
        if isinstance(key, str) and key in settings.STORY_BATTLES
    })


def _clean_endings(value):
    source = value if isinstance(value, list) else []
    return sorted({name for name in source if name in _ENDINGS})


def _clean_vars(value):
    source = value if isinstance(value, dict) else {}
    result = {}
    for key, item in source.items():
        if not isinstance(key, str):
            continue
        if isinstance(item, bool) or isinstance(item, str):
            result[key] = item
        elif isinstance(item, int):
            result[key] = item
    return result


def _clean_checkpoint(value):
    if not isinstance(value, dict):
        return None
    return {
        "pc": _clean_int(value.get("pc", 0)),
        "threads": _clean_int(value.get("threads", 0)),
        "bonds": _clean_bonds(value.get("bonds")),
        "flags": _clean_flags(value.get("flags")),
        "unlocked_items": _clean_items(value.get("unlocked_items")),
        "scene_vars": _clean_vars(value.get("scene_vars")),
    }


def _clean_state(value):
    source = value if isinstance(value, dict) else {}
    return {
        "version": 2,
        "started": bool(source.get("started", False)),
        "pc": _clean_int(source.get("pc", 0)),
        "completed": _clean_completed(source.get("completed")),
        "threads": _clean_int(source.get("threads", 0)),
        "bonds": _clean_bonds(source.get("bonds")),
        "flags": _clean_flags(source.get("flags")),
        "unlocked_items": _clean_items(source.get("unlocked_items")),
        "endings": _clean_endings(source.get("endings")),
        "free_items_unlocked": bool(source.get("free_items_unlocked", False)),
        "finished": bool(source.get("finished", False)),
        "scene_vars": _clean_vars(source.get("scene_vars")),
        "checkpoint": _clean_checkpoint(source.get("checkpoint")),
    }


def default_data():
    return _clean_state({})


def load():
    """Return sanitized Story Mode progress data."""
    data = {}
    try:
        with open(_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    return _clean_state(data)


def save(data):
    _path.parent.mkdir(parents=True, exist_ok=True)
    temp = _path.with_suffix(_path.suffix + ".part")
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(_clean_state(data), handle, ensure_ascii=False, indent=2)
    os.replace(temp, _path)


def new_run():
    """Start a fresh run, keeping permanent unlocks and endings seen."""
    data = load()
    fresh = default_data()
    fresh["started"] = True
    fresh["completed"] = data["completed"]
    fresh["unlocked_items"] = data["unlocked_items"]
    fresh["endings"] = data["endings"]
    fresh["free_items_unlocked"] = data["free_items_unlocked"]
    save(fresh)
    return fresh


def is_completed(key):
    return key in load()["completed"]


def complete_battle(key):
    if key not in settings.STORY_BATTLES:
        return load()
    data = load()
    if key not in data["completed"]:
        data["completed"].append(key)
        data["completed"].sort()
    save(data)
    return data


def record_ending(name):
    """Record an ending seen and grant permanent free-mode item unlocks."""
    data = load()
    if name in _ENDINGS and name not in data["endings"]:
        data["endings"].append(name)
        data["endings"].sort()
    if name in ("false", "true"):
        data["free_items_unlocked"] = True
        for item in settings.STORY_UNLOCKABLE_ITEMS:
            if item not in data["unlocked_items"]:
                data["unlocked_items"].append(item)
        data["unlocked_items"].sort()
    save(data)
    return data


def snapshot_checkpoint(data, pc):
    """Copy the current run state as the retry checkpoint before Phase 1."""
    data = load() if data is None else data
    data["checkpoint"] = {
        "pc": _clean_int(pc),
        "threads": data["threads"],
        "bonds": copy.deepcopy(data["bonds"]),
        "flags": copy.deepcopy(data["flags"]),
        "unlocked_items": list(data["unlocked_items"]),
        "scene_vars": copy.deepcopy(data.get("scene_vars", {})),
    }
    save(data)
    return data
