"""Post-game evaluation domain layer: snapshot, replay frames and P/Q/R/S.

Canonical values (position_score, R, S, Q) stay in the fixed-X [-100, +100]
scale.  Per-player display scores are normalized shares of 100:
``E_X = round((100 + value) / 2)`` and ``E_O = 100 - E_X`` so the two players
always add up to exactly 100.
"""

from dataclasses import dataclass, field, replace
from fractions import Fraction
import logging
import math

import settings
from gameRule import rule_by_key
from positionEval import (
    FallbackEvaluator,
    PositionEvaluator,
    PositionState,
    make_default_evaluator,
    terminal_result,
)


logger = logging.getLogger(__name__)

DEFAULT_RESULT_WEIGHT = 0.65
DEFAULT_QUALITY_WEIGHT = 0.35

STATUS_PLAYING = "playing"
STATUS_X_WINS = "x_wins"
STATUS_O_WINS = "o_wins"
STATUS_DRAW = "draw"
TERMINAL_STATUSES = (STATUS_X_WINS, STATUS_O_WINS, STATUS_DRAW)


def _player_string(value):
    if value in (1, "X", "x"):
        return "X"
    if value in (2, "O", "o"):
        return "O"
    return None


def _player_int(value):
    if value in (1, "X", "x"):
        return 1
    if value in (2, "O", "o"):
        return 2
    return None


def result_for_status(status):
    if status == STATUS_X_WINS:
        return 100
    if status == STATUS_O_WINS:
        return -100
    if status == STATUS_DRAW:
        return 0
    return None


def format_score(value):
    """Format a canonical fixed-X score as +N, -N or 0 (never -0)."""
    value = int(value)
    if value > 0:
        return f"+{value}"
    if value < 0:
        return str(value)
    return "0"


def format_player_score(value):
    """Format a normalized 0..100 player score (no sign)."""
    return str(max(0, min(100, int(value))))


def display_scores(value):
    """Map canonical fixed-X value in [-100, 100] to a (X, O) pair summing 100.

    Example: value=60 -> (80, 20); value=0 -> (50, 50); value=-100 -> (0, 100).
    One rounded value is computed for X; O is its exact complement (100 - X).
    """
    if value is None:
        return (None, None)
    x_score = round_half_away(Fraction(100 + int(value), 2))
    x_score = max(0, min(100, int(x_score)))
    return (x_score, 100 - x_score)


score_pair = display_scores
player_scores = display_scores


@dataclass(frozen=True)
class EvalSnapshot:
    """Immutable copy of a finished board, detached from the live Board."""

    rule_key: str
    rows: int
    cols: int
    win_length: int
    moves: tuple[tuple[int, int, int], ...]  # (row, col, 1|2) in Board coding
    current_player: str  # "X" | "O"
    status: str
    last_move: tuple[int, int] | None = None
    end_reason: str | None = None
    resigned_by: str | None = None
    board_version: int = 0
    mode: str = ""
    snapshot_id: int = 0
    epoch: int = 0
    rule_label: str = ""
    win_cells: tuple[tuple[int, int], ...] = ()
    final_result: int | None = None
    frames: tuple = ()

    @property
    def is_terminal(self):
        return self.status in TERMINAL_STATUSES

    @property
    def is_resign(self):
        return _valid_resign(self)

    @property
    def move_count(self):
        return len(self.moves)


def _valid_resign(snapshot):
    if snapshot.status not in (STATUS_X_WINS, STATUS_O_WINS):
        return False
    if snapshot.resigned_by not in ("X", "O"):
        return False
    if snapshot.end_reason not in (None, "resign"):
        return False
    expected_status = (
        STATUS_O_WINS if snapshot.resigned_by == "X" else STATUS_X_WINS
    )
    return snapshot.status == expected_status


