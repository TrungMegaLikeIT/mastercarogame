import pygame

import assets
import settings


class Label(pygame.sprite.Sprite):
    """Single-line text sprite drawn with the game font."""

    def __init__(self, text="", font_size=None, color=None, unicode=False):
        super().__init__()
        self.font = assets.font(font_size or settings.STATUS_FONT_SIZE, unicode=unicode)
        self.color = color or settings.STATUS_COLOR
        self.text = text
        self.image = self.font.render(text, True, self.color)
        self.rect = self.image.get_rect()

    def set_text(self, text, anchor="midleft"):
        if text == self.text:
            return
        pos = getattr(self.rect, anchor)
        self.text = text
        self.image = self.font.render(text, True, self.color)
        self.rect = self.image.get_rect(**{anchor: pos})
