"""Loads and caches the image and font assets from the assets folder."""
import os

import pygame

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT, "assets")
SYSTEM_FONT_NAMES = "bahnschrift,segoeui,arial"

_images = {}
_fonts = {}
_covers = {}


def load(*path):
    """Return the cached surface for `assets/<path...>`."""
    key = os.path.join(*path)
    if key not in _images:
        image = pygame.image.load(os.path.join(ASSETS_DIR, *path))
        _images[key] = image.convert_alpha() if pygame.display.get_surface() else image
    return _images[key]


def cover(path, size):
    """Scale and center-crop an image to fill a display surface."""
    key = (tuple(path), tuple(size))
    if key not in _covers:
        image = load(*path)
        scale = max(size[0] / image.get_width(), size[1] / image.get_height())
        scaled = pygame.transform.smoothscale(
            image, (round(image.get_width() * scale), round(image.get_height() * scale))
        )
        crop = pygame.Rect(
            (scaled.get_width() - size[0]) // 2,
            (scaled.get_height() - size[1]) // 2, *size
        )
        _covers[key] = scaled.subsurface(crop).copy()
    return _covers[key]


def font(size, unicode=False):
    """Clean modern geometric sans font for dark cyberpunk UI."""
    key = size
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont(SYSTEM_FONT_NAMES, size)
    return _fonts[key]


def nine_slice(image, size, margin):
    """Scale `image` to `size` without stretching its `margin`-px corners."""
    width, height = size
    source_width, source_height = image.get_size()
    margin = min(
        margin,
        source_width // 2,
        source_height // 2,
        width // 2,
        height // 2,
    )
    result = pygame.Surface((width, height), pygame.SRCALPHA)
    columns = (
        (0, margin),
        (margin, source_width - 2 * margin),
        (source_width - margin, margin),
    )
    rows = (
        (0, margin),
        (margin, source_height - 2 * margin),
        (source_height - margin, margin),
    )
    targets_x = ((0, margin), (margin, width - 2 * margin), (width - margin, margin))
    targets_y = ((0, margin), (margin, height - 2 * margin), (height - margin, margin))
    for (source_y, source_h), (target_y, target_h) in zip(rows, targets_y):
        for (source_x, source_w), (target_x, target_w) in zip(columns, targets_x):
            if min(source_w, source_h, target_w, target_h) <= 0:
                continue
            piece = image.subsurface((source_x, source_y, source_w, source_h))
            if piece.get_size() != (target_w, target_h):
                piece = pygame.transform.smoothscale(piece, (target_w, target_h))
            result.blit(piece, (target_x, target_y))
    return result