def _snapshot_moves_normalized(snapshot):
    moves = []
    rows = int(snapshot.rows)
    cols = int(snapshot.cols)
    seen = set()
    for move in snapshot.moves or ():
        try:
            row, col, raw_player = move
        except (TypeError, ValueError):
            raise ValueError("Invalid move entry")
        if (
            isinstance(row, bool)
            or isinstance(col, bool)
            or not isinstance(row, int)
            or not isinstance(col, int)
        ):
            raise ValueError("Invalid move coordinates")
        player = _player_int(raw_player)
        if player is None:
            raise ValueError("Invalid move player")
        if not (0 <= row < rows and 0 <= col < cols):
            raise ValueError("Move out of bounds")
        if (row, col) in seen:
            raise ValueError("Duplicate move")
        seen.add((row, col))
        moves.append((row, col, player))
    return tuple(moves)


def snapshot_from_state(state, mode_value="", snapshot_id=0, epoch=0):
    """Build a detached snapshot from a read-only board state dictionary."""
    if not isinstance(state, dict):
        raise ValueError("Board state must be a dictionary")
    rule_key = str(state.get("rule", "normal") or "normal")
    rule = rule_by_key(rule_key)
    rule_key = rule.key
    rows = int(state.get("rows", getattr(settings, "BOARD_ROWS", 15)))
    cols = int(state.get("cols", getattr(settings, "BOARD_COLS", 15)))
    win_length = int(state.get("win_length", getattr(settings, "WIN_LENGTH", 5)))
    if rows <= 0 or cols <= 0 or win_length <= 0:
        raise ValueError("Invalid board dimensions")
    raw_moves = state.get("moves", [])
    if not isinstance(raw_moves, (list, tuple)):
        raise ValueError("Invalid moves")
    moves = []
    seen = set()
    for move in raw_moves:
        if not isinstance(move, (list, tuple)) or len(move) != 3:
            raise ValueError("Invalid move entry")
        row, col, raw_player = move
        if (
            isinstance(row, bool)
            or isinstance(col, bool)
            or not isinstance(row, int)
            or not isinstance(col, int)
        ):
            raise ValueError("Invalid move coordinates")
        player = _player_int(raw_player)
        if player is None:
            raise ValueError("Invalid move player")
        if not (0 <= row < rows and 0 <= col < cols):
            raise ValueError("Move out of bounds")
        if (row, col) in seen:
            raise ValueError("Duplicate move")
        seen.add((row, col))
        moves.append((row, col, player))

    current = _player_string(state.get("current_player", 1)) or "X"
    status = str(state.get("status", STATUS_PLAYING))
    if status not in (STATUS_PLAYING,) + TERMINAL_STATUSES:
        raise ValueError("Unknown board status")
    end_reason = state.get("end_reason")
    if end_reason not in (None, "line", "full", "resign"):
        end_reason = None
    resigned_by = state.get("resigned_by")
    if resigned_by not in (None, "X", "O"):
        resigned_by = None
    if status == STATUS_PLAYING:
        end_reason = None
        resigned_by = None
    raw_last = state.get("last_move")
    last_move = None
    if isinstance(raw_last, (list, tuple)) and len(raw_last) == 2:
        try:
            last_move = (int(raw_last[0]), int(raw_last[1]))
        except (TypeError, ValueError):
            last_move = None
    if last_move is None and moves:
        last_move = (moves[-1][0], moves[-1][1])
    mode = mode_value.value if hasattr(mode_value, "value") else str(mode_value or "")
    mode = str(mode)

    preliminary = EvalSnapshot(
        rule_key=rule_key,
        rows=rows,
        cols=cols,
        win_length=win_length,
        moves=tuple(moves),
        current_player=current,
        status=status,
        last_move=last_move,
        end_reason=end_reason,
        resigned_by=resigned_by,
        board_version=int(state.get("board_version", 0) or 0),
        mode=mode,
        snapshot_id=int(snapshot_id),
        epoch=int(epoch),
        rule_label=getattr(rule, "label", rule_key),
    )
    frames = build_replay_frames(preliminary)
    win_cells = ()
    final_result = result_for_status(status)
    for frame in frames:
        if frame.terminal and not frame.result_frame:
            win_cells = tuple(frame.win_cells)
            break
    if (
        status in (STATUS_X_WINS, STATUS_O_WINS)
        and not _valid_resign(preliminary)
    ):
        raw_cells = state.get("win_cells")
        if isinstance(raw_cells, (list, tuple)):
            provided = []
            ok = True
            for cell in raw_cells:
                if (
                    not isinstance(cell, (list, tuple))
                    or len(cell) != 2
                    or isinstance(cell[0], bool)
                    or isinstance(cell[1], bool)
                    or not isinstance(cell[0], int)
                    or not isinstance(cell[1], int)
                    or not (0 <= cell[0] < rows and 0 <= cell[1] < cols)
                ):
                    ok = False
                    break
                provided.append((cell[0], cell[1]))
            if ok and provided:
                win_cells = tuple(provided)
                updated_frames = []
                for frame in frames:
                    if frame.terminal and not frame.result_frame:
                        frame = replace(frame, win_cells=win_cells)
                    updated_frames.append(frame)
                frames = tuple(updated_frames)
    return replace(
        preliminary,
        win_cells=win_cells,
        final_result=final_result,
        frames=frames,
    )


