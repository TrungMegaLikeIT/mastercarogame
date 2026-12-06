import pygame

from core import assets
from core import settings


class Label(pygame.sprite.Sprite):
    """Single-line text sprite drawn with the game font."""

    def __init__(self, text="", font_size=None, color=None):
        super().__init__()
        self.font = assets.font(font_size or settings.STATUS_FONT_SIZE)
        self.color = color or settings.STATUS_COLOR
        self.text = text
        self.image = self.font.render(text, True, self.color)
        self.rect = self.image.get_rect()

    def set_text(self, text):
        if text == self.text:
            return
        anchor = self.rect.midleft
        self.text = text
        self.image = self.font.render(text, True, self.color)
        self.rect = self.image.get_rect(midleft=anchor)
