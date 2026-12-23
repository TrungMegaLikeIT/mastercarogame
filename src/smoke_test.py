"""Headless end-to-end check — run `python src/smoke_test.py` from the repo root."""
import json
import os
import tempfile
from pathlib import Path
from time import monotonic

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.init()
pygame.font.init()

import config
import settings
from app import App
from board import Board
from fileListView import FileListView
from gameRule import DEFAULT_RULE, RULES, VietnamRule
from ruleChooser import RuleChooser
from saveStore import SaveStore
from states import PlayMode, ScreenState


class FakeOpponent:
    """Deterministic opponent for the headless smoke test."""

    def __init__(self):
        self.calls = 0
        self.players = []

    def choose_move(self, board):
        self.calls += 1
        self.players.append(board.current_player)
        for row in range(board.rows - 1, -1, -1):
            for col in range(board.cols - 1, -1, -1):
                if board.grid[row][col] == Board.EMPTY:
                    return (row, col)
        return None


def click(app, pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
    app.step()


def wait_for_opponent(app, board):
    deadline = monotonic() + 15
    while board.current_player == Board.PLAYER_O and not board.is_over:
        assert monotonic() < deadline, "Timed out waiting for the AI move"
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


def dialog_button(app, text):
    for button in app.dialog.buttons:
        if button.text == text:
            return button
    raise AssertionError("dialog button not found: %r" % text)


def choose_rule(app, index):
    """Bấm vào luật thứ `index` trong hộp thoại chọn luật."""
    chooser = app.dialog.widgets[0]
    assert isinstance(chooser, RuleChooser)
    option = chooser._option_rect(index)
    click(app, (chooser.rect.x + option.centerx, chooser.rect.y + option.centery))


def start_new_game(app, index=0, mode=PlayMode.SELF_PLAY):
    """New Game -> chọn chế độ -> chọn luật thứ `index` -> game screen."""
    if app.state != ScreenState.MODE:
        if app.state == ScreenState.START:
            start = app.screens[ScreenState.START]
            click(app, start.new_game_button.rect.center)
        else:
            app.flow.choose_mode()
            app.step()
    assert app.state == ScreenState.MODE
    mode_screen = app.screens[ScreenState.MODE]
    if mode == PlayMode.COMPUTER:
        click(app, mode_screen.computer_button.rect.center)
        assert app.state == ScreenState.BOTS
        bot_screen = app.screens[ScreenState.BOTS]
        card = bot_screen.cards._card_rect(index)
        click(app, (bot_screen.cards.rect.x + card.centerx, bot_screen.cards.rect.y + card.centery))
        assert app.state == ScreenState.GAME
        return
    click(app, mode_screen.self_play_button.rect.center)
    assert app.dialog is not None
    assert app.dialog.title == "Choose a rule"
    choose_rule(app, index)
    assert app.dialog is None
    assert app.state == ScreenState.GAME


def play(board, cells):
    """Đặt quân theo đúng thứ tự lượt đi (X, O, X, O...)."""
    for row, col in cells:
        assert board.place(row, col) is True


def main():
    directory = tempfile.mkdtemp(prefix="caro_smoke_")
    ini = os.path.join(directory, "setting.ini")
    with open(ini, "w", encoding="utf-8") as handle:
        handle.write("[User]\nusername = Ken\n")
    config.use_file(ini)
    assert config.username() == "Ken"

    save_dir = os.path.join(directory, "saves")
    store = SaveStore(save_dir)
    fake = FakeOpponent()
    app = App(store=store, opponent=fake)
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

    # New Game -> màn hình chọn chế độ -> chọn luật -> game screen.
    click(app, start.new_game_button.rect.center)
    assert app.state == ScreenState.MODE
    mode_screen = app.screens[ScreenState.MODE]
    assert [button.text for button in mode_screen.buttons] == [
        "Vs AI",
        "Local PvP",
        "Back",
    ]
    # Esc ở màn hình chế độ quay lại màn hình start.
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.START
    # Chọn chế độ -> hộp thoại chọn luật -> Cancel/Esc ở lại màn hình chế độ.
    click(app, start.new_game_button.rect.center)
    click(app, mode_screen.self_play_button.rect.center)
    assert app.state == ScreenState.MODE
    assert app.dialog.title == "Choose a rule"
    chooser = app.dialog.widgets[0]
    assert isinstance(chooser, RuleChooser)
    assert [rule.label for rule in chooser.rules] == ["Normal", "Vietnamese"]
    assert chooser.rules == list(RULES)
    press(pygame.K_ESCAPE)
    app.step()
    assert app.dialog is None
    assert app.state == ScreenState.MODE
    click(app, mode_screen.self_play_button.rect.center)
    assert app.dialog.title == "Choose a rule"
    click(app, dialog_button(app, "Cancel").rect.center)
    assert app.dialog is None
    assert app.state == ScreenState.MODE
    # Back quay lại start; chọn chế độ và chọn luật thông thường thì vào game.
    click(app, mode_screen.back_button.rect.center)
    assert app.state == ScreenState.START
    start_new_game(app, 0)
    game = app.screens[ScreenState.GAME]
    assert app.flow.session.mode == PlayMode.SELF_PLAY
    assert fake.calls == 0
    assert game.board.rule.key == "normal"
    assert game.rule_label.text == DEFAULT_RULE.board_label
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

    # Undo in local PVP removes one stone, restores the turn and clears highlights.
    press(pygame.K_z, mod=pygame.KMOD_CTRL)
    app.step()
    assert game.board.moves == [(7, 7, Board.PLAYER_X)]
    assert game.board.grid[7][8] == Board.EMPTY
    assert game.board.current_player == Board.PLAYER_O
    assert game.board.last_move == (7, 7)
    assert game.status_label.text == "Turn: O"
    click(app, game.undo_button.rect.center)
    assert game.board.moves == []
    assert game.board.grid[7][7] == Board.EMPTY
    assert game.board.current_player == Board.PLAYER_X
    assert game.board.last_move is None
    assert game.status_label.text == "Turn: X"
    assert not game.undo_button.enabled
    click(app, game.undo_button.rect.center)
    assert game.board.moves == []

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

    # Undo after a win clears the winning line and unlocks the board.
    assert game.undo_button.enabled
    click(app, game.undo_button.rect.center)
    assert game.board.status == Board.STATUS_PLAYING
    assert game.board.win_cells == []
    assert game.board.current_player == Board.PLAYER_X
    assert game.board.grid[0][settings.WIN_LENGTH - 1] == Board.EMPTY
    assert game.board.last_move == (1, settings.WIN_LENGTH - 2)
    assert game.status_label.text == "Turn: X"
    click(app, cell_pos(game.board, 0, settings.WIN_LENGTH - 1))
    assert game.board.status == Board.STATUS_X_WINS
    assert game.status_label.text == "X wins!"

    # --- Luật chơi ------------------------------------------------------
    # Luật Việt Nam: đúng 5 quân chỉ không thắng khi CẢ HAI đầu đều bị chặn.
    vietnam = Board()
    vietnam.set_rule(VietnamRule())
    assert vietnam.rule.key == "vietnam"
    # Hai đầu bị chặn bởi quân địch -> không thắng.
    play(vietnam, [
        (7, 3), (7, 2), (7, 4), (7, 8), (7, 5),
        (13, 13), (7, 6), (13, 12), (7, 7),
    ])
    assert vietnam.status == Board.STATUS_PLAYING
    assert vietnam.win_cells == []
    # Chặn một đầu -> vẫn thắng.
    one_end = Board()
    one_end.set_rule(VietnamRule())
    play(one_end, [
        (7, 3), (7, 2), (7, 4), (13, 13), (7, 5),
        (13, 12), (7, 6), (13, 11), (7, 7),
    ])
    assert one_end.status == Board.STATUS_X_WINS
    assert len(one_end.win_cells) == settings.WIN_LENGTH
    # Cả hai đầu đều mở -> thắng.
    both_open = Board()
    both_open.set_rule(VietnamRule())
    play(both_open, [
        (7, 3), (13, 13), (7, 4), (13, 12), (7, 5),
        (13, 11), (7, 6), (13, 10), (7, 7),
    ])
    assert both_open.status == Board.STATUS_X_WINS
    assert len(both_open.win_cells) == settings.WIN_LENGTH
    # Rìa bàn chặn một đầu, đầu kia mở -> vẫn thắng.
    edge = Board()
    edge.set_rule(VietnamRule())
    play(edge, [
        (0, 0), (13, 13), (0, 1), (13, 12), (0, 2),
        (13, 11), (0, 3), (13, 10), (0, 4),
    ])
    assert edge.status == Board.STATUS_X_WINS
    # Rìa bàn chặn một đầu, quân địch chặn đầu kia -> không thắng.
    edge_blocked = Board()
    edge_blocked.set_rule(VietnamRule())
    play(edge_blocked, [
        (0, 0), (0, 5), (0, 1), (13, 12), (0, 2),
        (13, 11), (0, 3), (13, 10), (0, 4),
    ])
    assert edge_blocked.status == Board.STATUS_PLAYING
    assert edge_blocked.win_cells == []
    # Sáu quân liền nhau luôn thắng. Vị trí này không tạo được bằng lượt chơi
    # hợp lệ (5 quân đã thắng trước đó), nên dựng trực tiếp từ state.
    six = Board()
    six.set_rule(VietnamRule())
    six.load_state({
        "rule": "vietnam",
        "moves": [[7, col, Board.PLAYER_X] for col in range(2, 8)],
        "current_player": Board.PLAYER_O,
        "status": Board.STATUS_X_WINS,
    })
    assert six.rule.key == "vietnam"
    assert len(six.win_cells) == 6
    # Cùng vị trí đó nhưng luật thông thường thì thắng ngay.
    normal = Board()
    normal.set_rule(DEFAULT_RULE)
    play(normal, [
        (7, 3), (7, 2), (7, 4), (7, 8), (7, 5),
        (13, 13), (7, 6), (13, 12), (7, 7),
    ])
    assert normal.status == Board.STATUS_X_WINS

    # Ván đã lưu giữ luật chơi, và danh sách Continue hiện luật đó.
    start_new_game(app, 1)
    assert game.board.rule.key == "vietnam"
    assert game.rule_label.text == VietnamRule().board_label
    click(app, cell_pos(game.board, 7, 7))
    app.flow.session.save_as("viet")
    with open(os.path.join(save_dir, "viet.data"), encoding="utf-8") as handle:
        saved_viet = json.load(handle)
    assert saved_viet["rule"] == "vietnam"
    listed = [item for item in store.list_saves() if item["name"] == "viet"]
    assert len(listed) == 1
    assert listed[0]["rule"] == "vietnam"
    view = FileListView(listed, lambda name: None, lambda name: None, lambda name: None)
    assert view._rule_label(listed[0]) == VietnamRule().list_label

    # Continue nạp lại đúng luật đã lưu.
    app.flow.continue_game("viet")
    assert game.board.rule.key == "vietnam"
    assert game.rule_label.text == VietnamRule().board_label
    assert len(game.board.moves) == 1
    # File cũ không có trường "rule" thì dùng luật mặc định.
    legacy = dict(saved_viet)
    legacy.pop("rule")
    legacy["name"] = "legacy"
    store.write(store.path("legacy"), legacy)
    app.flow.continue_game("legacy")
    assert game.board.rule.key == DEFAULT_RULE.key
    assert game.rule_label.text == DEFAULT_RULE.board_label
    # Dọn hai file thử nghiệm để danh sách Continue phía sau giữ nguyên.
    store.delete("viet")
    store.delete("legacy")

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
    # Undo after a draw clears the draw state and resumes play.
    click(app, game.undo_button.rect.center)
    assert game.board.status == Board.STATUS_PLAYING
    assert not game.board.is_over
    assert game.board.win_cells == []
    assert game.board.current_player == Board.PLAYER_O
    assert game.board.grid[14][14] == Board.EMPTY
    assert game.status_label.text == "Turn: O"
    click(app, cell_pos(game.board, 14, 14))
    assert game.board.status == Board.STATUS_DRAW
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

    # Continue opens the file list and loads the chosen save.
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button(app, "Yes").rect.center)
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
    click(app, dialog_button(app, "Yes").rect.center)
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
    click(app, dialog_button(app, "OK").rect.center)
    assert app.dialog.title == "Continue"
    assert store.exists("đổi tên")
    assert not store.exists("untitled_1")

    # Delete the renamed save after confirming.
    view = app.dialog.widgets[0]
    delete = view._delete_rect(0)
    click(app, (view.rect.x + delete.centerx, view.rect.y + delete.centery))
    assert app.dialog.title == "Delete this save?"
    click(app, dialog_button(app, "Yes").rect.center)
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
    start_new_game(app)
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button(app, "Yes").rect.center)
    assert app.state == ScreenState.START
    assert app.dialog is None

    # No keeps the player in the game.
    start_new_game(app)
    click(app, cell_pos(game.board, 5, 5))
    assert app.flow.session.is_tmp()
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button(app, "No").rect.center)
    assert app.state == ScreenState.GAME
    assert app.dialog is None

    # Discard leaves without writing a file.
    click(app, game.home_button.rect.center)
    click(app, dialog_button(app, "Yes").rect.center)
    assert app.dialog.title == "Save before leaving?"
    click(app, dialog_button(app, "Discard").rect.center)
    assert app.state == ScreenState.START
    assert app.dialog is None

    # Save on a .tmp session asks for a name, then leaves.
    start_new_game(app)
    click(app, cell_pos(game.board, 6, 6))
    click(app, game.home_button.rect.center)
    click(app, dialog_button(app, "Yes").rect.center)
    click(app, dialog_button(app, "Save").rect.center)
    assert app.dialog.title == "Save As"
    app.dialog.widgets[0].set_text("quit save")
    click(app, dialog_button(app, "OK").rect.center)
    assert app.state == ScreenState.START
    assert store.exists("quit save")
    assert not os.path.exists(tmp_path)

    # A duplicate name is an error, and cancelling keeps playing.
    start_new_game(app)
    click(app, cell_pos(game.board, 4, 4))
    click(app, game.home_button.rect.center)
    click(app, dialog_button(app, "Yes").rect.center)
    click(app, dialog_button(app, "Save As").rect.center)
    app.dialog.widgets[0].set_text("game one")
    click(app, dialog_button(app, "OK").rect.center)
    assert app.dialog.title == "Name already exists"
    click(app, dialog_button(app, "OK").rect.center)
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
    click(app, dialog_button(app, "OK").rect.center)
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

    # Esc starts the quit flow; No stays in the game.
    press(pygame.K_ESCAPE)
    app.step()
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button(app, "No").rect.center)
    assert app.state == ScreenState.GAME
    assert app.dialog is None
    app.flow.new_game()
    app.step()

    # F11 toggles fullscreen.
    assert settings.FULLSCREEN is False
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN is True
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN is False

    # --- Computer mode: người chơi (X) luôn đi trước, AI (O) trả lời. ---
    start_new_game(app, 0, mode=PlayMode.COMPUTER)
    assert app.flow.session.mode == PlayMode.COMPUTER
    assert game.board.moves == []
    assert game.status_label.text == "Your turn (X)"
    app.step()
    assert game.board.moves == []
    assert fake.calls == 0
    click(app, cell_pos(game.board, 7, 7))
    assert game.board.moves == [(7, 7, Board.PLAYER_X)]
    wait_for_opponent(app, game.board)
    assert game.board.moves[1][2] == Board.PLAYER_O
    assert fake.players == [Board.PLAYER_O]
    assert game.board.current_player == Board.PLAYER_X
    assert game.status_label.text == "Your turn (X)"
    assert fake.calls == 1
    # Undo in Computer mode removes the AI reply and the player's move together.
    click(app, game.undo_button.rect.center)
    app.step()
    assert game.board.moves == []
    assert game.board.grid[7][7] == Board.EMPTY
    assert game.board.grid[14][14] == Board.EMPTY
    assert game.board.current_player == Board.PLAYER_X
    assert game.board.status == Board.STATUS_PLAYING
    assert game.status_label.text == "Your turn (X)"
    assert not game.undo_button.enabled
    calls_after_undo = fake.calls
    app.step()
    assert fake.calls == calls_after_undo
    # Ván computer lưu chế độ chơi; mở lại vẫn biết là chơi với AI.
    app.flow.session.save_as("ai game")
    with open(os.path.join(save_dir, "ai game.data"), encoding="utf-8") as handle:
        saved_ai = json.load(handle)
    assert saved_ai["mode"] == "computer"
    app.flow.continue_game("ai game")
    assert app.flow.session.mode == PlayMode.COMPUTER
    assert game.board.rule.key == "normal"
    # Người chơi X thắng trong chế độ computer.
    game.flow.new_game(mode=PlayMode.COMPUTER)
    app.step()
    for col in range(settings.WIN_LENGTH):
        click(app, cell_pos(game.board, 0, col))
        if col < settings.WIN_LENGTH - 1:
            wait_for_opponent(app, game.board)
            assert game.board.moves[-1][2] == Board.PLAYER_O
    assert game.board.status == Board.STATUS_X_WINS
    assert game.status_label.text == "You win!"
    # Undo after human wins removes only the winning X stone and clears the win.
    click(app, game.undo_button.rect.center)
    app.step()
    assert game.board.status == Board.STATUS_PLAYING
    assert game.board.win_cells == []
    assert game.board.current_player == Board.PLAYER_X
    assert len(game.board.moves) == settings.WIN_LENGTH * 2 - 2
    assert game.board.grid[0][settings.WIN_LENGTH - 1] == Board.EMPTY
    assert game.status_label.text == "Your turn (X)"
    calls_after_undo = fake.calls
    app.step()
    assert fake.calls == calls_after_undo

    # Undo after AI wins rolls back both the AI's winning stone and X's last one.
    game.flow.new_game(mode=PlayMode.COMPUTER)
    app.step()
    for row, col in ((0, 0), (0, 1), (0, 2), (0, 3), (1, 0)):
        click(app, cell_pos(game.board, row, col))
        wait_for_opponent(app, game.board)
    assert game.board.status == Board.STATUS_O_WINS
    assert game.status_label.text == "AI wins!"
    click(app, game.undo_button.rect.center)
    app.step()
    assert game.board.status == Board.STATUS_PLAYING
    assert game.board.win_cells == []
    assert game.board.current_player == Board.PLAYER_X
    assert len(game.board.moves) == 8
    assert game.board.grid[14][10] == Board.EMPTY
    assert game.board.grid[1][0] == Board.EMPTY
    assert game.board.grid[14][11] == Board.PLAYER_O
    assert game.status_label.text == "Your turn (X)"
    calls_after_undo = fake.calls
    app.step()
    assert fake.calls == calls_after_undo

    # Undo while the AI is to move cancels the pending reply.
    game.flow.new_game(mode=PlayMode.COMPUTER)
    app.step()
    click(app, cell_pos(game.board, 3, 3))
    click(app, game.undo_button.rect.center)
    for _ in range(5):
        app.step()
        assert game.board.moves == []
        assert game.board.current_player == Board.PLAYER_X
        assert game.status_label.text == "Your turn (X)"

    # --- Mỗi luật dùng riêng checkpoint: normal -> caro_model, vietnam -> vncaromodel. ---
    import torch
    from modelPlayer import ModelPlayer

    torch.set_num_threads(1)
    src = Path(__file__).parent
    caro = ModelPlayer(src / "caro_model.pth")
    vn = ModelPlayer(src / "vncaromodel.pth")
    assert (caro.rule, vn.rule) == ("freestyle", "caro-vn-overline-always-edge-blocked")
    vn_board = Board()
    vn_board.set_rule(VietnamRule())
    vn_board.place(7, 7)  # X ở giữa
    move = vn.choose_move(vn_board)
    assert move is not None
    assert vn_board.grid[move[0]][move[1]] == Board.EMPTY
    assert vn_board.grid[7][7] == Board.PLAYER_X and vn_board.grid[move[0]][move[1]] == Board.EMPTY

    game.close()
    pygame.quit()
    print("smoke_test: all checks passed")


if __name__ == "__main__":
    main()
