import settings
from screen import Screen
from Button import Button


class StartScreen(Screen):
    def __init__(self, flow):
        super().__init__()
        self.new_game_button = Button("New Game", flow.choose_mode)
        self.story_button = Button("Story Mode", flow.open_story, color="red")
        self.continue_button = Button("Continue", flow.open_continue, color="blue")
        self.settings_button = Button("Settings", flow.open_settings, color="grey")
        self.buttons = [
            self.new_game_button,
            self.story_button,
            self.continue_button,
            self.settings_button,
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