"""Headless end-to-end check — run `python src/smoke_test.py` from the repo root."""
import json
import os
import tempfile
import time
from unittest.mock import patch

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
from saveStore import SaveStore
from states import PlayMode, ScreenState
from udpPeer import UdpPeer, parse_bind_port, parse_endpoint


def click(app, pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
    app.step()


def wait_until(app, condition, timeout=15):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "Timed out waiting for the game"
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
    class TestOpponent:
        def choose_move(self, board):
            return next((row, col) for row in range(board.rows)
                        for col in range(board.cols)
                        if board.grid[row][col] == Board.EMPTY)

    app = App(store=store, opponent=TestOpponent())
    app.step()
    assert app.state == ScreenState.START
    start = app.screens[ScreenState.START]
    assert [button.text for button in start.buttons] == [
        "Single Mode",
        "Multi Mode",
        "Settings",
    ]
    single_button, multi_button, settings_button = start.buttons
    multi_menu = app.screens[ScreenState.MULTI_MODE]
    offline_button, online_button, _ = multi_menu.buttons
    offline = app.screens[ScreenState.OFFLINE]
    new_game_button, continue_button, _ = offline.buttons

    def open_offline(button):
        if app.state == ScreenState.START:
            click(app, multi_button.rect.center)
            assert app.state == ScreenState.MULTI_MODE
            assert online_button.enabled
            click(app, offline_button.rect.center)
        assert app.state == ScreenState.OFFLINE
        click(app, button.rect.center)

    assert multi_button.rect.size == (
        settings.BUTTON_WIDTH,
        settings.BUTTON_HEIGHT,
    )

    # Settings from the start screen: one button, editable username box.
    click(app, settings_button.rect.center)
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
    open_offline(new_game_button)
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
    open_offline(continue_button)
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
    open_offline(continue_button)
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
    open_offline(continue_button)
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
    open_offline(new_game_button)
    assert app.state == ScreenState.GAME
    click(app, game.home_button.rect.center)
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button("Yes").rect.center)
    assert app.state == ScreenState.START
    assert app.dialog is None

    # No keeps the player in the game.
    open_offline(new_game_button)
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
    open_offline(new_game_button)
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
    open_offline(new_game_button)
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

    # Esc starts the quit flow; No stays in the game.
    press(pygame.K_ESCAPE)
    app.step()
    assert app.dialog.title == "Do you want to quit?"
    click(app, dialog_button("No").rect.center)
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

    app.navigate(ScreenState.START)
    app.step()
    click(app, single_button.rect.center)
    assert app.state == ScreenState.SINGLE_MODE
    hvs_ai_button, category_back = app.screens[ScreenState.SINGLE_MODE].buttons
    click(app, hvs_ai_button.rect.center)
    assert app.state == ScreenState.HVS_AI
    single = app.screens[ScreenState.HVS_AI]
    single_new, single_continue, single_back = single.buttons
    click(app, single_continue.rect.center)
    assert app.dialog.title == "No saved games"
    click(app, dialog_button("OK").rect.center)
    click(app, single_back.rect.center)
    assert app.state == ScreenState.SINGLE_MODE
    click(app, category_back.rect.center)
    assert app.state == ScreenState.START
    click(app, single_button.rect.center)
    click(app, hvs_ai_button.rect.center)
    click(app, single_new.rect.center)
    click(app, cell_pos(game.board, 7, 7))
    assert game.board.moves == [(7, 7, Board.PLAYER_X)]
    wait_until(app, lambda: len(game.board.moves) == 2)
    assert game.board.moves == [(7, 7, Board.PLAYER_X), (0, 0, Board.PLAYER_O)]
    assert game.status_label.text == "Your turn (X)"
    assert game.hint_button in game.sprites
    assert game.hint_button.text == "Hint (3)"
    before_hint = list(game.board.moves)
    for remaining in (2, 1, 0):
        click(app, game.hint_button.rect.center)
        wait_until(app, lambda: game.hint_button.text == f"Hint ({remaining})")
        assert game.board.hint_cell == (0, 1)
        assert game.board.moves == before_hint
        assert game.hint_button.text == f"Hint ({remaining})"
    assert not game.hint_button.enabled
    click(app, game.hint_button.rect.center)
    assert app.flow.session.hints_used == settings.HINT_LIMIT
    app.flow.session.save_as("solo")
    assert store.load("solo")["mode"] == PlayMode.HVS_AI
    assert "solo" not in {save["name"] for save in store.list_saves(PlayMode.OFFLINE)}
    app.navigate(ScreenState.HVS_AI)
    app.step()
    click(app, single_continue.rect.center)
    view = app.dialog.widgets[0]
    assert [save["name"] for save in view.saves] == ["solo"]
    click(app, (view.rect.centerx, view.rect.y + settings.FILE_ROW_HEIGHT // 2))
    assert app.state == ScreenState.GAME
    assert app.flow.session.mode == PlayMode.HVS_AI
    assert len(game.board.moves) == 2
    assert app.flow.session.hints_used == settings.HINT_LIMIT
    assert game.hint_button.text == "Hint (0)"

    assert store.load("quit save")["mode"] == PlayMode.OFFLINE
    store.save("legacy solo", {**game.board.to_state(), "mode": "single_player"})
    store.save("legacy multi", {**game.board.to_state(), "mode": "multiplayer"})
    assert {item["name"] for item in store.list_saves(PlayMode.HVS_AI)} == {
        "solo", "legacy solo",
    }
    assert {"legacy multi", "bulk 00"} <= {
        item["name"] for item in store.list_saves(PlayMode.OFFLINE)
    }
    app.flow.continue_game("legacy solo")
    assert app.flow.session.mode == PlayMode.HVS_AI
    app.flow.session.save()
    assert store.load("legacy solo")["mode"] == PlayMode.HVS_AI

    # Local rematches preserve the mode and offer to save an unfinished round.
    app.step()
    assert game.rematch_button in game.sprites
    click(app, game.rematch_button.rect.center)
    assert app.dialog is None  # Clean saved game needs no prompt.
    assert app.flow.session.mode == PlayMode.HVS_AI
    assert game.board.moves == []
    click(app, cell_pos(game.board, 7, 7))
    wait_until(app, lambda: len(game.board.moves) == 2)
    previous_moves = list(game.board.moves)
    click(app, game.rematch_button.rect.center)
    assert app.dialog.title == "Save before rematch?"
    click(app, dialog_button("Cancel").rect.center)
    assert game.board.moves == previous_moves
    click(app, game.rematch_button.rect.center)
    click(app, dialog_button("Discard").rect.center)
    assert game.board.moves == []
    assert app.flow.session.mode == PlayMode.HVS_AI
    app.flow.new_game(PlayMode.OFFLINE)
    app.step()
    click(app, cell_pos(game.board, 7, 7))
    click(app, game.rematch_button.rect.center)
    assert app.dialog.title == "Save before rematch?"
    click(app, dialog_button("Save").rect.center)
    assert app.dialog.title == "Save As"
    app.dialog.widgets[0].set_text("rematch round")
    click(app, dialog_button("OK").rect.center)
    assert store.exists("rematch round")
    assert game.board.moves == []
    assert app.flow.session.mode == PlayMode.OFFLINE

    # --- Online P2P (UDP) ---------------------------------------------
    assert parse_bind_port("") == settings.UDP_DEFAULT_PORT
    assert parse_bind_port("0") == 0
    assert parse_endpoint("127.0.0.1") == ("127.0.0.1", settings.UDP_DEFAULT_PORT)
    assert parse_endpoint("127.0.0.1:6123") == ("127.0.0.1", 6123)
    assert parse_endpoint("127.0.0.1", "6200") == ("127.0.0.1", 6200)
    try:
        parse_endpoint("0.0.0.0")
        raise AssertionError("0.0.0.0 should be rejected")
    except ValueError:
        pass

    # Lost WELCOME + host already moved (out_seq > 0): guest HELLO retry still connects.
    p_host = UdpPeer()
    p_port = p_host.host(0, name="Host")
    p_guest = UdpPeer()
    p_guest.join("127.0.0.1", p_port, name="Guest", now=0.0)
    host_events = p_host.poll(now=0.01)
    assert host_events[0][0] == "connected"
    # Drop the initial WELCOME sitting in guest's socket buffer.
    p_guest.sock.recvfrom(settings.UDP_BUFFER_SIZE)
    assert p_guest.state == UdpPeer.STATE_CONNECTING
    # Host places first move before guest receives WELCOME.
    p_host.send_move(7, 7, UdpPeer.HOST_PIECE, now=0.02)
    assert p_host.out_seq == 1
    # Guest retries HELLO after interval -> host resends WELCOME, then resends MOVE.
    p_guest.poll(now=1.0)
    p_host.poll(now=1.01)
    guest_events = p_guest.poll(now=1.02)
    assert any(ev[0] == "connected" for ev in guest_events)
    if ("move", 7, 7, UdpPeer.HOST_PIECE) not in guest_events:
        p_host.poll(now=2.0)
        guest_events.extend(p_guest.poll(now=2.01))
    assert ("move", 7, 7, UdpPeer.HOST_PIECE) in guest_events
    p_guest.close(notify=False)
    p_host.poll(now=2.02)  # Drain the final move ACK before measuring silence.
    timeout = p_host.last_recv_at + settings.UDP_PEER_TIMEOUT_MS / 1000 + 0.01
    assert p_host.poll(now=timeout) == [("reconnecting",)]
    expired = timeout + settings.UDP_RECONNECT_TIMEOUT_MS / 1000 + 0.01
    assert p_host.poll(now=expired) == [("disconnected", "Reconnect timed out")]
    assert p_host.state == UdpPeer.STATE_IDLE

    # Out-of-order MOVE(round=1) arriving before REMATCH_REQ(round=0) is buffered & ordered.
    p1 = UdpPeer()
    p2 = UdpPeer()
    p1_port = p1.host(0, name="H")
    p2.join("127.0.0.1", p1_port, name="G", now=0.0)
    p1.poll(now=0.01)
    p2.poll(now=0.02)
    p1.request_rematch(now=0.1)
    p2.poll(now=0.11)
    assert p2.rematch_remote is True
    # Simulate p2 accepting rematch (seq=1) and immediately moving (seq=2), delivered out-of-order.
    p2.rematch_local = True
    rematch_pkt = {"type": "REMATCH_REQ", "round": 0, "seq": 1}
    move_pkt = {"type": "MOVE", "row": 5, "col": 5, "player": UdpPeer.HOST_PIECE, "round": 1, "seq": 2}
    p2._send(move_pkt, p2.peer_addr)
    p2._send(rematch_pkt, p2.peer_addr)
    p1_events = p1.poll(now=0.2)
    assert p1_events == [
        ("rematch_req",),
        ("rematch_start", UdpPeer.GUEST_PIECE),
        ("move", 5, 5, UdpPeer.HOST_PIECE),
    ]
    p2.close(notify=False)
    p1.close(notify=False)

    # Host closing while guest is connecting notifies guest immediately via BYE.
    p_host = UdpPeer()
    p_port = p_host.host(0, name="H")
    p_guest = UdpPeer()
    p_guest.join("127.0.0.1", p_port, name="G", now=0.0)
    p_host.poll(now=0.01)
    p_guest.sock.recvfrom(settings.UDP_BUFFER_SIZE)  # drop WELCOME
    p_host.close(notify=True)
    guest_events = p_guest.poll(now=0.05)
    assert guest_events == [("error", "Host closed the room")]
    assert p_guest.state == UdpPeer.STATE_IDLE

    # Navigate Multi Mode -> Online -> Back.
    app.navigate(ScreenState.MULTI_MODE)
    app.step()
    click(app, online_button.rect.center)
    assert app.state == ScreenState.ONLINE
    online_screen = app.screens[ScreenState.ONLINE]
    click(app, online_screen.back_button.rect.center)
    assert app.state == ScreenState.MULTI_MODE

    # Full two-peer UDP match on localhost (host + guest).
    host_app = App(store=SaveStore(os.path.join(directory, "host_saves")))
    guest_app = App(store=SaveStore(os.path.join(directory, "guest_saves")))
    host_app.navigate(ScreenState.ONLINE)
    guest_app.navigate(ScreenState.ONLINE)
    host_app.step()
    guest_app.step()

    host_online = host_app.screens[ScreenState.ONLINE]
    guest_online = guest_app.screens[ScreenState.ONLINE]
    host_online.port_box.set_text("0")
    click(host_app, host_online.host_button.rect.center)
    assert host_online.mode == "hosting"
    host_port = host_app.flow.peer.bind_port
    assert host_port > 0

    guest_online.ip_box.set_text("127.0.0.1")
    guest_online.port_box.set_text(str(host_port))
    click(guest_app, guest_online.join_button.rect.center)
    assert guest_online.mode == "connecting"

    # Third peer trying to join gets BUSY error.
    extra = UdpPeer()
    extra.join("127.0.0.1", host_port, name="Extra")
    for _ in range(5):
        host_app.step()
        guest_app.step()
        extra_events = extra.poll()
        if host_app.state == ScreenState.GAME and guest_app.state == ScreenState.GAME:
            break
    assert host_app.state == ScreenState.GAME
    assert guest_app.state == ScreenState.GAME
    assert host_app.flow.session.mode == PlayMode.ONLINE
    assert guest_app.flow.session.mode == PlayMode.ONLINE
    extra_events = extra.poll()
    assert any(ev[0] == "error" for ev in extra_events) or extra.state == UdpPeer.STATE_IDLE
    extra.close(notify=False)

    host_game = host_app.screens[ScreenState.GAME]
    guest_game = guest_app.screens[ScreenState.GAME]
    assert host_game.local_player == Board.PLAYER_X
    assert guest_game.local_player == Board.PLAYER_O
    assert host_game.save_button not in host_game.sprites
    assert host_game.status_label.text == "Your turn (X)"
    assert guest_game.status_label.text == "Peer turn (X)"

    # Both players can send chat while the guest is waiting for X to move.
    assert host_game.chat in host_game.sprites
    assert guest_game.chat in guest_game.sprites
    assert host_game.board.rect.right < host_game.chat.rect.left
    assert host_app.screen.get_rect().contains(host_game.chat.rect)
    click(guest_app, guest_game.chat.input.rect.center)
    guest_game.chat.input.set_text("Chào bạn!")
    guest_app.handle_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0))
    host_app.step()
    assert list(guest_game.chat.lines) == ["You: Chào bạn!"]
    assert host_game.chat.lines[-1].endswith(": Chào bạn!")
    host_game.chat.input.set_text("Hello!")
    click(host_app, host_game.chat.send_button.rect.center)
    guest_app.step()
    assert guest_game.chat.lines[-1].endswith(": Hello!")
    assert not guest_game.chat.input.text

    # Guest cannot move on X's turn.
    click(guest_app, cell_pos(guest_game.board, 0, 0))
    assert guest_game.board.moves == []

    # Remote packet impersonating local_player is ignored by GameFlow.
    host_app.flow._handle_peer_event(("move", 0, 0, host_game.local_player))
    assert host_game.board.moves == []

    # Play 5 in a row for host (X) to win.
    for col in range(settings.WIN_LENGTH):
        click(host_app, cell_pos(host_game.board, 0, col))
        for _ in range(3):
            guest_app.step()
            host_app.step()
        if col < settings.WIN_LENGTH - 1:
            click(guest_app, cell_pos(guest_game.board, 1, col))
            for _ in range(3):
                host_app.step()
                guest_app.step()

    assert host_game.board.status == Board.STATUS_X_WINS
    assert guest_game.board.status == Board.STATUS_X_WINS
    assert host_game.status_label.text == "You win!"
    assert guest_game.status_label.text == "You lose!"
    assert host_game.rematch_button in host_game.sprites
    assert guest_game.rematch_button in guest_game.sprites

    # Rematch swaps pieces and resets board.
    click(host_app, host_game.rematch_button.rect.center)
    guest_app.step()
    click(guest_app, guest_game.rematch_button.rect.center)
    for _ in range(3):
        host_app.step()
        guest_app.step()
    assert host_game.board.moves == []
    assert guest_game.board.moves == []
    assert host_game.local_player == Board.PLAYER_O
    assert guest_game.local_player == Board.PLAYER_X
    assert guest_game.status_label.text == "Your turn (X)"
    assert guest_game.chat.lines[-1].endswith(": Hello!")

    # Drop traffic in both directions, including a move, then restore the link.
    peers = (host_app.flow.peer, guest_app.flow.peer)
    apps = (host_app, guest_app)

    def poll_online(now):
        for online_app in apps:
            for event in online_app.flow.peer.poll(now=now):
                online_app.flow._handle_peer_event(event)

    with patch.object(peers[0], "_send"), patch.object(peers[1], "_send"):
        click(guest_app, cell_pos(guest_game.board, 3, 4))
        host_app.step()
        assert guest_game.board.moves == [(3, 4, Board.PLAYER_X)]
        assert not host_game.board.moves
        timed_out = time.monotonic() + settings.UDP_PEER_TIMEOUT_MS / 1000
        poll_online(timed_out)
        assert all(peer.state == UdpPeer.STATE_RECONNECTING for peer in peers)
        assert not host_game.chat.input.editable
        assert not guest_game.chat.input.editable
        assert host_app.dialog is None and guest_app.dialog is None

    retry = timed_out + settings.UDP_PING_INTERVAL_MS / 1000 + 0.01
    for _ in range(4):
        poll_online(retry)
    assert all(peer.state == UdpPeer.STATE_CONNECTED for peer in peers)
    assert host_game.board.moves == guest_game.board.moves == [(3, 4, Board.PLAYER_X)]
    assert host_game.status_label.text == "Your turn (O)"
    assert guest_game.status_label.text == "Peer turn (O)"
    assert host_game.chat.input.editable and guest_game.chat.input.editable
    assert guest_game.chat.lines[-1].endswith(": Hello!")

    # Draw offers travel reliably; declining continues, accepting ends both boards.
    assert host_game.draw_button in host_game.sprites
    assert guest_game.draw_button in guest_game.sprites
    click(host_app, host_game.draw_button.rect.center)
    guest_app.step()
    assert guest_app.dialog.title == f"{guest_app.flow.peer.peer_name} offers a draw"
    click(guest_app, next(b for b in guest_app.dialog.buttons
                          if b.text == "Decline").rect.center)
    host_app.step()
    assert not host_game.board.is_over and not guest_game.board.is_over
    click(guest_app, guest_game.draw_button.rect.center)
    host_app.step()
    assert host_app.dialog.title == f"{host_app.flow.peer.peer_name} offers a draw"
    click(host_app, next(b for b in host_app.dialog.buttons
                         if b.text == "Accept").rect.center)
    guest_app.step()
    assert host_game.board.status == guest_game.board.status == Board.STATUS_DRAW
    assert host_game.rematch_button in host_game.sprites
    assert guest_game.rematch_button in guest_game.sprites
    assert host_game.draw_button not in host_game.sprites

    # Guest leaves -> host is notified of disconnection.
    click(guest_app, guest_game.home_button.rect.center)
    assert guest_app.dialog.title == "Do you want to quit?"
    yes_btn = next(b for b in guest_app.dialog.buttons if b.text == "Yes")
    click(guest_app, yes_btn.rect.center)
    assert guest_app.state == ScreenState.START
    assert guest_app.flow.session.mode == PlayMode.OFFLINE
    for _ in range(3):
        host_app.step()
    assert not host_game.peer_connected
    assert not host_game.chat.input.editable
    assert not host_game.chat.send_button.enabled
    assert host_app.dialog is not None
    assert host_app.dialog.title == "Opponent left the game"
    host_app.flow.peer.close(notify=False)

    app.close()
    pygame.quit()
    print("smoke_test: all checks passed")


if __name__ == "__main__":
    main()
