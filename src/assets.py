"""Loads (and caches) the image assets from the caro pack.

The pack lives in `caro/caro-assets` (see the LICENSE files inside it); nothing
is drawn procedurally any more, the whole game is textured from these files.
"""
import os

import pygame

ASSETS_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "caro", "caro-assets"
)
_images = {}


def load(*path):
    """Return an RGBA surface for the asset at `path`, loading it once."""
    key = os.path.join(*path)
    if key not in _images:
        _images[key] = pygame.image.load(
            os.path.join(ASSETS_DIR, *path)
        ).convert_alpha()
    return _images[key]