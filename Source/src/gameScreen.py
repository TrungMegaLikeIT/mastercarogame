from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import logging
from pathlib import Path

import settings
from screen import Screen
from Button import Button
from board import Board
from botDialogue import BotDialogueController, BotPortraitPanel
from botRoster import default_bot_for_rule
from dialog import Dialog
from label import Label
from states import PlayMode, ScreenState


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InferenceBoard:
    rows: int
    cols: int
    grid: tuple
    moves: tuple
    current_player: int
    is_over: bool
    rule_key: str
    history_id: object


class GameScreen(Screen):
    def __init__(self, flow, opponent=None):
        super().__init__()
        self.flow = flow
        self.opponent = opponent
        self._opponents = {}
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._inference = None
        self._history_id = object()
        self._move_list = None
        self._failed_turn = None
        self.active_bot = None
        self._dialogue_ctrl = BotDialogueController()
        self.bot_panel = BotPortraitPanel()
        self._bg_cache = {}
        self._char_cache = {}
        self._bot_eval = 0.0
        self.board = Board(on_move=self.after_move)
        self.status_label = Label(font_size=24, unicode=True)
        self.rule_label = Label("", font_size=settings.RULE_FONT_SIZE, unicode=True)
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
        self.home_button = Button("Home", flow.request_home, color="blue")
        self.rematch_button = Button(
            "Rematch",
            self.rematch,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="red",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.settings_button = Button("Settings", flow.open_settings, color="grey")
        self.undo_button = Button(
            "Undo",
            self.undo,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.SMALL_FONT_SIZE,
        )
        self.resign_button = Button(
            "Đầu hàng",
            self.request_resign,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="red",
            font_size=settings.SMALL_FONT_SIZE,
            unicode=True,
        )
        self.evaluation_button = Button(
            "Đánh giá",
            self.request_evaluation,
            width=settings.SMALL_BUTTON_WIDTH,
            height=settings.SMALL_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.SMALL_FONT_SIZE,
            unicode=True,
        )
        self.eval_button = self.evaluation_button
        self.evaluate_button = self.evaluation_button
        self.game_eval_button = self.evaluation_button
        self.game_evaluation_button = self.evaluation_button
        self.sprites.add(
            self.board,
            self.status_label,
            self.rule_label,
            self.bot_panel,
            self.save_button,
            self.save_as_button,
            self.undo_button,
            self.rematch_button,
            self.home_button,
            self.settings_button,
            self.resign_button,
            self.evaluation_button,
        )
        self.after_move(self.board)

    def set_bot(self, bot):
        self.active_bot = bot
        self._opponents.clear()
        if bot is not None:
            greeting = self._dialogue_ctrl.reset(bot)
            self.bot_panel.set_bot(bot, greeting)
        else:
            self.bot_panel.set_bot(None, "")

    def rematch(self):
        """Immediately restart the match with the same rule and active bot."""
        reset = getattr(self.flow, "reset_evaluation", None)
        if callable(reset):
            reset()
        self.cancel_inference()
        self.new_game(self.board.rule, bot=self.active_bot)

    def undo(self):
        """Undo the last move (or the player's move + AI reply) before terminal."""
        board = self.board
        if board.is_over:
            return False
        if not board.moves:
            return False
        session = self.flow.session
        steps = 1
        if session is not None and session.mode == PlayMode.COMPUTER:
            # X is human and O is AI; return to X's turn. An odd move count means
            # X just moved (AI turn/thinking or X won), so only X's stone is undone.
            steps = 1 if len(board.moves) % 2 == 1 else 2
        self.cancel_inference()
        self._failed_turn = None
        reset = getattr(self.flow, "reset_evaluation", None)
        if callable(reset):
            reset()
        for _ in range(min(steps, len(board.moves))):
            if board.undo() is None:
                break
        self.after_move(board)
        return True

    def resign_allowed(self):
        board = self.board
        if not getattr(settings, "RESIGN_ENABLED", True):
            return False
        if board.is_over:
            return False
        session = self.flow.session
        mode = session.mode if session is not None else PlayMode.SELF_PLAY
        if mode == PlayMode.COMPUTER:
            return board.current_player == Board.PLAYER_X
        return board.current_player in (Board.PLAYER_X, Board.PLAYER_O)

    def request_resign(self):
        if not self.resign_allowed():
            return False
        if getattr(self.flow, "dialog_active", False):
            return False
        session = self.flow.session
        mode = session.mode if session is not None else PlayMode.SELF_PLAY
        if mode == PlayMode.COMPUTER:
            title = "Bạn chắc chắn muốn đầu hàng?"
        else:
            player = "X" if self.board.current_player == Board.PLAYER_X else "O"
            title = f"{player} đầu hàng?"
        close_dialog = getattr(self.flow, "close_dialog", None)
        open_dialog = getattr(self.flow, "open_dialog", None)
        if not callable(open_dialog):
            return False
        self.flow.open_dialog(
            Dialog(
                title,
                [
                    ("Đầu hàng", self._confirm_resign_from_dialog),
                    ("Hủy", close_dialog if callable(close_dialog) else (lambda: None)),
                ],
                unicode=True,
            )
        )
        return True

    def _confirm_resign_from_dialog(self):
        close_dialog = getattr(self.flow, "close_dialog", None)
        if callable(close_dialog):
            close_dialog()
        confirm = getattr(self.flow, "confirm_resign", None)
        if callable(confirm):
            return confirm()
        return self.resign()

    def resign(self):
        if not self.resign_allowed():
            return False
        self.cancel_inference()
        self._failed_turn = None
        if not self.board.resign(self.board.current_player):
            return False
        reset = getattr(self.flow, "reset_evaluation", None)
        if callable(reset):
            reset()
        self.after_move(self.board)
        return True

    def request_evaluation(self):
        request = getattr(self.flow, "request_evaluation", None)
        if callable(request):
            return request()
        return False

    def prepare_evaluation_state(self):
        board = self.board
        if not board.is_over:
            return None
        if board.status not in (
            Board.STATUS_X_WINS,
            Board.STATUS_O_WINS,
            Board.STATUS_DRAW,
        ):
            return None
        session = self.flow.session
        mode = session.mode if session is not None else PlayMode.SELF_PLAY
        state = board.to_state()
        state["win_cells"] = [list(cell) for cell in board.win_cells]
        state["last_move"] = (
            list(board.last_move) if board.last_move is not None else None
        )
        state["mode"] = (
            mode.value if hasattr(mode, "value") else str(mode)
        )
        state["board_version"] = board.board_version
        return state

    def new_game(self, rule=None, bot=None):
        self.board.set_rule(rule)
        if bot is not None:
            self.set_bot(bot)
        elif self.active_bot is None or self.active_bot.rule_key != self.board.rule.key:
            self.set_bot(default_bot_for_rule(self.board.rule.key))
        else:
            greeting = self._dialogue_ctrl.reset(self.active_bot)
            self.bot_panel.set_bot(self.active_bot, greeting)
        self.board.reset()
        self.after_move(self.board)

    def _sync_action_buttons(self):
        board = self.board
        self.undo_button.set_enabled(bool(board.moves) and not board.is_over)
        self.resign_button.set_enabled(self.resign_allowed())
        self.evaluation_button.set_enabled(
            bool(getattr(settings, "GAME_EVAL_ENABLED", True)) and board.is_over
        )

    def after_move(self, board):
        self.status_label.set_text(self._status_text())
        self.rule_label.set_text(board.rule.board_label)
        self._sync_action_buttons()
        session = self.flow.session
        is_vs_bot = session is not None and session.mode == PlayMode.COMPUTER
        if is_vs_bot:
            if self.active_bot is None or self.active_bot.rule_key != board.rule.key:
                from botRoster import bot_by_id

                bot_id = getattr(session, "bot_id", None)
                bot = bot_by_id(bot_id, rule_key=board.rule.key)
                if session is not None:
                    session.bot_id = bot.bot_id
                self.set_bot(bot)
            elif session is not None and not getattr(session, "bot_id", None):
                session.bot_id = self.active_bot.bot_id
            if board.is_over and self.active_bot is not None:
                if board.status == Board.STATUS_O_WINS:
                    line = self._dialogue_ctrl.on_game_over(self.active_bot, "bot_win")
                    self.bot_panel.set_eval(1.0, line)
                elif board.status == Board.STATUS_X_WINS:
                    line = self._dialogue_ctrl.on_game_over(self.active_bot, "player_win")
                    self.bot_panel.set_eval(-1.0, line)
                else:
                    line = self._dialogue_ctrl.on_game_over(self.active_bot, "draw")
                    self.bot_panel.set_eval(0.0, line)
        else:
            self.bot_panel.set_bot(None, "")
        self.flow.after_move(board)

    def _is_opponent_turn(self):
        session = self.flow.session
        return (
            session is not None
            and session.mode == PlayMode.COMPUTER
            and self.board.current_player == Board.PLAYER_O
            and not self.board.is_over
        )

    def handle_event(self, event):
        if not self._is_opponent_turn():
            super().handle_event(event)
            return
        for button in (
            self.save_button,
            self.save_as_button,
            self.undo_button,
            self.rematch_button,
            self.home_button,
            self.settings_button,
        ):
            button.handle_event(event)

    def _choose_move(self, snapshot):
        opponent = self.opponent
        if opponent is None:
            bot = self.active_bot or default_bot_for_rule(snapshot.rule_key)
            key = (bot.bot_id, snapshot.rule_key, bot.mode, str(bot.resolved_model_path()))
            opponent = self._opponents.get(key)
            if opponent is None:
                import torch
                from modelPlayer import ModelPlayer

                torch.set_num_threads(1)
                opponent = self._opponents[key] = ModelPlayer(
                    bot.resolved_model_path(),
                    mode=bot.mode,
                )
        move = opponent.choose_move(snapshot)
        meta = getattr(opponent, "search_meta", None) or {}
        eval_value = float(meta.get("value", 0.0)) if isinstance(meta, dict) else 0.0
        return move, eval_value

    def _inference_position(self):
        if self.board.moves is not self._move_list:
            self._move_list = self.board.moves
            self._history_id = object()
        return (
            self._history_id, len(self.board.moves),
            self.board.current_player, self.board.rule.key,
        )

    def cancel_inference(self):
        self._history_id = object()
        self._failed_turn = None
        if self._inference is not None:
            self._inference[0].cancel()

    def close(self):
        self.cancel_inference()
        self._worker.shutdown(wait=False, cancel_futures=True)

    def advance_inference(self):
        """Run after flip so the player's move is visible before the AI starts."""
        if self._inference is not None:
            future, requested_position = self._inference
            if not future.done():
                return
            self._inference = None
            if (
                self._is_opponent_turn()
                and requested_position == self._inference_position()
                and not future.cancelled()
            ):
                try:
                    result = future.result()
                    if isinstance(result, tuple) and len(result) == 2 and not isinstance(result[0], int):
                        move, eval_value = result
                    else:
                        move, eval_value = result, 0.0
                except Exception:
                    logger.exception("Caro inference failed")
                    move, eval_value = None, 0.0
                if move is None or not self.board.place(*move):
                    self._failed_turn = requested_position
                    self.status_label.set_text("AI move unavailable")
                elif self.active_bot is not None and not self.board.is_over:
                    self._bot_eval = eval_value
                    line = self._dialogue_ctrl.on_eval(
                        self.active_bot, len(self.board.moves), eval_value
                    )
                    self.bot_panel.set_eval(eval_value, line)

        if not self._is_opponent_turn():
            return
        position = self._inference_position()
        if position == self._failed_turn:
            return
        board = self.board
        snapshot = InferenceBoard(
            board.rows, board.cols, tuple(map(tuple, board.grid)), tuple(board.moves),
            board.current_player, board.is_over, board.rule.key, self._history_id,
        )
        self._inference = self._worker.submit(self._choose_move, snapshot), position

    def _status_text(self):
        board = self.board
        session = self.flow.session
        is_computer = session is not None and session.mode == PlayMode.COMPUTER
        if board.end_reason == Board.END_REASON_RESIGN:
            if is_computer:
                if board.resigned_by == "X":
                    return "Bạn đã đầu hàng — AI thắng"
            else:
                if board.resigned_by == "X":
                    return "O thắng (X đầu hàng)"
                if board.resigned_by == "O":
                    return "X thắng (O đầu hàng)"
        if is_computer:
            if board.status == Board.STATUS_X_WINS:
                return "You win!"
            if board.status == Board.STATUS_O_WINS:
                return "AI wins!"
            if board.is_over:
                return "Draw"
            if board.current_player == Board.PLAYER_X:
                return "Your turn (X)"
            return "AI turn (O)"
        if board.status == Board.STATUS_X_WINS:
            return "X wins!"
        if board.status == Board.STATUS_O_WINS:
            return "O wins!"
        if board.status == Board.STATUS_DRAW:
            return "Draw"
        player = "X" if board.current_player == Board.PLAYER_X else "O"
        return "Turn: %s" % player

    def arrange(self, surface):
        center_x = surface.get_width() // 2
        self.board.rect.midtop = (center_x, settings.BOARD_MARGIN)
        self.status_label.rect.midleft = (
            self.board.rect.right + settings.STATUS_GAP,
            self.board.rect.top + 46,
        )
        self.rule_label.rect.midleft = (
            self.board.rect.right + settings.STATUS_GAP,
            self.status_label.rect.bottom + settings.RULE_LABEL_GAP,
        )
        self.bot_panel.rect.topleft = (
            self.board.rect.right + settings.STATUS_GAP,
            self.rule_label.rect.bottom + 24,
        )
        self.save_button.rect.topleft = (
            settings.BUTTON_MARGIN,
            settings.BUTTON_MARGIN,
        )
        self.save_as_button.rect.topleft = (
            self.save_button.rect.right + settings.SAVE_GAP,
            settings.BUTTON_MARGIN,
        )
        self.rematch_button.rect.topright = (
            surface.get_width() - settings.BUTTON_MARGIN,
            settings.BUTTON_MARGIN,
        )
        self.undo_button.rect.topright = (
            self.rematch_button.rect.left - settings.SAVE_GAP,
            settings.BUTTON_MARGIN,
        )
        offset = (settings.BUTTON_WIDTH + settings.BUTTON_GAP) // 2
        y = surface.get_height() - settings.BUTTON_MARGIN - settings.BUTTON_HEIGHT // 2
        self.home_button.rect.center = (center_x - offset, y)
        self.settings_button.rect.center = (center_x + offset, y)
        self.resign_button.rect.midleft = (settings.BUTTON_MARGIN, y)
        self.evaluation_button.rect.midright = (
            surface.get_width() - settings.BUTTON_MARGIN,
            y,
        )

    def _get_bot_bg(self, surface):
        if self.active_bot is None:
            return self.background(surface)
        path = self.active_bot.resolved_bg_path()
        size = surface.get_size()
        key = (str(path), size)
        if key in self._bg_cache:
            return self._bg_cache[key]
        if path is not None and path.is_file():
            import pygame
            try:
                img = pygame.image.load(str(path)).convert()
                img = pygame.transform.smoothscale(img, size)
                # Subtle dark scrim so board and HUD stay crisp
                scrim = pygame.Surface(size, pygame.SRCALPHA)
                scrim.fill((8, 10, 20, 110))
                img.blit(scrim, (0, 0))
                self._bg_cache[key] = img
                return img
            except pygame.error:
                pass
        return self.background(surface)

    def _get_character_cutout(self, height):
        if self.active_bot is None:
            return None
        if self._bot_eval >= 0.25 or self.board.status == Board.STATUS_O_WINS:
            expr = "happy"
        elif self._bot_eval <= -0.25 or self.board.status == Board.STATUS_X_WINS:
            expr = "tense"
        else:
            expr = "idle"
        path = self.active_bot.resolved_fullbody_path(expr)
        key = (str(path), height)
        if key in self._char_cache:
            return self._char_cache[key]
        if path is not None and path.is_file():
            import pygame
            try:
                raw = pygame.image.load(str(path)).convert_alpha()
                scale = height / max(1, raw.get_height())
                w = max(1, int(raw.get_width() * scale))
                img = pygame.transform.smoothscale(raw, (w, height))
                self._char_cache[key] = img
                return img
            except pygame.error:
                pass
        return None

    @staticmethod
    def _draw_lightning_edge(surface, start, end, color, seed_offset, t):
        import math, pygame
        x1, y1 = start
        x2, y2 = end
        dx, dy = x2 - x1, y2 - y1
        length = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / length, dx / length
        steps = 12
        pts = [(x1, y1)]
        for i in range(1, steps):
            frac = i / steps
            jitter = (
                math.sin(t * 14.0 + i * 2.7 + seed_offset) * 5.0
                + math.cos(t * 23.0 + i * 4.3 + seed_offset) * 3.0
            )
            pts.append((x1 + dx * frac + nx * jitter, y1 + dy * frac + ny * jitter))
        pts.append((x2, y2))
        pygame.draw.lines(surface, color, False, pts, 3)
        pygame.draw.lines(surface, (235, 250, 255), False, pts, 1)

    def render(self, surface):
        import math, pygame
        surface.blit(self._get_bot_bg(surface), (0, 0))
        self._render_bg_fx(surface)
        t = pygame.time.get_ticks() * 0.001

        # Glowing magenta/cyan chamfered board frame + crackling lightning arcs
        frame = self.board.rect.inflate(18, 18)
        accent = self.active_bot.accent_color if self.active_bot else settings.NEON_CYAN
        pygame.draw.rect(surface, (10, 14, 24), frame, border_radius=12)
        pygame.draw.rect(surface, (*accent, 110), frame, width=5, border_radius=12)
        pygame.draw.rect(surface, settings.NEON_CYAN, frame, width=2, border_radius=12)

        self._draw_lightning_edge(surface, frame.topleft, frame.topright, settings.NEON_CYAN, 0.0, t)
        self._draw_lightning_edge(surface, frame.topright, frame.bottomright, settings.NEON_CYAN, 1.7, t)
        self._draw_lightning_edge(surface, frame.bottomright, frame.bottomleft, accent, 3.1, t)
        self._draw_lightning_edge(surface, frame.bottomleft, frame.topleft, accent, 4.9, t)

        # Pulsing corner plasma nodes
        pulse = 0.5 + 0.5 * math.sin(t * 5.0)
        for cx, cy in (frame.topleft, frame.topright, frame.bottomright, frame.bottomleft):
            pygame.draw.circle(surface, (*accent, int(70 + 80 * pulse)), (cx, cy), int(10 + 4 * pulse))
            pygame.draw.circle(surface, settings.NEON_CYAN, (cx, cy), 4)
            pygame.draw.circle(surface, (240, 252, 255), (cx, cy), 2)

        # Draw board & UI sprites
        self._draw_board_frame(surface, self.board.rect, accent)
        self.sprites.draw(surface)
        self._draw_board_glass(surface, self.board.rect)

        # Overlapping full-body character cutout on the left side
        if self.active_bot is not None and self.flow.session is not None and self.flow.session.mode == PlayMode.COMPUTER:
            cutout = self._get_character_cutout(int(surface.get_height() * 0.80))
            if cutout is not None:
                bob = int(math.sin(t * 2.2) * 5)
                x = max(8, self.board.rect.left - cutout.get_width() + 70)
                y = surface.get_height() - cutout.get_height() - 10 + bob
                surface.blit(cutout, (x, y))
