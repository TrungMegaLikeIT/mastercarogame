"""Post-game evaluation screen (timeline, replay and editable review)."""

from dataclasses import replace
import logging

import pygame

import assets
import cyberUI
import settings
from Button import Button
from gameEvaluation import (
    EvalFrame,
    STATUS_DRAW,
    STATUS_O_WINS,
    STATUS_PLAYING,
    STATUS_X_WINS,
    display_scores,
    evaluate_frame,
    format_player_score,
    frame_position_state,
)
from gameRule import rule_by_key
from positionEval import (
    FallbackEvaluator,
    MoveSuggestions,
    PositionState,
    other_side,
    suggest_moves,
    winning_line,
)
from screen import Screen


logger = logging.getLogger(__name__)


def _format_fraction_approx(value):
    try:
        if value == 0:
            return "0"
        number = float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return "0"
    sign = "+" if number >= 0 else "-"
    return f"{sign}{abs(number):.2f}"


class EvaluationScreen(Screen):
    """ScreenState.EVALUATION: display an immutable snapshot; never mutates game."""

    def __init__(self, flow, close_callback=None):
        super().__init__()
        self.flow = flow
        self._close_callback = close_callback
        self._snapshot = None
        self._score_state = None
        self._frame_index = 0
        self._autoplay = False
        self._autoplay_next = 0
        self._review_frame = None
        self._review_edited = False
        self._review_moves = []
        self._review_history = []
        self._review_manual_count = 0
        self._review_grid = None
        self._review_current_player = "X"
        self._review_status = STATUS_PLAYING
        self._review_end_reason = None
        self._review_win_cells = ()
        self._review_last_move = None
        self._suggestions = MoveSuggestions()
        self.board_rect = pygame.Rect(
            settings.GAME_EVAL_MARGIN,
            settings.GAME_EVAL_BOARD_TOP,
            settings.GAME_EVAL_BOARD_SIZE,
            settings.GAME_EVAL_BOARD_SIZE,
        )
        self.summary_rect = pygame.Rect(
            self.board_rect.right + settings.GAME_EVAL_COLUMN_GAP,
            settings.GAME_EVAL_SUMMARY_TOP,
            0,
            settings.GAME_EVAL_SUMMARY_HEIGHT,
        )
        self.current_rect = pygame.Rect(
            self.board_rect.right + settings.GAME_EVAL_COLUMN_GAP,
            settings.GAME_EVAL_CURRENT_TOP,
            0,
            settings.GAME_EVAL_CURRENT_HEIGHT,
        )
        self.timeline_rect = pygame.Rect(
            self.board_rect.right + settings.GAME_EVAL_COLUMN_GAP,
            settings.GAME_EVAL_TIMELINE_TOP,
            0,
            settings.GAME_EVAL_TIMELINE_HEIGHT,
        )
        self.legend_rect = pygame.Rect(
            self.board_rect.right + settings.GAME_EVAL_COLUMN_GAP,
            settings.GAME_EVAL_LEGEND_TOP,
            0,
            settings.GAME_EVAL_LEGEND_HEIGHT,
        )
        self.track_left = 0
        self.track_right = 0
        self.track_y = settings.GAME_EVAL_TIMELINE_TRACK_Y
        self._track_left = 0
        self._track_right = 0

        self.back_button = Button(
            "Quay lại ván",
            self.close,
            width=settings.GAME_EVAL_BACK_WIDTH,
            height=settings.GAME_EVAL_BACK_HEIGHT,
            color="blue",
            font_size=settings.GAME_EVAL_BACK_FONT_SIZE,
            unicode=True,
        )
        control_w = settings.GAME_EVAL_CONTROL_WIDTH
        control_h = settings.GAME_EVAL_CONTROL_HEIGHT
        control_font = settings.GAME_EVAL_CONTROL_FONT_SIZE
        self.first_button = Button(
            "Đầu", self.go_first, control_w, control_h, "blue", font_size=control_font, unicode=True
        )
        self.prev_button = Button(
            "Trước", self.go_prev, control_w, control_h, "blue", font_size=control_font, unicode=True
        )
        self.next_button = Button(
            "Sau", self.go_next, control_w, control_h, "blue", font_size=control_font, unicode=True
        )
        self.last_button = Button(
            "Cuối", self.go_last, control_w, control_h, "blue", font_size=control_font, unicode=True
        )
        self.play_button = Button(
            "Tự phát", self.toggle_autoplay, control_w, control_h, "green", font_size=control_font, unicode=True
        )
        self.control_buttons = (
            self.first_button,
            self.prev_button,
            self.next_button,
            self.last_button,
            self.play_button,
        )
        self.start_button = self.first_button
        self.end_button = self.last_button
        self.autoplay_button = self.play_button
        self.timeline_track_left = 0
        self.timeline_track_right = 0
        self.sprites.add(
            self.back_button,
            *self.control_buttons,
        )
        self.buttons = [self.back_button, *self.control_buttons]
        self._piece_cache = {}
        self._sync_controls()

    # -- public properties -------------------------------------------------
    @property
    def snapshot(self):
        return self._snapshot

    @property
    def frame_index(self):
        return self._frame_index

    @frame_index.setter
    def frame_index(self, value):
        self._frame_index = int(value)

    @property
    def autoplay(self):
        return self._autoplay

    @autoplay.setter
    def autoplay(self, value):
        self._autoplay = bool(value)

    @property
    def max_frame_index(self):
        return max(0, self._frame_count() - 1)

    @property
    def review_edited(self):
        return self._review_edited

    @property
    def manual_active(self):
        return self._review_edited

    @property
    def review_frame(self):
        return self._review_frame

    @property
    def suggestions(self):
        return self._suggestions

    @property
    def best_move(self):
        return self._suggestions.best

    @property
    def reply_move(self):
        return self._suggestions.reply

    @property
    def suggested_move(self):
        return self._suggestions.best

    @property
    def counter_move(self):
        return self._suggestions.reply

    @property
    def best_move_suggestion(self):
        return self._suggestions.best

    @property
    def opponent_reply_suggestion(self):
        return self._suggestions.reply

    # -- editable review branch -------------------------------------------
    def cell_at(self, pos):
        if self._snapshot is None:
            return None
        rect = self.board_rect
        rows = int(getattr(self._snapshot, "rows", 15) or 15)
        cols = int(getattr(self._snapshot, "cols", 15) or 15)
        if not rect.collidepoint(pos):
            return None
        cell_size = max(
            1, min(rect.width // max(1, cols), rect.height // max(1, rows))
        )
        col = (pos[0] - rect.left) // cell_size
        row = (pos[1] - rect.top) // cell_size
        if 0 <= row < rows and 0 <= col < cols:
            return (row, col)
        return None

    @staticmethod
    def _side_from_grid(grid):
        stones_x = 0
        stones_o = 0
        for line in grid:
            for value in line:
                if value == 1:
                    stones_x += 1
                elif value == 2:
                    stones_o += 1
        return "X" if stones_x <= stones_o else "O"

    def _clear_review_branch(self):
        self._review_frame = None
        self._review_edited = False
        self._review_moves = []
        self._review_history = []
        self._review_manual_count = 0
        self._review_grid = None
        self._review_current_player = "X"
        self._review_status = STATUS_PLAYING
        self._review_end_reason = None
        self._review_win_cells = ()
        self._review_last_move = None

    def _branch_position_state(self):
        snapshot = self._snapshot
        prefix_moves = tuple(
            (int(row), int(col), "X" if player == 1 else "O")
            for row, col, player in self._review_moves
        )
        last_cell = None
        if self._review_last_move is not None:
            last_cell = (
                int(self._review_last_move[0]),
                int(self._review_last_move[1]),
            )
        return PositionState(
            rule_key=getattr(snapshot, "rule_key", "normal"),
            rows=int(getattr(snapshot, "rows", 15) or 15),
            cols=int(getattr(snapshot, "cols", 15) or 15),
            win_length=int(getattr(snapshot, "win_length", 5) or 5),
            grid=tuple(tuple(line) for line in self._review_grid),
            current_player=self._review_current_player,
            moves=prefix_moves,
            last_move=last_cell,
            status=self._review_status,
            end_reason=self._review_end_reason,
            resigned_by=None,
            board_version=len(self._review_moves),
        )

    def _refresh_suggestions(self):
        frame = self._current_frame()
        if (
            frame is None
            or getattr(frame, "terminal", False)
            or getattr(frame, "result_frame", False)
        ):
            self._suggestions = MoveSuggestions()
            return
        try:
            if self._review_edited and self._review_frame is frame:
                state = self._branch_position_state()
            else:
                state = frame_position_state(self._snapshot, frame)
            self._suggestions = suggest_moves(state)
        except Exception:
            logger.debug("Could not compute review suggestions", exc_info=True)
            self._suggestions = MoveSuggestions()

    def _suggestion_text(self):
        suggestions = self._suggestions
        if suggestions is None or suggestions.best is None:
            return ""
        best_row, best_col = suggestions.best
        player = suggestions.player or self._review_current_player
        text = (
            f"Gợi ý ({player}): H{best_row + 1}, C{best_col + 1}"
        )
        if suggestions.reply is not None:
            row, col = suggestions.reply
            reply_player = suggestions.reply_player or other_side(player)
            text += (
                f" · Phản kháng ({reply_player}): H{row + 1}, C{col + 1}"
            )
        return text

    def _build_branch_frame(self):
        snapshot = self._snapshot
        grid = tuple(tuple(line) for line in self._review_grid)
        status = self._review_status
        terminal = status in (STATUS_X_WINS, STATUS_O_WINS, STATUS_DRAW)
        frame = EvalFrame(
            index=len(self._review_moves),
            move_number=len(self._review_moves),
            grid=grid,
            current_player=self._review_current_player,
            last_move=self._review_last_move,
            win_cells=tuple(self._review_win_cells),
            terminal=terminal,
            end_reason=self._review_end_reason,
            resigned_by=None,
            result_frame=False,
        )
        if status == STATUS_X_WINS:
            return replace(
                frame,
                position_score=100,
                fallback_used=False,
                source="terminal",
                evaluator_id="terminal",
            )
        if status == STATUS_O_WINS:
            return replace(
                frame,
                position_score=-100,
                fallback_used=False,
                source="terminal",
                evaluator_id="terminal",
            )
        if status == STATUS_DRAW:
            return replace(
                frame,
                position_score=0,
                fallback_used=False,
                source="terminal",
                evaluator_id="terminal",
            )
        moves = list(self._review_moves)
        service = getattr(self.flow, "evaluation_service", None)
        evaluator_method = getattr(service, "evaluate_review_frame", None)
        if callable(evaluator_method):
            try:
                scored = evaluator_method(snapshot, frame, moves=moves)
                if scored is not None:
                    return scored
            except Exception:
                logger.debug("Review frame scoring failed", exc_info=True)
        try:
            return evaluate_frame(
                snapshot,
                frame,
                None,
                FallbackEvaluator(),
                int(getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1)),
                log_state={},
                moves=moves,
            )
        except Exception:
            logger.debug("Fallback review scoring failed", exc_info=True)
            return frame

    def _start_review_branch(self):
        base = self._current_frame()
        if base is None or self._snapshot is None:
            return False
        snapshot = self._snapshot
        rows = int(getattr(snapshot, "rows", 15) or 15)
        cols = int(getattr(snapshot, "cols", 15) or 15)
        grid = getattr(base, "grid", ()) or ()
        if len(grid) != rows or any(len(line) != cols for line in grid):
            grid = tuple(tuple(0 for _ in range(cols)) for _ in range(rows))
        snapshot_moves = tuple(getattr(snapshot, "moves", ()) or ())
        count = int(getattr(base, "move_number", 0) or 0)
        prefix = list(snapshot_moves[: min(count, len(snapshot_moves))])
        self._review_moves = prefix
        self._review_history = []
        self._review_manual_count = 0
        self._review_grid = [list(int(value or 0) for value in line) for line in grid]
        self._review_current_player = self._side_from_grid(grid)
        self._review_status = STATUS_PLAYING
        self._review_end_reason = None
        self._review_win_cells = ()
        self._review_last_move = getattr(base, "last_move", None)
        self._review_edited = True
        self._stop_autoplay()
        return True

    def undo_review_move(self):
        """Undo the latest manual stone in the editable review branch."""
        if not self._review_edited:
            return False
        self._stop_autoplay()
        if self._review_manual_count <= 1 or not self._review_history:
            self._clear_review_branch()
            self._refresh_suggestions()
            self._sync_controls()
            return True
        (
            grid,
            moves,
            current_player,
            status,
            end_reason,
            win_cells,
            last_move,
        ) = self._review_history.pop()
        self._review_grid = grid
        self._review_moves = moves
        self._review_current_player = current_player
        self._review_status = status
        self._review_end_reason = end_reason
        self._review_win_cells = win_cells
        self._review_last_move = last_move
        self._review_manual_count = max(0, self._review_manual_count - 1)
        self._review_frame = self._build_branch_frame()
        self._refresh_suggestions()
        self._sync_controls()
        return True

    undo_review = undo_review_move

    def place_review_move(self, row, col):
        """Place one manual stone on the review board (self-play branch)."""
        if self._snapshot is None:
            return False
        snapshot = self._snapshot
        rows = int(getattr(snapshot, "rows", 15) or 15)
        cols = int(getattr(snapshot, "cols", 15) or 15)
        try:
            row = int(row)
            col = int(col)
        except (TypeError, ValueError):
            return False
        if not (0 <= row < rows and 0 <= col < cols):
            return False
        if not self._review_edited:
            base = self._current_frame()
            if base is None:
                return False
            grid = getattr(base, "grid", ()) or ()
            if (
                0 <= row < len(grid)
                and 0 <= col < len(grid[row])
                and grid[row][col] not in (0, None)
            ):
                return False
            if not self._start_review_branch():
                return False
        if self._review_status != STATUS_PLAYING:
            return False
        if self._review_grid[row][col] not in (0, None):
            return False
        if self._review_manual_count > 0:
            self._review_history.append(
                (
                    [list(line) for line in self._review_grid],
                    list(self._review_moves),
                    self._review_current_player,
                    self._review_status,
                    self._review_end_reason,
                    tuple(self._review_win_cells),
                    self._review_last_move,
                )
            )
        self._review_manual_count += 1
        side = self._review_current_player
        side_int = 1 if side == "X" else 2
        self._review_grid[row][col] = side_int
        self._review_moves.append((row, col, side_int))
        self._review_last_move = (row, col, side)
        rule = rule_by_key(getattr(snapshot, "rule_key", "normal"))
        win_cells = winning_line(
            self._review_grid,
            rows,
            cols,
            row,
            col,
            side,
            rule,
            int(getattr(snapshot, "win_length", 5) or 5),
        )
        if win_cells:
            self._review_status = (
                STATUS_X_WINS if side == "X" else STATUS_O_WINS
            )
            self._review_end_reason = "line"
            self._review_win_cells = tuple(win_cells)
            self._review_current_player = side
        elif all(
            value not in (0, None)
            for line in self._review_grid
            for value in line
        ):
            self._review_status = STATUS_DRAW
            self._review_end_reason = "full"
            self._review_win_cells = ()
            self._review_current_player = side
        else:
            self._review_status = STATUS_PLAYING
            self._review_end_reason = None
            self._review_win_cells = ()
            self._review_current_player = other_side(side)
        self._review_frame = self._build_branch_frame()
        self._refresh_suggestions()
        self._sync_controls()
        return True

    # -- lifecycle ---------------------------------------------------------
    def show_snapshot(self, snapshot, score_state=None):
        self._snapshot = snapshot
        self._score_state = score_state
        self._clear_review_branch()
        self._suggestions = MoveSuggestions()
        frames = self._frames()
        if not frames:
            frames = tuple(getattr(snapshot, "frames", ()) or ())
        self._frame_index = max(0, len(frames) - 1)
        self._autoplay = False
        self._autoplay_next = 0
        self.play_button.set_text("Tự phát")
        self._laid_out_size = None
        self._refresh_suggestions()
        self._sync_controls()

    def close(self):
        self._stop_autoplay()
        callback = self._close_callback
        if callback is None:
            callback = getattr(self.flow, "close_evaluation", None)
        if callable(callback):
            return callback()
        return False

    # -- snapshot / service reading ---------------------------------------
    def _read_state(self):
        handle = self._score_state
        if handle is None:
            return {}
        if isinstance(handle, dict):
            return handle
        for name in ("current", "status"):
            reader = getattr(handle, name, None)
            if callable(reader):
                try:
                    result = reader()
                except Exception:
                    return {}
                if isinstance(result, dict):
                    return result
        if hasattr(handle, "frames") and hasattr(handle, "s"):
            return {
                "frames": handle.frames,
                "result": handle,
                "pending": False,
                "complete": True,
                "error": getattr(handle, "error", None),
            }
        poll = getattr(handle, "poll", None)
        if callable(poll):
            try:
                result = poll()
            except Exception:
                result = None
            if result is not None and hasattr(result, "frames"):
                return {
                    "frames": result.frames,
                    "result": result,
                    "pending": False,
                    "complete": True,
                    "error": getattr(result, "error", None),
                }
        return {}

    def _frames(self):
        snapshot_frames = tuple(getattr(self._snapshot, "frames", ()) or ())
        if self._snapshot is None:
            return ()
        view = self._read_state()
        frames = view.get("frames") if isinstance(view, dict) else None
        if frames:
            try:
                return tuple(frames)
            except TypeError:
                pass
        return snapshot_frames

    def _frame_count(self):
        return len(self._frames())

    def _current_frame(self):
        if self._review_frame is not None:
            return self._review_frame
        frames = self._frames()
        if not frames:
            return None
        index = max(0, min(len(frames) - 1, self._frame_index))
        return frames[index]

    # -- navigation --------------------------------------------------------
    def _clamp_index(self, index):
        max_index = self.max_frame_index
        return max(0, min(max_index, int(index)))

    def _stop_autoplay(self):
        if self._autoplay:
            self._autoplay = False
            self._autoplay_next = 0
            self.play_button.set_text("Tự phát")

    def _manual_nav(self, index):
        self._stop_autoplay()
        self._clear_review_branch()
        self._frame_index = self._clamp_index(index)
        self._refresh_suggestions()
        self._sync_controls()

    def go_first(self):
        self._manual_nav(0)

    def go_prev(self):
        if self._review_edited:
            self.undo_review_move()
            return
        self._manual_nav(self._frame_index - 1)

    def go_next(self):
        if self._review_edited:
            return
        self._manual_nav(self._frame_index + 1)

    def go_last(self):
        if self._review_edited:
            return
        self._manual_nav(self.max_frame_index)

    def toggle_autoplay(self):
        if self._review_edited:
            self._stop_autoplay()
            self._sync_controls()
            return
        max_index = self.max_frame_index
        if max_index < 1:
            self._stop_autoplay()
            self._sync_controls()
            return
        if self._autoplay:
            self._stop_autoplay()
            self._sync_controls()
            return
        if self._frame_index >= max_index:
            self._frame_index = 0
        self._autoplay = True
        self._autoplay_next = pygame.time.get_ticks() + int(
            getattr(settings, "GAME_EVAL_AUTOPLAY_MS", 700)
        )
        self.play_button.set_text("Tạm dừng")
        self._sync_controls()

    # -- events / update ---------------------------------------------------
    def handle_event(self, event):
        if self._snapshot is None:
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_LEFT:
                self.go_prev()
            elif event.key == pygame.K_RIGHT:
                self.go_next()
            elif event.key == pygame.K_HOME:
                self.go_first()
            elif event.key == pygame.K_END:
                self.go_last()
            elif event.key == pygame.K_SPACE:
                self.toggle_autoplay()
            return
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.timeline_rect.collidepoint(event.pos)
        ):
            if self._review_edited:
                return
            max_index = self.max_frame_index
            if max_index <= 0:
                self._manual_nav(0)
            else:
                width = max(1, self.track_right - self.track_left)
                ratio = (event.pos[0] - self.track_left) / width
                index = int(round(ratio * max_index))
                self._manual_nav(index)
            return
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.board_rect.collidepoint(event.pos)
        ):
            cell = self.cell_at(event.pos)
            if cell is not None:
                self.place_review_move(cell[0], cell[1])
            return
        # Everything else (buttons) is forwarded through sprites; clicks on the
        # background are no-ops.
        super().handle_event(event)

    def update(self):
        if self._autoplay:
            max_index = self.max_frame_index
            if max_index < 1 or self._frame_index >= max_index:
                self._stop_autoplay()
            else:
                now = pygame.time.get_ticks()
                if now >= self._autoplay_next:
                    self._frame_index = min(max_index, self._frame_index + 1)
                    self._autoplay_next = now + int(
                        getattr(settings, "GAME_EVAL_AUTOPLAY_MS", 700)
                    )
                    if self._frame_index >= max_index:
                        self._stop_autoplay()
        self._sync_controls()
        self.sprites.update()

    # -- layout ------------------------------------------------------------
    def arrange(self, surface):
        width = surface.get_width()
        snapshot = self._snapshot
        rows = int(getattr(snapshot, "rows", 15) or 15)
        cols = int(getattr(snapshot, "cols", 15) or 15)
        board_size = settings.GAME_EVAL_BOARD_SIZE
        cell_size = max(1, min(board_size // max(1, rows), board_size // max(1, cols)))
        board_w = cols * cell_size
        board_h = rows * cell_size
        self.board_rect = pygame.Rect(
            settings.GAME_EVAL_MARGIN,
            settings.GAME_EVAL_BOARD_TOP,
            board_w,
            board_h,
        )
        right_x = self.board_rect.right + settings.GAME_EVAL_COLUMN_GAP
        panel_w = max(120, width - settings.GAME_EVAL_SIDE_MARGIN - right_x)
        self.summary_rect = pygame.Rect(
            right_x,
            settings.GAME_EVAL_SUMMARY_TOP,
            panel_w,
            settings.GAME_EVAL_SUMMARY_HEIGHT,
        )
        self.current_rect = pygame.Rect(
            right_x,
            settings.GAME_EVAL_CURRENT_TOP,
            panel_w,
            settings.GAME_EVAL_CURRENT_HEIGHT,
        )
        self.timeline_rect = pygame.Rect(
            right_x,
            settings.GAME_EVAL_TIMELINE_TOP,
            panel_w,
            settings.GAME_EVAL_TIMELINE_HEIGHT,
        )
        self.legend_rect = pygame.Rect(
            right_x,
            settings.GAME_EVAL_LEGEND_TOP,
            panel_w,
            settings.GAME_EVAL_LEGEND_HEIGHT,
        )
        self.track_left = self.timeline_rect.left + settings.GAME_EVAL_TIMELINE_TRACK_PAD
        self.track_right = self.timeline_rect.right - settings.GAME_EVAL_TIMELINE_TRACK_PAD
        self._track_left = self.track_left
        self._track_right = self.track_right
        self.timeline_track_left = self.track_left
        self.timeline_track_right = self.track_right
        self.track_y = self.timeline_rect.top + 70

        self.back_button.rect.topright = (
            width - settings.BUTTON_MARGIN,
            settings.BUTTON_MARGIN,
        )
        x = settings.GAME_EVAL_MARGIN
        y = settings.GAME_EVAL_CONTROL_Y
        step = settings.GAME_EVAL_CONTROL_WIDTH + settings.GAME_EVAL_CONTROL_GAP
        for index, button in enumerate(self.control_buttons):
            button.rect.topleft = (x + index * step, y)
        self._sync_controls()

    def _sync_controls(self):
        max_index = self.max_frame_index
        if self._review_edited:
            first_enabled = self._frame_index > 0 or self._review_manual_count > 0
            prev_enabled = True
            next_enabled = False
            last_enabled = False
            play_enabled = False
        else:
            first_enabled = self._frame_index > 0
            prev_enabled = self._frame_index > 0
            next_enabled = self._frame_index < max_index
            last_enabled = self._frame_index < max_index
            play_enabled = max_index >= 1
        self._set_enabled(self.first_button, first_enabled)
        self._set_enabled(self.prev_button, prev_enabled)
        self._set_enabled(self.next_button, next_enabled)
        self._set_enabled(self.last_button, last_enabled)
        self._set_enabled(self.play_button, play_enabled)
        label = "Tạm dừng" if self._autoplay and play_enabled else "Tự phát"
        if self.play_button.text != label:
            self.play_button.set_text(label)

    @staticmethod
    def _set_enabled(button, enabled):
        if button.enabled != enabled:
            button.set_enabled(enabled)

    # -- rendering helpers -------------------------------------------------
    @staticmethod
    def _font(size):
        return assets.font(size, unicode=True)

    def _text(self, surface, text, pos, size, color, *, anchor="topleft", max_width=None):
        font = self._font(size)
        if max_width is not None and font.size(text)[0] > max_width:
            while text and font.size(text + "…")[0] > max_width:
                text = text[:-1]
            text = text + "…"
        image = font.render(text, True, color)
        rect = image.get_rect()
        setattr(rect, anchor, pos)
        surface.blit(image, rect)
        return rect

    def _panel(self, surface, rect):
        pygame.draw.rect(
            surface,
            (*settings.GAME_EVAL_PANEL_COLOR, 235),
            rect,
            border_radius=settings.GAME_EVAL_PANEL_RADIUS,
        )
        pygame.draw.rect(
            surface,
            settings.GAME_EVAL_PANEL_BORDER_COLOR,
            rect,
            width=settings.GAME_EVAL_PANEL_BORDER,
            border_radius=settings.GAME_EVAL_PANEL_RADIUS,
        )
        cyberUI.frame(surface, rect, settings.NEON_VIOLET,
                      pygame.time.get_ticks() * 0.001, cut=12)

    def _is_computer_mode(self):
        mode = getattr(self._snapshot, "mode", "")
        if hasattr(mode, "value"):
            mode = mode.value
        return str(mode) in ("computer", "Computer", "COMPUTER")

    def _player_labels(self):
        if self._is_computer_mode():
            return "Bạn (X)", "AI (O)"
        return "X", "O"

    def _outcome_text(self):
        snapshot = self._snapshot
        if snapshot is None:
            return ""
        status = getattr(snapshot, "status", "playing")
        resigned_by = getattr(snapshot, "resigned_by", None)
        end_reason = getattr(snapshot, "end_reason", None)
        computer = self._is_computer_mode()
        valid_resign = (
            resigned_by in ("X", "O")
            and end_reason in (None, "resign")
            and (
                (resigned_by == "X" and status == "o_wins")
                or (resigned_by == "O" and status == "x_wins")
            )
        )
        if valid_resign or end_reason == "resign":
            if resigned_by == "O":
                return "X thắng — O đầu hàng"
            if resigned_by == "X":
                if computer:
                    return "AI (O) thắng — Bạn (X) đầu hàng"
                return "O thắng — X đầu hàng"
        if status == "x_wins":
            if computer:
                return "Bạn (X) thắng — chuỗi thắng hợp lệ"
            return "X thắng — chuỗi thắng hợp lệ"
        if status == "o_wins":
            if computer:
                return "AI (O) thắng — chuỗi thắng hợp lệ"
            return "O thắng — chuỗi thắng hợp lệ"
        if status == "draw":
            return "Hòa — bàn đã đầy"
        return ""

    def _resign_label(self):
        snapshot = self._snapshot
        if snapshot is None:
            return ""
        resigned_by = getattr(snapshot, "resigned_by", None)
        if resigned_by == "O":
            return "O đã đầu hàng"
        if resigned_by == "X":
            if self._is_computer_mode():
                return "Bạn đã đầu hàng"
            return "X đã đầu hàng"
        return "Đầu hàng"

    def _progress_info(self):
        frames = self._frames()
        position_frames = [f for f in frames if not getattr(f, "result_frame", False)]
        total = len(position_frames)
        evaluated = sum(
            1 for f in position_frames if getattr(f, "position_score", None) is not None
        )
        fallback_frames = sum(
            1 for f in position_frames if getattr(f, "fallback_used", False)
        )
        view = self._read_state()
        if isinstance(view, dict) and view:
            total = int(view.get("total", total) or 0) or total
            evaluated = int(view.get("evaluated", evaluated))
            fallback_frames = int(view.get("fallback_frames", fallback_frames))
        result = view.get("result") if isinstance(view, dict) else None
        complete = bool(
            (view.get("complete") if isinstance(view, dict) else False)
            or (result is not None and not (isinstance(view, dict) and view.get("pending")))
            or (total > 0 and evaluated >= total)
        )
        if complete:
            evaluated = total
        needed_count = sum(
            1 for f in position_frames if not getattr(f, "terminal", False)
        )
        all_fallback = bool(
            complete and needed_count > 0 and fallback_frames >= needed_count
        )
        some_fallback = bool(fallback_frames > 0)
        return {
            "frames": frames,
            "total": total,
            "evaluated": evaluated,
            "fallback_frames": fallback_frames,
            "complete": complete,
            "all_fallback": all_fallback,
            "some_fallback": some_fallback,
            "result": result,
            "error": view.get("error") if isinstance(view, dict) else None,
        }

    # -- board drawing -----------------------------------------------------
    def _piece_image(self, player, cell_size):
        key = (player, cell_size)
        if key in self._piece_cache:
            return self._piece_cache[key]
        name = (
            settings.PIECE_X_IMAGE
            if player == "X" or player == 1
            else settings.PIECE_O_IMAGE
        )
        image = assets.load("pieces", name)
        if image.get_size() != (cell_size, cell_size):
            image = pygame.transform.smoothscale(image, (cell_size, cell_size))
        self._piece_cache[key] = image
        return image

    def _draw_board(self, surface, frame):
        rect = self.board_rect
        snapshot = self._snapshot
        rows = int(getattr(snapshot, "rows", 15) or 15)
        cols = int(getattr(snapshot, "cols", 15) or 15)
        cell_size = max(1, min(rect.width // max(1, cols), rect.height // max(1, rows)))
        pygame.draw.rect(surface, (10, 14, 26), rect)
        for row in range(rows):
            for col in range(cols):
                tile = pygame.Rect(
                    rect.left + col * cell_size,
                    rect.top + row * cell_size,
                    cell_size,
                    cell_size,
                )
                base = (18, 24, 42) if (row + col) % 2 == 0 else (14, 19, 34)
                pygame.draw.rect(surface, base, tile)
                pygame.draw.rect(surface, (0, 240, 255, 28), tile, 1)
        if frame is None:
            pygame.draw.rect(surface, settings.NEON_CYAN, rect, 2)
            return
        last_move = getattr(frame, "last_move", None)
        if last_move is not None:
            lr, lc = int(last_move[0]), int(last_move[1])
            if 0 <= lr < rows and 0 <= lc < cols:
                tile = pygame.Rect(
                    rect.left + lc * cell_size,
                    rect.top + lr * cell_size,
                    cell_size,
                    cell_size,
                )
                overlay = pygame.Surface((cell_size, cell_size), pygame.SRCALPHA)
                overlay.fill((*settings.NEON_AMBER, 65))
                pygame.draw.rect(overlay, settings.NEON_AMBER, (1, 1, cell_size - 2, cell_size - 2), 2)
                surface.blit(overlay, tile.topleft)
        win_cells = getattr(frame, "win_cells", ()) or ()
        for cell in win_cells:
            wr, wc = int(cell[0]), int(cell[1])
            if 0 <= wr < rows and 0 <= wc < cols:
                tile = pygame.Rect(
                    rect.left + wc * cell_size,
                    rect.top + wr * cell_size,
                    cell_size,
                    cell_size,
                )
                overlay = pygame.Surface((cell_size, cell_size), pygame.SRCALPHA)
                overlay.fill((*settings.NEON_EMERALD, 85))
                pygame.draw.rect(overlay, settings.NEON_EMERALD, (1, 1, cell_size - 2, cell_size - 2), 2)
                surface.blit(overlay, tile.topleft)
        grid = getattr(frame, "grid", ()) or ()
        for row in range(min(rows, len(grid))):
            grid_row = grid[row]
            for col in range(min(cols, len(grid_row))):
                value = grid_row[col]
                if value in (0, None):
                    continue
                player = "X" if value == 1 else "O"
                piece = self._piece_image(player, cell_size)
                surface.blit(
                    piece,
                    (rect.left + col * cell_size, rect.top + row * cell_size),
                )
        for cell, color in (
            (self._suggestions.best, settings.GAME_EVAL_SUGGESTION_COLOR),
            (self._suggestions.reply, settings.GAME_EVAL_REPLY_COLOR),
        ):
            if cell is None:
                continue
            sr, sc = int(cell[0]), int(cell[1])
            if 0 <= sr < rows and 0 <= sc < cols:
                tile = pygame.Rect(
                    rect.left + sc * cell_size,
                    rect.top + sr * cell_size,
                    cell_size,
                    cell_size,
                )
                overlay = pygame.Surface((cell_size, cell_size), pygame.SRCALPHA)
                overlay.fill((*color, 70))
                pygame.draw.rect(
                    overlay,
                    color,
                    (1, 1, cell_size - 2, cell_size - 2),
                    2,
                )
                surface.blit(overlay, tile.topleft)
        # Position marker (current frame / last move ring).
        if last_move is not None:
            lr, lc = int(last_move[0]), int(last_move[1])
            if 0 <= lr < rows and 0 <= lc < cols:
                cx = rect.left + lc * cell_size + cell_size // 2
                cy = rect.top + lr * cell_size + cell_size // 2
                pygame.draw.circle(surface, settings.NEON_AMBER, (cx, cy), max(6, cell_size // 5), 2)
        pygame.draw.rect(surface, settings.NEON_CYAN, rect, 2)

    # -- render ------------------------------------------------------------
    def render(self, surface):
        if self._snapshot is None:
            surface.blit(self.background(surface), (0, 0))
            self._render_bg_fx(surface)
            self.sprites.draw(surface)
            return
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        info = self._progress_info()
        frames = info["frames"]
        frame = self._current_frame()
        result = info["result"]
        snapshot = self._snapshot
        width = surface.get_width()
        margin = settings.GAME_EVAL_MARGIN

        # Header
        self._text(
            surface,
            "Đánh giá ván đấu",
            (margin, settings.GAME_EVAL_HEADER_TOP),
            settings.GAME_EVAL_TITLE_SIZE,
            settings.GAME_EVAL_ACCENT_COLOR,
        )
        rule_label = getattr(snapshot, "rule_label", "") or getattr(snapshot, "rule_key", "")
        mode_label = "Vs AI" if self._is_computer_mode() else "Local PvP"
        meta = f"Luật: {rule_label} · Chế độ: {mode_label}"
        self._text(
            surface,
            meta,
            (margin, settings.GAME_EVAL_HEADER_TOP + 44),
            settings.GAME_EVAL_META_SIZE,
            settings.GAME_EVAL_MUTED_COLOR,
            max_width=max(120, self.back_button.rect.left - margin - 16),
        )

        self._draw_board(surface, frame)
        self._render_summary(surface, info)
        self._render_current(surface, frame, info)
        self._render_timeline(surface, info)
        self._render_legend(surface, info)
        self.sprites.draw(surface)

    def _render_summary(self, surface, info):
        rect = self.summary_rect
        self._panel(surface, rect)
        result = info["result"]
        complete = info["complete"] and result is not None
        x_label, o_label = self._player_labels()
        review_score = None
        if self._review_edited and self._review_frame is not None:
            review_score = getattr(self._review_frame, "position_score", None)
        if review_score is not None:
            outcome = "Thế cờ đang xem lại"
        else:
            outcome = self._outcome_text()
        self._text(
            surface,
            outcome,
            (rect.left + 16, rect.top + 8),
            settings.GAME_EVAL_TEXT_SIZE,
            settings.GAME_EVAL_TEXT_COLOR,
            max_width=rect.width - 32,
        )
        score_font = settings.GAME_EVAL_SCORE_FONT_SIZE
        if review_score is not None:
            review_x, review_o = display_scores(review_score)
            x_text = format_player_score(review_x)
            o_text = format_player_score(review_o)
        elif complete:
            x_text = format_player_score(result.e_x)
            o_text = format_player_score(result.e_o)
        else:
            x_text = "…"
            o_text = "…"
        self._text(
            surface,
            f"{x_label} {x_text}",
            (rect.left + 16, rect.top + 38),
            score_font,
            settings.GAME_EVAL_X_COLOR,
        )
        self._text(
            surface,
            f"{o_label} {o_text}",
            (rect.left + rect.width // 2 + 8, rect.top + 38),
            score_font,
            settings.GAME_EVAL_O_COLOR,
        )
        if review_score is not None:
            breakdown = (
                f"Điểm thế cờ hiện tại · Nước "
                f"{getattr(self._review_frame, 'move_number', 0)}"
            )
            self._text(
                surface,
                breakdown,
                (rect.left + 16, rect.bottom - 26),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
                max_width=rect.width - 32,
            )
        elif complete:
            r_x, r_o = display_scores(result.r)
            breakdown = (
                f"Điểm ván: X {format_player_score(result.e_x)} · O {format_player_score(result.e_o)} · "
                f"Kết quả: X {format_player_score(r_x)} · O {format_player_score(r_o)} · "
                f"Chất lượng: ≈ {_format_fraction_approx(result.q)}"
            )
            self._text(
                surface,
                breakdown,
                (rect.left + 16, rect.bottom - 26),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
                max_width=rect.width - 32,
            )
        else:
            status_text = "Đang tính…"
            if info.get("error"):
                status_text = "Không thể tính đầy đủ — hiển thị an toàn"
            self._text(
                surface,
                status_text,
                (rect.left + 16, rect.bottom - 28),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
            )
            total = max(1, info["total"])
            ratio = max(0.0, min(1.0, info["evaluated"] / total))
            bar = pygame.Rect(rect.left + 16, rect.bottom - 12, rect.width - 32, 5)
            pygame.draw.rect(surface, settings.GAME_EVAL_TIMELINE_TRACK_COLOR, bar, border_radius=2)
            fill = pygame.Rect(bar.left, bar.top, int(bar.width * ratio), bar.height)
            pygame.draw.rect(surface, settings.GAME_EVAL_ACCENT_COLOR, fill, border_radius=2)

    def _render_current(self, surface, frame, info):
        rect = self.current_rect
        self._panel(surface, rect)
        snapshot = self._snapshot
        total_moves = int(getattr(snapshot, "move_count", 0) or 0)
        if frame is None:
            heading = "Không có thế cờ"
            last_text = ""
            score_text = ""
            event_text = ""
        elif self._review_edited:
            heading = f"Thế cờ xem lại — Nước {getattr(frame, 'move_number', 0)}"
            last_text = self._last_move_text(frame)
            score_text = self._frame_score_text(frame)
            event_text = self._event_text(frame) or self._suggestion_text()
        elif getattr(frame, "result_frame", False):
            heading = f"Kết quả — {self._resign_label()}"
            last_text = self._last_move_text(frame)
            score_text = self._frame_score_text(frame)
            event_text = self._resign_label()
        elif getattr(frame, "index", 0) == 0:
            heading = "Thế cờ ban đầu"
            last_text = "Chưa có nước đi"
            score_text = self._frame_score_text(frame)
            event_text = ""
        else:
            heading = f"Nước {getattr(frame, 'move_number', getattr(frame, 'index', 0))} / {total_moves}"
            last_text = self._last_move_text(frame)
            score_text = self._frame_score_text(frame)
            event_text = self._event_text(frame)
        if not event_text:
            event_text = self._suggestion_text()
        self._text(
            surface,
            heading,
            (rect.left + 16, rect.top + 8),
            settings.GAME_EVAL_HEADING_SIZE,
            settings.GAME_EVAL_TEXT_COLOR,
            max_width=rect.width - 32,
        )
        if last_text:
            self._text(
                surface,
                last_text,
                (rect.left + 16, rect.top + 38),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
                max_width=rect.width - 32,
            )
        if score_text:
            self._text(
                surface,
                score_text,
                (rect.left + 16, rect.top + 62),
                settings.GAME_EVAL_TEXT_SIZE,
                settings.GAME_EVAL_TEXT_COLOR,
                max_width=rect.width - 32,
            )
        if event_text:
            self._text(
                surface,
                event_text,
                (rect.left + 16, rect.top + 88),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_WIN_COLOR if "Tuyến thắng" in event_text else settings.GAME_EVAL_LAST_MOVE_COLOR,
                max_width=rect.width - 32,
            )

    def _last_move_text(self, frame):
        last_move = getattr(frame, "last_move", None)
        if last_move is None:
            return ""
        row, col = int(last_move[0]), int(last_move[1])
        stone = "X" if last_move[2] in ("X", 1) else "O"
        return f"Vừa đi: Hàng {row + 1}, Cột {col + 1} — {stone}"

    def _frame_score_text(self, frame):
        score = getattr(frame, "position_score", None)
        if score is None:
            return "Đang đánh giá thế cờ này…"
        e_x = getattr(frame, "e_x", None)
        e_o = getattr(frame, "e_o", None)
        if e_x is None or e_o is None:
            e_x, e_o = display_scores(score)
        return (
            f"Điểm thế cờ: X {format_player_score(e_x)} · "
            f"O {format_player_score(e_o)}"
        )

    @staticmethod
    def _event_text(frame):
        if getattr(frame, "win_cells", ()):
            return "Tuyến thắng"
        if getattr(frame, "end_reason", None) == "full":
            return "Hòa — bàn đã đầy"
        if getattr(frame, "end_reason", None) == "resign":
            return "Đầu hàng"
        return ""

    def _render_timeline(self, surface, info):
        rect = self.timeline_rect
        self._panel(surface, rect)
        self._text(
            surface,
            "Diễn biến",
            (rect.left + 16, rect.top + 10),
            settings.GAME_EVAL_HEADING_SIZE,
            settings.GAME_EVAL_TEXT_COLOR,
        )
        frames = info["frames"]
        max_index = max(0, len(frames) - 1)
        left = self.track_left
        right = self.track_right
        y = self.track_y
        track = pygame.Rect(left, y - 4, max(1, right - left), 8)
        pygame.draw.rect(
            surface, settings.GAME_EVAL_TIMELINE_TRACK_COLOR, track, border_radius=4
        )
        if max_index == 0:
            positions = [(0, left)]
        else:
            span = max(1, right - left)
            positions = [
                (i, left + int(round(i * span / max_index)))
                for i in range(max_index + 1)
            ]
        for index, x in positions:
            frame = frames[index] if index < len(frames) else None
            score = getattr(frame, "position_score", None) if frame is not None else None
            if getattr(frame, "result_frame", False):
                color = settings.GAME_EVAL_LAST_MOVE_COLOR
            elif score is not None and score > 0:
                color = settings.GAME_EVAL_X_COLOR
            elif score is not None and score < 0:
                color = settings.GAME_EVAL_O_COLOR
            else:
                color = settings.GAME_EVAL_MUTED_COLOR
            marker_h = 18 if index == self._frame_index else 10
            pygame.draw.line(
                surface,
                color,
                (x, y - marker_h // 2),
                (x, y + marker_h // 2),
                2 if index == self._frame_index else 1,
            )
        if positions:
            current_index = max(0, min(max_index, self._frame_index))
            cx = positions[current_index][1]
            pygame.draw.polygon(
                surface,
                settings.GAME_EVAL_TIMELINE_MARKER_COLOR,
                [(cx, y - 14), (cx - 7, y - 26), (cx + 7, y - 26)],
            )
            pygame.draw.circle(
                surface, settings.GAME_EVAL_TIMELINE_MARKER_COLOR, (cx, y), 6, 2
            )
            total_moves = int(getattr(self._snapshot, "move_count", max_index) or 0)
            last_label = "Kết quả" if (
                len(frames) > 0 and getattr(frames[-1], "result_frame", False)
            ) else f"Nước {total_moves}"
            self._text(
                surface,
                "Nước 0",
                (left, y + 26),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
            )
            self._text(
                surface,
                last_label,
                (right, y + 26),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
                anchor="topright",
            )
        if info["complete"]:
            progress_text = "Đã đánh giá xong"
        else:
            progress_text = f"Đã đánh giá {info['evaluated']} / {info['total']} thế cờ"
        self._text(
            surface,
            progress_text,
            (rect.left + 16, rect.top + 148),
            settings.GAME_EVAL_SMALL_TEXT_SIZE,
            settings.GAME_EVAL_MUTED_COLOR,
        )

    def _render_legend(self, surface, info):
        rect = self.legend_rect
        self._panel(surface, rect)
        y = rect.top + 12
        items = (
            ("X", settings.GAME_EVAL_X_COLOR),
            ("O", settings.GAME_EVAL_O_COLOR),
            ("Gợi ý", settings.GAME_EVAL_SUGGESTION_COLOR),
            ("Phản kháng", settings.GAME_EVAL_REPLY_COLOR),
            ("Nước vừa đi", settings.GAME_EVAL_LAST_MOVE_COLOR),
            ("Tuyến thắng", settings.GAME_EVAL_WIN_COLOR),
            ("Đầu hàng / Kết quả", settings.GAME_EVAL_MUTED_COLOR),
        )
        x = rect.left + 16
        for label, color in items:
            font = self._font(settings.GAME_EVAL_SMALL_TEXT_SIZE)
            text_w = font.size(label)[0]
            if x + text_w + 28 > rect.right - 8:
                break
            pygame.draw.rect(surface, color, (x, y + 2, 12, 12), border_radius=2)
            self._text(
                surface,
                label,
                (x + 18, y),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
            )
            x += text_w + 34
        y += 28
        if info["complete"]:
            progress = "Đã đánh giá xong"
        else:
            progress = f"Đã đánh giá {info['evaluated']} / {info['total']} thế cờ"
        self._text(
            surface,
            progress,
            (rect.left + 16, y),
            settings.GAME_EVAL_SMALL_TEXT_SIZE,
            settings.GAME_EVAL_TEXT_COLOR,
        )
        y += 24
        if info["some_fallback"]:
            if info["all_fallback"]:
                note = "Đang dùng đánh giá dự phòng cho toàn bộ ván."
            else:
                note = "Đang dùng đánh giá dự phòng cho một phần ván."
            self._text(
                surface,
                note,
                (rect.left + 16, y),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_LAST_MOVE_COLOR,
                max_width=rect.width - 32,
            )
            y += 24
        if info.get("error"):
            self._text(
                surface,
                "Một phần ván chưa đánh giá được — dùng kết quả an toàn.",
                (rect.left + 16, y),
                settings.GAME_EVAL_SMALL_TEXT_SIZE,
                settings.GAME_EVAL_MUTED_COLOR,
                max_width=rect.width - 32,
            )
            y += 24
        self._text(
            surface,
            "← → · Home/End · Space · Esc",
            (rect.left + 16, rect.bottom - 24),
            settings.GAME_EVAL_SMALL_TEXT_SIZE,
            settings.GAME_EVAL_MUTED_COLOR,
        )
