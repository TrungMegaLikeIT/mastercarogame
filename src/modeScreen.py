import settings
from screen import Screen
from Button import Button
from states import PlayMode, ScreenState


class ModeScreen(Screen):
    """Choose between playing the computer and two-player self-play."""

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.computer_button = Button(
            "Computer",
            lambda: flow.choose_rule(PlayMode.COMPUTER),
        )
        self.self_play_button = Button(
            "Tự chơi",
            lambda: flow.choose_rule(PlayMode.SELF_PLAY),
            color="blue",
            unicode=True,
        )
        self.back_button = Button("Back", flow.back_to_start, color="grey")
        self.buttons = [
            self.computer_button,
            self.self_play_button,
            self.back_button,
        ]
        self.sprites.add(*self.buttons)

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        step = settings.BUTTON_HEIGHT + settings.BUTTON_GAP
        total = len(self.buttons) * step - settings.BUTTON_GAP
        y = center_y - total // 2 + settings.BUTTON_HEIGHT // 2
        for button in self.buttons:
            button.rect.center = (center_x, y)
            y += step
