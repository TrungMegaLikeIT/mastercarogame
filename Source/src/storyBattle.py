"""Story Mode battle rules: HP, Line of 5 damage, Combo and item effects."""
import random

import settings
from board import Board
from gameRule import NormalRule
from items import HEAL_ITEMS, ITEMS_BY_KEY, roll_starting_items

STATUS_PLAYING = "playing"
STATUS_PLAYER_WINS = "player_wins"
STATUS_ENEMY_WINS = "enemy_wins"
STATUS_DRAW = "draw"


class StoryBattle:
    """Rules engine for one Story Mode stage (normal rule, local two sides)."""

    PLAYER = Board.PLAYER_X
    ENEMY = Board.PLAYER_O

    def __init__(
        self,
        board,
        stage,
        rng=None,
        player_hp=None,
        player_damage=None,
        unlocked_items=None,
        stage_key=None,
    ):
        self.board = board
        self.stage = stage
        self.stage_key = stage_key
        self._strict_story_items = unlocked_items is not None
        self._story_pool = self._build_story_pool(unlocked_items)
        self.rng = rng if rng is not None else random.Random()
        if player_hp is None:
            player_hp = int(stage.get("player_hp", settings.STORY_PLAYER_HP))
        if player_damage is None:
            player_damage = int(
                stage.get("player_damage", settings.STORY_PLAYER_DAMAGE)
            )
        self.max_hp = {
            self.PLAYER: player_hp,
            self.ENEMY: int(stage["hp"]) * int(stage.get("bars", 1)),
        }
        self.hp = dict(self.max_hp)
        self.bars = {self.PLAYER: 1, self.ENEMY: int(stage.get("bars", 1))}
        self.hp_per_bar = {self.PLAYER: player_hp, self.ENEMY: int(stage["hp"])}
        self.base_damage = {
            self.PLAYER: player_damage,
            self.ENEMY: int(stage["damage"]),
        }
        self.combo = {self.PLAYER: 0, self.ENEMY: 0}
        self.items = {
            self.PLAYER: self._starting_items("player_items"),
            self.ENEMY: self._starting_items("enemy_items"),
        }
        self.current_player = self.PLAYER
        self.status = STATUS_PLAYING
        self.turn_counts = {self.PLAYER: 0, self.ENEMY: 0}
        self.item_uses = 0
        self.scored_this_turn = False
        self.shield = {self.PLAYER: False, self.ENEMY: False}
        self.shield_until = {self.PLAYER: 0, self.ENEMY: 0}
        self.holy_until = {self.PLAYER: None, self.ENEMY: None}
        self.move_lock = {self.PLAYER: False, self.ENEMY: False}
        self.dark_lock = {self.PLAYER: False, self.ENEMY: False}
        self.item_block_owner = None
        self.item_block_until = 0
        self.log = []
        self.events = []
        self.revived = False
        self.cheat_torn = False
        self.cheat_sheet_used = {self.PLAYER: False, self.ENEMY: False}
        self.mu_hit_player = False
        self._cycle_index = {self.PLAYER: 0, self.ENEMY: 0}
        self._low_emitted = set()
        self._board_full_emitted = False
        self._configure_board()
        self._begin_turn()

    # -- events ----------------------------------------------------------
    def _emit(self, event):
        self.events.append(event)

    def drain_events(self):
        events = self.events
        self.events = []
        return events

    def _build_story_pool(self, unlocked_items):
        if unlocked_items is None:
            return None
        pool = set(settings.STORY_INITIAL_ITEMS) | set(unlocked_items)
        pool.discard("dark_lock")
        pool.discard("chocolate_bar")
        return tuple(sorted(pool))

    def _starting_items(self, key):
        if key in self.stage:
            items = list(self.stage[key])[: settings.STORY_ITEM_SLOTS]
            # In Story Mode, normal enemies only hold items the player has unlocked.
            if (
                key == "enemy_items"
                and self._story_pool is not None
                and self.stage_key in settings.STORY_NORMAL_BATTLES
            ):
                allowed = set(self._story_pool)
                filtered = [item for item in items if item in allowed]
                while len(filtered) < settings.STORY_ITEM_SLOTS:
                    filtered.append(
                        roll_starting_items(
                            self.rng, count=1, story=True, pool=self._story_pool
                        )[0]
                    )
                return filtered
            return items
        return roll_starting_items(
            self.rng, story=True, pool=self._story_pool
        )

    # -- setup / helpers ------------------------------------------------
    def _configure_board(self):
        self.board.clear_lines = True
        self.board.set_rule(NormalRule())
        self.board.reset()

    @staticmethod
    def other(player):
        return StoryBattle.ENEMY if player == StoryBattle.PLAYER else StoryBattle.PLAYER

    @property
    def is_over(self):
        return self.status != STATUS_PLAYING

    @property
    def player_won(self):
        return self.status == STATUS_PLAYER_WINS

    def _name(self, player):
        if player == self.PLAYER:
            return "Player"
        return self.stage.get("name", "Enemy")

    def _log(self, message):
        self.log.append(message)
        if len(self.log) > settings.STORY_LOG_LIMIT:
            del self.log[: -settings.STORY_LOG_LIMIT]

    def _sync_board(self):
        if not self.board.is_over:
            self.board.current_player = self.current_player

    def items_blocked(self):
        return self.item_block_owner is not None

    def move_locked(self, player=None):
        player = self.current_player if player is None else player
        return bool(self.move_lock.get(player, False))

    def can_use_item(self, player, slot):
        if self.is_over or player != self.current_player:
            return False
        if self.item_uses >= settings.STORY_ITEM_USES_PER_TURN:
            return False
        if self.items_blocked():
            return False
        slots = self.items.get(player, ())
        if not 0 <= slot < len(slots):
            return False
        key = slots[slot]
        if key is None:
            return False
        if self._strict_story_items and player == self.PLAYER:
            if key == "dark_lock":
                return False
            if key == "chocolate_bar" and not self.stage.get("allow_chocolate_bar"):
                return False
        return not ITEMS_BY_KEY[key].passive

    # -- turn lifecycle -------------------------------------------------
    def _begin_turn(self):
        guard = 0
        while not self.is_over and guard < 16:
            guard += 1
            player = self.current_player
            self.turn_counts[player] += 1
            self.item_uses = 0
            self.scored_this_turn = False
            self._sync_board()
            if self.dark_lock[player]:
                self.dark_lock[player] = False
                self.combo[player] = 0
                self._log(f"{self._name(player)} is Dark locked - turn skipped.")
                self._emit({"type": "dark_skip", "player": player})
                self._finish_turn(player, reset_combo=False, consume_move_lock=False)
                continue
            if self._board_full():
                penalty = (
                    settings.STORY_PENALTY_MULTIPLIER
                    * self.base_damage[self.other(player)]
                )
                self._emit({"type": "cant_move", "player": player})
                self._log(
                    f"{self._name(player)} cannot move: takes {penalty} damage, "
                    "board reset."
                )
                self._apply_damage(
                    player, penalty, source=self.other(player), kind="penalty"
                )
                if self.is_over:
                    return
                self.board.reset()
                self._sync_board()
            self._grant_turn_item(player)
            if player == self.ENEMY and self.stage.get("auto_enemy_item"):
                self._auto_enemy_item()
            return

    def _grant_turn_item(self, player):
        side = "player" if player == self.PLAYER else "enemy"
        cycle = self.stage.get(f"{side}_item_cycle")
        if not cycle:
            return
        slots = self.items[player]
        if all(key is not None for key in slots):
            return
        key = cycle[self._cycle_index[player] % len(cycle)]
        self._cycle_index[player] += 1
        slots[slots.index(None)] = key
        kind = "heal" if key in HEAL_ITEMS else "attack"
        self._log(f"{self._name(player)} received {ITEMS_BY_KEY[key].name}.")
        self._emit({
            "type": "item_granted",
            "player": player,
            "key": key,
            "kind": kind,
        })

    def _auto_enemy_item(self):
        if self.items_blocked() or self.item_uses > 0:
            return
        slots = self.items[self.ENEMY]
        for slot in range(len(slots)):
            if self.can_use_item(self.ENEMY, slot):
                self.use_item(self.ENEMY, slot)
                return

    def _finish_turn(self, player, reset_combo=True, consume_move_lock=True):
        if reset_combo and not self.scored_this_turn:
            self.combo[player] = 0
        if consume_move_lock:
            self.move_lock[player] = False
        until = self.holy_until[player]
        if until is not None and self.turn_counts[player] + 1 >= until:
            self.holy_until[player] = None
            self._log(f"{self._name(player)}'s Holy water wore off.")
        if (
            self.item_block_owner == player
            and self.turn_counts[player] + 1 >= self.item_block_until
        ):
            self.item_block_owner = None
            self.item_block_until = 0
            self._log("Chocolate bar: item effects are no longer blocked.")
        other = self.other(player)
        if (
            self.shield[other]
            and self.turn_counts[player] >= self.shield_until[other]
        ):
            self.shield[other] = False
            self._log(f"{self._name(other)}'s Shield expired.")
        if not self.is_over:
            self.current_player = other

    def _board_full(self):
        return all(
            cell != Board.EMPTY for row in self.board.grid for cell in row
        )

    # -- player actions -------------------------------------------------
    def place(self, row, col):
        if self.is_over or self.move_locked(self.current_player):
            return False
        player = self.current_player
        self._sync_board()
        if not self.board.place(row, col):
            return False
        self._emit({"type": "move", "by": player})
        combo_was = self.combo[player]
        line = list(self.board.last_line)
        if line:
            dmg = self.base_damage[player] + self.combo[player]
            combo_before = self.combo[player]
            self.combo[player] += 1
            self.scored_this_turn = True
            self._log(
                f"{self._name(player)} made a Line of 5: {dmg} damage "
                f"(DMG {self.base_damage[player]} + Combo {combo_before})."
            )
            self._emit({
                "type": "line",
                "by": player,
                "dmg": dmg,
                "combo": combo_before,
                "combo_after": self.combo[player],
            })
            self._apply_damage(self.other(player), dmg, source=player, kind="line")
            self.board.clear_stones(line)
        if self.is_over:
            self.board._redraw()
            return True
        self._finish_turn(player)
        if not line and combo_was > 0:
            self._emit({"type": "combo_reset", "by": player})
        self._check_board_almost_full()
        self._begin_turn()
        return True

    def _check_board_almost_full(self):
        if self._board_full_emitted:
            return
        total = self.board.rows * self.board.cols
        occupied = sum(
            1
            for row in self.board.grid
            for cell in row
            if cell != Board.EMPTY
        )
        if occupied / max(1, total) >= settings.STORY_BOARD_FULL_RATIO:
            self._board_full_emitted = True
            self._emit({"type": "board_almost_full"})

    def end_turn(self):
        """End a turn whose move is locked (the opponent may still use items)."""
        if self.is_over or not self.move_locked(self.current_player):
            return False
        player = self.current_player
        combo_was = self.combo[player]
        self._log(f"{self._name(player)} ended the move-locked turn.")
        self._finish_turn(player)
        if combo_was > 0:
            self._emit({"type": "combo_reset", "by": player})
        self._begin_turn()
        return True

    def use_item(self, player, slot):
        if not self.can_use_item(player, slot):
            return False
        key = self.items[player][slot]
        self.items[player][slot] = None
        self.item_uses += 1
        item = ITEMS_BY_KEY[key]
        self._log(f"{self._name(player)} used {item.name}.")
        self._emit({"type": "item_used", "by": player, "key": key})
        if self.move_lock.get(player):
            self._emit({"type": "item_while_locked", "by": player, "key": key})
        self._apply_item(player, key)
        self._sync_board()
        return True

    # -- damage / healing ----------------------------------------------
    def _apply_damage(self, target, amount, source, kind="attack", resolve=True):
        """Apply one damage event. Kind: line/attack/penalty/self/unblockable."""
        if self.is_over or amount <= 0:
            return 0
        amount = int(amount)
        if kind != "unblockable" and target != source:
            if (
                kind in ("line", "attack")
                and source == self.other(target)
                and self.shield[target]
            ):
                self.shield[target] = False
                self._log(
                    f"{self._name(target)}'s Shield blocked {amount} damage."
                )
                self._emit({"type": "shield_blocked", "target": target})
                return 0
        if kind != "unblockable" and self.holy_until[target] is not None:
            before = amount
            amount = max(
                0, amount - settings.STORY_HOLY_WATER_REDUCTION
            )
            reduced = before - amount
            if reduced > 0:
                self._log(
                    f"{self._name(target)}'s Holy water reduced damage by {reduced}."
                )
        if amount > 0:
            self.hp[target] = max(0, self.hp[target] - amount)
            if (
                target == self.PLAYER
                and self.stage.get("cannot_lose")
                and self.hp[target] <= 0
            ):
                self.hp[target] = 1
            self._log(
                f"{self._name(target)} took {amount} damage "
                f"({self.hp[target]}/{self.max_hp[target]} HP)."
            )
            self._emit({
                "type": "damage",
                "target": target,
                "source": source,
                "kind": kind,
                "amount": amount,
                "hp": self.hp[target],
                "max_hp": self.max_hp[target],
            })
            self._check_low_hp(target)
        self._check_cheat_sheet(target)
        if resolve:
            self._resolve_deaths()
        return amount

    def _check_low_hp(self, player):
        if player in self._low_emitted or self.hp[player] <= 0:
            return
        if self.hp[player] <= self.max_hp[player] * settings.STORY_LOW_HP_RATIO:
            self._low_emitted.add(player)
            self._emit({"type": "low_hp", "player": player})

    def _check_cheat_sheet(self, target):
        if self.hp[target] > 0 or self.items_blocked():
            return
        if self.stage.get("revive_hp"):
            return
        slots = self.items[target]
        if "cheat_sheet" not in slots:
            return
        slots[slots.index("cheat_sheet")] = None
        self.cheat_sheet_used[target] = True
        restore = int(
            self.stage.get("cheat_sheet_hp", settings.STORY_CHEAT_SHEET_HP)
        )
        self.hp[target] = restore
        self._log(
            f"{self._name(target)}'s Cheat sheet refused death! "
            f"HP set to {self.hp[target]}."
        )
        self._emit({"type": "cheat_sheet", "target": target})
        if target == self.PLAYER and self.stage.get("cheat_sheet_tear"):
            self.cheat_torn = True
            self._emit({"type": "cheat_torn"})

    def _resolve_deaths(self):
        dead_player = self.hp[self.PLAYER] <= 0
        dead_enemy = self.hp[self.ENEMY] <= 0
        if dead_enemy and self.stage.get("revive_hp") and not self.revived:
            self.revived = True
            self.cheat_sheet_used[self.ENEMY] = True
            self.hp[self.ENEMY] = int(self.stage["revive_hp"])
            slots = self.items[self.ENEMY]
            if "cheat_sheet" in slots:
                slots[slots.index("cheat_sheet")] = None
            self._log(
                f"{self._name(self.ENEMY)}'s Cheat sheet glows: "
                f"HP restored to {self.hp[self.ENEMY]}."
            )
            self._emit({"type": "revived", "player": self.ENEMY})
            dead_enemy = False
            if not dead_player:
                return
        if not dead_player and not dead_enemy:
            return
        if dead_player and dead_enemy:
            self.status = STATUS_DRAW
            self.board.status = Board.STATUS_DRAW
            self._log("Both sides fall - Draw.")
        elif dead_enemy:
            self.status = STATUS_PLAYER_WINS
            self.board.status = Board.STATUS_X_WINS
            self._log("Enemy defeated - Victory!")
        else:
            self.status = STATUS_ENEMY_WINS
            self.board.status = Board.STATUS_O_WINS
            self._log("Player defeated - Defeat.")
        self.board.win_cells = []
        self.board._redraw()
        self._emit({"type": "game_over", "status": self.status})

    def _heal(self, player, amount):
        before = self.hp[player]
        self.hp[player] = min(self.max_hp[player], self.hp[player] + int(amount))
        healed = self.hp[player] - before
        self._log(
            f"{self._name(player)} healed {healed} HP "
            f"({self.hp[player]}/{self.max_hp[player]} HP)."
        )
        self._emit({"type": "heal", "player": player, "amount": healed})
        if player == self.PLAYER and self.mu_hit_player:
            self._emit({"type": "heal_after_mu", "player": player})

    # -- items ----------------------------------------------------------
    def _apply_item(self, player, key):
        opponent = self.other(player)
        if key == "cookie":
            self._heal(player, settings.STORY_HEAL_COOKIE)
        elif key == "apple":
            self._heal(player, settings.STORY_HEAL_APPLE)
        elif key == "ice_cream":
            self._heal(player, settings.STORY_HEAL_ICE_CREAM)
        elif key == "bad_apple":
            dmg = settings.STORY_BAD_APPLE_DAMAGE
            bonus = self.rng.random() < settings.STORY_BAD_APPLE_CHANCE
            if bonus:
                dmg += settings.STORY_BAD_APPLE_BONUS
            self._emit({
                "type": "bad_apple",
                "by": player,
                "target": opponent,
                "bonus": bonus,
                "amount": dmg,
            })
            self._apply_damage(opponent, dmg, source=player, kind="attack")
        elif key == "calculus_test":
            self._emit({"type": "calculus", "by": player})
            amount = settings.STORY_CALCULUS_DAMAGE
            self._apply_damage(
                self.PLAYER, amount, source=player, kind="unblockable", resolve=False
            )
            self._apply_damage(
                self.ENEMY, amount, source=player, kind="unblockable", resolve=False
            )
            self._resolve_deaths()
        elif key == "mu_jersey":
            if self.rng.random() < settings.STORY_MU_JERSEY_SELF_CHANCE:
                target = player
            else:
                target = opponent
            self._log(f"MU Jersey targets {self._name(target)}.")
            if target == self.PLAYER:
                self.mu_hit_player = True
            self._emit({
                "type": "mu_jersey",
                "by": player,
                "target": target,
                "self": target == player,
            })
            kind = "self" if target == player else "attack"
            self._apply_damage(
                target, settings.STORY_MU_JERSEY_DAMAGE, source=player, kind=kind
            )
        elif key == "shield":
            self.shield[player] = True
            self.shield_until[player] = self.turn_counts[opponent] + 1
            self._log(
                f"{self._name(player)} raised a Shield against the next attack."
            )
        elif key == "holy_water":
            self.holy_until[player] = self.turn_counts[player] + 2
            self._log(f"{self._name(player)} is protected by Holy water.")
        elif key == "calculator":
            occupied = [
                (row, col)
                for row in range(self.board.rows)
                for col in range(self.board.cols)
                if self.board.grid[row][col] != Board.EMPTY
            ]
            if not occupied:
                self._log("Calculator found no stone to erase.")
            else:
                row, col = occupied[self.rng.randrange(len(occupied))]
                self.board.clear_stones([(row, col)])
                self._log(f"Calculator erased cell ({row}, {col}).")
        elif key == "lock":
            self.move_lock[opponent] = True
            self._log(f"{self._name(opponent)}'s next move is locked.")
        elif key == "dark_lock":
            self.dark_lock[opponent] = True
            self._log(f"{self._name(opponent)}'s next turn is Dark locked.")
        elif key == "chocolate_bar":
            player_had = (
                self.shield[self.PLAYER]
                or self.holy_until[self.PLAYER] is not None
                or self.move_lock[self.PLAYER]
                or self.dark_lock[self.PLAYER]
            )
            enemy_had = (
                self.shield[self.ENEMY]
                or self.holy_until[self.ENEMY] is not None
                or self.move_lock[self.ENEMY]
                or self.dark_lock[self.ENEMY]
            )
            self.shield = {self.PLAYER: False, self.ENEMY: False}
            self.shield_until = {self.PLAYER: 0, self.ENEMY: 0}
            self.holy_until = {self.PLAYER: None, self.ENEMY: None}
            self.move_lock = {self.PLAYER: False, self.ENEMY: False}
            self.dark_lock = {self.PLAYER: False, self.ENEMY: False}
            self.item_block_owner = player
            self.item_block_until = self.turn_counts[player] + 2
            self._log(
                "Chocolate bar cleared all active item effects and blocked "
                f"items until the end of {self._name(player)}'s next turn."
            )
            self._emit({
                "type": "effects_cleared",
                "by": player,
                "player_had": player_had,
                "enemy_had": enemy_had,
            })

    # -- UI helpers -----------------------------------------------------
    def active_effects(self, player):
        lines = []
        if self.shield.get(player):
            lines.append("Shield: blocks next attack")
        if self.holy_until.get(player) is not None:
            lines.append("Holy water: -2 incoming dmg")
        if self.move_lock.get(player):
            lines.append("Move locked (items allowed)")
        if self.dark_lock.get(player):
            lines.append("Dark lock: next turn skipped")
        if self.item_block_owner is not None:
            if self.item_block_owner == player:
                lines.append("Chocolate bar: items blocked (you)")
            else:
                lines.append("Chocolate bar: items blocked")
        return lines

    def can_end_turn(self):
        return not self.is_over and self.move_locked(self.current_player)
