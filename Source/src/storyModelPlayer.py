"""Story Mode item-aware AI: encoder, exact checkpoint network and action choices.

The network matches ``caro-ai-item-v1.pt`` (``CaroItemNet32x5`` from the
training branch) and consumes 3 board planes plus 16 scalar state channels.
"""

from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

import settings
from board import Board
from items import ITEMS_BY_KEY
from storyBattle import StoryBattle

BOARD_SIZE = 15
BOARD_ACTIONS = BOARD_SIZE * BOARD_SIZE
INPUT_PLANES = 3
EXTRA_CHANNELS = 16
TOTAL_CHANNELS = INPUT_PLANES + EXTRA_CHANNELS
CHANNELS = 32
RES_BLOCKS = 5
POLICY_CHANNELS = 16
VALUE_CHANNELS = 4

# Index 0 means "skip item"; 1..12 follow the old training item IDs.
MODEL_ITEM_KEYS = (
    None,
    "cookie",
    "apple",
    "ice_cream",
    "bad_apple",
    "calculus_test",
    "cheat_sheet",
    "mu_jersey",
    "shield",
    "holy_water",
    "calculator",
    "lock",
    "chocolate_bar",
)
NUM_ITEM_ACTIONS = len(MODEL_ITEM_KEYS)
MODEL_ITEM_INDEX = {
    key: index for index, key in enumerate(MODEL_ITEM_KEYS) if key is not None
}
CHECKPOINT_METADATA = {"size": BOARD_SIZE, "win_len": 5, "base_dmg": 10}


class StoryResBlock(nn.Module):
    def __init__(self, channels=CHANNELS):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
        self.bn1 = nn.BatchNorm2d(channels)
        self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
        self.bn2 = nn.BatchNorm2d(channels)

    def forward(self, x):
        out = F.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        return F.relu(out + x)


class StoryItemNet(nn.Module):
    """Exact layer layout of the supplied Story Mode item checkpoint."""

    def __init__(
        self,
        board_size=BOARD_SIZE,
        channels=CHANNELS,
        num_blocks=RES_BLOCKS,
        extra_channels=EXTRA_CHANNELS,
    ):
        super().__init__()
        self.board_size = board_size
        self.conv_init = nn.Conv2d(
            INPUT_PLANES + extra_channels, channels, kernel_size=3, padding=1
        )
        self.bn_init = nn.BatchNorm2d(channels)
        self.res_blocks = nn.ModuleList(
            [StoryResBlock(channels) for _ in range(num_blocks)]
        )

        self.policy_conv1 = nn.Conv2d(channels, POLICY_CHANNELS, kernel_size=1)
        self.policy_bn1 = nn.BatchNorm2d(POLICY_CHANNELS)
        self.policy_conv2 = nn.Conv2d(POLICY_CHANNELS, 1, kernel_size=1)

        self.item_head = nn.Sequential(
            nn.Linear(channels + extra_channels, 64),
            nn.ReLU(),
            nn.Linear(64, NUM_ITEM_ACTIONS),
        )

        self.value_conv = nn.Conv2d(channels, VALUE_CHANNELS, kernel_size=1)
        self.value_bn = nn.BatchNorm2d(VALUE_CHANNELS)
        self.value_fc1 = nn.Linear(
            VALUE_CHANNELS * board_size * board_size, 64
        )
        self.value_fc2 = nn.Linear(64, 1)

    def forward(self, x):
        extra_vec = x[:, INPUT_PLANES:, 0, 0]
        h = F.relu(self.bn_init(self.conv_init(x)))
        for block in self.res_blocks:
            h = block(h)

        policy = F.relu(self.policy_bn1(self.policy_conv1(h)))
        board_logits = self.policy_conv2(policy).flatten(1)

        item_logits = self.item_head(
            torch.cat([h.mean(dim=(2, 3)), extra_vec], dim=1)
        )

        value = F.relu(self.value_bn(self.value_conv(h))).flatten(1)
        value = F.relu(self.value_fc1(value))
        value = torch.tanh(self.value_fc2(value)).squeeze(-1)
        return board_logits, item_logits, value


