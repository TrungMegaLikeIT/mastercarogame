# Luồng hoạt động của code — Cờ Caro

> Tài liệu này mô tả **code đang chạy** trong `src/` (sau M0–M6). Thiết kế ban đầu nằm ở
> `ARCHITECTURE.md`; các sơ đồ dưới đây bám theo tên class/hàm thật trong code.

## 1. Cấu trúc class và quan hệ

```mermaid
classDiagram
    direction LR

    class App {
        +screens: dict
        +state: ScreenState
        +dialog: Dialog|None
        +flow: GameFlow
        +navigate(target)
        +in_game() bool
        +open_dialog(dialog)
        +close_dialog()
        +quit_app()
        +handle_event(event)
        +handle_key(event)
        +step()
        +run()
    }

    class GameFlow {
        +store: SaveStore
        +session: GameSession
        +game: GameScreen
        +choose_mode()
        +choose_rule(mode)
        +new_game(rule, mode)
        +after_move(board)
        +save()
        +save_as()
        +tick()
        +open_continue()
        +continue_game(name)
        +request_home()
        +leave_settings(source)
        +request_quit()
        +open_settings()
        +return_to_game()
    }

    class GameSession {
        +board: Board
        +file_path: str|None
        +file_name: str|None
        +saved_state: dict|None
        +mode: PlayMode
        +start_new(mode)
        +load(name)
        +has_content() bool
        +dirty() bool
        +is_tmp() bool
        +ensure_tmp()
        +save() bool
        +save_as(name) str
        +tick(now) bool
    }

    class SaveStore {
        +directory: str
        +list_saves() list
        +load(name) dict
        +save(name, state) dict
        +write(path, state) dict
        +rename(old, new) str
        +delete(name)
        +exists(name) bool
        +unique_name(base) str
        +create_tmp(state) str
        +delete_tmp()
    }

    class Screen {
        +sprites: LayeredUpdates
        +layout(surface)
        +arrange(surface)
        +handle_event(event)
        +update()
        +render(surface)
        +background(surface)
    }

    class Dialog {
        +title: str
        +buttons: list
        +widgets: list
        +arrange(surface)
        +render(surface)
    }

    class Board {
        +grid
        +moves
        +current_player
        +status
        +last_move
        +win_cells
        +rule: WinRule
        +place(row, col) bool
        +cell_at(pos)
        +reset()
        +set_rule(rule)
        +to_state() dict
        +load_state(state)
    }

    class GameScreen {
        +board: Board
        +opponent: ModelPlayer|None
        +status_label: Label
        +rule_label: Label
        +save_button: Button
        +save_as_button: Button
        +new_game(rule)
        +after_move(board)
        +play_opponent_turn()
    }

    class ModelPlayer {
        +board_size: int
        +rule: str
        +net: GomokuNet
        +choose_move(board) tuple|None
    }

    class ModeScreen {
        +computer_button: Button
        +self_play_button: Button
        +back_button: Button
    }

    class PlayMode {
        <<enumeration>>
        COMPUTER
        SELF_PLAY
    }

    class FileListView {
        +saves: list
        +scroll: int
        +arrange_content(area)
        +handle_event(event)
        +update()
    }

    App --> GameFlow : điều phối
    App --> Screen : chứa 4 màn hình
    App --> Dialog : overlay
    GameFlow --> GameSession : sở hữu
    GameFlow --> SaveStore : sở hữu
    GameSession --> Board : liên kết
    GameSession --> PlayMode : mode
    GameSession --> SaveStore : đọc/ghi
    Dialog --> FileListView : widget
    GameScreen --> Board : chứa
    GameScreen --> ModelPlayer : đối thủ AI (lazy)
    StartScreen --|> Screen
    ModeScreen --|> Screen
    SettingScreen --|> Screen
    GameScreen --|> Screen
    Dialog --|> Screen
```

## 2. Vòng lặp chính

