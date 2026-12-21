from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import logging
from pathlib import Path

import settings
from screen import Screen
from Button import Button
from board import Board
from label import Label
from states import PlayMode


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InferenceBoard:
    rows: int
    cols: int
    grid: tuple
    moves: tuple
    current_player: int
    is_over: bool
    rule_key: str
    history_id: object


class GameScreen(Screen):
    def __init__(self, flow, opponent=None):
        super().__init__()
        self.flow = flow
        self.opponent = opponent
        self._opponents = {}
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._inference = None
        self._history_id = object()
        self._move_list = None
        self._failed_turn = None
        self.board = Board(on_move=self.after_move)
        self.status_label = Label()
        self.rule_label = Label("", font_size=settings.RULE_FONT_SIZE, unicode=True)
        self.save_button = Button(
            "Save",
            flow.save,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="green",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.save_as_button = Button(
            "Save As",
            flow.save_as,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.home_button = Button("Home", flow.request_home, color="blue")
        self.settings_button = Button("Settings", flow.open_settings, color="grey")
        self.sprites.add(
            self.board,
            self.status_label,
            self.rule_label,
            self.save_button,
            self.save_as_button,
            self.home_button,
            self.settings_button,
        )
        self.after_move(self.board)

    def new_game(self, rule=None):
        self.board.set_rule(rule)
        self.board.reset()
        self.after_move(self.board)

    def after_move(self, board):
        self.status_label.set_text(self._status_text())
        self.rule_label.set_text(board.rule.board_label)
        self.flow.after_move(board)

    def _is_opponent_turn(self):
        session = self.flow.session
        return (
            session is not None
            and session.mode == PlayMode.COMPUTER
            and self.board.current_player == Board.PLAYER_O
            and not self.board.is_over
        )

    def handle_event(self, event):
        if not self._is_opponent_turn():
            super().handle_event(event)
            return
        for button in (
            self.save_button,
            self.save_as_button,
            self.home_button,
            self.settings_button,
        ):
            button.handle_event(event)

    def _choose_move(self, snapshot):
        opponent = self.opponent
        if opponent is None:
            key = snapshot.rule_key
            opponent = self._opponents.get(key)
            if opponent is None:
                import torch
                from modelPlayer import ModelPlayer

                torch.set_num_threads(1)
                name = "vncaromodel.pth" if key == "vietnam" else "caro_model.pth"
                opponent = self._opponents[key] = ModelPlayer(
                    Path(__file__).with_name(name)
                )
        return opponent.choose_move(snapshot)

    def _inference_position(self):
        if self.board.moves is not self._move_list:
            self._move_list = self.board.moves
            self._history_id = object()
        return (
            self._history_id, len(self.board.moves),
            self.board.current_player, self.board.rule.key,
        )

    def cancel_inference(self):
        self._history_id = object()
        self._failed_turn = None
        if self._inference is not None:
            self._inference[0].cancel()

    def close(self):
        self.cancel_inference()
        self._worker.shutdown(wait=False, cancel_futures=True)

    def advance_inference(self):
        """Run after flip so the player's move is visible before the AI starts."""
        if self._inference is not None:
            future, requested_position = self._inference
            if not future.done():
                return
            self._inference = None
            if (
                self._is_opponent_turn()
                and requested_position == self._inference_position()
                and not future.cancelled()
            ):
                try:
                    move = future.result()
                except Exception:
                    logger.exception("Caro inference failed")
                    move = None
                if move is None or not self.board.place(*move):
                    self._failed_turn = requested_position
                    self.status_label.set_text("AI move unavailable")

        if not self._is_opponent_turn():
            return
        position = self._inference_position()
        if position == self._failed_turn:
            return
        board = self.board
        snapshot = InferenceBoard(
            board.rows, board.cols, tuple(map(tuple, board.grid)), tuple(board.moves),
            board.current_player, board.is_over, board.rule.key, self._history_id,
        )
        self._inference = self._worker.submit(self._choose_move, snapshot), position

    def _status_text(self):
        session = self.flow.session
        if session is not None and session.mode == PlayMode.COMPUTER:
            if self.board.status == Board.STATUS_X_WINS:
                return "You win!"
            if self.board.status == Board.STATUS_O_WINS:
                return "AI wins!"
            if self.board.is_over:
                return "Draw"
            if self.board.current_player == Board.PLAYER_X:
                return "Your turn (X)"
            return "AI turn (O)"
        if self.board.status == Board.STATUS_X_WINS:
            return "X wins!"
        if self.board.status == Board.STATUS_O_WINS:
            return "O wins!"
        if self.board.status == Board.STATUS_DRAW:
            return "Draw"
        player = "X" if self.board.current_player == Board.PLAYER_X else "O"
        return "Turn: %s" % player

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        self.board.rect.midtop = (center_x, settings.BOARD_MARGIN)
        self.status_label.rect.midleft = (
            self.board.rect.right + settings.STATUS_GAP,
            self.board.rect.centery,
        )
        self.rule_label.rect.midleft = (
            self.board.rect.right + settings.STATUS_GAP,
            self.status_label.rect.bottom + settings.RULE_LABEL_GAP,
        )
        self.save_button.rect.topleft = (
            settings.BUTTON_MARGIN,
            settings.BUTTON_MARGIN,
        )
        self.save_as_button.rect.topleft = (
            self.save_button.rect.right + settings.SAVE_GAP,
            settings.BUTTON_MARGIN,
        )
        offset = (settings.BUTTON_WIDTH + settings.BUTTON_GAP) // 2
        y = surface.get_height() - settings.BUTTON_MARGIN - settings.BUTTON_HEIGHT // 2
        self.home_button.rect.center = (center_x - offset, y)
        self.settings_button.rect.center = (center_x + offset, y)
