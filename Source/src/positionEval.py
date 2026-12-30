"""Shared position-evaluation kernel (fixed-X perspective, no pygame/UI).

This module is the single source of truth for position values used by
post-game evaluation and AI advisors.  Evaluators return a finite, unrounded
value in ``[-1, 1]`` from the fixed point of view of player X: positive values
favour X, negative values favour O.  ``gameEvaluation.py`` owns clamping,
rounding and game-level aggregation.
"""

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Protocol, runtime_checkable

import settings
from gameRule import rule_by_key


@dataclass(frozen=True)
class PositionState:
    """Immutable, UI-independent snapshot of one classic Caro position."""

    rule_key: str
    rows: int
    cols: int
    win_length: int
    grid: tuple[tuple[int, ...], ...]  # 0 empty, 1 X, 2 O
    current_player: str  # "X" | "O" (side to move)
    moves: tuple[tuple[int, int, str], ...]
    last_move: tuple[int, int] | None
    status: str  # playing | x_wins | o_wins | draw
    end_reason: str | None = None  # line | full | resign | None
    resigned_by: str | None = None  # X | O | None
    board_version: int = 0

    @property
    def move_number(self):
        return len(self.moves)


@runtime_checkable
class PositionEvaluator(Protocol):
    evaluator_id: str
    contract_version: int

    def evaluate(self, state: PositionState) -> float | None:
        """Return finite unrounded v in [-1, 1] (fixed X view) or None."""


def to_fixed_x(value, current_player):
    """Convert a side-to-move value to the fixed X point of view."""
    if hasattr(value, "grid") and not hasattr(current_player, "grid"):
        value, current_player = current_player, value
    if hasattr(current_player, "current_player"):
        current_player = current_player.current_player
    value = float(value)
    if current_player == 2 or str(current_player).upper() == "O":
        return -value
    return value


def terminal_result(state: PositionState) -> float | None:
    """Terminal value for X, or None while the position is still playing."""
    if state.status == "x_wins":
        return 1.0
    if state.status == "o_wins":
        return -1.0
    if state.status == "draw":
        return 0.0
    return None


# Compatibility alias used by the integration plan.
terminalClassic = terminal_result