def snapshot_from_board(board, mode_value="", snapshot_id=0, epoch=0):
    """Take an immutable snapshot; never retains a reference to the board."""
    saved_win_length = getattr(board, "win_length", None)
    if saved_win_length is None:
        saved_win_length = getattr(settings, "WIN_LENGTH", 5)
    win_cells = tuple(
        (int(cell[0]), int(cell[1])) for cell in getattr(board, "win_cells", ())
    )
    state = board.to_state()
    state["win_length"] = int(saved_win_length)
    state["end_reason"] = getattr(board, "end_reason", None)
    state["resigned_by"] = getattr(board, "resigned_by", None)
    current = getattr(board, "current_player", 1)
    state["current_player"] = 1 if current == 1 else 2
    snapshot = snapshot_from_state(
        state, mode_value=mode_value, snapshot_id=snapshot_id, epoch=epoch
    )
    if win_cells and snapshot.is_terminal and not snapshot.is_resign and snapshot.status != "draw":
        frames = list(snapshot.frames)
        for i, frame in enumerate(frames):
            if frame.terminal and not frame.result_frame:
                frames[i] = replace(frame, win_cells=win_cells)
        snapshot = replace(snapshot, frames=tuple(frames), win_cells=win_cells)
    return snapshot


@dataclass(frozen=True)
class TerminalInfo:
    reason: str  # line | full | resign
    winner: str | None
    resigned_by: str | None
    move_count: int
    final_status: str


@dataclass(frozen=True)
class EvalFrame:
    index: int
    move_number: int = 0
    grid: tuple = ()
    current_player: str = "X"
    last_move: tuple | None = None  # (row, col, "X"|"O") or None
    win_cells: tuple = ()
    terminal: bool = False
    end_reason: str | None = None
    resigned_by: str | None = None
    position_score: int | None = None
    fallback_used: bool = False
    result_frame: bool = False
    source: str = ""
    evaluator_id: str = ""
    cached: bool = field(default=False, compare=False)

    @property
    def side_to_move(self):
        return self.current_player

    @property
    def kind(self):
        return "result" if self.result_frame else "position"

    @property
    def p_x(self):
        return self.position_score

    @property
    def e_x(self):
        if self.position_score is None:
            return None
        return display_scores(self.position_score)[0]

    @property
    def e_o(self):
        if self.position_score is None:
            return None
        return display_scores(self.position_score)[1]


@dataclass(frozen=True)
class GameEvaluation:
    frames: tuple
    result_frame: EvalFrame | None
    r: int
    q: Fraction
    s: int
    e_x: int
    e_o: int
    terminal: TerminalInfo
    evaluator_id: str
    contract_version: int
    complete: bool
    error: str | None = None
    snapshot_id: int = 0
    epoch: int = 0
    fallback_used: bool = False
    a_x: Fraction = Fraction(0)
    a_o: Fraction = Fraction(0)
    request_id: int = field(default=0, compare=False)
    token: int = field(default=0, compare=False)

    @property
    def x_score(self):
        return self.e_x

    @property
    def o_score(self):
        return self.e_o

    @property
    def score_x(self):
        return self.e_x

    @property
    def score_o(self):
        return self.e_o


