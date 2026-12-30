"""Reusable animated GIF loader backed by Pillow (optional — safe fallback if absent)."""
from pathlib import Path

import pygame

try:
    from PIL import Image, ImageSequence
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False


class GifAnimation:
    """Plays any multi-frame .gif with per-frame timing and alpha support."""

    def __init__(self, path, size=None, alpha=255):
        self.path = Path(path)
        self.size = size
        self.alpha = alpha
        self.frames = []
        self.durations_ms = []
        self._total_ms = 0
        self._load()

    @property
    def valid(self):
        return bool(self.frames)

    def _load(self):
        if not _HAS_PIL or not self.path.is_file():
            return
        try:
            with Image.open(self.path) as img:
                for frame in ImageSequence.Iterator(img):
                    rgba = frame.convert("RGBA")
                    if self.size is not None and rgba.size != self.size:
                        rgba = rgba.resize(self.size, Image.Resampling.BILINEAR)
                    surf = pygame.image.frombuffer(
                        rgba.tobytes(), rgba.size, "RGBA"
                    ).convert_alpha()
                    if self.alpha < 255:
                        surf.set_alpha(self.alpha)
                    duration = int(frame.info.get("duration", 80)) or 80
                    self.frames.append(surf)
                    self.durations_ms.append(duration)
            self._total_ms = max(1, sum(self.durations_ms))
        except Exception:
            self.frames = []
            self.durations_ms = []
            self._total_ms = 0

    def current_frame(self, ticks_ms=None):
        """Return the active frame Surface for the current clock time, or None."""
        if not self.frames:
            return None
        if len(self.frames) == 1:
            return self.frames[0]
        if ticks_ms is None:
            ticks_ms = pygame.time.get_ticks()
        pos = ticks_ms % self._total_ms
        acc = 0
        for surf, dur in zip(self.frames, self.durations_ms):
            acc += dur
            if pos < acc:
                return surf
        return self.frames[-1]


def load_optional_gif(path, size=None, alpha=255):
    """Convenience helper: returns GifAnimation if file loads, else None."""
    anim = GifAnimation(path, size=size, alpha=alpha)
    return anim if anim.valid else None
