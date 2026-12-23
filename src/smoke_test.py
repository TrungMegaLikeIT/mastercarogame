"""Headless end-to-end check — run `python src/smoke_test.py` from the repo root."""
import json
import os
import random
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
import storyProgress
from app import App
from board import Board
from fileListView import FileListView
from gameRule import DEFAULT_RULE, RULES, VietnamRule
from items import ITEMS_BY_KEY, roll_item, roll_starting_items
from ruleChooser import RuleChooser
from saveStore import SaveStore
from states import PlayMode, ScreenState
from storyBattle import (
    STATUS_DRAW,
    STATUS_ENEMY_WINS,
    STATUS_PLAYER_WINS,
    StoryBattle,
)
from storyGuide import GuidePanel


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


class FakeRng:
    """Deterministic RNG for item rolls (random / randrange / choice)."""

    def __init__(self, random_values=(), randrange_values=(), choice_values=()):
        self._random = list(random_values)
        self._randrange = list(randrange_values)
        self._choices = list(choice_values)

    def random(self):
        return self._random.pop(0) if self._random else 0.0

    def randrange(self, stop):
        value = self._randrange.pop(0) if self._randrange else 0
        return value % stop

    def choice(self, sequence):
        value = self._choices.pop(0) if self._choices else 0
        return sequence[value % len(sequence)]


def make_story_battle(stage_index=0):
    board = Board()
    return StoryBattle(
        board, settings.STORY_STAGES[stage_index], rng=random.Random(12345)
    )


def give_items(battle, player, keys):
    slots = list(keys)
    slots += [None] * (settings.STORY_ITEM_SLOTS - len(slots))
    battle.items[player] = slots[: settings.STORY_ITEM_SLOTS]


def set_stones(battle, cells, player):
    for row, col in cells:
        assert battle.board.grid[row][col] == Board.EMPTY
        battle.board.grid[row][col] = player
        battle.board.moves.append((row, col, player))
    battle.board._redraw()


