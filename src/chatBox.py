from collections import deque

import pygame

import assets
import settings
from Button import Button
from TextBox import TextBox


class ChatBox(pygame.sprite.Sprite):
    """Recent online messages and a composer shared across rematches."""

    def __init__(self, send_chat):
        super().__init__()
        self.send_chat = send_chat
        self.font = assets.font(settings.SMALL_FONT_SIZE, unicode=True)
        self.lines = deque(maxlen=settings.CHAT_HISTORY_LINES)
        self.scroll = 0
        self.image = pygame.Surface(
            (
                settings.CHAT_WIDTH,
                settings.BOARD_ROWS * settings.BOARD_CELL_SIZE
                - settings.REMATCH_BUTTON_HEIGHT - settings.CHAT_GAP,
            ),
            pygame.SRCALPHA,
        )
        self.rect = self.image.get_rect()
        self.panel = pygame.transform.smoothscale(
            assets.load("panels", "dialog.png"), self.rect.size
        )
        padding = settings.CHAT_PADDING
        self.input = TextBox(
            caption="Message",
            width=self.rect.width - 2 * padding,
            max_length=settings.CHAT_MAX_LENGTH,
        )
        self.send_button = Button(
            "Send", self._submit,
            width=settings.CHAT_SEND_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            font_size=settings.SMALL_FONT_SIZE,
            color="blue",
        )
        self.line_height = self.font.get_linesize()
        self.composer_top = (
            self.rect.height - padding - self.send_button.rect.height
            - settings.CHAT_GAP - self.input.rect.height
        )
        self.visible_lines = (self.composer_top - 2 * padding) // self.line_height - 1

    def reset(self):
        self.lines.clear()
        self.scroll = 0
        self.input.set_text("")
        self.input.focused = False

    def set_connected(self, connected):
        self.input.set_editable(connected)
        self.send_button.set_enabled(connected)

    def arrange(self, position):
        self.rect.topleft = position
        self.input.rect.topleft = (
            self.rect.left + settings.CHAT_PADDING,
            self.rect.top + self.composer_top,
        )
        self.send_button.rect.bottomright = (
            self.rect.right - settings.CHAT_PADDING,
            self.rect.bottom - settings.CHAT_PADDING,
        )

    def add_message(self, sender, text):
        width = self.rect.width - 2 * settings.CHAT_PADDING
        line = ""
        for char in f"{sender[:settings.MAX_USERNAME_LENGTH]}: {text}":
            if self.font.size(line + char)[0] > width:
                self.lines.append(line)
                line = ""
                if self.scroll:
                    self.scroll += 1
            line += char
        self.lines.append(line)
        if self.scroll:
            self.scroll = min(self.scroll + 1, max(0, len(self.lines) - self.visible_lines))

    def _submit(self):
        text = self.input.text.strip()
        if text and self.send_chat(text):
            self.add_message("You", text)
            self.input.set_text("")
            self.scroll = 0

    def handle_event(self, event):
        if event.type == pygame.MOUSEWHEEL and self.rect.collidepoint(pygame.mouse.get_pos()):
            self.scroll = max(0, min(self.scroll + event.y, len(self.lines) - self.visible_lines))
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.input.focused:
                self._submit()
        else:
            self.input.handle_event(event)
            self.send_button.handle_event(event)

    def update(self):
        self.input.update()
        self.send_button.update()
        self.image.fill((0, 0, 0, 0))
        self.image.blit(self.panel, (0, 0))
        padding = settings.CHAT_PADDING
        y = padding
        end = len(self.lines) - self.scroll
        for text in ["Chat", *list(self.lines)[max(0, end - self.visible_lines):end]]:
            self.image.blit(self.font.render(text, True, settings.DIALOG_TITLE_COLOR), (padding, y))
            y += self.line_height
        for widget in (self.input, self.send_button):
            self.image.blit(widget.image, (widget.rect.x - self.rect.x, widget.rect.y - self.rect.y))