def terminal_info_for(snapshot):
    if snapshot.status not in TERMINAL_STATUSES:
        raise ValueError("Cannot evaluate a game that is not over")
    if snapshot.status == STATUS_X_WINS:
        winner = "X"
    elif snapshot.status == STATUS_O_WINS:
        winner = "O"
    else:
        winner = None

    if snapshot.end_reason == "resign":
        if not _valid_resign(snapshot):
            raise ValueError("Invalid resign metadata")
        reason = "resign"
        resigned_by = snapshot.resigned_by
    elif _valid_resign(snapshot):
        reason = "resign"
        resigned_by = snapshot.resigned_by
    elif winner is None:
        if snapshot.resigned_by is not None or snapshot.end_reason == "resign":
            raise ValueError("Invalid resign metadata for draw")
        reason = "full"
        resigned_by = None
    else:
        if snapshot.end_reason == "resign":
            raise ValueError("Invalid resign metadata")
        reason = "line"
        resigned_by = None
    return TerminalInfo(
        reason=reason,
        winner=winner,
        resigned_by=resigned_by,
        move_count=len(snapshot.moves),
        final_status=snapshot.status,
    )


def _win_run_pure(grid, rows, cols, row, col, player, rule, win_length):
    """Pure rule-aware winning run through (row, col), matching Board."""
    for step_row, step_col in ((0, 1), (1, 0), (1, 1), (1, -1)):
        cells = [(row, col)]
        ends = {}
        for sign in (1, -1):
            next_row = row + step_row * sign
            next_col = col + step_col * sign
            while (
                0 <= next_row < rows
                and 0 <= next_col < cols
                and grid[next_row][next_col] == player
            ):
                cells.append((next_row, next_col))
                next_row += step_row * sign
                next_col += step_col * sign
            ends[sign] = (next_row, next_col)
        if len(cells) < win_length:
            continue
        start_row, start_col = ends[-1]
        end_row, end_col = ends[1]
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
        if rule.accepts(len(cells), open_start, open_end, win_length):
            return sorted(cells)
    return []


def build_replay_frames(snapshot):
    """Build immutable replay frames from a snapshot's moves."""
    rows = int(snapshot.rows)
    cols = int(snapshot.cols)
    win_length = int(snapshot.win_length)
    if rows <= 0 or cols <= 0 or win_length <= 0:
        raise ValueError("Invalid board dimensions")
    moves = _snapshot_moves_normalized(snapshot)
    grid = [[0] * cols for _ in range(rows)]
    frames = [
        EvalFrame(
            index=0,
            move_number=0,
            grid=tuple(tuple(row) for row in grid),
            current_player="X",
            last_move=None,
        )
    ]
    for index, (row, col, player) in enumerate(moves, start=1):
        grid[row][col] = player
        side = "X" if index % 2 == 0 else "O"
        current = snapshot.current_player if index == len(moves) else side
        frames.append(
            EvalFrame(
                index=index,
                move_number=index,
                grid=tuple(tuple(line) for line in grid),
                current_player=current,
                last_move=(row, col, "X" if player == 1 else "O"),
            )
        )

    is_resign = _valid_resign(snapshot)
    is_terminal = snapshot.status in TERMINAL_STATUSES
    if is_resign:
        r_value = result_for_status(snapshot.status)
        base = frames[-1]
        frames.append(
            EvalFrame(
                index=len(frames),
                move_number=len(moves),
                grid=base.grid,
                current_player=snapshot.current_player,
                last_move=base.last_move,
                win_cells=(),
                terminal=False,
                end_reason="resign",
                resigned_by=snapshot.resigned_by,
                position_score=r_value,
                fallback_used=False,
                result_frame=True,
                source="resign",
                evaluator_id="terminal",
            )
        )
    elif is_terminal:
        r_value = result_for_status(snapshot.status)
        win_cells = []
        if snapshot.status in (STATUS_X_WINS, STATUS_O_WINS) and moves:
            last_row, last_col, last_player = moves[-1]
            rule = rule_by_key(snapshot.rule_key)
            win_cells = _win_run_pure(
                grid,
                rows,
                cols,
                last_row,
                last_col,
                last_player,
                rule,
                win_length,
            )
        reason = "full" if snapshot.status == STATUS_DRAW else "line"
        frames[-1] = replace(
            frames[-1],
            win_cells=tuple((int(r), int(c)) for r, c in win_cells),
            terminal=True,
            end_reason=reason,
            resigned_by=None,
            position_score=r_value,
            fallback_used=False,
            source="terminal",
            evaluator_id="terminal",
        )
    return tuple(frames)


