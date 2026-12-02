"""Headless end-to-end check — run `python smoke_test.py` from the repo root.

Uses the SDL dummy driver, so it needs no display. Verifies screen transitions,
the settings button set, the username box rules and rendering with the caro pack.
"""
import os
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.init()
pygame.font.init()

import settings as settings
import config as config
from app import App
from states import ScreenState

INI = os.path.join(tempfile.gettempdir(), "caro_setting_smoke.ini")


def click(app, pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
    app.step()


def press(key, unicode_=""):
    return pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode_)


def main():
    # The username store writes to setting.ini; redirect it to a temp file so
    # the repo file stays untouched, and seed it with a known name.
    with open(INI, "w", encoding="utf-8") as handle:
        handle.write("[User]\nusername = Ken\n")
    config.use_file(INI)

    app = App()
    app.step()  # lay out the start screen
    assert app.state == ScreenState.START

    # --- Settings from the start menu: one button + editable username. ---
    click(app, app.screens[ScreenState.START].settings_button.rect.center)
    assert app.state == ScreenState.SETTINGS
    settings_screen = app.screens[ScreenState.SETTINGS]
    assert settings_screen.buttons == [settings_screen.start_button]
    app.step()  # lay out the freshly created settings screen
    box = settings_screen.username_box
    assert box.editable and box.text == "Ken"

    click(app, box.rect.center)
    assert box.focused

    # Typing updates the box and writes through to setting.ini.
    pygame.event.post(press(pygame.K_a, "a"))
    app.step()
    assert box.text == "Kena", box.text
    assert config.username() == "Kena"
    assert config.load_username() == "Kena"

    pygame.event.post(press(pygame.K_BACKSPACE))
    app.step()
    assert box.text == "Ken"

    # Enter closes editing; further typing is ignored.
    pygame.event.post(press(pygame.K_RETURN))
    app.step()
    assert not box.focused
    pygame.event.post(press(pygame.K_a, "a"))
    app.step()
    assert box.text == "Ken"

    # --- Enter the game and open settings from it: read-only username. ---
    click(app, settings_screen.start_button.rect.center)
    assert app.state == ScreenState.START
    click(app, app.screens[ScreenState.START].start_button.rect.center)
    assert app.state == ScreenState.GAME
    game_screen = app.screens[ScreenState.GAME]
    app.step()  # one frame to lay out the game screen

    click(app, game_screen.settings_button.rect.center)
    assert app.state == ScreenState.SETTINGS
    settings_screen = app.screens[ScreenState.SETTINGS]
    assert settings_screen.buttons == [
        settings_screen.game_button,
        settings_screen.start_button,
    ]
    app.step()  # lay out the freshly created settings screen
    box = settings_screen.username_box
    assert box.text == "Ken" and not box.editable

    click(app, box.rect.center)
    assert not box.focused
    pygame.event.post(press(pygame.K_a, "a"))
    app.step()
    assert box.text == "Ken"

    # "Back to Game" keeps the same game screen instance.
    click(app, settings_screen.game_button.rect.center)
    assert app.state == ScreenState.GAME
    assert app.screens[ScreenState.GAME] is game_screen

    # Board still renders from the tile textures at the configured size.
    expected = settings.BOARD_ROWS * settings.BOARD_CELL_SIZE
    assert game_screen.board.rect.size == (expected, expected)
    assert game_screen.board.rect.midtop == (
        settings.WINDOW_WIDTH // 2,
        settings.BOARD_MARGIN,
    )

    # Home returns to the start screen.
    click(app, game_screen.start_button.rect.center)
    assert app.state == ScreenState.START

    # --- F11 toggles fullscreen. ---
    assert settings.FULLSCREEN is False
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
    app.step()
    assert settings.FULLSCREEN is True
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
    app.step()
    assert settings.FULLSCREEN is False

    pygame.quit()
    os.remove(INI)
    print("smoke_test: all checks passed")


if __name__ == "__main__":
    main()