# Graph Report - mastercarogame  (2026-12-06)

## Corpus Check
- Corpus is ~15,265 words - fits in a single context window. You may not need a graph.

## Summary
- 317 nodes · 777 edges · 15 communities (7 shown, 8 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 100 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Module Graph & Smoke Test
- TextBox Text Editing
- Widgets & Asset Loading
- Design Rationale & Flows
- Game Flow & Modals
- Board Rules & Coverage
- Save List View
- Save File Storage
- Screen Base & Settings
- App Shell & Main Loop
- User Config File

## God Nodes (most connected - your core abstractions)
1. `TextBox` - 49 edges
2. `GameFlow` - 47 edges
3. `Board` - 30 edges
4. `App` - 29 edges
5. `SaveStore` - 29 edges
6. `main()` - 27 edges
7. `FileListView` - 27 edges
8. `ARCHITECTURE.md — design document (week 2)` - 27 edges
9. `Button` - 26 edges
10. `Screen` - 21 edges

## Surprising Connections (you probably didn't know these)
- `App.run/step pipeline: layout → events → tick → update → render → flip` --implements--> `App`  [INFERRED]
  FLOWS.md → src/app.py
- `Dependency pin pygame-ce>=2.5.0` --conceptually_related_to--> `App`  [INFERRED]
  requirements.txt → src/app.py
- `Composite translucent board_bg.png onto opaque background color` --conceptually_related_to--> `Screen`  [INFERRED]
  AGENTS.md → src/core/screen.py
- `Runtime-rendered button labels over 9-slice images` --implements--> `Button`  [INFERRED]
  AGENTS.md → src/ui/Button.py
- `GameFlow receives navigate/dialog/quit/now callbacks from App` --conceptually_related_to--> `App`  [INFERRED]
  ARCHITECTURE.md → src/app.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Pre-created screen lifecycle (App + Screen subclasses + Dialog)** — src_app_app, src_core_screen_screen, src_screens_startscreen_startscreen, src_screens_settingscreen_settingscreen, src_screens_gamescreen_gamescreen, src_ui_dialog_dialog, architecture_screenstate_enum_navigation [EXTRACTED 1.00]
- **Save, autosave and leave-guard pipeline** — src_game_flow_gameflow, src_game_session_gamesession, src_storage_savestore_savestore, src_game_board_board, architecture_autosave_policy, architecture_leave_guard_flow, architecture_save_format_moves_source_of_truth [EXTRACTED 1.00]
- **Text editing feature group across notes, design and flow docs** — src_ui_textbox_textbox, flows_textbox_input_flow, architecture_textbox_editor_behaviors, note_text_editing_ideas [INFERRED 0.85]

## Communities (15 total, 8 thin omitted)

### Community 0 - "Module Graph & Smoke Test"
Cohesion: 0.11
Nodes (11): nine_slice(), ScreenState, StartScreen, cell_pos(), click(), main(), key_event(), type_text() (+3 more)

### Community 2 - "Widgets & Asset Loading"
Cohesion: 0.09
Nodes (8): Single cached asset loader with font and nine-slice helpers, font(), load(), username(), GameScreen, Button, _text_color(), Label

### Community 3 - "Design Rationale & Flows"
Cohesion: 0.09
Nodes (20): Atomic JSON write via temp file + replace, Autosave every 45 s into the linked file, ARCHITECTURE.md — design document (week 2), GameFlow receives navigate/dialog/quit/now callbacks from App, START / SETTINGS / GAME state machine with leave guard, Leave guard: quit confirm then Save / Save As / Discard, Milestones M0–M6 implementation order, JSON save format where moves replay is the source of truth (+12 more)

### Community 4 - "Game Flow & Modals"
Cohesion: 0.11
Nodes (3): Single configurable Dialog used for all modals, GameFlow, Dialog

### Community 5 - "Board Rules & Coverage"
Cohesion: 0.13
Nodes (8): Graph-first codebase query workflow (graphify), AGENTS.md — agent project guide, Runtime-rendered button labels over 9-slice images, Tracked asset subset copied out of git-ignored Kenney packs, Headless smoke_test coverage groups, README.md — Đồ án Cờ caro (stub heading only), Dependency pin pygame-ce>=2.5.0, Board

### Community 8 - "Screen Base & Settings"
Cohesion: 0.13
Nodes (4): Screen.layout caches _laid_out_size so arrange only runs on resize, Proposal: pass source state into SettingScreen to add Back to Game and reset editability, Screen, SettingScreen

### Community 10 - "User Config File"
Cohesion: 0.28
Nodes (5): Test injection of SaveStore and config.use_file, load_username(), save_username(), set_username(), use_file()

## Knowledge Gaps
- **4 isolated node(s):** `Graph-first codebase query workflow (graphify)`, `Tracked asset subset copied out of git-ignored Kenney packs`, `Milestones M0–M6 implementation order`, `README.md — Đồ án Cờ caro (stub heading only)`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 72 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TextBox` connect `TextBox Text Editing` to `Module Graph & Smoke Test`, `Widgets & Asset Loading`, `Design Rationale & Flows`, `Game Flow & Modals`, `Screen Base & Settings`?**
  _High betweenness centrality (0.231) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `TextBox` (e.g. with `TextBox as a small text editor (selection, undo/redo, clipboard, repeat delete)` and `TextBox input flow suite (focus, keys, repeat delete, mouse, undo, clipboard, caret)`) actually correct?**
  _`TextBox` has 4 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Graph-first codebase query workflow (graphify)`, `Tracked asset subset copied out of git-ignored Kenney packs`, `Milestones M0–M6 implementation order` to the rest of the system?**
  _4 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Module Graph & Smoke Test` be split into smaller, more focused modules?**
  _Cohesion score 0.10714285714285714 - nodes in this community are weakly interconnected._
- **Why does `GameFlow` connect `Game Flow & Modals` to `Module Graph & Smoke Test`, `TextBox Text Editing`, `Design Rationale & Flows`, `Board Rules & Coverage`, `Save List View`, `Save File Storage`, `App Shell & Main Loop`?**
  _High betweenness centrality (0.215) - this node is a cross-community bridge._
- **Are the 13 inferred relationships involving `GameFlow` (e.g. with `Headless smoke_test as substitute for CI` and `Autosave every 45 s into the linked file`) actually correct?**
  _`GameFlow` has 13 INFERRED edges - model-reasoned connections that need verification._
- **Should `TextBox Text Editing` be split into smaller, more focused modules?**
  _Cohesion score 0.12659698025551683 - nodes in this community are weakly interconnected._