def frame_position_state(snapshot, frame, moves=None):
    """Create the immutable PositionState for one replay frame."""
    if moves is None:
        moves = _snapshot_moves_normalized(snapshot)
    prefix = moves[: min(frame.move_number, len(moves))]
    prefix_moves = tuple(
        (row, col, "X" if player == 1 else "O")
        for row, col, player in prefix
    )
    last_cell = None
    if frame.last_move is not None:
        last_cell = (int(frame.last_move[0]), int(frame.last_move[1]))
    return PositionState(
        rule_key=snapshot.rule_key,
        rows=int(snapshot.rows),
        cols=int(snapshot.cols),
        win_length=int(snapshot.win_length),
        grid=tuple(tuple(line) for line in frame.grid),
        current_player=frame.current_player,
        moves=prefix_moves,
        last_move=last_cell,
        status=STATUS_PLAYING,
        end_reason=None,
        resigned_by=None,
        board_version=frame.index,
    )


def round_half_away(value):
    """Round a finite Fraction/int/float away from zero on exact halves."""
    if isinstance(value, Fraction):
        frac = value
    elif isinstance(value, int):
        return value
    else:
        frac = Fraction(str(float(value)))
    if frac == 0:
        return 0
    sign = 1 if frac > 0 else -1
    positive = abs(frac)
    whole, remainder = divmod(positive.numerator, positive.denominator)
    if 2 * remainder >= positive.denominator:
        whole += 1
    return sign * whole


def resolve_weights():
    """Validate w_R/w_Q once; fall back to 0.65/0.35 with a warning."""
    try:
        result_weight = float(settings.GAME_EVAL_RESULT_WEIGHT)
        quality_weight = float(settings.GAME_EVAL_QUALITY_WEIGHT)
        valid = (
            math.isfinite(result_weight)
            and math.isfinite(quality_weight)
            and result_weight >= 0
            and quality_weight >= 0
            and result_weight > quality_weight
            and abs((result_weight + quality_weight) - 1.0) <= 1e-9
        )
    except (AttributeError, TypeError, ValueError):
        valid = False
    if not valid:
        logger.warning(
            "Invalid GAME_EVAL weights; falling back to %.2f/%.2f",
            DEFAULT_RESULT_WEIGHT,
            DEFAULT_QUALITY_WEIGHT,
        )
        result_weight = DEFAULT_RESULT_WEIGHT
        quality_weight = DEFAULT_QUALITY_WEIGHT
    return (
        Fraction(str(result_weight)),
        Fraction(str(quality_weight)),
    )


# Backward-compatible alias.
_weights = resolve_weights
_result_value = result_for_status


def _log_once(log_state, key, message, *args):
    if log_state is None:
        log_state = {}
    if key in log_state:
        return
    log_state[key] = True
    logger.warning(message, *args)


def _fallback_value(state, fallback):
    try:
        raw = fallback.evaluate(state)
    except Exception:
        return 0.0
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0.0
    try:
        raw = float(raw)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(raw):
        return 0.0
    return max(-1.0, min(1.0, raw))


