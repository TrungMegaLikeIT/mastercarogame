import settings
from screen import Screen
from Button import Button
from label import Label


class StartScreen(Screen):
    def __init__(self, title, description, choices):
        super().__init__()
        self.title = Label(title, font_size=settings.MENU_TITLE_SIZE)
        self.description = Label(description, font_size=settings.SMALL_FONT_SIZE)
        self.buttons = []
        for text, action, color in choices:
            button = Button(text, action, color=color)
            button.set_enabled(action is not None)
            self.buttons.append(button)
        self.sprites.add(self.title, self.description, *self.buttons)

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        step = settings.BUTTON_HEIGHT + settings.BUTTON_GAP
        total = len(self.buttons) * step - settings.BUTTON_GAP
        top = center_y - (total + settings.MENU_HEADER_HEIGHT) // 2
        self.title.rect.midtop = (center_x, top)
        self.description.rect.midtop = (
            center_x, self.title.rect.bottom + settings.SAVE_GAP
        )
        y = top + settings.MENU_HEADER_HEIGHT + settings.BUTTON_HEIGHT // 2
        for button in self.buttons:
            button.rect.center = (center_x, y)
            y += step