class FallbackEvaluator:
    """Deterministic, dependency-free heuristic evaluator (no torch)."""

    evaluator_id = "fallback"
    contract_version = getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1)

    _DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
    _DEFAULT_WEIGHTS = {1: 1.0, 2: 8.0, 3: 36.0, 4: 240.0, 5: 1600.0, 6: 3200.0}

    def _weights(self):
        raw = getattr(settings, "GAME_EVAL_FALLBACK_THREAT_WEIGHTS", None)
        if not isinstance(raw, dict):
            return self._DEFAULT_WEIGHTS
        weights = {}
        for key in range(1, 7):
            try:
                weights[key] = max(0.0, float(raw.get(key, self._DEFAULT_WEIGHTS[key])))
            except (TypeError, ValueError):
                weights[key] = self._DEFAULT_WEIGHTS[key]
        return weights

    @staticmethod
    def _clamp_value():
        try:
            value = float(getattr(settings, "GAME_EVAL_FALLBACK_CLAMP", 0.99))
        except (TypeError, ValueError):
            value = 0.99
        if not (0.0 < value < 1.0):
            value = 0.99
        return value

    @staticmethod
    def _float_setting(name, default):
        try:
            value = float(getattr(settings, name, default))
        except (TypeError, ValueError):
            value = default
        if value != value or value in (float("inf"), float("-inf")):
            value = default
        return value

    def evaluate(self, state: PositionState) -> float:
        terminal = terminal_result(state)
        if terminal is not None:
            return terminal

        rows = int(state.rows)
        cols = int(state.cols)
        win_length = max(2, int(state.win_length))
        grid = state.grid
        rule = rule_by_key(state.rule_key)
        weights = self._weights()
        scale = max(1.0, self._float_setting("GAME_EVAL_FALLBACK_SCALE", 45.0))
        stone_weight = self._float_setting("GAME_EVAL_FALLBACK_STONE_WEIGHT", 1.0)
        center_weight = self._float_setting("GAME_EVAL_FALLBACK_CENTER_WEIGHT", 0.4)
        open_bonus = self._float_setting("GAME_EVAL_FALLBACK_OPEN_BONUS", 1.35)
        blocked_factor = self._float_setting("GAME_EVAL_FALLBACK_BLOCKED_FACTOR", 0.4)
        near_complete_bonus = self._float_setting(
            "GAME_EVAL_FALLBACK_NEAR_COMPLETE_BONUS", 2.0
        )

        center_row = (rows - 1) / 2.0
        center_col = (cols - 1) / 2.0
        max_dist_sq = max(1.0, center_row * center_row + center_col * center_col)

        stones_x = 0
        stones_o = 0
        center_x = 0.0
        center_o = 0.0
        for row in range(rows):
            grid_row = grid[row]
            for col in range(cols):
                value = grid_row[col]
                if value == 1:
                    stones_x += 1
                    dist_sq = (row - center_row) ** 2 + (col - center_col) ** 2
                    center_x += 1.0 - dist_sq / max_dist_sq
                elif value == 2:
                    stones_o += 1
                    dist_sq = (row - center_row) ** 2 + (col - center_col) ** 2
                    center_o += 1.0 - dist_sq / max_dist_sq

        threat_x = 0.0
        threat_o = 0.0
        for step_row, step_col in self._DIRECTIONS:
            for row in range(rows):
                grid_row = grid[row]
                for col in range(cols):
                    player = grid_row[col]
                    if player not in (1, 2):
                        continue
                    prev_row = row - step_row
                    prev_col = col - step_col
                    if (
                        0 <= prev_row < rows
                        and 0 <= prev_col < cols
                        and grid[prev_row][prev_col] == player
                    ):
                        continue
                    # Maximal run starting here in this direction.
                    length = 0
                    cur_row = row
                    cur_col = col
                    while (
                        0 <= cur_row < rows
                        and 0 <= cur_col < cols
                        and grid[cur_row][cur_col] == player
                    ):
                        length += 1
                        cur_row += step_row
                        cur_col += step_col
                    end_row, end_col = cur_row, cur_col
                    start_row, start_col = prev_row, prev_col
                    open_start = (
                        0 <= start_row < rows
                        and 0 <= start_col < cols
                        and grid[start_row][start_col] == 0
                    )
                    open_end = (
                        0 <= end_row < rows
                        and 0 <= end_col < cols
                        and grid[end_row][end_col] == 0
                    )
                    open_count = int(open_start) + int(open_end)
                    bucket = length if length <= 6 else 6
                    base = weights.get(bucket, weights[6])

                    if length >= win_length:
                        # A completed line is winning unless the rule rejects it
                        # (Vietnamese rule rejects exactly win_length with both
                        # ends blocked, including board edges as blocked).
                        if rule.accepts(length, open_start, open_end, win_length):
                            value = base * 4.0
                        else:
                            value = 0.0
                    else:
                        if open_count == 0:
                            # Both ends blocked: cannot extend this run.
                            value = 0.0
                        else:
                            value = base
                            if open_count == 2:
                                value *= open_bonus
                            else:
                                value *= blocked_factor
                            if length == win_length - 1:
                                value *= near_complete_bonus
                    if player == 1:
                        threat_x += value
                    else:
                        threat_o += value

        score = (
            stone_weight * (stones_x - stones_o)
            + center_weight * (center_x - center_o)
            + threat_x
            - threat_o
        )
        if score == 0.0:
            return 0.0
        clamp = self._clamp_value()
        raw = clamp * score / (abs(score) + scale)
        if raw > clamp:
            raw = clamp
        elif raw < -clamp:
            raw = -clamp
        return float(raw)

    def close(self):
        return None

    def __repr__(self):  # pragma: no cover - debugging aid
        return "FallbackEvaluator()"


