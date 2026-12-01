# AGENTS.md

## Project
Cờ Caro (Omok) game written in **Python 3.14 + pygame-ce** (imported as `pygame`).
`README.md` is in Vietnamese and is the **authoritative spec** — its constraints are grading
requirements, not suggestions. Read it before implementing anything.

## Run
- `python main.py` from the repo root. No build/codegen step — runs the script directly.
- Dependencies: `pip install -r requirements.txt` (`pygame-ce` only). Try install `pygame-ce` first —
  it is a fork of pygame, so install it explicitly instead of assuming stock `pygame`.
- Headless end-to-end check (no display needed): `python smoke_test.py`. Run it after touching screens,
  board logic or transitions — the repo has no CI, so this is the regression safety net.

## Architecture rules (from README — do not violate)
- OOP, SOLID, **composition over inheritance**, low coupling / high cohesion, KISS, and other basic
  programming principles.
- **Max 2 inheritance levels, excluding inheritance from pygame base types.** Today: `Button` and
  `Board` inherit `pygame.sprite.Sprite`; `StartScreen`/`SettingScreen`/`GameScreen` inherit `Screen`.
  Never grow these chains deeper.
- **Scene switching uses the `ScreenState` enum + screen objects — never boolean flags.** README
  discourages boolean state variables for the start/settings/game states; use an object / state-machine
  or screen-manager pattern or enum pattern (this codebase uses the enum). Buttons call
  `App.navigate(state)`; `App` picks the current `Screen` for the frame.
- Render through `pygame.sprite`. **All visuals now come from the Kenney asset pack in
  `caro/caro-assets` (loaded via `assets.load()`)** — board tiles, button images and the background.
  Button labels ("Start", "Settings", …) are **baked into the button images** — never draw extra text
  on a button. README's "manual single-color texture" rule predates these assets; the user moved this
  branch to the pack from branch `tuan1`. New art goes in that folder, not procedural code.

## File map (flat modules, run everything from repo root)
- `main.py` — process bootstrap only (`pygame.init` + `pygame.font.init` → `App().run()`). No game logic.
- `app.py` — `App`: owns the window, main loop (`run()`/`step()`), event dispatch and transitions.
- `states.py` — the `ScreenState` enum used for scene switching.
- `screen.py` — `Screen` base: sprite group, event fan-out, update, render, and `layout()`/`arrange()`
  for size-aware positioning.
- `startScreen.py`, `settingScreen.py`, `gameScreen.py` — the three screens.
  `SettingScreen(navigate, source_state)` shows "Back to Game" only when reached from GAME.
- `board.py` — `Board(pygame.sprite.Sprite)`: render-only 15×15 grid tiled from `cell_empty.png`.
  No stone/win logic on this branch.
- `Button.py` — `Button(image_name, on_click)`: the asset image only (its label is baked in),
  brightened on hover. Screens duck-type `handle_event`/`update` on sprites.
- `TextBox.py` — `TextBox(text, editable)`: username input on `panels/banner.png`, blinking cursor,
  saves every keystroke through `config.set_username`.
- `config.py` — username store backed by `setting.ini` (`[User] username`, configparser); reload via
  `load_username()`, override the file with `use_file()` (tests).
- `settings.py` — all tunables (display, UI, game). No hardcoded literals elsewhere.
- `assets.py` — `load(*path)` into `caro/caro-assets`, cached; the only asset loader.
- `smoke_test.py` — headless regression check (see Run).
- Naming is inconsistent/camelCase (`Button.py`, `startScreen.py`); match it when adding files.

## Verified behavior (see smoke_test.py)
- Start screen is the initial scene; buttons: Start → GAME, Settings → SETTINGS.
- Game screen: 15×15 board (cell 36px → 540px, tiled from `cell_empty.png`) + Home (→ START) and
  Settings (→ SETTINGS) buttons below it, both `caro/caro-assets/ui` images.
- Settings buttons depend on the source state: from START only "Back to Start"; from GAME also
  "Back to Game" (same `GameScreen` instance — no reset machinery on this branch, see below).
- Username box on the settings screen: **editable only when reached from START** (click to focus,
  type, Backspace, Enter defocuses); read-only when reached from GAME. Every accepted keystroke is
  saved to `setting.ini` (`[User] username`, configparser) and reloaded on next start.
- **Two-player play (stone placement + win detection) is NOT implemented on this branch** — removed
  on request; `Board` only renders the tiled grid and has no state, so leaving the game never mutated
  anything. Re-add `place()`/win detection (and `Board.reset()` + `GameScreen.reset()` +
  `navigate(START)` calling it) if gameplay returns.
- **F11** toggles fullscreen (mutates `settings.FULLSCREEN`, recreates the window). After a transition,
  the incoming screen is positioned on its first frame — clicks computed before that use stale rects.
- The window is `RESIZABLE`; `Screen.layout()` repositions sprites only when the surface size changes.

## Gotchas
- Board geometry lives in `settings.py` (`BOARD_ROWS`/`BOARD_COLS = 15`, `BOARD_CELL_SIZE = 32` → 481px
  board). The old tentative constants (`BOARD_SIZE`, `BOARD_CELL_WIDTH/HEIGHT`) were removed — don't
  reintroduce them.
- Only `main.py`, `settings.py` and `__pycache__/settings.cpython-314.pyc` are git-tracked; every other
  file is untracked and there is **no `.gitignore`**. Don't commit new `.pyc` files by accident; running
  `smoke_test.py` regenerates them.
- Assets were copied from branch `tuan1` with `git checkout tuan1 -- caro/caro-assets` (staged, not
  committed). Deliberately NOT carried over: `caro/_raw/*.zip` + `caro/build_assets.py` (3.4MB regeneration
  pipeline) — bring with `git checkout tuan1 -- caro` if needed. Kenney licenses stay inside the folder.
- `WINDOW_WIDTH/HEIGHT` were changed to 1280×720 (16:9) to match `board_bg.png`'s aspect; the
  background is `smoothscale`d and cached per surface size in `Screen.background()`.
- `setting.ini` is a **runtime file created on the first username edit** — it is untracked and the
  smoke test redirects `config.FILE` to a temp file via `config.use_file()` so it never writes the
  real one. A repo-root `setting.py` (0 bytes) also exists untracked; left untouched — likely stray.