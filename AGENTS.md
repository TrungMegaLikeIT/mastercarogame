# AGENTS.md

## Project
Cờ Caro (Omok) game written in **Python 3.14 + pygame-ce** (imported as `pygame`).
`README.md` is in Vietnamese and is the **authoritative spec** (week 1 + week 2) — its constraints are
grading requirements, not suggestions. `ARCHITECTURE.md` holds the design (class diagram, Mermaid flows,
function specs, the 25 answered questions).

## Run
- `python src/main.py` from the repo root. Modules are flat (`src/` is on `sys.path`) — no package,
  build or codegen step.
- Dependencies: `pip install -r requirements.txt` (`pygame-ce` and `torch` for the AI opponent).
- Headless regression check (no display needed): `python src/smoke_test.py`. Run it after touching
  screens, board, persistence or flow — the repo has no CI, so this is the safety net.
- Runtime data lives in `user_data/` (git-ignored): `setting.ini` (`[User] username`),
  `saves/*.data` (one JSON save per file), `saves/session.tmp` (linked file of a new game).

## Architecture rules (from README — do not violate)
- OOP, SOLID, **composition over inheritance**, low coupling / high cohesion, KISS.
- **Max 2 inheritance levels, excluding pygame base types.** Today: `Button`, `Board`, `Label`,
  `TextBox`, `FileListView`, `RuleChooser` inherit `pygame.sprite.Sprite`;
  `StartScreen`/`ModeScreen`/`SettingScreen`/`GameScreen` and `Dialog` inherit `Screen`. Never grow
  these chains deeper (`Dialog` has **no** subclasses — it is configured through `actions`/`widgets`).
- **Scene switching uses the `ScreenState` enum + pre-created screen objects — never boolean flags.**
  All screens (including `StoryScreen` and `StoryGameScreen`) are built once in `App.__init__`; a
  transition only changes `App.state` (plus `SettingScreen.configure(source_state)`, `StoryScreen.refresh()`,
  `BotScreen.refresh()`). A modal is the object `App.dialog` (`None | Dialog`), not a boolean.
- Every visual comes from `assets.load()` (Kenney pack in `assets/`). Button labels are **rendered at
  runtime** (`Button.text`, font from `assets.font`) over 9-sliced `assets/ui/buttons/<color>_<style>.png`
  — never draw extra text on a baked-label image (the old `btn_*.png` are history, in `assets/removed/`).
- All tunables live in `settings.py`; new module files use camelCase (`saveStore.py`, `modeScreen.py`).

## File map (flat modules, run everything from repo root)
- `main.py` — process bootstrap (`pygame.init` + `pygame.font.init` → `App().run()`).
- `app.py` — `App(store=None, opponent=None)`: window, main loop, event routing (`handle_event`/
  `handle_key`), dialog overlay, `navigate()`, `in_game()`. While in GAME with no dialog it calls
  `GameScreen.play_opponent_turn()` each frame.
- `states.py` — `ScreenState` enum (START, MODE, SETTINGS, GAME) and `PlayMode` enum
  (COMPUTER, SELF_PLAY) with `from_save()`.
- `screen.py` — `Screen` base: sprite group, `layout()`/`arrange()`, event fan-out, update, render,
  cached background.
- `startScreen.py` — New Game (→ mode screen) / Continue / Settings.
- `modeScreen.py` — `ModeScreen`: "Computer" / "Tự chơi" / Back; the mode is passed to
  `flow.choose_rule(mode)`.
- `settingScreen.py` — `configure(source_state)`, username box, Back to Game / Back to Start.
- `gameScreen.py` — board + status label + rule label + Save / Save As (top-left) + Home / Settings;
  `after_move()` updates the labels and tells the flow (`.tmp` creation); `play_opponent_turn()` lets
  the AI play O in COMPUTER mode (human X always starts); `handle_event()` blocks board clicks on the
  AI turn.
- `board.py` — `Board`: grid, `moves`, `current_player`, `status`, `last_move`, `win_cells`, `rule`;
  `place()`, `cell_at()`, `reset()`, `set_rule()`, `to_state()`/`load_state()`; hover/last/win tiles,
  pieces `x_red.png`/`o_blue.png`; the win line is decided by `self.rule.accepts(...)`.
- `gameRule.py` — win rules (composition): `WinRule`, `NormalRule` (5+ wins), `VietnamRule`
  (chặn 2 đầu — 5 wins unless both ends blocked), `RULES`, `DEFAULT_RULE`, `rule_by_key()`.
