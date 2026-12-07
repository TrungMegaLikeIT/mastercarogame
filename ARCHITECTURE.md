# Kiến trúc mã nguồn — Cờ Caro (tuần 2)

> Tài liệu thiết kế chi tiết: class, hàm, luồng hoạt động (Mermaid).
> Nguồn yêu cầu: `README.md` (tuần 2). Quyết định đã chốt: `questions.md` (25/25 câu).
> Đây là **thiết kế đích**; code hiện tại mới đạt tuần 1 + một phần (xem §11).

---

## 1. Nguyên tắc thiết kế

| Nguyên tắc | Cách áp dụng |
|---|---|
| OOP, SOLID | Mỗi class một trách nhiệm: `Board` (luật), `SaveStore` (file), `GameSession` (phiên), `GameFlow` (điều phối) |
| Composition over inheritance | `GameFlow`, `GameSession`, `SaveStore`, `FileListView` là **composition**, không kế thừa |
| Tối đa 2 tầng kế thừa (không tính pygame) | `Button/Board/Label/TextBox/FileListView` ← `Sprite`; `StartScreen/SettingScreen/GameScreen/Dialog` ← `Screen` |
| Không dùng cờ boolean cho chuyển màn hình | `ScreenState` enum + object `App.dialog` (`None | Dialog`) |
| Không allocate khi chuyển màn hình | 3 screen tạo **một lần** trong `App.__init__`; `SettingScreen.configure()` ẩn/hiện nút |
| KISS | 1 class `Dialog` dùng chung, cấu hình bằng composition; không có `XxxDialog` con |
| Tunable tập trung | Mọi hằng số trong `src/settings.py`; mọi asset qua `assets.load()` (cache) |

---

## 2. Cấu trúc thư mục (đích)

```
project/
├── assets/
│   ├── board/        board_bg.png, board_panel.png, board_tile.png,
│   │                 cell_empty.png, cell_hover.png, cell_last.png, cell_win.png
│   ├── fonts/        "Kenney Future.ttf", "Kenney Future Narrow.ttf"
│   ├── panels/       banner.png, dialog.png, sidebar.png
│   ├── pieces/       x_red.png, o_blue.png (dùng), các màu khác để sẵn
│   ├── ui/
│   │   ├── buttons/  blue_flat.png, green_flat.png, grey_flat.png,
│   │   │             red_flat.png, yellow_flat.png,
│   │   │             blue_line.png, green_line.png, ... (copy từ kenney_ui-pack)
│   │   └── icons/    (các icon hiện có)
│   └── removed/      btn_*.png cũ (chỉ tham khảo, code KHÔNG đọc)
├── user_data/        (bị .gitignore; tạo runtime)
│   ├── setting.ini   [User] username = ...
│   └── saves/        *.data (ván đã lưu), session.tmp (ván đang chơi)
├── src/
│   ├── main.py  app.py  smoke_test.py
│   ├── core/     settings.py  assets.py  states.py  screen.py  config.py
│   ├── ui/       Button.py  TextBox.py  label.py  dialog.py  fileListView.py
│   ├── screens/  startScreen.py  settingScreen.py  gameScreen.py
│   ├── game/     board.py  flow.py  session.py
│   └── storage/  saveStore.py
├── docs/screenshots/  (ảnh chụp màn hình cho báo cáo)
├── AGENTS.md  ARCHITECTURE.md  README.md  requirements.txt
```

> Ghi chú: các mục §6 bên dưới ghi đường dẫn theo layout phẳng cũ (`src/board.py`, …); vị trí hiện
> tại xem cây thư mục ở trên (ví dụ `src/game/board.py`, `src/ui/Button.py`).

---

## 3. Sơ đồ lớp

folder
docs/flows

---

## 6. Đặc tả class & hàm

### 6.1 `src/app.py` — `App`