def _to_p(raw):
    clamped = max(-1.0, min(1.0, raw))
    return round_half_away(Fraction(str(clamped)) * 100)


def evaluate_frame(
    snapshot,
    frame,
    evaluator,
    fallback,
    contract_version,
    log_state=None,
    moves=None,
):
    """Score one non-terminal position frame; return an updated EvalFrame."""
    if frame.terminal or frame.result_frame:
        return frame
    if log_state is None:
        log_state = {}
    state = frame_position_state(snapshot, frame, moves=moves)
    usable = (
        evaluator is not None
        and callable(getattr(evaluator, "evaluate", None))
        and getattr(evaluator, "contract_version", None) == contract_version
    )
    if evaluator is not None and not usable:
        _log_once(
            log_state,
            "incompatible",
            "Position evaluator missing evaluate or contract mismatch; using fallback",
        )
    if usable:
        evaluator_id = getattr(evaluator, "evaluator_id", "unknown")
        primary_is_fallback = evaluator_id == getattr(
            fallback, "evaluator_id", "fallback"
        )
        try:
            raw = evaluator.evaluate(state)
        except Exception as exc:
            _log_once(
                log_state,
                "exception",
                "Position evaluator failed; using fallback for affected frames: %s",
                exc,
            )
            raw = None
        valid_type = (
            raw is not None
            and not isinstance(raw, bool)
            and isinstance(raw, (int, float))
        )
        if valid_type:
            try:
                numeric = float(raw)
            except (TypeError, ValueError, OverflowError):
                numeric = None
            if numeric is not None and math.isfinite(numeric):
                clamped = max(-1.0, min(1.0, numeric))
                was_clamped = clamped != numeric
                if was_clamped:
                    _log_once(
                        log_state,
                        "clamped",
                        "Position evaluator returned value outside [-1, 1]; clamped once per task",
                    )
                p_x = round_half_away(Fraction(str(clamped)) * 100)
                if primary_is_fallback:
                    return replace(
                        frame,
                        position_score=p_x,
                        fallback_used=True,
                        source="fallback",
                        evaluator_id=getattr(fallback, "evaluator_id", "fallback"),
                    )
                return replace(
                    frame,
                    position_score=p_x,
                    fallback_used=bool(was_clamped),
                    source="model",
                    evaluator_id=evaluator_id,
                )
            _log_once(
                log_state,
                "nonfinite",
                "Position evaluator returned NaN/inf; using fallback for affected frames",
            )
        elif raw is not None:
            _log_once(
                log_state,
                "nonfinite",
                "Position evaluator returned invalid type; using fallback for affected frames",
            )
        else:
            _log_once(
                log_state,
                "none",
                "Position evaluator returned None; using fallback for affected frames",
            )
    # Fallback path: deterministic, bounded, never leaks exceptions.
    raw = _fallback_value(state, fallback)
    p_x = _to_p(raw)
    return replace(
        frame,
        position_score=p_x,
        fallback_used=True,
        source="fallback",
        evaluator_id=getattr(fallback, "evaluator_id", "fallback"),
    )


def _mean(values):
    if not values:
        return Fraction(0)
    return sum(values, Fraction(0)) / len(values)


