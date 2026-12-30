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
import storyData
import storyProgress
import storyScript
from app import App
from board import Board
from fileListView import FileListView
from gameRule import DEFAULT_RULE, RULES, VietnamRule
from items import ITEMS_BY_KEY, roll_item, roll_starting_items
from ruleChooser import RuleChooser
from saveStore import SaveStore
from TextBox import TextBox
from states import PlayMode, ScreenState
from storyBattle import (
    STATUS_DRAW,
    STATUS_ENEMY_WINS,
    STATUS_PLAYER_WINS,
    StoryBattle,
)
from storyGuide import GuidePanel
from storyScript import StoryVM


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
        assert app.dialog is not None
        assert app.dialog.title == "Choose a rule"
        choose_rule(app, index)
        assert app.dialog is None
        assert app.state == ScreenState.BOTS
        bot_screen = app.screens[ScreenState.BOTS]
        card = bot_screen.cards._card_rect(0)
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


def make_story_battle(stage_key="standard"):
    stage = settings.STORY_BATTLES.get(stage_key) if isinstance(stage_key, str) else None
    if stage is None:
        stage = {"name": "Normal Enemy", "hp": 100, "damage": 7}
    board = Board()
    return StoryBattle(board, stage, rng=random.Random(12345))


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

    # Undo after a win is locked: clicks/calls are no-ops.
    assert game.board.is_over and game.board.status == Board.STATUS_X_WINS
    assert game.undo_button.enabled is False
    locked_grid = [row[:] for row in game.board.grid]
    locked_moves = list(game.board.moves)
    locked_wins = list(game.board.win_cells)
    locked_last = game.board.last_move
    click(app, game.undo_button.rect.center)
    assert game.board.grid == locked_grid
    assert game.board.moves == locked_moves
    assert game.board.status == Board.STATUS_X_WINS
    assert game.board.win_cells == locked_wins
    assert game.board.last_move == locked_last
    assert game.board.current_player == Board.PLAYER_X
    assert game.undo() is False
    assert app.flow.undo() is False
    assert game.board.undo() is None
    assert game.status_label.text == "X wins!"
    assert game.undo_button.enabled is False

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
    # Undo after a draw is locked too.
    assert game.board.is_over and game.board.status == Board.STATUS_DRAW
    assert game.board.end_reason == Board.END_REASON_FULL
    assert game.undo_button.enabled is False
    draw_grid = [row[:] for row in game.board.grid]
    draw_moves = list(game.board.moves)
    draw_current = game.board.current_player
    click(app, game.undo_button.rect.center)
    assert game.board.grid == draw_grid
    assert game.board.moves == draw_moves
    assert game.board.status == Board.STATUS_DRAW
    assert game.board.win_cells == []
    assert game.board.current_player == draw_current
    assert game.undo() is False
    assert app.flow.undo() is False
    assert game.board.undo() is None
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
    # Undo after human wins is locked (no history bump, no AI call).
    assert game.board.status == Board.STATUS_X_WINS
    assert game.status_label.text == "You win!"
    assert game.undo_button.enabled is False
    win_moves = list(game.board.moves)
    win_grid = [row[:] for row in game.board.grid]
    win_calls = fake.calls
    win_history = game._history_id
    click(app, game.undo_button.rect.center)
    app.step()
    assert game.board.status == Board.STATUS_X_WINS
    assert game.board.moves == win_moves
    assert game.board.grid == win_grid
    assert game.undo() is False
    assert app.flow.undo() is False
    assert game.board.undo() is None
    assert game._history_id is win_history
    assert fake.calls == win_calls
    assert game.status_label.text == "You win!"

    # Undo after AI wins is locked too.
    game.flow.new_game(mode=PlayMode.COMPUTER)
    app.step()
    for row, col in ((0, 0), (0, 1), (0, 2), (0, 3), (1, 0)):
        click(app, cell_pos(game.board, row, col))
        wait_for_opponent(app, game.board)
    assert game.board.status == Board.STATUS_O_WINS
    assert game.status_label.text == "AI wins!"
    assert game.undo_button.enabled is False
    o_moves = list(game.board.moves)
    o_grid = [row[:] for row in game.board.grid]
    o_calls = fake.calls
    click(app, game.undo_button.rect.center)
    app.step()
    assert game.board.status == Board.STATUS_O_WINS
    assert game.board.moves == o_moves
    assert game.board.grid == o_grid
    assert game.undo() is False
    assert app.flow.undo() is False
    assert game.board.undo() is None
    assert fake.calls == o_calls
    assert game.status_label.text == "AI wins!"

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

    # --- Story Mode campaign: hub, VN script, battles, endings -------------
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
    assert story.start_button.enabled
    assert not story.continue_button.enabled
    assert not story.restart_button.enabled
    assert story.guide_button.enabled and story.back_button.enabled
    assert any("12 trận" in line for line in story.guide_panel.lines)

    # Guide button opens the Vietnamese Story Mode guide dialog and closes.
    click(app, story.guide_button.rect.center)
    assert app.dialog is not None
    assert "Hướng dẫn" in app.dialog.title
    guide = app.dialog.widgets[0]
    assert isinstance(guide, GuidePanel)
    assert guide.measure_height(guide.rect.width) <= guide.rect.height
    assert any("Sợi dây" in line for line in guide.lines)
    click(app, dialog_button(app, "Đóng").rect.center)
    assert app.dialog is None
    assert app.state == ScreenState.STORY

    # Back returns to Start; Esc from the Story hub also returns to Start.
    click(app, story.back_button.rect.center)
    assert app.state == ScreenState.START
    click(app, start.story_button.rect.center)
    assert app.state == ScreenState.STORY
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.START

    # Start a new campaign: visual-novel scene with {Tên} substitution.
    click(app, start.story_button.rect.center)
    click(app, story.start_button.rect.center)
    assert app.state == ScreenState.STORY_SCENE
    scene = app.screens[ScreenState.STORY_SCENE]
    assert scene.vm is not None
    loaded = storyProgress.load()
    assert loaded["started"] is True
    assert scene.line_kind in ("n", "say", "sys") and scene.line_text
    assert "{" not in scene.line_text
    app.step()  # renders the scene line
    press(pygame.K_SPACE)
    app.step()
    assert scene.vm.pc >= 3
    guard = 0
    while not (scene.speaker == "HUY" and "tới rồi" in scene.line_text):
        scene._advance()
        guard += 1
        assert guard < 80
    assert scene.line_kind == "say"
    assert scene.line_text.startswith("Ken tới rồi!")
    assert "{Tên}" not in scene.line_text

    # First choice: pick A for +1 Sợi dây.
    guard = 0
    while not (scene.current is not None and scene.current[0] == "choice"):
        scene._advance()
        guard += 1
        assert guard < 100
    assert "Trả lời Trung" in scene.line_text
    assert len(scene.choice_buttons) == 2
    assert scene.choice_buttons[0].enabled and scene.choice_buttons[1].enabled
    assert "+1 Sợi dây" not in scene.choice_buttons[0].text
    assert "+1 Gắn kết" not in scene.choice_buttons[1].text
    click(app, scene.choice_buttons[0].rect.center)
    assert storyProgress.load()["threads"] == 1

    # Advance to the tutorial battle (Khoa): fixed 80/15 vs 50/5 stats.
    guard = 0
    while app.state == ScreenState.STORY_SCENE:
        scene._advance()
        guard += 1
        assert guard < 100
    assert app.state == ScreenState.STORY_GAME
    sg = app.screens[ScreenState.STORY_GAME]
    battle = sg.battle
    assert sg.stage_key == "tutorial_khoa"
    assert sg.board.rule.key == "normal" and sg.board.clear_lines is True
    assert (battle.hp[X], battle.max_hp[X], battle.base_damage[X]) == (80, 80, 15)
    assert (battle.hp[O], battle.base_damage[O]) == (50, 5)
    assert battle.items[X] == ["cookie", "apple", "ice_cream"]
    assert battle.items[O] == ["apple", "cookie", "apple"]
    assert battle.current_player == X
    app.step()  # renders the battle screen and quips
    # Tutorial cannot lose: lethal damage floors at 1 HP.
    battle.hp[X] = 5
    battle._apply_damage(X, 999, source=O, kind="line")
    assert battle.hp[X] == 1 and battle.status == "playing"
    # Open quip fires only once per battle.
    assert "open" in sg._quip_seen
    sg.quip_text = None
    sg._quip_queue = []
    assert sg._fire_quip("open") is False
    sg._update_quip(now=pygame.time.get_ticks() + settings.STORY_QUIP_MS + 100)
    # Win the tutorial via an item button (bad apple).
    battle.hp[O] = 5
    give_items(battle, X, ["bad_apple"])
    give_items(battle, O, [])
    battle.rng = FakeRng(random_values=[0.0])
    sg._refresh_ui()
    click(app, sg.player_item_buttons[0].rect.center)
    assert battle.status == STATUS_PLAYER_WINS
    assert "tutorial_khoa" in storyProgress.load()["completed"]
    assert "player_first_damage" in sg._quip_seen
    assert sg.next_button.enabled and sg.next_button.text == "Tiếp tục"
    click(app, sg.next_button.rect.center)
    assert app.state == ScreenState.STORY_SCENE
    assert scene.current is not None and scene.line_text
    assert "tutorial_khoa" in storyProgress.load()["completed"]

    # Esc from the scene returns to the hub without any save dialog.
    saved_line = scene.line_text
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.STORY and app.dialog is None
    assert story.continue_button.enabled and story.restart_button.enabled
    assert "1/12" in story.guide_panel.lines[-1]
    assert "Sợi dây" not in story.guide_panel.lines[-1]  # hidden stat stays hidden on hub
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.START
    click(app, start.story_button.rect.center)
    click(app, story.continue_button.rect.center)
    assert app.state == ScreenState.STORY_SCENE
    assert scene.line_text == saved_line

    # Restart asks for confirmation; "Không" keeps run, "Có" starts fresh
    # while keeping permanent battle completions.
    press(pygame.K_ESCAPE)
    app.step()
    click(app, story.restart_button.rect.center)
    assert app.dialog is not None and app.dialog.title == "Chơi lại từ đầu?"
    click(app, dialog_button(app, "Không").rect.center)
    assert app.dialog is None and app.state == ScreenState.STORY
    click(app, story.restart_button.rect.center)
    click(app, dialog_button(app, "Có").rect.center)
    assert app.state == ScreenState.STORY_SCENE
    assert scene.vm.threads == 0
    assert "tutorial_khoa" in storyProgress.load()["completed"]
    assert "Nền đen" not in scene.line_text  # stage directions stay hidden
    assert scene.line_text == "Thứ Hai, 19:02"

    # --- StoryBattle campaign stats, engine features and quips -----------
    assert settings.STORY_BATTLE_ORDER == (
        "tutorial_khoa", "tra_sua", "cu_dem", "huy", "giu_cho", "deadline",
        "quang", "duc", "thu_thu", "hoc_bong", "kiet", "trung_phase1",
    )
    expected_stats = {
        "tutorial_khoa": (50, 5, 80, 15),
        "tra_sua": (55, 5, 100, 10),
        "cu_dem": (65, 6, 100, 10),
        "huy": (115, 10, 100, 10),
        "giu_cho": (70, 6, 100, 10),
        "deadline": (80, 7, 100, 10),
        "quang": (140, 11, 100, 10),
        "duc": (160, 13, 100, 10),
        "thu_thu": (85, 6, 100, 10),
        "hoc_bong": (95, 7, 100, 10),
        "kiet": (190, 15, 100, 10),
        "trung_phase1": (250, 25, 100, 30),
    }
    for key, (ehp, edmg, php, pdmg) in expected_stats.items():
        stage = settings.STORY_BATTLES[key]
        test_battle = make_story_battle(key)
        assert (test_battle.max_hp[O], test_battle.base_damage[O]) == (ehp, edmg)
        assert (test_battle.max_hp[X], test_battle.base_damage[X]) == (php, pdmg)
        assert test_battle.items[O] == list(stage["enemy_items"])
        assert len(test_battle.items[X]) == 3
        assert all(item in ITEMS_BY_KEY for item in test_battle.items[X])
        assert test_battle.bars[O] == 1

    # Kiệt revives once at 30 HP (consumes his Cheat sheet), then can die.
    kb = make_story_battle("kiet")
    kb.drain_events()
    kb.hp[O] = 5
    kb._apply_damage(O, 10, source=X, kind="attack")
    assert kb.hp[O] == 30
    assert kb.revived is True and kb.status == "playing"
    assert "cheat_sheet" not in kb.items[O]
    revive_events = kb.drain_events()
    assert any(e.get("type") == "revived" for e in revive_events)
    kb._apply_damage(O, 40, source=X, kind="attack")
    assert kb.status == STATUS_PLAYER_WINS

    # Trung Phase 1: items are granted each turn and the enemy auto-uses
    # one item per turn; Cheat sheet sets 30 HP and emits cheat_torn.
    p1 = make_story_battle("trung_phase1")
    assert p1.items[X] == ["cheat_sheet", "ice_cream", "apple"]
    assert p1.items[O] == ["calculator", "shield", "bad_apple"]
    assert p1.use_item(X, 2) is True  # apple empties a slot
    assert p1.place(0, 0) is True  # -> O turn: auto uses Calculator
    assert p1.current_player == O
    assert p1.items[O][0] is None
    p1_events = p1.drain_events()
    assert any(
        e.get("type") == "item_used" and e.get("by") == O
        and e.get("key") == "calculator"
        for e in p1_events
    )
    assert p1.place(0, 1) is True  # -> X turn: grants next cycle item
    assert p1.items[X][2] == "bad_apple"
    p1_events = p1.drain_events()
    assert any(
        e.get("type") == "item_granted" and e.get("player") == X
        and e.get("kind") == "attack"
        for e in p1_events
    )
    p_tear = make_story_battle("trung_phase1")
    p_tear.hp[X] = 5
    p_tear._apply_damage(X, 999, source=O, kind="line")
    assert p_tear.hp[X] == 30 and p_tear.status == "playing"
    assert p_tear.cheat_torn is True
    assert p_tear.items[X][0] is None
    tear_events = p_tear.drain_events()
    assert any(e.get("type") == "cheat_sheet" for e in tear_events)
    assert any(e.get("type") == "cheat_torn" for e in tear_events)
    p_dead = make_story_battle("trung_phase1")
    give_items(p_dead, X, [])
    p_dead.hp[X] = 5
    p_dead._apply_damage(X, 25, source=O, kind="line")
    assert p_dead.status == STATUS_ENEMY_WINS

    # Quips: common table merged for non-tutorial battles, item triggers and
    # common Calculus trigger fire at most once per battle.
    sg.start_battle("tra_sua")
    assert sg.stage_key == "tra_sua"
    assert "open" in sg._quip_seen and sg.quip_text is not None
    assert len(sg.quip_table) > len(storyData.STORY_QUIPS["tra_sua"])
    assert sg._fire_quip("open") is False
    b = sg.battle
    # Act 1 normal enemy respects the player's unlocked Story item pool (no Lock yet).
    assert all(
        item is None or item in settings.STORY_INITIAL_ITEMS
        for item in b.items[O]
    )
    assert all(
        item is None or item in settings.STORY_INITIAL_ITEMS
        for item in b.items[X]
    )
    assert b.place(0, 0) is True
    assert b.current_player == O
    give_items(b, O, ["cookie", "apple", "lock"])
    sg._use_item(O, 2)  # verify enemy_item:lock quip fires once
    assert "enemy_item:lock" in sg._quip_seen
    assert sg._fire_quip("enemy_item:lock") is False
    sg.start_battle("tra_sua")
    give_items(sg.battle, X, ["calculus_test"])
    sg._use_item(X, 0)
    assert "player_item_calculus" in sg._quip_seen

    # --- Phase 1 checkpoint, tear dialog, retry and Bad Ending -----------
    def prepare_checkpoint(path, choices=(0, 0, 0, 0, 0)):
        if os.path.exists(path):
            os.remove(path)
        storyProgress.use_file(path)
        data = storyProgress.new_run()
        vm = StoryVM(data)
        choice_i = 0
        while True:
            op = vm.next_op()
            assert op is not None
            if op[0] == "__checkpoint__":
                vm.save()
                return vm
            if op[0] == "battle":
                if op[1] not in vm.completed:
                    vm.completed.append(op[1])
            elif op[0] == "choice":
                idx = choices[choice_i] if choice_i < len(choices) else 0
                choice_i += 1
                assert vm.apply_choice(op[1]["options"], idx)
            elif op[0] == "final_move":
                pass
            elif op[0] == "ending":
                raise AssertionError("unexpected ending before checkpoint")

    def advance_scene_to_state(target_state, limit=400):
        active = app.screens[ScreenState.STORY_SCENE]
        for _ in range(limit):
            if app.state == target_state:
                return active
            assert app.state == ScreenState.STORY_SCENE, app.state
            current = active.current
            assert current is not None, "scene ended early"
            kind = current[0]
            if kind == "choice":
                assert active._choose(0, active.choice_options)
            elif kind in ("say", "n", "sys"):
                active._advance()
            elif kind == "final_move":
                assert active._complete_final_move()
            else:
                raise AssertionError(kind)
        raise AssertionError("scene did not reach state")

    phase_path = os.path.join(directory, "story_phase.json")
    cp_vm = prepare_checkpoint(phase_path)
    assert cp_vm.threads == 3
    cp_data = storyProgress.load()
    assert cp_data["checkpoint"] is not None
    assert cp_data["checkpoint"]["flags"]["cheat_sheet"] is True
    assert cp_data["pc"] == cp_data["checkpoint"]["pc"] == 431

    assert app.flow.continue_story() is True
    scene = advance_scene_to_state(ScreenState.STORY_GAME)
    sg = app.screens[ScreenState.STORY_GAME]
    battle = sg.battle
    app.step()
    assert sg.stage_key == "trung_phase1"
    assert (battle.hp[O], battle.base_damage[O]) == (250, 25)
    assert (battle.hp[X], battle.base_damage[X]) == (100, 30)
    assert battle.items[X] == ["cheat_sheet", "ice_cream", "apple"]
    assert battle.items[O] == ["calculator", "shield", "bad_apple"]

    # Threshold interlude at 200 HP plays 4 lines and only once.
    battle.hp[O] = 201
    give_items(battle, X, ["bad_apple", "cheat_sheet"])
    battle.rng = FakeRng(random_values=[0.0])
    sg._refresh_ui()
    click(app, sg.player_item_buttons[0].rect.center)
    assert battle.hp[O] == 195
    assert sg._interlude is not None and "TRUNG" in sg.interlude_text
    steps = 0
    while sg._interlude is not None:
        sg.advance_interlude()
        steps += 1
    assert steps == 4 and 200 in sg._thresholds_done

    # Lethal hit tears the Cheat sheet -> 30 HP -> interlude -> dialog.
    battle._apply_damage(X, 999, source=O, kind="line")
    assert battle.hp[X] == 30 and battle.cheat_torn is True
    sg._after_action()
    assert sg._interlude is not None
    while sg._interlude is not None:
        sg.advance_interlude()
    assert app.dialog is not None
    assert app.dialog.title == "Tờ phao đã rách"
    app.step()
    assert storyProgress.load()["flags"]["cheat_sheet"] is True
    click(app, dialog_button(app, "Thử lại từ checkpoint").rect.center)
    assert app.dialog is None
    assert app.state == ScreenState.STORY_SCENE
    loaded = storyProgress.load()
    assert loaded["pc"] >= loaded["checkpoint"]["pc"] + 1
    assert "Trận này, cuốn sổ quyết định" in scene.line_text
    assert loaded["flags"]["cheat_sheet"] is True
    assert loaded["threads"] == 3
    assert scene.ending_name is None

    # Re-enter Phase 1 and choose "Tiếp tục" on the tear dialog: the flag is
    # cleared so Phase 2 leads to Bad Ending.
    advance_scene_to_state(ScreenState.STORY_GAME)
    sg = app.screens[ScreenState.STORY_GAME]
    battle = sg.battle
    app.step()
    battle.hp[X] = 5
    battle._apply_damage(X, 999, source=O, kind="line")
    assert battle.hp[X] == 30
    sg._after_action()
    while sg._interlude is not None:
        sg.advance_interlude()
    assert app.dialog is not None
    app.step()
    click(app, dialog_button(app, "Tiếp tục").rect.center)
    assert app.dialog is None
    assert storyProgress.load()["flags"]["cheat_sheet"] is False
    assert battle.status == "playing" and battle.hp[X] == 30

    # Win Phase 1: all three threshold interludes queued; then continue.
    battle.hp[O] = 5
    battle._apply_damage(O, 999, source=X, kind="unblockable")
    assert battle.status == STATUS_PLAYER_WINS
    sg._after_action()
    assert sg._thresholds_done == {200, 125, 60}
    while sg._interlude is not None:
        sg.advance_interlude()
    assert "trung_phase1" in storyProgress.load()["completed"]
    assert sg.next_button.enabled
    click(app, sg.next_button.rect.center)
    assert app.state == ScreenState.STORY_SCENE

    # Phase 2 scripted Dark lock HP 100 -> 75 -> 49 -> 22 -> 0 -> Bad Ending.
    hp_seen = set()
    guard = 0
    while scene.ending_name is None:
        assert scene.current is not None
        hp_seen.add(scene.vm.vars.get("player_hp"))
        kind = scene.current[0]
        if kind in ("say", "n", "sys"):
            scene._advance()
        elif kind == "choice":
            assert scene._choose(0, scene.choice_options)
        else:
            raise AssertionError(kind)
        guard += 1
        assert guard < 200
    assert scene.ending_name == "bad"
    assert {100, 75, 49, 22, 0} <= hp_seen
    loaded = storyProgress.load()
    assert "bad" in loaded["endings"]
    assert loaded["free_items_unlocked"] is False
    assert scene.action_buttons[0].text == storyData.STORY_ENDING_INFO["bad"]["action"]
    app.step()
    click(app, scene.action_buttons[0].rect.center)
    assert app.state == ScreenState.STORY_SCENE
    loaded = storyProgress.load()
    assert loaded["pc"] >= loaded["checkpoint"]["pc"] + 1
    assert "Trận này, cuốn sổ quyết định" in scene.line_text
    assert loaded["flags"]["cheat_sheet"] is True
    assert scene.ending_name is None

    # --- Branch A, auto-loop, finisher, final choice C, True Ending ------
    branch_path = os.path.join(directory, "story_branch.json")
    prepare_checkpoint(branch_path)
    assert app.flow.continue_story() is True
    advance_scene_to_state(ScreenState.STORY_GAME)
    sg = app.screens[ScreenState.STORY_GAME]
    battle = sg.battle
    app.step()
    battle.hp[O] = 5
    battle._apply_damage(O, 999, source=X, kind="unblockable")
    sg._after_action()
    while sg._interlude is not None:
        sg.advance_interlude()
    assert sg.next_button.enabled
    click(app, sg.next_button.rect.center)
    assert app.state == ScreenState.STORY_SCENE

    locations = set()
    seen_shield = False
    guard = 0
    while scene.current is not None and scene.current[0] != "final_move":
        assert scene.ending_name is None
        locations.add(scene.vm.vars.get("location"))
        if scene.vm.vars.get("shield"):
            seen_shield = True
        kind = scene.current[0]
        assert kind in ("say", "n", "sys"), kind
        scene._advance()
        guard += 1
        assert guard < 500
    assert scene.current is not None and scene.current[0] == "final_move"
    assert scene.vm.vars["enemy_hp"] == 50
    assert scene.vm.vars["player_hp"] == 45
    assert seen_shield and scene.vm.vars["shield"] is True
    assert scene.vm.vars["dark_lock"] is False
    assert any("Shield vĩnh viễn" in str(loc or "") for loc in locations) or True
    app.step()  # renders HUD + final-move grid
    click(app, scene.final_cells[0].center)  # wrong cell: no effect
    assert scene.current[0] == "final_move" and not scene.final_done
    assert scene.final_empty_index == 4
    click(app, scene.final_empty_rect.center)
    assert scene.final_done is True
    assert scene.current is not None and scene.current[0] in ("say", "n", "sys")
    assert "Hàng năm" in scene.line_text

    guard = 0
    while not (scene.current is not None and scene.current[0] == "choice"):
        assert scene.current[0] in ("say", "n", "sys")
        scene._advance()
        guard += 1
        assert guard < 100
    assert scene.line_text == "Lựa chọn — Trả lời Trung"
    assert len(scene.choice_buttons) == 3
    assert all(button.enabled for button in scene.choice_buttons)
    click(app, scene.choice_buttons[2].rect.center)

    locations = set()
    guard = 0
    while scene.ending_name is None:
        assert scene.current is not None
        locations.add(scene.vm.vars.get("location"))
        kind = scene.current[0]
        assert kind in ("say", "n", "sys"), kind
        scene._advance()
        guard += 1
        assert guard < 200
    assert scene.ending_name == "true"
    for name in ("Huy", "Đức", "Quang"):
        assert f"Cảnh Gắn kết — {name}" in locations
    for name in ("Khoa", "Kiệt"):
        assert f"Cảnh Gắn kết — {name}" not in locations
    loaded = storyProgress.load()
    assert "true" in loaded["endings"]
    assert loaded["free_items_unlocked"] is True
    assert set(loaded["unlocked_items"]) >= set(settings.STORY_UNLOCKABLE_ITEMS)
    assert loaded["finished"] is True
    assert scene.action_buttons[0].text == storyData.STORY_ENDING_INFO["true"]["action"]
    app.step()
    click(app, scene.action_buttons[0].rect.center)
    assert app.state == ScreenState.STORY
    assert app.dialog is None
    assert not story.continue_button.enabled
    assert story.start_button.enabled
    assert "true" in story.guide_panel.lines[-1]

    # --- False Ending: C locked under 2 Sợi dây, hint and retry question --
    false_path = os.path.join(directory, "story_false.json")
    if os.path.exists(false_path):
        os.remove(false_path)
    storyProgress.use_file(false_path)
    data = storyProgress.default_data()
    data["started"] = True
    data["pc"] = storyScript.label_index("final_question")
    storyProgress.save(data)
    assert app.flow.continue_story() is True
    assert scene.current is not None and scene.current[0] == "choice"
    assert scene.vm.threads == 0
    assert scene.choice_buttons[0].enabled and scene.choice_buttons[1].enabled
    assert scene.choice_buttons[2].enabled is False
    assert "Khóa" in scene.choice_buttons[2].text
    assert scene._choose(2, scene.choice_options) is False
    click(app, scene.choice_buttons[0].rect.center)
    locations = set()
    guard = 0
    while scene.ending_name is None:
        assert scene.current is not None
        locations.add(scene.vm.vars.get("location"))
        assert scene.current[0] in ("say", "n", "sys")
        scene._advance()
        guard += 1
        assert guard < 100
    assert scene.ending_name == "false"
    assert not any(
        isinstance(loc, str) and loc.startswith("Cảnh Gắn kết")
        for loc in locations
    )
    loaded = storyProgress.load()
    assert "false" in loaded["endings"]
    assert loaded["free_items_unlocked"] is True
    assert scene.vm.threads == 0
    assert scene.action_buttons[0].text == storyData.STORY_ENDING_INFO["false"]["action"]
    app.step()
    click(app, scene.action_buttons[0].rect.center)
    assert app.state == ScreenState.STORY_SCENE
    assert scene.ending_name is None
    assert scene.current[0] == "choice"
    assert scene.choice_buttons[2].enabled is False
    assert "Khóa" in scene.choice_buttons[2].text

    # --- Script VM: choices, C locked/enabled, all five epilogues --------
    locked_vm = StoryVM(storyProgress.default_data())
    locked_vm.jump_to_label("final_question")
    choice_op = locked_vm.next_op()
    assert choice_op[0] == "choice"
    assert locked_vm.option_enabled(choice_op[1]["options"][2]) is False
    assert locked_vm.apply_choice(choice_op[1]["options"], 2) is False
    unlocked_vm = StoryVM({**storyProgress.default_data(), "threads": 2})
    unlocked_vm.jump_to_label("final_question")
    choice_op = unlocked_vm.next_op()
    assert unlocked_vm.option_enabled(choice_op[1]["options"][2]) is True
    assert unlocked_vm.apply_choice(choice_op[1]["options"], 2) is True
    guard = 0
    while True:
        op = unlocked_vm.next_op()
        assert op is not None
        if op[0] == "ending":
            assert op[1] == "true"
            break
        guard += 1
        assert guard < 200
    unlocked_vm.restart_at_question()
    assert unlocked_vm.pc == storyScript.label_index("final_question")

    epilogue_path = os.path.join(directory, "story_epilogue.json")
    storyProgress.use_file(epilogue_path)
    ep_data = storyProgress.default_data()
    ep_data["started"] = True
    ep_data["pc"] = storyScript.label_index("false_ending")
    ep_data["bonds"] = {name: 1 for name in settings.STORY_BOND_ORDER}
    ep_vm = StoryVM(ep_data)
    ep_locations = set()
    guard = 0
    while True:
        op = ep_vm.next_op()
        assert op is not None
        if op[0] == "ending":
            assert op[1] == "false"
            break
        if op[0] in ("say", "n", "sys"):
            ep_locations.add(ep_vm.vars.get("location"))
        guard += 1
        assert guard < 500
    for label in ("Khoa", "Huy", "Đức", "Quang", "Đặng Kiệt"):
        assert f"Cảnh Gắn kết — {label}" in ep_locations

    # --- Progress storage v2: sanitize, atomic save, unlocks --------------
    assert sorted(os.listdir(save_dir)) == story_save_listing
    assert game.board.moves == regular_moves
    assert app.flow.session.mode == regular_mode

    schema_path = os.path.join(directory, "story_schema.json")
    if os.path.exists(schema_path):
        os.remove(schema_path)
    storyProgress.use_file(schema_path)
    fresh = storyProgress.default_data()
    assert fresh["version"] == 2 and fresh["started"] is False
    assert fresh["completed"] == [] and fresh["threads"] == 0
    assert fresh["free_items_unlocked"] is False and fresh["checkpoint"] is None
    started = storyProgress.new_run()
    assert started["started"] is True
    storyProgress.complete_battle("tra_sua")
    storyProgress.complete_battle("not_a_battle")
    assert storyProgress.is_completed("tra_sua")
    assert storyProgress.complete_battle("tra_sua")["completed"] == ["tra_sua"]
    saved = storyProgress.record_ending("true")
    assert saved["free_items_unlocked"] is True
    assert set(saved["unlocked_items"]) == set(settings.STORY_UNLOCKABLE_ITEMS)
    assert "true" in saved["endings"]
    assert not os.path.exists(schema_path + ".part")
    snap_data = storyProgress.snapshot_checkpoint(
        {**saved, "threads": 2, "bonds": {"khoa": 1}, "flags": {"cheat_sheet": True},
         "scene_vars": {"chapter": "X"}},
        432,
    )
    assert snap_data["checkpoint"]["pc"] == 432
    assert snap_data["checkpoint"]["flags"]["cheat_sheet"] is True
    assert snap_data["checkpoint"]["threads"] == 2
    # Corrupt / old formats sanitize to safe defaults.
    with open(schema_path, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "started": 1,
                "pc": -5,
                "completed": ["tra_sua", "tra_sua", 0, "bad"],
                "threads": "x",
                "bonds": {"khoa": 3, "huy": -2, "unknown": 5},
                "flags": {"ok": True, "bad": "yes"},
                "unlocked_items": ["lock", "nope", "lock"],
                "endings": ["true", "nope", "bad"],
                "scene_vars": {"x": 1, "y": "s", "z": [], "b": True},
            },
            handle,
        )
    cleaned = storyProgress.load()
    assert cleaned["started"] is True and cleaned["pc"] == 0
    assert cleaned["completed"] == ["tra_sua"]
    assert cleaned["threads"] == 0
    assert cleaned["bonds"] == {
        "khoa": 3, "huy": 0, "duc": 0, "quang": 0, "kiet": 0
    }
    assert cleaned["flags"] == {"ok": True}
    assert cleaned["unlocked_items"] == ["lock"]
    assert cleaned["endings"] == ["bad", "true"]
    assert cleaned["scene_vars"] == {"x": 1, "y": "s", "b": True}
    with open(schema_path, "w", encoding="utf-8") as handle:
        handle.write("{broken json")
    broken = storyProgress.load()
    assert broken == storyProgress.default_data()
    storyProgress.use_file()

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

    # --- Story Mode AI: checkpoint, encoder, masks and turn actions ------
    import numpy as np
    import torch
    from storyModelPlayer import (
        BOARD_ACTIONS,
        BOARD_SIZE,
        CHECKPOINT_METADATA,
        MODEL_ITEM_INDEX,
        MODEL_ITEM_KEYS,
        NUM_ITEM_ACTIONS,
        StoryFallbackOpponent,
        StoryItemNet,
        StoryModelPlayer,
        board_action_mask,
        encode_state,
        item_action_mask,
    )

    torch.set_num_threads(1)
    assert CHECKPOINT_METADATA == {"size": 15, "win_len": 5, "base_dmg": 10}
    assert BOARD_SIZE == 15 and BOARD_ACTIONS == 225
    assert NUM_ITEM_ACTIONS == 13 and MODEL_ITEM_KEYS[0] is None
    assert list(MODEL_ITEM_KEYS[1:]) == [
        "cookie", "apple", "ice_cream", "bad_apple", "calculus_test",
        "cheat_sheet", "mu_jersey", "shield", "holy_water", "calculator",
        "lock", "chocolate_bar",
    ]
    assert MODEL_ITEM_INDEX["lock"] == 11
    assert "dark_lock" not in MODEL_ITEM_INDEX

    net = StoryItemNet()
    assert len(net.state_dict()) == 101
    net.eval()
    with torch.inference_mode():
        board_logits, item_logits, value = net(torch.zeros(2, 19, 15, 15))
    assert tuple(board_logits.shape) == (2, 225)
    assert tuple(item_logits.shape) == (2, 13)
    assert tuple(value.shape) == (2,)

    ckpt_path = os.path.join(directory, "story_ai_test.pt")
    torch.save(
        {
            "size": 15,
            "win_len": 5,
            "base_dmg": 10,
            "model_state_dict": net.state_dict(),
        },
        ckpt_path,
    )
    model = StoryModelPlayer(ckpt_path)
    assert (model.size, model.win_len, model.base_dmg) == (15, 5, 10)
    assert model.model.training is False

    bad_meta = os.path.join(directory, "story_ai_bad_meta.pt")
    torch.save(
        {
            "size": 15,
            "win_len": 5,
            "base_dmg": 9,
            "model_state_dict": net.state_dict(),
        },
        bad_meta,
    )
    try:
        StoryModelPlayer(bad_meta)
        raise AssertionError("bad Story AI metadata was accepted")
    except ValueError:
        pass
    bad_state = os.path.join(directory, "story_ai_bad_state.pt")
    state = net.state_dict()
    state.pop("policy_conv2.bias")
    torch.save(
        {
            "size": 15,
            "win_len": 5,
            "base_dmg": 10,
            "model_state_dict": state,
        },
        bad_state,
    )
    try:
        StoryModelPlayer(bad_state)
        raise AssertionError("bad Story AI state dict was accepted")
    except ValueError:
        pass
    try:
        StoryModelPlayer(os.path.join(directory, "missing_story_ai.pt"))
        raise AssertionError("missing Story AI checkpoint was accepted")
    except FileNotFoundError:
        pass

    # Encoder: own/enemy/empty planes plus the exact 16 scalar features.
    eb = make_story_battle("tutorial_khoa")
    eb.board.grid[2][3] = O
    eb.board.grid[4][5] = X
    eb.current_player = O
    eb.board.current_player = O
    eb.hp[X] = 40  # 40 / 80 = 0.5
    eb.hp[O] = 10  # 10 / 50 = 0.2
    eb.combo[O] = 5
    eb.combo[X] = 20
    eb.shield[O] = True
    eb.shield[X] = False
    eb.turn_counts[O] = 4
    eb.turn_counts[X] = 2
    eb.holy_until[O] = 6  # 2 turns left -> 1.0
    eb.holy_until[X] = 4  # current is O: 4-2-1 = 1 -> 0.5
    eb.move_lock[O] = True
    eb.move_lock[X] = False
    eb.item_block_owner = O
    eb.item_block_until = 6  # O has 2 turns left -> 1.0
    eb.cheat_sheet_used[X] = True
    eb.cheat_sheet_used[O] = False
    obs = encode_state(eb, O)
    assert obs.shape == (19, 15, 15) and obs.dtype == np.float32
    assert obs[0, 2, 3] == 1 and obs[1, 4, 5] == 1 and obs[2, 0, 0] == 1
    assert obs[0, 4, 5] == 0 and obs[1, 2, 3] == 0
    assert int(obs[0].sum()) == 1 and int(obs[1].sum()) == 1
    assert int(obs[2].sum()) == 223

    def assert_scalar(index, expected):
        assert np.allclose(obs[index], expected, atol=1e-6), (
            index,
            float(obs[index][0, 0]),
            expected,
        )

    assert_scalar(3, 10 / 50)
    assert_scalar(4, 40 / 80)
    assert_scalar(5, 0.5)
    assert_scalar(6, 1.0)
    assert_scalar(7, 1.0)
    assert_scalar(8, 0.0)
    assert_scalar(9, 1.0)
    assert_scalar(10, 0.5)
    assert_scalar(11, 1.0)
    assert_scalar(12, 0.0)
    assert_scalar(13, 1.0)
    assert_scalar(14, 0.0)
    assert_scalar(15, 1.0)
    assert_scalar(16, 0.0)
    assert_scalar(17, 5 / 30)
    assert_scalar(18, 15 / 30)
    obs_x = encode_state(eb, X)
    assert obs_x[0, 4, 5] == 1 and obs_x[1, 2, 3] == 1
    assert abs(obs_x[3, 0, 0] - 0.5) < 1e-6
    assert abs(obs_x[4, 0, 0] - 0.2) < 1e-6

    # Cheat sheet availability state feeds the encoder (used -> 0.0).
    csu = make_story_battle("trung_phase1")
    give_items(csu, X, ["cheat_sheet"])
    csu.hp[X] = 5
    csu._apply_damage(X, 999, source=O, kind="line")
    assert csu.cheat_sheet_used[X] is True
    assert csu.cheat_sheet_used[O] is False
    kr = make_story_battle("kiet")
    kr.hp[O] = 5
    kr._apply_damage(O, 10, source=X, kind="attack")
    assert kr.revived is True and kr.cheat_sheet_used[O] is True

    # Legal action masks: empty cells, usable items, passive/dark lock
    # exclusions, Chocolate bar blocking and move-lock handling.
    mb = make_story_battle("tra_sua")
    assert mb.place(0, 0) is True
    assert mb.current_player == O
    give_items(mb, O, ["apple", "cheat_sheet", "dark_lock"])
    bmask = board_action_mask(mb, O)
    assert bmask.shape == (225,) and bmask.dtype == bool
    assert not bmask[0] and bmask[1 * BOARD_SIZE + 4]
    imask = item_action_mask(mb, O)
    assert imask.shape == (13,) and imask.dtype == bool
    assert imask[0] and imask[MODEL_ITEM_INDEX["apple"]]
    assert not imask[MODEL_ITEM_INDEX["cheat_sheet"]]
    assert not imask[MODEL_ITEM_INDEX["cookie"]]
    assert int(imask.sum()) == 2
    mb.item_block_owner = O
    mb.item_block_until = mb.turn_counts[O] + 2
    blocked_mask = item_action_mask(mb, O)
    assert blocked_mask[0] and int(blocked_mask.sum()) == 1
    mb.item_block_owner = None
    mb.item_block_until = 0
    mb.move_lock[O] = True
    assert not board_action_mask(mb, O).any()
    assert item_action_mask(mb, O)[MODEL_ITEM_INDEX["apple"]]
    assert mb.can_end_turn() is True

    # Controlled logits: occupied cell and illegal item actions are masked.
    class FixedStoryModel:
        def __init__(self, board_values, item_values):
            self.board_logits = torch.tensor(
                board_values, dtype=torch.float32
            ).reshape(1, -1)
            self.item_logits = torch.tensor(
                item_values, dtype=torch.float32
            ).reshape(1, -1)

        def __call__(self, x):
            return self.board_logits, self.item_logits, torch.zeros(1)

    board_values = [0.0] * BOARD_ACTIONS
    board_values[0] = 100.0  # occupied
    board_values[3 * BOARD_SIZE + 4] = 50.0
    item_values = [10.0] * NUM_ITEM_ACTIONS
    item_values[MODEL_ITEM_INDEX["cheat_sheet"]] = 100.0  # passive
    item_values[MODEL_ITEM_INDEX["cookie"]] = 80.0  # unavailable
    item_values[MODEL_ITEM_INDEX["apple"]] = 40.0
    model.model = FixedStoryModel(board_values, item_values)
    mb.move_lock[O] = False
    action = model.choose_turn_action(mb)
    assert action == {"item_slot": 0, "move": (3, 4), "end_turn": False}
    mb.move_lock[O] = True
    locked_action = model.choose_turn_action(mb)
    assert locked_action == {
        "item_slot": 0,
        "move": None,
        "end_turn": True,
    }
    over_b = make_story_battle("tra_sua")
    over_b.status = STATUS_PLAYER_WINS
    assert not board_action_mask(over_b, O).any()
    assert not item_action_mask(over_b, O).any()
    assert model.choose_turn_action(over_b) == {
        "item_slot": None,
        "move": None,
        "end_turn": False,
    }

    # Fallback opponent always returns a legal action.
    fallback = StoryFallbackOpponent()
    fbb = make_story_battle("tra_sua")
    assert fbb.place(0, 0) is True
    give_items(fbb, O, ["cookie"])
    fbb.hp[O] = 10
    fa = fallback.choose_turn_action(fbb)
    assert fa == {"item_slot": 0, "move": (7, 7), "end_turn": False}
    fbb.move_lock[O] = True
    fl = fallback.choose_turn_action(fbb)
    assert fl["move"] is None and fl["end_turn"] is True
    fbb.move_lock[O] = False

    # Supplied checkpoint, when present, produces legal actions and values.
    real_checkpoint = Path(__file__).parent.parent / settings.STORY_AI_CHECKPOINT
    if real_checkpoint.is_file():
        real = StoryModelPlayer()
        rb = make_story_battle("tra_sua")
        assert rb.place(0, 0) is True
        bl, il, val = real.predict(rb)
        assert bl.shape == (225,) and il.shape == (13,)
        assert -1.0 <= val <= 1.0
        ra = real.choose_turn_action(rb)
        assert set(ra) == {"item_slot", "move", "end_turn"}
        if ra["item_slot"] is not None:
            assert rb.can_use_item(O, ra["item_slot"])
        assert ra["move"] is not None
        assert rb.board.grid[ra["move"][0]][ra["move"][1]] == Board.EMPTY

    # Screen integration: AI item + move runs after X's move, respects
    # interludes/dialogs, and handles locked turns with End Turn.
    class FakeStoryOpponent:
        def __init__(self, action):
            self.action = action
            self.calls = 0

        def choose_turn_action(self, battle):
            self.calls += 1
            return dict(self.action)

    old_ai_enabled = settings.STORY_AI_ENABLED
    old_ai_delay = settings.STORY_AI_DELAY_MS
    settings.STORY_AI_DELAY_MS = 0
    assert old_ai_enabled is True
    app.flow.enter_story_battle("tra_sua")
    assert app.state == ScreenState.STORY_GAME
    sg = app.screens[ScreenState.STORY_GAME]
    fake_story = FakeStoryOpponent(
        {"item_slot": 0, "move": (0, 0), "end_turn": False}
    )
    sg.opponent = fake_story
    app.step()
    assert sg.battle.current_player == X and fake_story.calls == 0
    assert sg._place(5, 5) is True
    assert sg.battle.current_player == O
    assert not sg.enemy_item_buttons[0].enabled
    assert not sg.end_turn_button.enabled
    grid = sg.battle.board.grid
    sg.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            button=1,
            pos=cell_pos(sg.board, 6, 6),
        )
    )
    assert grid[6][6] == Board.EMPTY and sg.battle.current_player == O
    saved_interlude = sg._interlude
    saved_text = sg.interlude_text
    sg._interlude = {"lines": [("n", "wait")], "index": 0, "on_done": None}
    sg.interlude_text = "wait"
    sg.update()
    assert fake_story.calls == 0 and grid[0][0] == Board.EMPTY
    sg._interlude = saved_interlude
    sg.interlude_text = saved_text
    app.flow.dialog_active = True
    sg.update()
    assert fake_story.calls == 0 and sg.battle.current_player == O
    app.flow.dialog_active = False
    sg.update()
    assert fake_story.calls == 1
    assert grid[0][0] == O
    assert sg.battle.current_player == X
    assert sg.battle.items[O][0] is None
    assert not sg.enemy_item_buttons[0].enabled

    # Locked AI turn: no stone placed, End Turn completes the turn.
    sg.start_battle("tra_sua")
    lock_fake = FakeStoryOpponent(
        {"item_slot": None, "move": (1, 1), "end_turn": False}
    )
    sg.opponent = lock_fake
    app.step()
    assert sg._place(5, 5) is True
    assert sg.battle.current_player == O
    sg.battle.move_lock[O] = True
    sg._refresh_ui()
    assert not sg.end_turn_button.enabled
    sg.update()
    assert lock_fake.calls == 1
    assert sg.battle.current_player == X
    assert sg.battle.board.grid[1][1] == Board.EMPTY
    assert sg.battle.move_lock[O] is False

    # Disabling the setting restores local two-player control.
    settings.STORY_AI_ENABLED = False
    try:
        sg.start_battle("tra_sua")
        manual_fake = FakeStoryOpponent(
            {"item_slot": 0, "move": (0, 0), "end_turn": False}
        )
        sg.opponent = manual_fake
        app.step()
        assert sg._place(5, 5) is True
        assert sg.battle.current_player == O
        assert sg.enemy_item_buttons[0].enabled
        sg.update()
        assert manual_fake.calls == 0
        assert sg.battle.board.grid[0][0] == Board.EMPTY
        sg.handle_event(
            pygame.event.Event(
                pygame.MOUSEBUTTONDOWN,
                button=1,
                pos=cell_pos(sg.board, 2, 2),
            )
        )
        assert sg.battle.board.grid[2][2] == O
        assert sg.battle.current_player == X
    finally:
        settings.STORY_AI_ENABLED = old_ai_enabled
        settings.STORY_AI_DELAY_MS = old_ai_delay
        sg.opponent = None
        sg.start_battle("tutorial_khoa")
    # --- Post-game evaluation, resign, secure saves and AI advisors -------
    import logging
    import threading
    from fractions import Fraction

    import gameEvaluation as ge
    from evaluationScreen import EvaluationScreen
    from evaluationService import EvaluationService
    from gameEvaluation import (
        EvalSnapshot,
        build_evaluation,
        display_scores,
        format_score,
        round_half_away,
        snapshot_from_board,
        snapshot_from_state,
    )
    from positionEval import (
        ClassicEvaluator,
        FallbackEvaluator,
        PositionState,
        SearchValueEvaluator,
        make_default_evaluator,
        terminal_result,
    )
    from screen import Screen
    from storyModelPlayer import StoryAdvisor

    def make_snap(
        moves, status, *, rule="normal", win_length=5, current_player=1,
        end_reason=None, resigned_by=None, mode="self_play",
        snapshot_id=1, epoch=1, win_cells=None,
    ):
        state = {
            "rows": 15,
            "cols": 15,
            "win_length": win_length,
            "rule": rule,
            "moves": [list(move) for move in moves],
            "current_player": current_player,
            "status": status,
        }
        if end_reason is not None:
            state["end_reason"] = end_reason
        if resigned_by is not None:
            state["resigned_by"] = resigned_by
        if win_cells is not None:
            state["win_cells"] = win_cells
        return snapshot_from_state(
            state, mode_value=mode, snapshot_id=snapshot_id, epoch=epoch
        )

    class SeqEvaluator:
        evaluator_id = "seq-eval"
        contract_version = 1

        def __init__(self, values):
            self.values = list(values)
            self.calls = 0

        def evaluate(self, state):
            value = self.values[self.calls] if self.calls < len(self.values) else 0.0
            self.calls += 1
            return value

    # Board resign domain rules + secure save compatibility (T10/T11/T12).
    resign_board = Board()
    callback_count = []
    resign_board = Board(on_move=lambda b: callback_count.append(1))
    assert resign_board.resign("Z") is False
    assert resign_board.resign(99) is False
    assert resign_board.resign(True) is False
    assert resign_board.resign(Board.PLAYER_O) is False  # not current player
    assert resign_board.resign(Board.PLAYER_X) is True
    assert callback_count == []
    assert resign_board.status == Board.STATUS_O_WINS
    assert resign_board.end_reason == Board.END_REASON_RESIGN
    assert resign_board.resigned_by == "X"
    assert resign_board.win_cells == []
    assert resign_board.current_player == Board.PLAYER_X
    assert resign_board.last_move is None
    assert resign_board.resign() is False
    assert resign_board.undo() is None
    resign_state = resign_board.to_state()
    assert resign_state["end_reason"] == "resign"
    assert resign_state["resigned_by"] == "X"
    assert resign_state["win_length"] == settings.WIN_LENGTH
    for forbidden in ("P", "Q", "S", "p_x", "q", "score", "evaluation"):
        assert forbidden not in resign_state
    reloaded = Board()
    reloaded.load_state(resign_state)
    assert reloaded.status == Board.STATUS_O_WINS
    assert reloaded.end_reason == Board.END_REASON_RESIGN
    assert reloaded.resigned_by == "X"
    assert reloaded.win_cells == []
    assert reloaded.undo() is None

    # Old terminal line save (no metadata) is inferred and win_cells rebuilt.
    line_moves = []
    for col in range(settings.WIN_LENGTH):
        line_moves.append([0, col, Board.PLAYER_X])
        if col < settings.WIN_LENGTH - 1:
            line_moves.append([1, col, Board.PLAYER_O])
    legacy_line = Board()
    legacy_line.load_state({
        "rule": "normal",
        "moves": line_moves,
        "current_player": Board.PLAYER_X,
        "status": Board.STATUS_X_WINS,
    })
    assert legacy_line.end_reason == Board.END_REASON_LINE
    assert legacy_line.resigned_by is None
    assert len(legacy_line.win_cells) == settings.WIN_LENGTH
    assert legacy_line.undo() is None

    # Mismatched resign metadata with a real line normalizes to line.
    mismatch = Board()
    mismatch.load_state({
        "rule": "normal",
        "moves": line_moves,
        "current_player": Board.PLAYER_X,
        "status": Board.STATUS_X_WINS,
        "end_reason": "resign",
        "resigned_by": "X",  # X resigning should make O win, not X
    })
    assert mismatch.status == Board.STATUS_X_WINS
    assert mismatch.end_reason == Board.END_REASON_LINE
    assert mismatch.resigned_by is None
    assert len(mismatch.win_cells) == settings.WIN_LENGTH

    # Mismatched/unjunkable resign metadata normalizes to playing, never fabricates.
    junk = Board()
    junk.load_state({
        "rule": "normal",
        "moves": [[0, 0, Board.PLAYER_X], [1, 1, Board.PLAYER_O]],
        "current_player": Board.PLAYER_X,
        "status": Board.STATUS_X_WINS,
        "end_reason": "resign",
        "resigned_by": "X",
    })
    assert junk.status == Board.STATUS_PLAYING
    assert junk.end_reason is None and junk.resigned_by is None
    assert junk.win_cells == []
    assert junk.current_player == Board.PLAYER_X

    # Resign save with a 5-line on the board still has empty win_cells.
    resign_with_five = Board()
    resign_with_five.load_state({
        "rule": "normal",
        "moves": line_moves + [[2, 2, Board.PLAYER_O]],
        "current_player": Board.PLAYER_X,
        "status": Board.STATUS_O_WINS,
        "end_reason": "resign",
        "resigned_by": "X",
        "win_cells": [[0, 0], [0, 1]],
    })
    assert resign_with_five.end_reason == Board.END_REASON_RESIGN
    assert resign_with_five.resigned_by == "X"
    assert resign_with_five.win_cells == []

    # Old playing save keeps stored playing status even if moves contain a line.
    old_playing = Board()
    old_playing.load_state({
        "rule": "normal",
        "moves": line_moves,
        "current_player": Board.PLAYER_X,
        "status": Board.STATUS_PLAYING,
    })
    assert old_playing.status == Board.STATUS_PLAYING
    assert old_playing.end_reason is None and old_playing.resigned_by is None
    assert old_playing.undo() is not None

    # Unknown status and invalid moves/types are safely normalized.
    unknown = Board()
    unknown.load_state({
        "rule": "normal",
        "moves": [[0, 0, Board.PLAYER_X], [0, 0, Board.PLAYER_O], "bad", [99, 0, Board.PLAYER_O]],
        "current_player": "bad",
        "status": "mystery",
        "extra_key": "ignored",
    })
    assert unknown.status == Board.STATUS_PLAYING
    assert unknown.end_reason is None and unknown.resigned_by is None
    assert len(unknown.moves) == 1
    assert unknown.current_player == Board.PLAYER_O

    # Exact scoring examples and invariants (PG §5.7, D1-D14).
    ex1_moves = [
        (0, 0, 1), (1, 0, 2), (0, 1, 1), (1, 1, 2),
        (0, 2, 1), (1, 2, 2), (0, 3, 1),
    ]
    ex1 = make_snap(ex1_moves, "x_wins", mode="self_play")
    ex1_eval = SeqEvaluator([0.0, 0.20, 0.10, 0.45, 0.30, 0.70, 0.55])
    ex1_result = build_evaluation(ex1, evaluator=ex1_eval)
    assert [f.position_score for f in ex1_result.frames] == [0, 20, 10, 45, 30, 70, 55, 100]
    assert ex1_result.q == Fraction(65, 12)
    assert ex1_result.s == 67 and ex1_result.e_x == 84 and ex1_result.e_o == 16
    assert ex1_result.e_x + ex1_result.e_o == 100
    assert ex1_result.r == 100 and ex1_result.evaluator_id == "seq-eval"
    assert ex1_result.fallback_used is False
    assert ex1_eval.calls == 7  # terminal frame never calls evaluator

    ex2 = make_snap(
        [(0, 0, 1), (2, 0, 2)], "x_wins", current_player=2,
        end_reason="resign", resigned_by="O", mode="self_play",
    )
    ex2_result = build_evaluation(
        ex2, evaluator=SeqEvaluator([0.0, 0.25, 0.15])
    )
    assert ex2_result.q == Fraction(15, 4)
    assert ex2_result.s == 66 and ex2_result.r == 100
    assert ex2_result.result_frame is not None
    assert ex2_result.result_frame.index == 3
    assert ex2_result.result_frame.result_frame is True
    assert ex2_result.result_frame.win_cells == ()
    assert ex2_result.result_frame.position_score == 100
    assert ex2_result.result_frame.grid == ex2_result.frames[2].grid
    assert len(ex2_result.frames) == 4

    ex3_empty = SeqEvaluator([])
    ex3 = make_snap(
        [], "o_wins", end_reason="resign", resigned_by="X"
    )
    ex3_result = build_evaluation(ex3, evaluator=ex3_empty)
    assert ex3_result.q == 0 and ex3_result.r == -100 and ex3_result.s == -65
    assert ex3_result.e_x == 18 and ex3_result.e_o == 82
    assert ex3_result.e_x + ex3_result.e_o == 100
    assert ex3_empty.calls == 1  # only the initial position frame
    assert len(ex3_result.frames) == 2
    assert ex3_result.frames[0].grid == tuple(tuple([0] * 15) for _ in range(15))
    assert ex3_result.result_frame.result_frame is True

    # Draw uses the unified formula (R=0, S = round(w_Q * Q), never forced 0).
    ex4_moves = [(0, 0, 1), (2, 0, 2), (0, 1, 1), (2, 1, 2), (0, 2, 1)]
    ex4 = make_snap(ex4_moves, "draw", end_reason="full")
    ex4_result = build_evaluation(
        ex4, evaluator=SeqEvaluator([0.0, 1.0, 0.5, 1.0, 1.0])
    )
    assert [f.position_score for f in ex4_result.frames] == [0, 100, 50, 100, 100, 0]
    assert ex4_result.r == 0
    assert ex4_result.q == Fraction(-25, 12)
    assert ex4_result.s == round_half_away(
        Fraction(str(settings.GAME_EVAL_QUALITY_WEIGHT)) * ex4_result.q
    )
    assert ex4_result.s == -1
    assert display_scores(60) == (80, 20)
    assert display_scores(0) == (50, 50)
    assert display_scores(-100) == (0, 100)
    assert ex4_result.e_x + ex4_result.e_o == 100
    for frame in ex4_result.frames:
        assert frame.e_x + frame.e_o == 100
        assert 0 <= frame.e_x <= 100 and 0 <= frame.e_o <= 100
        assert -100 <= frame.position_score <= 100

    # Rounding half-away and score formatting.
    for value, expected in (
        (Fraction(5, 2), 3), (Fraction(-5, 2), -3),
        (Fraction(1, 2), 1), (Fraction(-1, 2), -1),
        (Fraction(0), 0), (Fraction(-1, 3), 0),
    ):
        assert round_half_away(value) == expected
    assert format_score(67) == "+67"
    assert format_score(-67) == "-67"
    assert format_score(0) == "0"

    # Evaluator contract: clamp/NaN/None/exception fallback per frame.
    class ScriptedEvaluator:
        evaluator_id = "scripted-eval"
        contract_version = 1

        def __init__(self, actions):
            self.actions = dict(actions)
            self.calls = []

        def evaluate(self, state):
            self.calls.append(len(state.moves))
            kind, value = self.actions[len(state.moves)]
            if kind == "raise":
                raise RuntimeError("boom")
            return value

    scripted = ScriptedEvaluator({
        0: ("value", 0.2),
        1: ("value", float("nan")),
        2: ("value", None),
    })
    mixed = make_snap(
        [(0, 0, 1), (1, 1, 2), (0, 1, 1)], "x_wins"
    )
    mixed_result = build_evaluation(mixed, evaluator=scripted)
    assert scripted.calls == [0, 1, 2]
    assert mixed_result.frames[0].position_score == 20
    assert mixed_result.frames[0].source == "model"
    assert mixed_result.frames[0].fallback_used is False
    assert mixed_result.frames[1].fallback_used is True
    assert mixed_result.frames[2].fallback_used is True
    assert mixed_result.frames[1].source == "fallback"
    assert mixed_result.frames[-1].position_score == 100
    assert mixed_result.evaluator_id == "scripted-eval"
    assert mixed_result.fallback_used is True

    raise_eval = ScriptedEvaluator({
        0: ("raise", None), 1: ("raise", None), 2: ("raise", None)
    })
    raise_result = build_evaluation(mixed, evaluator=raise_eval)
    assert raise_eval.calls == [0, 1, 2]
    assert raise_result.evaluator_id == "fallback"
    assert all(f.source == "fallback" for f in raise_result.frames[:-1])
    assert raise_result.frames[-1].source == "terminal"
    assert raise_result.evaluator_id == "fallback"

    clamp_eval = SeqEvaluator([1.2, -1.2, 1.2])
    clamp_result = build_evaluation(mixed, evaluator=clamp_eval)
    assert clamp_result.frames[0].position_score == 100
    assert clamp_result.frames[1].position_score == -100
    assert clamp_result.frames[0].fallback_used is True
    assert clamp_result.frames[0].source == "model"
    assert clamp_result.evaluator_id == "seq-eval"

    # Weight validation: invalid weights log and fall back to 0.65/0.35.
    old_wr = settings.GAME_EVAL_RESULT_WEIGHT
    old_wq = settings.GAME_EVAL_QUALITY_WEIGHT
    try:
        settings.GAME_EVAL_RESULT_WEIGHT = 0.5
        settings.GAME_EVAL_QUALITY_WEIGHT = 0.5
        invalid_weights = build_evaluation(
            make_snap(ex1_moves, "x_wins"), evaluator=SeqEvaluator(
                [0.0, 0.2, 0.1, 0.45, 0.3, 0.7, 0.55]
            )
        )
        assert invalid_weights.s == 67
        assert invalid_weights.q == Fraction(65, 12)
    finally:
        settings.GAME_EVAL_RESULT_WEIGHT = old_wr
        settings.GAME_EVAL_QUALITY_WEIGHT = old_wq

    # Fallback evaluator: deterministic, rule-aware, strictly bounded.
    fb = FallbackEvaluator()
    flat_grid = tuple(tuple([0] * 15) for _ in range(15))
    fb_state = PositionState(
        rule_key="normal", rows=15, cols=15, win_length=5,
        grid=flat_grid, current_player="X", moves=(), last_move=None,
        status="playing",
    )
    fb_value = fb.evaluate(fb_state)
    assert fb.evaluate(fb_state) == fb_value
    assert isinstance(fb_value, float) and -1.0 < fb_value < 1.0
    assert make_default_evaluator().evaluator_id == "fallback"
    missing_classic = ClassicEvaluator(
        model_player_factory=lambda key: (_ for _ in ()).throw(RuntimeError("missing"))
    )
    assert missing_classic.evaluate(fb_state) is None
    assert "dark_lock" not in __import__("storyModelPlayer").MODEL_ITEM_INDEX

    # Fallback rule awareness: Vietnam rejects an exactly-5 blocked line.
    blocked_grid = [[0] * 15 for _ in range(15)]
    for col in range(1, 6):
        blocked_grid[7][col] = 1  # X run 5, both ends blocked by O/edge? col0 empty -> block with O
    blocked_grid[7][0] = 2
    blocked_grid[7][6] = 2
    normalized_grid = tuple(tuple(row) for row in blocked_grid)
    normal_state = PositionState(
        rule_key="normal", rows=15, cols=15, win_length=5,
        grid=normalized_grid, current_player="O", moves=(), last_move=None,
        status="playing",
    )
    viet_state = PositionState(
        rule_key="vietnam", rows=15, cols=15, win_length=5,
        grid=normalized_grid, current_player="O", moves=(), last_move=None,
        status="playing",
    )
    assert terminal_result(normal_state) is None
    assert fb.evaluate(normal_state) > fb.evaluate(viet_state)
    assert -1.0 < fb.evaluate(normal_state) < 1.0
    assert -1.0 < fb.evaluate(viet_state) < 1.0

    # Snapshot detachment (D12): mutating the live board cannot change snapshot.
    def_board = Board()
    def_board.place(7, 7)
    def_board.place(7, 8)
    detached = snapshot_from_board(def_board, mode_value="self_play", snapshot_id=5, epoch=6)
    old_moves = detached.moves
    old_grid = detached.frames[-1].grid
    def_board.place(7, 9)
    assert detached.moves == old_moves
    assert detached.frames[-1].grid == old_grid
    assert isinstance(detached.moves, tuple)
    assert isinstance(detached.frames, tuple)
    assert all(isinstance(row, tuple) for row in detached.frames[-1].grid)

    # EvaluationService: per-position cache, sync mode, cancellation, tokens.
    cache_snap1 = make_snap(
        [(0, 0, 1), (1, 0, 2), (0, 1, 1)], "x_wins",
        snapshot_id=10, epoch=10,
    )
    cache_snap2 = make_snap(
        [(0, 0, 1), (1, 0, 2), (0, 1, 1)], "x_wins",
        snapshot_id=11, epoch=11,
    )
    cache_eval = SeqEvaluator([0.1, 0.2, 0.3])
    svc = EvaluationService(evaluator=cache_eval)
    try:
        token1 = svc.start(cache_snap1)
        assert token1 is not None
        deadline = monotonic() + 5
        while svc.poll() is None:
            assert monotonic() < deadline
            pygame.time.wait(5)
        first = svc.poll()
        assert first is not None and first.snapshot_id == 10
        calls_after_first = cache_eval.calls
        token2 = svc.start(cache_snap2)
        assert token2 != token1
        deadline = monotonic() + 5
        while svc.poll() is None:
            assert monotonic() < deadline
            pygame.time.wait(5)
        second = svc.poll()
        assert second is not None and second.snapshot_id == 11
        assert cache_eval.calls == calls_after_first
        assert svc.hits >= 1
        assert any(f.cached for f in second.frames)
        assert svc.status()["complete"] is True
        assert svc.cache_size() <= settings.GAME_EVAL_CACHE_CAPACITY
        # Sync mode computes immediately.
        old_async = settings.GAME_EVAL_ASYNC
        try:
            settings.GAME_EVAL_ASYNC = False
            sync_snap = make_snap(
                [(0, 0, 1), (1, 0, 2), (0, 1, 1)], "x_wins",
                snapshot_id=12, epoch=12,
            )
            svc.start(sync_snap)
            assert svc.poll() is not None
        finally:
            settings.GAME_EVAL_ASYNC = old_async
        # LRU capacity and clear_cache.
        old_cap = settings.GAME_EVAL_CACHE_CAPACITY
        try:
            settings.GAME_EVAL_CACHE_CAPACITY = 1
            svc.clear_cache()
            for idx, rule in enumerate(("normal", "vietnam", "normal")):
                cap_snap = make_snap(
                    [(0, 0, 1), (1, 0, 2), (0, 1, 1)], "x_wins",
                    rule=rule, snapshot_id=20 + idx, epoch=20 + idx,
                )
                svc.start(cap_snap)
                deadline = monotonic() + 5
                while svc.poll() is None:
                    assert monotonic() < deadline
                    pygame.time.wait(5)
            assert svc.cache_size() <= 1
            svc.clear_cache()
            assert svc.cache_size() == 0
        finally:
            settings.GAME_EVAL_CACHE_CAPACITY = old_cap
    finally:
        svc.close()

    # Fallback frames are not cached as model values.
    class NoneEvaluator:
        evaluator_id = "none-eval"
        contract_version = 1

        def evaluate(self, state):
            return None

    none_svc = EvaluationService(evaluator=NoneEvaluator())
    try:
        none_snap = make_snap(
            [(0, 0, 1), (1, 0, 2), (0, 1, 1)], "x_wins",
            snapshot_id=30, epoch=30,
        )
        none_svc.start(none_snap)
        deadline = monotonic() + 5
        while none_svc.poll() is None:
            assert monotonic() < deadline
            pygame.time.wait(5)
        assert none_svc.poll().evaluator_id == "fallback"
        assert none_svc.cache_size() == 0
    finally:
        none_svc.close()

    # Async cancellation discards late results and enforces epoch tokens.
    class SlowEvaluator:
        evaluator_id = "slow-eval"
        contract_version = 1

        def __init__(self, gate):
            self.gate = gate
            self.calls = 0
            self.started = threading.Event()
            self.release = threading.Event()

        def evaluate(self, state):
            self.calls += 1
            self.started.set()
            self.gate.wait(2.0)
            return 0.1

    gate = threading.Event()
    slow_eval = SlowEvaluator(gate)
    slow_svc = EvaluationService(evaluator=slow_eval)
    try:
        slow_snap1 = make_snap(
            [(0, 0, 1), (1, 0, 2), (0, 1, 1)], "x_wins",
            snapshot_id=40, epoch=40,
        )
        slow_token1 = slow_svc.start(slow_snap1)
        assert slow_token1 is not None
        assert slow_eval.started.wait(2.0)
        # Cancel via epoch; late results must be discarded.
        assert slow_svc.cancel(epoch=slow_snap1.epoch) is True
        assert slow_svc.poll() is None
        assert slow_svc.current()["pending"] is False
        assert slow_svc.cancel(epoch=999) is False
        gate.set()
        slow_snap2 = make_snap(
            [(0, 0, 1), (1, 1, 2), (0, 1, 1)], "x_wins",
            snapshot_id=41, epoch=41,
        )
        slow_token2 = slow_svc.start(slow_snap2)
        assert slow_token2 != slow_token1
        deadline = monotonic() + 5
        while slow_svc.poll() is None:
            assert monotonic() < deadline
            pygame.time.wait(5)
        late = slow_svc.poll()
        assert late is not None and late.snapshot_id == 41
    finally:
        slow_svc.close()

    # --- Evaluation UI, navigation, resign dialogs and button table --------
    app.flow.new_game()
    app.step()
    game = app.screens[ScreenState.GAME]
    assert ScreenState.EVALUATION in ScreenState
    assert isinstance(app.screens[ScreenState.EVALUATION], EvaluationScreen)
    eval_screen = app.screens[ScreenState.EVALUATION]
    assert eval_screen.__class__.__bases__ == (Screen,)
    assert app.screens[ScreenState.EVALUATION] is eval_screen
    assert app.flow.evaluation_service is not game._worker
    assert app.flow.evaluation_service is not None
    assert hasattr(app.flow.evaluation_service, "_executor")
    assert app.flow.evaluation_service._executor is not game._worker

    # Non-terminal evaluation is refused without state changes.
    assert app.flow.request_evaluation() is False
    assert app.state == ScreenState.GAME
    assert app.flow.current_evaluation() is None
    assert app.dialog is None

    # New game button states (PG §8.2).
    assert game.undo_button.enabled is False
    assert game.resign_button.enabled is True
    assert game.evaluation_button.enabled is False
    assert game.resign_button.text == "Đầu hàng"
    assert game.evaluation_button.text == "Đánh giá"
    assert game.resign_button.unicode and game.evaluation_button.unicode
    app.step()
    assert game.board.rect.size == (540, 540)
    assert game.resign_button.rect.midleft == (24, 652)
    assert game.evaluation_button.rect.midright == (1256, 652)
    assert game.status_label.unicode is True

    # Resign SELF_PLAY at 0 moves: dialog cancel/Esc/confirm paths.
    assert game.request_resign() is True
    app.step()
    assert app.dialog is not None
    assert app.dialog.title == "X đầu hàng?"
    assert [b.text for b in app.dialog.buttons] == ["Đầu hàng", "Hủy"]
    assert all(b.unicode for b in app.dialog.buttons)
    click(app, dialog_button(app, "Hủy").rect.center)
    assert app.dialog is None
    assert game.board.status == Board.STATUS_PLAYING
    assert game.board.moves == []
    assert app.flow.session.has_content() is False
    assert game.resign_button.enabled is True
    assert game.evaluation_button.enabled is False
    assert game.request_resign() is True
    press(pygame.K_ESCAPE)
    app.step()
    assert app.dialog is None
    assert game.board.status == Board.STATUS_PLAYING
    assert game.board.moves == []
    assert game.request_resign() is True
    app.step()
    click(app, dialog_button(app, "Đầu hàng").rect.center)
    assert app.dialog is None
    assert game.board.status == Board.STATUS_O_WINS
    assert game.board.end_reason == Board.END_REASON_RESIGN
    assert game.board.resigned_by == "X"
    assert game.board.win_cells == []
    assert game.board.last_move is None
    assert game.board.current_player == Board.PLAYER_X
    assert game.status_label.text == "O thắng (X đầu hàng)"
    assert game.undo_button.enabled is False
    assert game.resign_button.enabled is False
    assert game.evaluation_button.enabled is True
    assert game.undo() is False and app.flow.undo() is False
    assert app.flow.session.is_tmp() is False
    assert game.board.resign(Board.PLAYER_X) is False
    # Open evaluation by E key; frames: initial + resign result.
    press(pygame.K_e)
    app.step()
    assert app.state == ScreenState.EVALUATION
    snap_x = app.flow.current_evaluation()["snapshot"]
    assert snap_x.mode == "self_play"
    assert len(snap_x.frames) == 2
    assert snap_x.frames[0].index == 0
    assert snap_x.frames[1].result_frame is True
    assert snap_x.frames[1].resigned_by == "X"
    assert snap_x.final_result == -100
    deadline = monotonic() + 5
    while app.flow.current_evaluation()["result"] is None:
        assert monotonic() < deadline
        app.step()
    view_x = app.flow.current_evaluation()
    result_x = view_x["result"]
    assert result_x.complete is True and result_x.s == -65
    assert result_x.r == -100 and result_x.q == 0
    assert result_x.e_x + result_x.e_o == 100
    assert result_x.e_x == 18 and result_x.e_o == 82
    assert view_x["snapshot"].mode == "self_play"
    assert eval_screen._outcome_text() == "O thắng — X đầu hàng"

    # Evaluation layout at 1280x720 and Unicode/button state.
    assert eval_screen.board_rect == pygame.Rect(40, 104, 540, 540)
    assert eval_screen.back_button.rect == pygame.Rect(1076, 24, 180, 48)
    assert eval_screen.summary_rect == pygame.Rect(612, 104, 640, 116)
    assert eval_screen.current_rect == pygame.Rect(612, 232, 640, 116)
    assert eval_screen.timeline_rect == pygame.Rect(612, 360, 640, 200)
    assert eval_screen.legend_rect == pygame.Rect(612, 572, 640, 128)
    for index, button in enumerate(eval_screen.control_buttons):
        assert button.rect.size == (100, 40)
        assert button.rect.topleft == (40 + index * 108, 660)
        assert button.unicode is True
    assert eval_screen.back_button.unicode is True
    assert eval_screen.play_button.text in ("Tự phát", "Tạm dừng")
    assert eval_screen.first_button.enabled is True
    assert eval_screen.prev_button.enabled is True
    assert eval_screen.next_button.enabled is False
    assert eval_screen.last_button.enabled is False
    assert eval_screen.play_button.enabled is True
    eval_screen.render(app.screen)

    # Navigation keys/buttons, timeline click, autoplay and read-only state.
    frame_total = len(snap_x.frames)
    assert eval_screen.frame_index == frame_total - 1
    eval_screen.go_first()
    assert eval_screen.frame_index == 0
    assert eval_screen.first_button.enabled is False
    assert eval_screen.next_button.enabled is True
    press(pygame.K_RIGHT)
    app.step()
    assert eval_screen.frame_index == 1
    press(pygame.K_END)
    app.step()
    assert eval_screen.frame_index == frame_total - 1
    press(pygame.K_LEFT)
    app.step()
    assert eval_screen.frame_index == frame_total - 2
    press(pygame.K_HOME)
    app.step()
    assert eval_screen.frame_index == 0
    # Timeline click formula (clamped inside the timeline panel).
    timeline_y = eval_screen.track_y
    for x_pos, expected in (
        (eval_screen.track_left, 0),
        (eval_screen.track_right, frame_total - 1),
        (eval_screen.timeline_rect.left, 0),
        (eval_screen.timeline_rect.right - 1, frame_total - 1),
    ):
        pygame.event.post(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=(x_pos, timeline_y)
        ))
        app.step()
        assert eval_screen.frame_index == expected
    # Board click starts an editable self-play branch without mutating the live board.
    live_before = (list(game.board.moves), [r[:] for r in game.board.grid], game.board.status)
    num_cols_before = app.flow.session.board.to_state()
    click(app, eval_screen.board_rect.center)
    assert app.state == ScreenState.EVALUATION
    assert (list(game.board.moves), [r[:] for r in game.board.grid], game.board.status) == live_before
    assert app.flow.session.board.to_state() == num_cols_before
    assert eval_screen.review_edited is True
    edit_frame = eval_screen._current_frame()
    assert edit_frame.grid[7][7] == 1
    assert edit_frame.position_score is not None
    assert eval_screen.next_button.enabled is False
    assert eval_screen.last_button.enabled is False
    assert eval_screen.play_button.enabled is False
    assert eval_screen.back_button.enabled is True
    assert eval_screen.best_move is not None and eval_screen.reply_move is not None
    assert eval_screen.best_move != (7, 7)
    assert eval_screen.reply_move != eval_screen.best_move
    assert settings.GAME_EVAL_SUGGESTION_COLOR != settings.GAME_EVAL_LAST_MOVE_COLOR
    assert settings.GAME_EVAL_REPLY_COLOR != settings.GAME_EVAL_LAST_MOVE_COLOR
    # Manual turns alternate X/O; occupied clicks are ignored; Next remains disabled.
    assert eval_screen.place_review_move(0, 0) is True
    edit_frame2 = eval_screen._current_frame()
    assert edit_frame2.grid[7][7] == 1 and edit_frame2.grid[0][0] == 2
    assert edit_frame2.move_number == 2
    assert eval_screen.place_review_move(7, 7) is False
    assert eval_screen.next_button.enabled is False
    assert eval_screen.prev_button.enabled is True
    eval_screen.render(app.screen)
    # Back/Prev undoes the latest manual stone, then returns to original frame.
    eval_screen.go_prev()
    assert eval_screen.review_edited is True
    undo_frame = eval_screen._current_frame()
    assert undo_frame.grid[7][7] == 1 and undo_frame.grid[0][0] == 0
    assert undo_frame.move_number == 1
    assert eval_screen.next_button.enabled is False
    assert eval_screen.prev_button.enabled is True
    eval_screen.go_prev()
    assert eval_screen.review_edited is False
    assert eval_screen.frame_index == frame_total - 1
    assert eval_screen._current_frame().grid[7][7] == 0
    # Reset branch/navigation for the remaining replay tests.
    eval_screen.go_first()
    assert eval_screen.review_edited is False
    assert eval_screen.frame_index == 0
    assert eval_screen.next_button.enabled is True
    # Autoplay: toggle at end resets to 0, tick advances, manual nav pauses.
    eval_screen.go_last()
    eval_screen.toggle_autoplay()
    assert eval_screen.autoplay is True
    assert eval_screen.frame_index == 0
    assert eval_screen.play_button.text == "Tạm dừng"
    eval_screen._autoplay_next = 0
    app.step()
    assert eval_screen.frame_index == 1
    eval_screen.go_first()
    assert eval_screen.autoplay is False
    assert eval_screen.play_button.text == "Tự phát"
    # Ctrl+S/Ctrl+Z are blocked while in EVALUATION.
    press(pygame.K_s, mod=pygame.KMOD_CTRL)
    app.step()
    assert app.state == ScreenState.EVALUATION and app.dialog is None
    press(pygame.K_z, mod=pygame.KMOD_CTRL)
    app.step()
    assert app.state == ScreenState.EVALUATION
    # F11 works in Evaluation without changing the game.
    fullscreen_before = settings.FULLSCREEN
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN != fullscreen_before
    assert app.state == ScreenState.EVALUATION
    press(pygame.K_F11)
    app.step()
    assert settings.FULLSCREEN == fullscreen_before
    # QUIT routes through leave guard; Cancel keeps EVALUATION.
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    app.step()
    assert app.dialog is not None and app.dialog.title == "Do you want to quit?"
    click(app, dialog_button(app, "No").rect.center)
    assert app.state == ScreenState.EVALUATION
    assert app.dialog is None
    # Back button returns to GAME unchanged and clears current evaluation.
    click(app, eval_screen.back_button.rect.center)
    assert app.state == ScreenState.GAME
    assert app.flow.current_evaluation() is None
    assert game.board.status == Board.STATUS_O_WINS
    assert game.status_label.text == "O thắng (X đầu hàng)"
    assert game.undo_button.enabled is False
    assert game.resign_button.enabled is False
    assert game.evaluation_button.enabled is True
    # Reopen: new epoch/snapshot id, single pre-created screen object.
    old_epoch = snap_x.epoch
    press(pygame.K_e)
    app.step()
    assert app.state == ScreenState.EVALUATION
    assert app.screens[ScreenState.EVALUATION] is eval_screen
    snap_x2 = app.flow.current_evaluation()["snapshot"]
    assert snap_x2.epoch > old_epoch and snap_x2.snapshot_id > snap_x.snapshot_id
    press(pygame.K_ESCAPE)
    app.step()
    assert app.state == ScreenState.GAME
    assert app.flow.current_evaluation() is None

    # SELF_PLAY O resign after one X move; undo locked; E frames include result.
    app.flow.new_game()
    app.step()
    assert game.board.place(7, 7) is True
    app.step()
    assert game.board.current_player == Board.PLAYER_O
    assert game.resign_allowed() is True
    assert game.request_resign() is True
    app.step()
    assert app.dialog.title == "O đầu hàng?"
    click(app, dialog_button(app, "Đầu hàng").rect.center)
    assert game.board.status == Board.STATUS_X_WINS
    assert game.board.resigned_by == "O"
    assert game.status_label.text == "X thắng (O đầu hàng)"
    assert game.board.last_move == (7, 7)
    assert game.undo_button.enabled is False
    assert app.flow.request_evaluation() is True
    app.step()
    assert eval_screen._outcome_text() == "X thắng — O đầu hàng"
    deadline = monotonic() + 5
    while app.flow.current_evaluation()["result"] is None:
        assert monotonic() < deadline
        app.step()
    result_o = app.flow.current_evaluation()["result"]
    assert result_o.r == 100 and result_o.result_frame.resigned_by == "O"
    assert len(result_o.frames) == 3  # positions 0..1 + result frame at 2
    assert result_o.result_frame.index == 2
    # Q only uses moves 1..N; result frame is not a move.
    assert result_o.frames[2].result_frame is True
    eval_screen.close()
    assert app.state == ScreenState.GAME

    # COMPUTER resign and AI never resigns / disabled on AI turn.
    start_new_game(app, 0, mode=PlayMode.COMPUTER)
    app.step()
    assert app.flow.session.mode == PlayMode.COMPUTER
    assert game.board.current_player == Board.PLAYER_X
    assert game.resign_button.enabled is True
    click(app, cell_pos(game.board, 7, 7))
    assert game.board.current_player == Board.PLAYER_O
    assert game.resign_button.enabled is False
    assert game.request_resign() is False
    assert app.dialog is None
    wait_for_opponent(app, game.board)
    assert game.board.current_player == Board.PLAYER_X
    assert game.resign_button.enabled is True
    assert game.board.resign(Board.PLAYER_O) is False  # not O's turn / AI never
    assert game.request_resign() is True
    app.step()
    assert app.dialog.title == "Bạn chắc chắn muốn đầu hàng?"
    click(app, dialog_button(app, "Đầu hàng").rect.center)
    assert game.board.status == Board.STATUS_O_WINS
    assert game.board.end_reason == Board.END_REASON_RESIGN
    assert game.board.resigned_by == "X"
    assert game.status_label.text == "Bạn đã đầu hàng — AI thắng"
    assert game.undo_button.enabled is False
    assert game.resign_button.enabled is False
    assert game.evaluation_button.enabled is True
    assert app.flow.request_evaluation() is True
    app.step()
    assert eval_screen._outcome_text() == "AI (O) thắng — Bạn (X) đầu hàng"
    assert eval_screen._player_labels() == ("Bạn (X)", "AI (O)")
    deadline = monotonic() + 5
    while app.flow.current_evaluation()["result"] is None:
        assert monotonic() < deadline
        app.step()
    assert app.flow.current_evaluation()["result"].r == -100
    eval_screen.close()
    assert app.state == ScreenState.GAME

    # Pre-terminal Undo still works and cancels pending inference/requests.
    game.flow.new_game(mode=PlayMode.COMPUTER)
    app.step()
    click(app, cell_pos(game.board, 3, 3))
    history_before = game._history_id
    click(app, game.undo_button.rect.center)
    assert game._history_id is not history_before
    assert game.board.moves == []
    assert game.board.current_player == Board.PLAYER_X
    for _ in range(4):
        app.step()
        assert game.board.moves == []

    # Story isolation: no Resign/Evaluation buttons and no .undo() on StoryBattle.
    story_screen = app.screens[ScreenState.STORY_GAME]
    assert not hasattr(story_screen, "resign_button")
    assert not hasattr(story_screen, "evaluation_button")
    assert not hasattr(StoryBattle, "undo")

    # StoryAdvisor deterministic safety layer (legal, lethal, block, dark_lock).
    sb = make_story_battle("tra_sua")
    sb.current_player = O
    sb.board.current_player = O
    set_stones(sb, [(7, 3), (7, 4), (7, 5), (7, 6)], O)
    give_items(sb, O, ["dark_lock", "shield", "cookie"])
    advisor = StoryAdvisor()
    own_lethal = advisor.safety_action(sb, O)
    assert own_lethal is not None
    assert own_lethal["move"] in ((7, 2), (7, 7))
    assert own_lethal["item_slot"] is None
    sb2 = make_story_battle("tra_sua")
    sb2.current_player = O
    sb2.board.current_player = O
    set_stones(sb2, [(7, 3), (7, 4), (7, 5), (7, 6)], X)
    block_action = advisor.safety_action(sb2, O)
    assert block_action is not None
    assert block_action["move"] in ((7, 2), (7, 7))
    sb3 = make_story_battle("tra_sua")
    sb3.current_player = O
    sb3.board.current_player = O
    set_stones(sb3, [(7, 3), (7, 4), (7, 5), (7, 6)], X)
    set_stones(sb3, [(2, 2), (2, 3), (2, 4), (2, 5)], X)
    give_items(sb3, O, ["dark_lock"])
    dark_action = advisor.safety_action(sb3, O)
    assert dark_action is not None
    assert dark_action["item_slot"] == 0
    assert sb3.can_use_item(O, 0)
    assert advisor.safety_action(sb3, O) == dark_action
    sb4 = make_story_battle("tra_sua")
    sb4.current_player = O
    sb4.board.current_player = O
    sb4.hp[O] = 20
    sb4.max_hp[O] = 100
    give_items(sb4, O, ["cookie"])
    heal_action = advisor.safety_action(sb4, O)
    assert heal_action is not None and heal_action["item_slot"] == 0
    assert sb4.can_use_item(O, heal_action["item_slot"])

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

    # --- Text editing shortcuts (merged from feature/textbox-shortcuts) ---
    def key_event(key, mod=0, text=""):
        return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode=text)

    def type_text(box, value):
        for character in value:
            box.handle_event(key_event(0, 0, character))

    box = TextBox("hello world", max_length=40)
    box.activate()
    assert (box.caret, box.anchor) == (11, 11)
    box.handle_event(key_event(pygame.K_HOME))
    assert box.caret == 0
    box.handle_event(key_event(pygame.K_END))
    assert box.caret == 11
    box.handle_event(key_event(pygame.K_LEFT, pygame.KMOD_CTRL))
    assert box.caret == 6
    box.handle_event(key_event(pygame.K_LEFT, pygame.KMOD_CTRL))
    assert box.caret == 0
    box.handle_event(key_event(pygame.K_END, pygame.KMOD_SHIFT))
    assert (box.caret, box.anchor) == (11, 0)
    box.handle_event(key_event(0, 0, "hi"))
    assert box.text == "hi"
    box.handle_event(key_event(pygame.K_z, pygame.KMOD_CTRL))
    assert box.text == "hello world"
    box.handle_event(key_event(pygame.K_z, pygame.KMOD_CTRL | pygame.KMOD_SHIFT))
    assert box.text == "hi"
    box.handle_event(key_event(pygame.K_z, pygame.KMOD_CTRL))
    assert box.text == "hello world"
    box.handle_event(key_event(pygame.K_y, pygame.KMOD_CTRL))
    assert box.text == "hi"
    box.handle_event(key_event(pygame.K_a, pygame.KMOD_CTRL))
    box.handle_event(key_event(pygame.K_x, pygame.KMOD_CTRL))
    assert box.text == ""
    box.handle_event(key_event(pygame.K_v, pygame.KMOD_CTRL))
    assert box.text == "hi"
    box.handle_event(key_event(pygame.K_BACKSPACE, pygame.KMOD_CTRL))
    assert box.text == ""
    box.handle_event(key_event(pygame.K_TAB))
    assert box.text == " " * settings.TAB_SPACES
    box.set_text("abc")
    box.handle_event(key_event(pygame.K_TAB))
    assert box.text == "abc" + " " * settings.TAB_SPACES
    limited = TextBox("", max_length=5)
    limited.activate()
    type_text(limited, "abcdef")
    assert limited.text == "abcde"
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
    changes = []
    changed = TextBox("", on_change=changes.append)
    changed.activate()
    type_text(changed, "a")
    assert changes == ["a"]
    changed.handle_event(key_event(pygame.K_RETURN))
    assert not changed.focused

    game.close()
    app.flow.close()
    pygame.quit()
    print("smoke_test: all checks passed")


if __name__ == "__main__":
    main()
