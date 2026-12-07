# AGENTS.md

## Project
Cờ Caro (Omok) game written in **Python 3.14 + pygame-ce** (imported as `pygame`).
`README.md` is in Vietnamese and is the **authoritative spec** (week 1 + week 2) — its constraints are
grading requirements, not suggestions. `ARCHITECTURE.md` holds the design (class diagram, Mermaid flows,
function specs, the 25 answered questions).

## Run
- `python src/main.py` from the repo root. `src/` is on `sys.path` and the code is split into
  packages (`core/`, `ui/`, `screens/`, `game/`, `storage/`) — no build or codegen step.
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
Entry points stay at the top; everything else is grouped into packages (`core/`, `ui/`, `screens/`,
`game/`, `storage/`). Imports look like `from core import settings`, `from ui.Button import Button`.
- `main.py` — process bootstrap (`pygame.init` + `pygame.font.init` → `App().run()`).
- `app.py` — `App(store=None)`: window, main loop, event routing (`handle_event`/`handle_key`), dialog
  overlay, `navigate()`, `in_game()`.
- `smoke_test.py` — headless regression check.

`core/` — shared foundations (never imports from the other packages):
- `settings.py` — every tunable (display, UI, board, dialog, autosave).
- `assets.py` — `load(*path)`, `font(size, unicode)`, `nine_slice()`; the only asset loader.
- `states.py` — the `ScreenState` enum.
- `screen.py` — `Screen` base: sprite group, `layout()`/`arrange()`, event fan-out, update, render,
  cached background.
- `config.py` — username in `user_data/setting.ini`; `use_file()` redirects it for tests.

`ui/` — reusable widgets placed on a screen:
- `Button.py` — runtime-text button (9-slice, hover, disabled, `unicode`, `_fit_text` elision).
- `TextBox.py` — editable text box (caret, selection, clipboard, undo/redo, key repeat, `on_change`).
- `label.py` — text `Label` sprite.
- `dialog.py` — generic modal `Dialog(Screen)` (title, `actions`, arbitrary `widgets`, custom height).
- `fileListView.py` — scrollable save list: name + date, Rename/Delete pills, wheel + draggable scrollbar.

`screens/` — the three scenes (inherit `core.screen.Screen`):
- `startScreen.py` — New Game / Continue / Settings.
- `settingScreen.py` — `configure(source_state)`, username box, Back to Game / Back to Start.
- `gameScreen.py` — board + status label + Save / Save As (top-left) + Home / Settings; `after_move()`
  updates the label and tells the flow (`.tmp` creation).

`game/` — rules and session coordination:
- `board.py` — `Board`: grid, `moves`, `current_player`, `status`, `last_move`, `win_cells`;
  `place()`, `cell_at()`, `reset()`, `to_state()`/`load_state()`; hover/last/win tiles, pieces
  `x_red.png`/`o_blue.png`; `WIN_LENGTH` in a row wins, full board draws.
- `flow.py` — `GameFlow`: new game, continue, save / save as, leave guard, autosave tick.
- `session.py` — `GameSession`: linked file (`.tmp` or `.data`), `dirty`, `ensure_tmp()`, save, autosave.

`storage/` — disk IO:
- `saveStore.py` — `SaveStore`: `.data` IO, sorted listing, rename, delete, `unique_name()`.

## Verified behavior (see `smoke_test.py`)
- Start screen is the initial scene: **New Game → GAME, Continue → save list, Settings → SETTINGS**.
- Game screen: 15×15 board (cell 36px, 540px) with red X / blue O stones, orange last-move tile and
  green winning tiles; status label right of the board (`Turn: X`, `X wins!`, `O wins!`, `Draw`).
- ≥ `WIN_LENGTH` (5) in a row wins and locks the board; a full board without a line is a draw.
- Settings: from START one button "Back to Start" and an editable username box; from GAME also
  "Back to Game" and a read-only box. Same `SettingScreen` instance every time (`configure()` only).
- Leaving the game (Home, Back to Start reached from GAME, window **QUIT**) asks
  "Do you want to quit?" — **Yes** → save flow then leave, **No** → stay (closes the dialog).
  The save flow ("Save before leaving?") appears only when the session is a `.tmp` or has unsaved
  changes: **Save** (nameless session behaves as Save As) / **Save As** / **Discard** (Discard is
  the only way to leave without saving).
- A new game creates `saves/session.tmp` on its **first stone**; autosave runs every
  `settings.AUTOSAVE_MS` (45 s) into the currently linked file and marks the session clean; the `.tmp`
  is deleted after a real save. Continue lists only `.data` files, newest first, with rename/delete.
- Hotkeys: **Ctrl+S** save, **Ctrl+Shift+S** save as, **F11** fullscreen. **Esc** only closes an open
  dialog or leaves fullscreen — it never quits the game or changes screens.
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

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
