import pygame

import assets as assets
import config as config
import settings as settings

CAPTION = "Username"


class TextBox(pygame.sprite.Sprite):
    """Username input drawn on a panel image.

    Editable only when opened from the start screen; when reached from the game
    screen it just shows the stored name. Accepted keystrokes save via
    `config.set_username`.
    """

    def __init__(self, text, editable, width=None):
        super().__init__()
        self.text = text
        self.editable = editable
        self.focused = False
        self._cursor = False
        self.width = width or settings.TEXTBOX_WIDTH
        self.font = pygame.font.Font(settings.FONT_FILE, settings.FONT_SIZE)
        self.caption_font = pygame.font.Font(
            settings.FONT_FILE, settings.CAPTION_FONT_SIZE
        )
        self._caption = self.caption_font.render(
            CAPTION, True, settings.CAPTION_COLOR
        )
        self._panel = pygame.transform.smoothscale(
            assets.load("panels", "banner.png"),
            (self.width, settings.TEXTBOX_HEIGHT),
        )
        self.image = pygame.Surface(self._panel.get_size(), pygame.SRCALPHA)
        self.rect = self.image.get_rect()
        self._redraw()

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.editable and self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.focused:
            self._on_key(event)

    def _on_key(self, event):
        if event.key == pygame.K_RETURN:
            self.focused = False
            self._redraw(False)
            return
        if event.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif len(self.text) < settings.MAX_USERNAME_LENGTH and event.unicode.isprintable():
            self.text += event.unicode
        else:
            return
        config.set_username(self.text)
        self._redraw()

    def update(self):
        if self.focused and self.editable:
            cursor = (pygame.time.get_ticks() // 500) % 2 == 0
        else:
            cursor = False
        if cursor != self._cursor:
            self._cursor = cursor
            self._redraw(cursor)

    def _redraw(self, cursor=False):
        self.image = self._panel.copy()
        inset = settings.TEXTBOX_INSET
        self.image.blit(self._caption, (inset, inset))
        shown = self.text
        if not shown and not self.editable:
            shown = "(not set)"
        if shown:
            color = (
                settings.TEXT_COLOR
                if self.editable
                else settings.DISABLED_TEXT_COLOR
            )
            value = self.font.render(shown, True, color)
            self.image.blit(value, (inset, inset + self._caption.get_height()))
            if cursor:
                pygame.draw.rect(
                    self.image,
                    settings.TEXT_COLOR,
                    (
                        inset + value.get_width() + 4,
                        inset + self._caption.get_height(),
                        3,
                        value.get_height(),
                    ),
                )