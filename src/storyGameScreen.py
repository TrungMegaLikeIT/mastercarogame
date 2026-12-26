"""Story Mode battle screen: scripted battles, AI opponent and results."""
import logging

import pygame

import assets
import config
import settings
import storyData
import storyProgress
from board import Board
from Button import Button
from dialog import Dialog
from items import ITEMS_BY_KEY
from screen import Screen
from storyBattle import (
    STATUS_DRAW,
    STATUS_ENEMY_WINS,
    STATUS_PLAYER_WINS,
    StoryBattle,
)
from storyScript import format_line, op_to_string

logger = logging.getLogger(__name__)


def _wrap(font, text, max_width):
    lines = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = word if not current else current + " " + word
            if not current or font.size(candidate)[0] <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines or [""]


class StoryGameScreen(Screen):
    """Story Mode battle with scripted quips, interludes and an AI opponent."""

    def __init__(self, flow, rng=None, opponent=None):
        super().__init__()
        self.flow = flow
        self._rng = rng
        self.opponent = opponent
        self._model_opponent = None
        self._fallback_opponent = None
        self.stage_key = "tutorial_khoa"
        self.stage = settings.STORY_BATTLES[self.stage_key]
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
            unicode=True,
        )
        self.retry_button = Button(
            "Thử lại",
            self.retry,
            width=settings.STORY_TOP_BUTTON_WIDTH,
            height=settings.STORY_TOP_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.STORY_TOP_FONT_SIZE,
            unicode=True,
        )
        self.next_button = Button(
            "Tiếp tục",
            self._continue_after_battle,
            width=settings.STORY_TOP_BUTTON_WIDTH,
            height=settings.STORY_TOP_BUTTON_HEIGHT,
            color="green",
            font_size=settings.STORY_TOP_FONT_SIZE,
            unicode=True,
        )
        self.end_turn_button = Button(
            "End Turn",
            self.end_turn,
            width=settings.STORY_END_TURN_WIDTH,
            height=settings.STORY_END_TURN_HEIGHT,
            color="red",
            font_size=settings.STORY_END_TURN_FONT_SIZE,
            unicode=True,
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
        self._quip_font = assets.font(settings.STORY_SCENE_QUIP_FONT_SIZE, unicode=True)
        self._interlude_font = assets.font(
            settings.STORY_SCENE_INTERLUDE_FONT_SIZE, unicode=True
        )
        self._hint_font = assets.font(settings.STORY_EFFECT_FONT_SIZE + 2, unicode=True)
        self.quip_table = []
        self._quip_seen = set()
        self._quip_queue = []
        self.quip_text = None
        self._quip_until = 0
        self._interlude_queue = []
        self._interlude = None
        self._interlude_index = 0
        self.interlude_text = None
        self._thresholds_done = set()
        self._last_events = []
        self.start_battle(self.stage_key)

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

    def start_battle(self, stage_key, rng=None):
        self.stage_key = stage_key
        self.stage = settings.STORY_BATTLES[stage_key]
        use_rng = self._rng if rng is None else rng
        self.battle = StoryBattle(self.board, self.stage, rng=use_rng)
        self._recorded = False
        self._quip_seen = set()
        self._quip_queue = []
        self.quip_text = None
        self._quip_until = 0
        self._interlude_queue = []
        self._interlude = None
        self._interlude_index = 0
        self.interlude_text = None
        self._thresholds_done = set()
        self._last_events = []
        self._player_moves = 0
        self.quip_table = list(storyData.STORY_QUIPS.get(stage_key, ()))
        if stage_key != "tutorial_khoa":
            self.quip_table.extend(storyData.COMMON_QUIPS)
        self._fire_quip("open")
        self._refresh_ui()
        self._laid_out_size = None

    # -- quips / interludes --------------------------------------------
    def _username(self):
        return config.username()

    def _fire_quip(self, trigger):
        if trigger in self._quip_seen:
            return False
        for key, lines in self.quip_table:
            if key == trigger:
                self._quip_seen.add(trigger)
                for line in lines:
                    self._quip_queue.append(op_to_string(line, self._username()))
                self._pump_quip()
                return True
        return False

    def _pump_quip(self, now=None):
        if self.quip_text is not None:
            return
        if not self._quip_queue:
            return
        now = pygame.time.get_ticks() if now is None else now
        self.quip_text = self._quip_queue.pop(0)
        self._quip_until = now + settings.STORY_QUIP_MS

    def _update_quip(self, now=None):
        now = pygame.time.get_ticks() if now is None else now
        if self.quip_text is not None and now >= self._quip_until:
            self.quip_text = None
        self._pump_quip(now)

    def _trigger_matches(self, trigger, events):
        battle = self.battle

        def has(event_type, **conds):
            for event in events:
                if event.get("type") != event_type:
                    continue
                if all(event.get(key) == value for key, value in conds.items()):
                    return True
            return False

        if trigger == "open":
            return False
        if trigger.startswith("enemy_item:"):
            keys = set(trigger.split(":", 1)[1].split("|"))
            return has("item_used", by=StoryBattle.ENEMY) and any(
                event.get("type") == "item_used"
                and event.get("by") == StoryBattle.ENEMY
                and event.get("key") in keys
                for event in events
            )
        if trigger == "player_move_2":
            return has("move", by=StoryBattle.PLAYER) and self._player_moves >= 2
        if trigger == "player_line":
            return has("line", by=StoryBattle.PLAYER)
        if trigger == "enemy_line":
            return has("line", by=StoryBattle.ENEMY)
        if trigger == "player_first_damage":
            return has("damage", target=StoryBattle.ENEMY, source=StoryBattle.PLAYER)
        if trigger == "enemy_low":
            return has("low_hp", player=StoryBattle.ENEMY)
        if trigger == "player_cant_move":
            return has("cant_move", player=StoryBattle.PLAYER)
        if trigger == "enemy_cant_move":
            return has("cant_move", player=StoryBattle.ENEMY)
        if trigger == "board_almost_full":
            return has("board_almost_full")
        if trigger == "mu_player_hits_enemy":
            return has("mu_jersey", by=StoryBattle.PLAYER, target=StoryBattle.ENEMY)
        if trigger == "mu_player_hits_self":
            return has("mu_jersey", by=StoryBattle.PLAYER, target=StoryBattle.PLAYER)
        if trigger == "mu_enemy_hits_player":
            return has("mu_jersey", by=StoryBattle.ENEMY, target=StoryBattle.PLAYER)
        if trigger == "mu_enemy_hits_self":
            return has("mu_jersey", by=StoryBattle.ENEMY, target=StoryBattle.ENEMY)
        if trigger == "heal_after_mu":
            return has("heal_after_mu", player=StoryBattle.PLAYER)
        if trigger == "player_item_while_locked":
            return has("item_while_locked", by=StoryBattle.PLAYER)
        if trigger == "player_item_calculus":
            return has("item_used", by=StoryBattle.PLAYER, key="calculus_test")
        if trigger == "combo_reset_player":
            return has("combo_reset", by=StoryBattle.PLAYER)
        if trigger == "enemy_turn_start":
            return (
                bool(events)
                and not battle.is_over
                and battle.current_player == StoryBattle.ENEMY
            )
        if trigger == "player_combo3":
            return any(
                event.get("type") == "line"
                and event.get("by") == StoryBattle.PLAYER
                and event.get("combo_after", 0) >= 3
                for event in events
            )
        if trigger == "bad_apple_bonus":
            return has("bad_apple", bonus=True)
        if trigger == "calculus_enemy_low":
            return has("calculus") and battle.hp[StoryBattle.ENEMY] <= 30
        if trigger == "draw":
            return has("game_over", status=STATUS_DRAW)
        if trigger == "effects_cleared_player":
            return has("effects_cleared", player_had=True)
        if trigger == "enemy_below_80":
            return battle.hp[StoryBattle.ENEMY] <= 80
        if trigger == "grant_attack":
            return has("item_granted", player=StoryBattle.PLAYER, kind="attack")
        if trigger == "grant_heal":
            return has("item_granted", player=StoryBattle.PLAYER, kind="heal")
        if trigger == "player_lose":
            return has("game_over", status=STATUS_ENEMY_WINS)
        if trigger == "player_hp_low_40":
            return battle.hp[StoryBattle.PLAYER] <= 40
        return False

    def _run_quip_triggers(self, events):
        for trigger, _lines in list(self.quip_table):
            if trigger in self._quip_seen:
                continue
            if self._trigger_matches(trigger, events):
                self._fire_quip(trigger)

    def _enqueue_interlude(self, lines, on_done=None):
        if not lines:
            return
        self._interlude_queue.append({
            "lines": list(lines),
            "index": 0,
            "on_done": on_done,
        })
        if self._interlude is None:
            self._activate_next_interlude()

    def _activate_next_interlude(self):
        self._interlude = self._interlude_queue.pop(0) if self._interlude_queue else None
        if self._interlude is None:
            self.interlude_text = None
            self._interlude_index = 0
            return
        self._interlude_index = 0
        self.interlude_text = op_to_string(
            self._interlude["lines"][0], self._username()
        )

    def advance_interlude(self):
        if self._interlude is None:
            return False
        self._interlude_index += 1
        lines = self._interlude["lines"]
        if self._interlude_index < len(lines):
            self.interlude_text = op_to_string(
                lines[self._interlude_index], self._username()
            )
            return True
        callback = self._interlude.get("on_done")
        self._activate_next_interlude()
        if callback is not None:
            callback()
            if self._interlude is not None:
                self.interlude_text = op_to_string(
                    self._interlude["lines"][0], self._username()
                )
        return True

    def _interlude_for(self, trigger, value=None):
        for entry in storyData.STORY_INTERLUDES.get(self.stage_key, ()):
            if entry.get("trigger") != trigger:
                continue
            if value is not None and entry.get("value") != value:
                continue
            return entry
        return None

    def _handle_battle_interludes(self, events):
        battle = self.battle
        if self.stage_key == "kiet":
            if any(e.get("type") == "revived" for e in events):
                entry = self._interlude_for("revived")
                if entry:
                    self._enqueue_interlude(entry["lines"])
        if self.stage_key == "trung_phase1":
            for threshold in self.stage.get("interludes", ()):
                value = threshold.get("hp_lte")
                if value in self._thresholds_done:
                    continue
                if battle.hp[StoryBattle.ENEMY] <= value:
                    self._thresholds_done.add(value)
                    entry = self._interlude_for("enemy_hp_lte", value)
                    if entry:
                        self._enqueue_interlude(entry["lines"])
            if any(e.get("type") == "cheat_torn" for e in events):
                entry = self._interlude_for("cheat_torn")
                if entry:
                    self._enqueue_interlude(entry["lines"], self._open_tear_dialog)
            if battle.status == STATUS_ENEMY_WINS:
                entry = self._interlude_for("player_lose")
                if entry:
                    self._enqueue_interlude(entry["lines"])

    def _open_tear_dialog(self):
        self.flow.open_dialog(
            Dialog(
                "Tờ phao đã rách",
                [
                    ("Thử lại từ checkpoint", self._tear_retry),
                    ("Tiếp tục", self._tear_continue),
                ],
                unicode=True,
                width=860,
                height=360,
                button_width=340,
            )
        )

    def _tear_retry(self):
        self.flow.close_dialog()
        self.flow.retry_story_checkpoint()

    def _tear_continue(self):
        self.flow.close_dialog()
        self.flow.story_tear_continue()
        self._refresh_ui()

    # -- actions --------------------------------------------------------
    def _place(self, row, col):
        player = self.battle.current_player
        if self.battle.place(row, col):
            if player == StoryBattle.PLAYER:
                self._player_moves += 1
            self._after_action()
            return True
        return False

    def _use_item(self, player, slot):
        if self.battle.use_item(player, slot):
            self._after_action()
            return True
        return False

    def end_turn(self):
        if self.battle.end_turn():
            self._after_action()
            return True
        return False

    # -- AI opponent ----------------------------------------------------
    def _ai_controls(self, player):
        return settings.STORY_AI_ENABLED and player == StoryBattle.ENEMY

    def _get_fallback(self):
        if self._fallback_opponent is None:
            from storyModelPlayer import StoryFallbackOpponent

            self._fallback_opponent = StoryFallbackOpponent()
        return self._fallback_opponent

    def _opponent_controller(self):
        if self.opponent is not None:
            return self.opponent
        if self._model_opponent is None:
            try:
                from storyModelPlayer import StoryModelPlayer

                self._model_opponent = StoryModelPlayer(
                    settings.STORY_AI_CHECKPOINT
                )
            except Exception as exc:
                logger.warning(
                    "Story AI model unavailable (%s); using fallback.", exc
                )
                self._model_opponent = self._get_fallback()
        return self._model_opponent

    def _request_ai_action(self):
        try:
            action = self._opponent_controller().choose_turn_action(
                self.battle
            )
        except Exception as exc:
            logger.warning(
                "Story AI action failed (%s); using fallback.", exc
            )
            action = self._get_fallback().choose_turn_action(self.battle)
        if not isinstance(action, dict):
            action = self._get_fallback().choose_turn_action(self.battle)
        return action

    def _ai_blocked(self):
        return (
            self.battle.is_over
            or self._interlude is not None
            or getattr(self.flow, "dialog_active", False)
            or self.battle.current_player != StoryBattle.ENEMY
        )

    @staticmethod
    def _is_index(value):
        return isinstance(value, int) and not isinstance(value, bool)

    def _valid_cell(self, move):
        if not isinstance(move, (tuple, list)) or len(move) != 2:
            return False
        row, col = move
        if not self._is_index(row) or not self._is_index(col):
            return False
        grid = self.battle.board.grid
        return (
            0 <= row < len(grid)
            and 0 <= col < len(grid[row])
            and grid[row][col] == Board.EMPTY
        )

    def _run_ai_turn(self):
        battle = self.battle
        if not self._ai_controls(battle.current_player) or self._ai_blocked():
            return False

        action = self._request_ai_action()
        acted = False
        slot = action.get("item_slot")
        if self._is_index(slot) and battle.can_use_item(
            StoryBattle.ENEMY, slot
        ):
            acted = (
                self._use_item(StoryBattle.ENEMY, slot) or acted
            )
            if self._ai_blocked():
                return acted

        if battle.move_locked(StoryBattle.ENEMY):
            if battle.can_end_turn():
                return self.end_turn() or acted
            return acted

        move = action.get("move")
        if self._valid_cell(move) and self._place(*move):
            return True

        fallback = self._get_fallback().choose_turn_action(battle)
        fallback_move = fallback.get("move")
        if self._valid_cell(fallback_move) and self._place(*fallback_move):
            return True
        if battle.can_end_turn():
            return self.end_turn() or acted
        return acted

    def retry(self):
        self.start_battle(self.stage_key)

    def _continue_after_battle(self):
        if self.battle.status == STATUS_PLAYER_WINS:
            self.flow.finish_story_battle(self.stage_key, True)

    def _after_action(self):
        battle = self.battle
        events = battle.drain_events()
        self._last_events = events
        if battle.is_over and not self._recorded:
            self._recorded = True
            if battle.status == STATUS_PLAYER_WINS:
                storyProgress.complete_battle(self.stage_key)
        self._handle_battle_interludes(events)
        self._run_quip_triggers(events)
        self._refresh_ui()

    def _refresh_ui(self):
        battle = self.battle
        ai_controls_enemy = settings.STORY_AI_ENABLED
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
                enabled = battle.can_use_item(player, slot)
                if ai_controls_enemy and player == StoryBattle.ENEMY:
                    enabled = False
                button.set_enabled(enabled)
        can_end = battle.can_end_turn()
        if (
            ai_controls_enemy
            and battle.current_player == StoryBattle.ENEMY
        ):
            can_end = False
        self.end_turn_button.set_enabled(can_end)
        can_continue = battle.status == STATUS_PLAYER_WINS
        self.next_button.set_text(
            "Tiếp tục" if can_continue else "Chưa thắng"
        )
        self.next_button.set_enabled(can_continue)

    # -- input ----------------------------------------------------------
    def handle_event(self, event):
        if self._interlude is not None:
            if (
                event.type == pygame.KEYDOWN
                and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER)
            ) or (
                event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            ):
                self.advance_interlude()
            return
        for button in self.buttons:
            button.handle_event(event)
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and not self.battle.is_over
            and not self.battle.move_locked(self.battle.current_player)
            and not self._ai_controls(self.battle.current_player)
        ):
            cell = self.board.cell_at(event.pos)
            if cell is not None:
                self._place(*cell)

    def update(self):
        super().update()
        self._update_quip()
        self._run_ai_turn()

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
            headline = "CHIẾN THẮNG!"
            color = settings.NEON_EMERALD
            sub = "Bấm Tiếp tục để đi tiếp câu chuyện."
        elif battle.status == STATUS_ENEMY_WINS:
            headline = "THẤT BẠI"
            color = settings.NEON_MAGENTA
            sub = "Bấm Thử lại để đánh lại trận này."
        elif battle.status == STATUS_DRAW:
            headline = "HÒA"
            color = settings.NEON_AMBER
            sub = "Cả hai cùng gục - bấm Thử lại."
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

    def _draw_quip(self, surface):
        if not self.quip_text:
            return
        width, height = surface.get_size()
        max_w = min(settings.STORY_SCENE_QUIP_WIDTH, width - 80)
        lines = _wrap(self._quip_font, self.quip_text, max_w - 28)
        line_h = self._quip_font.get_linesize()
        panel_h = max(
            settings.STORY_SCENE_QUIP_HEIGHT, len(lines) * line_h + 22
        )
        rect = pygame.Rect(0, 0, max_w, panel_h)
        rect.center = (width // 2, self.board.rect.bottom - panel_h // 2 - 12)
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, (*settings.BG_PANEL, 238), panel.get_rect(), border_radius=10)
        pygame.draw.rect(
            panel, settings.NEON_AMBER, panel.get_rect(), width=2, border_radius=10
        )
        y = 10
        for line in lines:
            rendered = self._quip_font.render(line, True, settings.TEXT_COLOR)
            panel.blit(rendered, (14, y))
            y += line_h
        surface.blit(panel, rect.topleft)

    def _draw_interlude(self, surface):
        if self._interlude is None:
            return
        width, height = surface.get_size()
        scrim = pygame.Surface((width, height), pygame.SRCALPHA)
        scrim.fill((4, 6, 14, 205))
        surface.blit(scrim, (0, 0))
        box_w = min(settings.STORY_SCENE_INTERLUDE_WIDTH, width - 90)
        max_w = box_w - 64
        lines = _wrap(self._interlude_font, self.interlude_text or "", max_w)
        line_h = self._interlude_font.get_linesize() + 4
        box_h = max(180, len(lines) * line_h + 120)
        rect = pygame.Rect(0, 0, box_w, box_h)
        rect.center = (width // 2, height // 2)
        pygame.draw.rect(surface, (*settings.BG_PANEL, 248), rect, border_radius=14)
        pygame.draw.rect(
            surface, settings.NEON_VIOLET, rect, width=2, border_radius=14
        )
        y = rect.top + 34
        for line in lines:
            rendered = self._interlude_font.render(line, True, settings.TEXT_COLOR)
            surface.blit(rendered, (rect.left + 32, y))
            y += line_h
        hint = self._hint_font.render(
            "Space / Enter / Click để tiếp tục", True, settings.CAPTION_COLOR
        )
        surface.blit(
            hint,
            hint.get_rect(
                midbottom=(rect.centerx, rect.bottom - 22)
            ),
        )

    def render(self, surface):
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        width = surface.get_width()
        accent = self.stage.get("accent", settings.NEON_CYAN)
        title = self._title_font.render(
            self.stage["name"], True, accent
        )
        surface.blit(title, title.get_rect(midtop=(width // 2, 16)))
        opponent_text = (
            "AI opponent" if settings.STORY_AI_ENABLED else "local 2 players"
        )
        subtitle = self._small_font.render(
            f"Normal rule  |  {opponent_text}  |  items enabled",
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
        self._draw_quip(surface)
        if self.battle.is_over:
            self._draw_result(surface)
        self._draw_interlude(surface)
