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
  All screens (including `StoryScreen`, `StorySceneScreen` and `StoryGameScreen`) are built once in
  `App.__init__`; a transition only changes `App.state` (plus
  `SettingScreen.configure(source_state)`, `StoryScreen.refresh()`, `BotScreen.refresh()` and
  `StorySceneScreen.start_new()`/`resume()`). A modal is the object `App.dialog` (`None | Dialog`), not a boolean.
- Every visual comes from `assets.load()` (Kenney pack in `assets/`). Button labels are **rendered at
  runtime** (`Button.text`, font from `assets.font`) over 9-sliced `assets/ui/buttons/<color>_<style>.png`
  — never draw extra text on a baked-label image (the old `btn_*.png` are history, in `assets/removed/`).
- All tunables live in `settings.py`; new module files use camelCase (`saveStore.py`, `modeScreen.py`).

## File map (flat modules, run everything from repo root)
- `main.py` — process bootstrap (`pygame.init` + `pygame.font.init` → `App().run()`).
- `app.py` — `App(store=None, opponent=None, story_opponent=None)`: window, main loop, event routing
  (`handle_event`/`handle_key`), dialog overlay (`flow.dialog_active`), `navigate()`, `in_game()`.
  While in GAME with no dialog it calls `GameScreen.play_opponent_turn()` each frame; passes
  `story_opponent` to `StoryGameScreen`.
- `states.py` — `ScreenState` enum (START, MODE, SETTINGS, GAME, STORY, STORY_SCENE,
  STORY_GAME) and `PlayMode` enum (COMPUTER, SELF_PLAY) with `from_save()`.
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
- `dialog.py` — generic modal `Dialog(Screen)` (title, `actions`, arbitrary `widgets`, custom
  `height`/`width`/`button_width`).
- `fileListView.py` — scrollable save list: name + date + rule, Rename/Delete pills, wheel +
  draggable scrollbar.
- `flow.py` — `GameFlow`: mode/rule picker (`choose_mode`, `choose_rule(mode)`), new game
  (`new_game(rule, mode)`), continue, save / save as, leave guard, autosave tick, `dialog_active`
  guard for the Story AI. Story campaign navigation: `open_story()`, `new_story()`,
  `continue_story()`, `enter_story_battle(key)`, `finish_story_battle(key, won)`,
  `retry_story_checkpoint()`, `story_tear_continue()`, `finish_story_ending(name)`.
- `session.py` — `GameSession`: linked file (`.tmp` or `.data`), `mode`, `dirty`, `ensure_tmp()`, save,
  autosave; every saved state includes `"mode"`.
- `items.py` — Story Mode item catalog (`ItemDef`, 13 items), drop groups (Epic / Heal / Other),
  `roll_item()` / `roll_starting_items()` with weights in `settings.STORY_DROP_WEIGHTS`.
- `storyProgress.py` — `user_data/story.json` progress v2: `started`, `pc`, `completed` battle keys,
  `threads`, `bonds`, `flags`, `unlocked_items`, `endings`, `free_items_unlocked`, `finished`,
  `scene_vars`, `checkpoint`. `load()`/`save()` (atomic `.part`), `default_data()`, `new_run()`,
  `is_completed(key)`, `complete_battle(key)`, `record_ending(name)` (False/True endings set
  `free_items_unlocked` and unlock `STORY_UNLOCKABLE_ITEMS`), `snapshot_checkpoint(data, pc)`, test
  hook `use_file()`.
- `storyData.py` — authoritative campaign script (`STORY_BODY`), bond epilogues (`EPILOGUE_OPS`),
  per-battle quip tables (`STORY_QUIPS`, `COMMON_QUIPS`), interludes (`STORY_INTERLUDES`) and ending
  metadata (`STORY_ENDING_INFO`).
- `storyScript.py` — compiles `STORY_BODY` into flat tuple `PROGRAM` + label map (`compile_story`,
  `label_index`, `eval_predicate`, `substitute`/`format_line`/`op_to_string`) and `StoryVM`: executes
  non-blocking ops, returns blocking dialogue/choice/battle/final_move/ending/checkpoint ops,
  applies choice threads/bonds, jumps to labels, `restart_at_question()`, `to_data()`/`save()`.
- `storyBattle.py` — `StoryBattle` rules engine: stage-specific fixed HP/DMG/items, HP/DMG/Combo per
  side, 3 item slots each, Line of 5 damage + erase, `use_item()` (real effects for all 13 items),
  Lock/Dark lock turns, Chocolate bar blocking, Can't-move penalty + board reset, Final Boss multi-bar
  HP, Cheat sheet/Kiệt revive/tear/`cannot_lose`, `cheat_sheet_used` per-side flags for the AI
  observation, per-turn item grants/auto enemy item, event queue (`drain_events()`), status synced to
  `Board`.
- `storyGuide.py` — `GuidePanel` wrapped bullet widget, full Vietnamese `GUIDE_LINES` and brief
  `SUMMARY_LINES`.
- `storyScreen.py` — `StoryScreen` hub: title `STORY_TITLE`, brief guide panel + dynamic progress
  summary, Start/Continue/Restart (confirm dialog)/Guide dialog/Back buttons.
- `storySceneScreen.py` — `StorySceneScreen` visual-novel screen: `start_new()`/`resume()` drive the
  `StoryVM`; renders chapter/location, `{Tên}`-substituted dialogue (Speaker/HỆ THỐNG/narration),
  choice buttons (locked C hint when threads < 2), interactive `final_move` 5-cell board, scripted
  HUD for Phase 2/Nhánh A, endings/credits panel with False/True/Bad actions; advances on
  click/Space/Enter and number keys.
