"""Single-line text input with caret, selection, clipboard and undo."""
import pygame

import assets
import cyberUI
import settings

_CLIPBOARD = ""


def _clipboard_get():
    try:
        data = pygame.scrap.get(pygame.SCRAP_TEXT)
    except Exception:
        data = None
    if data:
        try:
            return data.decode("utf-8").replace("\x00", "")
        except UnicodeDecodeError:
            return ""
    return _CLIPBOARD


def _clipboard_set(text):
    global _CLIPBOARD
    _CLIPBOARD = text
    try:
        pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
    except Exception:
        pass


class TextBox(pygame.sprite.Sprite):
    """A single-line text input drawn on the banner panel."""

    def __init__(self, text="", caption="", editable=True, width=None,
                 max_length=None, on_change=None):
        super().__init__()
        self.width = width or settings.TEXTBOX_WIDTH
        self.caption = caption
        self.editable = editable
        self.max_length = max_length
        self.on_change = on_change
        self.focused = False
        self.text = ""
        self.caret = 0
        self.anchor = 0
        self._dragging = False
        self._repeat_key = None
        self._repeat_at = 0
        self._undo = []
        self._redo = []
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
        self.set_text(text)

    # -- public state ----------------------------------------------------
    def set_editable(self, editable):
        self.editable = editable
        if not editable:
            self.focused = False
            self._repeat_key = None
            self.anchor = self.caret
        self._redraw()

    def set_text(self, text):
        self.text = text
        self.caret = len(text)
        self.anchor = len(text)
        self._repeat_key = None
        self._redraw()

    def activate(self):
        """Focus the box so the user can type right away."""
        if self.editable:
            self.focused = True
            self.caret = len(self.text)
            self.anchor = self.caret
            self._redraw(cursor=True)

    def arrange_content(self, area):
        self.rect.center = area.center

    # -- events ----------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._on_mouse_down(event)
        elif event.type == pygame.MOUSEMOTION and self._dragging:
            self.caret = self._index_at(event.pos[0])
            self._redraw(cursor=True)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._dragging = False
        elif event.type == pygame.KEYDOWN and self.focused:
            self._on_key(event)
        elif event.type == pygame.KEYUP and event.key == self._repeat_key:
            self._repeat_key = None

    def _on_mouse_down(self, event):
        if not self.rect.collidepoint(event.pos):
            if self.focused:
                self.focused = False
                self._repeat_key = None
                self.anchor = self.caret
                self._redraw()
            return
        if not self.editable:
            self.focused = False
            self._repeat_key = None
            self._redraw()
            return
        self.focused = True
        index = self._index_at(event.pos[0])
        if getattr(event, "clicks", 1) > 1:
            self.anchor, self.caret = self._word_span(index)
            self._dragging = False
        elif getattr(event, "mod", 0) & pygame.KMOD_SHIFT:
            self.caret = index
            self._dragging = False
        else:
            self.anchor = self.caret = index
            self._dragging = True
        self._redraw(cursor=True)

    def _on_key(self, event):
        key = event.key
        mod = getattr(event, "mod", 0)
        shift = bool(mod & pygame.KMOD_SHIFT)
        if key == pygame.K_RETURN:
            self.focused = False
            self._repeat_key = None
            self.anchor = self.caret
            self._redraw()
            return
        if mod & pygame.KMOD_CTRL:
            match key:
                case pygame.K_z:
                    self.redo() if shift else self.undo()
                case pygame.K_y:
                    self.redo()
                case pygame.K_a:
                    self.anchor = 0
                    self.caret = len(self.text)
                    self._redraw(cursor=True)
                case pygame.K_c:
                    self.copy()
                case pygame.K_x:
                    self.cut()
                case pygame.K_v:
                    self.paste()
                case pygame.K_BACKSPACE:
                    self.delete_word_back()
                case pygame.K_DELETE:
                    self.delete_word_forward()
                case pygame.K_LEFT:
                    self.move_word(-1, shift)
                case pygame.K_RIGHT:
                    self.move_word(1, shift)
                case pygame.K_HOME:
                    self.move_to(0, shift)
                case pygame.K_END:
                    self.move_to(len(self.text), shift)
            return

        match key:
            case pygame.K_LEFT:
                self.move_caret(-1, shift)
            case pygame.K_RIGHT:
                self.move_caret(1, shift)
            case pygame.K_HOME:
                self.move_to(0, shift)
            case pygame.K_END:
                self.move_to(len(self.text), shift)
            case pygame.K_BACKSPACE:
                if self.backspace():
                    self._start_repeat(key)
            case pygame.K_DELETE:
                if self.delete_forward():
                    self._start_repeat(key)
            case pygame.K_TAB:
                self._insert(" " * settings.TAB_SPACES)
        if event.unicode and event.unicode.isprintable(): # unicode not work so much
            self._insert(event.unicode)

    # -- caret and selection ---------------------------------------------
    def _selection(self):
        start = min(self.caret, self.anchor)
        end = max(self.caret, self.anchor)
        return (start, end) if start != end else None

    @staticmethod
    def _word_start(text, position):
        while position > 0 and text[position - 1].isspace():
            position -= 1
        while position > 0 and not text[position - 1].isspace():
            position -= 1
        return position

    @staticmethod
    def _word_end(text, position):
        while position < len(text) and not text[position].isspace():
            position += 1
        while position < len(text) and text[position].isspace():
            position += 1
        return position

    def _word_span(self, position):
        start = position
        while start > 0 and not self.text[start - 1].isspace():
            start -= 1
        end = position
        while end < len(self.text) and not self.text[end].isspace():
            end += 1
        return start, end

    def _set_caret(self, position, extend):
        position = max(0, min(len(self.text), position))
        if not extend:
            self.anchor = position
        self.caret = position
        self._redraw(cursor=True)

    def move_caret(self, delta, extend=False):
        span = self._selection()
        if span and not extend:
            self._set_caret(span[0] if delta < 0 else span[1], False)
            return
        self._set_caret(self.caret + delta, extend)

    def move_word(self, direction, extend=False):
        span = self._selection()
        if span and not extend:
            self._set_caret(span[0] if direction < 0 else span[1], False)
            return
        if direction < 0:
            self._set_caret(self._word_start(self.text, self.caret), extend)
        else:
            self._set_caret(self._word_end(self.text, self.caret), extend)

    def move_to(self, position, extend=False):
        self._set_caret(position, extend)

    # -- editing ---------------------------------------------------------
    def _push_undo(self):
        self._undo.append((self.text, self.caret, self.anchor))
        if len(self._undo) > settings.UNDO_LIMIT:
            self._undo.pop(0)
        self._redo.clear()

    def _restore(self, snapshot):
        self.text, self.caret, self.anchor = snapshot
        self._notify()

    def undo(self):
        if not self._undo:
            return
        self._redo.append((self.text, self.caret, self.anchor))
        self._restore(self._undo.pop())

    def redo(self):
        if not self._redo:
            return
        self._undo.append((self.text, self.caret, self.anchor))
        self._restore(self._redo.pop())

    def _insert(self, chunk):
        if not chunk:
            return
        if self.max_length is not None:
            room = self.max_length - len(self.text)
            if room <= 0:
                return
            chunk = chunk[:room]
        if not chunk:
            return
        start, end = self._selection() or (self.caret, self.caret)
        self._push_undo()
        self.text = self.text[:start] + chunk + self.text[end:]
        self.caret = start + len(chunk)
        self.anchor = self.caret
        self._notify()

    def _delete_range(self, start, end):
        if start >= end:
            return
        self._push_undo()
        self.text = self.text[:start] + self.text[end:]
        self.caret = start
        self.anchor = start
        self._notify()

    def backspace(self):
        span = self._selection()
        if span:
            self._delete_range(*span)
            return True
        if self.caret == 0:
            return False
        self._delete_range(self.caret - 1, self.caret)
        return True

    def delete_forward(self):
        span = self._selection()
        if span:
            self._delete_range(*span)
            return True
        if self.caret >= len(self.text):
            return False
        self._delete_range(self.caret, self.caret + 1)
        return True

    def delete_word_back(self):
        span = self._selection()
        if span:
            self._delete_range(*span)
            return True
        start = self._word_start(self.text, self.caret)
        if start == self.caret:
            return False
        self._delete_range(start, self.caret)
        return True

    def delete_word_forward(self):
        span = self._selection()
        if span:
            self._delete_range(*span)
            return True
        end = self._word_end(self.text, self.caret)
        if end == self.caret:
            return False
        self._delete_range(self.caret, end)
        return True

    # -- clipboard -------------------------------------------------------
    def copy(self):
        span = self._selection()
        _clipboard_set(self.text[span[0]:span[1]] if span else self.text)

    def cut(self):
        span = self._selection()
        if span:
            _clipboard_set(self.text[span[0]:span[1]])
            self._delete_range(*span)
            return
        _clipboard_set(self.text)
        if self.text:
            self._push_undo()
            self.text = ""
            self.caret = 0
            self.anchor = 0
            self._notify()

    def paste(self):
        text = _clipboard_get()
        if not text:
            return
        cleaned = "".join(
            character if character.isprintable() and character != "\t" else " "
            for character in text
        )
        self._insert(cleaned)

    # -- key repeat ------------------------------------------------------
    def _start_repeat(self, key):
        self._repeat_key = key
        self._repeat_at = pygame.time.get_ticks() + settings.REPEAT_DELAY_MS

    def _repeat(self, now):
        if self._repeat_key is None or now < self._repeat_at:
            return
        if self._repeat_key == pygame.K_BACKSPACE:
            removed = self.backspace()
        else:
            removed = self.delete_forward()
        if not removed:
            self._repeat_key = None
            return
        self._repeat_at = now + settings.REPEAT_INTERVAL_MS

    def update(self, now=None):
        if not (self.focused and self.editable):
            return
        now = pygame.time.get_ticks() if now is None else now
        self._repeat(now)
        self._redraw(cursor=now // settings.CARET_BLINK_MS % 2 == 0)

    def _notify(self):
        if self.on_change is not None:
            self.on_change(self.text)
        self._redraw(cursor=True)

    # -- drawing ---------------------------------------------------------
    def _scroll_offset(self):
        area = self.width - 2 * settings.TEXTBOX_INSET
        caret_x = self.font.size(self.text[:self.caret])[0]
        if caret_x <= area - 4:
            return 0
        return caret_x - area + 4

    def _index_at(self, x):
        origin = self.rect.left + settings.TEXTBOX_INSET - self._scroll_offset()
        target = x - origin
        index = 0
        for position in range(1, len(self.text) + 1):
            before = self.font.size(self.text[:position - 1])[0]
            after = self.font.size(self.text[:position])[0]
            if target >= (before + after) / 2:
                index = position
            else:
                break
        return index

    def _redraw(self, cursor=False):
        self.image.blit(self._panel, (0, 0))
        cyberUI.frame(self.image, self.image.get_rect(),
                      settings.NEON_CYAN if self.editable else settings.NEON_VIOLET,
                      pygame.time.get_ticks() * 0.001)
        if self.caption:
            caption = self.caption_font.render(
                self.caption, True, settings.TEXTBOX_TEXT_COLOR
            )
            self.image.blit(
                caption, (settings.TEXTBOX_INSET, settings.TEXTBOX_INSET // 2)
            )
        center_y = settings.TEXTBOX_HEIGHT // 2 + 10
        area = pygame.Rect(
            settings.TEXTBOX_INSET,
            0,
            self.width - 2 * settings.TEXTBOX_INSET,
            settings.TEXTBOX_HEIGHT,
        )
        self.image.set_clip(area)
        if not self.editable and not self.text:
            value = self.font.render("(not set)", True, settings.DISABLED_TEXT_COLOR)
            self.image.blit(
                value, value.get_rect(midleft=(settings.TEXTBOX_INSET, center_y))
            )
            self.image.set_clip(None)
            return
        offset = self._scroll_offset()
        span = self._selection()
        if span and self.focused and self.editable:
            x1 = settings.TEXTBOX_INSET + self.font.size(self.text[:span[0]])[0] - offset
            x2 = settings.TEXTBOX_INSET + self.font.size(self.text[:span[1]])[0] - offset
            height = self.font.get_height()
            selection_rect = pygame.Rect(
                x1, center_y - height // 2, max(2, x2 - x1), height
            )
            overlay = pygame.Surface(selection_rect.size, pygame.SRCALPHA)
            overlay.fill(settings.SELECTION_COLOR)
            self.image.blit(overlay, selection_rect.topleft)
        if self.text:
            color = (
                settings.TEXTBOX_TEXT_COLOR
                if self.editable
                else settings.DISABLED_TEXT_COLOR
            )
            value = self.font.render(self.text, True, color)
            self.image.blit(
                value,
                (settings.TEXTBOX_INSET - offset, center_y - value.get_height() // 2),
            )
        if cursor and self.editable and self.focused:
            caret_x = (
                settings.TEXTBOX_INSET
                + self.font.size(self.text[:self.caret])[0]
                - offset
            )
            height = self.font.get_height()
            pygame.draw.rect(
                self.image,
                settings.TEXTBOX_TEXT_COLOR,
                (caret_x, center_y - height // 2 + 2, 2, height - 4),
            )
        self.image.set_clip(None)