```mermaid
flowchart TD
    A["main.py: pygame.init + font.init"] --> B["App()"]
    B --> C["App.run()"]
    C --> D{"self.running?"}
    D -- sai --> Z["pygame.quit()"]
    D -- đúng --> E["App.step()"]
    E --> F["current = screens[state]"]
    F --> G["current.layout(screen)"]
    G --> H["Duyệt pygame.event.get()<br/>App.handle_event(event)"]
    H --> I["current.layout(screen) lại<br/>(vị trí đúng ngay frame đầu)"]
    I --> J["flow.tick() → auto-save"]
    J --> K{"dialog != None?"}
    K -- có --> L["dialog.layout + update"]
    K -- không --> M["current.update()"]
    L --> N["current.render(screen)<br/>(nền màn hình)"]
    M --> N
    N --> O{"dialog != None?"}
    O -- có --> P["dialog.render(screen)<br/>(scrim + panel + nút)"]
    O -- không --> Q["pygame.display.flip()"]
    P --> Q
    Q --> R["clock.tick(FPS)"]
    R --> D
```

## 3. Định tuyến sự kiện

```mermaid
flowchart TD
    A["App.handle_event(event)"] --> B{"event.type"}
    B -- QUIT --> C{"dialog != None?"}
    C -- có --> D["close_dialog()<br/>(ở lại)"]
    C -- không --> E{"in_game()?"}
    E -- đúng --> F["flow.request_quit()"]
    E -- sai --> G["quit_app() → running = False"]
    B -- KEYDOWN --> H["App.handle_key(event)"]
    B -- khác --> I{"dialog != None?"}
    I -- có --> J["dialog.handle_event(event)"]
    I -- không --> K["current.handle_event(event)"]

    H --> H1{"F11?"}
    H1 -- đúng --> H2["Đổi settings.FULLSCREEN<br/>+ tạo lại cửa sổ"]
    H1 -- sai --> H3{"Esc?"}
    H3 -- đúng --> H4{"dialog != None?"}
    H4 -- có --> H5["close_dialog()"]
    H4 -- sai --> H6{"in_game()?"}
    H6 -- đúng --> H7["flow.request_home()"]
    H6 -- sai --> H8{"state == SETTINGS?"}
    H8 -- đúng --> H9["navigate(START)"]
    H8 -- sai --> H10["quit_app()"]
    H3 -- sai --> H11{"Ctrl+S trong game?"}
    H11 -- đúng --> H12{"Shift?"}
    H12 -- đúng --> H13["flow.save_as()"]
    H12 -- sai --> H14["flow.save()"]
    H11 -- sai --> H15{"dialog != None?"}
    H15 -- có --> H16["dialog.handle_event(event)"]
    H15 -- sai --> H17["current.handle_event(event)"]
```

## 4. Chuyển màn hình

```mermaid
stateDiagram-v2
    [*] --> START

    START --> MODE : New Game / flow.choose_mode()
    START --> CONTINUE_DIALOG : Continue / flow.open_continue()
    START --> MODE : New Game
    MODE : Chọn chế độ Computer hoặc Tự chơi
    MODE --> RULE_DIALOG : chọn chế độ
    RULE_DIALOG : Dialog chọn luật chơi

    START --> SETTINGS : Settings
    START --> GAME : Continue (nạp file đã lưu)

    MODE --> RULE_DIALOG : Computer / Tự chơi → flow.choose_rule(mode)
    MODE --> START : Back / Esc / flow.back_to_start()

    RULE_DIALOG --> GAME : chọn luật / flow.new_game(rule, mode)
    RULE_DIALOG --> MODE : Cancel / Esc
    CONTINUE_DIALOG --> GAME : chọn 1 file / flow.continue_game(name)
    CONTINUE_DIALOG --> START : Close

    SETTINGS --> START : Back to Start (nguồn = START)
    SETTINGS --> GAME : Back to Game
    SETTINGS --> START : Back to Start (nguồn = GAME,<br/>qua guard thoát)

    GAME --> START : Home / Esc (qua guard thoát)
    GAME --> SETTINGS : Settings

    note right of SETTINGS
        Chỉ MỘT instance SettingScreen.
        navigate(SETTINGS) gọi
        configure(App.state) để
        ẩn/hiện "Back to Game".
    end note

    note right of CONTINUE_DIALOG
        Là App.dialog (overlay),
        không phải ScreenState.
    end note

    note right of RULE_DIALOG
        Chọn luật chơi trước khi
        vào màn hình GAME.
    end note
```

