import pygame

import assets
import settings


class TextBox(pygame.sprite.Sprite):
    """A single-line dark cyberpunk text input."""

    def __init__(self, text="", caption="", editable=True, width=None,
                 max_length=None, on_change=None):
        super().__init__()
        self.width = width or settings.TEXTBOX_WIDTH
        self.text = text
        self.caption = caption
        self.editable = editable
        self.max_length = max_length
        self.on_change = on_change
        self.focused = False
        self.font = assets.font(settings.FONT_SIZE, unicode=True)
        self.caption_font = assets.font(settings.CAPTION_FONT_SIZE, unicode=True)
        self.image = pygame.Surface(
            (self.width, settings.TEXTBOX_HEIGHT), pygame.SRCALPHA
        )
        self.rect = self.image.get_rect()
        self._redraw()

    def set_editable(self, editable):
        self.editable = editable
        if not editable:
            self.focused = False
        self._redraw()

    def set_text(self, text):
        self.text = text
        self._redraw()

    def activate(self):
        """Focus the box so the user can type right away."""
        if self.editable:
            self.focused = True
            self._redraw(cursor=True)

    def arrange_content(self, area):
        self.rect.center = area.center

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.editable and self.rect.collidepoint(event.pos)
            self._redraw(cursor=self.focused)
        elif event.type == pygame.KEYDOWN and self.focused:
            self._on_key(event)

    def _on_key(self, event):
        if event.key == pygame.K_RETURN:
            self.focused = False
            self._redraw()
            return
        if event.key == pygame.K_BACKSPACE:
            if not self.text:
                return
            self.text = self.text[:-1]
        elif event.unicode and event.unicode.isprintable():
            if self.max_length is not None and len(self.text) >= self.max_length:
                return
            self.text += event.unicode
        else:
            return
        if self.on_change is not None:
            self.on_change(self.text)
        self._redraw()

    def update(self):
        if self.focused and self.editable:
            self._redraw(cursor=pygame.time.get_ticks() // 500 % 2 == 0)

    def _redraw(self, cursor=False):
        h = settings.TEXTBOX_HEIGHT
        self.image.fill((0, 0, 0, 0))
        bg = (20, 26, 46, 240) if self.focused else (14, 18, 32, 232)
        border = settings.NEON_CYAN if self.focused else (86, 102, 138)
        border_w = 2 if self.focused else 1
        pygame.draw.rect(self.image, bg, (0, 0, self.width, h), border_radius=10)
        pygame.draw.rect(self.image, border, (0, 0, self.width, h), width=border_w, border_radius=10)
        if self.caption:
            caption = self.caption_font.render(
                self.caption, True, settings.NEON_CYAN if self.focused else settings.CAPTION_COLOR
            )
            self.image.blit(
                caption, (settings.TEXTBOX_INSET, settings.TEXTBOX_INSET // 2)
            )
        if self.text:
            color = settings.TEXT_COLOR if self.editable else settings.DISABLED_TEXT_COLOR
            value = self.font.render(self.text, True, color)
        elif self.editable:
            value = self.font.render("", True, settings.TEXT_COLOR)
        else:
            value = self.font.render("(not set)", True, settings.DISABLED_TEXT_COLOR)
        value_rect = value.get_rect(
            midleft=(settings.TEXTBOX_INSET, h // 2 + 10)
        )
        self.image.blit(value, value_rect)
        if cursor and self.editable:
            pygame.draw.rect(
                self.image,
                settings.NEON_CYAN,
                (value_rect.right + 3, value_rect.top + 4, 3, value_rect.height - 8),
            )