def main():
    directory = tempfile.mkdtemp(prefix="caro_smoke_")
    ini = os.path.join(directory, "setting.ini")
    with open(ini, "w", encoding="utf-8") as handle:
        handle.write("[User]\nusername = Ken\n")
    config.use_file(ini)
    assert config.username() == "Ken"
    story_path = os.path.join(directory, "story.json")
    storyProgress.use_file(story_path)

    save_dir = os.path.join(directory, "saves")
    store = SaveStore(save_dir)
    fake = FakeOpponent()
    app = App(store=store, opponent=fake)
    app.step()
    assert app.state == ScreenState.START
    start = app.screens[ScreenState.START]
    assert [button.text for button in start.buttons] == [
        "New Game",
        "Story Mode",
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

    # --- Story Mode: hub, guide dialog, stages and real item effects -----
    X = StoryBattle.PLAYER
    O = StoryBattle.ENEMY
    assert not os.path.exists(story_path)
    story_save_listing = sorted(os.listdir(save_dir))
    regular_moves = list(game.board.moves)
    regular_mode = app.flow.session.mode
    app.flow.navigate(ScreenState.START)
    app.step()
    click(app, start.story_button.rect.center)
    assert app.state == ScreenState.STORY
    story = app.screens[ScreenState.STORY]
    assert [b.text.split(" | ")[0] for b in story.stage_buttons] == [
        "Stage 1: Normal Enemy",
        "Stage 2: Boss",
        "Stage 3: Final Boss",
    ]
    assert story.stage_buttons[0].enabled
    assert not story.stage_buttons[1].enabled
    assert not story.stage_buttons[2].enabled
    assert "LOCKED" in story.stage_buttons[1].text
    assert "HP 200" in story.stage_buttons[1].text
    assert "DMG 15" in story.stage_buttons[1].text
    assert "HP 250 x2" in story.stage_buttons[2].text
    assert "DMG 25" in story.stage_buttons[2].text

    # Guide button opens the brief Story Mode guide dialog and closes cleanly.
    click(app, story.guide_button.rect.center)
    assert app.dialog is not None
    assert app.dialog.title == "Story Mode Guide"
    guide = app.dialog.widgets[0]
    assert isinstance(guide, GuidePanel)
    assert guide.rect.width == settings.DIALOG_WIDTH - 2 * settings.DIALOG_PADDING
    assert guide.measure_height(guide.rect.width) <= guide.rect.height
    click(app, dialog_button(app, "Close").rect.center)
    assert app.dialog is None
    assert app.state == ScreenState.STORY

    # Locked stages refuse clicks and flow calls.
    click(app, story.stage_buttons[1].rect.center)
    assert app.state == ScreenState.STORY
    assert app.flow.start_story_stage(1) is False
    assert app.flow.start_story_stage(5) is False

    # Back returns to Start; Esc from the Story hub also returns to Start.
    click(app, story.back_button.rect.center)
    assert app.state == ScreenState.START
    click(app, start.story_button.rect.center)
    assert app.state == ScreenState.STORY
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.START

    # Start Stage 1: normal rule, Stage 1 stats, 3 random items per side.
    click(app, start.story_button.rect.center)
    assert app.state == ScreenState.STORY
    click(app, story.stage_buttons[0].rect.center)
    assert app.state == ScreenState.STORY_GAME
    story_game = app.screens[ScreenState.STORY_GAME]
    sg = story_game
    battle = sg.battle
    assert sg.stage_index == 0
    assert sg.board.rule.key == "normal"
    assert sg.board.clear_lines is True
    assert battle.hp[X] == 100 and battle.hp[O] == 100
    assert battle.base_damage[X] == 10 and battle.base_damage[O] == 7
    assert len(battle.items[X]) == 3 == len(battle.items[O])
    assert all(key in ITEMS_BY_KEY for key in battle.items[X] + battle.items[O])
    assert battle.current_player == X
    assert battle.place(7, 7) is True  # X placement passes to O
    assert sg.board.current_player == O
    assert battle.place(7, 7) is False  # occupied
    assert battle.current_player == O
    # UI item buttons match inventory; enemy buttons disabled on X's turn.
    battle.place(7, 8) is True  # O move passes back to X
    assert battle.current_player == X
    sg.retry()  # fresh deterministic stage for UI checks
    battle = sg.battle
    give_items(battle, X, ["cookie", "cheat_sheet"])
    give_items(battle, O, ["apple"])
    sg._refresh_ui()
    assert sg.player_item_buttons[0].text == "Cookie: Heal 5 HP"
    assert sg.player_item_buttons[1].text == "Cheat sheet: Passive: cheat death"
    assert sg.player_item_buttons[0].enabled is True
    assert sg.player_item_buttons[1].enabled is False  # passive
    assert sg.player_item_buttons[2].enabled is False  # empty slot
    assert sg.enemy_item_buttons[0].enabled is False  # not O's turn

    # Win Stage 1 through the UI item button: unlock Stage 2 and save progress.
    battle.hp[O] = 5
    give_items(battle, X, ["bad_apple"])
    give_items(battle, O, [])  # no random Cheat sheet to refuse this lethal hit
    battle.rng = FakeRng(random_values=[0.0])  # 80% bonus triggers -> 6 dmg
    sg._refresh_ui()
    click(app, sg.player_item_buttons[0].rect.center)
    assert battle.status == STATUS_PLAYER_WINS
    assert sg.board.status == Board.STATUS_X_WINS
    assert battle.hp[O] == 0
    assert storyProgress.load() == {"unlocked": 2, "completed": [0]}
    with open(story_path, encoding="utf-8") as handle:
        assert json.load(handle) == {"unlocked": 2, "completed": [0]}
    assert sg.next_button.enabled
    assert sg.next_button.text == "Next: Boss"

    # Next Stage goes to Boss with its own stats and 3 fresh items per side.
    click(app, sg.next_button.rect.center)
    assert app.state == ScreenState.STORY_GAME
    assert sg.stage_index == 1
    battle = sg.battle
    assert battle.stage["name"] == "Boss"
    assert battle.hp[O] == 200 and battle.base_damage[O] == 15
    assert battle.hp[X] == 100 and battle.base_damage[X] == 10
    assert len(battle.items[X]) == 3 == len(battle.items[O])
    assert sg.board.moves == [] and battle.current_player == X
    assert not sg.next_button.enabled

    # Retry restarts the same stage from scratch.
    click(app, cell_pos(sg.board, 7, 7))
    assert sg.board.grid[7][7] == X
    assert battle.current_player == O
    click(app, sg.retry_button.rect.center)
    assert sg.stage_index == 1
    assert sg.board.moves == []
    battle = sg.battle
    assert battle.current_player == X
    assert sg.battle.hp[O] == 200

    # Win Stage 2 -> Final Boss unlocked.
    sg.battle.hp[O] = 5
    give_items(sg.battle, X, ["bad_apple"])
    give_items(sg.battle, O, [])
    sg.battle.rng = FakeRng(random_values=[0.0])
    sg._refresh_ui()
    click(app, sg.player_item_buttons[0].rect.center)
    assert storyProgress.load() == {"unlocked": 3, "completed": [0, 1]}
    assert sg.next_button.enabled and sg.next_button.text == "Next: Final Boss"

    # Final Boss: HP 250 x 2 (two phases), DMG 25.
    click(app, sg.next_button.rect.center)
    assert sg.stage_index == 2
    battle = sg.battle
    assert battle.hp[O] == 500 and battle.max_hp[O] == 500
    assert battle.bars[O] == 2 and battle.hp_per_bar[O] == 250
    assert battle.base_damage[O] == 25
    app.step()  # renders two phase bars and result panel safely

    # Clearing the final stage marks Story Mode complete.
    battle.hp[O] = 5
    give_items(battle, X, ["bad_apple"])
    give_items(battle, O, [])
    battle.rng = FakeRng(random_values=[0.0])
    sg._refresh_ui()
    click(app, sg.player_item_buttons[0].rect.center)
    assert storyProgress.load() == {"unlocked": 3, "completed": [0, 1, 2]}
    assert not sg.next_button.enabled
    assert sg.next_button.text == "Story Cleared!"
    click(app, sg.story_menu_button.rect.center)
    assert app.state == ScreenState.STORY
    assert all(b.enabled for b in story.stage_buttons)
    assert all("CLEARED" in b.text for b in story.stage_buttons)

    # Esc leaves Story Game back to the hub without any quit/save dialog.
    click(app, story.stage_buttons[0].rect.center)
    assert app.state == ScreenState.STORY_GAME
    assert sg.stage_index == 0
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.STORY
    assert app.dialog is None

    # Story Mode is isolated from regular saves and the regular session board.
    assert sorted(os.listdir(save_dir)) == story_save_listing
    assert game.board.moves == regular_moves
    assert app.flow.session.mode == regular_mode

    # --- StoryBattle rules unit checks ----------------------------------
    # Heal items (Cookie 5, Apple 7, Ice cream 10, capped at max HP).
    for key, amount in (("cookie", 5), ("apple", 7), ("ice_cream", 10)):
        hb = make_story_battle(0)
        give_items(hb, X, [key])
        hb.hp[X] = 50
        assert hb.use_item(X, 0) is True
        assert hb.hp[X] == 50 + amount
        assert hb.items[X][0] is None
    cap = make_story_battle(0)
    give_items(cap, X, ["ice_cream"])
    cap.hp[X] = 98
    assert cap.use_item(X, 0) and cap.hp[X] == 100
    # Max 1 item per turn; passive/out-of-range/empty slots cannot be used.
    lim = make_story_battle(0)
    give_items(lim, X, ["cookie", "apple", "cheat_sheet"])
    give_items(lim, O, ["cookie", "apple"])
    lim.hp[X] = 50
    assert lim.use_item(X, 2) is False  # Cheat sheet is passive
    assert lim.use_item(X, 5) is False  # out of range
    assert lim.use_item(O, 0) is False  # not O's turn
    assert lim.use_item(X, 0) is True and lim.hp[X] == 55
    assert lim.use_item(X, 1) is False
    assert lim.items[X][1] == "apple"
    assert lim.place(13, 13) is True  # pass to O, item use resets
    assert lim.current_player == O and lim.item_uses == 0
    assert lim.use_item(O, 0) is True and lim.hp[O] == 100  # capped at 100
    assert lim.use_item(O, 1) is False
    assert lim.place(0, 0) is True
    assert lim.current_player == X and lim.items[O][1] == "apple"

    # Bad apple: 4 dmg, 80% chance for +2 (6 total).
    for roll, expected in ((0.0, 6), (0.79, 6), (0.8, 4), (0.95, 4)):
        bb = make_story_battle(0)
        give_items(bb, X, ["bad_apple"])
        bb.rng = FakeRng(random_values=[roll])
        assert bb.use_item(X, 0) is True
        assert bb.hp[O] == 100 - expected, (roll, bb.hp[O])

    # Calculus test: 10 dmg to BOTH, ignores Shield and Holy water.
    ct = make_story_battle(0)
    give_items(ct, X, ["calculus_test"])
    ct.hp[X] = 50
    ct.hp[O] = 50
    ct.shield[X] = ct.shield[O] = True
    ct.holy_until[X] = ct.turn_counts[X] + 2
    ct.holy_until[O] = ct.turn_counts[O] + 2
    assert ct.use_item(X, 0) is True
    assert ct.hp[X] == 40 and ct.hp[O] == 40
    assert ct.shield[X] is True and ct.shield[O] is True
    assert ct.holy_until[X] is not None and ct.holy_until[O] is not None
    ct_draw = make_story_battle(0)
    give_items(ct_draw, X, ["calculus_test"])
    ct_draw.hp[X] = 10
    ct_draw.hp[O] = 10
    assert ct_draw.use_item(X, 0) is True
    assert ct_draw.status == STATUS_DRAW
    assert ct_draw.board.status == Board.STATUS_DRAW
    ct_win = make_story_battle(0)
    give_items(ct_win, X, ["calculus_test", "cheat_sheet"])
    ct_win.hp[X] = 10
    ct_win.hp[O] = 10
    assert ct_win.use_item(X, 0) is True
    assert ct_win.status == STATUS_PLAYER_WINS
    assert ct_win.hp[X] == 1 and ct_win.hp[O] == 0
    assert ct_win.items[X][1] is None

    # Cheat sheet: passive, refuses death once, blocked by Chocolate bar.
    cs = make_story_battle(0)
    give_items(cs, X, ["cheat_sheet"])
    cs.hp[X] = 4
    cs._apply_damage(X, 10, source=O, kind="line")
    assert cs.hp[X] == 1 and cs.items[X][0] is None
    assert cs.status == "playing"
    cs._apply_damage(X, 10, source=O, kind="line")
    assert cs.status == STATUS_ENEMY_WINS
    assert cs.board.status == Board.STATUS_O_WINS
    cs_block = make_story_battle(0)
    give_items(cs_block, X, ["cheat_sheet"])
    cs_block.item_block_owner = O
    cs_block.item_block_until = cs_block.turn_counts[O] + 2
    cs_block.hp[X] = 4
    cs_block._apply_damage(X, 10, source=O, kind="attack")
    assert cs_block.status == STATUS_ENEMY_WINS
    assert cs_block.items[X][0] == "cheat_sheet"

    # MU Jersey: 20 dmg to opponent or user; Shield blocks opponent target.
    mj_self = make_story_battle(0)
    give_items(mj_self, X, ["mu_jersey"])
    mj_self.shield[X] = True
    mj_self.rng = FakeRng(random_values=[0.1])
    assert mj_self.use_item(X, 0) is True
    assert mj_self.hp[X] == 80 and mj_self.hp[O] == 100
    assert mj_self.shield[X] is True  # self-target is not blocked/consumed
    mj_opp = make_story_battle(0)
    give_items(mj_opp, X, ["mu_jersey"])
    mj_opp.rng = FakeRng(random_values=[0.9])
    assert mj_opp.use_item(X, 0) is True
    assert mj_opp.hp[O] == 80 and mj_opp.hp[X] == 100
    mj_blocked = make_story_battle(0)
    give_items(mj_blocked, X, ["mu_jersey"])
    mj_blocked.shield[O] = True
    mj_blocked.rng = FakeRng(random_values=[0.9])
    assert mj_blocked.use_item(X, 0) is True
    assert mj_blocked.hp[O] == 100 and mj_blocked.shield[O] is False

    # Shield blocks the first attack of the opponent's next turn (item),
    # while a second attack in that same turn (Line of 5) gets through.
    sh = make_story_battle(0)
    give_items(sh, X, ["shield"])
    give_items(sh, O, ["bad_apple"])
    assert sh.use_item(X, 0) is True
    assert sh.shield[X] is True
    assert sh.place(13, 13) is True  # -> O's next turn
    assert sh.current_player == O
    set_stones(sh, [(1, col) for col in range(4)], O)
    sh.rng = FakeRng(random_values=[0.0])  # Bad apple 6 dmg
    assert sh.use_item(O, 0) is True
    assert sh.hp[X] == 100 and sh.shield[X] is False  # first attack blocked
    assert sh.place(1, 4) is True  # O makes Line of 5: 7 dmg gets through
    assert sh.hp[X] == 93
    assert sh.combo[O] == 1
    assert all(sh.board.grid[1][col] == Board.EMPTY for col in range(5))
    # Shield expires unused after the opponent's next turn ends.
    se = make_story_battle(0)
    give_items(se, X, ["shield"])
    assert se.use_item(X, 0) is True
    assert se.place(13, 13) is True
    assert se.place(0, 0) is True  # O does not attack; expires at turn end
    assert se.shield[X] is False
    assert se.current_player == X

    # Holy water: -2 incoming damage until the end of own next turn.
    hw = make_story_battle(0)
    give_items(hw, X, ["holy_water"])
    give_items(hw, O, ["bad_apple"])
    assert hw.use_item(X, 0) is True
    assert hw.place(13, 13) is True  # -> O
    hw.rng = FakeRng(random_values=[0.0])  # Bad apple 6 -> 4 after Holy water
    assert hw.use_item(O, 0) is True
    assert hw.hp[X] == 96
    assert hw.place(0, 0) is True  # -> X's next turn
    assert hw.holy_until[X] is not None
    assert hw.place(12, 12) is True  # ends X's next turn -> expires
    assert hw.holy_until[X] is None
    hw._apply_damage(X, 6, source=O, kind="attack")
    assert hw.hp[X] == 90

    # Calculator: erases 1 random occupied cell; no-op on empty board.
    calc = make_story_battle(0)
    give_items(calc, X, ["calculator"])
    set_stones(calc, [(0, 0), (0, 1), (1, 1)], X)
    calc.rng = FakeRng(randrange_values=[2])
    assert calc.use_item(X, 0) is True
    assert calc.board.grid[1][1] == Board.EMPTY
    assert calc.board.grid[0][0] == X and calc.board.grid[0][1] == X
    assert [(row, col) for row, col, _ in calc.board.moves] == [(0, 0), (0, 1)]
    calc_empty = make_story_battle(0)
    give_items(calc_empty, X, ["calculator"])
    assert calc_empty.use_item(X, 0) is True
    assert "no stone" in calc_empty.log[-1]

    # Lock: opponent cannot move next turn but can still use items + End Turn.
    lock = make_story_battle(0)
    give_items(lock, X, ["lock"])
    give_items(lock, O, ["cookie"])
    assert lock.use_item(X, 0) is True
    assert lock.move_lock[O] is True
    assert lock.place(13, 13) is True  # -> locked O turn
    assert lock.current_player == O
    assert lock.place(0, 0) is False
    assert lock.board.grid[0][0] == Board.EMPTY
    lock.hp[O] = 50
    assert lock.use_item(O, 0) is True  # items still allowed
    assert lock.hp[O] == 55
    assert lock.use_item(O, 1) is False
    assert lock.can_end_turn() is True
    assert lock.end_turn() is True
    assert lock.current_player == X
    assert lock.move_lock[O] is False
    assert lock.can_end_turn() is False

    # Dark lock: opponent's whole next turn is skipped (no item, no move).
    dark = make_story_battle(0)
    give_items(dark, X, ["dark_lock"])
    give_items(dark, O, ["cookie", "bad_apple"])
    dark.hp[O] = 90
    dark.combo[O] = 2
    assert dark.use_item(X, 0) is True
    assert dark.dark_lock[O] is True
    assert dark.place(13, 13) is True  # X moves; O turn auto-skipped -> X again
    assert dark.current_player == X
    assert dark.dark_lock[O] is False
    assert dark.turn_counts[O] == 1
    assert dark.hp[O] == 90
    assert dark.combo[O] == 0
    assert dark.items[O] == ["cookie", "bad_apple", None]
    assert dark.board.current_player == X

    # Chocolate bar: clears active effects and blocks new item effects until
    # the end of the user's next turn (both sides, including Cheat sheet).
    ch = make_story_battle(0)
    give_items(ch, X, ["chocolate_bar"])
    give_items(ch, O, ["cookie"])
    ch.shield[X] = True
    ch.shield_until[X] = 1
    ch.holy_until[O] = 3
    ch.move_lock[O] = True
    ch.dark_lock[O] = True
    assert ch.use_item(X, 0) is True
    assert not any(ch.shield.values())
    assert ch.holy_until == {X: None, O: None}
    assert not any(ch.move_lock.values()) and not any(ch.dark_lock.values())
    assert ch.item_block_owner == X and ch.items_blocked() is True
    assert ch.can_use_item(X, 1) is False
    assert ch.place(13, 13) is True  # -> O turn, still blocked
    assert ch.current_player == O
    assert ch.can_use_item(O, 0) is False
    assert ch.place(0, 0) is True  # -> X's next turn, still blocked
    assert ch.current_player == X
    assert ch.items_blocked() is True
    assert ch.can_use_item(X, 0) is False
    assert ch.place(12, 12) is True  # ends X's next turn -> block expires
    assert ch.items_blocked() is False
    assert ch.current_player == O
    assert ch.can_use_item(O, 0) is True
    # Cheat sheet passive is blocked while Chocolate bar is active.
    ch_block = make_story_battle(0)
    give_items(ch_block, X, ["chocolate_bar"])
    give_items(ch_block, O, ["cheat_sheet"])
    assert ch_block.use_item(X, 0) is True
    ch_block.hp[O] = 5
    ch_block._apply_damage(O, 10, source=X, kind="attack")
    assert ch_block.status == STATUS_PLAYER_WINS
    assert ch_block.items[O][0] == "cheat_sheet"

    # Line of 5 + Combo: base + current Combo, +1 Combo, line erased;
    # ending a turn without a line resets that side's Combo to 0.
    cb = make_story_battle(0)
    for row in (0, 2, 4):
        set_stones(cb, [(row, col) for col in range(4)], X)
    cb._sync_board()
    assert cb.current_player == X
    assert cb.place(0, 4) is True  # First line: 10 + 0 = 10, Combo 0 -> 1
    assert cb.hp[O] == 90 and cb.combo[X] == 1
    assert all(cb.board.grid[0][col] == Board.EMPTY for col in range(5))
    assert cb.current_player == O
    assert cb.place(14, 0) is True
    assert cb.combo[O] == 0 and cb.current_player == X
    assert cb.place(2, 4) is True  # Second line: 10 + 1 = 11, Combo -> 2
    assert cb.hp[O] == 79 and cb.combo[X] == 2
    assert all(cb.board.grid[2][col] == Board.EMPTY for col in range(5))
    assert cb.current_player == O
    assert cb.place(14, 2) is True
    assert cb.current_player == X
    assert cb.place(4, 4) is True  # Third line: 10 + 2 = 12, Combo -> 3
    assert cb.hp[O] == 67 and cb.combo[X] == 3
    assert all(cb.board.grid[4][col] == Board.EMPTY for col in range(5))
    assert cb.current_player == O
    assert cb.place(14, 4) is True
    assert cb.current_player == X
    assert cb.place(8, 8) is True  # No line -> X Combo resets to 0
    assert cb.combo[X] == 0
    assert cb.combo[O] == 0

    # Can't move: full board without a line -> 2x enemy base DMG + reset.
    pen = make_story_battle(0)
    for row in range(pen.board.rows):
        for col in range(pen.board.cols):
            pen.board.grid[row][col] = X if (2 * row + col) % 4 < 2 else O
    pen.board.grid[14][14] = Board.EMPTY
    assert pen.place(14, 14) is True  # X fills the board with no line
    assert pen.current_player == O
    assert pen.hp[O] == 80  # 2 * X base DMG (10)
    assert pen.hp[X] == 100
    assert pen.board.moves == []
    assert all(
        cell == Board.EMPTY for line in pen.board.grid for cell in line
    )
    assert pen.place(0, 0) is True  # O keeps the turn on the fresh board

    # Stage stats: Normal Enemy, Boss, Final Boss (2 HP bars of 250).
    st1 = make_story_battle(0)
    st2 = make_story_battle(1)
    st3 = make_story_battle(2)
    assert (st1.hp[O], st1.base_damage[O], st1.bars[O]) == (100, 7, 1)
    assert (st2.hp[O], st2.base_damage[O], st2.bars[O]) == (200, 15, 1)
    assert (st3.hp[O], st3.max_hp[O], st3.base_damage[O], st3.bars[O],
            st3.hp_per_bar[O]) == (500, 500, 25, 2, 250)
    assert (st3.hp[X], st3.base_damage[X]) == (100, 10)
    st3._apply_damage(O, 300, source=X, kind="attack")
    assert st3.status == "playing" and st3.hp[O] == 200
    st3._apply_damage(O, 250, source=X, kind="attack")
    assert st3.status == STATUS_PLAYER_WINS
    assert st3.board.status == Board.STATUS_X_WINS

    # Drop weights are tunable in settings and rolls respect the pools
    # (total 1.6 -> Epic < 0.125, Heal < 0.375, Other otherwise of rng.random).
    assert settings.STORY_DROP_WEIGHTS == {"epic": 0.2, "heal": 0.4, "other": 1.0}
    rng_epic = FakeRng(random_values=[0.0], choice_values=[0])
    assert roll_item(rng_epic, story=True) == "cheat_sheet"
    rng_heal = FakeRng(random_values=[0.2], choice_values=[0])
    assert roll_item(rng_heal, story=True) == "cookie"
    rng_other = FakeRng(random_values=[0.9], choice_values=[0])
    assert roll_item(rng_other, story=True) == "bad_apple"
    # Dark lock is Story Mode exclusive; non-story Other pool excludes it.
    rng_non_story = FakeRng(random_values=[0.9], choice_values=[5])
    assert roll_item(rng_non_story, story=False) == "lock"
    # Starting items: exactly 3 independent slots, duplicates allowed.
    dup = FakeRng(random_values=[0.0] * 6, choice_values=[0] * 6)
    assert roll_starting_items(dup, story=True) == [
        "cheat_sheet", "cheat_sheet", "cheat_sheet"
    ]
    # Progress clamping / sanitization / unlock helpers.
    storyProgress.use_file(story_path)
    assert storyProgress.load() == {"unlocked": 3, "completed": [0, 1, 2]}
    assert storyProgress.is_unlocked(0) and storyProgress.is_unlocked(2)
    assert not storyProgress.is_unlocked(3) and not storyProgress.is_unlocked(-1)
    assert storyProgress.is_completed(1) and not storyProgress.is_completed(5)
    with open(story_path, "w", encoding="utf-8") as handle:
        json.dump({"unlocked": 99, "completed": [0, 0, 99, "x", True, 2]}, handle)
    assert storyProgress.load() == {"unlocked": 3, "completed": [0, 2]}
    with open(story_path, "w", encoding="utf-8") as handle:
        handle.write("{broken json")
    assert storyProgress.load() == {"unlocked": 1, "completed": []}
    storyProgress.use_file()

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
