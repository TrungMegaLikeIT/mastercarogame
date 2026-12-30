"""Navigation, dialogs and the save/leave guard."""
from botChooser import BotChooser
from botRoster import add_custom_bot, bot_by_id
from dialog import Dialog
from evaluationService import EvaluationService
from fileListView import FileListView
from gameEvaluation import (
    TERMINAL_STATUSES,
    snapshot_from_state,
    terminal_info_for,
)
from gameRule import DEFAULT_RULE, rule_by_key
import logging
from ruleChooser import RuleChooser
from saveStore import SaveStore, sanitize
from session import GameSession
from states import PlayMode, ScreenState
from TextBox import TextBox
import settings
import storyProgress


logger = logging.getLogger(__name__)


class EvaluationView(dict):
    """Read-only view that supports both mapping and attribute access."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:  # pragma: no cover - defensive
            raise AttributeError(name) from exc


class GameFlow:
    """Coordinates screens, dialogs and the game session."""

    def __init__(
        self,
        navigate,
        open_dialog,
        close_dialog,
        quit_app,
        store=None,
        state_getter=None,
        evaluation_service=None,
        evaluator=None,
    ):
        self.navigate = navigate
        self.open_dialog = open_dialog
        self.close_dialog = close_dialog
        self.quit_app = quit_app
        self.store = store or SaveStore()
        self.session = None
        self.game = None
        self.story_game = None
        self.story_scene = None
        self.dialog_active = False
        self._state_getter = state_getter
        self.state = ScreenState.START
        self._snapshot_counter = 0
        self._evaluation_epoch = 0
        self._history_token = 0
        self._snapshot = None
        self.evaluation_service = (
            evaluation_service
            if evaluation_service is not None
            else EvaluationService(evaluator=evaluator)
        )
        self.eval_service = self.evaluation_service

    def _state_now(self):
        if self._state_getter is not None:
            try:
                return self._state_getter()
            except Exception:
                pass
        return self.state

    # -- Game Evaluation --------------------------------------------------
    def reset_evaluation(self):
        """Cancel pending evaluation work and forget the current snapshot."""
        self._evaluation_epoch += 1
        try:
            self.evaluation_service.cancel()
        except Exception:
            pass
        self._snapshot = None

    def request_evaluation(self):
        if not getattr(settings, "GAME_EVAL_ENABLED", True):
            return False
        if self._state_now() != ScreenState.GAME:
            return False
        if self.dialog_active:
            return False
        if self.game is None or self.session is None:
            return False
        try:
            state = self.game.prepare_evaluation_state()
        except Exception:
            logger.warning("Could not prepare evaluation state", exc_info=True)
            return False
        if not state or state.get("status") not in TERMINAL_STATUSES:
            return False
        try:
            self._snapshot_counter += 1
            self._evaluation_epoch += 1
            snapshot = snapshot_from_state(
                state,
                mode_value=state.get("mode", ""),
                snapshot_id=self._snapshot_counter,
                epoch=self._evaluation_epoch,
            )
            terminal_info_for(snapshot)
        except Exception:
            logger.warning("Could not build evaluation snapshot", exc_info=True)
            return False
        self._snapshot = snapshot
        self._history_token += 1
        try:
            if isinstance(self.evaluation_service, EvaluationService):
                token = self.evaluation_service.start(snapshot)
            elif hasattr(self.evaluation_service, "start"):
                token = self.evaluation_service.start(snapshot)
            else:
                token = self.evaluation_service.request(snapshot)
        except Exception:
            logger.warning("Could not start evaluation service", exc_info=True)
            self._snapshot = None
            return False
        if token is None and isinstance(self.evaluation_service, EvaluationService):
            self._snapshot = None
            return False
        self.navigate(ScreenState.EVALUATION)
        return True

    def close_evaluation(self):
        if self._state_now() != ScreenState.EVALUATION:
            return False
        snapshot = self._snapshot
        try:
            if snapshot is not None:
                try:
                    self.evaluation_service.cancel(epoch=snapshot.epoch)
                except TypeError:
                    self.evaluation_service.cancel(snapshot.epoch)
            else:
                self.evaluation_service.cancel()
        except Exception:
            pass
        self._snapshot = None
        self._evaluation_epoch += 1
        self.navigate(ScreenState.GAME)
        return True

    def current_evaluation(self):
        if self._snapshot is None:
            return None
        snapshot = self._snapshot
        service = self.evaluation_service
        current = {}
        try:
            current = service.current() or {}
        except Exception:
            current = {}
        frames = current.get("frames") or snapshot.frames
        result = current.get("result")
        position_frames = [f for f in frames if not getattr(f, "result_frame", False)]
        total = current.get("total", len(position_frames))
        evaluated = current.get(
            "evaluated",
            sum(1 for f in position_frames if getattr(f, "position_score", None) is not None),
        )
        fallback_frames = current.get(
            "fallback_frames",
            sum(1 for f in position_frames if getattr(f, "fallback_used", False)),
        )
        pending = bool(current.get("pending", False))
        complete = bool(current.get("complete", result is not None and not pending))
        needed_frames = [
            f for f in position_frames if not getattr(f, "terminal", False)
        ]
        all_fallback = bool(
            complete
            and len(needed_frames) > 0
            and fallback_frames >= len(needed_frames)
        )
        return EvaluationView(
            snapshot=snapshot,
            snapshot_id=snapshot.snapshot_id,
            epoch=snapshot.epoch,
            frames=frames,
            result=result,
            pending=pending,
            complete=complete,
            error=current.get("error"),
            evaluated=evaluated,
            total=total,
            fallback_frames=fallback_frames,
            all_fallback=all_fallback,
            some_fallback=bool(fallback_frames > 0),
            service=service,
        )

    def confirm_resign(self):
        if self._state_now() != ScreenState.GAME:
            return False
        if self.dialog_active:
            return False
        if self.game is None:
            return False
        return bool(self.game.resign())

    def close(self):
        service = self.evaluation_service
        closer = getattr(service, "close", None)
        if not callable(closer):
            closer = getattr(service, "shutdown", None)
        if callable(closer):
            try:
                closer()
            except Exception:
                pass

    def shutdown(self):
        self.close()

    def set_game(self, game):
        self.game = game
        self.session = GameSession(game.board, self.store)

    def set_story_game(self, story_game):
        self.story_game = story_game

    def set_story_scene(self, story_scene):
        self.story_scene = story_scene

    bot_rule_key = None

    # -- Story Mode -------------------------------------------------------
    def open_story(self):
        self.navigate(ScreenState.STORY)

    def new_story(self):
        storyProgress.new_run()
        if self.story_scene is not None:
            self.story_scene.start_new()
        self.navigate(ScreenState.STORY_SCENE)
        return True

    def continue_story(self):
        data = storyProgress.load()
        if not data["started"] or self.story_scene is None:
            return False
        self.story_scene.resume()
        self.navigate(ScreenState.STORY_SCENE)
        return True

    def enter_story_battle(self, stage_key):
        if stage_key not in settings.STORY_BATTLES or self.story_game is None:
            return False
        self.story_game.start_battle(stage_key)
        self.navigate(ScreenState.STORY_GAME)
        return True

    def finish_story_battle(self, stage_key, won):
        if won:
            storyProgress.complete_battle(stage_key)
        if self.story_scene is not None:
            self.story_scene.resume()
        self.navigate(ScreenState.STORY_SCENE)
        return True

    def retry_story_checkpoint(self):
        data = storyProgress.load()
        checkpoint = data.get("checkpoint")
        if not checkpoint:
            return False
        data["pc"] = checkpoint["pc"]
        data["threads"] = checkpoint["threads"]
        data["bonds"] = dict(checkpoint["bonds"])
        data["flags"] = dict(checkpoint["flags"])
        data["unlocked_items"] = sorted(
            set(data["unlocked_items"]) | set(checkpoint["unlocked_items"])
        )
        data["scene_vars"] = dict(checkpoint.get("scene_vars", {}))
        storyProgress.save(data)
        self.close_dialog()
        if self.story_scene is not None:
            self.story_scene.resume()
        self.navigate(ScreenState.STORY_SCENE)
        return True

    def story_tear_continue(self):
        data = storyProgress.load()
        data["flags"]["cheat_sheet"] = False
        storyProgress.save(data)
        self.close_dialog()
        return data

    def finish_story_ending(self, name):
        data = storyProgress.record_ending(name)
        if name == "true":
            data["finished"] = True
            storyProgress.save(data)
            data = storyProgress.load()
        return data

    # -- starting / continuing -------------------------------------------
    def choose_mode(self):
        """New Game opens the mode screen (computer or self-play)."""
        self.navigate(ScreenState.MODE)

    def back_to_start(self):
        self.reset_evaluation()
        self.navigate(ScreenState.START)

    def choose_rule(self, mode=PlayMode.SELF_PLAY):
        """Hộp thoại chọn luật chơi sau khi đã chọn chế độ chơi."""
        chooser = RuleChooser(
            on_choose=lambda rule: self._start_with_rule(rule, mode)
        )
        self.open_dialog(
            Dialog(
                "Choose a rule",
                [("Cancel", self.close_dialog)],
                widgets=[chooser],
                height=settings.RULE_DIALOG_HEIGHT,
            )
        )

    def _start_with_rule(self, rule, mode=PlayMode.SELF_PLAY):
        self.close_dialog()
        if mode == PlayMode.COMPUTER:
            self.open_bots(rule_key=rule.key)
            return
        self.new_game(rule, mode)

    def new_game(self, rule=None, mode=None):
        self.reset_evaluation()
        mode = mode or PlayMode.SELF_PLAY
        if self.session is not None:
            self.session.start_new(mode)
        if self.game is not None:
            self.game.new_game(rule or DEFAULT_RULE)
        self.navigate(ScreenState.GAME)

    def after_move(self, board):
        if self.session is not None:
            self.session.ensure_tmp()

    def undo(self):
        if self.game is not None:
            return self.game.undo()
        return False

    def save(self):
        """Save into the linked file; a nameless session asks for a name first."""
        if self.session is None:
            return
        if self.session.file_name is None:
            self._ask_save_as(lambda: None)
            return
        self.session.save()

    def save_as(self):
        if self.session is None:
            return
        self._ask_save_as(lambda: None)

    def tick(self):
        """Called every frame; GameSession decides when an autosave is due."""
        if self.session is not None:
            self.session.tick()

    def open_continue(self):
        saves = self.store.list_saves()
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
        self.reset_evaluation()
        session = self.session
        if session is not None:
            session.load(name)
        if self.game is not None:
            if session is not None and session.mode == PlayMode.COMPUTER:
                bot = bot_by_id(session.bot_id, rule_key=self.game.board.rule.key)
                session.bot_id = bot.bot_id
                self.game.set_bot(bot)
            else:
                if session is not None:
                    session.bot_id = None
                self.game.set_bot(None)
            self.game.after_move(self.game.board)
            # Normalize legacy saves: bot_id metadata may be added without board changes.
            if session is not None and session.file_name is not None:
                session.saved_state = session._state()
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
        def guarded_complete():
            self.reset_evaluation()
            complete()

        self.open_dialog(
            Dialog(
                "Do you want to quit?",
                [
                    ("Yes", lambda: self._confirmed_leave(guarded_complete)),
                    ("No", self.close_dialog),
                ],
            )
        )

    def _leave_without_saving(self, complete):
        self.close_dialog()
        complete()

    def _confirmed_leave(self, complete):
        self.close_dialog()
        session = self.session
        if session is not None and (session.is_tmp() or session.dirty()):
            self._ask_save(complete)
        else:
            complete()

    def _ask_save(self, complete):
        self.open_dialog(
            Dialog(
                "Save before leaving?",
                [
                    ("Save", lambda: self._save_and_leave(complete)),
                    ("Save As", lambda: self._save_as(complete)),
                    ("Discard", lambda: self._leave_without_saving(complete)),
                ],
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

    # -- bot roster & custom bots ------------------------------------------
    def open_bots(self, rule_key=None):
        if rule_key is None:
            rule_key = getattr(self, "bot_rule_key", None) or DEFAULT_RULE.key
        self.bot_rule_key = rule_key
        self.navigate(ScreenState.BOTS)

    def start_vs_bot(self, bot):
        self._play_selected_bot(bot)

    def _play_selected_bot(self, bot):
        self.close_dialog()
        self.reset_evaluation()
        rule = rule_by_key(bot.rule_key)
        if self.session is not None:
            self.session.start_new(PlayMode.COMPUTER, bot_id=bot.bot_id)
        if self.game is not None:
            self.game.new_game(rule, bot=bot)
        self.navigate(ScreenState.GAME)

    def open_add_bot(self):
        """Step-by-step dialog to register a custom .pth bot with config."""
        name_box = TextBox("", caption="Bot name", max_length=24)
        name_box.activate()

        def next_model():
            name = name_box.text.strip()
            if not name:
                return
            self._ask_bot_model(name)

        self.open_dialog(
            Dialog(
                "Add Custom Bot (1/3)",
                [("Next", next_model), ("Cancel", self.open_bots)],
                widgets=[name_box],
                unicode=True,
            )
        )

    def _ask_bot_model(self, name):
        path_box = TextBox("caro_model.pth", caption="Model .pth path", max_length=200)
        path_box.activate()

        def next_cfg():
            model_path = path_box.text.strip()
            if not model_path:
                return
            self._ask_bot_config(name, model_path)

        self.open_dialog(
            Dialog(
                "Add Custom Bot (2/3)",
                [("Next", next_cfg), ("Back", self.open_add_bot)],
                widgets=[path_box],
                unicode=True,
            )
        )

    def _ask_bot_config(self, name, model_path):
        cfg_box = TextBox(
            "normal,hybrid,1400,analytical",
            caption="rule,mode,elo,tone",
            max_length=120,
        )
        cfg_box.activate()

        def finish():
            parts = [p.strip() for p in cfg_box.text.split(",")]
            rule_key = parts[0] if len(parts) > 0 and parts[0] in ("normal", "vietnam") else "normal"
            mode = parts[1] if len(parts) > 1 and parts[1] in ("hybrid", "cnn") else "hybrid"
            try:
                elo = int(parts[2]) if len(parts) > 2 else 1400
            except ValueError:
                elo = 1400
            tone = parts[3] if len(parts) > 3 else "analytical"
            add_custom_bot(
                name=name,
                model_path=model_path,
                rule_key=rule_key,
                mode=mode,
                elo=elo,
                personality=tone,
            )
            self.open_bots()

        self.open_dialog(
            Dialog(
                "Add Custom Bot (3/3)",
                [("Save Bot", finish), ("Back", lambda: self._ask_bot_model(name))],
                widgets=[cfg_box],
                unicode=True,
            )
        )

    # -- settings ----------------------------------------------------------
    def open_settings(self):
        self.navigate(ScreenState.SETTINGS)

    def return_to_game(self):
        self.navigate(ScreenState.GAME)
