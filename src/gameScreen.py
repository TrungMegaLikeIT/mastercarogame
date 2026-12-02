import settings as settings
from screen import Screen
from Button import Button
from board import Board
from states import ScreenState


class GameScreen(Screen):
    """The caro board with Home and Settings buttons below it."""

    def __init__(self, navigate):
        super().__init__()
        self.board = Board()
        self.start_button = Button(
            "btn_home.png", lambda: navigate(ScreenState.START)
        )
        self.settings_button = Button(
            "btn_settings.png", lambda: navigate(ScreenState.SETTINGS)
        )
        self.sprites.add(self.board, self.start_button, self.settings_button)

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        self.board.rect.midtop = (center_x, settings.BOARD_MARGIN)
        offset = settings.BUTTON_WIDTH + settings.BUTTON_GAP
        y = surface.get_height() - settings.BUTTON_MARGIN - settings.BUTTON_HEIGHT // 2
        self.start_button.rect.center = (center_x - offset // 2, y)
        self.settings_button.rect.center = (center_x + offset // 2, y)