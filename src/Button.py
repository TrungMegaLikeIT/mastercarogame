import pygame

import assets as assets
import settings as settings


class Button(pygame.sprite.Sprite):
    """A button image (its label is baked into the asset), brightened on hover."""

    def __init__(self, image_name, on_click):
        super().__init__()
        self.image_name = image_name
        self.on_click = on_click
        self.normal_image = assets.load("ui", self.image_name).copy()
        self.hover_image = self.normal_image.copy()
        self.hover_image.fill(
            (settings.HOVER_BRIGHTNESS,) * 3, special_flags=pygame.BLEND_ADD
        )
        self.image = self.normal_image
        self.rect = self.image.get_rect()

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.on_click()

    def update(self):
        hovering = self.rect.collidepoint(pygame.mouse.get_pos())
        self.image = self.hover_image if hovering else self.normal_image