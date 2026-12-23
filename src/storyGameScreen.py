"""Story Mode battle screen: board, HP/Combo panels, items and stage results."""
import pygame

import assets
import settings
import storyProgress
from board import Board
from Button import Button
from items import ITEMS_BY_KEY
from screen import Screen
from storyBattle import (
    STATUS_DRAW,
    STATUS_ENEMY_WINS,
    STATUS_PLAYER_WINS,
    StoryBattle,
)


class StoryGameScreen(Screen):
    """Local two-sided Story Mode battle with real HP, Combo and item effects."""

    def __init__(self, flow, rng=None):
        super().__init__()
        self.flow = flow
        self._rng = rng
        self.stage_index = 0
        self.stage = settings.STORY_STAGES[0]
        self.board = Board()
        self.battle = None
        self._recorded = False
        self.left_panel = pygame.Rect(0, 0, 1, 1)
        self.right_panel = pygame.Rect(0, 0, 1, 1)
        self.log_rect = pygame.Rect(0, 0, 1, 1)
        self.story_menu_button = Button(
            "Story Menu",
            flow.open_story,
            width=settings.STORY_TOP_BUTTON_WIDTH,
            height=settings.STORY_TOP_BUTTON_HEIGHT,
            color="grey",
            font_size=settings.STORY_TOP_FONT_SIZE,
        )
        self.retry_button = Button(
            "Retry",
            self.retry,
            width=settings.STORY_TOP_BUTTON_WIDTH,
            height=settings.STORY_TOP_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.STORY_TOP_FONT_SIZE,
        )
        self.next_button = Button(
            "Next Stage",
            self.next_stage,
            width=settings.STORY_TOP_BUTTON_WIDTH,
            height=settings.STORY_TOP_BUTTON_HEIGHT,
            color="green",
            font_size=settings.STORY_TOP_FONT_SIZE,
        )
        self.end_turn_button = Button(
            "End Turn",
            self.end_turn,
            width=settings.STORY_END_TURN_WIDTH,
            height=settings.STORY_END_TURN_HEIGHT,
            color="red",
            font_size=settings.STORY_END_TURN_FONT_SIZE,
        )
        self.player_item_buttons = self._make_item_buttons(StoryBattle.PLAYER)
        self.enemy_item_buttons = self._make_item_buttons(StoryBattle.ENEMY)
        self.buttons = [
            self.story_menu_button,
            self.retry_button,
            self.next_button,
            self.end_turn_button,
            *self.player_item_buttons,
            *self.enemy_item_buttons,
        ]
        self.sprites.add(self.board, *self.buttons)
        self._title_font = assets.font(settings.STORY_HEADER_FONT_SIZE + 3, unicode=True)
        self._header_font = assets.font(settings.STORY_HEADER_FONT_SIZE, unicode=True)
        self._hp_font = assets.font(settings.STORY_HP_FONT_SIZE, unicode=True)
        self._info_font = assets.font(settings.STORY_INFO_FONT_SIZE, unicode=True)
        self._small_font = assets.font(settings.STORY_EFFECT_FONT_SIZE, unicode=True)
        self._log_font = assets.font(settings.STORY_LOG_FONT_SIZE, unicode=True)
        self._result_font = assets.font(settings.STORY_RESULT_FONT_SIZE, unicode=True)
        self._result_sub_font = assets.font(
            settings.STORY_RESULT_SUB_FONT_SIZE, unicode=True
        )
        self.start_stage(0)

    # -- setup ----------------------------------------------------------
    def _make_item_buttons(self, player):
        buttons = []
        for slot in range(settings.STORY_ITEM_SLOTS):
            buttons.append(
                Button(
                    f"Slot {slot + 1}: (empty)",
                    lambda p=player, s=slot: self._use_item(p, s),
                    width=settings.STORY_ITEM_BUTTON_WIDTH,
                    height=settings.STORY_ITEM_BUTTON_HEIGHT,
                    color="green" if player == StoryBattle.PLAYER else "blue",
                    font_size=settings.STORY_ITEM_FONT_SIZE,
                    unicode=True,
                )
            )
        return buttons

    def start_stage(self, index):
        self.stage_index = index
        self.stage = settings.STORY_STAGES[index]
        self.battle = StoryBattle(self.board, self.stage, rng=self._rng)
        self._recorded = False
        self._refresh_ui()

    # -- actions --------------------------------------------------------
    def _place(self, row, col):
        if self.battle.place(row, col):
            self._after_action()

    def _use_item(self, player, slot):
        if self.battle.use_item(player, slot):
            self._after_action()

    def end_turn(self):
        if self.battle.end_turn():
            self._after_action()

    def retry(self):
        self.start_stage(self.stage_index)

    def next_stage(self):
        next_index = self.stage_index + 1
        if (
            self.battle.status == STATUS_PLAYER_WINS
            and next_index < len(settings.STORY_STAGES)
            and storyProgress.is_unlocked(next_index)
        ):
            self.flow.start_story_stage(next_index)

    def _after_action(self):
        if self.battle.is_over and not self._recorded:
            self._recorded = True
            if self.battle.status == STATUS_PLAYER_WINS:
                storyProgress.complete_stage(self.stage_index)
        self._refresh_ui()

    def _refresh_ui(self):
        battle = self.battle
        for player, buttons in (
            (StoryBattle.PLAYER, self.player_item_buttons),
            (StoryBattle.ENEMY, self.enemy_item_buttons),
        ):
            slots = battle.items[player]
            for slot, button in enumerate(buttons):
                key = slots[slot] if slot < len(slots) else None
                if key is None:
                    button.set_text(f"Slot {slot + 1}: (empty)")
                else:
                    item = ITEMS_BY_KEY[key]
                    button.set_text(f"{item.name}: {item.short}")
                button.set_enabled(battle.can_use_item(player, slot))
        self.end_turn_button.set_enabled(battle.can_end_turn())
        total = len(settings.STORY_STAGES)
        next_index = self.stage_index + 1
        has_next = next_index < total
        can_next = (
            battle.status == STATUS_PLAYER_WINS
            and has_next
            and storyProgress.is_unlocked(next_index)
        )
        if has_next:
            next_name = settings.STORY_STAGES[next_index]["name"]
            next_text = f"Next: {next_name}"
        elif battle.status == STATUS_PLAYER_WINS:
            next_text = "Story Cleared!"
        else:
            next_text = "Next Stage"
        self.next_button.set_text(next_text)
        self.next_button.set_enabled(can_next)

    # -- input ----------------------------------------------------------
    def handle_event(self, event):
        # Board clicks are routed through the battle rules (never Board.place directly).
        for button in self.buttons:
            button.handle_event(event)
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and not self.battle.is_over
            and not self.battle.move_locked(self.battle.current_player)
        ):
            cell = self.board.cell_at(event.pos)
            if cell is not None:
                self._place(*cell)

    # -- layout ---------------------------------------------------------
    def _layout_item_buttons(self, panel, buttons):
        x = panel.left + settings.STORY_PANEL_PADDING
        y = panel.top + settings.STORY_ITEM_TOP
        for button in buttons:
            button.rect.topleft = (x, y)
            y += settings.STORY_ITEM_BUTTON_HEIGHT + settings.STORY_ITEM_BUTTON_GAP

    def arrange(self, surface):
        width, height = surface.get_size()
        center_x = width // 2
        board = self.board
        board.rect.midtop = (center_x, settings.STORY_BOARD_TOP)
        top_y = 18
        self.story_menu_button.rect.topleft = (settings.BUTTON_MARGIN, top_y)
        self.retry_button.rect.topright = (width - settings.BUTTON_MARGIN, top_y)
        self.next_button.rect.topright = (
            self.retry_button.rect.left - settings.SAVE_GAP,
            top_y,
        )
        panel_width = settings.STORY_PANEL_WIDTH
        panel_gap = settings.STORY_PANEL_GAP
        self.left_panel = pygame.Rect(
            board.rect.left - panel_gap - panel_width,
            board.rect.top,
            panel_width,
            board.rect.height,
        )
        self.right_panel = pygame.Rect(
            board.rect.right + panel_gap,
            board.rect.top,
            panel_width,
            board.rect.height,
        )
        self._layout_item_buttons(self.left_panel, self.player_item_buttons)
        self._layout_item_buttons(self.right_panel, self.enemy_item_buttons)
        self.log_rect = pygame.Rect(
            self.left_panel.left,
            board.rect.bottom + 12,
            self.right_panel.right - self.left_panel.left,
            max(44, height - board.rect.bottom - 24),
        )
        self.end_turn_button.rect.midright = (
            self.right_panel.right,
            self.log_rect.centery,
        )

    # -- rendering ------------------------------------------------------
    def _draw_panel(self, surface, rect, player, header):
        battle = self.battle
        accent = (
            self.stage.get("accent", settings.NEON_CYAN)
            if player == StoryBattle.ENEMY
            else settings.NEON_CYAN
        )
        active = not battle.is_over and battle.current_player == player
        pygame.draw.rect(
            surface, (*settings.BG_PANEL, 242), rect, border_radius=12
        )
        border = settings.NEON_EMERALD if active else accent
        pygame.draw.rect(surface, border, rect, width=2, border_radius=12)
        x = rect.left + settings.STORY_PANEL_PADDING
        y = rect.top + 12
        header_surf = self._header_font.render(header, True, accent)
        surface.blit(header_surf, (x, y))
        if active:
            tag = self._small_font.render("TURN", True, settings.BG_DEEP)
            pill = tag.get_rect(
                topright=(rect.right - settings.STORY_PANEL_PADDING, y + 2)
            )
            pygame.draw.rect(
                surface, settings.NEON_EMERALD, pill.inflate(12, 4), border_radius=6
            )
            surface.blit(tag, pill)
        y += self._header_font.get_linesize() + 2
        hp = battle.hp[player]
        hp_surf = self._hp_font.render(
            f"HP {hp}/{battle.max_hp[player]}", True, settings.TEXT_COLOR
        )
        surface.blit(hp_surf, (x, y))
        y += self._hp_font.get_linesize() + 2
        bars = battle.bars[player]
        per_bar = battle.hp_per_bar[player]
        remaining = max(0, hp)
        bar_values = [0] * bars
        for bar_index in range(bars - 1, -1, -1):
            bar_values[bar_index] = min(per_bar, remaining)
            remaining -= bar_values[bar_index]
        bar_x = x
        bar_w = rect.width - 2 * settings.STORY_PANEL_PADDING
        for bar_value in bar_values:
            bar_rect = pygame.Rect(bar_x, y, bar_w, settings.STORY_BAR_HEIGHT)
            pygame.draw.rect(surface, (24, 30, 50), bar_rect, border_radius=4)
            ratio = bar_value / max(1, per_bar)
            fill_w = int(bar_w * ratio)
            if fill_w > 0:
                fill_rect = bar_rect.copy()
                fill_rect.width = fill_w
                if ratio > 0.5:
                    fill_color = settings.NEON_EMERALD
                elif ratio > 0.25:
                    fill_color = settings.NEON_AMBER
                else:
                    fill_color = settings.NEON_MAGENTA
                pygame.draw.rect(surface, fill_color, fill_rect, border_radius=4)
            pygame.draw.rect(surface, accent, bar_rect, width=1, border_radius=4)
            y += settings.STORY_BAR_HEIGHT + settings.STORY_BAR_GAP
        if bars > 1:
            phase = 1 if hp > per_bar else 2
            phase_surf = self._small_font.render(
                f"Phase {phase}/{bars}", True, settings.CAPTION_COLOR
            )
            surface.blit(phase_surf, (x, y))
            y += phase_surf.get_height() + 2
        y += 4
        info = self._info_font.render(
            f"DMG {battle.base_damage[player]}   COMBO {battle.combo[player]}",
            True,
            settings.TEXT_COLOR,
        )
        surface.blit(info, (x, y))
        y += self._info_font.get_linesize() + 2
        uses_left = max(0, settings.STORY_ITEM_USES_PER_TURN - battle.item_uses)
        item_note = "item ready" if uses_left else "item used"
        if battle.items_blocked():
            item_note = "items blocked"
        note = self._small_font.render(
            f"Items: {item_note}", True, settings.CAPTION_COLOR
        )
        surface.blit(note, (x, y))
        label = self._small_font.render(
            "ITEMS  (max 1 use per turn)", True, settings.NEON_AMBER
        )
        surface.blit(label, (x, rect.top + settings.STORY_ITEM_LABEL_OFFSET))
        effects = battle.active_effects(player) or ["No active item effects"]
        ey = rect.top + settings.STORY_EFFECTS_TOP
        for line in effects[:6]:
            eff = self._small_font.render(line, True, settings.NEON_AMBER)
            if ey + eff.get_height() > rect.bottom - 6:
                break
            surface.blit(eff, (x, ey))
            ey += eff.get_height() + settings.STORY_EFFECT_GAP

    def _draw_log(self, surface):
        pygame.draw.rect(
            surface, (*settings.BG_PANEL, 240), self.log_rect, border_radius=10
        )
        pygame.draw.rect(
            surface, settings.NEON_VIOLET, self.log_rect, width=1, border_radius=10
        )
        lines = self.battle.log[-settings.STORY_LOG_VISIBLE:]
        y = self.log_rect.top + 8
        max_w = self.log_rect.width - settings.STORY_END_TURN_WIDTH - 36
        for line in lines:
            text = line
            if self._log_font.size(text)[0] > max_w:
                while text and self._log_font.size(text + "\u2026")[0] > max_w:
                    text = text[:-1]
                text += "\u2026"
            rendered = self._log_font.render(text, True, settings.TEXT_COLOR)
            surface.blit(rendered, (self.log_rect.left + 12, y))
            y += self._log_font.get_linesize() + 1

    def _draw_result(self, surface):
        battle = self.battle
        board_rect = self.board.rect
        scrim = pygame.Surface(board_rect.size, pygame.SRCALPHA)
        scrim.fill((6, 8, 18, 185))
        surface.blit(scrim, board_rect.topleft)
        if battle.status == STATUS_PLAYER_WINS:
            headline = "VICTORY!"
            color = settings.NEON_EMERALD
            if self.stage_index + 1 >= len(settings.STORY_STAGES):
                sub = "All stages cleared - Story Mode complete!"
            else:
                sub = f"Stage {self.stage_index + 1} cleared - next stage unlocked."
        elif battle.status == STATUS_ENEMY_WINS:
            headline = "DEFEAT"
            color = settings.NEON_MAGENTA
            sub = "Press Retry to challenge this stage again."
        elif battle.status == STATUS_DRAW:
            headline = "DRAW"
            color = settings.NEON_AMBER
            sub = "Both sides fell together."
        else:
            return
        head = self._result_font.render(headline, True, color)
        surface.blit(
            head,
            head.get_rect(
                center=(board_rect.centerx, board_rect.centery - 18)
            ),
        )
        sub_surf = self._result_sub_font.render(sub, True, settings.TEXT_COLOR)
        surface.blit(
            sub_surf,
            sub_surf.get_rect(
                center=(board_rect.centerx, board_rect.centery + 30)
            ),
        )

    def render(self, surface):
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        width = surface.get_width()
        accent = self.stage.get("accent", settings.NEON_CYAN)
        title = self._title_font.render(
            f"STAGE {self.stage_index + 1}: {self.stage['name']}", True, accent
        )
        surface.blit(title, title.get_rect(midtop=(width // 2, 16)))
        subtitle = self._small_font.render(
            "Normal rule  |  local 2 players  |  items enabled",
            True,
            settings.CAPTION_COLOR,
        )
        surface.blit(subtitle, subtitle.get_rect(midtop=(width // 2, 46)))
        self._draw_panel(
            surface, self.left_panel, StoryBattle.PLAYER, "PLAYER (X)"
        )
        self._draw_panel(
            surface,
            self.right_panel,
            StoryBattle.ENEMY,
            f"{self.stage['name'].upper()} (O)",
        )
        self._draw_log(surface)
        self.sprites.draw(surface)
        if self.battle.is_over:
            self._draw_result(surface)
