"""Save files: one .data file per saved game plus the session .tmp file."""
import json
import os
import re
import time

import assets
from states import PlayMode

DATA_DIR = os.path.join(assets.ROOT, "user_data")
SAVE_DIR = os.path.join(DATA_DIR, "saves")
EXTENSION = ".data"
TMP_NAME = "session.tmp"

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize(name):
    """Remove characters Windows forbids; Vietnamese letters and spaces stay."""
    name = _INVALID.sub("", name)
    return re.sub(r"\s+", " ", name).strip().strip(".")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class SaveStore:
    """Reads and writes the save files of one directory."""

    def __init__(self, directory=None):
        self.directory = directory or SAVE_DIR
        os.makedirs(self.directory, exist_ok=True)

    def path(self, name):
        return os.path.join(self.directory, sanitize(name) + EXTENSION)

    def tmp_path(self):
        return os.path.join(self.directory, TMP_NAME)

    def exists(self, name):
        return os.path.isfile(self.path(name))

    def list_saves(self, mode=None):
        """Saved games, newest first, as {name, saved_at, path}."""
        saves = []
        try:
            entries = os.listdir(self.directory)
        except OSError:
            return saves
        for file_name in entries:
            if not file_name.endswith(EXTENSION):
                continue
            path = os.path.join(self.directory, file_name)
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict):
                    continue
                saved_mode = PlayMode.from_save(data)
            except (OSError, ValueError):
                continue
            if mode is not None and saved_mode != mode:
                continue
            saves.append(
                {
                    "name": os.path.splitext(file_name)[0],
                    "saved_at": data.get("saved_at", ""),
                    "path": path,
                }
            )
        saves.sort(key=lambda save: (save["saved_at"], save["name"]), reverse=True)
        return saves

    def load(self, name):
        with open(self.path(name), encoding="utf-8") as handle:
            return json.load(handle)

    def write(self, path, state):
        data = dict(state)
        data["saved_at"] = _now()
        temporary = path + ".part"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
        return data

    def save(self, name, state):
        data = dict(state)
        data["name"] = sanitize(name)
        self.write(self.path(name), data)
        return data

    def rename(self, old, new):
        new = sanitize(new)
        if not new:
            raise ValueError("empty name")
        if new == old:
            return new
        if self.exists(new):
            raise FileExistsError(new)
        os.replace(self.path(old), self.path(new))
        data = self.load(new)
        data["name"] = new
        self.write(self.path(new), data)
        return new

    def delete(self, name):
        try:
            os.remove(self.path(name))
        except OSError:
            pass

    def unique_name(self, base="untitled"):
        base = sanitize(base) or "untitled"
        if not self.exists(base):
            return base
        index = 1
        while self.exists("%s_%d" % (base, index)):
            index += 1
        return "%s_%d" % (base, index)

    def create_tmp(self, state):
        path = self.tmp_path()
        self.write(path, state)
        return path

    def delete_tmp(self):
        try:
            os.remove(self.tmp_path())
        except OSError:
            pass