class ClassicEvaluator:
    """Lazy optional adapter from the classic checkpoints to the kernel.

    The actual torch/modelPlayer import happens on the first call so game
    evaluation keeps working on machines without torch.  The adapter only
    normalizes the value to the fixed X point of view; it never clamps or
    rounds (``gameEvaluation.py`` owns that single step).
    """

    evaluator_id = "classic-model-v1"
    contract_version = getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1)

    def __init__(self, model_player_factory=None, *, model_player=None, mode="cnn"):
        self._factory = (
            model_player if model_player is not None else model_player_factory
        )
        self._mode = mode
        self._players = {}

    def _checkpoint_path(self, rule_key):
        here = Path(__file__).resolve().parent
        if rule_key == "vietnam":
            return here / "vncaromodel.pth"
        return here / "caro_model.pth"

    def _get_player(self, rule_key):
        player = self._players.get(rule_key)
        if player is not None:
            return player
        if self._factory is not None:
            if hasattr(self._factory, "evaluate_position"):
                player = self._factory
            else:
                player = self._factory(rule_key)
        else:
            from modelPlayer import ModelPlayer

            player = ModelPlayer(
                self._checkpoint_path(rule_key), mode=self._mode
            )
        self._players[rule_key] = player
        return player

    def evaluate(self, state: PositionState) -> float | None:
        try:
            player = self._get_player(state.rule_key)
            value = player.evaluate_position(state)
        except Exception:
            return None
        if value is None:
            return None
        value = float(value)
        if not math.isfinite(value):
            return None
        if not getattr(player, "returns_fixed_x", False):
            value = to_fixed_x(value, state.current_player)
        return value

    def close(self):
        players = list(self._players.values())
        self._players = {}
        for player in players:
            close = getattr(player, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass


class SearchValueEvaluator(ClassicEvaluator):
    """Optional v2 adapter backed by ModelPlayer's value/search estimate."""

    evaluator_id = "search-value-v2"

    def __init__(
        self, model_player_factory=None, *, model_player=None,
        mode="hybrid", budget_ms=None,
    ):
        super().__init__(
            model_player_factory,
            model_player=model_player,
            mode=mode,
        )
        if budget_ms is None:
            budget_ms = getattr(settings, "AI_V2_TIME_BUDGET_MS", 400)
        self._budget_ms = int(budget_ms)


def make_default_evaluator():
    """Rollback-safe evaluator selection (heuristic by default, no torch)."""
    if getattr(settings, "AI_V2_ENABLED", False) and getattr(
        settings, "GAME_EVAL_ENABLED", True
    ):
        return SearchValueEvaluator()
    if getattr(settings, "AI_EVAL_USE_MODEL", False):
        return ClassicEvaluator()
    return FallbackEvaluator()


def checkpoint_available(rule_key="normal"):
    """True when the matching classic checkpoint file exists on disk."""
    here = Path(__file__).resolve().parent
    name = "vncaromodel.pth" if rule_key == "vietnam" else "caro_model.pth"
    return (here / name).is_file()


@dataclass(frozen=True)
class MoveSuggestions:
    """Best move for the side to move and the opponent's best reply."""

    best: tuple[int, int] | None = None
    reply: tuple[int, int] | None = None
    player: str = ""
    reply_player: str = ""

    @property
    def best_move(self):
        return self.best

    @property
    def reply_move(self):
        return self.reply

    @property
    def primary(self):
        return self.best

    @property
    def counter(self):
        return self.reply

    @property
    def suggested(self):
        return self.best

    def __bool__(self):
        return self.best is not None


_WIN_DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))


def _side_string(player):
    if player in (1, "X", "x"):
        return "X"
    if player in (2, "O", "o"):
        return "O"
    return "X"


def _side_int(player):
    return 1 if _side_string(player) == "X" else 2


def other_side(player):
    return "O" if _side_string(player) == "X" else "X"


def winning_line(grid, rows, cols, row, col, player, rule=None, win_length=5):
    """Return the winning cells created by placing ``player`` at (row, col)."""
    side = _side_int(player)
    if not (0 <= row < rows and 0 <= col < cols):
        return ()
    if grid[row][col] != side:
        return ()
    if rule is None:
        rule = rule_by_key("normal")
    win_length = max(2, int(win_length or 5))
    for step_row, step_col in _WIN_DIRS:
        cells = [(row, col)]
        ends = {}
        for sign in (1, -1):
            nr = row + step_row * sign
            nc = col + step_col * sign
            while (
                0 <= nr < rows
                and 0 <= nc < cols
                and grid[nr][nc] == side
            ):
                cells.append((nr, nc))
                nr += step_row * sign
                nc += step_col * sign
            ends[sign] = (nr, nc)
        if len(cells) < win_length:
            continue
        sr, sc = ends[-1]
        er, ec = ends[1]
        open_start = 0 <= sr < rows and 0 <= sc < cols and grid[sr][sc] == 0
        open_end = 0 <= er < rows and 0 <= ec < cols and grid[er][ec] == 0
        if rule.accepts(len(cells), open_start, open_end, win_length):
            return tuple(sorted(cells))
    return ()