- `ruleChooser.py` — `RuleChooser` widget: the rule cards inside the "Choose a rule" dialog.
- `label.py` — text `Label` sprite (`unicode=True` for Vietnamese text).
- `Button.py` — runtime-text button (9-slice, hover, disabled, `unicode`, `_fit_text` elision).
- `TextBox.py` — generic editable text box (caption, max length, `on_change`, blinking cursor).
- `dialog.py` — generic modal `Dialog(Screen)` (title, `actions`, arbitrary `widgets`, custom height).
- `fileListView.py` — scrollable save list: name + date + rule, Rename/Delete pills, wheel +
  draggable scrollbar.
- `flow.py` — `GameFlow`: mode/rule picker (`choose_mode`, `choose_rule(mode)`), new game
  (`new_game(rule, mode)`), continue, save / save as, leave guard, autosave tick.
- `session.py` — `GameSession`: linked file (`.tmp` or `.data`), `mode`, `dirty`, `ensure_tmp()`, save,
  autosave; every saved state includes `"mode"`.
- `items.py` — Story Mode item catalog (`ItemDef`, 13 items), drop groups (Epic / Heal / Other),
  `roll_item()` / `roll_starting_items()` with weights in `settings.STORY_DROP_WEIGHTS`.
- `storyProgress.py` — `user_data/story.json` progress (`{unlocked, completed}`), `load()`, `save()`,
  `is_unlocked()`, `is_completed()`, `complete_stage()`, test hook `use_file()`.
- `storyBattle.py` — `StoryBattle` rules engine: HP/DMG/Combo per side, 3 item slots each, Line of 5
  damage + erase, `use_item()` (real effects for all 13 items), Lock/Dark lock turns, Chocolate bar
  blocking, Can't-move penalty + board reset, Final Boss multi-bar HP, status synced to `Board`.
- `storyGuide.py` — `GuidePanel` wrapped bullet widget, full `GUIDE_LINES` and brief `SUMMARY_LINES`.
- `storyScreen.py` — `StoryScreen` hub: brief guide panel, Guide dialog, 3 stage buttons (locked/cleared)
  from `storyProgress`, Back to Start.
- `storyGameScreen.py` — `StoryGameScreen`: board (`clear_lines=True`, Normal rule), HP/Combo/DMG/item
  panels, item buttons, End Turn, Save-less flow, result overlay; records cleared stage once on win.
  Story battles never touch `flow.session`, SaveStore or Continue.
- `docs/AI_ITEM_TRAINING_PLAN.md` — plan for training an AI that uses items in Story Mode (MDP,
  state/action encoding, architecture, PPO curriculum, evaluation, integration).
- `saveStore.py` — `SaveStore`: `.data` IO, sorted listing, rename, delete, `unique_name()`.
- `modelPlayer.py` — `ModelPlayer`: loads a PyTorch checkpoint (`caro_model.pth` freestyle or
  `vncaromodel.pth` Vietnamese-rule), `choose_move(board)` returns the model's best empty `(row, col)`
  for `board.current_player`. Loaded lazily by `GameScreen` on the first AI turn unless
  `App(opponent=...)` injected one (smoke test injects `FakeOpponent`). `GameScreen` keeps one model
  per rule (`_opponents`): `vietnam` → `vncaromodel.pth`, else `caro_model.pth`.
- `caro_model.pth` — freestyle policy-network checkpoint (`format_version` 91, `rule` `freestyle`).
- `vncaromodel.pth` — Vietnamese-rule policy-network checkpoint (`format_version` 91-vn-2, `rule`
  `caro-vn-overline-always-edge-blocked`), tuned for the chặn 2 đầu rule; same arch as `caro_model.pth`.
- `settings.py` — every tunable (display, UI, board, dialog, rule chooser, autosave).
- `assets.py` — `load(*path)`, `font(size, unicode)`, `nine_slice()`; the only asset loader.
- `config.py` — username in `user_data/setting.ini`; `use_file()` redirects it for tests.
- `textures.py` — `solid_texture(size, color)`, the only texture factory.
- `smoke_test.py` — headless regression check.

## Verified behavior (see `smoke_test.py`)
- Start screen is the initial scene: **New Game → MODE screen, Continue → save list, Settings →
  SETTINGS**. Mode screen offers **Computer** (vs AI) and **Tự chơi** (two players), plus Back
  (Esc also returns to Start); choosing a mode opens the "Choose a rule" dialog, Cancel/Esc closes it
  and stays on the mode screen; choosing a rule starts the game. Human is always X and moves first;
  AI is O.
