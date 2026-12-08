import pygame

import settings
from screen import Screen
from board import Board
from Button import Button
from states import ScreenState


class GameScreen(Screen):
    """Game screen: the Caro board plus 'Start' and 'Settings' buttons."""

    def __init__(self, navigate, opponent=None):
        super().__init__()
        self.board = Board()
        self.opponent = opponent
        self.status_font = pygame.font.Font(settings.FONT_NAME, settings.FONT_SIZE)
        self.start_button = Button("Home", lambda: navigate(ScreenState.START))
        self.settings_button = Button(
            "Settings", lambda: navigate(ScreenState.SETTINGS)
        )
        self.sprites.add(self.board, self.start_button, self.settings_button)

    def reset(self):
        self.board.reset()

    def handle_event(self, event):
        if self.opponent is None or self.board.current_player == Board.PLAYER_X:
            self.board.handle_event(event)
        self.start_button.handle_event(event)
        self.settings_button.handle_event(event)

    def update(self):
        super().update()
        if (
            self.opponent is not None
            and self.board.current_player == Board.PLAYER_O
            and self.board.winner is None
            and not self.board.is_full
        ):
            move = self.opponent.choose_move(self.board)
            if move is not None:
                self.board.place(*move)

    def render(self, surface):
        super().render(surface)
        if self.opponent is None:
            return
        if self.board.winner == Board.PLAYER_X:
            status = "You win"
        elif self.board.winner == Board.PLAYER_O:
            status = "Model wins"
        elif self.board.is_full:
            status = "Draw"
        else:
            status = (
                "Your turn (X)" if self.board.current_player == Board.PLAYER_X
                else "Model's turn (O)"
            )
        label = self.status_font.render(status, True, settings.BOARD_COLOR)
        status_position = (self.board.rect.centerx, self.board.rect.bottom + 8)
        surface.blit(label, label.get_rect(midtop=status_position))

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        self.board.rect.midtop = (center_x, settings.BOARD_MARGIN)
        button_center_y = (
            surface.get_height()
            - settings.BUTTON_MARGIN
            - settings.BUTTON_HEIGHT // 2
        )
        offset = (settings.BUTTON_WIDTH + settings.BUTTON_GAP) // 2
        self.start_button.rect.center = (center_x - offset, button_center_y)
        self.settings_button.rect.center = (center_x + offset, button_center_y)
