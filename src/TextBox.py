import pygame

import assets
import settings


class TextBox(pygame.sprite.Sprite):
    """A single-line text input drawn on the banner panel."""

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
        self._panel = pygame.transform.smoothscale(
            assets.load("panels", "banner.png"),
            (self.width, settings.TEXTBOX_HEIGHT),
        )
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
            focused = self.editable and self.rect.collidepoint(event.pos)
            if focused != self.focused:
                self.focused = focused
                self._redraw(cursor=focused)
        elif event.type == pygame.KEYDOWN and self.focused:
            self._on_key(event)

    def _paste_text(self):
        try:
            clip = pygame.scrap.get_text() or ""
        except (pygame.error, AttributeError):
            return ""
        return "".join(ch for ch in clip if ch.isprintable() and ch not in "\r\n\t")

    def _on_key(self, event):
        if event.key == pygame.K_RETURN:
            self.focused = False
            self._redraw()
            return
        if event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
            pasted = self._paste_text()
            if not pasted:
                return
            if self.max_length is not None:
                pasted = pasted[: max(0, self.max_length - len(self.text))]
            if not pasted:
                return
            self.text += pasted
        elif event.key == pygame.K_BACKSPACE:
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
        self.image.blit(self._panel, (0, 0))
        if self.caption:
            caption = self.caption_font.render(
                self.caption, True, settings.CAPTION_COLOR
            )
            self.image.blit(
                caption, (settings.TEXTBOX_INSET, settings.TEXTBOX_INSET // 2)
            )
        if self.text:
            color = settings.TEXT_COLOR if self.editable else settings.DISABLED_TEXT_COLOR
            text = self.text
            if self.focused:
                available_width = self.width - 2 * settings.TEXTBOX_INSET
                while text and self.font.size(text)[0] > available_width:
                    text = text[1:]
            value = self.font.render(text, True, color)
        elif self.editable:
            value = self.font.render("", True, settings.TEXT_COLOR)
        else:
            value = self.font.render("(not set)", True, settings.DISABLED_TEXT_COLOR)
        value_rect = value.get_rect(
            midleft=(settings.TEXTBOX_INSET, settings.TEXTBOX_HEIGHT // 2 + 10)
        )
        self.image.blit(value, value_rect)
        if cursor and self.editable:
            pygame.draw.rect(
                self.image,
                settings.TEXT_COLOR,
                (value_rect.right + 2, value_rect.top + 4, 3, value_rect.height - 8),
            )
