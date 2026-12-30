"""Scrollable list of saved games, shown inside the Continue dialog."""
import pygame
import cyberUI

import assets
import settings
from gameRule import rule_by_key


def _format_date(saved_at):
    """Turn 'YYYY-MM-DD HH:MM:SS' into 'DD/MM/YYYY HH:MM'."""
    try:
        date, clock = saved_at.split(" ")
        year, month, day = date.split("-")
        return "%s/%s/%s %s" % (day, month, year, clock[:5])
    except (AttributeError, ValueError):
        return saved_at or ""


class FileListView(pygame.sprite.Sprite):
    """Rows of saved games with rename/delete actions, wheel and scrollbar."""

    def __init__(self, saves, on_open, on_rename, on_delete, width=540, height=360):
        super().__init__()
        self.saves = list(saves)
        self.on_open = on_open
        self.on_rename = on_rename
        self.on_delete = on_delete
        self.width = width
        self.height = height
        self.scroll = 0
        self._hover_row = None
        self._dragging = False
        self._drag_offset = 0
        self.name_font = assets.font(settings.FILE_NAME_FONT_SIZE, unicode=True)
        self.date_font = assets.font(settings.FILE_DATE_FONT_SIZE, unicode=True)
        self.rule_font = assets.font(settings.FILE_RULE_FONT_SIZE, unicode=True)
        self.action_font = assets.font(settings.ACTION_FONT_SIZE, unicode=True)
        self.image = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self.rect = self.image.get_rect()
        self._redraw()

    # -- geometry --------------------------------------------------------
    def arrange_content(self, area):
        if (self.width, self.height) != (area.width, area.height):
            self.width = area.width
            self.height = area.height
            self.image = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self.rect = self.image.get_rect(topleft=area.topleft)
        self._clamp()
        self._redraw()

    def content_height(self):
        return len(self.saves) * settings.FILE_ROW_HEIGHT

    def max_scroll(self):
        return max(0, self.content_height() - self.height)

    def _clamp(self):
        self.scroll = max(0, min(self.scroll, self.max_scroll()))

    def _row_rect(self, index):
        return pygame.Rect(
            0,
            index * settings.FILE_ROW_HEIGHT - self.scroll,
            self.width,
            settings.FILE_ROW_HEIGHT,
        )

    def _rename_rect(self, index):
        row = self._row_rect(index)
        return pygame.Rect(row.right - 220, row.top + 16, 96, 32)

    def _delete_rect(self, index):
        row = self._row_rect(index)
        return pygame.Rect(row.right - 112, row.top + 16, 96, 32)

    def _scrollbar_rect(self):
        return pygame.Rect(
            self.width - settings.SCROLLBAR_WIDTH - 4,
            4,
            settings.SCROLLBAR_WIDTH,
            self.height - 8,
        )

    def _thumb_rect(self):
        if self.max_scroll() <= 0 or self.content_height() <= 0:
            return None
        track = self._scrollbar_rect()
        thumb_height = max(
            24, int(track.height * self.height / self.content_height())
        )
        travel = track.height - thumb_height
        offset = int(travel * self.scroll / self.max_scroll())
        return pygame.Rect(track.x, track.y + offset, track.width, thumb_height)

    # -- events ----------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.MOUSEWHEEL:
            self.scroll -= event.y * settings.FILE_ROW_HEIGHT // 2
            self._clamp()
            self._redraw()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._on_press(event.pos)
        elif event.type == pygame.MOUSEMOTION and self._dragging:
            self._on_drag(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._dragging = False

    def _on_press(self, pos):
        if not self.rect.collidepoint(pos):
            return
        local = (pos[0] - self.rect.x, pos[1] - self.rect.y)
        thumb = self._thumb_rect()
        if thumb is not None and thumb.collidepoint(local):
            self._dragging = True
            self._drag_offset = local[1] - thumb.y
            return
        for index, save in enumerate(self.saves):
            row = self._row_rect(index)
            if not row.collidepoint(local):
                continue
            if self._rename_rect(index).collidepoint(local):
                self.on_rename(save["name"])
            elif self._delete_rect(index).collidepoint(local):
                self.on_delete(save["name"])
            else:
                self.on_open(save["name"])
            return

    def _on_drag(self, pos):
        track = self._scrollbar_rect()
        thumb = self._thumb_rect()
        if thumb is None:
            return
        travel = track.height - thumb.height
        if travel <= 0:
            return
        local_y = pos[1] - self.rect.y
        position = max(0, min(local_y - self._drag_offset - track.y, travel))
        self.scroll = int(self.max_scroll() * position / travel)
        self._clamp()
        self._redraw()

    def update(self):
        mouse = pygame.mouse.get_pos()
        hover = None
        if self.rect.collidepoint(mouse):
            local = (mouse[0] - self.rect.x, mouse[1] - self.rect.y)
            for index in range(len(self.saves)):
                if self._row_rect(index).collidepoint(local):
                    hover = index
                    break
        if hover != self._hover_row:
            self._hover_row = hover
            self._redraw()

    # -- drawing ---------------------------------------------------------
    def _redraw(self):
        self.image.fill((0, 0, 0, 0))
        for index, save in enumerate(self.saves):
            row = self._row_rect(index)
            if row.bottom <= 0 or row.top >= self.height:
                continue
            self._draw_row(index, save, row)
        self._draw_scrollbar()

    def _rule_label(self, save):
        """Tên luật chơi của ván cờ, hiển thị trong danh sách."""
        return rule_by_key(save.get("rule", "")).list_label

    def _draw_row(self, index, save, row):
        if index == self._hover_row:
            color = settings.LIST_ROW_HOVER_COLOR
        elif index % 2:
            color = settings.LIST_ROW_ALT_COLOR
        else:
            color = settings.LIST_ROW_COLOR
        pygame.draw.rect(
            self.image, color, (0, row.top, self.width, row.height - 2), border_radius=8
        )
        cyberUI.frame(self.image, pygame.Rect(0, row.top, self.width, row.height - 2),
                      settings.NEON_CYAN if index == self._hover_row else settings.NEON_VIOLET,
                      pygame.time.get_ticks() * 0.001, cut=10)
        name = self._fit(self.name_font, save.get("name", ""), 280)
        self.image.blit(
            self.name_font.render(name, True, settings.LIST_TEXT_COLOR),
            (16, row.top + 8),
        )
        date = self._fit(
            self.date_font, _format_date(save.get("saved_at", "")), 120
        )
        self.image.blit(
            self.date_font.render(date, True, settings.LIST_DATE_COLOR),
            (16, row.top + 38),
        )
        rule_text = self._fit(self.rule_font, self._rule_label(save), 170)
        rendered = self.rule_font.render(rule_text, True, settings.LIST_RULE_COLOR)
        self.image.blit(
            rendered, (row.right - 232 - rendered.get_width(), row.top + 38)
        )
        self._draw_action(
            self._rename_rect(index), "Rename", settings.ACTION_RENAME_COLOR
        )
        self._draw_action(
            self._delete_rect(index), "Delete", settings.ACTION_DELETE_COLOR
        )

    def _draw_action(self, rect, text, color):
        pygame.draw.rect(
            self.image, settings.ACTION_BUTTON_COLOR, rect, border_radius=8
        )
        label = self.action_font.render(text, True, color)
        self.image.blit(label, label.get_rect(center=rect.center))

    def _draw_scrollbar(self):
        thumb = self._thumb_rect()
        if thumb is None:
            return
        pygame.draw.rect(
            self.image, settings.ACTION_BUTTON_COLOR, thumb, border_radius=5
        )

    @staticmethod
    def _fit(font, text, max_width):
        if font.size(text)[0] <= max_width:
            return text
        while text and font.size(text + "\u2026")[0] > max_width:
            text = text[:-1]
        return text + "\u2026"
