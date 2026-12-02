import settings as settings
from screen import Screen
from Button import Button
from states import ScreenState


class StartScreen(Screen):
    def __init__(self, navigate):
        super().__init__()
        self.start_button = Button(
            "btn_start.png", lambda: navigate(ScreenState.GAME)
        )
        self.settings_button = Button(
            "btn_settings.png", lambda: navigate(ScreenState.SETTINGS)
        )
        self.buttons = [self.start_button, self.settings_button]
        self.sprites.add(*self.buttons)

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        step = settings.BUTTON_HEIGHT + settings.BUTTON_GAP
        y = center_y - step // 2
        for button in self.buttons:
            button.rect.center = (center_x, y)
            y += step