| Hàm | Chức năng | Output |
|---|---|---|
| `__init__()` | Tạo cửa sổ, clock, **3 screen một lần**, `flow`, `dialog=None`, `state=START`, `running=True` | — |
| `create_screen()` | `set_mode` FULLSCREEN hoặc RESIZABLE + `set_caption` | `Surface` |
| `navigate(target)` | Nếu `target == SETTINGS` → `screens[SETTINGS].configure(self.state)`; sau đó `self.state = target`. **Không tạo instance** | — |
| `open_dialog(dialog)` | Gán `self.dialog` và `layout()` ngay để không lệch 1 frame | — |
| `close_dialog()` | `self.dialog = None` | — |
| `handle_event(event)` | Định tuyến: QUIT → đóng dialog hoặc `flow.request_quit()`; F11; Ctrl+S/Ctrl+Shift+S; Esc → đóng dialog hoặc thoát fullscreen; còn lại → dialog (nếu mở) hoặc screen hiện tại | — |
| `step()` | `layout` → xử lý event → `flow.tick` → `update` → `render` → render dialog → `flip` → `clock.tick(FPS)` | — |
| `run()` | `while self.running: self.step()` | — |

### 6.2 `src/screen.py` — `Screen` (base)

| Hàm | Chức năng |
|---|---|
| `layout(surface)` | Chỉ gọi `arrange()` khi kích thước surface **thay đổi** (cache `_laid_out_size`) |
| `arrange(surface)` | Lớp con đặt vị trí sprite (mặc định rỗng) |
| `handle_event(event)` | Fan-out event tới mọi sprite có `handle_event` (duck typing) |
| `update()` | `self.sprites.update()` |
| `render(surface)` | Vẽ background (`background()` cache theo kích thước) rồi `sprites.draw` |
| `background(surface)` | `smoothscale` `board_bg.png` theo kích thước surface, cache |
| `reset()` | No-op — lớp con override nếu có trạng thái (GameScreen) |

### 6.3 `src/startScreen.py` — `StartScreen`

| Hàm | Chức năng |
|---|---|
| `__init__(flow)` | 3 nút: **New Game** (`green`, → `flow.new_game()`), **Continue** (`blue`, → `flow.open_continue()`), **Settings** (`grey`, → `navigate(SETTINGS)`) |
| `arrange(surface)` | Xếp 3 nút dọc, giữa màn hình |

### 6.4 `src/settingScreen.py` — `SettingScreen`

| Hàm | Chức năng |
|---|---|
| `__init__(flow)` | Tạo `game_button` ("Back to Game", `blue`), `start_button` ("Back to Start", `grey`), `username_box`; mặc định chỉ hiện `start_button` |
| `configure(source_state)` | `source == GAME` → `sprites.add(game_button)`, `buttons=[game, start]`; ngược lại → `sprites.remove(game_button)`, `buttons=[start]`. Cập nhật `username_box.editable = (source != GAME)`; `blur()`; **`_laid_out_size = None`** để arrange lại |
| `arrange(surface)` | Ô username phía trên, các nút dọc ở giữa dưới |
| callback | `Back to Game` → `flow.return_to_game()`; `Back to Start` → `flow.request_leave(START)` |

### 6.5 `src/gameScreen.py` — `GameScreen`

| Hàm | Chức năng |
|---|---|
| `__init__(flow)` | `board`, `status_label`, `save_button`/`save_as_button` (nhỏ, góc trên-trái), `home_button`, `settings_button`; nối `board.on_move = self.after_move` |
| `after_move()` | `flow.after_move()` (tạo `.tmp`), cập nhật label từ `board.status/current_player` |
| `reset()` | `board.reset()` + cập nhật label (gọi khi New Game / Continue) |
| `arrange(surface)` | Board ở `midtop` (BOARD_MARGIN); label bên phải; nút nhỏ góc trên-trái; Home/Settings đáy |

### 6.6 `src/board.py` — `Board(Sprite)`

