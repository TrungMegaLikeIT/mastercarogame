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
        +new_game()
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
        +start_new()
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
        +place(row, col) bool
        +cell_at(pos)
        +reset()
        +to_state() dict
        +load_state(state)
    }

    class GameScreen {
        +board: Board
        +status_label: Label
        +save_button: Button
        +save_as_button: Button
        +new_game()
        +after_move(board)
    }

    class FileListView {
        +saves: list
        +scroll: int
        +arrange_content(area)
        +handle_event(event)
        +update()
    }

    App --> GameFlow : điều phối
    App --> Screen : chứa 3 màn hình
    App --> Dialog : overlay
    GameFlow --> GameSession : sở hữu
    GameFlow --> SaveStore : sở hữu
    GameSession --> Board : liên kết
    GameSession --> SaveStore : đọc/ghi
    Dialog --> FileListView : widget
    GameScreen --> Board : chứa
    StartScreen --|> Screen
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

    START --> GAME : New Game / flow.new_game()
    START --> CONTINUE_DIALOG : Continue / flow.open_continue()
    START --> SETTINGS : Settings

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
```

## 5. Ván mới và nước đi đầu tiên

```mermaid
sequenceDiagram
    autonumber
    actor U as Người chơi
    participant SS as StartScreen
    participant F as GameFlow
    participant S as GameSession
    participant G as GameScreen
    participant B as Board
    participant A as App

    U->>SS: bấm "New Game"
    SS->>F: new_game()
    F->>S: start_new() (xoá session.tmp cũ)
    F->>G: new_game()
    G->>B: reset()
    G->>G: after_move(board) → status_label = "Turn: X"
    G->>F: after_move(board)
    F->>S: ensure_tmp() (bàn trống → không tạo)
    F->>A: navigate(GAME)

    U->>B: click ô (7,7)
    B->>B: place(7,7) → ghi moves, đổi lượt, vẽ lại
    B->>G: on_move(board)
    G->>G: status_label = "Turn: O"
    G->>F: after_move(board)
    F->>S: ensure_tmp() → tạo user_data/saves/session.tmp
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
    F --> G{"_win_run() >= WIN_LENGTH?"}
    G -- đúng --> H["status = x_wins / o_wins<br/>win_cells = chuỗi thắng"]
    G -- sai --> I{"Bảng đầy?"}
    I -- đúng --> J["status = draw"]
    I -- sai --> K["status = playing"]
    H --> L["Đổi current_player"]
    J --> L
    K --> L
    L --> M["_redraw(): nền → last → win tiles → quân → hover"]
    M --> N["on_move(self) → GameScreen.after_move"]
    N --> O["status_label: Turn / X wins! / O wins! / Draw"]
    O --> P["flow.after_move → session.ensure_tmp()"]
```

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
    F->>ST: list_saves() (sort saved_at mới nhất trước)
    alt Không có file
        F->>D: Dialog("No saved games", [OK])
    else Có file
        F->>D: Dialog("Continue", [Close], widgets=[FileListView])
        U->>V: click 1 dòng
        V->>F: _open_save(name)
        F->>D: close_dialog()
        F->>S: load(name) → board.load_state()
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
    F->>D: Dialog("Do you want to quit?", Yes/No)
    alt No
        D->>F: close_dialog() (ở lại game)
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

## 12. Ô nhập chữ (`TextBox`)

`TextBox` dùng cho **tên người chơi** (Settings) và **tên file** (Save As / Rename). Nó hoạt động
như một editor nhỏ: caret, vùng chọn, clipboard, undo/redo, cuộn ngang và giữ phím để xoá nhanh.

Hằng số liên quan (`settings.py`): `TAB_SPACES = 4`, `REPEAT_DELAY_MS = 350`,
`REPEAT_INTERVAL_MS = 45`, `UNDO_LIMIT = 50`, `CARET_BLINK_MS = 500`, `SELECTION_COLOR`.

### 12.1 Focus và vùng chọn

```mermaid
stateDiagram-v2
    [*] --> Blurred
    Blurred --> Focused : click trong ô, activate()
    Focused --> Blurred : Enter, click ra ngoài, set_editable(False)

    state Focused {
        [*] --> Caret
        Caret --> Selection : Shift+←/→, Ctrl+Shift+←/→, Shift+Home/End, Ctrl+A, double-click, Shift+click, kéo chuột
        Selection --> Caret : click một lần, phím ← hoặc →
        Selection --> Selection : gõ ký tự → thay thế vùng chọn
    }

    note right of Focused
        Ô read-only (Settings mở từ GAME)
        không nhận focus khi click.
    end note
