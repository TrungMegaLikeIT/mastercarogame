"""Anime cyberpunk bot portrait panel, live eval bar, and evaluation-triggered dialogue."""
import os

import pygame

import assets
import settings
from botRoster import pick_line


def _wrap_text(font, text, max_width, max_lines=3):
    """Word-wrap text into at most `max_lines` lines fitting `max_width`."""
    words = text.split()
    lines = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if font.size(trial)[0] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
            if len(lines) == max_lines - 1:
                break
    if current:
        lines.append(current)
    return lines[:max_lines]


class BotDialogueController:
    """Decides when the active bot speaks based on move cadence and eval spikes."""

    def __init__(self):
        self.prev_eval = 0.0
        self.last_spoken_move = -999

    def reset(self, bot):
        self.prev_eval = 0.0
        self.last_spoken_move = 0
        return pick_line(bot.personality, "start")

    def on_game_over(self, bot, outcome):
        # outcome: "bot_win", "player_win", or "draw"
        return pick_line(bot.personality, outcome)

    def on_eval(self, bot, move_count, bot_eval):
        """Return a new dialogue line if a spike happened or interval elapsed, else None.

        `bot_eval` is in [-1.0, 1.0] from the BOT's perspective (+1 = bot winning).
        """
        delta = bot_eval - self.prev_eval
        self.prev_eval = bot_eval
        is_spike = abs(delta) >= settings.EVAL_SPIKE_THRESHOLD
        due = (move_count - self.last_spoken_move) >= settings.EVAL_LINE_INTERVAL
        if not is_spike and not due:
            return None
        self.last_spoken_move = move_count
        if is_spike:
            key = "spike_for_bot" if delta > 0 else "spike_for_player"
        elif bot_eval >= 0.55:
            key = "bot_big_lead"
        elif bot_eval >= 0.18:
            key = "bot_ahead"
        elif bot_eval <= -0.55:
            key = "player_big_lead"
        elif bot_eval <= -0.18:
            key = "player_ahead"
        else:
            key = "even"
        return pick_line(bot.personality, key)