def resolve_checkpoint_path(path):
    """Find a checkpoint given an absolute path or a repo/src-relative path."""
    raw = Path(path).expanduser()
    if raw.is_absolute():
        if raw.is_file():
            return raw
        raise FileNotFoundError(f"Story AI checkpoint not found: {raw}")
    here = Path(__file__).resolve().parent
    candidates = [
        Path.cwd() / raw,
        here / raw,
        here.parent / raw,
        here.parent / "models" / raw,
        Path.cwd() / "models" / raw,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Story AI checkpoint not found: {path}")


def _remaining_effect_turns(battle, player, until):
    if until is None:
        return 0.0
    turns = int(until) - int(battle.turn_counts.get(player, 0))
    if battle.current_player != player:
        turns -= 1
    return max(0, min(2, turns)) / 2.0


def _cheat_sheet_used(battle, player):
    flags = getattr(battle, "cheat_sheet_used", None)
    if isinstance(flags, dict) and player in flags:
        return bool(flags[player])
    if player == StoryBattle.PLAYER:
        return bool(getattr(battle, "cheat_torn", False))
    return bool(getattr(battle, "revived", False))


def encode_state(battle, player=None):
    """Return the (19, 15, 15) float32 observation for ``player``."""
    player = battle.current_player if player is None else player
    if player not in (StoryBattle.PLAYER, StoryBattle.ENEMY):
        raise ValueError(f"Unknown Story player: {player!r}")
    grid = np.asarray(battle.board.grid, dtype=np.int32)
    if grid.shape != (BOARD_SIZE, BOARD_SIZE):
        raise ValueError(
            f"Story AI expects a {BOARD_SIZE}x{BOARD_SIZE} board, "
            f"got {grid.shape}"
        )

    opponent = StoryBattle.other(player)
    planes = np.zeros(
        (TOTAL_CHANNELS, BOARD_SIZE, BOARD_SIZE), dtype=np.float32
    )
    planes[0] = (grid == player).astype(np.float32)
    planes[1] = (grid == opponent).astype(np.float32)
    planes[2] = (grid == Board.EMPTY).astype(np.float32)

    me_hp = float(battle.hp.get(player, 0.0))
    opp_hp = float(battle.hp.get(opponent, 0.0))
    me_max_hp = max(1.0, float(battle.max_hp.get(player, 1.0)))
    opp_max_hp = max(1.0, float(battle.max_hp.get(opponent, 1.0)))
    me_combo = float(battle.combo.get(player, 0))
    opp_combo = float(battle.combo.get(opponent, 0))

    if battle.item_block_owner == player:
        choco_turns = _remaining_effect_turns(
            battle, player, battle.item_block_until
        )
    else:
        choco_turns = 0.0
    if battle.item_block_owner == opponent:
        opp_choco_turns = _remaining_effect_turns(
            battle, opponent, battle.item_block_until
        )
    else:
        opp_choco_turns = 0.0

    scalars = (
        me_hp / me_max_hp,
        opp_hp / opp_max_hp,
        min(1.0, me_combo / 10.0),
        min(1.0, opp_combo / 10.0),
        1.0 if battle.shield.get(player) else 0.0,
        1.0 if battle.shield.get(opponent) else 0.0,
        _remaining_effect_turns(
            battle, player, battle.holy_until.get(player)
        ),
        _remaining_effect_turns(
            battle, opponent, battle.holy_until.get(opponent)
        ),
        1.0 if battle.move_locked(player) else 0.0,
        1.0 if battle.move_locked(opponent) else 0.0,
        choco_turns,
        opp_choco_turns,
        0.0 if _cheat_sheet_used(battle, player) else 1.0,
        0.0 if _cheat_sheet_used(battle, opponent) else 1.0,
        min(1.0, float(battle.base_damage.get(player, 10)) / 30.0),
        min(1.0, float(battle.base_damage.get(opponent, 10)) / 30.0),
    )
    for offset, value in enumerate(scalars):
        planes[INPUT_PLANES + offset].fill(float(value))
    return planes


def board_action_mask(battle, player=None):
    """Legal board placements: empty cells while the move is unlocked."""
    player = battle.current_player if player is None else player
    mask = np.zeros(BOARD_ACTIONS, dtype=bool)
    if (
        battle.is_over
        or player != battle.current_player
        or battle.move_locked(player)
    ):
        return mask
    grid = np.asarray(battle.board.grid)
    if grid.shape != (BOARD_SIZE, BOARD_SIZE):
        raise ValueError(
            f"Story AI expects a {BOARD_SIZE}x{BOARD_SIZE} board, "
            f"got {grid.shape}"
        )
    mask[:] = (grid.reshape(-1) == Board.EMPTY)
    return mask


def item_action_mask(battle, player=None):
    """Legal item actions: index 0 skip plus usable mapped items."""
    player = battle.current_player if player is None else player
    mask = np.zeros(NUM_ITEM_ACTIONS, dtype=bool)
    if battle.is_over or player != battle.current_player:
        return mask
    mask[0] = True
    slots = battle.items.get(player, ())
    for slot, key in enumerate(slots):
        if key is None:
            continue
        index = MODEL_ITEM_INDEX.get(key)
        if index is None:
            # Story-only dark_lock has no output logit in the supplied head.
            continue
        if ITEMS_BY_KEY[key].passive:
            continue
        if battle.can_use_item(player, slot):
            mask[index] = True
    return mask


def _would_make_line(grid, row, col, player, rule, win_length):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    for step_row, step_col in ((0, 1), (1, 0), (1, 1), (1, -1)):
        count = 1
        ends = []
        for sign in (1, -1):
            r = row + step_row * sign
            c = col + step_col * sign
            while (
                0 <= r < rows
                and 0 <= c < cols
                and grid[r][c] == player
            ):
                count += 1
                r += step_row * sign
                c += step_col * sign
            ends.append((r, c))
        if count < win_length:
            continue
        start_r, start_c = ends[0]
        end_r, end_c = ends[1]
        open_start = (
            0 <= start_r < rows
            and 0 <= start_c < cols
            and grid[start_r][start_c] == Board.EMPTY
        )
        open_end = (
            0 <= end_r < rows
            and 0 <= end_c < cols
            and grid[end_r][end_c] == Board.EMPTY
        )
        if rule.accepts(count, open_start, open_end, win_length):
            return True
    return False


class StoryAdvisor:
    """Deterministic legal safety layer for Story turns (no torch, no RNG).

    It only reports an action when it can prove an immediate lethal move,
    an immediate defensive block, or a clearly useful heal/defensive item.
    Otherwise ``safety_action`` returns ``None`` so the legacy model choice
    remains in control.  It always considers ``dark_lock`` legally even
    though the v1 model head has no logit for it.
    """

    DEFENSIVE_ITEMS = ("dark_lock", "lock", "shield", "holy_water")
    HEAL_ITEMS = ("cookie", "apple", "ice_cream")

    @staticmethod
    def legal_item_slots(battle, player):
        slots = battle.items.get(player, ())
        legal = []
        for slot in range(len(slots)):
            if battle.can_use_item(player, slot):
                legal.append((slot, slots[slot]))
        return legal

    @staticmethod
    def _find_item(battle, player, keys):
        slots = battle.items.get(player, ())
        for key in keys:
            for slot in range(len(slots)):
                if slots[slot] == key and battle.can_use_item(player, slot):
                    return slot
        return None

    @staticmethod
    def winning_cells(battle, player):
        grid = battle.board.grid
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        rule = battle.board.rule
        win_length = getattr(battle.board, "win_length", settings.WIN_LENGTH)
        wins = []
        for row in range(rows):
            for col in range(cols):
                if grid[row][col] != Board.EMPTY:
                    continue
                if _would_make_line(grid, row, col, player, rule, win_length):
                    wins.append((row, col))
        return wins

    @staticmethod
    def default_move(battle, player):
        if battle.move_locked(player):
            return None
        grid = battle.board.grid
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        if not rows or not cols:
            return None
        center = (rows // 2, cols // 2)
        if grid[center[0]][center[1]] == Board.EMPTY:
            return center
        best_score = -1
        best_move = None
        for row in range(rows):
            for col in range(cols):
                if grid[row][col] != Board.EMPTY:
                    continue
                score = 0
                for near_row in range(max(0, row - 1), min(rows, row + 2)):
                    for near_col in range(max(0, col - 1), min(cols, col + 2)):
                        if grid[near_row][near_col] != Board.EMPTY:
                            score += 1
                if score > best_score:
                    best_score = score
                    best_move = (row, col)
        return best_move

    @classmethod
    def _action(cls, battle, player, item_slot=None, move=None):
        if item_slot is not None and not battle.can_use_item(player, item_slot):
            item_slot = None
        if battle.move_locked(player):
            move = None
            end_turn = bool(battle.can_end_turn())
            return {"item_slot": item_slot, "move": None, "end_turn": end_turn}
        grid = battle.board.grid
        if (
            not isinstance(move, (tuple, list))
            or len(move) != 2
            or not (0 <= move[0] < len(grid) and 0 <= move[1] < len(grid[0]))
            or grid[move[0]][move[1]] != Board.EMPTY
        ):
            move = cls.default_move(battle, player)
        end_turn = False
        if move is None and battle.can_end_turn():
            end_turn = True
        return {
            "item_slot": item_slot,
            "move": move,
            "end_turn": end_turn,
        }

    def safety_action(self, battle, player=None):
        player = battle.current_player if player is None else player
        if battle.is_over or player != battle.current_player:
            return None
        opponent = StoryBattle.other(player)
        if player not in (battle.PLAYER, battle.ENEMY):
            return None
        slots = battle.items.get(player, ())
        move_locked = battle.move_locked(player)

        # 1) Immediate lethal board move.
        if not move_locked:
            own_wins = self.winning_cells(battle, player)
            if own_wins:
                return self._action(battle, player, None, own_wins[0])

        # 2) Immediate lethal item (Calculus test damages both sides).
        calculus_slot = self._find_item(battle, player, ("calculus_test",))
        if calculus_slot is not None:
            damage = int(settings.STORY_CALCULUS_DAMAGE)
            enemy_hp = battle.hp.get(opponent, 0)
            own_hp = battle.hp.get(player, 0)
            enemy_revives = bool(
                battle.stage.get("revive_hp") and not getattr(battle, "revived", False)
            )
            survives = (
                own_hp > damage
                or bool(battle.stage.get("cannot_lose"))
                or "cheat_sheet" in slots
            )
            if enemy_hp <= damage and survives and not enemy_revives:
                return self._action(
                    battle, player, calculus_slot, self.default_move(battle, player)
                )

        # 3) Immediate threat: prevent the opponent's next turn or block their
        # winning cell.  Defensive items are checked first so Dark lock/Lock/
        # Shield are actually used when present (including dark_lock, which
        # the v1 model head cannot select).
        enemy_wins = self.winning_cells(battle, opponent)
        if enemy_wins:
            defensive = self._find_item(battle, player, self.DEFENSIVE_ITEMS)
            if defensive is not None:
                return self._action(
                    battle, player, defensive, self.default_move(battle, player)
                )
            if not move_locked:
                return self._action(battle, player, None, enemy_wins[0])

        # 4) Low HP: heal or raise a defensive item when a hit could be lethal.
        hp = battle.hp.get(player, 0)
        max_hp = battle.max_hp.get(player, 0)
        enemy_damage = (
            battle.base_damage.get(opponent, 10) + battle.combo.get(opponent, 0)
        )
        if hp < max_hp and (
            hp <= max_hp * 0.7 or hp <= enemy_damage
        ):
            heal_slot = self._find_item(battle, player, self.HEAL_ITEMS)
            if heal_slot is not None:
                return self._action(
                    battle, player, heal_slot, self.default_move(battle, player)
                )
            if hp <= enemy_damage:
                defensive = self._find_item(
                    battle, player, ("shield", "holy_water", "dark_lock", "lock")
                )
                if defensive is not None:
                    return self._action(
                        battle, player, defensive, self.default_move(battle, player)
                    )
        return None

    def choose_turn_action(self, battle, player=None):
        player = battle.current_player if player is None else player
        action = {"item_slot": None, "move": None, "end_turn": False}
        if battle.is_over or player != battle.current_player:
            return action
        safe = self.safety_action(battle, player)
        if safe is not None:
            return safe
        return self._action(battle, player)


class StoryModelPlayer:
    """Runs the supplied Story Mode item checkpoint on a ``StoryBattle``."""

    def __init__(self, checkpoint_path=None):
        if checkpoint_path is None:
            checkpoint_path = settings.STORY_AI_CHECKPOINT
        self.checkpoint_path = resolve_checkpoint_path(checkpoint_path)
        checkpoint = torch.load(
            self.checkpoint_path, map_location="cpu", weights_only=True
        )
        if not isinstance(checkpoint, dict):
            raise ValueError("Unsupported Story AI checkpoint format")
        for key, expected in CHECKPOINT_METADATA.items():
            actual = checkpoint.get(key)
            if actual != expected:
                raise ValueError(
                    f"Unsupported Story AI checkpoint metadata: "
                    f"{key}={actual!r} (expected {expected!r})"
                )
        state_dict = checkpoint.get("model_state_dict")
        if not isinstance(state_dict, dict):
            raise ValueError(
                "Story AI checkpoint is missing model_state_dict"
            )

        self.size = int(checkpoint["size"])
        self.win_len = int(checkpoint["win_len"])
        self.base_dmg = int(checkpoint["base_dmg"])
        self.model = StoryItemNet(
            board_size=self.size,
            channels=CHANNELS,
            num_blocks=RES_BLOCKS,
            extra_channels=EXTRA_CHANNELS,
        )
        try:
            self.model.load_state_dict(state_dict, strict=True)
        except (RuntimeError, TypeError) as exc:
            raise ValueError("Invalid Story AI checkpoint weights") from exc
        self.model.eval()

    def predict(self, battle, player=None):
        player = battle.current_player if player is None else player
        observation = encode_state(battle, player)
        tensor = torch.from_numpy(observation).unsqueeze(0)
        with torch.inference_mode():
            board_logits, item_logits, value = self.model(tensor)
        return (
            board_logits[0].detach().cpu().numpy(),
            item_logits[0].detach().cpu().numpy(),
            float(value[0].detach().cpu().item()),
        )

    def choose_turn_action(self, battle, player=None):
        player = battle.current_player if player is None else player
        action = {"item_slot": None, "move": None, "end_turn": False}
        if battle.is_over or player != battle.current_player:
            return action

        if getattr(settings, "STORY_AI_ADVISOR_ENABLED", True):
            safe = StoryAdvisor().safety_action(battle, player)
            if safe is not None:
                return safe

        board_logits, item_logits, _value = self.predict(battle, player)
        board_mask = board_action_mask(battle, player)
        item_mask = item_action_mask(battle, player)

        if np.any(item_mask):
            masked_items = np.where(item_mask, item_logits, -np.inf)
            item_index = int(np.argmax(masked_items))
            if item_index > 0:
                key = MODEL_ITEM_KEYS[item_index]
                for slot, slot_key in enumerate(
                    battle.items.get(player, ())
                ):
                    if (
                        slot_key == key
                        and battle.can_use_item(player, slot)
                    ):
                        action["item_slot"] = slot
                        break

        if battle.move_locked(player):
            action["end_turn"] = bool(battle.can_end_turn())
            return action

        if np.any(board_mask):
            masked_board = np.where(board_mask, board_logits, -np.inf)
            board_index = int(np.argmax(masked_board))
            row, col = divmod(board_index, self.size)
            action["move"] = (row, col)
        elif battle.can_end_turn():
            action["end_turn"] = True
        return action


class StoryFallbackOpponent:
    """Legal deterministic opponent used if the checkpoint is unavailable."""

    def choose_turn_action(self, battle, player=None):
        player = battle.current_player if player is None else player
        action = {"item_slot": None, "move": None, "end_turn": False}
        if battle.is_over or player != battle.current_player:
            return action

        if battle.hp.get(player, 0) < battle.max_hp.get(player, 0):
            for slot in range(len(battle.items.get(player, ()))):
                if not battle.can_use_item(player, slot):
                    continue
                key = battle.items[player][slot]
                if key in ("cookie", "apple", "ice_cream"):
                    action["item_slot"] = slot
                    break

        if battle.move_locked(player):
            action["end_turn"] = bool(battle.can_end_turn())
            return action

        grid = battle.board.grid
        rows = len(grid)
        cols = len(grid[0]) if rows else 0
        if rows and cols and grid[rows // 2][cols // 2] == Board.EMPTY:
            action["move"] = (rows // 2, cols // 2)
            return action

        best_score = -1
        best_move = None
        for row in range(rows):
            for col in range(cols):
                if grid[row][col] != Board.EMPTY:
                    continue
                score = 0
                for near_row in range(max(0, row - 1), min(rows, row + 2)):
                    for near_col in range(
                        max(0, col - 1), min(cols, col + 2)
                    ):
                        if grid[near_row][near_col] != Board.EMPTY:
                            score += 1
                if score > best_score:
                    best_score = score
                    best_move = (row, col)
        if best_move is not None:
            action["move"] = best_move
        elif battle.can_end_turn():
            action["end_turn"] = True
        return action
