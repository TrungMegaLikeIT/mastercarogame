from core import config
from core import settings
from core.screen import Screen
from ui.Button import Button
from ui.TextBox import TextBox
from core.states import ScreenState


class SettingScreen(Screen):
    """Settings screen; configured with the screen it was reached from.

    - reached from START: a single "Back to Start", username editable;
    - reached from GAME: also "Back to Game", username read-only.
    """

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.source_state = ScreenState.START
        self.username_box = TextBox(
            config.username(),
            caption="Username",
            max_length=settings.MAX_USERNAME_LENGTH,
            on_change=config.set_username,
        )
        self.game_button = Button("Return", flow.return_to_game, color="blue")
        self.start_button = Button("Home", self._leave, color="grey")
        self.buttons = [self.start_button]
        self.sprites.add(self.username_box, self.start_button)

    def _leave(self):
        self.flow.leave_settings(self.source_state)

    def configure(self, source_state):
        self.source_state = source_state
        from_game = source_state == ScreenState.GAME
        if from_game:
            self.sprites.add(self.game_button)
            self.buttons = [self.game_button, self.start_button]
        else:
            self.sprites.remove(self.game_button)
            self.buttons = [self.start_button]
        self.username_box.set_editable(not from_game)
        self._laid_out_size = None

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        step = settings.BUTTON_HEIGHT + settings.BUTTON_GAP
        total = len(self.buttons) * step - settings.BUTTON_GAP
        y = center_y - total // 2 + settings.BUTTON_HEIGHT // 2
        for button in self.buttons:
            button.rect.center = (center_x, y)
            y += step
        self.username_box.rect.midbottom = (
            center_x,
            center_y - total // 2 - settings.USERNAME_GAP,
        )
