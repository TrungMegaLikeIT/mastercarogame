import pygame

import settings
from states import PlayMode, ScreenState
from startScreen import StartScreen
from settingScreen import SettingScreen
from onlineScreen import OnlineScreen
from gameScreen import GameScreen
from flow import GameFlow


MENU_PARENT = {
    ScreenState.SINGLE_MODE: ScreenState.START,
    ScreenState.MULTI_MODE: ScreenState.START,
    ScreenState.HVS_AI: ScreenState.SINGLE_MODE,
    ScreenState.OFFLINE: ScreenState.MULTI_MODE,
    ScreenState.ONLINE: ScreenState.MULTI_MODE,
}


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
            ScreenState.START: StartScreen("Caro", "Choose how to play", [
                ("Single Mode", lambda: self.navigate(ScreenState.SINGLE_MODE), "green"),
                ("Multi Mode", lambda: self.navigate(ScreenState.MULTI_MODE), "blue"),
                ("Settings", self.flow.open_settings, "grey"),
            ]),
            ScreenState.SINGLE_MODE: StartScreen("Single Mode", "Choose a mode", [
                ("HvsAI", lambda: self.navigate(ScreenState.HVS_AI), "green"),
                ("Back", self.back_from_menu, "grey"),
            ]),
            ScreenState.MULTI_MODE: StartScreen("Multi Mode", "Play offline or P2P online", [
                ("Offline", lambda: self.navigate(ScreenState.OFFLINE), "blue"),
                ("Online", lambda: self.navigate(ScreenState.ONLINE), "green"),
                ("Back", self.back_from_menu, "grey"),
            ]),
            ScreenState.HVS_AI: self.mode_menu(
                PlayMode.HVS_AI, "HvsAI", "Play against the AI", "green"
            ),
            ScreenState.OFFLINE: self.mode_menu(
                PlayMode.OFFLINE, "Offline", "Two players on this device", "blue"
            ),
            ScreenState.ONLINE: OnlineScreen(self.flow),
            ScreenState.SETTINGS: SettingScreen(self.flow),
            ScreenState.GAME: GameScreen(self.flow, opponent=opponent),
        }
        self.state = ScreenState.START
        self.dialog = None
        self.running = True
        self.flow.set_game(self.screens[ScreenState.GAME])
        self.flow.set_online(self.screens[ScreenState.ONLINE])

    def mode_menu(self, mode, title, description, color):
        return StartScreen(title, description, [
            ("New Game", lambda: self.flow.new_game(mode), color),
            ("Continue", lambda: self.flow.open_continue(mode), "blue"),
            ("Back", self.back_from_menu, "grey"),
        ])

    def back_from_menu(self):
        if self.state == ScreenState.ONLINE:
            self.flow.cancel_online()
        self.navigate(MENU_PARENT.get(self.state, ScreenState.START))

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
        elif target == ScreenState.ONLINE:
            self.screens[ScreenState.ONLINE].configure()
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
                if self.flow.peer.draw_offer_remote:
                    self.flow.answer_draw(False)
                else:
                    self.close_dialog()
            elif self.in_game():
                self.flow.request_quit()
            else:
                self.flow.cancel_online()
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
                if self.flow.peer.draw_offer_remote:
                    self.flow.answer_draw(False)
                else:
                    self.close_dialog()
            else:
                self.dialog.handle_event(event)
            return
        if event.key == pygame.K_ESCAPE:
            if self.in_game():
                self.flow.request_home()
            elif self.state != ScreenState.START:
                self.back_from_menu()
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
        self.flow.tick()
        current = self.screens[self.state]
        current.layout(self.screen)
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
            self.close()

    def close(self):
        self.screens[ScreenState.GAME].close()