## 5. Ván mới và nước đi đầu tiên

```mermaid
sequenceDiagram
    autonumber
    actor U as Người chơi
    participant SS as StartScreen
    participant MS as ModeScreen
    participant F as GameFlow
    participant D as Dialog
    participant C as RuleChooser
    participant S as GameSession
    participant G as GameScreen
    participant B as Board
    participant A as App

    U->>SS: bấm "New Game"
    SS->>F: choose_mode()
    F->>A: navigate(MODE)
    U->>MS: chọn "Computer" hoặc "Tự chơi"
    MS->>F: choose_rule(mode)
    F->>D: Dialog("Choose a rule", [Cancel], widgets=[RuleChooser])
    U->>C: click 1 luật (normal / vietnam)
    C->>F: on_choose(rule)
    F->>D: close_dialog()
    F->>S: start_new(mode) (xoá session.tmp cũ)
    F->>G: new_game(rule)
    G->>B: set_rule(rule) + reset()
    G->>G: after_move(board) → status_label<br/>rule_label = board.rule.board_label
    G->>F: after_move(board)
    F->>S: ensure_tmp() (bàn trống → không tạo)
    F->>A: navigate(GAME)

    U->>B: click ô (7,7) (X luôn đi trước)
    B->>B: place(7,7) → ghi moves, đổi lượt, vẽ lại
    B->>G: on_move(board)
    G->>G: status_label = "Your turn (X)" / "AI turn (O)"
    G->>F: after_move(board)
    F->>S: ensure_tmp() → tạo user_data/saves/session.tmp
    opt Chế độ COMPUTER và đang là lượt O
        A->>G: play_opponent_turn()
        G->>G: opponent.choose_move(board) (ModelPlayer lazy)\n        G->>B: place(*move)
    end
```

## 6. Đặt quân — luật thắng / hòa

```mermaid
flowchart TD
    A["Board.handle_event: MOUSEBUTTONDOWN trái"] --> B{"status == playing?"}
    B -- sai --> Z["Bỏ qua"]
    B -- đúng --> C["cell_at(pos)"]
    C --> D{"Ô hợp lệ và trống?"}
    D -- sai --> Z
    D -- đúng --> E["Ghi moves + grid<br/>last_move = (row, col)"]
    E --> F["_update_status()"]
    F --> G["_win_run(): dãy quân liền nhau<br/>+ 2 đầu có mở không?"]
    G --> H{"rule.accepts(run, open_start, open_end)?"}
    H -- đúng --> I["status = x_wins / o_wins<br/>win_cells = chuỗi thắng"]
    H -- sai --> J{"Bảng đầy?"}
    J -- đúng --> K["status = draw"]
    J -- sai --> L["status = playing"]
    I --> M["Đổi current_player"]
    K --> M
    L --> M
    M --> N["_redraw(): nền → last → win tiles → quân → hover"]
    N --> O["on_move(self) → GameScreen.after_move"]
    O --> P["status_label: Turn / X wins! / O wins! / Draw"]
    P --> Q["flow.after_move → session.ensure_tmp()"]
```

Luật thắng nằm trong `src/gameRule.py` (composition, `Board.rule`):

| Luật | `accepts(run_length, open_start, open_end, win_length)` |
|---|---|
| `normal` | `run_length >= win_length` — không quan tâm hai đầu |
| `vietnam` (chặn 2 đầu) | `run_length > win_length` → thắng; `run_length == win_length` → **không thắng khi cả hai đầu đều bị chặn**, chặn một đầu vẫn thắng (ô ngoài đầu dãy nằm trong bàn và còn trống thì đầu đó mở; rìa bàn = bị chặn) |