| Hàm | Chức năng | Output |
|---|---|---|
| `__init__()` | `rows/cols/cell_size`; dựng **base surface** từ `cell_empty.png` (tile 1 lần); `reset()` | — |
| `reset()` | grid trống, `current_player=X`, `status="playing"`, `last_move=None`, `win_cells=[]`, redraw | — |
| `place(row, col)` | Kiểm tra hợp lệ → ghi quân → kiểm tra thắng (≥5, 4 hướng) → hòa khi đầy → đổi lượt → redraw → gọi `on_move` | `bool` |
| `cell_at(pos)` | Đổi toạ độ chuột → `(row, col)` hoặc `None` | `tuple|None` |
| `handle_event(event)` | `MOUSEMOTION` → cập nhật ô hover; click trái → `place()` | — |
| `update()` | Theo dõi hover, redraw khi ô hover đổi | — |
| `to_state()` | dict trạng thái (xem §7) | `dict` |
| `load_state(state)` | Dựng lại grid bằng cách replay `moves`, khôi phục `current_player/status/last_move/win_cells` | — |
| `_check_win(r, c)` | Đếm chuỗi ≥5 theo 4 hướng, trả về danh sách ô thắng | `list` |
| `_redraw()` | base + `cell_last` + `cell_hover` + quân (`x_red`/`o_blue`) + `cell_win` | — |

### 6.7 `src/Button.py` — `Button(Sprite)`

| Hàm | Chức năng |
|---|---|
| `__init__(text, on_click, width, height, color, font_size, enabled=True)` | Nền = `assets.nine_slice(buttons/<color>_flat.png, (w,h), margin)`; chữ render **runtime** bằng font assets, màu tương phản theo bảng `BUTTON_TEXT_COLORS`; ảnh hover = làm sáng |
| `set_text(text)` | Đổi nhãn, dựng lại ảnh |
| `set_enabled(bool)` | Disabled: ảnh xám/mờ, bỏ qua click |
| `handle_event(event)` | Click trái trong `rect` → `on_click()` |
| `update()` | Đổi ảnh normal/hover theo vị trí chuột |

### 6.8 `src/label.py` — `Label(Sprite)`

| Hàm | Chức năng |
|---|---|
| `__init__(text, size, color, align)` | Render chữ bằng `assets.font()`; giữ `rect` |
| `set_text(text)` | Dựng lại surface + giữ tâm cũ |

### 6.9 `src/TextBox.py` — `TextBox(Sprite)`

| Hàm | Chức năng |
|---|---|
| `__init__(caption, text="", editable=True, max_length=24, on_change=None)` | Nền `panels/banner.png` (smoothscale), caption + giá trị |
| `focus()/blur()` | Bật/tắt nhập, bật/tắt con trỏ nhấp nháy |
| `handle_event(event)` | Click → focus (nếu editable); `pygame.TEXTINPUT` → thêm ký tự (hỗ trợ tiếng Việt/IME); `BACKSPACE`; `RETURN` → blur; mỗi thay đổi gọi `on_change` |
| `set_text(text)` | Đặt giá trị (dùng khi mở prompt Save As/rename) |

> Font cho văn bản người dùng nhập dùng **font hệ thống hỗ trợ tiếng Việt** (fallback khi Kenney thiếu glyph).

### 6.10 `src/dialog.py` — `Dialog(Screen)` + hàm dựng

