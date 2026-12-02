import settings as settings
from screen import Screen
from Button import Button
from TextBox import TextBox
from states import ScreenState
import config as config


class SettingScreen(Screen):
    """Settings screen; its buttons and the username input depend on the source.

    - reached from START: single "Back to Start", username is editable;
    - reached from GAME: "Back to Game" + "Back to Start", username is read-only.
    """

    def __init__(self, navigate, source_state):
        super().__init__()
        editable = source_state != ScreenState.GAME
        self.username_box = TextBox(config.username(), editable=editable)
        self.game_button = Button(
            "btn_resume.png", lambda: navigate(ScreenState.GAME)
        )
        self.start_button = Button(
            "btn_home.png", lambda: navigate(ScreenState.START)
        )
        if source_state == ScreenState.GAME:
            self.buttons = [self.game_button, self.start_button]
        else:
            self.buttons = [self.start_button]
        self.sprites.add(self.username_box, *self.buttons)

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        step = settings.BUTTON_HEIGHT + settings.BUTTON_GAP
        total = len(self.buttons) * step - settings.BUTTON_GAP
        y = center_y - total // 2 + settings.BUTTON_HEIGHT // 2
        self.username_box.rect.midbottom = (
            center_x,
            center_y - total // 2 - settings.USERNAME_GAP,
        )
        for button in self.buttons:
            button.rect.center = (center_x, y)
            y += step