## 7. Continue — danh sách file lưu

```mermaid
sequenceDiagram
    autonumber
    actor U as Người chơi
    participant F as GameFlow
    participant ST as SaveStore
    participant D as Dialog
    participant V as FileListView
    participant S as GameSession
    participant G as GameScreen

    U->>F: Continue (StartScreen)
    F->>ST: list_saves() (sort saved_at mới nhất trước,<br/>kèm "rule" của mỗi file)
    alt Không có file
        F->>D: Dialog("No saved games", [OK])
    else Có file
        F->>D: Dialog("Continue", [Close], widgets=[FileListView])
        Note right of V: Mỗi dòng hiện tên + ngày + luật chơi
        U->>V: click 1 dòng
        V->>F: _open_save(name)
        F->>D: close_dialog()
        F->>S: load(name) → mode = PlayMode.from_save()<br/>board.load_state()
        Note right of S: load_state đọc "rule" (thiếu/lạ → luật mặc định);<br/>file cũ thiếu "mode" → self_play
        F->>G: after_move(board) (cập nhật label)
        F->>F: navigate(GAME)

        U->>V: Rename
        V->>F: _rename_save(name)
        F->>D: Dialog("Rename", [OK, Cancel], TextBox)
        F->>ST: rename(old, new)
        Note right of F: tên trùng → Dialog "Name already exists"<br/>→ hỏi lại tên

        U->>V: Delete
        V->>F: _delete_save(name)
        F->>D: Dialog("Delete this save?", [Yes, No])
        F->>ST: delete(name)
    end
```

## 8. Rời game — hộp thoại bảo vệ

```mermaid
sequenceDiagram
    autonumber
    actor U as Người chơi
    participant EV as Sự kiện
    participant F as GameFlow
    participant D as Dialog
    participant S as GameSession

    U->>EV: Home / Esc / X / Back-to-Start (từ game)
    EV->>F: request_home() | request_quit() | leave_settings(GAME)
    F->>D: Dialog("Do you want to quit?", Yes/No/Cancel)
    alt No
        D->>F: _leave_without_saving(complete)
        F->>F: complete() (về START hoặc thoát)
    else Cancel
        D->>F: close_dialog() (ở lại)
    else Yes
        D->>F: _confirmed_leave(complete)
        F->>S: is_tmp() hoặc dirty()?
        alt Không (bàn trống hoặc file .data đã lưu)
            F->>F: complete()
        else Có
            F->>D: Dialog("Save before leaving?", Save/Save As/Discard)
            alt Save — đã có file .data
                F->>S: save()
                F->>F: complete()
            else Save — chưa có tên (.tmp)
                F->>F: _ask_save_as(complete)
            else Save As
                F->>D: Dialog("Save As", [OK, Cancel], TextBox)
                F->>S: save_as(name)
                F->>F: complete()
            else Discard
                F->>F: complete() (không ghi file)
            end
        end
    end
```

## 9. Save / Save As

```mermaid
flowchart TD
    A["flow.save()"] --> B{"Có session?"}
    B -- không --> Z["Bỏ qua"]
    B -- có --> C{"session.file_name?"}
    C -- có (.data) --> D["session.save()<br/>ghi đè + xoá .tmp + saved_state = board"]
    C -- chưa (.tmp hoặc mới) --> E["_ask_save_as(lambda: None)"]

    F["flow.save_as()"] --> E
    G["Ctrl+Shift+S"] --> F
    H["Nút Save As (góc trên-trái)"] --> F

    E --> I["Dialog Save As + TextBox<br/>(prefill unique_name('untitled'))"]
    I --> J{"OK?"}
    J -- Cancel --> Z
    J -- OK --> K["_save_as_then(name)"]
    K --> L{"name rỗng?"}
    L -- đúng --> M["unique_name('untitled')"]
    L -- sai --> N{"Đã tồn tại?"}
    N -- đúng --> O["Dialog 'Name already exists'<br/>→ quay lại Save As"]
    N -- sai --> P["session.save_as(name)<br/>→ user_data/saves/&lt;name&gt;.data"]
    M --> P
    P --> Q{"Đang trong luồng rời game?"}
    Q -- đúng --> R["complete() → rời"]
    Q -- sai --> S["Ở lại game, file mới được liên kết"]
```

