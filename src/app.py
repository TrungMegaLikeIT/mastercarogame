import pygame

import settings
from states import PlayMode, ScreenState
from startScreen import StartScreen
from modeScreen import ModeScreen
from settingScreen import SettingScreen
from gameScreen import GameScreen
from flow import GameFlow


class App:
    """Owns the window, the main loop, the screens and the modal dialog."""

    def __init__(self, store=None, opponent=None):
        self.screen = self.create_screen()
        self.clock = pygame.time.Clock()
        self.flow = GameFlow(
            self.navigate, self.open_dialog, self.close_dialog, self.quit_app,
            store=store,
        )
        self.screens = {
            ScreenState.START: StartScreen(self.flow),
            ScreenState.MODE: ModeScreen(self.flow),
            ScreenState.SETTINGS: SettingScreen(self.flow),
            ScreenState.GAME: GameScreen(self.flow, opponent=opponent),
        }
        self.state = ScreenState.START
        self.dialog = None
        self.running = True
        self.flow.set_game(self.screens[ScreenState.GAME])

    def create_screen(self):
        if settings.FULLSCREEN:
            surface = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            surface = pygame.display.set_mode(
                (settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT),
                pygame.RESIZABLE,
            )
        pygame.display.set_caption(settings.WINDOW_TITLE)
        return surface

    def navigate(self, target):
        if self.state == ScreenState.GAME and target != ScreenState.GAME:
            self.screens[ScreenState.GAME].cancel_inference()
        if target == ScreenState.SETTINGS:
            self.screens[ScreenState.SETTINGS].configure(self.state)
        self.state = target

    def in_game(self):
        """True when the player is in (or configuring) a game in progress."""
        if self.state == ScreenState.GAME:
            return True
        if self.state == ScreenState.SETTINGS:
            return (
                self.screens[ScreenState.SETTINGS].source_state == ScreenState.GAME
            )
        return False

    def open_dialog(self, dialog):
        self.dialog = dialog

    def close_dialog(self):
        self.dialog = None

    def quit_app(self):
        self.running = False

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            if self.dialog is not None:
                self.close_dialog()
            elif self.in_game():
                self.flow.request_quit()
            else:
                self.quit_app()
        elif event.type == pygame.KEYDOWN:
            self.handle_key(event)
        elif self.dialog is not None:
            self.dialog.handle_event(event)
        else:
            self.screens[self.state].handle_event(event)

    def handle_key(self, event):
        if event.key == pygame.K_F11:
            settings.FULLSCREEN = not settings.FULLSCREEN
            self.screen = self.create_screen()
            return
        if self.dialog is not None:
            if event.key == pygame.K_ESCAPE:
                self.close_dialog()
            else:
                self.dialog.handle_event(event)
            return
        if event.key == pygame.K_ESCAPE:
            if self.in_game():
                self.flow.request_home()
            elif self.state == ScreenState.SETTINGS:
                self.navigate(ScreenState.START)
            elif self.state == ScreenState.MODE:
                self.flow.back_to_start()
            else:
                self.quit_app()
            return
        if event.key == pygame.K_s and event.mod & pygame.KMOD_CTRL:
            if self.in_game():
                if event.mod & pygame.KMOD_SHIFT:
                    self.flow.save_as()
                else:
                    self.flow.save()
            return
        self.screens[self.state].handle_event(event)

    def step(self):
        self.screens[self.state].layout(self.screen)
        for event in pygame.event.get():
            self.handle_event(event)
        current = self.screens[self.state]
        current.layout(self.screen)
        self.flow.tick()
        if self.dialog is not None:
            self.dialog.layout(self.screen)
        current.update()
        if self.dialog is not None:
            self.dialog.update()
        current.render(self.screen)
        if self.dialog is not None:
            self.dialog.render(self.screen)
        pygame.display.flip()
        if self.running and self.state == ScreenState.GAME and self.dialog is None:
            current.advance_inference()
        self.clock.tick(settings.FPS)

    def run(self):
        try:
            while self.running:
                self.step()
        finally:
            self.screens[ScreenState.GAME].close()
