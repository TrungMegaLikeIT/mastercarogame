"""Links the board to the save file of the current game."""
import time

from core import settings
from storage.saveStore import SaveStore, sanitize


class GameSession:
    """Tracks which file the board belongs to and what is still unsaved."""

    def __init__(self, board, store=None):
        self.board = board
        self.store = store or SaveStore()
        self.file_path = None
        self.file_name = None
        self.saved_state = None
        self.last_autosave = 0.0

    def start_new(self):
        self.store.delete_tmp()
        self.file_path = None
        self.file_name = None
        self.saved_state = None
        self.last_autosave = 0.0

    def load(self, name):
        state = self.store.load(name)
        self.board.load_state(state)
        self.file_name = name
        self.file_path = self.store.path(name)
        self.saved_state = self.board.to_state()
        self.last_autosave = time.time()
        return state

    def has_content(self):
        return bool(self.board.moves)

    def is_tmp(self):
        return bool(self.file_path) and self.file_path.endswith(".tmp")

    def dirty(self):
        if self.saved_state is None:
            return self.has_content()
        return self.board.to_state() != self.saved_state

    def ensure_tmp(self):
        """A new game gets its .tmp file as soon as the first stone is placed."""
        if self.file_path is None and self.has_content():
            self.file_path = self.store.create_tmp(self.board.to_state())
            self.saved_state = self.board.to_state()
            self.last_autosave = time.time()

    def save(self):
        """Overwrite the linked .data file; False when the game has no name yet."""
        if self.file_name is None:
            return False
        self.store.save(self.file_name, self.board.to_state())
        self.file_path = self.store.path(self.file_name)
        self.saved_state = self.board.to_state()
        self.store.delete_tmp()
        self.last_autosave = time.time()
        return True

    def save_as(self, name=""):
        name = sanitize(name)
        if not name:
            name = self.store.unique_name("untitled")
        self.store.save(name, self.board.to_state())
        self.file_name = name
        self.file_path = self.store.path(name)
        self.saved_state = self.board.to_state()
        self.store.delete_tmp()
        self.last_autosave = time.time()
        return name

    def tick(self, now=None):
        """Autosave into the linked file once the interval has passed."""
        if self.file_path is None or not self.has_content():
            return False
        now = time.time() if now is None else now
        if now - self.last_autosave < settings.AUTOSAVE_MS / 1000.0:
            return False
        self.store.write(self.file_path, self.board.to_state())
        self.saved_state = self.board.to_state()
        self.last_autosave = now
        return True
