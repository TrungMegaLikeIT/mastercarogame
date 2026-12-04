# AGENTS.md

## Project
Cờ Caro (Omok) game written in **Python 3.14 + pygame-ce** (imported as `pygame`).
`README.md` is in Vietnamese and is the **authoritative spec** (week 1 + week 2) — its constraints are
grading requirements, not suggestions. `ARCHITECTURE.md` holds the design (class diagram, Mermaid flows,
function specs, the 25 answered questions).

## Run
- `python src/main.py` from the repo root. Modules are flat (`src/` is on `sys.path`) — no package,
  build or codegen step.
- Dependencies: `pip install -r requirements.txt` (`pygame-ce` only).
- Headless regression check (no display needed): `python src/smoke_test.py`. Run it after touching
  screens, board, persistence or flow — the repo has no CI, so this is the safety net.
- Runtime data lives in `user_data/` (git-ignored): `setting.ini` (`[User] username`),
  `saves/*.data` (one JSON save per file), `saves/session.tmp` (linked file of a new game).

## Architecture rules (from README — do not violate)
- OOP, SOLID, **composition over inheritance**, low coupling / high cohesion, KISS.
- **Max 2 inheritance levels, excluding pygame base types.** Today: `Button`, `Board`, `Label`,
  `TextBox`, `FileListView` inherit `pygame.sprite.Sprite`; `StartScreen`/`SettingScreen`/`GameScreen`
  and `Dialog` inherit `Screen`. Never grow these chains deeper (`Dialog` has **no** subclasses — it is
  configured through `actions`/`widgets`).
- **Scene switching uses the `ScreenState` enum + pre-created screen objects — never boolean flags.**
  All three screens are built once in `App.__init__`; a transition only changes `App.state`
  (plus `SettingScreen.configure(source_state)`). A modal is the object `App.dialog` (`None | Dialog`),
  not a boolean.
- Every visual comes from `assets.load()` (Kenney pack in `assets/`). Button labels are **rendered at
  runtime** (`Button.text`, font from `assets.font`) over 9-sliced `assets/ui/buttons/<color>_<style>.png`
  — never draw extra text on a baked-label image (the old `btn_*.png` are history, in `assets/removed/`).
- All tunables live in `settings.py`; new module files use camelCase (`saveStore.py`, `fileListView.py`).

## File map (`src/`, run everything from the repo root)
- `main.py` — process bootstrap (`pygame.init` + `pygame.font.init` → `App().run()`).
- `app.py` — `App(store=None)`: window, main loop, event routing (`handle_event`/`handle_key`), dialog
  overlay, `navigate()`, `in_game()`.
- `states.py` — the `ScreenState` enum.
- `screen.py` — `Screen` base: sprite group, `layout()`/`arrange()`, event fan-out, update, render,
  cached background.
- `startScreen.py` — New Game / Continue / Settings.
- `settingScreen.py` — `configure(source_state)`, username box, Back to Game / Back to Start.
- `gameScreen.py` — board + status label + Save / Save As (top-left) + Home / Settings; `after_move()`
  updates the label and tells the flow (`.tmp` creation).
- `board.py` — `Board`: grid, `moves`, `current_player`, `status`, `last_move`, `win_cells`;
  `place()`, `cell_at()`, `reset()`, `to_state()`/`load_state()`; hover/last/win tiles, pieces
  `x_red.png`/`o_blue.png`; `WIN_LENGTH` in a row wins, full board draws.
- `label.py` — text `Label` sprite.
- `Button.py` — runtime-text button (9-slice, hover, disabled, `unicode`, `_fit_text` elision).
- `TextBox.py` — generic editable text box (caption, max length, `on_change`, blinking cursor).
- `dialog.py` — generic modal `Dialog(Screen)` (title, `actions`, arbitrary `widgets`, custom height).
- `fileListView.py` — scrollable save list: name + date, Rename/Delete pills, wheel + draggable scrollbar.
- `flow.py` — `GameFlow`: new game, continue, save / save as, leave guard, autosave tick.
- `session.py` — `GameSession`: linked file (`.tmp` or `.data`), `dirty`, `ensure_tmp()`, save, autosave.
- `saveStore.py` — `SaveStore`: `.data` IO, sorted listing, rename, delete, `unique_name()`.
- `settings.py` — every tunable (display, UI, board, dialog, autosave).
- `assets.py` — `load(*path)`, `font(size, unicode)`, `nine_slice()`; the only asset loader.
- `config.py` — username in `user_data/setting.ini`; `use_file()` redirects it for tests.
- `smoke_test.py` — headless regression check.

## Verified behavior (see `smoke_test.py`)
- Start screen is the initial scene: **New Game → GAME, Continue → save list, Settings → SETTINGS**.
- Game screen: 15×15 board (cell 36px, 540px) with red X / blue O stones, orange last-move tile and
  green winning tiles; status label right of the board (`Turn: X`, `X wins!`, `O wins!`, `Draw`).
- ≥ `WIN_LENGTH` (5) in a row wins and locks the board; a full board without a line is a draw.
- Settings: from START one button "Back to Start" and an editable username box; from GAME also
  "Back to Game" and a read-only box. Same `SettingScreen` instance every time (`configure()` only).
- Leaving the game (Home, Back to Start reached from GAME, **Esc**, window **QUIT**) asks
  "Do you want to quit?" — **Yes** → save flow then leave, **No** → stay (closes the dialog).
  The save flow ("Save before leaving?") appears only when the session is a `.tmp` or has unsaved
  changes: **Save** (nameless session behaves as Save As) / **Save As** / **Discard** (Discard is
  the only way to leave without saving).
- A new game creates `saves/session.tmp` on its **first stone**; autosave runs every
  `settings.AUTOSAVE_MS` (45 s) into the currently linked file and marks the session clean; the `.tmp`
  is deleted after a real save. Continue lists only `.data` files, newest first, with rename/delete.
- Hotkeys: **Ctrl+S** save, **Ctrl+Shift+S** save as, **Esc** quit flow, **F11** fullscreen.
- Text fields (username, Save As / Rename names) behave like a small text editor: arrows,
  Ctrl+arrows, Home/End, Shift-selection (Shift/Ctrl+Shift+arrows, Shift+Home/End), Ctrl+A,
  double-click word, Shift+click, mouse drag, Backspace/Delete, Ctrl+Backspace/Ctrl+Delete,
  hold Backspace/Delete to repeat, Ctrl+C/X/V, Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z, and Tab inserts
  `settings.TAB_SPACES` (4) spaces. `sanitize()` keeps inner spaces exactly as typed.

## Gotchas
- `Kenney Future.ttf` has **no Vietnamese diacritics** — user text (username, file names) must use
  `assets.font(size, unicode=True)` (system font `segoeui,arial`); long labels are elided with `…`.
- `board_bg.png` has translucent pixels: `Screen.background()` composites it onto an opaque
  `settings.BACKGROUND_COLOR` surface, otherwise the previous frame ghosts through.
- In `Board._redraw()` the last-move / win / hover tiles are drawn **before** the pieces, or they hide
  the stones.
- `assets/kenney_ui-pack/` and `assets/kenney_boardgame-pack/` are git-ignored; the images the game
  uses are copied into tracked folders (`assets/ui/buttons/`, `board/`, `pieces/`, `panels/`, `fonts/`).
- `user_data/` is git-ignored; tests inject `SaveStore(<temp dir>)` into `App(store=...)` and redirect
  `config.use_file(<temp ini>)`.
- Screens are never re-created on transitions; `SettingScreen.configure()` must reset `_laid_out_size`
  so `arrange()` re-runs after the button set changes.