class BotPortraitPanel(pygame.sprite.Sprite):
    """Dark cyberpunk side card: portrait, name, Elo badge, eval bar, dialogue box."""

    def __init__(self, width=None, height=None):
        super().__init__()
        self.width = width or settings.BOT_PANEL_WIDTH
        self.height = height or settings.BOT_PANEL_HEIGHT
        self.bot = None
        self.eval_value = 0.0  # from bot perspective [-1, 1]
        self.dialogue = ""
        self._portrait_cache = {}
        self.image = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self.rect = self.image.get_rect()
        self._redraw()

    def set_bot(self, bot, dialogue=""):
        self.bot = bot
        self.eval_value = 0.0
        self.dialogue = dialogue
        self._redraw()

    def set_eval(self, value, dialogue=None):
        self.eval_value = max(-1.0, min(1.0, float(value)))
        if dialogue is not None:
            self.dialogue = dialogue
        self._redraw()

    def set_dialogue(self, text):
        self.dialogue = text
        self._redraw()

    def _load_portrait(self, bot, size):
        path = bot.resolved_portrait_path() if bot is not None else None
        key = (str(path), size)
        if key in self._portrait_cache:
            return self._portrait_cache[key]
        surface = None
        if path is not None and os.path.isfile(path):
            try:
                loaded = pygame.image.load(str(path)).convert_alpha()
                surface = pygame.transform.smoothscale(loaded, (size, size))
            except pygame.error:
                surface = None
        if surface is None:
            surface = self._placeholder_portrait(bot, size)
        self._portrait_cache[key] = surface
        return surface

    def _placeholder_portrait(self, bot, size):
        accent = bot.accent_color if bot else settings.NEON_CYAN
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        surf.fill((18, 20, 34))
        # Minimal geometric silhouette + monogram
        pygame.draw.circle(surf, (*accent, 45), (size // 2, size // 2), size // 3)
        pygame.draw.circle(surf, accent, (size // 2, size // 2), size // 3, 2)
        letter = (bot.name[0].upper() if bot and bot.name else "?")
        font = assets.font(size // 2, unicode=True)
        glyph = font.render(letter, True, accent)
        surf.blit(glyph, glyph.get_rect(center=(size // 2, size // 2)))
        return surf

    def _redraw(self):
        img = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        if self.bot is None:
            self.image = img
            return
        accent = self.bot.accent_color
        # Panel background + neon border
        pygame.draw.rect(img, (13, 16, 28, 235), (0, 0, self.width, self.height), border_radius=12)
        pygame.draw.rect(img, accent, (0, 0, self.width, self.height), width=2, border_radius=12)
        # Subtle top glow strip
        pygame.draw.rect(img, (*accent, 180), (14, 0, self.width - 28, 3))

        pad = 14
        p_size = 92
        portrait = self._load_portrait(self.bot, p_size)
        img.blit(portrait, (pad, pad))
        pygame.draw.rect(img, accent, (pad, pad, p_size, p_size), width=2, border_radius=6)

        # Name, title, Elo badge
        text_x = pad + p_size + 12
        name_font = assets.font(18, unicode=True)
        small_font = assets.font(14, unicode=True)
        name_surf = name_font.render(self.bot.name, True, settings.TEXT_COLOR)
        img.blit(name_surf, (text_x, pad + 2))
        title_surf = small_font.render(self.bot.title, True, settings.CAPTION_COLOR)
        img.blit(title_surf, (text_x, pad + 28))

        badge_text = f"ELO {self.bot.elo}"
        badge_font = assets.font(14, unicode=True)
        badge_surf = badge_font.render(badge_text, True, accent)
        badge_rect = pygame.Rect(text_x, pad + 56, badge_surf.get_width() + 16, 24)
        pygame.draw.rect(img, (*accent, 35), badge_rect, border_radius=6)
        pygame.draw.rect(img, accent, badge_rect, width=1, border_radius=6)
        img.blit(badge_surf, badge_surf.get_rect(center=badge_rect.center))

        # Live eval bar (left = Player X cyan, right = Bot O magenta/accent)
        bar_y = pad + p_size + 14
        bar_w = self.width - 2 * pad
        bar_h = 12
        pygame.draw.rect(img, (28, 32, 48), (pad, bar_y, bar_w, bar_h), border_radius=6)
        # Convert bot_eval [-1, 1] to bot share [0, 1]
        bot_share = (self.eval_value + 1.0) / 2.0
        player_w = int(bar_w * (1.0 - bot_share))
        if player_w > 0:
            pygame.draw.rect(img, settings.NEON_CYAN, (pad, bar_y, player_w, bar_h), border_radius=6)
        if bar_w - player_w > 0:
            pygame.draw.rect(
                img,
                accent,
                (pad + player_w, bar_y, bar_w - player_w, bar_h),
                border_radius=6,
            )
        pygame.draw.line(img, (240, 244, 255), (pad + bar_w // 2, bar_y - 2), (pad + bar_w // 2, bar_y + bar_h + 2), 1)

        # Dialogue box
        box_y = bar_y + bar_h + 12
        box_h = self.height - box_y - pad
        if box_h >= 40:
            pygame.draw.rect(img, (18, 22, 38, 240), (pad, box_y, bar_w, box_h), border_radius=8)
            pygame.draw.rect(img, (*accent, 110), (pad, box_y, bar_w, box_h), width=1, border_radius=8)
            dlg_font = assets.font(15, unicode=True)
            lines = _wrap_text(dlg_font, self.dialogue, bar_w - 20, max_lines=3)
            line_y = box_y + 10
            for line in lines:
                surf = dlg_font.render(line, True, (228, 234, 248))
                img.blit(surf, (pad + 10, line_y))
                line_y += 20

        self.image = img
