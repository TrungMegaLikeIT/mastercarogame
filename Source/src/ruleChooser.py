"""Widget chọn luật chơi, hiển thị trong hộp thoại New Game."""
import pygame
import cyberUI

import assets
import settings
from gameRule import RULES


class RuleChooser(pygame.sprite.Sprite):
    """Các lựa chọn luật chơi; bấm vào một thẻ để chọn luật đó."""

    def __init__(self, rules=RULES, on_choose=None, width=540, height=220):
        super().__init__()
        self.rules = list(rules)
        self.on_choose = on_choose
        self.width = width
        self.height = height
        self._hover = None
        self.name_font = assets.font(settings.RULE_NAME_FONT_SIZE, unicode=True)
        self.desc_font = assets.font(settings.RULE_DESC_FONT_SIZE, unicode=True)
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
        self._redraw()

    def _option_rect(self, index):
        top = index * (settings.RULE_OPTION_HEIGHT + settings.RULE_OPTION_GAP)
        return pygame.Rect(0, top, self.width, settings.RULE_OPTION_HEIGHT)

    # -- events ----------------------------------------------------------
    def handle_event(self, event):
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        if not self.rect.collidepoint(event.pos):
            return
        local = (event.pos[0] - self.rect.x, event.pos[1] - self.rect.y)
        for index, rule in enumerate(self.rules):
            if self._option_rect(index).collidepoint(local):
                if self.on_choose is not None:
                    self.on_choose(rule)
                return

    def update(self):
        hover = None
        mouse = pygame.mouse.get_pos()
        if self.rect.collidepoint(mouse):
            local = (mouse[0] - self.rect.x, mouse[1] - self.rect.y)
            for index in range(len(self.rules)):
                if self._option_rect(index).collidepoint(local):
                    hover = index
                    break
        if hover != self._hover:
            self._hover = hover
            self._redraw()

    # -- drawing ---------------------------------------------------------
    def _redraw(self):
        self.image.fill((0, 0, 0, 0))
        for index, rule in enumerate(self.rules):
            rect = self._option_rect(index)
            if rect.bottom <= 0 or rect.top >= self.height:
                continue
            self._draw_option(index, rule, rect)

    def _draw_option(self, index, rule, rect):
        if index == self._hover:
            color = settings.RULE_CARD_HOVER_COLOR
        elif index % 2:
            color = settings.RULE_CARD_ALT_COLOR
        else:
            color = settings.RULE_CARD_COLOR
        pygame.draw.rect(self.image, color, rect, border_radius=12)
        pygame.draw.rect(
            self.image,
            settings.RULE_CARD_BORDER_COLOR,
            rect,
            width=2,
            border_radius=12,
        )
        cyberUI.frame(self.image, rect, settings.NEON_CYAN if index == self._hover
                      else settings.NEON_VIOLET, pygame.time.get_ticks() * 0.001)
        name = self.name_font.render(rule.label, True, settings.RULE_TEXT_COLOR)
        self.image.blit(name, (16, rect.top + 12))
        lines = self._wrap(self.desc_font, rule.description, self.width - 32)
        step = self.desc_font.get_height() + 2
        for offset, line in enumerate(lines[:2]):
            text = self.desc_font.render(line, True, settings.RULE_DESC_COLOR)
            self.image.blit(text, (16, rect.top + 48 + offset * step))

    @staticmethod
    def _wrap(font, text, max_width):
        """Chia câu thành các dòng vừa bề ngang `max_width`."""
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
        return lines
