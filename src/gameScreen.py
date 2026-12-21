from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import logging

import settings
from screen import Screen
from Button import Button
from board import Board
from chatBox import ChatBox
from label import Label
from states import PlayMode


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InferenceBoard:
    rows: int
    cols: int
    grid: tuple
    moves: tuple
    current_player: int
    is_over: bool
    history_id: object


@dataclass(frozen=True)
class InferenceRequest:
    future: Future
    position: tuple
    hint: bool


class GameScreen(Screen):
    def __init__(self, flow, opponent=None):
        super().__init__()
        self.flow = flow
        self.opponent = opponent
        self._worker = ThreadPoolExecutor(max_workers=1) if opponent is not None else None
        self._inference = None
        self._history_id = object()
        self._move_list = None
        self._failed_turn = None
        self.local_player = Board.PLAYER_X
        self.peer_name = ""
        self.peer_connected = True
        self._peer_max_width = (
            settings.WINDOW_WIDTH
            - (settings.WINDOW_WIDTH + settings.BOARD_COLS * settings.BOARD_CELL_SIZE) // 2
            - settings.STATUS_GAP
            - settings.BUTTON_MARGIN
        )
        self.board = Board(on_move=self.after_move)
        self.status_label = Label()
        self.peer_label = Label("", font_size=settings.SMALL_FONT_SIZE, unicode=True)
        self.chat = ChatBox(flow.send_chat)
        self.save_button = Button(
            "Save",
            flow.save,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="green",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.save_as_button = Button(
            "Save As",
            flow.save_as,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.rematch_button = Button(
            "Rematch",
            flow.request_rematch,
            width=settings.REMATCH_BUTTON_WIDTH,
            height=settings.REMATCH_BUTTON_HEIGHT,
            color="green",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.hint_button = Button(
            "Hint", self.request_hint, width=settings.REMATCH_BUTTON_WIDTH,
            height=settings.REMATCH_BUTTON_HEIGHT, color="blue",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.draw_button = Button(
            "Offer Draw", flow.offer_draw, width=settings.REMATCH_BUTTON_WIDTH,
            height=settings.REMATCH_BUTTON_HEIGHT, color="blue",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.home_button = Button("Home", flow.request_home, color="blue")
        self.settings_button = Button("Settings", flow.open_settings, color="grey")
        self.sprites.add(
            self.board,
            self.status_label,
            self.peer_label,
            self.save_button,
            self.save_as_button,
            self.home_button,
            self.settings_button,
        )
        self.after_move(self.board)

    def _is_online(self):
        return (
            self.flow.session is not None
            and self.flow.session.mode == PlayMode.ONLINE
        )

    def new_game(self):
        self.board.reset()
        self.after_move(self.board)

    def request_hint(self):
        session = self.flow.session
        if (session is None or session.mode != PlayMode.HVS_AI
                or self.board.is_over or self._is_opponent_turn()
                or session.hints_used >= settings.HINT_LIMIT
                or self._worker is None or self._inference is not None):
            return
        self._submit_inference(hint=True)

    def _sync_hint_button(self):
        session = self.flow.session
        remaining = settings.HINT_LIMIT - session.hints_used
        self.hint_button.set_text(f"Hint ({remaining})")
        self.hint_button.set_enabled(self._worker is not None
                                     and self._inference is None
                                     and remaining > 0 and not self.board.is_over
                                     and not self._is_opponent_turn())

    def _set_peer_text(self, text):
        font = self.peer_label.font
        max_width = max(120, self._peer_max_width)
        if font.size(text)[0] > max_width:
            while text and font.size(text + "\u2026")[0] > max_width:
                text = text[:-1]
            text = text + "\u2026"
        self.peer_label.set_text(text)

    def start_online(self, local_player, peer_name):
        self.local_player = local_player
        self.peer_name = peer_name or "Opponent"
        self.peer_connected = True
        self.chat.set_connected(True)
        self.rematch_button.set_text("Rematch")
        self.rematch_button.set_enabled(True)
        self._set_peer_text(f"vs {self.peer_name} (UDP)")
        self.new_game()

    def set_rematch_waiting(self, waiting):
        if waiting:
            self.rematch_button.set_text("Waiting...")
            self.rematch_button.set_enabled(False)
        else:
            self.rematch_button.set_text("Rematch")
            self.rematch_button.set_enabled(True)

    def set_peer_rematch(self):
        self._set_peer_text(f"{self.peer_name} wants rematch!")

    def set_draw_message(self, text):
        self._set_peer_text(text)

    def finish_draw(self):
        self.board.status = Board.STATUS_DRAW
        self.board._redraw()
        self.status_label.set_text(self._status_text())
        self._sync_mode_widgets()

    def set_peer_disconnected(self, reason=""):
        self.peer_connected = False
        self.chat.set_connected(False)
        if reason:
            self._set_peer_text(reason)
        self.status_label.set_text(self._status_text())
        self._sync_mode_widgets()

    def set_peer_reconnecting(self):
        self.set_peer_disconnected("Waiting for opponent")
        self.status_label.set_text("Reconnecting…")

    def set_peer_reconnected(self):
        self.peer_connected = True
        self.chat.set_connected(True)
        if self.flow.peer.rematch_remote:
            self.set_peer_rematch()
        else:
            self._set_peer_text(f"vs {self.peer_name} (UDP)")
        self.status_label.set_text(self._status_text())
        self._sync_mode_widgets()

    def after_move(self, board):
        self._sync_mode_widgets()
        self.status_label.set_text(self._status_text())
        self.flow.after_move(board)

    def _sync_mode_widgets(self):
        if self._is_online():
            self.sprites.remove(self.save_button, self.save_as_button)
            self.sprites.remove(self.hint_button)
            if self.chat not in self.sprites:
                self.sprites.add(self.chat)
                self._laid_out_size = None
            if self.board.is_over and self.peer_connected:
                self.sprites.add(self.rematch_button)
            else:
                self.sprites.remove(self.rematch_button)
            if not self.board.is_over and self.peer_connected:
                self.sprites.add(self.draw_button)
                self.draw_button.set_enabled(not self.flow.peer.draw_offer_local)
            else:
                self.sprites.remove(self.draw_button)
        else:
            self.sprites.add(self.save_button, self.save_as_button)
            self.sprites.add(self.rematch_button)
            self.sprites.remove(self.draw_button)
            if self.flow.session is not None and self.flow.session.mode == PlayMode.HVS_AI:
                self.sprites.add(self.hint_button)
                self._sync_hint_button()
            else:
                self.sprites.remove(self.hint_button)
            if self.chat in self.sprites:
                self.sprites.remove(self.chat)
                self._laid_out_size = None
            self.peer_label.set_text("")

    def _is_opponent_turn(self):
        if self.flow.session is None:
            return False
        if self.flow.session.mode == PlayMode.HVS_AI:
            return (
                self.opponent is not None
                and self.board.current_player == Board.PLAYER_O
            )
        if self.flow.session.mode == PlayMode.ONLINE:
            return (
                not self.peer_connected
                or self.flow.peer.draw_offer_local
                or self.board.current_player != self.local_player
            )
        return False

    def handle_event(self, event):
        if not self._is_opponent_turn():
            super().handle_event(event)
            return
        buttons = [self.home_button, self.settings_button]
        if self._is_online():
            self.chat.handle_event(event)
            if self.rematch_button in self.sprites:
                buttons.append(self.rematch_button)
            if self.draw_button in self.sprites:
                buttons.append(self.draw_button)
        else:
            buttons.extend((self.save_button, self.save_as_button, self.rematch_button,
                            self.hint_button))
        for button in buttons:
            button.handle_event(event)

    def update(self):
        self.board.interactive = (not self._is_opponent_turn()
                                  and not self.flow.peer.draw_offer_local)
        super().update()

    def _inference_position(self):
        if self.board.moves is not self._move_list:
            self._move_list = self.board.moves
            self._history_id = object()
        return self._history_id, len(self.board.moves), self.board.current_player

    def _submit_inference(self, *, hint):
        position = self._inference_position()
        board = self.board
        snapshot = InferenceBoard(
            board.rows, board.cols, tuple(map(tuple, board.grid)), tuple(board.moves),
            board.current_player, board.is_over, self._history_id,
        )
        future = self._worker.submit(self.opponent.choose_move, snapshot)
        self._inference = InferenceRequest(future, position, hint)
        self._sync_hint_button()

    def cancel_inference(self):
        self._history_id = object()
        self._failed_turn = None
        if self._inference is not None:
            self._inference.future.cancel()

    def close(self):
        self.cancel_inference()
        if self._worker is not None:
            self._worker.shutdown(wait=False, cancel_futures=True)
            self._worker = None

    def advance_inference(self):
        """Collect completed work or start the AI turn after the frame is visible."""
        request = self._inference
        if request is not None and request.future.done():
            self._inference = None
            self._apply_inference(request)
            self._sync_mode_widgets()

        if (
            self._worker is not None
            and self._inference is None
            and self.flow.session is not None
            and self.flow.session.mode == PlayMode.HVS_AI
            and self._is_opponent_turn()
            and not self.board.is_over
            and self._failed_turn != self._inference_position()
        ):
            self._submit_inference(hint=False)

    def _apply_inference(self, request):
        session = self.flow.session
        if (
            session is None or session.mode != PlayMode.HVS_AI
            or self.board.is_over or request.position != self._inference_position()
            or request.future.cancelled()
        ):
            return
        try:
            move = request.future.result()
        except Exception:
            logger.exception("Caro inference failed")
            move = None

        if request.hint:
            if self.board.show_hint(move):
                session.hints_used += 1
        elif move is None or not self.board.place(*move):
            self._failed_turn = request.position
            self.status_label.set_text("AI move unavailable")

    def _status_text(self):
        session = self.flow.session
        if session is not None and session.mode == PlayMode.ONLINE:
            if not self.peer_connected and not self.board.is_over:
                return "Disconnected"
            if self.board.status == Board.STATUS_X_WINS:
                return "You win!" if self.local_player == Board.PLAYER_X else "You lose!"
            if self.board.status == Board.STATUS_O_WINS:
                return "You win!" if self.local_player == Board.PLAYER_O else "You lose!"
            if self.board.status == Board.STATUS_DRAW:
                return "Draw"
            piece = "X" if self.board.current_player == Board.PLAYER_X else "O"
            if self.board.current_player == self.local_player:
                return f"Your turn ({piece})"
            return f"Peer turn ({piece})"
        if session is not None and session.mode == PlayMode.HVS_AI:
            if self.board.status == Board.STATUS_X_WINS:
                return "You win!"
            if self.board.status == Board.STATUS_O_WINS:
                return "AI wins!"
            if not self.board.is_over:
                return "Your turn (X)" if self.board.current_player == Board.PLAYER_X else "AI turn (O)"
        if self.board.status == Board.STATUS_X_WINS:
            return "X wins!"
        if self.board.status == Board.STATUS_O_WINS:
            return "O wins!"
        if self.board.status == Board.STATUS_DRAW:
            return "Draw"
        player = "X" if self.board.current_player == Board.PLAYER_X else "O"
        return "Turn: %s" % player

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        self.board.rect.midtop = (center_x, settings.BOARD_MARGIN)
        if self._is_online():
            self.board.rect.left = max(
                settings.BOARD_MARGIN,
                min(
                    self.board.rect.left - settings.ONLINE_BOARD_SHIFT,
                    surface.get_width() - settings.BOARD_MARGIN - self.board.rect.width
                    - settings.CHAT_GAP - self.chat.rect.width,
                ),
            )
            self.chat.arrange((self.board.rect.right + settings.CHAT_GAP, self.board.rect.top))
        self._peer_max_width = max(
            120,
            surface.get_width()
            - self.board.rect.right
            - settings.STATUS_GAP
            - settings.BUTTON_MARGIN,
        )
        self.status_label.rect.midleft = (
            self.board.rect.right + settings.STATUS_GAP,
            self.board.rect.centery,
        )
        self.peer_label.rect.midleft = (
            self.status_label.rect.left,
            self.status_label.rect.bottom + 20,
        )
        self.rematch_button.rect.topleft = (
            self.status_label.rect.left,
            self.peer_label.rect.bottom + 20,
        )
        self.hint_button.rect.topleft = (
            self.rematch_button.rect.left,
            self.rematch_button.rect.bottom + settings.BUTTON_GAP,
        )
        self.draw_button.rect.midtop = (
            self.chat.rect.centerx, self.chat.rect.bottom + settings.CHAT_GAP,
        )
        if self._is_online():
            self.status_label.rect.midleft = (
                self.board.rect.left, self.board.rect.bottom + settings.SMALL_BUTTON_HEIGHT // 2,
            )
            self.peer_label.rect.midleft = (
                self.chat.rect.left, self.status_label.rect.centery,
            )
            self.rematch_button.rect.midtop = (
                self.chat.rect.centerx, self.chat.rect.bottom + settings.CHAT_GAP,
            )
        self.save_button.rect.topleft = (
            settings.BUTTON_MARGIN,
            settings.BUTTON_MARGIN,
        )
        self.save_as_button.rect.topleft = (
            self.save_button.rect.right + settings.SAVE_GAP,
            settings.BUTTON_MARGIN,
        )
        offset = (settings.BUTTON_WIDTH + settings.BUTTON_GAP) // 2
        y = surface.get_height() - settings.BUTTON_MARGIN - settings.BUTTON_HEIGHT // 2
        self.home_button.rect.center = (center_x - offset, y)
        self.settings_button.rect.center = (center_x + offset, y)
