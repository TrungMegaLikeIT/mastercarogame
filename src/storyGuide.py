"""Brief Story Mode guide text and its reusable wrapped panel widget."""
import pygame

import assets
import settings

GUIDE_LINES = (
    "3 stages in order: Normal Enemy -> Boss -> Final Boss. Win a stage to "
    "unlock the next one; progress is saved automatically.",
    "Normal rule: place 5 in a row. A Line of 5 deals your base DMG + current "
    "Combo, then erases that line from the board.",
    "Combo starts at 0 per side: each Line of 5 adds current Combo to damage "
    "then raises Combo by 1. Ending a turn without a Line of 5 resets your "
    "Combo to 0.",
    "Each side has HP and 3 independent item slots filled with random items at "
    "the start. Use at most 1 item per turn - all item effects are real "
    "(heal, attack, shield, lock, erase...).",
    "Cheat sheet is passive and refuses death once. If you cannot move, take "
    "2x enemy base DMG and the board resets. Final Boss has 2 HP bars "
    "(250 x 2).",
    "Both sides are human-controlled here (AI item usage is not integrated "
    "yet). HP 0 loses the battle; winning the final stage clears Story Mode.",
)

SUMMARY_LINES = (
    "3 stages: Normal Enemy -> Boss -> Final Boss. Win to unlock the next stage "
    "and save progress.",
    "Normal rule: a Line of 5 deals base DMG + Combo and erases that line; "
    "HP 0 loses.",
    "Each side has 3 item slots and may use 1 item per turn. Press Guide for "
    "full instructions.",
)


class GuidePanel(pygame.sprite.Sprite):
    """Wrapped bullet list drawn on a dark panel; usable inline or in a Dialog."""

    def __init__(self, lines=None, width=None, font_size=None,
                 title="STORY MODE GUIDE", height=None):
        super().__init__()
        self.lines = tuple(lines if lines is not None else GUIDE_LINES)
        self.title = title
        self.font = assets.font(
            font_size or settings.STORY_GUIDE_FONT_SIZE, unicode=True
        )
        self.title_font = assets.font(settings.STORY_GUIDE_TITLE_SIZE, unicode=True)
        self.width = int(width or settings.STORY_GUIDE_PANEL_WIDTH)
        self.height = (
            int(height) if height is not None else self.measure_height(self.width)
        )
        self._rendered_size = None
        self._render()
        self._rendered_size = (self.width, self.height)

    @staticmethod
    def wrap(font, text, max_width):
        lines = []
        current = ""
        for word in text.split():
            candidate = word if not current else current + " " + word
            if not current or font.size(candidate)[0] <= max_width:
                current = candidate
                continue
            lines.append(current)
            current = word
        if current:
            lines.append(current)
        return lines or [""]

    def _prefix_width(self):
        return self.font.size("\u2022 ")[0]

    def measure_height(self, width):
        padding = settings.STORY_GUIDE_PADDING
        inner = max(40, int(width) - 2 * padding)
        line_h = self.font.get_linesize() + 2
        total = padding * 2 + self.title_font.get_linesize() + 6
        for paragraph in self.lines:
            wrapped = self.wrap(
                self.font, paragraph, inner - self._prefix_width()
            )
            total += len(wrapped) * line_h + settings.STORY_GUIDE_BULLET_GAP
        total -= settings.STORY_GUIDE_BULLET_GAP
        return max(total, 1)

    def set_width(self, width):
        width = max(120, int(width))
        if width == self.width and self.height == self.measure_height(width):
            return
        self.width = width
        self.height = self.measure_height(width)
        self._render()
        self._rendered_size = (self.width, self.height)

    def arrange_content(self, area):
        width = max(1, area.width)
        height = max(1, area.height)
        if (width, height) != self._rendered_size:
            self.width = width
            self.height = height
            self._render()
            self._rendered_size = (width, height)
        self.rect.topleft = area.topleft

    def _render(self):
        width, height = self.width, self.height
        self.image = pygame.Surface((width, height), pygame.SRCALPHA)
        rect = self.image.get_rect()
        pygame.draw.rect(
            self.image, (*settings.BG_PANEL, 238), rect, border_radius=12
        )
        pygame.draw.rect(
            self.image, settings.NEON_CYAN, rect, width=2, border_radius=12
        )
        padding = settings.STORY_GUIDE_PADDING
        title = self.title_font.render(self.title, True, settings.NEON_CYAN)
        self.image.blit(title, (padding, padding))
        y = padding + self.title_font.get_linesize() + 6
        inner = width - 2 * padding
        prefix = "\u2022 "
        prefix_w = self.font.size(prefix)[0]
        line_h = self.font.get_linesize() + 2
        for paragraph in self.lines:
            wrapped = self.wrap(self.font, paragraph, inner - prefix_w)
            for index, line in enumerate(wrapped):
                if index == 0:
                    bullet = self.font.render(prefix.strip(), True, settings.NEON_CYAN)
                    self.image.blit(bullet, (padding, y))
                text = self.font.render(line, True, settings.TEXT_COLOR)
                self.image.blit(text, (padding + prefix_w, y))
                y += line_h
            y += settings.STORY_GUIDE_BULLET_GAP
        self.rect = self.image.get_rect()