- Two win rules: **normal** (5+ in a row wins) and **vietnam** (chặn 2 đầu — exactly 5 wins unless
  **both ends are blocked**; blocking only one end still wins; the board edge counts as blocked; 6+
  always wins). The rule is chosen in the "Choose a rule" dialog, kept by `Board.rule`, stored in the
  save file under `"rule"` (missing/unknown → default rule), shown in the game screen rule label and
  in the Continue list.
- Game screen: 15×15 board (cell 36px, 540px) with red X / blue O stones, orange last-move tile and
  green winning tiles; status label right of the board (`Turn: X`, `X wins!`, `O wins!`, `Draw`;
  computer mode: `Your turn (X)`, `AI turn (O)`, `You win!`, `AI wins!`) plus a rule label underneath.
- COMPUTER mode: after each human X move the AI (O) picks and places a move automatically; the board
  ignores clicks during the AI turn. The opponent model is chosen by rule: vietnam → `vncaromodel.pth`,
  normal/other → `caro_model.pth` (cached per rule in `GameScreen._opponents`). Save files store
  `"mode"` (`computer` / `self_play`); loading a save restores the mode (old saves without `"mode"`
  default to self-play); in computer mode the AI resumes if it is O's turn. SELF_PLAY never calls the
  opponent.
- ≥ `WIN_LENGTH` (5) in a row wins and locks the board; a full board without a line is a draw.
- Settings: from START one button "Back to Start" and an editable username box; from GAME also
  "Back to Game" and a read-only box. Same `SettingScreen` instance every time (`configure()` only).
- Leaving the game (Home, Back to Start reached from GAME, **Esc**, window **QUIT**) asks
  "Do you want to quit?" — Yes → save flow, No → leave **without** saving, Cancel → stay.
  The save flow ("Save before leaving?") appears only when the session is a `.tmp` or has unsaved
  changes: **Save** (nameless session behaves as Save As) / **Save As** / **Discard**.
- A new game creates `saves/session.tmp` on its **first stone**; autosave runs every
  `settings.AUTOSAVE_MS` (45 s) into the currently linked file and marks the session clean; the `.tmp`
  is deleted after a real save. Continue lists only `.data` files, newest first, with rename/delete.
- Hotkeys: **Ctrl+S** save, **Ctrl+Shift+S** save as, **Esc** quit flow (menus: back), **F11**
  fullscreen.
- **Story Mode** (separate from PvP / Vs AI): Start button `Story Mode` opens the hub
  (`ScreenState.STORY`) with a brief guide panel, `Guide` dialog (full rules), 3 sequential stages
  (`Normal Enemy` 100 HP / 7 DMG, `Boss` 200 HP / 15 DMG, `Final Boss` 250 × 2 HP / 25 DMG) and
  Back. Winning a stage unlocks the next and persists `{unlocked, completed}` in
  `user_data/story.json`; locked stages are disabled; stages are played as local 2-player on a
  Normal-rule board (`Board.clear_lines=True`). Story battles use `StoryBattle`: HP 100 / DMG 10
  for Player X, per-side Combo, 3 random item slots per side, max 1 item per turn (real effects,
  see spec), Line of 5 deals base DMG + Combo then erases the line, no-score turns reset that
  side's Combo, full board without a line costs `2 × enemy base DMG` and resets the board. Lock
  locks the opponent's move (items + End Turn allowed); Dark lock skips their whole next turn.
  Story games are not saved to Continue and do not touch `flow.session`; Esc leaves Story Game to
  the hub and Esc in the hub returns to Start.

## Gotchas
- `Kenney Future.ttf` has **no Vietnamese diacritics** — user text (username, file names, "Tự chơi")
  must use `assets.font(size, unicode=True)` / `Button(..., unicode=True)`.
- `board_bg.png` has translucent pixels: `Screen.background()` composites it onto an opaque
  `settings.BACKGROUND_COLOR` surface, otherwise the previous frame ghosts through.
- In `Board._redraw()` the last-move / win / hover tiles are drawn **before** the pieces, or they hide
  the stones.
- `assets/kenney_ui-pack/` and `assets/kenney_boardgame-pack/` are git-ignored; the images the game
  uses are copied into tracked folders (`assets/ui/buttons/`, `board/`, `pieces/`, `panels/`, `fonts/`).
- `user_data/` is git-ignored; tests inject `SaveStore(<temp dir>)` into `App(store=...)` and redirect
  `config.use_file(<temp ini>)`. `App(opponent=...)` injects a fake opponent for headless tests.
- Screens are never re-created on transitions; `SettingScreen.configure()` must reset `_laid_out_size`
  so `arrange()` re-runs after the button set changes.
