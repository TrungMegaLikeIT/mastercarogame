# Luồng hoạt động của code — Cờ Caro

Mỗi sơ đồ Mermaid nằm trong một file riêng ở `docs/flows/` (đuôi `.mmd`). Mở file để xem/sửa; GitHub,
GitLab và VS Code (extension Mermaid) render trực tiếp.

> **Esc**: chỉ đóng dialog đang mở, hoặc thoát fullscreen — **không** thoát game và không đổi màn hình
> (`App.handle_key` trong `src/app.py`).

## 1. Tổng quan và vòng lặp

| Sơ đồ | File | Nội dung |
|---|---|---|
| Class diagram | [class.mmd](docs/flows/class.mmd) | Quan hệ giữa `App`, `Screen` + 3 màn hình, `Dialog`, `FileListView`, `Board`, `Button`, `Label`, `TextBox`, `GameFlow`, `GameSession`, `SaveStore` |
| Call graph | [call_graph.mmd](docs/flows/call_graph.mmd) | 174 hàm/phương thức, 555 lời gọi — sinh từ `out.json` |
| Call graph (top-down) | [call_graph2.mmd](docs/flows/call_graph2.mmd) | Cây gọi hàm từ `main()`: 121 nút, 63 hàm được mở rộng; **mỗi cạnh có ghi chú** việc gọi hàm để làm gì; `↺` = hàm đã xuất hiện ở nhánh khác |
| Vòng lặp chính | [gameloop.mmd](docs/flows/gameloop.mmd) | `App.run` → `step`: layout → xử lý event → `flow.tick` → update → render (kèm dialog) → flip |
| Định tuyến sự kiện | [eventhandling.mmd](docs/flows/eventhandling.mmd) | `QUIT`, `F11`, `Esc`, `Ctrl+S` / `Ctrl+Shift+S`, chuột; ưu tiên dialog đang mở |
| Chuyển màn hình | [gamestate.mmd](docs/flows/gamestate.mmd) | `ScreenState` START / SETTINGS / GAME, Continue dialog, `configure(source_state)` |

## 2. Ván chơi

| Sơ đồ | File | Nội dung |
|---|---|---|
| Ván mới | [firstgame.mmd](docs/flows/firstgame.mmd) | New Game → `session.start_new` → reset bàn → nước đầu tiên tạo `session.tmp` |
| Luật chơi | [gamemechanic.mmd](docs/flows/gamemechanic.mmd) | Đặt quân, kiểm tra thắng (≥ 5) / hòa, cập nhật `status_label` |

## 3. Lưu, Continue và thoát

| Sơ đồ | File | Nội dung |
|---|---|---|
| Continue | [filemanager.mmd](docs/flows/filemanager.mmd) | Danh sách file (mới nhất trước), mở / đổi tên / xoá, cuộn chuột + thanh cuộn |
| Rời game | [quitgame.mmd](docs/flows/quitgame.mmd) | Home / X / Back-to-Start → "Do you want to quit?" Yes/No → Save / Save As / Discard |
| Save / Save As | [save.mmd](docs/flows/save.mmd) | Lưu đè file `.data`, Save As (kiểm tra trùng tên), Save trên `.tmp` = Save As |
| Auto-save | [autosave.mmd](docs/flows/autosave.mmd) | Mỗi 45 s ghi vào file đang liên kết, cập nhật `saved_state` |
| Vòng đời file | [filesave.mmd](docs/flows/filesave.mmd) | Chưa có file → `session.tmp` → `<tên>.data`, `.tmp` bị xoá sau khi lưu |

## 4. Ô nhập chữ (`TextBox`)

| Sơ đồ | File | Nội dung |
|---|---|---|
| Focus / vùng chọn | [textboxfocus.mmd](docs/flows/textboxfocus.mmd) | Blurred ↔ Focused, Caret ↔ Selection, ô read-only |
| Bàn phím | [textboxkey.mmd](docs/flows/textboxkey.mmd) | Nhánh Ctrl (undo/redo, chọn, copy/cut/paste, xoá từ) và nhánh thường (di chuyển, Tab = 4 dấu cách) |
| Giữ Backspace / Delete | [backspacedelete.mmd](docs/flows/backspacedelete.mmd) | Lặp xoá: chờ 350 ms rồi 45 ms mỗi lần, dừng khi KEYUP |
| Chuột | [mousetextbox.mmd](docs/flows/mousetextbox.mmd) | Click đặt caret, double-click chọn từ, Shift+click, kéo chuột |
| Undo / Redo | [undoredo.mmd](docs/flows/undoredo.mmd) | `_push_undo` (giới hạn 50), `undo` / `redo` / `_restore` |
| Clipboard | [clipboard.mmd](docs/flows/clipboard.mmd) | Ctrl+C/X/V qua `pygame.scrap` (UTF-8), fallback biến `_CLIPBOARD` |
| Vẽ | [caret.mmd](docs/flows/caret.mmd) | Highlight vùng chọn, cuộn ngang theo caret, caret nhấp nháy |

## 5. Quy ước

- Bàn cờ: 15×15, ô 36 px, thắng khi ≥ `WIN_LENGTH` (5) quân liên tiếp, hòa khi bàn đầy.
- Auto-save: `settings.AUTOSAVE_MS` (45 000 ms).
- TextBox: `TAB_SPACES = 4`, `REPEAT_DELAY_MS = 350`, `REPEAT_INTERVAL_MS = 45`,
  `UNDO_LIMIT = 50`, `CARET_BLINK_MS = 500`.
- Code hiện tại chia package trong `src/`: `core/`, `ui/`, `screens/`, `game/`, `storage/`.
