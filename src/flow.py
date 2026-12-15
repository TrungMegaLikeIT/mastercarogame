"""Navigation, dialogs and the save/leave guard."""
import config
import settings
from dialog import Dialog
from fileListView import FileListView
from saveStore import SaveStore, sanitize
from session import GameSession
from states import PlayMode, ScreenState
from TextBox import TextBox
from udpPeer import UdpPeer, local_ipv4_addresses, parse_bind_port, parse_endpoint


class GameFlow:
    """Coordinates screens, dialogs and the game session."""

    def __init__(self, navigate, open_dialog, close_dialog, quit_app, store=None):
        self.navigate = navigate
        self.open_dialog = open_dialog
        self.close_dialog = close_dialog
        self.quit_app = quit_app
        self.store = store or SaveStore()
        self.session = None
        self.game = None
        self.online = None
        self.peer = UdpPeer()
        self._applying_remote = False
        self.continue_mode = PlayMode.OFFLINE

    def set_game(self, game):
        self.game = game
        self.session = GameSession(game.board, self.store)

    def set_online(self, online):
        self.online = online

    # -- starting / continuing -------------------------------------------
    def new_game(self, mode=PlayMode.OFFLINE):
        if self.session is not None:
            self.session.start_new(mode)
        if self.game is not None:
            self.game.new_game()
        self.navigate(ScreenState.GAME)

    def after_move(self, board):
        if self.session is None:
            return
        self.session.ensure_tmp()
        if (
            self.session.mode == PlayMode.ONLINE
            and not self._applying_remote
            and board.moves
        ):
            row, col, player = board.moves[-1]
            self.peer.send_move(row, col, player)

    def save(self):
        """Save into the linked file; a nameless session asks for a name first."""
        if self.session is None or self.session.mode == PlayMode.ONLINE:
            return
        if self.session.file_name is None:
            self._ask_save_as(lambda: None)
            return
        self.session.save()

    def save_as(self):
        if self.session is None or self.session.mode == PlayMode.ONLINE:
            return
        self._ask_save_as(lambda: None)

    def tick(self):
        """Called every frame; drives autosave and non-blocking UDP P2P polling."""
        if self.session is not None:
            self.session.tick()
        for event in self.peer.poll():
            self._handle_peer_event(event)

    # -- online P2P (UDP) ------------------------------------------------
    def host_online(self, port_text=""):
        try:
            port = parse_bind_port(port_text)
            bound_port = self.peer.host(port, name=config.username())
        except (ValueError, OSError) as exc:
            if self.online is not None:
                self.online.set_error(str(exc))
            return
        if self.online is not None:
            self.online.set_hosting(local_ipv4_addresses(), bound_port)

    def join_online(self, ip_text, port_text=""):
        try:
            host, port = parse_endpoint(ip_text, port_text)
            self.peer.join(host, port, name=config.username())
        except (ValueError, OSError) as exc:
            if self.online is not None:
                self.online.set_error(str(exc))
            return
        if self.online is not None:
            self.online.set_connecting(host, port)

    def cancel_online(self):
        self.peer.close(notify=True)
        if self.online is not None:
            self.online.set_idle()

    def leave_online(self):
        self.cancel_online()
        self.navigate(ScreenState.MULTI_MODE)

    def request_rematch(self):
        if self.session is None:
            return
        if self.session.mode != PlayMode.ONLINE:
            if self.session.is_tmp() or self.session.dirty():
                self._ask_save(lambda: self._start_local_rematch(),
                               title="Save before rematch?", cancel=True)
            else:
                self._start_local_rematch()
            return
        if self.peer.state != UdpPeer.STATE_CONNECTED:
            return
        if self.peer.request_rematch():
            for event in self.peer.complete_rematch_if_ready():
                self._handle_peer_event(event)
        elif self.game is not None:
            self.game.set_rematch_waiting(True)

    def _start_local_rematch(self):
        self.new_game(self.session.mode)

    def send_chat(self, text):
        return self.peer.send_chat(text)

    def offer_draw(self):
        if (self.session is None or self.session.mode != PlayMode.ONLINE
                or self.game is None or self.game.board.is_over):
            return
        if self.peer.draw_offer_remote:
            self.answer_draw(True)
        elif self.peer.offer_draw():
            self.game.set_draw_message("Draw offer sent")
            self.game._sync_mode_widgets()

    def answer_draw(self, accept):
        self.close_dialog()
        if not self.peer.answer_draw(accept):
            return
        if accept:
            self.game.finish_draw()
        else:
            self.game.set_draw_message("Draw offer declined")
            self.game._sync_mode_widgets()

    def _start_online_game(self, peer_name, local_piece):
        if self.session is not None:
            self.session.start_new(PlayMode.ONLINE)
        if self.game is not None:
            self.game.start_online(local_piece, peer_name)
        if self.online is not None:
            self.online.set_idle()
        self.navigate(ScreenState.GAME)

    def _handle_peer_event(self, event):
        kind = event[0]
        if kind == "connected":
            info = event[1]
            if self.game is not None:
                self.game.chat.reset()
            self._start_online_game(info["peer_name"], info["local_piece"])
        elif kind == "chat":
            if self.game is not None:
                self.game.chat.add_message(self.game.peer_name, event[1])
        elif kind == "move":
            _, row, col, player = event
            if (
                self.session is not None
                and self.session.mode == PlayMode.ONLINE
                and self.game is not None
                and self.game.peer_connected
                and player != self.game.local_player
                and self.game.board.current_player == player
            ):
                self._applying_remote = True
                try:
                    self.game.board.place(row, col)
                finally:
                    self._applying_remote = False
        elif kind == "rematch_req":
            if self.game is not None:
                self.game.set_peer_rematch()
        elif kind == "rematch_start":
            _, local_piece = event
            self._start_online_game(self.peer.peer_name, local_piece)
        elif kind == "draw_offer":
            if self.game is None or self.game.board.is_over:
                self.peer.answer_draw(False)
            elif self.peer.draw_offer_local:
                self.answer_draw(True)
            else:
                self.open_dialog(Dialog(
                    f"{self.peer.peer_name} offers a draw",
                    [("Accept", lambda: self.answer_draw(True)),
                     ("Decline", lambda: self.answer_draw(False))],
                ))
        elif kind == "draw_reply":
            if event[1]:
                self.game.finish_draw()
            else:
                self.game.set_draw_message("Draw offer declined")
                self.game._sync_mode_widgets()
        elif kind == "error":
            if self.online is not None:
                self.online.set_error(event[1])
        elif kind == "reconnecting":
            if self.game is not None:
                self.game.set_peer_reconnecting()
        elif kind == "reconnected":
            if self.game is not None:
                self.game.set_peer_reconnected()
        elif kind == "disconnected":
            reason = event[1]
            if self.game is not None:
                self.game.set_peer_disconnected(reason)
            if self.session is not None and self.session.mode == PlayMode.ONLINE:
                self.open_dialog(Dialog(reason, [("OK", self.close_dialog)]))

    def open_continue(self, mode=None):
        if mode is not None:
            self.continue_mode = mode
        saves = self.store.list_saves(self.continue_mode)
        if not saves:
            self.open_dialog(Dialog("No saved games", [("OK", self.close_dialog)]))
            return
        view = FileListView(
            saves, self._open_save, self._rename_save, self._delete_save
        )
        self.open_dialog(
            Dialog(
                "Continue",
                [("Close", self.close_dialog)],
                widgets=[view],
                height=settings.DIALOG_LIST_HEIGHT,
            )
        )

    def continue_game(self, name):
        if self.session is not None:
            self.session.load(name)
        if self.game is not None:
            self.game.after_move(self.game.board)
        self.navigate(ScreenState.GAME)

    def _open_save(self, name):
        self.close_dialog()
        self.continue_game(name)

    # -- rename / delete --------------------------------------------------
    def _rename_save(self, name):
        self.close_dialog()
        self._ask_name(
            "Rename", name, lambda new_name: self._rename_then(name, new_name)
        )

    def _rename_then(self, old, new):
        new = sanitize(new)
        if not new:
            self.open_continue()
            return
        if new != old and self.store.exists(new):
            self.open_dialog(
                Dialog("Name already exists", [("OK", lambda: self._rename_save(old))])
            )
            return
        self.store.rename(old, new)
        if self.session is not None and self.session.file_name == old:
            self.session.file_name = new
            self.session.file_path = self.store.path(new)
        self.open_continue()

    def _delete_save(self, name):
        self.close_dialog()
        self.open_dialog(
            Dialog(
                "Delete this save?",
                [
                    ("Yes", lambda: self._delete_then(name)),
                    ("No", self.open_continue),
                ],
            )
        )

    def _delete_then(self, name):
        self.close_dialog()
        self.store.delete(name)
        if self.session is not None and self.session.file_name == name:
            self.session.file_name = None
            self.session.file_path = None
        self.open_continue()

    # -- name input --------------------------------------------------------
    def _ask_name(self, title, initial, on_confirm):
        box = TextBox(
            initial, caption="File name", max_length=settings.MAX_FILE_NAME_LENGTH
        )
        box.activate()

        def confirm():
            value = box.text
            self.close_dialog()
            on_confirm(value)

        self.open_dialog(
            Dialog(title, [("OK", confirm), ("Cancel", self.close_dialog)],
                   widgets=[box], unicode=True)
        )

    # -- leaving the game --------------------------------------------------
    def request_home(self):
        self._guard_leave(lambda: self.navigate(ScreenState.START))

    def leave_settings(self, source_state):
        if source_state == ScreenState.GAME:
            self._guard_leave(lambda: self.navigate(ScreenState.START))
        else:
            self.navigate(ScreenState.START)

    def request_quit(self):
        self._guard_leave(self.quit_app)

    def _guard_leave(self, complete):
        self.open_dialog(
            Dialog(
                "Do you want to quit?",
                [
                    ("Yes", lambda: self._confirmed_leave(complete)),
                    ("No", self.close_dialog),
                ],
            )
        )

    def _finish_leave(self, complete):
        self.peer.close(notify=True)
        if self.session is not None and self.session.mode == PlayMode.ONLINE:
            self.session.start_new(PlayMode.OFFLINE)
        complete()

    def _leave_without_saving(self, complete):
        self.close_dialog()
        self._finish_leave(complete)

    def _confirmed_leave(self, complete):
        self.close_dialog()
        session = self.session
        if session is not None and (session.is_tmp() or session.dirty()):
            self._ask_save(complete)
        else:
            self._finish_leave(complete)

    def _ask_save(self, complete, title="Save before leaving?", cancel=False):
        actions = [
            ("Save", lambda: self._save_and_leave(complete)),
            ("Save As", lambda: self._save_as(complete)),
            ("Discard", lambda: self._leave_without_saving(complete)),
        ]
        if cancel:
            actions.append(("Cancel", self.close_dialog))
        self.open_dialog(
            Dialog(
                title,
                actions,
            )
        )

    def _save_and_leave(self, complete):
        self.close_dialog()
        if self.session.file_name is None:
            self._ask_save_as(complete)
            return
        self.session.save()
        complete()

    def _save_as(self, complete):
        self.close_dialog()
        self._ask_save_as(complete)

    def _ask_save_as(self, complete):
        self._ask_name(
            "Save As",
            self.store.unique_name("untitled"),
            lambda name: self._save_as_then(name, complete),
        )

    def _save_as_then(self, name, complete):
        name = sanitize(name) or self.store.unique_name("untitled")
        if self.store.exists(name):
            self.open_dialog(
                Dialog(
                    "Name already exists",
                    [("OK", lambda: self._ask_save_as(complete))],
                )
            )
            return
        self.close_dialog()
        self.session.save_as(name)
        complete()

    # -- settings ----------------------------------------------------------
    def open_settings(self):
        self.navigate(ScreenState.SETTINGS)

    def return_to_game(self):
        self.navigate(ScreenState.GAME)