```

### 12.2 Xử lý bàn phím (`_on_key`)

```mermaid
flowchart TD
    A["KEYDOWN khi focused"] --> B{"Return?"}
    B -- đúng --> B1["defocus"]
    B -- sai --> C{"Giữ Ctrl?"}
    C -- đúng --> D{"match key"}
    D -- "Z" --> D1["undo"]
    D -- "Shift+Z / Y" --> D2["redo"]
    D -- "A" --> D3["chọn toàn bộ"]
    D -- "C / X" --> D4["copy / cut"]
    D -- "V" --> D5["paste"]
    D -- "Backspace" --> D6["xoá từ phía trước"]
    D -- "Delete" --> D7["xoá từ phía sau"]
    D -- "← / →" --> D8["dịch caret theo từ"]
    D -- "Home / End" --> D9["về đầu / cuối"]
    C -- sai --> E{"match key"}
    E -- "← / →" --> E1["dịch caret 1 ký tự"]
    E -- "Home / End" --> E2["về đầu / cuối"]
    E -- "Backspace" --> E3["xoá 1 ký tự + bắt đầu lặp"]
    E -- "Delete" --> E4["xoá 1 ký tự + bắt đầu lặp"]
    E -- "Tab" --> E5["chèn TAB_SPACES dấu cách"]
    E -- "phím khác" --> F{"event.unicode printable?"}
    F -- đúng --> G["_insert(ký tự): thay vùng chọn, cắt theo max_length"]
    F -- sai --> Z["bỏ qua"]
```

### 12.3 Giữ phím Backspace / Delete

```mermaid
flowchart TD
    A["KEYDOWN Backspace / Delete"] --> B["Xoá 1 lần (tôn trọng vùng chọn)"]
    B --> C["_repeat_key = phím<br/>_repeat_at = now + REPEAT_DELAY_MS"]
    C --> D["update(now) mỗi frame"]
    D --> E{"Còn giữ phím?"}
    E -- sai --> Z["không làm gì"]
    E -- đúng --> F{"now >= _repeat_at?"}
    F -- sai --> Z
    F -- đúng --> G["Xoá thêm 1 lần"]
    G --> H{"Có xoá được?"}
    H -- đúng --> I["_repeat_at = now + REPEAT_INTERVAL_MS"]
    H -- sai --> J["Dừng lặp"]
    I --> D
    K["KEYUP đúng phím, mất focus, hết chữ"] --> J
```

### 12.4 Chuột: đặt caret và chọn

```mermaid
flowchart TD
    A["MOUSEBUTTONDOWN trái"] --> B{"Trong ô?"}
    B -- sai --> B1["defocus"]
    B -- đúng --> C{"editable?"}
    C -- sai --> B1
    C -- đúng --> D["focus + index = _index_at(pos)"]
    D --> E{"clicks > 1?"}
    E -- đúng --> E1["chọn cả từ (_word_span)"]
    E -- sai --> F{"Giữ Shift?"}
    F -- đúng --> F1["mở rộng vùng chọn tới index"]
    F -- sai --> G["caret = anchor = index<br/>bắt đầu kéo (_dragging)"]
    G --> H["MOUSEMOTION: caret = _index_at(pos)"]
    H --> I["MOUSEBUTTONUP: _dragging = False"]
```

### 12.5 Undo / Redo

```mermaid
flowchart TD
    A["Trước mỗi thao tác sửa (_insert, backspace, delete, cut, paste)"] --> B["_push_undo(text, caret, anchor)"]
    B --> C["cắt _undo còn UNDO_LIMIT phần tử<br/>và xoá _redo"]
    C --> D["Thực hiện thay đổi"]
    U["Ctrl+Z"] --> U1{"_undo còn?"}
    U1 -- sai --> U2["bỏ qua"]
    U1 -- đúng --> U3["đẩy trạng thái hiện tại vào _redo<br/>_restore trạng thái cuối của _undo"]
    R["Ctrl+Y / Ctrl+Shift+Z"] --> R1{"_redo còn?"}
    R1 -- đúng --> R2["đẩy trạng thái hiện tại vào _undo<br/>_restore trạng thái cuối của _redo"]
