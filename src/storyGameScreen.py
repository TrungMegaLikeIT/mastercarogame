"""Story Mode battle screen: scripted battles, AI opponent and results."""
import logging

import pygame

import assets
import cyberUI
import config
import settings
import storyArt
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
        self._ai_ready_at = 0
        self._hp_disp = {}
        self._hp_trail = {}
        self._hp_trail_until = {}
        self._hp_shake_until = {}
        self._hp_flash_until = {}
        self._hp_flash_color = {}
        self._hp_last_ms = 0
        self._popups = []
        self._hover_item_desc = ""
        self._battle_art_cache = {}
        self.start_battle(self.stage_key)

    # -- setup ----------------------------------------------------------
    def _make_item_buttons(self, player):
        buttons = []
        for slot in range(settings.STORY_ITEM_SLOTS):
            buttons.append(
                Button(
                    f"Ô {slot + 1}: (trống)",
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
        unlocked = storyProgress.load()["unlocked_items"]
        self.battle = StoryBattle(
            self.board,
            self.stage,
            rng=use_rng,
            unlocked_items=unlocked,
            stage_key=stage_key,
        )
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
        self._ai_ready_at = 0
        self._hp_disp = {
            StoryBattle.PLAYER: float(self.battle.hp[StoryBattle.PLAYER]),
            StoryBattle.ENEMY: float(self.battle.hp[StoryBattle.ENEMY]),
        }
        self._hp_trail = dict(self._hp_disp)
        self._hp_trail_until = {StoryBattle.PLAYER: 0, StoryBattle.ENEMY: 0}
        self._hp_shake_until = {StoryBattle.PLAYER: 0, StoryBattle.ENEMY: 0}
        self._hp_flash_until = {StoryBattle.PLAYER: 0, StoryBattle.ENEMY: 0}
        self._hp_flash_color = {}
        self._hp_last_ms = pygame.time.get_ticks()
        self._popups = []
        self._hover_item_desc = ""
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
                    self._quip_queue.append(
                        op_to_string(line, self._username(), clean=True)
                    )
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
            self._interlude["lines"][0], self._username(), clean=True
        )

    def advance_interlude(self):
        if self._interlude is None:
            return False
        self._interlude_index += 1
        lines = self._interlude["lines"]
        if self._interlude_index < len(lines):
            self.interlude_text = op_to_string(
                lines[self._interlude_index], self._username(), clean=True
            )
            return True
        callback = self._interlude.get("on_done")
        self._activate_next_interlude()
        if callback is not None:
            callback()
            if self._interlude is not None:
                self.interlude_text = op_to_string(
                    self._interlude["lines"][0], self._username(), clean=True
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
        # If retrying Phase 1 after a torn Cheat sheet + defeat, restore the flag
        # so the fresh Phase 1 attempt stays consistent with its starting inventory.
        if self.stage_key == "trung_phase1" and self.battle is not None and self.battle.cheat_torn:
            data = storyProgress.load()
            data["flags"]["cheat_sheet"] = True
            storyProgress.save(data)
        self.start_battle(self.stage_key)

    def _continue_after_battle(self):
        if self.battle.status == STATUS_PLAYER_WINS:
            self.flow.finish_story_battle(self.stage_key, True)

    def _spawn_hp_feedback(self, events):
        now = pygame.time.get_ticks()
        for event in events:
            etype = event.get("type")
            if etype == "damage":
                target = event["target"]
                amt = event.get("amount", 0)
                if amt > 0:
                    self._hp_trail_until[target] = now + 350
                    self._hp_shake_until[target] = now + 220
                    self._hp_flash_until[target] = now + 180
                    self._hp_flash_color[target] = (255, 255, 255)
                    self._popups.append({
                        "player": target,
                        "text": f"-{amt}",
                        "color": settings.NEON_MAGENTA,
                        "until": now + 1000,
                        "born": now,
                    })
            elif etype == "heal":
                target = event["player"]
                amt = event.get("amount", 0)
                if amt > 0:
                    self._hp_flash_until[target] = now + 260
                    self._hp_flash_color[target] = settings.NEON_EMERALD
                    self._popups.append({
                        "player": target,
                        "text": f"+{amt}",
                        "color": settings.NEON_EMERALD,
                        "until": now + 1000,
                        "born": now,
                    })
            elif etype == "shield_blocked":
                target = event["target"]
                self._popups.append({
                    "player": target,
                    "text": "CHẶN!",
                    "color": settings.NEON_CYAN,
                    "until": now + 900,
                    "born": now,
                })
            elif etype in ("revived", "cheat_sheet"):
                target = event.get("player") or event.get("target")
                self._hp_flash_until[target] = now + 500
                self._hp_flash_color[target] = settings.NEON_AMBER
                self._popups.append({
                    "player": target,
                    "text": "CỨU!",
                    "color": settings.NEON_AMBER,
                    "until": now + 1200,
                    "born": now,
                })

    def _after_action(self):
        battle = self.battle
        events = battle.drain_events()
        self._last_events = events
        self._spawn_hp_feedback(events)
        if battle.is_over and not self._recorded:
            self._recorded = True
            if battle.status == STATUS_PLAYER_WINS:
                storyProgress.complete_battle(self.stage_key)
        self._handle_battle_interludes(events)
        self._run_quip_triggers(events)
        if (
            self._ai_controls(battle.current_player)
            and not battle.is_over
            and self._ai_ready_at == 0
        ):
            self._ai_ready_at = pygame.time.get_ticks() + settings.STORY_AI_DELAY_MS
        elif battle.current_player != StoryBattle.ENEMY:
            self._ai_ready_at = 0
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
                    button.set_text(f"Ô {slot + 1}: (trống)")
                else:
                    item = ITEMS_BY_KEY[key]
                    button.set_text(f"{item.name}")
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
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.quip_text is not None
            and self.log_rect.collidepoint(event.pos)
        ):
            self.quip_text = None
            self._pump_quip()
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

    def _update_item_hover(self):
        pos = pygame.mouse.get_pos()
        self._hover_item_desc = ""
        for player, buttons in (
            (StoryBattle.PLAYER, self.player_item_buttons),
            (StoryBattle.ENEMY, self.enemy_item_buttons),
        ):
            slots = self.battle.items[player]
            for slot, button in enumerate(buttons):
                if button.rect.collidepoint(pos) and slot < len(slots) and slots[slot]:
                    item = ITEMS_BY_KEY[slots[slot]]
                    self._hover_item_desc = f"{item.name}: {item.effect}"
                    return

    def _step_hp_anim(self, now_ms):
        prev_ms = self._hp_last_ms or now_ms
        dt = min(0.1, max(0.0, (now_ms - prev_ms) / 1000.0))
        self._hp_last_ms = now_ms
        for pid in (StoryBattle.PLAYER, StoryBattle.ENEMY):
            target = float(self.battle.hp[pid])
            disp = self._hp_disp.get(pid, target)
            trail = self._hp_trail.get(pid, target)
            if target > trail:
                trail = target
            speed = max(28.0, abs(target - disp) * 6.5)
            if disp < target:
                disp = min(target, disp + speed * dt)
            elif disp > target:
                disp = max(target, disp - speed * dt)
            if now_ms >= self._hp_trail_until.get(pid, 0) and trail > disp:
                trail = max(disp, trail - max(22.0, (trail - disp) * 4.5) * dt)
            self._hp_disp[pid] = disp
            self._hp_trail[pid] = trail
        self._popups = [p for p in self._popups if now_ms < p["until"]]

    def update(self):
        super().update()
        now = pygame.time.get_ticks()
        self._update_quip(now)
        self._step_hp_anim(now)
        self._update_item_hover()
        if (
            self._ai_controls(self.battle.current_player)
            and not self._ai_blocked()
        ):
            if self._ai_ready_at == 0:
                self._ai_ready_at = now + settings.STORY_AI_DELAY_MS
            if now >= self._ai_ready_at:
                self._ai_ready_at = 0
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
    def _battle_avatar(self):
        _, speaker = settings.STORY_BATTLE_ART.get(self.stage_key, (None, None))
        if speaker is None:
            return None
        size = settings.STORY_BATTLE_AVATAR_SIZE
        key = ("avatar", speaker, size)
        if key not in self._battle_art_cache:
            image = storyArt.portrait(speaker)
            if image is None:
                return None
            crop_h = round(image.get_height() * 0.55)
            crop_w = min(image.get_width(), round(crop_h * size[0] / size[1]))
            crop = pygame.Rect((image.get_width() - crop_w) // 2, 0, crop_w, crop_h)
            self._battle_art_cache[key] = pygame.transform.smoothscale(
                image.subsurface(crop), size
            )
        return self._battle_art_cache[key]

    def _battle_background(self, surface):
        name, _ = settings.STORY_BATTLE_ART.get(self.stage_key, (None, None))
        path = settings.STORY_BACKGROUNDS.get(name)
        if path is None:
            surface.blit(self.background(surface), (0, 0))
            self._render_bg_fx(surface)
            return
        key = ("background", path, surface.get_size())
        if key not in self._battle_art_cache:
            image = assets.cover(path, surface.get_size()).copy()
            shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            shade.fill((6, 8, 18, settings.STORY_BATTLE_BACKGROUND_DIM))
            image.blit(shade, (0, 0))
            self._battle_art_cache[key] = image
        surface.blit(self._battle_art_cache[key], (0, 0))
        self._render_bg_fx(surface)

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
        cyberUI.frame(surface, rect, border, pygame.time.get_ticks() * 0.001)
        avatar = self._battle_avatar() if player == StoryBattle.ENEMY else None
        avatar_rect = None
        if avatar is not None:
            avatar_rect = avatar.get_rect(topright=(rect.right - 8, rect.top + 8))
            surface.blit(avatar, avatar_rect)
            pygame.draw.rect(surface, accent, avatar_rect, width=1)
        x = rect.left + settings.STORY_PANEL_PADDING
        y = rect.top + 12
        if avatar_rect is not None:
            available = avatar_rect.left - x - 6
            while header and self._header_font.size(header)[0] > available:
                header = header[:-1]
            if header != f"{self.stage['name'].upper()} (O)":
                header = header[:-1] + "…" if header else ""
        header_surf = self._header_font.render(header, True, accent)
        surface.blit(header_surf, (x, y))
        if active and avatar_rect is None:
            tag = self._small_font.render("LƯỢT", True, settings.BG_DEEP)
            pill = tag.get_rect(
                topright=(rect.right - settings.STORY_PANEL_PADDING, y + 2)
            )
            pygame.draw.rect(
                surface, settings.NEON_EMERALD, pill.inflate(12, 4), border_radius=6
            )
            surface.blit(tag, pill)
        y += self._header_font.get_linesize() + 2
        hp = battle.hp[player]
        max_hp = max(1, battle.max_hp[player])
        now_ms = pygame.time.get_ticks()
        hp_surf = self._hp_font.render(
            f"HP {hp}/{max_hp}", True, settings.TEXT_COLOR
        )
        surface.blit(hp_surf, (x, y))
        for popup in self._popups:
            if popup["player"] == player:
                age = max(0, now_ms - popup["born"])
                pop_y = y - int(age * 0.018)
                pop_s = self._small_font.render(popup["text"], True, popup["color"])
                surface.blit(
                    pop_s,
                    pop_s.get_rect(
                        midright=(rect.right - settings.STORY_PANEL_PADDING, pop_y + 12)
                    ),
                )
        y += self._hp_font.get_linesize() + 2
        bars = battle.bars[player]
        per_bar = max(1, battle.hp_per_bar[player])
        disp_remaining = max(0.0, self._hp_disp.get(player, float(hp)))
        trail_remaining = max(0.0, self._hp_trail.get(player, float(hp)))
        disp_vals = [0.0] * bars
        trail_vals = [0.0] * bars
        for bar_index in range(bars - 1, -1, -1):
            disp_vals[bar_index] = min(float(per_bar), disp_remaining)
            disp_remaining -= disp_vals[bar_index]
            trail_vals[bar_index] = min(float(per_bar), trail_remaining)
            trail_remaining -= trail_vals[bar_index]
        shake_x = 0
        if now_ms < self._hp_shake_until.get(player, 0):
            shake_x = 3 if (now_ms // 35) % 2 == 0 else -3
        flash = now_ms < self._hp_flash_until.get(player, 0)
        bar_x = x + shake_x
        bar_w = rect.width - 2 * settings.STORY_PANEL_PADDING
        if avatar_rect is not None and y < avatar_rect.bottom:
            bar_w = avatar_rect.left - x - 6
        import math
        for disp_val, trail_val in zip(disp_vals, trail_vals):
            bar_rect = pygame.Rect(bar_x, y, bar_w, settings.STORY_BAR_HEIGHT)
            pygame.draw.rect(surface, (24, 30, 50), bar_rect, border_radius=4)
            t_ratio = max(0.0, min(1.0, trail_val / per_bar))
            if t_ratio > 0:
                t_rect = bar_rect.copy()
                t_rect.width = int(bar_w * t_ratio)
                pygame.draw.rect(surface, (255, 220, 140), t_rect, border_radius=4)
            ratio = max(0.0, min(1.0, disp_val / per_bar))
            fill_w = int(bar_w * ratio)
            if fill_w > 0:
                fill_rect = bar_rect.copy()
                fill_rect.width = fill_w
                if flash:
                    fill_color = self._hp_flash_color.get(player, (255, 255, 255))
                elif ratio > 0.5:
                    fill_color = settings.NEON_EMERALD
                elif ratio > 0.25:
                    fill_color = settings.NEON_AMBER
                else:
                    pulse = 0.5 + 0.5 * math.sin(now_ms * 0.008)
                    fill_color = (
                        255,
                        int(38 + 40 * pulse),
                        int(90 + 40 * pulse),
                    )
                pygame.draw.rect(surface, fill_color, fill_rect, border_radius=4)
            pygame.draw.rect(surface, accent, bar_rect, width=1, border_radius=4)
            y += settings.STORY_BAR_HEIGHT + settings.STORY_BAR_GAP
        if bars > 1:
            phase = 1 if hp > per_bar else 2
            phase_surf = self._small_font.render(
                f"Giai đoạn {phase}/{bars}", True, settings.CAPTION_COLOR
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
        item_note = "sẵn sàng" if uses_left else "đã dùng lượt này"
        if battle.items_blocked():
            item_note = "đang bị khóa"
        note = self._small_font.render(
            f"Vật phẩm: {item_note}", True, settings.CAPTION_COLOR
        )
        surface.blit(note, (x, y))
        label = self._small_font.render(
            "VẬT PHẨM  (tối đa 1 món/lượt)", True, settings.NEON_AMBER
        )
        surface.blit(label, (x, rect.top + settings.STORY_ITEM_LABEL_OFFSET))
        effects = battle.active_effects(player) or ["Không có hiệu ứng"]
        ey = rect.top + settings.STORY_EFFECTS_TOP
        for line in effects[:6]:
            eff = self._small_font.render(line, True, settings.NEON_AMBER)
            if ey + eff.get_height() > rect.bottom - 6:
                break
            surface.blit(eff, (x, ey))
            ey += eff.get_height() + settings.STORY_EFFECT_GAP
        telemetry = pygame.Rect(x, ey + 6, rect.right - x - 12, rect.bottom - ey - 18)
        cyberUI.telemetry(surface, telemetry, accent, now_ms * 0.001, active)

    def _draw_log(self, surface):
        """Show active hover tooltip, dialogue quip, or recent combat log without covering the board."""
        active_border = (
            settings.NEON_AMBER if self.quip_text else settings.NEON_VIOLET
        )
        pygame.draw.rect(
            surface, (*settings.BG_PANEL, 240), self.log_rect, border_radius=10
        )
        pygame.draw.rect(
            surface, active_border, self.log_rect, width=2 if self.quip_text else 1, border_radius=10
        )
        max_w = self.log_rect.width - settings.STORY_END_TURN_WIDTH - 36
        if self._hover_item_desc:
            lines = _wrap(self._quip_font, self._hover_item_desc, max_w)[:2]
            y = self.log_rect.top + 10
            for line in lines:
                s = self._quip_font.render(line, True, settings.NEON_CYAN)
                surface.blit(s, (self.log_rect.left + 14, y))
                y += self._quip_font.get_linesize() + 2
            return
        if self.quip_text:
            lines = _wrap(self._quip_font, self.quip_text, max_w)[:3]
            y = self.log_rect.top + 10
            for line in lines:
                s = self._quip_font.render(line, True, settings.NEON_AMBER)
                surface.blit(s, (self.log_rect.left + 14, y))
                y += self._quip_font.get_linesize() + 2
            return
        lines = self.battle.log[-settings.STORY_LOG_VISIBLE:]
        y = self.log_rect.top + 8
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
        # Quips now render cleanly inside the bottom log bar so they never hide board stones.
        return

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
        total = len(self._interlude["lines"])
        idx = self._interlude_index + 1
        counter = self._hint_font.render(f"{idx}/{total}", True, settings.CAPTION_COLOR)
        surface.blit(counter, (rect.left + 28, rect.bottom - 38))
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
        self._battle_background(surface)
        self._draw_board_frame(surface, self.board.rect, self.stage.get("accent", settings.NEON_CYAN))
        width = surface.get_width()
        accent = self.stage.get("accent", settings.NEON_CYAN)
        title = self._title_font.render(
            self.stage["name"], True, accent
        )
        surface.blit(title, title.get_rect(midtop=(width // 2, 16)))
        if self.battle.is_over:
            sub_text = "Trận đấu kết thúc"
        elif self.battle.current_player == StoryBattle.PLAYER:
            sub_text = "Lượt của bạn"
        else:
            sub_text = f"Lượt của {self.stage['name']}"
        subtitle = self._small_font.render(
            sub_text,
            True,
            settings.CAPTION_COLOR,
        )
        surface.blit(subtitle, subtitle.get_rect(midtop=(width // 2, 48)))
        self._draw_panel(
            surface, self.left_panel, StoryBattle.PLAYER, "BẠN (X)"
        )
        self._draw_panel(
            surface,
            self.right_panel,
            StoryBattle.ENEMY,
            f"{self.stage['name'].upper()} (O)",
        )
        self._draw_log(surface)
        self.sprites.draw(surface)
        self._draw_board_glass(surface, self.board.rect)
        self._draw_quip(surface)
        if self.battle.is_over:
            self._draw_result(surface)
        self._draw_interlude(surface)
