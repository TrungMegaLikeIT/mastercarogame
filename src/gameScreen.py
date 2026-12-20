from pathlib import Path

import settings
from screen import Screen
from Button import Button
from board import Board
from label import Label
from states import PlayMode


class GameScreen(Screen):
    def __init__(self, flow, opponent=None):
        super().__init__()
        self.flow = flow
        self.opponent = opponent
        self._opponents = {}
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

    def play_opponent_turn(self):
        if not self._is_opponent_turn():
            return
        opponent = self.opponent
        if opponent is None:
            key = self.board.rule.key
            opponent = self._opponents.get(key)
            if opponent is None:
                from modelPlayer import ModelPlayer
                name = "vncaromodel.pth" if key == "vietnam" else "caro_model.pth"
                opponent = self._opponents[key] = ModelPlayer(
                    Path(__file__).with_name(name)
                )
        move = opponent.choose_move(self.board)
        if move is not None:
            self.board.place(*move)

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
