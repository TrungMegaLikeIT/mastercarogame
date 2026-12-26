"""Navigation, dialogs and the save/leave guard."""
from botChooser import BotChooser
from botRoster import add_custom_bot
from dialog import Dialog
from fileListView import FileListView
from gameRule import DEFAULT_RULE, rule_by_key
from ruleChooser import RuleChooser
from saveStore import SaveStore, sanitize
from session import GameSession
from states import PlayMode, ScreenState
from TextBox import TextBox
import settings
import storyProgress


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
        self.story_game = None
        self.story_scene = None
        self.dialog_active = False

    def set_game(self, game):
        self.game = game
        self.session = GameSession(game.board, self.store)

    def set_story_game(self, story_game):
        self.story_game = story_game

    def set_story_scene(self, story_scene):
        self.story_scene = story_scene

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
        self.new_game(rule, mode)

    def new_game(self, rule=None, mode=None):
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
    def open_bots(self):
        self.navigate(ScreenState.BOTS)

    def start_vs_bot(self, bot):
        self._play_selected_bot(bot)

    def _play_selected_bot(self, bot):
        self.close_dialog()
        rule = rule_by_key(bot.rule_key)
        if self.session is not None:
            self.session.start_new(PlayMode.COMPUTER)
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
