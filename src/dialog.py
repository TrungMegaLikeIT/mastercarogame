import pygame

import assets
import cyberUI
import settings
from screen import Screen
from Button import Button


class Dialog(Screen):
    """Modal overlay: dimmed screen, dark cyberpunk panel, title, widgets and buttons."""

    def __init__(self, title, actions=(), widgets=(), unicode=False, height=None,
                 width=None, button_width=None):
        super().__init__()
        self.title = title
        self.width = width or settings.DIALOG_WIDTH
        self.height = height or settings.DIALOG_HEIGHT
        self.button_width = button_width or settings.SMALL_BUTTON_WIDTH
        self.panel = self._build_panel(self.width, self.height)
        self.buttons = []
        for text, callback in actions:
            self.buttons.append(
                Button(
                    text,
                    callback,
                    width=self.button_width,
                    height=settings.SMALL_BUTTON_HEIGHT,
                    font_size=settings.SMALL_FONT_SIZE,
                    unicode=unicode,
                )
            )
        self.widgets = list(widgets)
        self.sprites.add(*self.widgets)
        self.sprites.add(*self.buttons)
        self.title_font = assets.font(settings.FONT_SIZE, unicode=True)

    @staticmethod
    def _build_panel(width, height):
        panel = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(panel, (13, 16, 28, 245), (0, 0, width, height), border_radius=14)
        pygame.draw.rect(panel, settings.NEON_CYAN, (0, 0, width, height), width=2, border_radius=14)
        pygame.draw.line(panel, settings.NEON_MAGENTA, (24, 2), (width - 24, 2), 2)
        pygame.draw.line(panel, (0, 240, 255, 80), (24, 84), (width - 24, 84), 1)
        return panel

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        center_y = surface.get_height() // 2
        panel_top = center_y - self.height // 2
        panel_bottom = center_y + self.height // 2
        step_x = self.button_width + settings.BUTTON_GAP
        step_y = settings.SMALL_BUTTON_HEIGHT + settings.BUTTON_GAP
        columns = max(1, (self.width - 2 * settings.BUTTON_GAP) // step_x)
        rows = max(1, (len(self.buttons) + columns - 1) // columns)
        buttons_top = panel_bottom - settings.BUTTON_GAP - (
            rows * step_y - settings.BUTTON_GAP
        )
        for index, button in enumerate(self.buttons):
            row, column = divmod(index, columns)
            count = min(columns, len(self.buttons) - row * columns)
            row_width = count * step_x - settings.BUTTON_GAP
            x = center_x - row_width // 2 + column * step_x
            y = buttons_top + row * step_y
            button.rect.topleft = (x, y)
        content = pygame.Rect(
            center_x - self.width // 2 + settings.DIALOG_PADDING,
            panel_top + settings.DIALOG_TITLE_HEIGHT,
            self.width - 2 * settings.DIALOG_PADDING,
            max(
                0,
                buttons_top
                - panel_top
                - settings.DIALOG_TITLE_HEIGHT
                - settings.DIALOG_PADDING,
            ),
        )
        for widget in self.widgets:
            arrange = getattr(widget, "arrange_content", None)
            if arrange is not None:
                arrange(content)

    def render(self, surface):
        center = (surface.get_width() // 2, surface.get_height() // 2)
        scrim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        scrim.fill((4, 6, 14, 180))
        surface.blit(scrim, (0, 0))
        panel_rect = self.panel.get_rect(center=center)
        surface.blit(self.panel, panel_rect)
        cyberUI.frame(surface, panel_rect, settings.NEON_CYAN,
                      pygame.time.get_ticks() * 0.001, cut=22)
        title = self.title_font.render(self.title, True, settings.DIALOG_TITLE_COLOR)
        surface.blit(title, title.get_rect(center=(center[0], panel_rect.top + 46)))
        self.sprites.draw(surface)