| Hàm | Chức năng |
|---|---|
| `Dialog(title)` | Overlay: scrim tối + panel (`panels/dialog.png` 9-slice), title |
| `add_widget(widget)` | Thêm sprite con (Label/TextBox/FileListView/…) |
| `add_button(text, callback, color)` | Thêm nút hành động (Yes/No/Cancel/Save/Save As/Don't Save/OK) |
| `arrange(surface)` | Căn giữa panel, xếp widget dọc, nút ngang hàng dưới |
| `handle_event(event)` | Chỉ xử lý widget/nút của dialog; click ngoài panel bị chặn (modal) |
| `render(surface)` | Vẽ scrim lên toàn màn hình rồi panel + widget |
| `confirm(title, message, on_yes, on_no, on_cancel)` | Hàm dựng: hộp 3 lựa chọn |
| `choice(title, message, options)` | Hàm dựng: `options = [(text, callback, color)]` (Save/Save As/Don't Save) |
| `prompt(title, initial, on_ok, on_cancel)` | Hàm dựng: nhập tên (TextBox + OK/Cancel) |

### 6.11 `src/fileList.py` — `FileListView(Sprite)`

| Hàm | Chức năng |
|---|---|
| `__init__(width, height, on_select, on_rename, on_delete)` | Khung danh sách, callback |
| `set_files(files)` | Nạp `[{path, name, saved_at}]` (đã sort mới nhất trước), tính `max_scroll` |
| `handle_event(event)` | `MOUSEWHEEL` cuộn; kéo thanh cuộn; click dòng → `on_select`; click "Rename"/"Delete" trong dòng → callback |
| `_redraw()` | Vẽ từng dòng: tên + ngày (`dd/mm/yyyy HH:MM`) + Rename/Delete; vẽ thanh cuộn |
| `update()` | Cuộn quán tính/giới hạn, redraw khi cần |

### 6.12 `src/saveStore.py` — `SaveStore`

| Hàm | Chức năng |
|---|---|
| `SAVE_DIR = user_data/saves`, `TMP_FILE = user_data/saves/session.tmp` | Đường dẫn |
| `list_saves()` | Quét `*.data`, đọc `name/saved_at`, sort **mới nhất trước** |
| `load(path)` | Đọc JSON → dict (kiểm tra `version`) |
| `write(path, state)` | Ghi JSON **atomic** (file tạm + `replace`), cập nhật `saved_at` |
| `rename(path, new_name)` | Kiểm tra trùng/ký tự cấm → đổi tên file + cập nhật `name` |
| `delete(path)` | Xoá file |
| `exists(name)` | Tên đã tồn tại? |
| `unique_name(base="untitled")` | `untitled`, `untitled_1`, `untitled_2`, … |
| `sanitize(name)` | Bỏ ký tự Windows cấm `<>:"/\|?*`, trim; giữ tiếng Việt + khoảng trắng |
| `create_tmp(state)` / `delete_tmp()` | Tạo/xoá `session.tmp` |

### 6.13 `src/session.py` — `GameSession`

| Hàm | Chức năng |
|---|---|
| `reset()` | `file_path=None`, `saved_state=None`, `last_autosave=now` |
| `has_content()` | `board` có ≥ 1 quân |
| `dirty()` | `board.to_state() != saved_state` |
| `load(path)` | `saved_state = store.load(path)`, `board.load_state`, `file_path = path` |
| `ensure_tmp()` | Nếu `file_path is None` và có quân → `create_tmp(state)` + link |
| `save()` | Ghi vào `file_path`, `saved_state = state` |
| `save_as(path)` | Ghi file mới, `file_path = path`, `saved_state = state`, xoá `.tmp` cũ |
| `tick(now_ms)` | Nếu có file + có quân + `now-last >= AUTOSAVE_MS` → `store.write`, `saved_state = state` |

### 6.14 `src/flow.py` — `GameFlow`

| Hàm | Chức năng |
|---|---|
| `__init__(navigate, open_dialog, close_dialog, quit_app, now)` | Nhận callback từ `App` (giảm coupling); tạo `SaveStore`, `GameSession` |
| `new_game()` | `board.reset()`, `session.reset()`, `navigate(GAME)` |
| `continue_game(path)` | `session.load(path)`, `board.load_state`, `navigate(GAME)` |
| `open_continue()` | Danh sách rỗng → dialog "No saved games"; ngược lại mở `FileListView` + callback rename/delete/select |
| `request_leave(target)` | Guard: confirm → (rỗng? rời ngay) → (.tmp luôn hỏi lưu / .data dirty hỏi lưu / .data sạch rời ngay) → Save/Save As/Don't Save → hoàn tất `navigate(START)` hoặc `quit_app()` |
| `return_to_game()` | `navigate(GAME)` — không guard |
| `save()` | `.data` → ghi; `.tmp/None` → `save_as()` |
| `save_as()` | Mở prompt tên → validate → ghi → relink → nếu đang trong luồng thoát thì hoàn tất |
| `after_move()` | `session.ensure_tmp()` |
| `tick(now_ms)` | `session.tick()` (auto-save) |
| `_finish_leave(target)` | `session.reset()`; `navigate(START)` hoặc `quit_app()` |

### 6.15 `src/config.py` — cấu hình người dùng

| Hàm | Chức năng |
|---|---|
| `FILE = user_data/setting.ini` | Đường dẫn (UTF-8) |
| `load_username()` | Đọc `[User] username` |
| `username()` | Giá trị hiện tại (memory) |
| `set_username(text)` | Cập nhật memory + ghi file ngay |
| `use_file(path)` | Cho test trỏ sang file tạm |

### 6.16 `src/assets.py` — loader

| Hàm | Chức năng |
|---|---|
| `ASSETS_DIR = ../assets` | Gốc asset (resolve theo vị trí file, không theo CWD) |
| `load(*path)` | `pygame.image.load(...).convert_alpha()`, **cache** theo path |
| `font(size, unicode=False)` | Font Kenney (UI) hoặc font hệ thống (text người dùng), cache |
| `nine_slice(image, size, margin)` | Kéo giãn 9-slice giữ nguyên góc — dùng cho Button/Dialog |

---

## 7. Định dạng file lưu (`*.data` — JSON)

```json
{
  "version": 1,
  "name": "untitled",
  "created_at": "2026-12-04T10:15:00",
  "saved_at": "2026-12-04T10:20:31",
  "rows": 15,
  "cols": 15,
  "win_length": 5,
  "moves": [[7, 7, 1], [7, 8, 2], [8, 8, 1]],
  "current_player": 2,
  "status": "playing"
}
```

- `moves` là **nguồn sự thật** (replay để dựng lại grid/status) → dễ kiểm thử, mở đường cho undo.
- `status`: `"playing" | "x_wins" | "o_wins" | "draw"`.
- `player`: `1 = X`, `2 = O`.
- `session.tmp` dùng **cùng format**, luôn ẩn khỏi danh sách Continue, **xoá sau khi lưu thành công**.

---

## 8. Quy ước UI

| Thành phần | Quy ước |
|---|---|
| Nút chính | 340×96, 9-slice margin 24, font 32 |
| Nút nhỏ (Save/Save As) | 160×48, font 20 |
| Màu nút | New Game `green`, Continue `blue`, Settings/Back to Start `grey`, Back to Game `blue`, Save `green`, Save As `grey`, Yes `green`, No `red`, Discard `grey` |
| Màu chữ | Theo bảng tương phản `BUTTON_TEXT_COLORS` (nền sáng → chữ đậm; nền tối → chữ sáng) |
| Board | 15×15, cell 36px (540px), `BOARD_MARGIN = 16` |
| Quân | `x_red.png` (X), `o_blue.png` (O) |
| Ô | `cell_hover` khi rê chuột, `cell_last` nước mới nhất, `cell_win` các ô thắng |
| Label trạng thái | Bên phải bàn cờ; chữ Anh: `Turn: X`, `Turn: O`, `X wins!`, `O wins!`, `Draw` |
| Cửa sổ | 1280×720 (16:9 khớp `board_bg.png`), RESIZABLE, F11 fullscreen |

---

## 9. Quyết định thiết kế (từ `questions.md`)

| # | Quyết định |
|---|---|
| Q1 | Copy `button_rectangle_flat.png` 5 màu (blue/green/grey/red/yellow) + `button_rectangle_line.png` vào `assets/ui/buttons/` (được track) |
| Q2–Q3 | Nút 340×96 / 160×48; chữ tương phản với nền; **xuất screenshot** để duyệt (M1, M2) |
| Q4 | File `.data`, nội dung JSON |
| Q5 | `untitled`, `untitled_1`, `untitled_2`, … |
| Q6 | Save với `.tmp` = Save As; Save với `.data` = ghi thẳng |
| Q7 | "Don't Save" trong luồng thoát = không lưu nhưng **vẫn rời** |
| Q8 | `.tmp` không hiện trong Continue; xoá sau khi lưu thành công |
| Q9 | Không có file → dialog "No saved games" |
| Q10 | `user_data/` bị ignore; `src/setting.ini` đã xoá |
| Q11 | Bảng rỗng vẫn hỏi "Do you want to quit?" nhưng **không** hiện hộp Save |
| Q12 | `Esc` = đóng dialog / thoát fullscreen (không thoát game); `Ctrl+S` = Save; `Ctrl+Shift+S` = Save As (ở lại game, relink file); `F11` fullscreen |
| Q13 | QUIT → dialog Yes/No; No = đóng dialog, ở lại; QUIT khi dialog đang mở = đóng dialog; Esc chỉ đóng dialog hoặc thoát fullscreen |
| Q14 | Auto-save ghi thẳng file hiện tại (`.tmp` hoặc `.data`); `.data` sạch → rời ngay; `.tmp` **luôn** hỏi lưu |
| Q15 | Save As trùng tên → báo lỗi, bắt nhập tên khác |
| Q16 | GameScreen không có nút Load |
| Q17 | ≥ 5 quân liên tiếp là thắng; hòa khi bảng đầy |
| Q18 | UI tiếng Anh |
| Q19 | Label bên phải bàn cờ |
| Q20 | Dùng `cell_hover`, `cell_last`, `cell_win` |
| Q21 | Quân `x_red` / `o_blue` |
| Q22 | Cuộn bằng mousewheel **và** thanh cuộn kéo được |
| Q23 | Giữ ô username trong Settings |
| Q24 | File mới đặt `camelCase` |
| Q25 | Cho phép tên file + username tiếng Việt có dấu/khoảng trắng (TEXTINPUT + font fallback) |

**Đã xác nhận:** dialog "Do you want to quit?" chỉ có 2 nút — `Yes` = đi tiếp luồng lưu rồi rời,
`No` = ở lại (đóng dialog). Muốn rời mà không lưu thì chọn `Discard` ở bước tiếp theo.

---

## 10. Kiểm thử (smoke_test.py)

| Nhóm | Kiểm tra |
|---|---|
| Khởi động | 3 screen tạo 1 lần; `screens[SETTINGS]` **cùng instance** qua nhiều lần vào |
| Start | 3 nút; Continue rỗng → "No saved games" |
| Continue | sort mới nhất trước; rename; delete; chọn → GAME |
| Board | đặt quân, luân phiên, ô chiếm bị từ chối, thắng ≥5, hòa khi đầy, label đổi |
| Persistence | `.tmp` sinh sau quân đầu; auto-save sau 45 s (đồng hồ giả); Save/Save As; xoá `.tmp` sau lưu |
| Leave | rỗng → chỉ confirm; `.tmp` → luôn hỏi lưu; `.data` sạch → rời ngay; `.data` dirty → hỏi; Discard; No = ở lại |
| Dialog | QUIT khi dialog mở → đóng dialog; modal chặn click nền |
| Tiện ích | F11; Ctrl+S; Ctrl+Shift+S; Esc (đóng dialog / thoát fullscreen) |

Chạy: `python src/smoke_test.py` (headless, `user_data` tạm, `flow.now` injectable).

---

## 11. Trạng thái hiện tại & thứ tự thực hiện

**Hiện tại (sau commit `efe7d97`):** game **không chạy** — `assets.py` còn trỏ `../caro/caro-assets`,
`FONT_FILE` sai, `btn_*.png` đã chuyển vào `assets/removed/`. `Board` chỉ vẽ lưới (chưa có gameplay),
`SettingScreen` còn tạo mới mỗi lần, chưa có save/load/dialog.

| Mốc | Nội dung | Kết quả kiểm chứng |
|---|---|---|
| **M0** | Sửa path `assets.py`/font; copy `button_rectangle_flat/line` vào `assets/ui/buttons/` | `python src/smoke_test.py` chạy lại được |
| **M1** | Button chữ + 9-slice; Start 3 nút; `configure()`; screens 1 lần | **Screenshot bảng màu nút** → `docs/screenshots/buttons.png` |
| **M2** | Board gameplay + label + hover/last/win | **Screenshot màn hình game** → `docs/screenshots/game.png` |
| **M3** | `user_data`, `config`, `SaveStore`, `GameSession`, New Game/Continue | `.data`/`.tmp` đúng |
| **M4** | `Dialog`, `FileListView`, leave guard, Save/Save As | luồng thoát đầy đủ |
| **M5** | Auto-save, hotkeys, nút Save/Save As | 45 s tự lưu |
| **M6** | `smoke_test` mở rộng, `AGENTS.md`, polish | toàn bộ test xanh |