def _candidate_cells(state, radius=2):
    rows = int(state.rows)
    cols = int(state.cols)
    grid = state.grid
    occupied = []
    for row in range(min(rows, len(grid))):
        line = grid[row]
        for col in range(min(cols, len(line))):
            if line[col] not in (0, None):
                occupied.append((row, col))
    cells = set()
    if occupied:
        for row, col in occupied:
            for dr in range(-radius, radius + 1):
                nr = row + dr
                if not (0 <= nr < rows):
                    continue
                for dc in range(-radius, radius + 1):
                    nc = col + dc
                    if (
                        0 <= nc < cols
                        and grid[nr][nc] in (0, None)
                    ):
                        cells.add((nr, nc))
    if not cells:
        center = (rows // 2, cols // 2)
        if (
            0 <= center[0] < rows
            and 0 <= center[1] < cols
            and grid[center[0]][center[1]] in (0, None)
        ):
            cells.add(center)
        else:
            for row in range(rows):
                for col in range(cols):
                    if grid[row][col] in (0, None):
                        cells.add((row, col))
                        break
    center_row = (rows - 1) / 2.0
    center_col = (cols - 1) / 2.0
    return sorted(
        cells,
        key=lambda pos: (
            (pos[0] - center_row) ** 2 + (pos[1] - center_col) ** 2,
            pos[0],
            pos[1],
        ),
    )


def place_on_state(state, row, col, player=None):
    """Return a new PositionState after placing ``player`` at (row, col)."""
    side = _side_string(player if player is not None else state.current_player)
    side_int = _side_int(side)
    rows = int(state.rows)
    cols = int(state.cols)
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError("Cell outside board")
    if state.grid[row][col] not in (0, None):
        raise ValueError("Cell occupied")
    grid = [list(line) for line in state.grid]
    grid[row][col] = side_int
    rule = rule_by_key(state.rule_key)
    win_cells = winning_line(
        grid, rows, cols, row, col, side, rule, state.win_length
    )
    if win_cells:
        status = "x_wins" if side == "X" else "o_wins"
        end_reason = "line"
    elif all(value not in (0, None) for line in grid for value in line):
        status = "draw"
        end_reason = "full"
    else:
        status = "playing"
        end_reason = None
    moves = tuple(state.moves) + ((int(row), int(col), side),)
    next_player = other_side(side)
    return PositionState(
        rule_key=state.rule_key,
        rows=rows,
        cols=cols,
        win_length=int(state.win_length),
        grid=tuple(tuple(line) for line in grid),
        current_player=next_player,
        moves=moves,
        last_move=(int(row), int(col)),
        status=status,
        end_reason=end_reason,
        resigned_by=None,
        board_version=int(state.board_version) + 1,
    )


def _raw_value(state, evaluator, fallback):
    raw = None
    if evaluator is not None and callable(getattr(evaluator, "evaluate", None)):
        try:
            raw = evaluator.evaluate(state)
        except Exception:
            raw = None
    valid = (
        raw is not None
        and not isinstance(raw, bool)
        and isinstance(raw, (int, float))
    )
    if valid:
        try:
            numeric = float(raw)
        except (TypeError, ValueError, OverflowError):
            numeric = None
        if numeric is not None and math.isfinite(numeric):
            return max(-1.0, min(1.0, numeric))
    if fallback is None:
        fallback = FallbackEvaluator()
    try:
        value = float(fallback.evaluate(state))
    except Exception:
        value = 0.0
    if not math.isfinite(value):
        value = 0.0
    return max(-1.0, min(1.0, value))


def _best_move_for_state(state, evaluator, fallback):
    if state.status != "playing":
        return None
    side = _side_string(state.current_player)
    side_int = _side_int(side)
    candidates = _candidate_cells(state)
    if not candidates:
        return None
    rows = int(state.rows)
    cols = int(state.cols)
    rule = rule_by_key(state.rule_key)
    winning_side_status = "x_wins" if side == "X" else "o_wins"
    children = {}
    winning = []
    for cell in candidates:
        child = place_on_state(state, cell[0], cell[1], side)
        children[cell] = child
        if child.status == winning_side_status:
            winning.append(cell)
    if winning:
        return winning[0]
    opponent = other_side(side)
    opponent_status = "x_wins" if opponent == "X" else "o_wins"
    opponent_threats = set()
    for cell in candidates:
        threat = place_on_state(state, cell[0], cell[1], opponent)
        if threat.status == opponent_status:
            opponent_threats.add(cell)
    center_row = (rows - 1) / 2.0
    center_col = (cols - 1) / 2.0
    best_cell = None
    best_score = None
    for cell in candidates:
        child = children[cell]
        raw = _raw_value(child, evaluator, fallback)
        side_value = raw if side == "X" else -raw
        if cell in opponent_threats:
            side_value += 0.5
        dist = (cell[0] - center_row) ** 2 + (cell[1] - center_col) ** 2
        side_value -= dist * 1e-6
        if (
            best_score is None
            or side_value > best_score + 1e-12
            or (
                abs(side_value - best_score) <= 1e-12
                and best_cell is not None
                and cell < best_cell
            )
        ):
            best_score = side_value
            best_cell = cell
    return best_cell


def suggest_moves(state, evaluator=None):
    """Suggest the best move for the side to move and the opponent reply."""
    player = _side_string(state.current_player)
    if state.status != "playing":
        return MoveSuggestions(player=player)
    fallback = FallbackEvaluator()
    best = _best_move_for_state(state, evaluator, fallback)
    if best is None:
        return MoveSuggestions(player=player)
    after = place_on_state(state, best[0], best[1], player)
    reply_player = other_side(player)
    reply = None
    if after.status == "playing":
        reply = _best_move_for_state(after, evaluator, fallback)
    return MoveSuggestions(
        best=best,
        reply=reply,
        player=player,
        reply_player=reply_player,
    )


def best_move(state, evaluator=None):
    return suggest_moves(state, evaluator).best


suggest_best_move = suggest_moves