## 10. Auto-save

```mermaid
flowchart TD
    A["App.step() mỗi frame"] --> B["flow.tick()"]
    B --> C{"session.tick()"}
    C --> D{"file_path != None<br/>và có quân?"}
    D -- sai --> Z["Không làm gì"]
    D -- đúng --> E{"now - last_autosave<br/>&gt;= AUTOSAVE_MS / 1000 (45s)?"}
    E -- sai --> Z
    E -- đúng --> F["store.write(file_path, board.to_state())<br/>kể cả session.tmp"]
    F --> G["saved_state = board.to_state()<br/>last_autosave = now<br/>(không còn dirty)"]
```

## 11. Vòng đời file lưu

```mermaid
stateDiagram-v2
    state "Chưa có file" as None
    state "session.tmp" as Tmp
    state "&lt;tên&gt;.data" as Data

    [*] --> None : New Game + session.start_new()
    None --> Tmp : quân đầu tiên (ensure_tmp)
    Tmp --> Tmp : mỗi nước đi / auto-save 45s
    Tmp --> Data : Save As (Save trên .tmp = Save As)
    Data --> Data : Save / auto-save
    Tmp --> [*] : xoá .tmp (sau khi lưu thành công)
    None --> Data : save_as trực tiếp
    Data --> None : New Game (start_new)
```

## 12. Bảng tra nhanh

| Hành động | Hàm vào | Hàm chính |
|---|---|---|
| Bấm New Game | `StartScreen` → `GameFlow.choose_mode` | `App.navigate(MODE)` → `ModeScreen` |
| Chọn chế độ | `ModeScreen` → `GameFlow.choose_rule(mode)` | `Dialog` + `RuleChooser` → `GameFlow.new_game(rule, mode)` → `GameSession.start_new(mode)` → `GameScreen.new_game` → `Board.set_rule` + `Board.reset` |
| Chọn luật | `RuleChooser` → `GameFlow._start_with_rule` | `Board.set_rule(rule)` → luật dùng để kiểm tra thắng |
| Lượt AI | `App.step` → `GameScreen.play_opponent_turn` | `ModelPlayer.choose_move(board)` (GomokuNet + tactical/VCF/look-ahead/progressive MCTS, tree reuse) → `Board.place(*move)` (chỉ mode COMPUTER, O); model chọn theo luật: vietnam → `vncaromodel.pth`, normal → `caro_model.pth` (cache `GameScreen._opponents`) |
| Bấm Continue | `GameFlow.open_continue` | `SaveStore.list_saves` → `Dialog` + `FileListView` |
| Chọn file | `FileListView` → `GameFlow._open_save` | `GameSession.load` → `Board.load_state` (khôi phục luật đã lưu) |
| Đặt quân | `Board.handle_event` | `Board.place` → `GameScreen.after_move` → `GameSession.ensure_tmp` |
| Thắng / hòa | `Board.place` | `Board._update_status` → `Board._win_run` → `rule.accepts` → `GameScreen._status_text` |
| Save | `Button` / `Ctrl+S` → `GameFlow.save` | `GameSession.save` → `SaveStore.save` |
| Save As | `Button` / `Ctrl+Shift+S` → `GameFlow.save_as` | `_ask_save_as` → `GameSession.save_as` |
| Rời game | Home / Esc / X → `GameFlow.request_*` | `_guard_leave` → `_confirmed_leave` → `_ask_save` |
| Rời màn Settings | `SettingScreen` → `GameFlow.leave_settings` | `_guard_leave` chỉ khi nguồn là GAME |
| Auto-save | `App.step` → `GameFlow.tick` | `GameSession.tick` → `SaveStore.write` |
| Đổi màn hình | `App.navigate` | Gán `state`; SETTINGS → `configure(App.state)` |
