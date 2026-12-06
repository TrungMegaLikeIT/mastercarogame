"""Headless end-to-end check — run `python src/smoke_test.py` from the repo root."""
import json
import os
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.init()
pygame.font.init()

from core import config
from core import settings
from app import App
from game.board import Board
from ui.fileListView import FileListView
from storage.saveStore import SaveStore, sanitize
from ui.TextBox import TextBox
from core.states import ScreenState


def click(app, pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
    app.step()


def cell_pos(board, row, col):
    size = board.cell_size
    return (
        board.rect.left + col * size + size // 2,
        board.rect.top + row * size + size // 2,
    )


def press(key, unicode="", mod=0):
    pygame.event.post(
        pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode, mod=mod)
    )


def main():
    directory = tempfile.mkdtemp(prefix="caro_smoke_")
    ini = os.path.join(directory, "setting.ini")
    with open(ini, "w", encoding="utf-8") as handle:
        handle.write("[User]\nusername = Ken\n")
    config.use_file(ini)
    assert config.username() == "Ken"

    save_dir = os.path.join(directory, "saves")
    store = SaveStore(save_dir)
    app = App(store=store)
    app.step()
    assert app.state == ScreenState.START
    start = app.screens[ScreenState.START]
    assert [button.text for button in start.buttons] == [
        "New Game",
        "Continue",
        "Settings",
    ]
    assert start.new_game_button.rect.size == (
        settings.BUTTON_WIDTH,
        settings.BUTTON_HEIGHT,
    )

    # Settings from the start screen: one button, editable username box.
    click(app, start.settings_button.rect.center)
    assert app.state == ScreenState.SETTINGS
    screen_settings = app.screens[ScreenState.SETTINGS]
    assert screen_settings.buttons == [screen_settings.start_button]
    app.step()
    assert screen_settings.username_box.editable
    assert screen_settings.username_box.text == "Ken"

    click(app, screen_settings.username_box.rect.center)
    assert screen_settings.username_box.focused
    press(pygame.K_a, "a")
    app.step()
    assert screen_settings.username_box.text == "Kena"
    assert config.username() == "Kena"
    press(pygame.K_BACKSPACE)
    app.step()
    assert screen_settings.username_box.text == "Ken"
    press(pygame.K_RETURN)
    app.step()
    assert not screen_settings.username_box.focused

    click(app, screen_settings.start_button.rect.center)
    assert app.state == ScreenState.START

    # New Game -> game screen.
    click(app, start.new_game_button.rect.center)
    assert app.state == ScreenState.GAME
    game = app.screens[ScreenState.GAME]
    app.step()
    assert game.board.rect.size == (
        settings.BOARD_COLS * settings.BOARD_CELL_SIZE,
        settings.BOARD_ROWS * settings.BOARD_CELL_SIZE,
    )
    assert game.board.rect.midtop == (
        settings.WINDOW_WIDTH // 2,
        settings.BOARD_MARGIN,
    )

    # Settings from the game: same instance, two buttons, read-only box.
    click(app, game.settings_button.rect.center)
    assert app.state == ScreenState.SETTINGS
    assert app.screens[ScreenState.SETTINGS] is screen_settings
    assert screen_settings.buttons == [
        screen_settings.game_button,
        screen_settings.start_button,
    ]
    app.step()
    assert not screen_settings.username_box.editable

    click(app, screen_settings.game_button.rect.center)
    assert app.state == ScreenState.GAME
    assert app.screens[ScreenState.GAME] is game

    # Gameplay: turns alternate, occupied cells refuse moves, label follows.
    assert game.board.status == Board.STATUS_PLAYING
    assert game.status_label.text == "Turn: X"
    click(app, cell_pos(game.board, 7, 7))
    assert game.board.grid[7][7] == Board.PLAYER_X
    assert game.board.current_player == Board.PLAYER_O
    assert game.status_label.text == "Turn: O"
    click(app, cell_pos(game.board, 7, 7))
    assert game.board.grid[7][7] == Board.PLAYER_X
    assert game.board.current_player == Board.PLAYER_O
    assert len(game.board.moves) == 1
    click(app, cell_pos(game.board, 7, 8))
    assert game.board.grid[7][8] == Board.PLAYER_O
    assert game.status_label.text == "Turn: X"

    # Five in a row wins and locks the board.
    app.flow.new_game()
    app.step()
    assert game.status_label.text == "Turn: X"
    for col in range(settings.WIN_LENGTH):
        assert game.board.place(0, col) is True
        if col < settings.WIN_LENGTH - 1:
            assert game.board.place(1, col) is True
    assert game.board.status == Board.STATUS_X_WINS
    assert game.status_label.text == "X wins!"
    assert len(game.board.win_cells) >= settings.WIN_LENGTH
    locked = [row[:] for row in game.board.grid]
    click(app, cell_pos(game.board, 10, 10))
    assert game.board.grid == locked

    # A full board without five in a row is a draw.
    app.flow.new_game()
    board = game.board
    for row in range(board.rows):
        for col in range(board.cols):
            board.grid[row][col] = (
                Board.PLAYER_X if (2 * row + col) % 4 < 2 else Board.PLAYER_O
            )
    board.grid[14][13] = Board.EMPTY
    board.grid[14][14] = Board.EMPTY
    board.current_player = Board.PLAYER_X
    assert board.place(14, 13) is True
    assert board.status == Board.STATUS_PLAYING
    assert board.place(14, 14) is True
    assert board.status == Board.STATUS_DRAW
    assert game.status_label.text == "Draw"

    # New Game clears everything again.
    app.flow.new_game()
    app.step()
    assert game.board.status == Board.STATUS_PLAYING
    assert game.board.moves == []
    assert game.status_label.text == "Turn: X"

    # A new game gets a .tmp file as soon as the first stone is placed.
    session = app.flow.session
    tmp_path = os.path.join(save_dir, "session.tmp")
    assert not session.has_content()
    assert not os.path.exists(tmp_path)
    click(app, cell_pos(game.board, 7, 7))
    assert session.has_content()
    assert os.path.isfile(tmp_path)
    assert session.is_tmp()

    # Save As writes a .data file, drops the .tmp and stays linked.
    assert session.save_as("game one") == "game one"
    data_path = os.path.join(save_dir, "game one.data")
    assert os.path.isfile(data_path)
    assert not os.path.exists(tmp_path)
    assert session.file_name == "game one"
    assert not session.is_tmp()
    assert not session.dirty()
    with open(data_path, encoding="utf-8") as handle:
        saved = json.load(handle)
    assert saved["rows"] == settings.BOARD_ROWS
    assert len(saved["moves"]) == 1

    # Moves make the session dirty; autosave writes and clears it.
    click(app, cell_pos(game.board, 7, 8))
    assert session.dirty()
    assert session.tick() is False
    session.last_autosave -= settings.AUTOSAVE_MS / 1000.0 + 1
    assert session.tick() is True
    assert not session.dirty()

    # Empty Save As names fall back to untitled / untitled_1.
    assert session.save_as("") == "untitled"
    assert session.save_as("") == "untitled_1"

    # Rename and delete through the store.
    assert store.rename("untitled", "renamed") == "renamed"
    assert store.exists("renamed") and not store.exists("untitled")
    store.delete("renamed")
    assert not store.exists("renamed")

    def dialog_button(text):
        for button in app.dialog.buttons:
            if button.text == text:
                return button
        raise AssertionError("dialog button not found: %r" % text)

    # Continue opens the file list and loads the chosen save.
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button("Yes").rect.center)
    assert app.state == ScreenState.START
    click(app, start.continue_button.rect.center)
    assert app.dialog.title == "Continue"
    view = app.dialog.widgets[0]
    assert isinstance(view, FileListView)
    assert [save["name"] for save in view.saves] == ["untitled_1", "game one"]
    click(app, (view.rect.centerx, view.rect.y + settings.FILE_ROW_HEIGHT // 2))
    assert app.dialog is None
    assert app.state == ScreenState.GAME
    assert app.flow.session.file_name == "untitled_1"
    assert len(game.board.moves) == 2
    assert game.status_label.text == "Turn: X"

    # --- M4: rename/delete, scrolling and the leave guard ----------------
    # A clean save leaves without the Save/Save As question.
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button("Yes").rect.center)
    assert app.dialog is None
    assert app.state == ScreenState.START

    # Rename the first save through the list.
    click(app, start.continue_button.rect.center)
    view = app.dialog.widgets[0]
    rename = view._rename_rect(0)
    click(app, (view.rect.x + rename.centerx, view.rect.y + rename.centery))
    assert app.dialog.title == "Rename"
    box = app.dialog.widgets[0]
    assert box.text == "untitled_1"
    box.set_text(" đổi tên ")
    click(app, dialog_button("OK").rect.center)
    assert app.dialog.title == "Continue"
    assert store.exists("đổi tên")
    assert not store.exists("untitled_1")

    # Delete the renamed save after confirming.
    view = app.dialog.widgets[0]
    delete = view._delete_rect(0)
    click(app, (view.rect.x + delete.centerx, view.rect.y + delete.centery))
    assert app.dialog.title == "Delete this save?"
    click(app, dialog_button("Yes").rect.center)
    assert not store.exists("đổi tên")
    assert app.dialog.title == "Continue"
    app.close_dialog()

    # The list scrolls with the wheel and drags its scrollbar.
    state = game.board.to_state()
    for index in range(12):
        store.save("bulk %02d" % index, state)
    click(app, start.continue_button.rect.center)
    view = app.dialog.widgets[0]
    assert len(view.saves) == 13
    assert view.scroll == 0
    view.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-1))
    assert view.scroll > 0
    view.scroll = 0
    view._redraw()
    thumb = view._thumb_rect()
    assert thumb is not None
    grab = (view.rect.x + thumb.centerx, view.rect.y + thumb.centery)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=grab))
    app.step()
    assert view._dragging
    pygame.event.post(
        pygame.event.Event(
            pygame.MOUSEMOTION,
            pos=(grab[0], grab[1] + 80),
            rel=(0, 80),
            buttons=(1, 0, 0),
        )
    )
    app.step()
    assert view.scroll > 0
    pygame.event.post(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(grab[0], grab[1] + 80))
    )
    app.step()
    assert not view._dragging
    app.close_dialog()

    # Empty board: asks to quit but offers no save dialog.
    click(app, start.new_game_button.rect.center)
    assert app.state == ScreenState.GAME
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button("Yes").rect.center)
    assert app.state == ScreenState.START
    assert app.dialog is None

    # No keeps the player in the game.
    click(app, start.new_game_button.rect.center)
    click(app, cell_pos(game.board, 5, 5))
    assert app.flow.session.is_tmp()
    click(app, game.home_button.rect.center)
    click(app, dialog_button("No").rect.center)
    assert app.state == ScreenState.GAME
    assert app.dialog is None

    # Discard leaves without writing a file.
    click(app, game.home_button.rect.center)
    click(app, dialog_button("Yes").rect.center)
    assert app.dialog.title == "Save before leaving?"
    click(app, dialog_button("Discard").rect.center)
    assert app.state == ScreenState.START
    assert app.dialog is None

    # Save on a .tmp session asks for a name, then leaves.
    click(app, start.new_game_button.rect.center)
    click(app, cell_pos(game.board, 6, 6))
    click(app, game.home_button.rect.center)
    click(app, dialog_button("Yes").rect.center)
    click(app, dialog_button("Save").rect.center)
    assert app.dialog.title == "Save As"
    app.dialog.widgets[0].set_text("quit save")
    click(app, dialog_button("OK").rect.center)
    assert app.state == ScreenState.START
    assert store.exists("quit save")
    assert not os.path.exists(tmp_path)

    # A duplicate name is an error, and cancelling keeps playing.
    click(app, start.new_game_button.rect.center)
    click(app, cell_pos(game.board, 4, 4))
    click(app, game.home_button.rect.center)
    click(app, dialog_button("Yes").rect.center)
    click(app, dialog_button("Save As").rect.center)
    app.dialog.widgets[0].set_text("game one")
    click(app, dialog_button("OK").rect.center)
    assert app.dialog.title == "Name already exists"
    click(app, dialog_button("OK").rect.center)
    assert app.dialog.title == "Save As"
    app.close_dialog()
    assert app.state == ScreenState.GAME

    # QUIT closes an open dialog and stays in the game.
    click(app, game.home_button.rect.center)
    assert app.dialog is not None
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    app.step()
    assert app.dialog is None
    assert app.state == ScreenState.GAME
    assert app.running
    app.flow.new_game()
    app.step()

    # Save / Save As buttons sit in the top-left corner of the game screen.
    assert game.save_button.rect.topleft == (
        settings.BUTTON_MARGIN,
        settings.BUTTON_MARGIN,
    )
    assert game.save_as_button.rect.topleft == (
        game.save_button.rect.right + settings.SAVE_GAP,
        settings.BUTTON_MARGIN,
    )

    # Ctrl+S on a nameless session opens Save As; the file then links.
    click(app, cell_pos(game.board, 8, 8))
    press(pygame.K_s, mod=pygame.KMOD_CTRL)
    app.step()
    assert app.dialog.title == "Save As"
    app.dialog.widgets[0].set_text("hotkey save")
    click(app, dialog_button("OK").rect.center)
    assert app.dialog is None
    assert app.state == ScreenState.GAME
    assert store.exists("hotkey save")
    assert app.flow.session.file_name == "hotkey save"

    # Ctrl+S saves the linked file; the button does the same.
    click(app, cell_pos(game.board, 8, 9))
    assert app.flow.session.dirty()
    press(pygame.K_s, mod=pygame.KMOD_CTRL)
    app.step()
    assert not app.flow.session.dirty()
    click(app, cell_pos(game.board, 8, 10))
    click(app, game.save_button.rect.center)
    assert app.dialog is None
    assert not app.flow.session.dirty()

    # Ctrl+Shift+S opens Save As without leaving the game.
    press(pygame.K_s, mod=pygame.KMOD_CTRL | pygame.KMOD_SHIFT)
    app.step()
    assert app.dialog.title == "Save As"
    app.close_dialog()
    assert app.state == ScreenState.GAME

    # Autosave writes into the linked file once the interval elapses.
    click(app, cell_pos(game.board, 9, 9))
    assert app.flow.session.dirty()
    app.flow.session.last_autosave -= settings.AUTOSAVE_MS / 1000.0 + 1
    app.step()
    assert not app.flow.session.dirty()

    # Esc never quits: it only closes a dialog or leaves fullscreen.
    if settings.FULLSCREEN:
        press(pygame.K_F11)
        app.step()
    assert not settings.FULLSCREEN
    press(pygame.K_ESCAPE)
    app.step()
    assert app.dialog is None
    assert app.state == ScreenState.GAME

    # With a dialog open, Esc closes it and stays in the game.
    app.flow.request_home()
    assert app.dialog.title == "Do you want to quit?"
    press(pygame.K_ESCAPE)
    app.step()
    assert app.dialog is None
    assert app.state == ScreenState.GAME

    # In fullscreen, Esc returns to windowed mode without changing the scene.
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN
    press(pygame.K_ESCAPE)
    app.step()
    assert not settings.FULLSCREEN
    assert app.state == ScreenState.GAME

    app.flow.new_game()
    app.step()

    # --- Text editing shortcuts ------------------------------------------
    def key_event(key, mod=0, text=""):
        return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode=text)

    def type_text(box, value):
        for character in value:
            box.handle_event(key_event(0, 0, character))

    assert sanitize("a  b") == "a  b"

    box = TextBox("hello world", max_length=40)
    box.activate()
    assert (box.caret, box.anchor) == (11, 11)

    # Home / End / Ctrl+Left move the caret.
    box.handle_event(key_event(pygame.K_HOME))
    assert box.caret == 0
    box.handle_event(key_event(pygame.K_END))
    assert box.caret == 11
    box.handle_event(key_event(pygame.K_LEFT, pygame.KMOD_CTRL))
    assert box.caret == 6
    box.handle_event(key_event(pygame.K_LEFT, pygame.KMOD_CTRL))
    assert box.caret == 0

    # Shift extends the selection and typing replaces it.
    box.handle_event(key_event(pygame.K_END, pygame.KMOD_SHIFT))
    assert (box.caret, box.anchor) == (11, 0)
    box.handle_event(key_event(0, 0, "hi"))
    assert box.text == "hi"

    # Undo / redo, including Ctrl+Shift+Z.
    box.handle_event(key_event(pygame.K_z, pygame.KMOD_CTRL))
    assert box.text == "hello world"
    box.handle_event(key_event(pygame.K_z, pygame.KMOD_CTRL | pygame.KMOD_SHIFT))
    assert box.text == "hi"
    box.handle_event(key_event(pygame.K_z, pygame.KMOD_CTRL))
    assert box.text == "hello world"
    box.handle_event(key_event(pygame.K_y, pygame.KMOD_CTRL))
    assert box.text == "hi"

    # Select all, cut, paste and Ctrl+Backspace.
    box.handle_event(key_event(pygame.K_a, pygame.KMOD_CTRL))
    box.handle_event(key_event(pygame.K_x, pygame.KMOD_CTRL))
    assert box.text == ""
    box.handle_event(key_event(pygame.K_v, pygame.KMOD_CTRL))
    assert box.text == "hi"
    box.handle_event(key_event(pygame.K_BACKSPACE, pygame.KMOD_CTRL))
    assert box.text == ""

    # Tab inserts four spaces; the length is capped.
    box.handle_event(key_event(pygame.K_TAB))
    assert box.text == " " * settings.TAB_SPACES
    box.set_text("abc")
    box.handle_event(key_event(pygame.K_TAB))
    assert box.text == "abc" + " " * settings.TAB_SPACES
    limited = TextBox("", max_length=5)
    limited.activate()
    type_text(limited, "abcdef")
    assert limited.text == "abcde"

    # Delete removes forwards; holding Backspace repeats until KEYUP.
    box.set_text("abc")
    box.caret = box.anchor = 0
    box.handle_event(key_event(pygame.K_DELETE))
    assert box.text == "bc"
    box.set_text("abcdef")
    box.handle_event(key_event(pygame.K_BACKSPACE))
    assert box.text == "abcde"
    box.update(now=box._repeat_at + settings.REPEAT_INTERVAL_MS)
    assert box.text == "abcd"
    box.update(now=box._repeat_at + settings.REPEAT_INTERVAL_MS)
    assert box.text == "abc"
    box.handle_event(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_BACKSPACE, mod=0)
    )
    box.update(now=box._repeat_at + settings.REPEAT_INTERVAL_MS * 10)
    assert box.text == "abc"

    # Double click selects a word; dragging and Shift+click select ranges.
    box.set_text("one two three")
    box.rect.topleft = (0, 0)
    word_x = (
        settings.TEXTBOX_INSET
        + box.font.size("one ")[0]
        + box.font.size("tw")[0] // 2
    )
    box.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=(word_x, 40), clicks=2, mod=0
        )
    )
    span = box._selection()
    assert span is not None and box.text[span[0]:span[1]] == "two"

    box.set_text("abcdef")
    left_x = settings.TEXTBOX_INSET + 2
    right_x = settings.TEXTBOX_INSET + box.font.size("abcd")[0]
    box.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=(left_x, 40), clicks=1, mod=0
        )
    )
    box.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(right_x, 40), rel=(10, 0), buttons=(1, 0, 0)
        )
    )
    box.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(right_x, 40))
    )
    span = box._selection()
    assert span == (0, 4)

    box.caret = box.anchor = 0
    box.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            button=1,
            pos=(right_x, 40),
            clicks=1,
            mod=pygame.KMOD_SHIFT,
        )
    )
    assert (box.caret, box.anchor) == (4, 0)

    # on_change still fires, and Enter still defocuses.
    changes = []
    changed = TextBox("", on_change=changes.append)
    changed.activate()
    type_text(changed, "a")
    assert changes == ["a"]
    changed.handle_event(key_event(pygame.K_RETURN))
    assert not changed.focused

    # F11 toggles fullscreen.
    assert settings.FULLSCREEN is False
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN is True
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN is False

    pygame.quit()
    print("smoke_test: all checks passed")


if __name__ == "__main__":
    main()
