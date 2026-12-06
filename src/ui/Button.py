import pygame

from core import assets
from core import settings


def _text_color(image):
    """Pick a dark or light label color so it reads on any button color."""
    brightness = 0.0
    count = 0
    width, height = image.get_size()
    for y in range(0, height, max(1, height // 8)):
        for x in range(0, width, max(1, width // 8)):
            red, green, blue, alpha = image.get_at((x, y))
            if alpha > 128:
                brightness += 0.299 * red + 0.587 * green + 0.114 * blue
                count += 1
    if count and brightness / count > 140:
        return (25, 25, 30)
    return (250, 250, 250)


class Button(pygame.sprite.Sprite):
    """Clickable sprite: a 9-sliced asset background with a runtime label."""

    def __init__(self, text, on_click, width=None, height=None,
                 color=None, style="flat", font_size=None, unicode=False):
        super().__init__()
        self.text = text
        self.on_click = on_click
        self.width = width or settings.BUTTON_WIDTH
        self.height = height or settings.BUTTON_HEIGHT
        self.color = color or settings.BUTTON_COLOR
        self.style = style
        self.font_size = font_size or settings.FONT_SIZE
        self.unicode = unicode
        self.enabled = True
        self.normal_image = self._build_image()
        self.hover_image = self._brighten(self.normal_image)
        self.disabled_image = self._dim(self.normal_image)
        self.image = self.normal_image
        self.rect = self.image.get_rect()

    def _build_image(self):
        frame = assets.nine_slice(
            assets.load("ui", "buttons", f"{self.color}_{self.style}.png"),
            (self.width, self.height),
            settings.NINE_SLICE_MARGIN,
        )
        font = assets.font(self.font_size, self.unicode)
        label = font.render(self._fit_text(font), True, _text_color(frame))
        frame.blit(label, label.get_rect(center=(self.width // 2, self.height // 2)))
        return frame

    def _fit_text(self, font):
        """Shorten the label with an ellipsis when it is wider than the button."""
        max_width = self.width - 2 * settings.NINE_SLICE_MARGIN
        if font.size(self.text)[0] <= max_width:
            return self.text
        text = self.text
        while text and font.size(text + "\u2026")[0] > max_width:
            text = text[:-1]
        return text + "\u2026"

    def _brighten(self, image):
        result = image.copy()
        result.fill((settings.HOVER_BRIGHTNESS,) * 3, special_flags=pygame.BLEND_RGB_ADD)
        return result

    def _dim(self, image):
        result = image.copy()
        result.fill((150, 150, 150, 255), special_flags=pygame.BLEND_RGBA_MULT)
        return result

    def set_text(self, text):
        self.text = text
        self.normal_image = self._build_image()
        self.hover_image = self._brighten(self.normal_image)
        self.disabled_image = self._dim(self.normal_image)
        self.image = self.normal_image

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.image = self.normal_image if enabled else self.disabled_image

    def handle_event(self, event):
        if (
            self.enabled
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        ):
            self.on_click()

    def update(self):
        if not self.enabled:
            self.image = self.disabled_image
        elif self.rect.collidepoint(pygame.mouse.get_pos()):
            self.image = self.hover_image
        else:
            self.image = self.normal_image