```

### 12.6 Clipboard

```mermaid
flowchart TD
    A["Ctrl+C"] --> B{"Có vùng chọn?"}
    B -- đúng --> C["Lấy text của vùng chọn"]
    B -- sai --> D["Lấy toàn bộ text"]
    C --> E["_clipboard_set(text)"]
    D --> E
    E --> F["pygame.scrap.put(SCRAP_TEXT, utf-8)<br/>try/except, fallback biến _CLIPBOARD"]
    X["Ctrl+X"] --> X1["Như Ctrl+C rồi xoá vùng chọn / toàn bộ"]
    V["Ctrl+V"] --> V1["pygame.scrap.get: decode utf-8"]
    V1 --> V2["Bỏ ký tự điều khiển, tab đổi thành dấu cách"]
    V2 --> V3["_insert: thay vùng chọn, cắt theo max_length"]
```

### 12.7 Vẽ nội dung

```mermaid
flowchart TD
    A["_redraw()"] --> B["Clip vào vùng inset của panel"]
    B --> C{"Có vùng chọn?"}
    C -- đúng --> C1["Vẽ highlight SELECTION_COLOR"]
    C -- sai --> D["Vẽ text với _scroll_offset<br/>cuộn ngang để caret luôn trong khung"]
    C1 --> D
    D --> E["Vẽ caret 2px<br/>nhấp nháy mỗi CARET_BLINK_MS"]
    D --> F["Gọi on_change(text) khi nội dung đổi"]
```

### 12.8 Bảng phím

| Phím | Tác dụng |
|---|---|
| ← hoặc → | dịch caret 1 ký tự |
| Ctrl+← hoặc Ctrl+→ | dịch caret theo từ |
| Home hoặc End | về đầu / cuối dòng |
| Shift+←/→, Ctrl+Shift+←/→, Shift+Home/End | mở rộng vùng chọn |
| Ctrl+A | chọn toàn bộ |
| double-click, Shift+click, kéo chuột | chọn từ, mở rộng, chọn theo vùng |
| Backspace hoặc Delete | xoá ký tự (hoặc cả vùng chọn) |
| Ctrl+Backspace hoặc Ctrl+Delete | xoá từ phía trước / phía sau |
| Giữ Backspace hoặc Delete | xoá lặp: chờ 350 ms rồi 45 ms mỗi lần |
| Ctrl+C, Ctrl+X, Ctrl+V | copy, cut, paste |
| Ctrl+Z, Ctrl+Y, Ctrl+Shift+Z | undo, redo |
| Tab | chèn 4 dấu cách (`TAB_SPACES`) |
| Enter | bỏ focus |

## 13. Bảng tra nhanh

| Hành động | Hàm vào | Hàm chính |
|---|---|---|
| Bấm New Game | `StartScreen` → `GameFlow.new_game` | `GameSession.start_new` → `GameScreen.new_game` → `Board.reset` |
| Bấm Continue | `GameFlow.open_continue` | `SaveStore.list_saves` → `Dialog` + `FileListView` |
| Chọn file | `FileListView` → `GameFlow._open_save` | `GameSession.load` → `Board.load_state` |
| Đặt quân | `Board.handle_event` | `Board.place` → `GameScreen.after_move` → `GameSession.ensure_tmp` |
| Thắng / hòa | `Board.place` | `Board._update_status` → `GameScreen._status_text` |
| Save | `Button` / `Ctrl+S` → `GameFlow.save` | `GameSession.save` → `SaveStore.save` |
| Save As | `Button` / `Ctrl+Shift+S` → `GameFlow.save_as` | `_ask_save_as` → `GameSession.save_as` |
| Rời game | Home / Esc / X → `GameFlow.request_*` | `_guard_leave` → `_confirmed_leave` → `_ask_save` |
| Rời màn Settings | `SettingScreen` → `GameFlow.leave_settings` | `_guard_leave` chỉ khi nguồn là GAME |
| Auto-save | `App.step` → `GameFlow.tick` | `GameSession.tick` → `SaveStore.write` |
| Đổi màn hình | `App.navigate` | Gán `state`; SETTINGS → `configure(App.state)` |
| Gõ chữ / dán | `TextBox.handle_event` (KEYDOWN) | `TextBox._on_key` → `_insert` → `on_change` |
| Copy / cut / paste | `TextBox._on_key` (Ctrl+C/X/V) | `_clipboard_set` / `_clipboard_get` → `_insert` |
| Giữ Backspace / Delete | `TextBox.update(now)` | `_repeat` (chờ `REPEAT_DELAY_MS`, sau đó mỗi `REPEAT_INTERVAL_MS`) |
| Undo / redo | `TextBox._on_key` (Ctrl+Z / Ctrl+Y) | `_push_undo` / `undo` / `redo` / `_restore` |
