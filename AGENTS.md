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

## File map (flat modules, run everything from repo root)
- `main.py` — process bootstrap only (`pygame.init` + `pygame.font.init` → `App().run()`). No game logic.
- `app.py` — `App`: owns the window, main loop (`run()`/`step()`), event dispatch and transitions.
- `states.py` — the `ScreenState` enum used for scene switching.
- `screen.py` — `Screen` base: sprite group, event fan-out, update, render, and `layout()`/`arrange()`
  for size-aware positioning.
- `startScreen.py`, `settingScreen.py`, `gameScreen.py` — the three screens.
  `SettingScreen(navigate, source_state)` shows "Back to Game" only when reached from GAME;
  `GameScreen.reset()` restores the board.
- `board.py` — `Board(pygame.sprite.Sprite)`: grid rendering, `place()`, win detection.
- `Button.py` — `Button(pygame.sprite.Sprite)`; screens duck-type `handle_event`/`update` on sprites.
- `settings.py` — all tunables (display, UI, game). No hardcoded literals elsewhere.
- `textures.py` — `solid_texture(size, color)`, the only texture factory.
- `smoke_test.py` — headless regression check (see Run).
- Naming is inconsistent/camelCase (`Button.py`, `startScreen.py`); match it when adding files.

## Verified behavior (see smoke_test.py)
- Start screen is the initial scene; buttons: Start → GAME, Settings → SETTINGS.
- Game screen: 15×15 board (cell 32px) + Home (→ START) and Settings (→ SETTINGS) buttons below it.
- Stones alternate X/O, occupied cells refuse moves, and `WIN_LENGTH` in a row sets `board.winner`
  and locks the board.
- Settings buttons depend on the source state: from START only "Back to Start"; from GAME also
  "Back to Game". Leaving the game for good (Home or "Back to Start") calls
  `GameScreen.reset()` → `Board.reset()` (empty grid, Player X turn, winner cleared). The same
  `GameScreen` instance persists, so "Back to Game" keeps the moves and the win lock.
- **F11** toggles fullscreen (mutates `settings.FULLSCREEN`, recreates the window). After a transition,
  the incoming screen is positioned on its first frame — clicks computed before that use stale rects.
- The window is `RESIZABLE`; `Screen.layout()` repositions sprites only when the surface size changes.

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
