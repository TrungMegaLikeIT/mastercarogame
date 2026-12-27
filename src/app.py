import pygame

import settings
from states import PlayMode, ScreenState
from startScreen import StartScreen
from modeScreen import ModeScreen
from botScreen import BotScreen
from settingScreen import SettingScreen
from gameScreen import GameScreen
from evaluationScreen import EvaluationScreen
from storyScreen import StoryScreen
from storySceneScreen import StorySceneScreen
from storyGameScreen import StoryGameScreen
from flow import GameFlow


class App:
    """Owns the window, the main loop, the screens and the modal dialog."""

    def __init__(
        self, store=None, opponent=None, story_opponent=None,
        evaluator=None, evaluation_service=None,
    ):
        self.screen = self.create_screen()
        self.clock = pygame.time.Clock()
        self.state = ScreenState.START
        self.flow = GameFlow(
            self.navigate, self.open_dialog, self.close_dialog, self.quit_app,
            store=store,
            state_getter=lambda: self.state,
            evaluator=evaluator,
            evaluation_service=evaluation_service,
        )
        self.screens = {
            ScreenState.START: StartScreen(self.flow),
            ScreenState.MODE: ModeScreen(self.flow),
            ScreenState.BOTS: BotScreen(self.flow),
            ScreenState.SETTINGS: SettingScreen(self.flow),
            ScreenState.GAME: GameScreen(self.flow, opponent=opponent),
            ScreenState.STORY: StoryScreen(self.flow),
            ScreenState.STORY_SCENE: StorySceneScreen(self.flow),
            ScreenState.STORY_GAME: StoryGameScreen(
                self.flow, opponent=story_opponent
            ),
            ScreenState.EVALUATION: EvaluationScreen(self.flow),
        }
        self.dialog = None
        self.running = True
        self._fade_alpha = 0
        self.flow.set_game(self.screens[ScreenState.GAME])
        self.flow.set_story_game(self.screens[ScreenState.STORY_GAME])
        self.flow.set_story_scene(self.screens[ScreenState.STORY_SCENE])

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
        elif target == ScreenState.BOTS:
            self.screens[ScreenState.BOTS].refresh()
        elif target == ScreenState.STORY:
            self.screens[ScreenState.STORY].refresh()
        elif target == ScreenState.EVALUATION:
            if self.state != ScreenState.EVALUATION:
                view = self.flow.current_evaluation()
                if view is not None and view.get("snapshot") is not None:
                    self.screens[ScreenState.EVALUATION].show_snapshot(
                        view["snapshot"],
                        view.get("service") or self.flow.evaluation_service,
                    )
        if target != self.state:
            self._fade_alpha = 200
        self.state = target
        try:
            self.flow.state = target
        except Exception:
            pass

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
        self.flow.dialog_active = True

    def close_dialog(self):
        self.dialog = None
        self.flow.dialog_active = False

    def quit_app(self):
        self.running = False

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            if self.dialog is not None:
                self.close_dialog()
            elif self.in_game() or self.state == ScreenState.EVALUATION:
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
            if self.state == ScreenState.EVALUATION:
                self.screens[ScreenState.EVALUATION].close()
            elif self.in_game():
                self.flow.request_home()
            elif self.state in (ScreenState.STORY_GAME, ScreenState.STORY_SCENE):
                self.flow.open_story()
            elif self.state == ScreenState.STORY:
                self.flow.back_to_start()
            elif self.state == ScreenState.SETTINGS:
                self.navigate(ScreenState.START)
            elif self.state == ScreenState.BOTS:
                self.flow.choose_mode()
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
        if event.key == pygame.K_z and event.mod & pygame.KMOD_CTRL:
            if self.state == ScreenState.GAME:
                self.flow.undo()
            return
        if (
            event.key == pygame.K_e
            and not event.mod & (pygame.KMOD_CTRL | pygame.KMOD_ALT)
        ):
            if self.state == ScreenState.GAME:
                self.flow.request_evaluation()
            return
        self.screens[self.state].handle_event(event)

    def step(self):
        self.screens[self.state].layout(self.screen)
        for event in pygame.event.get():
            self.handle_event(event)
        current = self.screens[self.state]
        current.layout(self.screen)
        if self.state != ScreenState.EVALUATION:
            self.flow.tick()
        if self.dialog is not None:
            self.dialog.layout(self.screen)
        current.update()
        if self.dialog is not None:
            self.dialog.update()
        current.render(self.screen)
        if self.dialog is not None:
            self.dialog.render(self.screen)
        if self._fade_alpha > 0:
            w, h = self.screen.get_size()
            prog = self._fade_alpha / 200.0
            inv = 1.0 - prog
            overlay = pygame.Surface((w, h), pygame.SRCALPHA)
            overlay.fill((5, 7, 16, int(self._fade_alpha * 0.92)))

            # Dual opposing neon shutter beams (cyan descending, magenta ascending)
            scan_down = int(inv * h)
            scan_up = int(prog * h)
            pygame.draw.rect(overlay, (0, 240, 255, int(40 * prog)), (0, max(0, scan_down - 28), w, 28))
            pygame.draw.line(overlay, (0, 240, 255, int(230 * prog)), (0, scan_down), (w, scan_down), 3)
            pygame.draw.line(overlay, (255, 42, 133, int(220 * prog)), (0, scan_up), (w, scan_up), 3)

            # Horizontal cyber shutter bars & subtle glitch slices
            for y in range(0, h, 20):
                bar_a = int(38 * prog)
                pygame.draw.line(overlay, (0, 240, 255, bar_a), (0, y), (w, y), 1)

            # Expanding center cyber diamond pulse
            cx, cy = w // 2, h // 2
            rad = int(40 + inv * max(w, h) * 0.55)
            diamond = [(cx, cy - rad), (cx + rad, cy), (cx, cy + rad), (cx - rad, cy)]
            pygame.draw.polygon(overlay, (178, 82, 255, int(150 * prog)), diamond, width=2)

            self.screen.blit(overlay, (0, 0))
            self._fade_alpha = max(0, self._fade_alpha - 6)
        pygame.display.flip()
        if self.running and self.state == ScreenState.GAME and self.dialog is None:
            current.advance_inference()
        self.clock.tick(settings.FPS)

    def close(self):
        try:
            self.screens[ScreenState.GAME].close()
        finally:
            self.flow.close()

    def run(self):
        try:
            while self.running:
                self.step()
        finally:
            self.close()
