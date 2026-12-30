"""Dedicated Choose Bot screen: pick an anime opponent card or add a custom bot."""
import os

import pygame

import assets
import settings
from botRoster import bots_for_rule, list_bots
from Button import Button
from screen import Screen


class _BotCardGrid(pygame.sprite.Sprite):
    """Grid of anime bot cards with portrait, Elo badge, rule, and hover glow."""

    CARD_W = 240
    CARD_H = 320
    GAP = 24

    def __init__(self, on_choose, rule_key=None):
        super().__init__()
        self.on_choose = on_choose
        self.rule_key = rule_key
        self.bots = []
        self._hover = -1
        self._glow = []
        self._portrait_cache = {}
        self.image = pygame.Surface((1, 1), pygame.SRCALPHA)
        self.rect = self.image.get_rect()
        self.reload(rule_key)

    def reload(self, rule_key=None):
        if rule_key is not None:
            self.rule_key = rule_key
        if self.rule_key:
            self.bots = bots_for_rule(self.rule_key)
        else:
            self.bots = list_bots()
        self._glow = [0.0] * len(self.bots)
        self._hover = -1
        self._redraw()

    def arrange_for(self, width, height):
        count = max(1, min(4, len(self.bots)))
        total_w = count * self.CARD_W + (count - 1) * self.GAP
        rows = max(1, (len(self.bots) + 3) // 4)
        total_h = rows * self.CARD_H + (rows - 1) * self.GAP
        self.rect = pygame.Rect(
            (width - total_w) // 2,
            max(115, (height - total_h) // 2 - 10),
            total_w,
            total_h,
        )
        self._redraw()

    def _card_rect(self, index):
        col = index % 4
        row = index // 4
        return pygame.Rect(
            col * (self.CARD_W + self.GAP),
            row * (self.CARD_H + self.GAP),
            self.CARD_W,
            self.CARD_H,
        )

    def _portrait(self, bot, size=184):
        path = bot.resolved_portrait_path()
        key = (str(path), size)
        if key in self._portrait_cache:
            return self._portrait_cache[key]
        surf = None
        if path is not None and os.path.isfile(path):
            try:
                loaded = pygame.image.load(str(path)).convert_alpha()
                surf = pygame.transform.smoothscale(loaded, (size, size))
            except pygame.error:
                surf = None
        if surf is None:
            surf = pygame.Surface((size, size), pygame.SRCALPHA)
            surf.fill((18, 22, 38))
            pygame.draw.circle(surf, bot.accent_color, (size // 2, size // 2), size // 3, 2)
            font = assets.font(54, unicode=True)
            glyph = font.render(bot.name[0].upper(), True, bot.accent_color)
            surf.blit(glyph, glyph.get_rect(center=(size // 2, size // 2)))
        self._portrait_cache[key] = surf
        return surf

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not self.rect.collidepoint(event.pos):
                return
            local = (event.pos[0] - self.rect.x, event.pos[1] - self.rect.y)
            for idx, bot in enumerate(self.bots):
                if self._card_rect(idx).collidepoint(local):
                    self.on_choose(bot)
                    return

    def update(self):
        pos = pygame.mouse.get_pos()
        local = (pos[0] - self.rect.x, pos[1] - self.rect.y)
        hover = -1
        if self.rect.collidepoint(pos):
            for idx in range(len(self.bots)):
                if self._card_rect(idx).collidepoint(local):
                    hover = idx
                    break
        changed = hover != self._hover
        self._hover = hover
        for idx in range(len(self._glow)):
            target = 1.0 if idx == hover else 0.0
            prev = self._glow[idx]
            nxt = prev + (target - prev) * 0.18
            if abs(nxt - prev) > 0.005:
                self._glow[idx] = nxt
                changed = True
        if changed:
            self._redraw()

    def _redraw(self):
        w, h = max(1, self.rect.width), max(1, self.rect.height)
        canvas = pygame.Surface((w, h), pygame.SRCALPHA)
        name_font = assets.font(20, unicode=True)
        title_font = assets.font(14, unicode=True)
        badge_font = assets.font(13, unicode=True)
        for idx, bot in enumerate(self.bots):
            rect = self._card_rect(idx)
            glow = self._glow[idx] if idx < len(self._glow) else 0.0
            accent = bot.accent_color
            lift = int(glow * 5)
            card = pygame.Rect(rect.x, rect.y - lift, rect.width, rect.height)
            if card.top < 0:
                card.top = 0

            # Subtle outer shadow
            pygame.draw.rect(canvas, (4, 6, 14, 150), card.move(0, 6), border_radius=12)
            bg = (
                int(16 + 14 * glow),
                int(20 + 16 * glow),
                int(36 + 22 * glow),
                240,
            )
            pygame.draw.rect(canvas, bg, card, border_radius=12)
            pygame.draw.rect(canvas, accent, card, width=2 if glow > 0.25 else 1, border_radius=12)

            # Portrait
            p_size = 184
            px = card.centerx - p_size // 2
            py = card.y + 18
            canvas.blit(self._portrait(bot, p_size), (px, py))
            pygame.draw.rect(canvas, accent, (px, py, p_size, p_size), width=2, border_radius=8)

            # Name & title
            name = name_font.render(bot.name, True, settings.TEXT_COLOR)
            canvas.blit(name, name.get_rect(center=(card.centerx, py + p_size + 26)))
            title = title_font.render(bot.title, True, settings.CAPTION_COLOR)
            canvas.blit(title, title.get_rect(center=(card.centerx, py + p_size + 48)))

            # Elo & Rule pill
            rule_txt = "VN" if bot.rule_key == "vietnam" else "STD"
            pill_txt = f"ELO {bot.elo}  •  {rule_txt}  •  {bot.mode.upper()}"
            pill = badge_font.render(pill_txt, True, accent)
            pill_rect = pygame.Rect(0, 0, pill.get_width() + 20, 26)
            pill_rect.center = (card.centerx, py + p_size + 80)
            pygame.draw.rect(canvas, (*accent, 34), pill_rect, border_radius=13)
            pygame.draw.rect(canvas, accent, pill_rect, width=1, border_radius=13)
            canvas.blit(pill, pill.get_rect(center=pill_rect.center))
        self.image = canvas


class BotScreen(Screen):
    """Choose an anime cyberpunk AI opponent directly — no redundant dialogs."""

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.cards = _BotCardGrid(on_choose=flow.start_vs_bot)
        self.add_button = Button(
            "Add Bot",
            flow.open_add_bot,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="red",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.back_button = Button(
            "Back",
            flow.choose_mode,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="grey",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.title_font = assets.font(34, unicode=True)
        self.subtitle_font = assets.font(16, unicode=True)
        self.sprites.add(self.cards, self.add_button, self.back_button)

    def refresh(self, rule_key=None):
        if rule_key is None:
            rule_key = getattr(self.flow, "bot_rule_key", None)
        self.cards.reload(rule_key)
        self._laid_out_size = None

    def arrange(self, surface):
        w, h = surface.get_size()
        self.cards.arrange_for(w, h)
        self.back_button.rect.topleft = (settings.BUTTON_MARGIN, settings.BUTTON_MARGIN)
        self.add_button.rect.topright = (w - settings.BUTTON_MARGIN, settings.BUTTON_MARGIN)

    def render(self, surface):
        super().render(surface)
        rule_key = self.cards.rule_key or ""
        rule_name = "Luật Việt Nam" if rule_key == "vietnam" else "Normal"
        title = self.title_font.render("CHOOSE YOUR OPPONENT", True, settings.NEON_CYAN)
        surface.blit(title, title.get_rect(center=(surface.get_width() // 2, 46)))
        sub = self.subtitle_font.render(
            f"Rule: {rule_name}  •  Click a portrait to start",
            True,
            settings.CAPTION_COLOR,
        )
        surface.blit(sub, sub.get_rect(center=(surface.get_width() // 2, 82)))
