import pygame

import assets as assets
import settings as settings


class Screen:
    """Base class for every screen: owns sprites, events, update and render."""

    def __init__(self):
        self.sprites = pygame.sprite.LayeredUpdates()
        self._laid_out_size = None
        self._background = None
        self._background_size = None

    def layout(self, surface):
        """(Re)position sprites whenever the surface size changes."""
        size = surface.get_size()
        if size != self._laid_out_size:
            self._laid_out_size = size
            self.arrange(surface)

    def arrange(self, surface):
        """Position this screen's sprites for the given surface."""

    def handle_event(self, event):
        for sprite in self.sprites:
            handler = getattr(sprite, "handle_event", None)
            if handler is not None:
                handler(event)

    def update(self):
        self.sprites.update()

    def render(self, surface):
        surface.blit(self.background(surface), (0, 0))
        self.sprites.draw(surface)

    def background(self, surface):
        """The menu background, scaled (and cached) for each surface size."""
        size = surface.get_size()
        if size != self._background_size:
            self._background = pygame.transform.smoothscale(
                assets.load("board", "board_bg.png"), size
            )
            self._background_size = size
        return self._background