- `storyGameScreen.py` — `StoryGameScreen(flow, rng=None, opponent=None)`: `start_battle(stage_key)`
  with board (`clear_lines=True`, Normal rule), HP/Combo/DMG/item panels, item buttons, End Turn,
  Save-less flow; scripted quips (once per battle), blocking interludes (Space/Enter/click), Phase 1
  tear dialog, result overlay, Continue/Retry buttons. With `STORY_AI_ENABLED` the enemy (O) is
  controlled by `storyModelPlayer` lazily via `_run_ai_turn()` in `update()` (paused during
  interludes/dialogs and after game over), enemy item buttons/board clicks are blocked, End Turn is
  hidden on AI turns; `opponent=` injects a test/controller with `choose_turn_action(battle)`;
  `STORY_AI_ENABLED=False` or missing/broken checkpoint falls back to legal deterministic play.
  `_place`/`_use_item`/`end_turn` return success bools. Story battles never touch `flow.session`,
  SaveStore or Continue.
- `storyModelPlayer.py` — Story Mode AI: `StoryItemNet` exactly matches `CaroItemNet32x5`
  (`caro-ai-item-v1.pt`: 19 input planes, 32ch, 5 ResBlocks, policy conv 1×1, item head 13 logits,
  value head); `encode_state(battle, player)` builds 3 board planes + 16 scalar features (HP, combo,
  shield, holy water, move lock, chocolate block, cheat sheet used, base damage);
  `board_action_mask`/`item_action_mask` enforce legal empty cells, usable non-passive items (skip
  index 0; `dark_lock` has no model logit); `StoryModelPlayer.choose_turn_action(battle)` returns
  `{"item_slot", "move", "end_turn"}` using masked argmax and handles move-lock via End Turn;
  `StoryFallbackOpponent` is the legal deterministic fallback.
- `caro-ai-item-v1.pt` (repo root, user-provided) — Story Mode item checkpoint, metadata
  `size=15`, `win_len=5`, `base_dmg=10`; unlike `modelPlayer.py` checkpoints it has no
  `format_version`/`rule` and must be loaded by `StoryModelPlayer` (`weights_only=True`).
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
- `settings.py` — every tunable (display, UI, board, dialog, rule chooser, autosave, Story AI
  `STORY_AI_ENABLED` / `STORY_AI_CHECKPOINT`).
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
  (`ScreenState.STORY`) with brief guide panel, Start/Continue/Restart confirm/Guide dialog/Back and
  progress summary. The full scripted campaign (`kich_ban_storymode_day_du.docx`, transcribed into
  `storyData.STORY_BODY`) alternates visual-novel scenes (`STORY_SCENE`) and 12 Story battles
  (`STORY_GAME`, keyed by `tutorial_khoa`, `tra_sua`, `cu_dem`, `huy`, `giu_cho`, `deadline`,
  `quang`, `duc`, `thu_thu`, `hoc_bong`, `kiet`, `trung_phase1`; fixed stats/items in
  `settings.STORY_BATTLES`). By default the Story enemy is the AI (`storyModelPlayer.py` using
  `caro-ai-item-v1.pt`); it loads once lazily on the enemy turn, chooses item use + board move from
  the model's masked outputs, handles move-lock with End Turn, and falls back to legal deterministic
  play if the checkpoint is missing/invalid. Setting `settings.STORY_AI_ENABLED = False` restores
  local 2-player control (or inject `App(story_opponent=...)`). Dialogue substitutes `{Tên}` with
  the configured username; choices add
  hidden points `threads` (Sợi dây) and per-character `bonds` (Khoa/Huy/Đức/Quang/Kiệt). Per-battle
  quips fire at most once via triggers; Kiệt revives once to 30 HP; Phase 1 (Trung 250 HP/25 DMG,
  player 100 HP/30 DMG per line) has HP-threshold interludes (200/125/60), per-turn item granting and
  enemy auto-item use, plus Cheat sheet tear to 30 HP and dialog choice (retry checkpoint before
  Phase 1 vs continue). Checkpoint is persisted in `storyProgress`; Phase 2 is a scripted 4-turn
  Dark lock sequence leading to Bad Ending (restores checkpoint), while a surviving Cheat sheet
  enters Nhánh A (5 ally gift turns, auto-loop, ≤50 HP finisher `final_move` placing the fifth stone),
  then final choice A/B → False Ending or C (requires ≥2 Sợi dây) → True Ending; bond scenes
  precede credits for characters with ≥1 bond. False/True endings unlock all `STORY_UNLOCKABLE_ITEMS`
  and set `free_items_unlocked`; Bad Ending does not. Progress lives in `user_data/story.json` v2.
  Story battles use `StoryBattle`: HP 100 / DMG 10 defaults, per-side Combo, 3 item slots, max 1
  item per turn (real effects for all 13 items), Line of 5 deals DMG + Combo then erases the line,
  no-score turns reset that side's Combo, full board without a line costs `2 × enemy base DMG` and
  resets the board; Lock locks the opponent's move (items + End Turn allowed), Dark lock skips their
  whole turn, Chocolate bar blocks items. Story screens never save to Continue and do not touch
  `flow.session`; Esc in Story Game/Scene returns to the hub and Esc in the hub returns to Start.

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
  `config.use_file(<temp ini>)`. `App(opponent=...)` injects a fake opponent for headless tests;
  `App(story_opponent=...)` injects a Story battle controller (`choose_turn_action(battle)`).
- Screens are never re-created on transitions; `SettingScreen.configure()` must reset `_laid_out_size`
  so `arrange()` re-runs after the button set changes.
