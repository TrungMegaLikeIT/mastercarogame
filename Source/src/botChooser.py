"""Widget for picking an anime cyberpunk bot opponent or managing custom bots."""
import os

import pygame

import assets
import settings
from botRoster import delete_custom_bot, list_bots


class BotChooser(pygame.sprite.Sprite):
    """Scrollable list of bot cards with portrait thumbnail, name, Elo and rule."""

    ROW_HEIGHT = 74
    ROW_GAP = 8

    def __init__(self, on_choose, on_delete=None, rule_filter=None):
        super().__init__()
        self.on_choose = on_choose
        self.on_delete = on_delete
        self.rule_filter = rule_filter
        self.bots = self._filtered_bots()
        self.scroll = 0
        self._hover = -1
        self._thumb_cache = {}
        self.image = pygame.Surface((1, 1), pygame.SRCALPHA)
        self.rect = self.image.get_rect()

    def _filtered_bots(self):
        bots = list_bots()
        if self.rule_filter:
            bots = [b for b in bots if b.rule_key == self.rule_filter]
        return bots

    def reload(self):
        self.bots = self._filtered_bots()
        self.scroll = 0
        self._redraw()

    def arrange_content(self, content):
        self.rect = content.copy()
        self._redraw()

    def _row_rect(self, index):
        y = index * (self.ROW_HEIGHT + self.ROW_GAP) - self.scroll
        return pygame.Rect(0, y, max(1, self.rect.width), self.ROW_HEIGHT)

    def _delete_rect(self, index):
        row = self._row_rect(index)
        return pygame.Rect(row.right - 74, row.centery - 15, 64, 30)

    def _thumb(self, bot, size=50):
        path = bot.resolved_portrait_path()
        key = (str(path), size)
        if key in self._thumb_cache:
            return self._thumb_cache[key]
        surf = None
        if path is not None and os.path.isfile(path):
            try:
                loaded = pygame.image.load(str(path)).convert_alpha()
                surf = pygame.transform.smoothscale(loaded, (size, size))
            except pygame.error:
                surf = None
        if surf is None:
            surf = pygame.Surface((size, size), pygame.SRCALPHA)
            surf.fill((20, 24, 40))
            pygame.draw.circle(surf, bot.accent_color, (size // 2, size // 2), size // 3, 2)
            font = assets.font(22, unicode=True)
            glyph = font.render(bot.name[0].upper(), True, bot.accent_color)
            surf.blit(glyph, glyph.get_rect(center=(size // 2, size // 2)))
        self._thumb_cache[key] = surf
        return surf

    def handle_event(self, event):
        if event.type == pygame.MOUSEWHEEL:
            max_scroll = max(
                0,
                len(self.bots) * (self.ROW_HEIGHT + self.ROW_GAP) - self.rect.height,
            )
            self.scroll = max(0, min(max_scroll, self.scroll - event.y * 28))
            self._redraw()
            return
        if event.type == pygame.MOUSEMOTION:
            local = (event.pos[0] - self.rect.x, event.pos[1] - self.rect.y)
            hover = -1
            if self.rect.collidepoint(event.pos):
                for idx in range(len(self.bots)):
                    if self._row_rect(idx).collidepoint(local):
                        hover = idx
                        break
            if hover != self._hover:
                self._hover = hover
                self._redraw()
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not self.rect.collidepoint(event.pos):
                return
            local = (event.pos[0] - self.rect.x, event.pos[1] - self.rect.y)
            for idx, bot in enumerate(self.bots):
                if bot.custom and self._delete_rect(idx).collidepoint(local):
                    delete_custom_bot(bot.bot_id)
                    if self.on_delete is not None:
                        self.on_delete(bot)
                    else:
                        self.reload()
                    return
                if self._row_rect(idx).collidepoint(local):
                    self.on_choose(bot)
                    return

    def _redraw(self):
        w, h = max(1, self.rect.width), max(1, self.rect.height)
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        name_font = assets.font(20, unicode=True)
        meta_font = assets.font(14, unicode=True)
        for idx, bot in enumerate(self.bots):
            row = self._row_rect(idx)
            if row.bottom < 0 or row.top > h:
                continue
            bg = settings.BG_CARD_HOVER if idx == self._hover else settings.BG_CARD
            pygame.draw.rect(canvas, bg, row, border_radius=8)
            pygame.draw.rect(canvas, bot.accent_color, row, width=2 if idx == self._hover else 1, border_radius=8)
            canvas.blit(self._thumb(bot, 50), (row.x + 12, row.y + 12))
            name_surf = name_font.render(bot.name, True, settings.TEXT_COLOR)
            canvas.blit(name_surf, (row.x + 74, row.y + 12))
            meta = f"{bot.title}  •  ELO {bot.elo}  •  {bot.rule_key.upper()}  •  {bot.mode.upper()}"
            meta_surf = meta_font.render(meta, True, settings.CAPTION_COLOR)
            canvas.blit(meta_surf, (row.x + 74, row.y + 42))
            if bot.custom:
                drect = self._delete_rect(idx)
                pygame.draw.rect(canvas, (52, 22, 42), drect, border_radius=6)
                pygame.draw.rect(canvas, settings.NEON_MAGENTA, drect, width=1, border_radius=6)
                lbl = meta_font.render("Delete", True, settings.NEON_MAGENTA)
                canvas.blit(lbl, lbl.get_rect(center=drect.center))
        self.image = canvas