def aggregate_evaluation(
    snapshot,
    frames,
    evaluator_id=None,
    contract_version=None,
    complete=True,
    error=None,
):
    """Compute Q/R/S once from scored frames (all position frames required)."""
    info = terminal_info_for(snapshot)
    if contract_version is None:
        contract_version = int(getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1))
    frames = tuple(frames)
    result_frame = None
    position_frames = []
    for frame in frames:
        if frame.result_frame:
            result_frame = frame
        else:
            position_frames.append(frame)
    position_frames.sort(key=lambda f: f.index)
    expected_count = len(snapshot.moves) + 1
    if len(position_frames) != expected_count:
        raise ValueError("Incomplete replay frames")
    for expected_index, frame in enumerate(position_frames):
        if frame.index != expected_index or frame.position_score is None:
            raise ValueError("Incomplete frame scores")

    moves = _snapshot_moves_normalized(snapshot)
    r_value = result_for_status(snapshot.status)
    x_quality = []
    o_quality = []
    for move_index, (row, col, player) in enumerate(moves, start=1):
        previous_p = position_frames[move_index - 1].position_score
        current_p = position_frames[move_index].position_score
        delta = current_p - previous_p
        q_k = Fraction(delta, 2) if player == 1 else Fraction(-delta, 2)
        if player == 1:
            x_quality.append(q_k)
        else:
            o_quality.append(q_k)
    a_x = _mean(x_quality)
    a_o = _mean(o_quality)
    q_value = (a_x - a_o) / 2

    result_weight, quality_weight = resolve_weights()
    s_raw = result_weight * r_value + quality_weight * q_value
    s_value = round_half_away(s_raw)
    s_value = max(-100, min(100, s_value))
    x_score, o_score = display_scores(s_value)

    any_model = False
    any_fallback = False
    primary_id = None
    for frame in position_frames:
        if frame.source == "model":
            any_model = True
            if frame.evaluator_id:
                primary_id = frame.evaluator_id
        if frame.fallback_used:
            any_fallback = True
    if evaluator_id is not None:
        top_id = evaluator_id if any_model else "fallback"
    else:
        top_id = primary_id if any_model and primary_id else "fallback"

    return GameEvaluation(
        frames=frames,
        result_frame=result_frame,
        r=r_value,
        q=q_value,
        s=s_value,
        e_x=x_score,
        e_o=o_score,
        terminal=info,
        evaluator_id=top_id,
        contract_version=contract_version,
        complete=complete,
        error=error,
        snapshot_id=int(getattr(snapshot, "snapshot_id", 0)),
        epoch=int(getattr(snapshot, "epoch", 0)),
        fallback_used=any_fallback,
        a_x=a_x,
        a_o=a_o,
    )


def frames_for_snapshot(snapshot):
    if snapshot.frames:
        return tuple(snapshot.frames)
    return build_replay_frames(snapshot)


def build_evaluation(snapshot, evaluator=None, fallback=None):
    """Build a complete immutable GameEvaluation from a terminal snapshot."""
    if not isinstance(snapshot, EvalSnapshot):
        raise TypeError("snapshot must be an EvalSnapshot")
    info = terminal_info_for(snapshot)
    fallback = fallback or FallbackEvaluator()
    if evaluator is None:
        evaluator = make_default_evaluator()
    contract_version = int(getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1))
    frames = list(frames_for_snapshot(snapshot))
    if (
        snapshot.win_cells
        and snapshot.status in (STATUS_X_WINS, STATUS_O_WINS)
        and not _valid_resign(snapshot)
    ):
        for i, frame in enumerate(frames):
            if frame.terminal and not frame.result_frame and not frame.win_cells:
                frames[i] = replace(frame, win_cells=tuple(snapshot.win_cells))
    moves = _snapshot_moves_normalized(snapshot)
    log_state = {}
    for i, frame in enumerate(frames):
        if frame.terminal or frame.result_frame:
            continue
        frames[i] = evaluate_frame(
            snapshot,
            frame,
            evaluator,
            fallback,
            contract_version,
            log_state=log_state,
            moves=moves,
        )
    del info
    return aggregate_evaluation(
        snapshot,
        tuple(frames),
        evaluator_id=getattr(evaluator, "evaluator_id", "fallback"),
        contract_version=contract_version,
        complete=True,
        error=None,
    )


# Kept for callers that still import this internal name.
_position_frame_values = None

# Compatibility aliases for documentation naming variants.
EvaluationSnapshot = EvalSnapshot
EvaluationFrame = EvalFrame
EvaluationScore = GameEvaluation


def __getattr__(name):
    if name == "EvaluationService":
        from evaluationService import EvaluationService

        return EvaluationService
    raise AttributeError(name)
