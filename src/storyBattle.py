"""Story Mode battle rules: HP, Line of 5 damage, Combo and item effects."""
import random

import settings
from board import Board
from gameRule import NormalRule
from items import ITEMS_BY_KEY, roll_starting_items

STATUS_PLAYING = "playing"
STATUS_PLAYER_WINS = "player_wins"
STATUS_ENEMY_WINS = "enemy_wins"
STATUS_DRAW = "draw"


class StoryBattle:
    """Rules engine for one Story Mode stage (normal rule, local two sides)."""

    PLAYER = Board.PLAYER_X
    ENEMY = Board.PLAYER_O

    def __init__(self, board, stage, rng=None, player_hp=None, player_damage=None):
        self.board = board
        self.stage = stage
        self.rng = rng if rng is not None else random.Random()
        player_hp = settings.STORY_PLAYER_HP if player_hp is None else player_hp
        player_damage = (
            settings.STORY_PLAYER_DAMAGE if player_damage is None else player_damage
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
            self.PLAYER: roll_starting_items(self.rng, story=True),
            self.ENEMY: roll_starting_items(self.rng, story=True),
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
        self._configure_board()
        self._begin_turn()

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
                self._finish_turn(player, reset_combo=False, consume_move_lock=False)
                continue
            if self._board_full():
                penalty = (
                    settings.STORY_PENALTY_MULTIPLIER
                    * self.base_damage[self.other(player)]
                )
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
            self._apply_damage(self.other(player), dmg, source=player, kind="line")
            self.board.clear_stones(line)
        if self.is_over:
            self.board._redraw()
            return True
        self._finish_turn(player)
        self._begin_turn()
        return True

    def end_turn(self):
        """End a turn whose move is locked (the opponent may still use items)."""
        if self.is_over or not self.move_locked(self.current_player):
            return False
        player = self.current_player
        self._log(f"{self._name(player)} ended the move-locked turn.")
        self._finish_turn(player)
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
            self._log(
                f"{self._name(target)} took {amount} damage "
                f"({self.hp[target]}/{self.max_hp[target]} HP)."
            )
        self._check_cheat_sheet(target)
        if resolve:
            self._resolve_deaths()
        return amount

    def _check_cheat_sheet(self, target):
        if self.hp[target] > 0 or self.items_blocked():
            return
        slots = self.items[target]
        if "cheat_sheet" not in slots:
            return
        slots[slots.index("cheat_sheet")] = None
        self.hp[target] = settings.STORY_CHEAT_SHEET_HP
        self._log(
            f"{self._name(target)}'s Cheat sheet refused death! "
            f"HP set to {self.hp[target]}."
        )

    def _resolve_deaths(self):
        dead_player = self.hp[self.PLAYER] <= 0
        dead_enemy = self.hp[self.ENEMY] <= 0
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

    def _heal(self, player, amount):
        before = self.hp[player]
        self.hp[player] = min(self.max_hp[player], self.hp[player] + int(amount))
        self._log(
            f"{self._name(player)} healed {self.hp[player] - before} HP "
            f"({self.hp[player]}/{self.max_hp[player]} HP)."
        )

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
            if self.rng.random() < settings.STORY_BAD_APPLE_CHANCE:
                dmg += settings.STORY_BAD_APPLE_BONUS
            self._apply_damage(opponent, dmg, source=player, kind="attack")
        elif key == "calculus_test":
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
