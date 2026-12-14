import settings
from screen import Screen
from Button import Button
from board import Board
from label import Label


class GameScreen(Screen):
    def __init__(self, flow):
        super().__init__()
        self.flow = flow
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

    def _status_text(self):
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
