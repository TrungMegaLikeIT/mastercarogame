# Kế hoạch Hậu ván đấu (Post-game): Khóa Undo, Đầu hàng, Chế độ Đánh giá & Điểm số

> **Loại tài liệu:** Thiết kế kỹ thuật + kế hoạch triển khai (chỉ tài liệu, **không kèm mã nguồn**).
> **Trạng thái:** Đề xuất để triển khai theo giai đoạn; chưa sửa bất kỳ tệp mã nguồn nào.
> **Mốc khảo sát:** nhánh `tuan5`, HEAD `0ca09eb`; Python 3.14, `pygame-ce`, chạy `python src/main.py` từ gốc repo, kiểm thử `python src/smoke_test.py`.
> **Phạm vi v1:** màn chơi cổ điển `GameScreen` — `PlayMode.SELF_PLAY` (Local PvP) và `PlayMode.COMPUTER` (Vs AI), hai luật `normal` và `vietnam`.
> **Ngoài phạm vi v1:** toàn bộ Story Mode (`StoryScreen`, `StorySceneScreen`, `StoryGameScreen`, `StoryBattle`, `caro-ai-item-v1.pt`). Story được bảo toàn nguyên trạng; phần mở rộng cho Story chỉ bàn ở Giai đoạn 4.
> **Không được sửa:** `AGENTS.md`, `caro-ai-item-v1.pt`, `kich_ban_storymode_day_du.docx`, `docs/AI_ITEM_TRAINING_PLAN.md`, `docs/AI_UPGRADE_PLAN.md` (kế hoạch anh em — tài liệu này không đọc/ghi tệp đó). Không thêm mã triển khai trong bước lập kế hoạch.

---

## 0. Tóm tắt điều hành

| Hạng mục | Quyết định chính | Điểm bất biến |
|---|---|---|
| **A. Khóa Undo sau khi kết thúc** | Khóa ở tầng luật (`Board.undo` từ chối khi `is_over`) **và** tầng điều phối (`GameScreen.undo`, `GameFlow.undo` trả `False`, không đổi trạng thái). Nút Undo bị vô hiệu; Ctrl+Z đi cùng một cửa. | Mọi đường Undo (nút, phím, save đã nạp) đều bất lực sau terminal; Undo trước terminal — kể cả hoàn tác cặp X + AI trong COMPUTER — giữ nguyên. |
| **B. Đầu hàng** | Thêm nguyên nhân kết thúc và người đầu hàng vào `Board`; vẫn giữ `status` cũ (`x_wins`/`o_wins`) để tương thích. Có hộp thoại xác nhận. | SELF_PLAY: người đang tới lượt được đầu hàng và thua. COMPUTER: chỉ con người X được đầu hàng ở lượt X; AI không bao giờ đầu hàng, nút không khả dụng trong lượt AI. Hủy suy luận đang chạy. |
| **C. Chế độ Đánh giá** | Thêm `ScreenState.EVALUATION` và **một** `EvaluationScreen` tạo sẵn trong `App.__init__`. Mở từ màn chơi sau terminal, xem lại ván read-only. | Không dùng modal cho toàn màn; không tạo màn mới mỗi lần vào; không sửa bàn cờ gốc; không kích hoạt AI; không lưu dữ liệu đánh giá vào save. |
| **D. Mô hình điểm** | Một giá trị chuẩn cố định theo X: `s ∈ [-100, +100]` (số nguyên). `E_X = s`, `E_O = -s`. | Tổng hai góc nhìn luôn bằng 0; đổi góc nhìn chỉ đổi dấu; làm tròn một lần; kết quả hòa thuần là `0/0`, điểm ván hòa vẫn cộng thành phần chất lượng nước đi theo trọng số; kết quả cuối và từng thế cờ dùng cùng thang. |
| **E. Kiến trúc** | 2 mô-đun mới: `src/gameEvaluation.py` (miền + dịch vụ thuần) và `src/evaluationScreen.py` (UI kế thừa trực tiếp `Screen`). | Không thêm lớp con cho `Board`/`Dialog`; composition qua `Board` + evaluator; mọi tham số vào `settings.py`; ảnh/label dùng `assets`/font unicode. |
| **F. Trải nghiệm** | Nút `Đầu hàng` (Resign) và `Đánh giá` (Game Evaluation) trên `GameScreen`; hộp thoại xác nhận; màn đánh giá có timeline, bàn replay, thẻ chỉ số, điều hướng chuột/phím. | Nhãn tiếng Việt có dấu dùng `unicode=True`; trạng thái nút phản ánh luật; quay lại đúng nơi xuất phát; không làm rò rỉ thao tác vào ván thật. |
| **G. Triển khai** | 4 giai đoạn, mỗi giai đoạn chạy được và có kiểm thử hồi quy; `smoke_test.py` là lưới an toàn chính. | Cập nhật rõ các assert cũ mâu thuẫn với luật khóa Undo; bổ sung test cho save cũ, đầu hàng, điểm đối kháng, UI không tương tác nhầm. |

---

## 1. Hiện trạng và ràng buộc phải tôn trọng

### 1.1. Ràng buộc kiến trúc (từ `AGENTS.md` và mã hiện có)

- Hướng đối tượng, SOLID, **composition over inheritance**, ghép lỏng / gắn kết cao, KISS.
- Tối đa **2 tầng kế thừa**, không tính lớp nền pygame. Hiện các màn kế thừa trực tiếp `Screen`; `Dialog(Screen)` không có lớp con. Vì vậy màn đánh giá mới phải là `EvaluationScreen(Screen)`, không kế thừa `Dialog`/`GameScreen`.
- Chuyển cảnh bằng **enum `ScreenState`** và các đối tượng màn **tạo sẵn một lần** trong `App.__init__`; không cờ boolean cho màn, không dựng lại màn khi chuyển. Tài liệu hiện hành của repo còn có trạng thái bổ sung `BOTS`/`BotScreen`; kế hoạch này chỉ thêm đúng một giá trị `EVALUATION` và một màn tương ứng.
- Mọi tham số tinh chỉnh nằm trong `settings.py`. Ảnh/âm thanh/font lấy qua `assets.load()` / `assets.font(size, unicode=True)`.
- Chữ tiếng Việt có dấu (nhãn nút, tiêu đề, thông báo) phải dùng `Button(..., unicode=True)` hoặc `Label(..., unicode=True)`; không dùng mặc định font Kenney Future cho tiếng Việt.
- Trạng thái `flow.dialog_active`/`App.dialog` hiện là cơ chế modal của repo dù `AGENTS.md` mô tả `App.dialog`; kế hoạch giữ nguyên cơ chế modal hiện có, chỉ dùng nó cho hộp xác nhận ngắn, không dùng cho màn đánh giá.
- Story Mode không được chạm `flow.session`, `SaveStore`, danh sách Continue; mọi thay đổi v1 chỉ tác động đường chơi cổ điển.

### 1.2. Điểm tựa mã nguồn hiện tại (quan sát trực tiếp)

| Tệp | Hiện trạng liên quan | Tác động dự kiến |
|---|---|---|
| `src/states.py` | `ScreenState` có `START, MODE, BOTS, SETTINGS, GAME, STORY, STORY_SCENE, STORY_GAME`; `PlayMode` có `COMPUTER`/`SELF_PLAY`, `from_save()` mặc định SELF_PLAY với save cũ/không rõ. | Thêm `ScreenState.EVALUATION`; không đổi giá trị lưu của `PlayMode`. |
| `src/board.py` | `status` chỉ có `playing`, `x_wins`, `o_wins`, `draw`; `undo()` không kiểm tra `is_over`; `place()` chặn sau terminal; `to_state()` lưu `rows, cols, win_length, rule, moves, current_player, status`; `load_state()` tin `status` và tự tính lại `win_cells` từ `last_move`. | Thêm metadata nguyên nhân/người đầu hàng; khóa `undo()`; chuẩn hóa khi nạp save; reset/undo xóa metadata. |
| `src/gameScreen.py` | `after_move()` bật Undo theo `bool(board.moves)` và kích hoạt phản ứng bot khi game over; `undo()` chọn 1 hoặc 2 bước theo chẵn lẻ số nước, hủy suy luận; `_is_opponent_turn()` nhận diện lượt O của COMPUTER; `handle_event()` chuyển tiếp sự kiện cho dải nút khi đang là lượt đối thủ; `arrange()` đặt Save/Save As góc trên trái, Rematch góc trên phải, Undo ngay trái Rematch, Home/Settings giữa dưới. | Thêm nút Resign, Game Evaluation; khóa Undo terminal; luồng yêu cầu đầu hàng; nới danh sách nút được chuyển tiếp trong lượt AI; cập nhật trạng thái/nhãn sau terminal. |
| `src/flow.py` | `new_game()`/`continue_game()`/`after_move()` điều phối session; `undo()` gọi `self.game.undo()`; `_guard_leave()` hỏi trước khi rời ván; `open_continue()`/`continue_game()` nạp save; các hàm Story tách riêng. | Thêm API đầu hàng, mở/đóng đánh giá, cung cấp ảnh chụp read-only; giữ đường rời ván nhất quán. |
| `src/app.py` | `App.__init__` tạo sẵn mọi màn; `handle_key()` Ctrl+Z chỉ gọi `flow.undo()` ở `GAME`; Esc ở `GAME` gọi `flow.request_home()`; `step()` chỉ gọi `advance_inference()` khi `state == GAME` và không có dialog; `navigate()` hủy suy luận khi rời GAME. | Không gọi suy luận ở `EVALUATION`; Esc trong `EVALUATION` quay lại ván đã kết thúc; Ctrl+Z ở `EVALUATION` bị chặn tự nhiên. |
| `src/session.py` | Lưu JSON `{**board.to_state(), "mode": mode.value}`; `.tmp` là phiên mới, save `.data` là bản ghi thật; autosave/ensure_tmp/save không sửa đổi các khóa lạ về mặt cấu trúc. | Các khóa terminal mới đi vào save mà không cần nâng cấp lớn; save cũ đọc lên vẫn hợp lệ. |
| `src/saveStore.py` | `list_saves()` trả `{name, saved_at, rule, path}`; ghi/đọc JSON, đổi tên, xóa, tạo tên duy nhất. | Không lưu điểm/timeline đánh giá vào save; không đổi định dạng tên tệp. |
| `src/settings.py` | Cửa sổ 1280×720, bàn 15×15 ô 36 px; `SMALL_BUTTON_WIDTH/HEIGHT = 160/48`, `SAVE_GAP = 12`, `BUTTON_GAP = 22`, cỡ chữ nhỏ 20; bảng màu neon; `AUTOSAVE_MS`; các hằng AI/bot/Story. | Thêm khối hằng số `EVAL_*`, `RESIGN_*`, `GAME_EVAL_*`; chỉnh bố cục nút nếu cần nhưng phải kiểm tra không chồng lấn ở 1280×720. |
| `src/dialog.py`, `src/Button.py`, `src/label.py`, `src/screen.py` | `Dialog(title, actions, widgets, unicode, height, width, button_width)`; hành động nút là callback; nút có `set_enabled` và vẽ mờ khi vô hiệu; `Label.set_text`; `Screen` cache kích thước bố cục và nền. | Tái dùng dialog xác nhận; nút mới dùng font unicode khi cần; `EvaluationScreen` phải làm mới layout/ảnh chụp mỗi lần vào. |
| `src/smoke_test.py` | Kiểm thử không cần màn hình cho Start/Mode/Continue/Settings/Game, đầu hàng chưa có, nhiều test cũ khẳng định Undo mở khóa sau thắng/hòa. | Danh sách test phải sửa và bổ sung ở mục G. |

### 1.3. Hệ quả thiết kế rút ra

1. **Không đưa trạng thái hậu ván vào `Board` như một cờ UI.** `Board` chỉ giữ dữ liệu luật cần thiết: `status`, nguyên nhân kết thúc, người đầu hàng; lịch sử ván là `moves`. Mọi thứ về xem lại/điểm số nằm ngoài `Board`, trong dịch vụ đánh giá.
2. **Không dùng Undo hay nạp save để xem lại.** Chế độ đánh giá cần một bản sao chỉ đọc; tuyệt đối không thao tác lên `GameScreen.board` hay `flow.session`.
3. **Không đặt logic điểm vào `GameScreen`.** `GameScreen` chỉ phát yêu cầu mở đánh giá; việc dựng timeline, gọi bộ ước lượng và tính điểm diễn ra trong `gameEvaluation.py` với dữ liệu bất biến.
4. **Tương thích ngược là mặc định.** Save cũ không có trường mới vẫn nạp được; hành vi cũ ở ván chưa kết thúc phải giữ nguyên, trừ những assert cũ cố tình kiểm tra Undo sau terminal.

---

## 2. A — Khóa Undo sau khi ván kết thúc

### 2.1. Định nghĩa terminal

Một ván ở `ScreenState.GAME` là **terminal** khi `Board.is_over` đúng, tức `Board.status != STATUS_PLAYING`. Ba nhóm nguyên nhân:

| Nguyên nhân | `status` | `end_reason` | `win_cells` |
|---|---|---|---|
| Chuỗi thắng hợp lệ theo luật (Normal hoặc Vietnam) | `x_wins`/`o_wins` | `"line"` | Danh sách ô của chuỗi thắng |
| Bàn đầy, không có chuỗi thắng | `draw` | `"full"` | Rỗng |
| Một bên đầu hàng | Bên kia thắng (`x_wins`/`o_wins`) | `"resign"` | Rỗng (không bịa tuyến thắng) |

Terminal chỉ được tạo bởi `Board.place()` (thắng/hòa theo luật), `Board.resign()` (đầu hàng), hoặc dữ liệu save hợp lệ đã được chuẩn hóa khi nạp. UI không tự đặt `status`.

### 2.2. Quy tắc khóa Undo (bất biến A1–A6)

| Mã | Bất biến | Nơi thực thi |
|---|---|---|
| **A1** | Nếu `board.is_over`, `Board.undo()` trả `None` và không thay đổi `grid`, `moves`, `current_player`, `status`, `last_move`, `win_cells`, metadata, hoạt ảnh. | `Board.undo()` kiểm tra đầu tiên. |
| **A2** | Nếu không có nước nào, `Board.undo()` vẫn trả `None` như hiện tại. | `Board.undo()`. |
| **A3** | `GameScreen.undo()` là **no-op sớm** khi bàn terminal: trả `False` trước khi hủy suy luận, xóa `_failed_turn`, gọi `after_move`, ghi `.tmp` hay bất kỳ thay đổi nào. | `GameScreen.undo()`. |
| **A4** | `GameFlow.undo()` chỉ ủy quyền cho `GameScreen.undo()`; không có đường vòng nào khác (không tự `board.undo()`). Phím Ctrl+Z trong `GAME` đi qua đúng cửa này; ở ngoài `GAME` không gọi Undo bàn chơi. | `GameFlow.undo()`, `App.handle_key()`. |
| **A5** | Nút Undo bị `set_enabled(False)` ngay khi terminal, ở mọi đường vào: sau nước thắng của X/O, sau nước hòa, sau đầu hàng, sau khi nạp save đã kết thúc, sau khi quay lại từ màn đánh giá. | `GameScreen.after_move()`. |
| **A6** | Trước terminal, Undo giữ đúng hành vi cũ, kể cả khi đang suy luận AI hoặc sau cặp nước X + AI. | `GameScreen.undo()` + nhánh COMPUTER hiện có. |

### 2.3. Luồng quyết định khi gọi Undo

```text
Gọi Undo từ nút / Ctrl+Z / GameFlow.undo()
        │
        ▼
Có đang ở ScreenState.GAME không? ── Không ──► bỏ qua / đi đường phím hiện hữu
        │ Có
        ▼
board.is_over ? ── Có ──► trả False (A3), không mutate, không autosave
        │ Không
        ▼
board.moves rỗng ? ── Có ──► trả False, nút đang disabled
        │ Không
        ▼
Xác định số bước: COMPUTER → 1 nếu số nước lẻ, 2 nếu chẵn; SELF_PLAY/khác → 1
        │
        ▼
Hủy suy luận đang chạy + xóa trạng thái thất bại tạm thời
        │
        ▼
Lặp board.undo() tối đa số bước (từng bước luôn ở trạng thái chưa terminal
vì nước bị hoàn tác xuất phát từ ván chưa kết thúc)
        │
        ▼
after_move(board): cập nhật nhãn, Undo enabled, flow.after_move tạo .tmp
```

**Vì sao hoàn tác cặp X + AI không mâu thuẫn A1:** chỉ những ván **chưa terminal** mới tới được vòng lặp. Khi đó bàn sau khi bỏ nước O vẫn `playing`, và sau khi bỏ nước X cũng vẫn `playing`. Nếu nước O vừa thắng, bàn đã terminal từ trước và A3 chặn ngay từ đầu, không có vòng lặp nào. Tương tự, nếu người chơi X vừa thắng (số nước lẻ), bàn terminal nên không thể hoàn tác một nước X như hành vi cũ.

### 2.4. Ảnh hưởng tới autosave, dirty và phiên

- Hiện `after_move()` gọi `flow.after_move(board)` → `session.ensure_tmp()`. Vì A3 không gọi `after_move`, một lệnh Undo bị từ chối sau terminal không tạo tệp `.tmp`, không làm bẩn phiên và không kích hoạt autosave.
- Nước kết thúc ván vẫn gọi `after_move()` bình thường để cập nhật UI, phản ứng bot (nếu COMPUTER) và ghi nhận ván đã kết thúc vào `.tmp`/save đang liên kết.
- Mở save terminal rồi nhấn Ctrl+Z: nạp save đặt bàn terminal, `GameScreen.after_move()` chạy trong `flow.continue_game()`, nút Undo bị vô hiệu; Ctrl+Z trả `False`, không đổi `session.dirty`.
- Không được dùng Undo để biến một ván đã lưu kết thúc thành ván đang chơi được. Muốn chơi tiếp phải Rematch / ván mới.

### 2.5. Tác động tới kiểm thử hiện hữu (bắt buộc sửa kỳ vọng)

Các test dưới đây trong `src/smoke_test.py` đang khẳng định hành vi cũ và **phải được viết lại** theo luật mới, không được xóa mất ý nghĩa hồi quy:

| Nhóm test cũ (định vị theo hành vi) | Kỳ vọng cũ | Kỳ vọng mới |
|---|---|---|
| SELF_PLAY: thắng bằng 5 quân rồi Undo | Undo được bật, board trở lại chưa kết thúc, quân cuối bị gỡ | `undo_button` disabled; `game.undo()` trả `False`; `flow.undo()` trả `False`; số nước, `status`, `win_cells`, ô vừa đặt và `session` không đổi. |
| SELF_PLAY: hòa rồi Undo | Undo tiếp tục ván | Board giữ `draw`, Undo bị khóa; các ô giữ nguyên. |
| COMPUTER: con người X thắng rồi Undo | Undo được nước X thắng | Undo bị khóa; trạng thái thắng và phản ứng bot "player_win" còn nguyên. |
| COMPUTER: AI O thắng rồi Undo | Undo kích hoạt lại đường chơi | Undo bị khóa; trạng thái thắng của O và phản ứng bot "bot_win" còn nguyên. |
| COMPUTER: Undo khi AI đang suy luận (ván chưa kết thúc) | Hủy tác vụ, hoàn cặp nước phù hợp | **Giữ nguyên** — đây là hồi quy bắt buộc của A6. |
| COMPUTER: hoàn tác cặp nước X + O trước terminal | Trả về lượt X, bỏ 2 quân | **Giữ nguyên**. |
| Các test đặt quân thường, Save/Save As, mode, rule, Continue | Không liên quan terminal | Giữ nguyên, chỉ cập nhật nếu vị trí nút mới làm đổi phép chọn theo tọa độ cứng (test nên gọi hành vi thay vì tọa độ khi có thể). |

---

## 3. B — Đầu hàng (Resign)

### 3.1. Ngữ nghĩa theo chế độ chơi

| Chế độ | Ai được đầu hàng? | Khi nào? | Người thua | `status` cuối | `resigned_by` |
|---|---|---|---|---|---|
| `SELF_PLAY` | Người đang tới lượt (`board.current_player`) | Ván chưa terminal | Chính người đó | Bên kia thắng | `PLAYER_X` hoặc `PLAYER_O` |
| `COMPUTER` | **Chỉ con người X** (`PLAYER_X`) | Lượt X (`current_player == PLAYER_X`) và chưa terminal | X | `STATUS_O_WINS` | `PLAYER_X` |
| `COMPUTER`, lượt AI O | Không ai | — | — | Không đổi | Không đổi |

- AI O **không bao giờ** gọi hành vi đầu hàng; không có nút/chức năng đầu hàng cho phía AI và không thêm ngẫu nhiên hành vi này vào mô hình.
- Lượt AI xác định bằng `_is_opponent_turn()` (COMPUTER + `current_player == PLAYER_O` + chưa kết thúc). Khi đó:
  - nút Resign bị vô hiệu/ẩn theo thiết kế UI (mục F);
  - nếu vì lý do nào đó callback vẫn được gọi, `GameScreen.request_resign()` trả `False` và không mở dialog, không đổi bàn, không hủy gì.
- Nếu AI vừa thắng hoặc người chơi vừa thắng, ván đã terminal nên yêu cầu đầu hàng bị từ chối trước mọi hiệu ứng.
- Trong SELF_PLAY không có khái niệm AI nên người tới lượt nào cũng có thể đầu hàng; đây là thao tác tự nguyện nhận thua của người đó.
- Thứ tự lượt sau đầu hàng không còn ý nghĩa vì bàn đã terminal; giữ nguyên `current_player` tại thời điểm đầu hàng để lịch sử không bị bóp méo. Không đảo thành bên thắng.

### 3.2. Mô hình dữ liệu mở rộng của `Board`

Bổ sung các hằng/trường **tùy chọn** vào `Board`:

| Trường | Kiểu/giá trị | Ghi chú |
|---|---|---|
| `end_reason` | `None` khi đang chơi; `"line"`, `"full"`, `"resign"` khi kết thúc | Tên hằng nằm trong `Board` để tránh chuỗi ma thuật rải rác. |
| `resigned_by` | `None`, `PLAYER_X`, `PLAYER_O` | Chỉ khác `None` khi `end_reason == "resign"`. |

Quy ước đồng bộ với `status` (nguồn luật sự thật):

| Tình huống | `status` | `end_reason` | `resigned_by` | `win_cells` |
|---|---|---|---|---|
| Đang chơi | `playing` | `None` | `None` | `[]` |
| Thắng bằng chuỗi | `x_wins`/`o_wins` | `"line"` | `None` | Chuỗi thắng hợp lệ |
| Hòa | `draw` | `"full"` | `None` | `[]` |
| X đầu hàng | `o_wins` | `"resign"` | `PLAYER_X` | `[]` |
| O đầu hàng (chỉ SELF_PLAY) | `x_wins` | `"resign"` | `PLAYER_O` | `[]` |

Quy tắc cập nhật trong miền:

- `Board.reset()` và `Board.undo()` (khi hợp lệ) đặt lại `end_reason = None`, `resigned_by = None`, `win_cells = []` như hiện tại.
- `Board._update_status()` khi phát hiện chuỗi thắng đặt `end_reason = "line"`, `resigned_by = None`; khi phát hiện hòa đặt `end_reason = "full"`, `resigned_by = None`; trường hợp còn chơi giữ cả hai `None`.
- Thêm hành vi miền `Board.resign(loser)` (tên cụ thể khi triển khai):
  - từ chối (trả `False`) nếu bàn đã terminal, hoặc `loser` không thuộc `{PLAYER_X, PLAYER_O}`, hoặc `loser != current_player`;
  - đặt `status` là thắng cho bên đối diện, `end_reason = "resign"`, `resigned_by = loser`, `win_cells = []`, `last_move` giữ nguyên nước đi cuối (nếu có);
  - không gọi `on_move` như một nước đặt quân; việc cập nhật UI và lưu phiên do `GameScreen`/`GameFlow` thực hiện qua `after_move()` sau khi hành vi thành công.
- `Board.to_state()` thêm `"end_reason"` và `"resigned_by"` (chỉ ghi giá trị hiện có; với ván đang chơi có thể là `None`/bỏ qua nhưng ghi rõ ràng `null` giúp đọc dễ). Không đổi tên/ý nghĩa các khóa cũ.
- `Board.load_state()` không tin mù quáng cặp metadata mới; xem mục 3.4.

**Vì sao vẫn dùng `status` cũ:** toàn bộ UI hiện tại, phản ứng bot (`after_move`), điều kiện kết thúc và save cũ đều đọc `STATUS_X_WINS`/`STATUS_O_WINS`/`STATUS_DRAW`. Giữ nguyên `status` giúp màn chơi, bot dialogue, Continue và save cũ không cần nhánh rẽ lớn. `end_reason`/`resigned_by` chỉ bổ sung ngữ cảnh cho hiển thị "Đầu hàng" và cho mô hình điểm.

### 3.3. Luồng xử lý đầu hàng và hủy suy luận

```text
Người dùng bấm "Resign" (chỉ khi nút khả dụng)
        │
        ▼
GameScreen.request_resign():
  - nếu board terminal → False
  - nếu COMPUTER và không phải lượt X / là lượt AI → False
  - xác định loser = board.current_player
  - mở Dialog xác nhận (tiếng Việt, unicode): "Đầu hàng?" / "Bạn có chắc muốn đầu hàng không?"
        │
        ├── Cancel / Esc → đóng dialog, không thay đổi gì
        │
        ▼ Xác nhận
GameFlow.confirm_resign() / GameScreen.resign()
  - kiểm tra lại tiền điều kiện (bàn vẫn chưa terminal, lượt chưa đổi)
  - hủy mọi suy luận đang chạy (cancel_inference, tăng history id)
  - xóa _failed_turn
  - Board.resign(loser) → cập nhật metadata terminal
  - after_move(board): nhãn "Đầu hàng", Undo bị khóa, phản ứng bot, ensure_tmp()
  - trả True
```

- **Hủy suy luận:** dù ở lượt X của COMPUTER thông thường không có suy luận hợp lệ đang chạy, vẫn gọi `cancel_inference()` để phòng tác vụ đến muộn/trạng thái lỗi. Trong SELF_PLAY, `cancel_inference()` là no-op an toàn. Sau khi hủy, một kết quả AI trả về muộn phải bị từ chối bởi kiểm tra `history_id`/`position`/`is_over` hiện có; vì bàn đã terminal, `_is_opponent_turn()` cũng sai nên không có nước AI nào được đặt.
- **Xác nhận:** luôn có bước xác nhận để tránh bấm nhầm, kể cả khi ván mới chưa có nước. Dialog hành động gồm `Đầu hàng` (callback xác nhận) và `Hủy` (đóng dialog). Esc đóng dialog như cơ chế modal hiện hành, tức là hủy thao tác.
- **Không tạo bước Undo sau xác nhận:** đầu hàng là quyết định cuối, đi qua `after_move()` nhưng bàn ngay lập tức terminal nên Undo bị khóa.
- **Điều hướng khi dialog mở:** `App.handle_key` hiện xử lý dialog trước khi xử lý phím game, nên Ctrl+Z/Ctrl+S không lọt xuống bàn khi hộp xác nhận đang mở. Giữ tính chất này; nếu phát hiện lỗ hổng, bổ sung test.
- **Không áp dụng cho Story:** `GameScreen` cổ điển mới có nút Resign; `StoryGameScreen` giữ nguyên hành vi tự động/kịch bản, không gọi API mới.

### 3.4. Tương thích lưu trữ và chuẩn hóa khi nạp save

Save cổ điển là JSON gồm `rows, cols, win_length, rule, moves, current_player, status, mode`; save mới thêm `end_reason`, `resigned_by`. Yêu cầu:

| Trường hợp dữ liệu nạp | Cách xử lý | Lý do |
|---|---|---|
| Save cũ, `status == playing`, không có trường mới | `end_reason = None`, `resigned_by = None`; dựng bàn như cũ. | Tương thích hoàn toàn. |
| Save cũ đã thắng, không có `end_reason` | Tin `status` và tính `win_cells` từ `last_move` theo luật như hiện tại; gán `end_reason = "line"`, `resigned_by = None`. | Save cũ không lưu lý do; tuyến thắng vẫn tái dựng được. |
| Save cũ đã hòa, không có `end_reason` | `status = draw`, `end_reason = "full"`, `win_cells = []`. | Tương thích. |
| Save mới `end_reason == "resign"` | Chấp nhận chỉ khi `resigned_by ∈ {X, O}`, `status` là bên kia thắng; suy ra `status` khớp hoặc bổ sung nhất quán; **không** tô `win_cells`, kể cả nếu tình cờ có chuỗi 5 (đầu hàng không phải thắng bằng chuỗi). | Tránh bịa tuyến thắng. |
| `end_reason == "resign"` nhưng `resigned_by` thiếu/không hợp lệ hoặc `status` không khớp bên kia | Không coi là đầu hàng hợp lệ. Chuẩn hóa an toàn: nếu `status` là thắng và có tuyến thắng tái dựng được từ `last_move` thì xử lý như `"line"`; nếu không, đưa về `status = playing` (hoặc trạng thái terminal an toàn không Undo được — chốt ở phần triển khai, ưu tiên `playing` chỉ khi dữ liệu thực sự không đủ tin cậy) và ghi log cảnh báo. | Không làm sập khi tệp hỏng; không mở khóa Undo cho dữ liệu terminal rác. |
| `status` lạ (không thuộc 4 giá trị) | Coi như save hỏng phần trạng thái: đưa về `playing` nếu dữ liệu nước đi hợp lệ, hoặc từ chối nạp theo cơ chế hiện hành; không cho phép đoán thắng/thua. | An toàn dữ liệu. |
| Save có thêm khóa lạ khác | Bỏ qua khi nạp, giữ nguyên khi không ghi đè (JSON hiện tại không cố định schema cứng). | Tương lai không vỡ. |
| Save đang chơi nhưng thực tế đã có chuỗi thắng (hiếm, dữ liệu cũ) | Giữ nguyên `status` đã lưu để không đổi hành vi ngoài phạm vi; riêng Undo vẫn khóa nếu `status` terminal. Không tự động "hồi sinh" ván. | Tránh bất ngờ phá vỡ save cũ. |

Ghi chú kỹ thuật: `Board.load_state()` hiện gọi `reset()` rồi dựng lại từ `moves`; nên đặt `end_reason`/`resigned_by` sau khi xác định `status`, và **không** dùng `_win_run` cho nhánh đầu hàng. Khi lưu lại một save terminal cũ đã chuẩn hóa, các trường mới sẽ được ghi bình thường.

### 3.5. Hiển thị và khả dụng đánh giá sau đầu hàng

- Sau khi đầu hàng thành công, ván là terminal bình thường: nút `Game Evaluation` khả dụng, Undo khóa, Rematch khả dụng, Save/Save As vẫn hoạt động như mọi ván kết thúc.
- Nhãn trạng thái trên `GameScreen` phải nói rõ nguyên nhân. Đề xuất:
  - SELF_PLAY, X đầu hàng: `"O thắng (X đầu hàng)"` hoặc `"X đầu hàng — O thắng"`;
  - SELF_PLAY, O đầu hàng: `"X thắng (O đầu hàng)"`;
  - COMPUTER, X đầu hàng: `"Bạn đã đầu hàng — AI thắng"` (đồng bộ giọng hiện tại `Your turn (X)`, `AI turn (O)` — có thể dùng tiếng Anh cho nhãn trạng thái game nếu muốn giữ nhất quán; nhãn tiếng Việt phải dùng unicode font);
  - Trạng thái thắng/hòa thường giữ nguyên chuỗi hiện có (`X wins!`, `O wins!`, `Draw`, `You win!`, `AI wins!`).
- Phản ứng bot trong COMPUTER: đầu hàng của X dẫn tới `STATUS_O_WINS`. `after_move()` hiện chọn `"bot_win"`/eval `+1.0` cho O thắng; giữ nguyên phản ứng đó (AI thắng) là hợp lý. Không thêm loại phản ứng mới ngoài phạm vi; nếu muốn câu thoại riêng cho đầu hàng, để sau như tùy chọn UI không ảnh hưởng dữ liệu.
- Đánh giá sau đầu hàng: màn đánh giá vẫn xem được timeline các nước đã đi; kết quả cuối phản ánh người đầu hàng thua. Mục D quy định điểm kết quả và điểm ván cho trường hợp này.

### 3.6. API dự kiến (mô tả hành vi, không phải mã triển khai)

| Tầng | Trách nhiệm | Kết quả |
|---|---|---|
| `Board.resign(loser)` | Kiểm tra tiền điều kiện miền, đặt terminal + metadata, không gọi callback nước đi. | `True` nếu thành công, `False` nếu bị từ chối. |
| `GameScreen.resign_allowed()` | Trả về khả năng đầu hàng theo chế độ/lượt/terminal. | Boolean; dùng để đồng bộ nút và chặn callback. |
| `GameScreen.request_resign()` | Kiểm tra, mở dialog xác nhận hoặc từ chối. | Mở dialog hoặc `False`. |
| `GameScreen.resign()` | Xác nhận cuối: hủy suy luận, gọi `Board.resign`, cập nhật UI/session. | `True`/`False`. |
| `GameFlow.confirm_resign()` | Điểm vào từ dialog, gọi lại `GameScreen.resign()`; đảm bảo chỉ tác động khi vẫn ở `GAME`. | `True`/`False`. |

Các API này chỉ dùng cho lối chơi cổ điển. `Board.status` là nguồn sự thật cho mọi kết luận thắng/thua; metadata mới chỉ bổ trợ.

---

## 4. C — Chế độ Đánh giá hậu ván (Game Evaluation)

### 4.1. Mục tiêu và lý do chọn màn riêng

Sau khi ván cổ điển kết thúc (thắng chuỗi, hòa bàn đầy, hoặc đầu hàng), người chơi có thể mở **Game Evaluation** để:

1. Xem lại toàn bộ ván như một trình phát read-only: từng thế cờ, nước thứ mấy, nước vừa đi, tuyến thắng (nếu có), dấu hiệu đầu hàng (nếu có).
2. Xem điểm thế cờ tại từng thời điểm (theo mô hình mục D) và bảng tổng kết ván.
3. Điều hướng linh hoạt: nút Trước/Sau, Đầu/Cuối, chọn mốc trên timeline, phím mũi tên, tùy chọn tự phát.

**So sánh phương án:**

| Phương án | Ưu | Nhược | Kết luận |
|---|---|---|---|
| Modal `Dialog` lớn | Tái dùng `App.dialog` | Dialog hiện là hộp nhỏ một cột, không phù hợp bàn 15×15 + timeline + nhiều nút; dễ phải nhồi widget đặc thù vào `Dialog`; phím mũi tên và vòng đời phức tạp. | Loại. |
| Mở lại ván trong `GameScreen` ở chế độ xem | Không thêm màn | Trộn trạng thái ván thật với phát lại, dễ vô tình sửa `Board`/session, trái nguyên tắc màn chuyên trách và enum trạng thái. | Loại. |
| **`ScreenState.EVALUATION` + một `EvaluationScreen` tạo sẵn** | Tách bạch UI read-only; vòng đời sạch; dùng đúng khuôn enum + màn tạo sẵn; trở về `GAME` nguyên trạng. | Thêm một giá trị enum, một màn, nhánh điều hướng nhỏ. | **Chọn.** |

- Chỉ tạo **một** `EvaluationScreen` trong `App.screens` tại `App.__init__`; các lần mở chỉ gọi một hàm nạp ảnh chụp (ví dụ `show_snapshot`) và đặt lại cờ bố cục.
- Không dùng boolean "đang xem đánh giá"; trạng thái là `App.state == ScreenState.EVALUATION`.
- Không có lớp con mới cho `Board`, `Dialog`, hay `Screen`; `EvaluationScreen` kế thừa trực tiếp `Screen`.

### 4.2. Điều kiện khả dụng

`Game Evaluation` chỉ khả dụng khi **đồng thời**:

1. `App.state == ScreenState.GAME` (không dùng trong Settings, Continue dialog, Story, hay khi đang ở Evaluation).
2. `GameScreen.board.is_over` đúng, tức ván đã kết thúc hợp lệ: `status ∈ {x_wins, o_wins, draw}`.
3. Chế độ hiện tại là chế độ cổ điển (`SELF_PLAY` hoặc `COMPUTER`) — đây là mặc định của `GameScreen`; không có cờ mode lạ.
4. Không có trạng thái lỗi chưa chuẩn hóa (bàn terminal đã được chuẩn hóa như mục 3.4).

Hệ quả:

| Bối cảnh | Nút Game Evaluation | Hành vi gọi hàm (phòng thủ) |
|---|---|---|
| Ván đang chơi | Vô hiệu | `flow.request_evaluation()` trả `False`, không làm gì. |
| Ván vừa thắng/hòa/đầu hàng | Khả dụng | Dựng ảnh chụp, mở màn đánh giá. |
| Ván terminal nạp từ save cũ | Khả dụng sau khi dữ liệu được chuẩn hóa | Xem lại từ `moves` đã lưu. |
| Lượt AI đang suy luận (chưa terminal) | Vô hiệu | Từ chối; không hủy suy luận vì không phải yêu cầu hợp lệ. |
| Ván terminal vừa quay lại từ Evaluation | Khả dụng | Có thể mở lại, dựng ảnh chụp mới (hoặc dùng lại snapshot bất biến đang có). |
| Đang có `App.dialog` mở | Không nhận sự kiện | `App` ưu tiên dialog; nút không được click. |
| Story Game / Story Scene | Không tồn tại nút này | Story không gọi `flow.request_evaluation()`. |

Nút được đồng bộ trong `GameScreen.after_move()` bằng `set_enabled(terminal)` sau mỗi thay đổi bàn và khi nạp ván terminal/khởi động ván mới/rematch. Vì `after_move()` hiện được gọi trong `new_game()`, `continue_game()`, `undo()`, `rematch()` và sau mỗi nước đi, đây là một điểm đồng bộ duy nhất.

### 4.3. Ảnh chụp đánh giá bất biến (EvaluationSnapshot)

Khi người dùng mở đánh giá, `GameFlow` yêu cầu dựng một ảnh chụp **độc lập hoàn toàn** với `Board` và `GameSession` đang sống. Ảnh chụp là dữ liệu chỉ đọc, không chứa tham chiếu tới `Board`, `session`, `App` hay widget.

| Trường ảnh chụp | Nội dung | Ghi chú |
|---|---|---|
| `snapshot_id` / `epoch` | Số tăng dần mỗi lần dựng | Chống áp kết quả cũ sau khi đã đóng/mở ván khác. |
| `rule_key`, `rule_label` | `normal`/`vietnam` + nhãn hiển thị | Cần cho phát lại đúng luật (Vietnam chặn hai đầu). |
| `mode` | `SELF_PLAY`/`COMPUTER` | Quyết định nhãn người chơi (X/O hoặc Bạn/AI). |
| `rows`, `cols`, `win_length` | Kích thước và độ dài thắng tại thời điểm ván | Chụp giá trị, không đọc lại `settings` khi render. |
| `moves` | Bản sao sâu dạng tuple `(row, col, player)` của mọi nước | Không thể sửa từ UI. |
| `status` | Trạng thái terminal | Từ `Board` tại thời điểm chụp. |
| `end_reason` | `"line"`, `"full"`, `"resign"` | Display biết vì sao kết thúc. |
| `resigned_by` | `None`/`PLAYER_X`/`PLAYER_O` | Hiển thị người đầu hàng. |
| `win_cells` | Bản sao tuple các ô thắng hợp lệ | Rỗng với hòa và đầu hàng. |
| `final_result` | Kết quả chuẩn theo X: `+100/-100/0` | Xem mục D. |
| `frames` | Danh sách thế cờ phát lại dựng từ `moves` | Xem 4.4. |

- `GameFlow` là nơi duy nhất tạo snapshot cho UI; nó lấy dữ liệu qua API đọc của `GameScreen`/`Board` (không nhận tham chiếu sống). Nếu muốn siết chặt, `Board.to_state()` đã tạo bản sao dictionary/list; dùng nó rồi bổ sung metadata là đủ.
- `GameFlow` giữ snapshot hiện tại (hoặc ít nhất snapshot cuối) trong suốt thời gian ở `EVALUATION`; mỗi lần mở lại từ `GAME` tạo `epoch` mới. Khi rời hẳn ván (về Start/Home/Continue ván khác/Rematch), snapshot cũ bị bỏ và mọi tác vụ đánh giá bị hủy. Không có snapshot nào được ghi xuống `saveStore`/session.
- Snapshot không cần lưu lịch sử nhiều ván; chỉ ván hiện tại.

### 4.4. Phát lại read-only và các khung thế cờ

Dịch vụ đánh giá (hoặc module phát lại trong `gameEvaluation.py`) dựng danh sách khung `EvaluationFrame` từ `moves`:

| Trường khung | Ý nghĩa |
|---|---|
| `index` | Chỉ số khung: `0` = bàn trống trước nước 1; `i ≥ 1` = sau nước thứ `i`. |
| `move_number` | Số nước đã đi tính đến khung (`0..N`). |
| `grid` | Bản sao lưới tại thời điểm đó (chỉ đọc). |
| `current_player` / `side_to_move` | Người sẽ đi tiếp theo luật tại tiền tố đó (không bắt buộc với terminal frame). |
| `last_move` | Ô và quân của nước vừa đi (`None` ở khung 0). |
| `win_cells` | Tuyến thắng **nếu khung đó là khung kết thúc bằng chuỗi**; rỗng với khung trung gian. |
| `terminal` | Bool: khung cuối ván theo luật (thắng/hòa). Không đặt cho khung trung gian. |
| `end_reason`, `resigned_by` | Chỉ khung kết thúc mới mang thông tin cuối; với đầu hàng xem khung kết quả bên dưới. |
| `position_score` | Điểm thế cờ chuẩn theo X `P_i ∈ [-100, 100]` sau khi tính; `None` khi còn đang tính. |
| `fallback_used` | Cờ cho biết khung dùng heuristic dự phòng. |

- **Khung 0** dùng để xem bàn ban đầu trước nước 1. Nếu người chơi đầu hàng khi chưa đi nước nào, chỉ có khung 0 + trạng thái kết thúc, không có khung nước đi riêng.
- **Khung kết thúc bằng chuỗi/hòa:** là khung sau nước cuối `N`, có `terminal=True`; nếu chuỗi thắng theo luật, `win_cells` là các ô tạo chuỗi; nếu hòa, rỗng và `end_reason="full"`.
- **Đầu hàng:** không phải một nước đi, nên không sinh thêm nước. Sau `N` nước, phát lại vẫn có các khung `0..N` như lúc ván còn chơi; thêm một **khung kết quả** (hoặc trạng thái cuối gắn với bước `N + "kết thúc"`) mang `resigned_by`, `status` thua cho người đầu hàng, không có `win_cells`, và `result_frame=True`. Trên timeline, khung kết quả đứng sau bước cuối; nếu `N = 0` nó nằm ngay sau bàn trống.
- Dựng khung nên tái dùng luật bằng cách tạo **bản sao `Board` riêng** không callback (composition, không kế thừa) hoặc hàm thuần tương đương; tuyệt đối không gọi `place()`/`resign()` lên bàn của `GameScreen`. Bản sao chỉ sống trong tác vụ dựng snapshot/frame, bị vứt sau khi dựng xong dữ liệu bất biến.
- Điểm của khung kết quả do đầu hàng là điểm kết quả chuẩn (mục D.4); nó **không** được dùng làm điểm sau nước cuối để tính chất lượng nước đi.
- Với ván kết thúc bằng chuỗi/hòa, điểm khung cuối `P_N` bị ép theo kết quả (`+100/-100/0`) để không phụ thuộc bộ ước lượng; điểm này tham gia tính chất lượng nước cuối (một nước thắng được ghi nhận tích cực).

**Các thao tác xem lại được phép:**

| Thao tác | Chuột | Bàn phím (khi không có dialog) | Ghi chú |
|---|---|---|---|
| Về đầu ván | Nút `Đầu` (hoặc biểu tượng, nhãn rõ) | `Home` | Tới khung 0. |
| Lùi 1 bước | Nút `Trước` | `←` | Không vượt dưới 0; ở đầu bị vô hiệu. |
| Tới 1 bước | Nút `Sau` | `→` | Không vượt quá khung cuối cùng (kể cả khung kết quả đầu hàng); ở cuối bị vô hiệu. |
| Tới cuối ván | Nút `Cuối` | `End` | Tới khung kết quả cuối. |
| Chọn mốc | Click lên thanh timeline hoặc nút mốc | Có thể bỏ qua v1; ưu tiên chuột | Chỉ chọn khung đã có; không kéo thay đổi dữ liệu. |
| Tự động phát | Nút `Tự phát` bật/tắt (nhãn đổi `Tạm dừng` khi đang chạy) | `Space` (nếu không xung đột) | Tùy chọn; dừng khi tới cuối hoặc người dùng can thiệp. |
| Quay lại ván | Nút `Quay lại ván` | `Esc` | Đóng đánh giá, về `GAME` nguyên trạng. |

Mọi thao tác chỉ thay đổi **con trỏ khung** và trạng thái hiển thị nội bộ của `EvaluationScreen`; không có thao tác nào gọi `Board.place`, `Board.undo`, `Board.resign`, `session.save`, `store` hay `flow.new_game`.

### 4.5. Ranh giới an toàn và luồng điều hướng

```text
GAME (ván đang chơi)
  │  board terminal (line/full/resign), nút Game Evaluation khả dụng
  ▼  click / callback
GameFlow.request_evaluation()
  │  kiểm tra state GAME + board.is_over + không có dialog
  │  dựng snapshot bất biến (epoch mới) + dựng frames + khởi tác vụ tính điểm
  ▼
ScreenState.EVALUATION  (EvaluationScreen, tạo sẵn, show_snapshot())
  │  chỉ tương tác xem lại; không có Save/Rematch/Undo/Home của GameScreen
  │
  ├─ Esc / "Quay lại ván" / callback đóng
  │     → hủy/ngừng nhận kết quả nếu còn chạy (hoặc giữ snapshot bất biến)
  │     → ScreenState.GAME, bàn cờ gốc và session y nguyên
  │
  └─ F11 → đổi fullscreen như toàn ứng dụng (không đổi ván)
  └─ đóng cửa sổ → đi qua leave guard hiện hành (hỏi lưu như khi ở GAME)
```

| Tình huống rời/ở lại | Luật an toàn |
|---|---|
| Rời `EVALUATION` về `GAME` | Không thay đổi `Board`, `moves`, `status`, metadata, `session`, `dirty`. Nút Undo vẫn khóa; Game Evaluation vẫn khả dụng. |
| Ctrl+Z / Ctrl+S khi ở `EVALUATION` | Không có hiệu lực: `App.handle_key` chỉ gọi `flow.save()`/`flow.undo()` ở điều kiện `GAME` (lưu ý `in_game()` hiện trả true cho cả Settings nguồn GAME; cần giữ điều kiện chính xác để không mở Save ngoài ý muốn trong Evaluation). Không chuyển phím này cho màn đánh giá. |
| Rematch / ván mới | Không có nút Rematch trong `EvaluationScreen`; muốn chơi tiếp phải quay lại `GAME`. Khi đó Rematch/new game hoạt động như cũ; snapshot cũ bị hủy, epoch tăng. |
| Home / Settings / Start | Không đi trực tiếp từ `EVALUATION`; phải quay lại `GAME` rồi dùng Home/Settings như cũ để leave guard hỏi lưu. Điều này tránh mất ván chưa đặt tên hoặc bỏ qua xác nhận. |
| Save / Save As sau khi xem | Thực hiện ở `GAME` như bình thường; save terminal có `status` + metadata; khi mở lại từ Continue, đánh giá vẫn hoạt động. Không có nút Save trong `EVALUATION`. |
| Nạp save terminal từ Continue | `flow.continue_game()` nạp bàn → `after_move()` bật Game Evaluation; mở đánh giá dựng snapshot từ `moves` đã lưu. Save không chứa điểm; điểm được tính lại khi mở. |
| Nạp save đang chơi | Nút Game Evaluation vô hiệu cho tới khi terminal. |
| Đóng cửa sổ khi đang `EVALUATION` | `App` hiện xử lý `QUIT`: nếu `in_game()` thì `flow.request_quit()`, ngược lại thoát ngay. Cần cho `EVALUATION` đi qua `flow.request_quit()` để giữ leave guard Yes/No/Cancel; `_guard_leave` không phụ thuộc state màn hình, nên hoạt động với session hiện tại. Nếu người dùng chọn ở lại, vẫn ở `EVALUATION`. |
| `App.step()` với `EVALUATION` | `App` chỉ gọi `advance_inference()` khi `state == GAME` và không dialog; do đó không có suy luận AI nào chạy trong lúc xem đánh giá. `update()` của `EvaluationScreen` chỉ cập nhật hoạt ảnh/tiến độ điểm và tự phát, không gọi AI ván chơi. |
| Quay lại rồi Rematch / ván mới | Màn đánh giá dùng lại cùng object; lần mở sau gọi `show_snapshot()` với snapshot mới, đặt lại chỉ số khung 0 hoặc khung cuối tùy thiết kế (đề xuất mở ở khung cuối để thấy kết quả trước), reset trạng thái autoplay và cờ bố cục. |
| Story Mode | Không có nút Resign/Game Evaluation mới; không chuyển sang `EVALUATION`. `StoryGameScreen` có luồng `STORY_GAME` riêng và không dùng `flow.session`, `SaveStore`, hay snapshot đánh giá. Thay đổi `Board.undo()` phải được kiểm chứng không phá StoryBattle (xem G). |
| Gọi `flow.request_evaluation()` khi không hợp lệ | Trả `False`, không mở dialog, không đổi state, không tạo snapshot, không bật tác vụ nền. |

- Khi ở `EVALUATION`, `App.navigate(ScreenState.EVALUATION)` cần một nhánh chuẩn bị giống `SETTINGS`/`BOTS`/`STORY`: lấy snapshot đang chờ từ `GameFlow` và gọi `EvaluationScreen.show_snapshot(...)`; nhánh này **không** gọi lại khi đã ở `EVALUATION`. `App.navigate(GAME)` từ Evaluation chỉ đổi trạng thái; không cần gọi `new_game`/`after_move` để tránh tạo tác dụng phụ hay tính lại phản ứng bot.
- Trạng thái `LEVEL`/gameplay của `GameScreen` giữ nguyên trong lúc ẩn: nhãn trạng thái, bot panel, hiệu ứng vẫn như trước khi mở đánh giá; khi quay lại, frame được vẽ lại bình thường.
- Tùy chọn mở ở khung nào: đề xuất mở ở **khung cuối** để người chơi thấy ngay diễn biến kết thúc và điểm tổng; họ có thể bấm Đầu để xem lại từ đầu.

### 4.6. Chủ sở hữu dữ liệu và màn hình

| Thành phần | Vai trò | Không được làm |
|---|---|---|
| `gameEvaluation.py` | Mô hình điểm, bộ ước lượng + fallback, dựng frame/snapshot, dịch vụ tính điểm nền và cache. Thuần logic, không import `pygame`, không đọc tệp save. | Không giữ tham chiếu `Board` sống, không ghi vào session/save, không quyết định điều hướng. |
| `GameFlow` | Chính sách: quyết định khi nào được mở đánh giá, chụp snapshot, giữ snapshot hiện tại, hủy tác vụ khi rời, điều hướng `GAME ↔ EVALUATION`. | Không tự vẽ, không tự tính công thức điểm rải rác. |
| `EvaluationScreen` | Hiển thị snapshot, điều khiển phát lại, gọi callback quay lại qua `flow`; hiển thị trạng thái đang tính/fallback/lỗi; layout 1280×720. | Không đọc/ghi `session`, `SaveStore`, không gọi `Board` thật, không tự đổi `App.state` trực tiếp. |
| `GameScreen` | Thêm nút Resign/Game Evaluation, bật/tắt theo luật, gọi `flow` yêu cầu đầu hàng/đánh giá; cung cấp dữ liệu đọc cho snapshot qua flow. | Không dựng timeline/điểm, không mở màn đánh giá trực tiếp. |
| `App` | Tạo sẵn `EvaluationScreen`, đăng ký state, nhánh chuẩn bị khi vào và phím Esc/QUIT phù hợp, đảm bảo không gọi AI ngoài `GAME`. | Không chứa công thức điểm hay logic phát lại. |

### 4.7. Giới hạn v1 và phần để dành cho Story

- **Trong v1:** tất cả ván cổ điển đã kết thúc, ở cả `normal`/`vietnam`, `SELF_PLAY`/`COMPUTER`, ván mới hoặc nạp từ save terminal, kể cả kết thúc bằng đầu hàng.
- **Chưa làm trong v1:** đánh giá trong lúc chơi (live evaluation), gợi ý nước đi, xếp hạng lịch sử nhiều ván, lưu điểm, biểu đồ nâng cao; đánh giá Story Battle/Story Scene (HP, item, kịch bản, checkpoint, kết thúc phân nhánh rất khác mô hình ván cờ thuần).
- **Điểm nối tương lai cho Story:** Giai đoạn 4 có thể định nghĩa `StoryEvaluationAdapter` riêng dựng snapshot từ `StoryBattle`/log kịch bản; không tái dùng trực tiếp giả định "thắng bằng 5 quân" của `GameEvaluation`. Tuyệt đối không đổi hợp đồng `EvaluationSnapshot` theo cách làm hỏng ván cổ điển; nếu cần mở rộng, thêm trường tùy chọn có mặc định.

---

## 5. D — Mô hình điểm đánh giá

### 5.1. Đơn vị, quy ước dấu và bất biến tổng bằng 0

- Mọi điểm hiển thị cho người chơi là **số nguyên trong `[-100, +100]`**. Không hiển thị số thực làm điểm cuối; số thực chỉ là trung gian tính toán.
- **Điểm chuẩn `P` luôn cố định theo góc nhìn X**, bất kể đang là lượt ai hay chế độ chơi nào: `P > 0` có lợi cho X, `P < 0` có lợi cho O, `P = 0` cân bằng.
- Từ một điểm chuẩn `P`, điểm hiển thị cho hai người chơi:

| Người chơi | Công thức | Ví dụ `P = 42` | Ví dụ `P = -37` |
|---|---|---|---|
| X | `E_X = P` | `+42` | `-37` |
| O | `E_O = -P` | `-42` | `+37` |
| Tổng | `E_X + E_O = 0` | `0` | `0` |

- **Đổi góc nhìn = đổi dấu:** với một hàm hiển thị nhận `perspective` (X hoặc O) và điểm chuẩn, `score(X, P) = P`, `score(O, P) = -P`. Không bao giờ tính riêng hai giá trị rồi làm tròn độc lập; luôn tính/làm tròn **một** giá trị chuẩn rồi lấy đối số cho bên còn lại. Nhờ vậy không thể xảy ra `(+1, 0)` hay `(-0, +0)`.
- Khi quy đổi một ước lượng thô `v ∈ [-1, 1]` về thang điểm: `P = round_half_away(100 × v)` (sau khi kẹp `v` vào `[-1, 1]`). Hàm làm tròn quy ước: với `x ≥ 0`, `floor(x + 0,5)`; với `x < 0`, `-floor(-x + 0,5)`. Như vậy `+2,5 → +3` và `-2,5 → -3`, không phụ thuộc chế độ banker's rounding của ngôn ngữ. `-0` chuẩn hóa thành `0`.
- Các con số nguyên đều nằm trong `[-100, 100]`; phép chia trung bình được giữ dưới dạng phân số hữu tỉ cho tới bước làm tròn cuối cùng.

### 5.2. Hợp đồng bộ ước lượng thế cờ `evaluate_position`

`gameEvaluation.py` định nghĩa một cổng (protocol) `PositionEvaluator` để tách khỏi mô hình AI. Một bộ ước lượng nhận **trạng thái thế cờ bất biến** và trả về **một số thực theo góc nhìn cố định X**.

**Đầu vào (PositionState) — bản sao chỉ đọc:**

| Trường | Ý nghĩa |
|---|---|
| `rows`, `cols`, `win_length` | Kích thước bàn và độ dài thắng của ván (lấy từ snapshot, không đọc `settings` động). |
| `rule_key` | `"normal"` hoặc `"vietnam"` — bắt buộc để ước lượng đúng luật chặn hai đầu. |
| `grid` | Bản sao bất biến của lưới tại thế cờ (ô trống/X/O). |
| `current_player` | Người sẽ đi tiếp (X hoặc O); có thể dùng làm đặc trưng tempo. |
| `last_move`, `move_number` | Nước gần nhất và số thứ tự; hỗ trợ đặc trưng nhưng không bắt buộc. |
| `side_to_move_invariant` | Không có trường này — giá trị trả về **không** phụ thuộc quy ước "lợi cho người đang đi". |

**Đầu ra:** `v: float` trong `[-1, 1]`, **góc nhìn X cố định** (`+1` X thắng chắc, `-1` O thắng chắc). Hợp đồng:

1. Hàm không được sửa `PositionState`, không ghi tệp, không đổi trạng thái ván, không gọi UI/`pygame`, không phụ thuộc thời gian/ngẫu nhiên không kiểm soát.
2. Hàm phải chạy được khi được gọi tuần tự từ luồng nền của `EvaluationService` (nếu backend không thread-safe, dịch vụ chỉ dùng một worker).
3. Nếu bộ ước lượng nội bộ dùng quy ước "góc nhìn người đang đi" (như nhiều policy/value network), **adapter** phải đổi dấu theo `current_player` trước khi trả ra: khi `current_player == O`, lấy âm của giá trị người-đang-đi; khi `X`, giữ nguyên. Việc chuẩn hóa dấu chỉ xảy ra trong adapter; phần lõi điểm số không đoán quy ước.
4. Bộ ước lượng ngoài (nếu có, ví dụ từ kế hoạch nâng cấp AI) được tiêm vào qua cùng cổng này. `gameEvaluation.py` không phụ thuộc cứng vào tên tệp/checkpoint cụ thể; nếu không có hoặc lỗi, dùng heuristic dự phòng.
5. Giá trị trả về không hợp lệ được xử lý theo bảng dưới; lỗi một khung không làm hỏng cả timeline.

| Kết quả gọi bộ ước lượng | Cách xử lý | Cờ `fallback_used` |
|---|---|---|
| Số thực hữu hạn trong `[-1, 1]` | Kẹp biên (nếu cần) rồi nhân 100 + làm tròn half-away. | `False` |
| Số thực hữu hạn ngoài `[-1, 1]` | Kẹp vào `[-1, 1]` rồi quy đổi; ghi log một lần cho mỗi tác vụ. | `True` (có kẹp) |
| `NaN`, `±inf`, `None`, sai kiểu | Chuyển sang heuristic dự phòng cho riêng khung đó. | `True` |
| Ngoại lệ khi gọi | Bắt ở biên dịch vụ, ghi log, dùng heuristic dự phòng cho khung đó; các khung sau vẫn tiếp tục. | `True` |
| Không có bộ ước lượng | Dùng heuristic dự phòng cho mọi khung không terminal. | `True` |

**Heuristic dự phòng (bắt buộc có, thuần Python, xác định):**

- Chấm đặc trưng từ lưới hiện tại theo cả hai phía X/O, không dùng ngẫu nhiên:
  - chênh lệch số quân và mức độ tập trung gần trung tâm;
  - tiềm năng tạo chuỗi theo 4 hướng, có xét hai đầu mở/đóng và **hợp đồng luật** `rule.accepts`: với `vietnam`, một đầu bị chặn không còn là đe dọa thắng ngay, hai đầu bị chặn (kể cả biên bàn) bị loại;
  - ưu tiên nước sắp hoàn thành hơn tiềm năng xa; giá trị bị kẹp trong `(-1, 1)` (ví dụ `±0,99`) cho thế chưa terminal để dành `±1` cho kết quả.
- Các trọng số và hệ số kẹp nằm trong `settings.py` (nhóm `EVAL_FALLBACK_*`), được chuẩn hóa để tổng giá trị luôn nằm trong `[-1, 1]`; mọi phép tính dùng thứ tự cố định, không dùng `set`/dict không đảm bảo thứ tự hay thời gian.
- Với thế cờ **đã terminal bằng chuỗi hoặc hòa**, không gọi bộ ước lượng: điểm khung cuối được ép trực tiếp theo kết quả (`+100/-100/0`). Với khung kết quả do **đầu hàng**, điểm kết quả luôn được ép theo người thắng/thua; điểm của nước đi cuối trước khi đầu hàng vẫn là điểm thế cờ thường (không bị ép bởi quyết định đầu hàng).

### 5.3. Điểm thế cờ theo từng khung (timeline)

Với mỗi khung `i` trong `0..N` (mục 4.4):

```text
Nếu khung i là khung kết thúc bằng chuỗi thắng hoặc hòa:
    P_i = R(x_wins) = +100   hoặc   P_i = R(o_wins) = -100   hoặc   P_i = R(draw) = 0
Ngược lại:
    v_i = evaluator(PositionState(khung i))    # hoặc heuristic fallback
    v_i = clamp(v_i, -1, +1)
    P_i = round_half_away(100 * v_i)           # số nguyên trong [-100, +100]
```

- Điểm hiển thị của từng khung cũng theo quy tắc đối kháng: `E_X(i) = P_i`, `E_O(i) = -P_i`.
- Khung kết quả do đầu hàng (không phải nước đi) có `P_result = R` (mục 5.4) và được hiển thị như mốc kết thúc; nó không nằm trong dãy nước đi dùng tính chất lượng.
- Trạng thái "đang tính" (`None`) không được thay bằng 0 khi tính ván; ván chỉ chốt điểm khi mọi khung cần thiết đã có giá trị (hoặc fallback). Nếu ván đang tính dở và người dùng đóng màn đánh giá, không có gì được ghi vào ván.

### 5.4. Điểm kết quả ván `R` (theo góc nhìn X)

| Kết thúc ván | Người thắng | `R` | Ghi chú |
|---|---|---|---|
| X tạo chuỗi thắng hợp lệ | X | `+100` | Theo luật `normal`/`vietnam`. |
| O tạo chuỗi thắng hợp lệ | O | `-100` | Như trên. |
| Bàn đầy hòa | Không | `0` | `end_reason = "full"`. |
| O đầu hàng (chỉ SELF_PLAY) | X | `+100` | `resigned_by = O`. |
| X đầu hàng (SELF_PLAY hoặc COMPUTER) | O | `-100` | `resigned_by = X`. |

`R` luôn là số nguyên thuộc `{+100, 0, -100}` và là kết quả thuần, chưa trộn chất lượng nước đi. `E_result(X) = R`, `E_result(O) = -R`.

### 5.5. Thành phần chất lượng nước đi `Q`

Ý tưởng: mỗi nước đi được chấm bằng **mức thay đổi điểm thế cờ dưới góc nhìn người vừa đi**; sau đó lấy trung bình riêng cho X và O (để ván dài không bị thổi phồng), rồi so sánh hai trung bình theo góc nhìn X để giữ đối xứng.

Ký hiệu: `P_k` là điểm chuẩn của khung sau nước `k`, `P_0` là điểm khung ban đầu; `m(k) ∈ {X, O}` là người đi nước `k`. Với người đi `m`:

```text
V_X(k) = P_k                  V_O(k) = -P_k
q_k    = ( V_m(k) - V_m(k-1) ) / 2
```

- Vì `P` nằm trong `[-100, +100]`, hiệu `V_m(k) - V_m(k-1)` nằm trong `[-200, +200]`, nên `q_k ∈ [-100, +100]`. `q_k > 0`: nước đi làm lợi cho người vừa đi so với trước đó; `q_k < 0`: nước đi làm hại thế cờ của họ.
- Với nước X: `q_k = (P_k - P_{k-1}) / 2`. Với nước O: `q_k = (P_{k-1} - P_k) / 2`.
- Trung bình theo từng người, **không cộng dồn thô**:

```text
A_X = (1 / |M_X|) * Σ_{k∈M_X} q_k      nếu X có ít nhất 1 nước; ngược lại A_X = 0
A_O = (1 / |M_O|) * Σ_{k∈M_O} q_k      nếu O có ít nhất 1 nước; ngược lại A_O = 0
A_O_perspective_X = -A_O               # vì A_O đo từ góc nhìn O
Q = (A_X - A_O) / 2 = (A_X + A_O_perspective_X) / 2
```

- `Q` nằm trong `[-100, +100]`: `A_X` và `-A_O` mỗi số nằm trong `[-100, +100]`, trung bình cộng của chúng cũng vậy. `Q > 0` nghĩa là X chơi chất lượng tốt hơn O theo thang này; `Q < 0` ngược lại.
- Nếu ván chưa có nước nào (đầu hàng ngay), `A_X = A_O = 0`, `Q = 0`.
- Nếu một bên có ít nước hơn (X có thể đi nhiều hơn 1 nước khi thắng), dùng trung bình để không thiên vị bên đi nhiều. Không dùng tổng để tránh ván dài luôn thắng thế về chất lượng.
- Các khung dùng để tính `q_k`:
  - Ván kết thúc bằng chuỗi/hòa: `P_N` là điểm terminal bị ép (`±100` hoặc `0`), nên nước cuối phản ánh đúng bước ngoặt kết thúc; nếu nước cuối là nước thắng, `q_N` thường rất dương cho người thắng và âm cho người thua.
  - Ván kết thúc bằng đầu hàng: các nước `1..N` dùng điểm thế cờ thường tại từng thời điểm (kể cả `P_N` trước khi đầu hàng); **khung kết quả đầu hàng không tạo thêm `q`** và không bị tính như một nước đi. Quyết định đầu hàng chỉ tác động `R`.
- Các phép chia được giữ chính xác (phân số) cho tới bước làm tròn cuối cùng của điểm ván; không làm tròn `q_k`, `A_X`, `A_O`, `Q` trước khi tính `S_raw`.

### 5.6. Điểm ván cuối cùng `S` và quy tắc làm tròn

Tham số trong `settings.py` (giá trị đề xuất ban đầu):

| Hằng số | Ý nghĩa | Mặc định |
|---|---|---|
| `GAME_EVAL_RESULT_WEIGHT` | Trọng số `w_R` của kết quả | `0.65` |
| `GAME_EVAL_QUALITY_WEIGHT` | Trọng số `w_Q` của chất lượng nước đi | `0.35` |

Ràng buộc cấu hình: `w_R ≥ 0`, `w_Q ≥ 0`, `w_R + w_Q = 1`, và **`w_R > w_Q`** (để bảo đảm bên thắng ván quyết định luôn có điểm ván dương và bên thua luôn âm). Nếu giá trị trong `settings` vi phạm, dịch vụ ghi log và dùng cặp mặc định `(0,65; 0,35)` thay vì văng lỗi.

Công thức:

```text
S_raw = w_R * R + w_Q * Q               # số hữu tỉ; R ∈ {-100, 0, +100}, Q ∈ [-100, +100]
S     = round_half_away(S_raw)          # làm tròn MỘT lần, kẹp [-100, +100] nếu cần
Điểm ván X = S
Điểm ván O = -S
```

- Do `R, Q ∈ [-100, 100]` và `w_R + w_Q = 1` (hai trọng số không âm), `S_raw ∈ [-100, 100]`; làm tròn không thể vượt biên, clamp chỉ là phòng thủ.
- Chỉ có **một** phép làm tròn cho kết quả cuối. Điểm người chơi thứ hai luôn là số đối của điểm thứ nhất; không bao giờ làm tròn riêng từng bên.
- **Thắng bằng chuỗi:** `R = ±100`; nếu `w_R > w_Q`, bên thắng có `S_raw ≥ 100·w_R - 100·w_Q > 0`, nên `S ≥ 1` (sau làm tròn half-away; thực tế với 0,65/0,35 thì `S ≥ 30`); bên thua có `S ≤ -1`. Kết quả ván không bao giờ mâu thuẫn dấu với người thắng.
- **Đầu hàng:** dùng cùng công thức với `R = ±100`; người đầu hàng là bên thua nên `R` bất lợi cho họ. Ngay cả khi họ đang có `Q = +100` (chơi tốt hơn trước lúc đầu hàng), với `w_R > w_Q` điểm cuối vẫn âm; đầu hàng không bao giờ được "thưởng" thành điểm dương. Chất lượng các nước trước đó vẫn được phản ánh (có thể làm giảm mức thua).
- **Hòa bàn đầy:** `R = 0`, nên `S_raw = w_Q · Q`; điểm ván hòa **không bị ép bằng 0** mà phản ánh bên chơi chất lượng tốt hơn trong thế hòa, nằm trong `[-100·w_Q, +100·w_Q]` (mặc định `[-35, +35]`). Kết quả hòa thuần vẫn là `0/0`; điểm cuối `S` có thể lệch nhẹ nếu `Q` đủ lớn để làm tròn khác 0. Nếu `Q` rất nhỏ, `S` làm tròn thành `0` và hai bên nhận `0/0`. Đây là quy tắc có chủ đích: kết quả hòa không có người thắng, nhưng đánh giá ván đấu vẫn ghi nhận chênh lệch chất lượng nước đi.
- Không áp dụng luật hòa khác (lặp thế, 50 nước...) vì game hiện chỉ có hòa bàn đầy; mô hình không tự thêm luật mới.

### 5.7. Ví dụ số cụ thể (mặc định `w_R = 0,65`, `w_Q = 0,35`)

**Ví dụ 1 — X thắng bằng chuỗi ở nước 7.** Điểm các khung: `P = [0, +20, +10, +45, +30, +70, +55, +100]` (khung 7 là terminal nên ép `+100`).

| Nước | Người đi | `P` trước → sau | Cách tính `q_k = (V_m sau − V_m trước)/2` | `q_k` |
|---|---|---|---|---|
| 1 | X | 0 → +20 | `(20 − 0)/2` | `+10` |
| 2 | O | +20 → +10 | `(−10 − (−20))/2 = (20 − 10)/2` | `+5` |
| 3 | X | +10 → +45 | `(45 − 10)/2` | `+17,5` |
| 4 | O | +45 → +30 | `(−30 − (−45))/2` | `+7,5` |
| 5 | X | +30 → +70 | `(70 − 30)/2` | `+20` |
| 6 | O | +70 → +55 | `(−55 − (−70))/2` | `+7,5` |
| 7 | X | +55 → +100 | `(100 − 55)/2` | `+22,5` |

- `A_X = (10 + 17,5 + 20 + 22,5) / 4 = 70 / 4 = 17,5`.
- `A_O = (5 + 7,5 + 7,5) / 3 = 20 / 3 ≈ 6,6667`.
- `Q = (17,5 − 6,6667) / 2 = 5,4167` (chính xác `65/12 ≈ 5,4167`).
- `R = +100`.
- `S_raw = 0,65 × 100 + 0,35 × 5,4167 = 65 + 1,8958 = 66,8958`.
- `S = round_half_away(66,8958) = +67`; `E_X = +67`, `E_O = −67`.
- Điểm từng khung hiển thị: X `[0, +20, +10, +45, +30, +70, +55, +100]`; O là dãy đối `[0, −20, −10, −45, −30, −70, −55, −100]`.

**Ví dụ 2 — O đầu hàng sau 2 nước, X không đầu hàng và đang được đánh giá.** Giả sử điểm thế cờ thường: `P_0 = 0`, `P_1 = +25`, `P_2 = +15` (nước 2 của O làm giảm lợi thế X xuống còn 15; đây là thế cờ trước khi O đầu hàng, không ép terminal).

- `q_1` (X) `= (25 − 0)/2 = +12,5`.
- `q_2` (O) `= (−15 − (−25))/2 = +5`.
- `A_X = 12,5`; `A_O = 5`; `Q = (12,5 − 5)/2 = +3,75`.
- O đầu hàng → X thắng → `R = +100` (đối với X).
- `S_raw = 0,65 × 100 + 0,35 × 3,75 = 65 + 1,3125 = 66,3125` → `S = +66`; `E_X = +66`, `E_O = −66`.
- Khung kết quả đầu hàng hiển thị `R = +100/-100` riêng; nó không bị tính như nước thứ 3.

**Ví dụ 3 — X đầu hàng ngay khi chưa đi nước nào.** `R = −100` (X thua), `Q = 0`, `S_raw = −65` → `S = −65`; `E_X = −65`, `E_O = +65`. Không có timeline nước đi, chỉ khung 0 và mốc đầu hàng.

**Ví dụ 4 — Hòa bàn đầy (minh họa quy tắc, không cần đủ 225 nước).** Với 5 nước giả định `P = [0, +20, +15, +30, +20, 0]` (khung 5 là hòa nên ép `0`):

- `q_1 (X) = +10`; `q_2 (O) = (−15 − (−20))/2 = +2,5`; `q_3 (X) = (30 − 15)/2 = +7,5`; `q_4 (O) = (−20 − (−30))/2 = +5`; `q_5 (X) = (0 − 30)/2 = −15`.
- `A_X = (10 + 7,5 − 15)/3 = 2,5/3 ≈ +0,8333`; `A_O = (2,5 + 5)/2 = +3,75`.
- `Q = (0,8333 − 3,75)/2 = −1,4583`; `R = 0`; `S_raw = 0,35 × (−1,4583) ≈ −0,5104` → `S = −1`; `E_X = −1`, `E_O = +1` (O được đánh giá nhích hơn dù ván hòa). Nếu `Q` chỉ khoảng `0,2`, `S_raw ≈ 0,07` → `S = 0`, hai bên `0/0`.

### 5.8. Bất biến bắt buộc và kiểm thử điểm số

| Mã | Bất biến | Cách kiểm chứng |
|---|---|---|
| **D1** | Mọi điểm hiển thị là số nguyên trong `[-100, +100]`. | Property test với mọi `v` biên và dãy `P` ngẫu nhiên có seed; kiểm tra kiểu số nguyên, biên. |
| **D2** | Với mọi `P`, `E_X + E_O = 0`; `E_O = -E_X` tuyệt đối. | Hàm hiển thị được test không gọi làm tròn hai lần; kiểm tra cả trường hợp `P=0`, `P=±1`, `P=±100`, `S=0`. |
| **D3** | Đổi góc nhìn chỉ đổi dấu: `score(X,P) = P = -score(O,P)`; nếu biểu diễn chuẩn bị đổi dấu `P → -P` thì điểm hiển thị của cùng người chơi đổi dấu. | Bảng truth table nhỏ + test tay. |
| **D4** | Làm tròn half-away đúng ở nửa: `+2,5 → +3`, `−2,5 → −3`, `0 → 0`, không có `-0`. | Unit test riêng hàm làm tròn; mọi giá trị hữu tỉ âm/dương. |
| **D5** | Khung kết thúc bằng chuỗi: `P_N = +100` khi X thắng, `-100` khi O thắng; khung hòa: `P_N = 0`, bất kể bộ ước lượng trả gì. | Bộ ước lượng giả trả giá trị mâu thuẫn; kiểm tra bị ghi đè. |
| **D6** | Với `w_R > w_Q ≥ 0` và `w_R + w_Q = 1`: ván X thắng có `S > 0`, ván O thắng có `S < 0`; đặc biệt mọi ván thắng/đầu hàng không bị đảo dấu. | Quét `R = ±100`, `Q ∈ {-100, 0, +100}` và mọi cặp trọng số hợp lệ. |
| **D7** | Ván hòa: `R = 0`, `S = round(w_Q·Q) ∈ [-100·w_Q, 100·w_Q]`; có thể `0` hoặc khác `0` đúng theo `Q`, không bao giờ bị ép khác công thức. | Test `Q` làm `S_raw` qua ngưỡng `±0,5`; kiểm tra mặc định biên `±35`. |
| **D8** | Đầu hàng: `R = ±100` theo người thắng; khung kết quả đầu hàng không tạo `q` mới; nước cuối dùng `P_N` thế cờ thường. Với `w_R > w_Q`, điểm người đầu hàng luôn `< 0` và người thắng `> 0`. | Kịch bản 0 nước, 1 nước, nhiều nước với X/O đầu hàng; kiểm tra `Q` cực đại vẫn không đảo dấu. |
| **D9** | Ván chưa có nước (đầu hàng ngay): `Q = 0`, `A_X = A_O = 0`. | Kịch bản 0 move. |
| **D10** | Không gọi bộ ước lượng cho khung terminal chuỗi/hòa; mọi khung thường gọi đúng một lần cho mỗi khóa cache trong một ván. | Spy evaluator đếm lời gọi. |
| **D11** | Fallback xác định: cùng thế cờ + cùng rule → cùng `P` ở mọi lần chạy; evaluator lỗi/NaN/None chỉ ảnh hưởng khung đó và đánh dấu `fallback_used`; không có ngoại lệ lọt ra UI. | Test evaluator bơm lỗi theo từng khung; chạy 2 lần so sánh kết quả. |
| **D12** | Không có tham chiếu chia sẻ giữa snapshot và bàn sống: sửa đổi thử trên bàn gốc sau khi chụp không làm đổi `moves`/`grid`/điểm phát lại. | Chụp snapshot, thay đổi đối tượng ván (ở test) rồi render/kiểm tra snapshot. |
| **D13** | Kết quả độc lập thứ tự hoàn tất tác vụ nền và tốc độ autoplay; snapshot đóng băng. | Test với evaluator trễ giả lập; so sánh trước/sau khi poll; autoplay bật/tắt cho cùng điểm. |
| **D14** | Với evaluator giả đối xứng hoàn toàn (đổi chỗ X/O và lật dấu), điểm phải đổi dấu tương ứng; riêng UI luôn đảm bảo tổng 0 kể cả evaluator không đối xứng. | Test evaluator giả + kiểm tra hiển thị. |

---

## 6. Thực thi bất đồng bộ, cache, hủy và hiệu năng

### 6.1. Mô hình chạy

- **Dựng khung nhanh trên luồng chính** (hoặc ngay trong bước yêu cầu mở): chỉ sao chép `moves`, dựng lưới từng khung bằng bàn sao cục bộ; tối đa 225 nước nên chi phí rất nhỏ. Khung terminal được gán điểm ép ngay. Khung kết quả đầu hàng được dựng ngay (không cần gọi bộ ước lượng).
- **Tính điểm khung thường ở luồng nền**: `EvaluationService` giữ một `ThreadPoolExecutor(max_workers=1)` (hoặc cơ chế hàng đợi tương đương) tách khỏi `GameScreen._worker` để không đụng suy luận AI. Tác vụ nhận `snapshot` bất biến + token/epoch; lần lượt gọi `PositionEvaluator` cho từng khung hoặc batch nếu backend hỗ trợ, rồi ghi kết quả vào kho kết quả có khóa (hoặc hàng đợi) mà UI đọc ở nhịp `update()`.
- **UI không bao giờ gọi bộ ước lượng trực tiếp**, không chờ future trong `render()`; khi kết quả chưa tới, các khung hiển thị trạng thái `…`/nhãn "Đang đánh giá" (không hiển thị 0 giả). Khi khung hiện tại đã có điểm thì vẽ ngay; bảng tổng kết hiển thị "Đang tính…" cho tới khi mọi khung cần thiết có kết quả.
- **Tiến độ** hiển thị dạng `Đã đánh giá k / N thế cờ`; bộ đếm cập nhật trên UI, không ảnh hưởng kết quả.
- **Không đặt hạn chót cứng để kill tác vụ** (Python thread không bị ép dừng giữa chừng). Nếu backend treo, UI vẫn phản hồi với trạng thái đang tính; người dùng có thể rời màn đánh giá, token bị hủy và kết quả muộn bị bỏ. Không dùng polling/sleep chặn main loop.

### 6.2. Token, hủy và vòng đời

| Sự kiện | Hành động với tác vụ đánh giá |
|---|---|
| Mở đánh giá (snapshot mới) | Hủy token cũ (nếu còn), tăng `snapshot_id`/epoch, khởi tác vụ mới hoặc lấy kết quả từ cache; không tái dùng kết quả của ván khác. |
| Rời `EVALUATION` về `GAME` | Đánh dấu token hiện tại bị hủy/bỏ; gọi hủy future nếu chưa chạy; kết quả trả về sau bị bỏ qua vì sai token. Có thể giữ cache đã hoàn tất của các thế cờ để lần mở lại nhanh. |
| Quay lại `GAME`, Rematch / ván mới / Continue ván khác / về Start | Snapshot cũ bị xóa; epoch tăng; mọi callback/kết quả cũ bị loại. |
| Thoát ứng dụng | Hủy token, đóng dịch vụ (shutdown worker có kiểm soát khi App kết thúc) để không treo tiến trình. |
| Đổi fullscreen / sự kiện UI | Không ảnh hưởng tác vụ; chỉ bố cục lại. |
| Gọi lặp yêu cầu mở khi đã ở `EVALUATION` | Không tạo snapshot/tác vụ thứ hai; bỏ qua hoặc trả `False`. |

- Mỗi kết quả nền phải mang `snapshot_id`; trước khi UI nhận, đối chiếu token với snapshot hiện hành. Một kết quả đến muộn từ lần mở trước (hoặc từ ván trước) phải bị loại tuyệt đối, kể cả khi trùng nội dung thế cờ.
- Hủy tác vụ đánh giá là best-effort: không chờ, không khóa main loop. Tác vụ đang chạy trong evaluator có thể hoàn tất nhưng kết quả bị vứt.

### 6.3. Cache

- Cache **trong bộ nhớ**, không ghi tệp, không đi vào save/session. Khóa là bất biến thế cờ: `(rule_key, rows, cols, win_length, current_player, grid_tuple)` (hoặc tương đương xác định; không dùng `id()` đối tượng, không bỏ sót `current_player` nếu evaluator dùng tempo).
- Giá trị cache là `v` hoặc `P` đã kẹp/làm tròn theo cùng quy tắc, cùng `fallback_used`/nguồn evaluator. Cache của evaluator/trọng số khác không được trộn: khóa hoặc namespace phải gắn với `evaluator_id`/phiên bản mô hình; nếu không xác định được, tắt cache để an toàn. **Không cache điểm ván cuối `S` khi tham số trọng số có thể đổi trong lúc chạy**; hoặc gắn cả phiên bản trọng số vào khóa. Đơn giản nhất: cache chỉ giá trị thế cờ `P`, còn `Q`/`S` tính lại từ đầu mỗi snapshot (rẻ).
- Giới hạn LRU (ví dụ `GAME_EVAL_CACHE_CAPACITY = 256` khóa, đủ cho một ván đầy đủ; cấu hình trong `settings.py`), thao tác có khóa để an toàn nếu nền/UI cùng truy cập.
- Cache không được làm thay đổi tính xác định hay dấu vết fallback: nếu một khung từng fallback, lưu kèm cờ để UI nhất quán; lỗi tạm thời của evaluator ở lần trước không nên bị coi là giá trị vĩnh viễn nếu chính sách là không cache fallback. Đề xuất: **không cache kết quả fallback do lỗi ngoại lệ/NaN** (chỉ cache fallback thuần heuristic? cũng có thể cache vì deterministic); tối thiểu không cache lỗi để lần mở sau còn thử lại evaluator thật. Ghi rõ chính sách trong test.

### 6.4. Hiệu năng

| Hạng mục | Mục tiêu / ràng buộc |
|---|---|
| Kích thước tối đa | 15×15, tối đa 225 nước → tối đa 226 khung thế cờ (0..225) + tối đa 1 mốc kết quả đầu hàng. |
| Main loop | Mọi thao tác người dùng và vẽ khung hình giữ phản hồi; không chờ evaluator; mục tiêu 60 FPS như hiện tại khi bộ ước lượng chậm. |
| Dựng khung | Tuyến tính theo số nước và kích thước bàn; không sao chép toàn bộ lịch sử vào session hay đĩa. |
| Heuristic dự phòng | Đủ nhanh để tính xong toàn bộ ván trong thời gian dưới một khung hình trên máy thông thường; đây là đường bảo đảm trải nghiệm khi thiếu mô hình. |
| Autoplay | Chỉ là bộ đếm thời gian UI (ví dụ `GAME_EVAL_AUTOPLAY_MS`), không phụ thuộc việc tính điểm nền; nếu khung chưa có điểm vẫn chuyển khung và hiện "Đang tính". |
| Bộ nhớ | Snapshot/timeline ≤ vài trăm KB; cache có giới hạn; giải phóng khi rời ván/App đóng. |

### 6.5. Tính xác định và khả năng tái lập

- Cùng `snapshot` + cùng bộ ước lượng + cùng trọng số → cùng chuỗi `P`, `Q`, `S` ở mọi lần mở, bất kể thời điểm hoàn tất tác vụ, autoplay, hay thứ tự người dùng bấm nút.
- Mọi vòng lặp đi theo thứ tự nước `0..N`; heuristic dùng phép cộng có thứ tự cố định; không dùng random/clock/thời gian chạy trong công thức. Nếu bộ ước lượng ngoài có yếu tố phi xác định, đó là vi phạm hợp đồng của backend; dịch vụ vẫn bảo đảm mỗi khung chỉ lấy một kết quả và công thức `Q/S` xác định trên kết quả đó.
- Kết quả không phụ thuộc việc mở ở khung cuối hay khung đầu, hay thứ tự người dùng xem timeline.
- Snapshot dùng `settings` tại thời điểm chụp (cỡ bàn, độ dài thắng, luật) để không bị ảnh hưởng nếu cấu hình đổi giữa chừng; trọng số đọc và kiểm tra hợp lệ một lần cho mỗi lần tính ván, giữ cố định trong suốt lần tính đó.

### 6.6. Hiển thị lỗi và suy giảm an toàn

- Nếu toàn bộ khung dùng heuristic dự phòng, UI vẫn hiển thị timeline và điểm bình thường, kèm dòng chú thích nhỏ kiểu "Đang dùng đánh giá dự phòng" (không chặn, không báo lỗi kỹ thuật thô).
- Nếu một vài khung fallback, bảng tổng kết vẫn hợp lệ; không hiển thị ngoại lệ Python, stack trace, hay đường dẫn nội bộ cho người chơi. Chi tiết ghi log mức cảnh báo.
- Nếu vì lỗi bất ngờ mà không dựng được snapshot/frames, `flow.request_evaluation()` trả `False`, giữ nguyên `GAME`, có thể hiện dialog thông báo ngắn (tiếng Việt unicode) và không chuyển trạng thái nửa vời.

---

## 7. E — Kiến trúc, tệp và tích hợp mã nguồn

### 7.1. Danh sách tệp mới và thay đổi

| Tệp | Trạng thái | Nội dung chính | Ràng buộc |
|---|---|---|---|
| `src/gameEvaluation.py` | **Mới** (camelCase) | Hàm làm tròn/kẹp, hằng lý thuyết; dataclass bất biến `PositionState`, `EvaluationFrame`, `EvaluationSnapshot`, `EvaluationScore`; `FallbackEvaluator`; cổng `PositionEvaluator`; hàm dựng snapshot từ state đọc của Board + mode + rule; dịch vụ `EvaluationService` (nền, token, cache LRU, fallback, đóng). Không import `pygame`. | Thuần logic; test được không cần display; không đọc/ghi đĩa; không import `flow`, `gameScreen`, `session`, `saveStore`. |
| `src/evaluationScreen.py` | **Mới** (camelCase) | `EvaluationScreen(Screen)`: vẽ và điều khiển phát lại, timeline, hiển thị điểm, autoplay, xử lý chuột/phím khi đang là màn hiện tại; nhận dữ liệu qua API của `flow`. | Chỉ kế thừa `Screen`; không tạo `Board` sống; không import `SaveStore`/`session`; mọi bản vẽ từ `assets.load`/`Button`/`Label`/`Screen.background`. |
| `src/states.py` | Sửa | Thêm `ScreenState.EVALUATION` (giá trị enum mới; không đổi tên/giá trị cũ). | Không thêm enum mode mới; `PlayMode` giữ nguyên. |
| `src/board.py` | Sửa | Hằng `END_REASON_*`/trường `end_reason`, `resigned_by`; reset/undo cập nhật; `_update_status()` ghi lý do; `undo()` từ chối khi `is_over`; `resign(loser)`; `to_state()`/`load_state()` thêm metadata + chuẩn hóa save cũ; có thể thêm phương thức đọc tuple trạng thái cuối cho snapshot (tùy chọn). | Không thêm lớp con; `status` cũ vẫn là nguồn kết luận; `load_state` không bịa `win_cells` cho đầu hàng; giữ tương thích save cũ. |
| `src/gameScreen.py` | Sửa | Tạo 2 `Button` mới (Resign/Evaluation) + đưa vào sprite, `arrange()`; `status_label` dùng font unicode; `undo()` chặn terminal trước mọi thay đổi; `after_move()` đồng bộ Undo/Resign/Evaluation và nhãn đầu hàng; thêm `resign_allowed()`, `request_resign()`, `resign()`, `request_evaluation()`, API sao chép trạng thái đọc cho flow; chỉnh danh sách nút chuyển tiếp khi lượt AI. | Giữ nguyên hành vi Save/Save As/Rematch/Home/Settings/AI và phím hiện có trừ khóa Undo terminal; không chứa công thức điểm. |
| `src/flow.py` | Sửa | Sở hữu `EvaluationService` (hoặc được tiêm), snapshot/đánh giá hiện tại; `request_evaluation()`, `close_evaluation()`, API lấy snapshot; `confirm_resign()`; reset/hủy đánh giá trong `new_game()`, `continue_game()`, `_leave_*`, `quit`; giữ `_guard_leave` hoạt động khi gọi từ Evaluation. | Chỉ dùng `gameEvaluation` và API đọc của `GameScreen`; không sửa trực tiếp điểm; Story flow giữ nguyên. |
| `src/app.py` | Sửa | Tạo sẵn `EvaluationScreen(self.flow)` trong `screens`; `navigate()` chuẩn bị snapshot khi vào `EVALUATION`; `handle_key()` thêm `E` mở đánh giá (chỉ ở GAME hợp lệ), `Esc` ở EVALUATION quay lại GAME, xử lý timeline; `handle_event(QUIT)` đưa EVALUATION qua leave guard; `run()` gọi đóng dịch vụ đánh giá khi thoát. | Không gọi `advance_inference()` ngoài GAME; không dùng boolean trạng thái; không tạo màn mỗi lần mở. |
| `src/settings.py` | Sửa | Thêm hằng trọng số, fallback, cache, autoplay, màu/typography và bố cục Evaluation; có thể thêm kích thước nút nhỏ nếu dùng. | Không đổi ý nghĩa các hằng cũ; mọi tham số mới tập trung tại đây. |
| `src/session.py` | **Không cần sửa chức năng** (rà soát + test) | `state = {**board.to_state(), "mode": mode.value}` tự động mang `end_reason`/`resigned_by`; `load()` đưa vào `Board.load_state()`. | Không lưu snapshot/điểm/timeline; không đổi tên tệp `.tmp`/`.data`. |
| `src/saveStore.py` | **Không cần sửa** | JSON ghi/đọc nguyên khóa lạ; `list_saves()` giữ nguyên; save mới tương thích ngược. | Không thêm trường vào kết quả list; không đổi định dạng. |
| `src/dialog.py` | **Không sửa** | Tái dùng `Dialog(..., unicode=True)` cho xác nhận đầu hàng. | Không thêm lớp con Dialog; không nhồi logic đánh giá vào Dialog. |
| `src/smoke_test.py` | Sửa | Cập nhật test Undo terminal, thêm test khóa/đầu hàng/save/Evaluation/điểm/Story isolation theo G. | Vẫn headless, không cần display thật, không ghi vào `user_data/` thật. |
| `assets/`, `assets.py` | Không thêm tệp bắt buộc | Dùng lại ảnh quân `x_red.png`/`o_blue.png`, panel/nút 9-slice, background hiện có qua `assets.load`/`assets.font`/`assets.nine_slice`. | Không tạo ảnh mới chứa chữ; nhãn render runtime. |
| `docs/AI_UPGRADE_PLAN.md` | Không đọc/ghi | Tài liệu anh em; tích hợp bộ ước lượng chỉ qua cổng `PositionEvaluator` thống nhất sau này. | Không phụ thuộc tệp này để build/test. |

### 7.2. Trách nhiệm và luồng phụ thuộc

```text
App (sở hữu vòng đời, màn hình, dialog)
  ├─ GameFlow ──────────────┐
  │    ├─ session / store   │ (như hiện tại, không biết điểm)
  │    ├─ GameScreen ───────┘ (báo trạng thái bàn, nhận lệnh UI)
  │    ├─ EvaluationService (trong gameEvaluation.py)
  │    │     ├─ PositionEvaluator (bộ ước lượng ngoài hoặc FallbackEvaluator)
  │    │     └─ cache nội bộ + worker nền
  │    └─ snapshot/epoch hiện tại (dữ liệu bất biến)
  ├─ EvaluationScreen(Screen) ── đọc snapshot/qua flow; chỉ gửi lệnh close
  ├─ StartScreen / ModeScreen / BotScreen / SettingScreen / GameScreen / Story*
  └─ App.dialog (Dialog dùng chung cho xác nhận Đầu hàng, lỗi…)
```

- **Chiều phụ thuộc:** `gameEvaluation` chỉ phụ thuộc chuẩn (`settings`, `board` hằng/rule nếu cần dựng lại frames qua bản sao), không phụ thuộc UI. `evaluationScreen` phụ thuộc `Screen`, `Button`, `Label`, `assets`, `settings`, `states`; giao tiếp với `flow` qua interface hẹp (lấy dữ liệu hiển thị, đóng). `flow` phụ thuộc `gameEvaluation`; `app` ghép các mảnh. Không có vòng import UI ↔ dịch vụ điểm.
- **Ai sở hữu gì:** `GameScreen` sở hữu `Board` và các `Button` của ván chơi; `GameFlow` sở hữu phiên (`session`) và snapshot đánh giá; `EvaluationScreen` chỉ sở hữu trạng thái hiển thị (chỉ số khung, autoplay, bản vẽ). `EvaluationService` chỉ sở hữu worker/cache/kết quả tạm; không sở hữu `Board` sống hay session.
- **Vòng đời đối tượng:** tất cả màn hình tạo một lần trong `App.__init__`; `EvaluationService` tạo một lần trong `GameFlow.__init__` (có thể chấp nhận tham số tiêm cho test); worker chỉ đóng khi thoát ứng dụng hoặc trong test cleanup. `EvaluationScreen` được gọi `show_snapshot` mỗi lần mở (và có thể `clear` khi rời ván hẳn).

### 7.3. Giao diện các API nội bộ (đặc tả hành vi)

| API dự kiến | Đầu vào | Trả về / hiệu ứng |
|---|---|---|
| `GameFlow.request_evaluation()` | Không | `False` nếu không ở `GAME`, `board` chưa terminal, đang có dialog, hoặc đang ở `EVALUATION`; ngược lại dựng snapshot qua `GameScreen` + `gameEvaluation`, lưu snapshot chờ, gọi `navigate(EVALUATION)`, trả `True`. |
| `GameFlow.close_evaluation()` | Không | Chỉ có tác dụng khi đang ở `EVALUATION`: hủy/bỏ token hiện tại (best-effort), gọi `navigate(GAME)`, trả `True`; nếu không đúng state trả `False`. |
| `GameFlow.current_evaluation()` | Không | Trả bản đọc snapshot/score đang dùng cho `EvaluationScreen`, hoặc `None`. |
| `GameFlow.confirm_resign()` | Không | Chỉ khi `GAME`, không dialog; gọi `GameScreen.resign()`; trả bool. Không đổi state. |
| `GameScreen.prepare_evaluation_state()` | Không | Trả bản sao đọc gồm state `Board` (moves/rule/mode/status/end metadata/win_cells) hoặc `None` nếu chưa terminal; dùng trong `GameFlow.request_evaluation`. |
| `EvaluationScreen.show_snapshot(snapshot, score_state)` | Snapshot + tay cầm đọc tiến độ/điểm | Nạp dữ liệu, đặt `_laid_out_size = None` để `arrange`/layout lại, đưa con trỏ tới khung cuối, tắt autoplay; không tự đổi `App.state`. |
| `EvaluationScreen.close()` | Không | Gọi callback/flow `close_evaluation()` (được tiêm qua constructor) chứ không gọi `App` trực tiếp. |
| `EvaluationService.start(snapshot)` | Snapshot bất biến | Tăng token/epoch, hủy job cũ, lập job nền; trả handle/epoch. |
| `EvaluationService.cancel(epoch=None)` | Epoch tùy chọn | Đánh dấu hủy job hiện tại (hoặc epoch cụ thể), hủy future chưa chạy; không chờ. |
| `EvaluationService.poll()` | Không | Trả bản đọc tiến độ/kết quả hiện tại (hoặc `EvaluationScreen` đọc trực tiếp API read-only có khóa); gọi từ `update()` UI. |
| `EvaluationService.close()` | Không | Hủy job, shutdown worker trong `App.run` finally / test tearDown. |

- Các hàm trên là **đặc tả hành vi**, không phải mã nguồn cần chép nguyên văn. Khi triển khai có thể gộp/tách tên cho vừa phong cách repo, miễn giữ được trách nhiệm và bất biến đã nêu.

### 7.4. Bố cục `GameScreen` tại 1280×720 (không xô lệch nút cũ)

`GameScreen.arrange()` hiện đặt:

| Nút | Vị trí hiện tại (xấp xỉ, 1280×720) |
|---|---|
| Save | góc trên trái `(24, 24)`, 160×48 |
| Save As | kề phải Save, cách 12 px → `(196, 24)`, 160×48 |
| Rematch | góc trên phải `(1096, 24)`, 160×48 |
| Undo | ngay trái Rematch, cách 12 px → `(924, 24)`, 160×48 |
| Home | đáy giữa-trái, tâm `(459, 652)`, 340×88 |
| Settings | đáy giữa-phải, tâm `(821, 652)`, 340×88 |
| Bàn cờ | 540×540 tại `x=370..910`, `y=16..556` |
| Cột thông tin phải | bắt đầu `x≈946` (trạng thái/luật/bot panel) |

**Đề xuất thêm 2 nút mà không đổi vị trí nút cũ:**

| Nút mới | Kích thước | Vị trí | Lý do |
|---|---|---|---|
| `Đầu hàng` (Resign) | 160×48, font nhỏ 20, `unicode=True`, màu đỏ/`"red"` | Đáy trái: `midleft = (24, 652)` → `x=24..184`, `y=608..696` | Cùng hàng đáy với Home/Settings, nằm ngoài bàn cờ; tách khỏi cụm Save/Undo để tránh bấm nhầm; khoảng trống tới Home ~105 px. |
| `Đánh giá` (Game Evaluation) | 160×48, font nhỏ 20, `unicode=True`, màu xanh dương/`"blue"` hoặc cyan theme | Đáy phải: `midright = (1256, 652)` → `x=1096..1256`, `y=608..696` | Đối xứng với nút Đầu hàng; luôn trong tầm mắt sau khi ván kết thúc; không đè bàn/cột bot; khi chưa terminal bị làm mờ. |

- Cả hai nút là `Button` (một tầng kế thừa chuẩn), thêm vào `self.sprites`, render cùng các sprite khác; nhãn đặt trong `settings` hoặc hằng UI nhưng phải truyền `unicode=True` khi là tiếng Việt. Nếu nhãn `"Đánh giá"` quá dài ở một số font/DPI, nút đã có cơ chế `_fit_text` cắt tỉa; ưu tiên nhãn ngắn này thay vì "Game Evaluation" dài 15 ký tự.
- Không xếp thêm nút vào hàng trên bên phải vì chỉ còn 356 px trong khi 4 nút nhỏ cần `4×160 + 3×12 = 676 px`; đặt ở đó sẽ chồng lên bàn hoặc lấn cột trạng thái/bot. Hàng đáy còn trống hai bên Home/Settings đúng kích thước 160 px mỗi bên tại 1280×720.
- Khi cửa sổ bị thay đổi kích thước, `arrange()` dùng `surface.get_width()/get_height()` như hiện tại: Home/Settings dịch theo tâm; nút Đánh giá bám mép phải `surface.get_width() - 24`, nút Đầu hàng bám mép trái 24; nếu chiều rộng nhỏ hơn ngưỡng tối thiểu, các nút có thể chồng — ghi nhận trong QA (ứng dụng vốn được thiết kế 1280×720 và F11 fullscreen). Không cần thêm cuộn.
- `status_label` hiện là `Label()` không unicode; đổi thành `Label(unicode=True)` để hiển thị được câu đầu hàng tiếng Việt có dấu. Các chuỗi trạng thái thắng/hòa/turn cũ giữ nguyên nội dung để không phá test/kỳ vọng hiện tại.
- Cột phải phía trên (status/rule/bot panel) giữ nguyên như cũ; khi có nhãn trạng thái dài hơn ("Bạn đã đầu hàng — AI thắng"), cần đảm bảo không tràn quá mép phải (có thể dùng cỡ chữ hiện tại hoặc cắt tỉa/ghi chú ngắn hơn nếu đo thực tế thấy tràn). Đây là kiểm tra QA bắt buộc ở 1280×720.

### 7.5. Bố cục `EvaluationScreen` tại 1280×720

Thiết kế theo vùng, tính từ kích thước surface (giá trị mặc định trong `settings.py`):

| Vùng | Tọa độ gợi ý (1280×720) | Nội dung |
|---|---|---|
| Header | `x=40..1256`, `y=20..88` | Trái: tiêu đề `"Đánh giá ván đấu"` (font 30–34, unicode) + dòng meta luật/chế độ/kết quả ngắn (font 16–18). Phải: nút `"Quay lại ván"` 180×48 (`x=1076..1256`, `y=24..72`, unicode). |
| Bàn phát lại | `x=40`, `y=104`, 540×540 → phải `580`, đáy `644` | Vẽ bàn 15×15 từ `EvaluationFrame.grid` (không gắn event của `Board`), quân X/O lấy từ `assets.load("pieces", PIECE_X_IMAGE/O_IMAGE)`; ô nước vừa đi màu NEON_AMBER; tuyến thắng NEON_EMERALD; ô thường nền tối; không vẽ hover/không tương tác đặt quân. |
| Thanh điều khiển phát lại | `x=40..572`, `y=660..700` | 5 `Button` nhỏ `100×40` (gap 8, font ~16, unicode): `Đầu`, `Trước`, `Sau`, `Cuối`, `Tự phát`/`Tạm dừng`. Tổng `5×100 + 4×8 = 532 px`, vừa trong 540 px. Nút không khả dụng bị làm mờ (`set_enabled(False)`). |
| Panel tổng kết | `x=612..1252`, `y=104..220` (640×116) | Thẻ kết quả cuối: tiêu đề kết thúc (`X thắng — chuỗi 5`, `Hòa — bàn đã đầy`, `X thắng — O đầu hàng`, …); hai điểm lớn `X  +67` / `O  -67` (màu cyan/magenta); dòng phân rã `Kết quả ±100 · Chất lượng Q · Điểm ván`; trạng thái tính/fallback. |
| Panel thế cờ hiện tại | `x=612..1252`, `y=232..348` (640×116) | `Nước k / N` (hoặc `Thế cờ ban đầu`, `Kết quả — …`); nước vừa đi dạng `Hàng r, Cột c` (1-based) + tên người đi; điểm thế cờ cặp `X +P`, `O -P`; nhãn chỉ báo `Tuyến thắng`/`Đầu hàng bởi …`/`Hòa` khi ở khung tương ứng; nếu chưa có điểm hiển thị `Đang đánh giá…`. |
| Panel diễn biến | `x=612..1252`, `y=360..560` (640×200) | Tiêu đề `"Diễn biến"`; thanh timeline ngang dài ~592 px, cao vùng vẽ ~64 px; marker hiện tại; click chọn khung gần nhất; vạch mốc đầu/cuối; nhãn dưới `Nước 0` … `Nước N` (hoặc `Kết quả`). Có thể hiển thị các vạch nhỏ cho mỗi khung (tối đa 226 vạch, vẽ 1–2 px, không cần widget con). |
| Panel chú giải/trạng thái | `x=612..1252`, `y=572..700` (640×128) | Chú giải màu: quân X, quân O, nước vừa đi (amber), tuyến thắng (emerald), dấu đầu hàng/nhãn kết quả; dòng tiến độ `Đã đánh giá k / N thế cờ`; thông báo fallback nhỏ; hướng dẫn phím ngắn gọn. |

- Các khoảng cách/margin/kích thước trên là hằng trong `settings.py` (ví dụ `GAME_EVAL_MARGIN=40`, `GAME_EVAL_BOARD_TOP=104`, `GAME_EVAL_COLUMN_GAP=32`, `GAME_EVAL_SIDE_MARGIN=28`, `GAME_EVAL_CONTROL_*`, `GAME_EVAL_SUMMARY_*`, `GAME_EVAL_TIMELINE_*`). Công thức tổng quát: bàn đặt tại `(margin, board_top)` với cạnh `rows × cell_size` (540); panel phải bắt đầu tại `board.rect.right + column_gap` (=612) và rộng tới `surface_width - 28` (=1252 tại 1280); các khối bên phải xếp dọc theo chiều cao cửa sổ, tổng kết ở trên, timeline giữa, chú giải dưới. Khi fullscreen, cùng công thức giãn panel phải; bàn giữ 540 px.
- Vùng bàn tuyệt đối không nhận sự kiện chuột trực tiếp vào ô cờ để thay đổi dữ liệu; click trên bàn (nếu có) chỉ là no-op hoặc không đăng ký. `EvaluationScreen.handle_event()` chỉ xử lý nút, timeline và phím tắt của màn; không gọi `Board.cell_at/place`.
- Nền: dùng `Screen.background()` hiện hành hoặc nền tối đặc từ palette; panel dùng màu `BG_CARD`/`BG_CARD_ALT` + viền cyan/magenta nhẹ như phong cách GameScreen. Mọi chữ vẽ bằng `Label`/`Button` có `unicode=True` nếu chứa tiếng Việt; không vẽ text trực tiếp bằng font Kenney thiếu dấu.
- Bố cục phải đặt lại sau khi `show_snapshot` và khi đổi kích thước: đặt `_laid_out_size = None` (hoặc cơ chế làm mới tương đương của `Screen`) để `arrange()` chạy lại; nạp lại cache nền nếu kích thước đổi. Trong `update()` chỉ kiểm tra kết quả nền/tự phát; không tính điểm trong `render()`.

### 7.6. Phím tắt và định tuyến sự kiện

| Ngữ cảnh | Phím | Hành vi | Ghi chú |
|---|---|---|---|
| Toàn cục | `F11` | Bật/tắt fullscreen | Giữ nguyên, chạy trước mọi nhánh khác. |
| `GAME`, không dialog | `Ctrl+S` / `Ctrl+Shift+S` | Save / Save As | Giữ nguyên. |
| `GAME`, không dialog | `Ctrl+Z` | `flow.undo()` → khóa nếu terminal | Giữ nguyên đường đi, thêm chặn terminal ở tầng dưới. |
| `GAME`, không dialog | `E` | `flow.request_evaluation()` nếu ván terminal | Mới; không làm gì nếu chưa terminal hoặc đang AI; không mở khi dialog. Không dùng `Ctrl+E` để tránh trùng hệ thống. |
| `GAME`, không dialog | `Esc` | `flow.request_home()` → leave guard | Giữ nguyên; nếu chưa terminal vẫn hỏi như cũ. |
| `GAME`, không dialog | Không có phím riêng cho Đầu hàng | Chỉ bấm nút để tránh tai nạn | Có thể thêm sau nếu người dùng yêu cầu; nếu thêm phải luôn qua hộp xác nhận. |
| Dialog xác nhận đầu hàng đang mở | `Esc` | Đóng dialog = Hủy | Cơ chế dialog hiện có. |
| Dialog xác nhận đang mở | `Ctrl+Z`, `Ctrl+S`, `E`, phím game khác | Bị dialog chặn | `App.handle_key` xử lý dialog trước. |
| `EVALUATION`, không dialog | `←` / `→` | Khung trước / khung sau (kẹp biên) | Nên chặn lặp phím giữ nếu muốn kiểm soát; tối thiểu mỗi KEYDOWN một bước. |
| `EVALUATION` | `Home` / `End` | Khung đầu / khung cuối | Có thể dùng `K_HOME`/`K_END`. |
| `EVALUATION` | `Space` | Bật/tắt tự phát | Nếu đang ở cuối khi bật, quay về đầu và phát. |
| `EVALUATION` | `Esc` | `flow.close_evaluation()` → về `GAME` | Không mở leave guard, vì ván không bị rời. |
| `EVALUATION` | `Ctrl+Z`, `Ctrl+S`, `Ctrl+Shift+S` | Không có hiệu lực | `App.handle_key` chỉ gọi save/undo ngoài Evaluation; kiểm tra riêng để không lọt qua `in_game()`. |
| `EVALUATION` | `F11` | Fullscreen | Giữ nguyên. |
| Cửa sổ nhận `QUIT` khi `EVALUATION` | — | Đưa qua `flow.request_quit()`/leave guard như `GAME`; chọn ở lại thì vẫn ở Evaluation | Bảo vệ ván chưa lưu; cần sửa `App.handle_event` cho state mới. |

- Không thêm phím tắt mới nào cho dialog (Dialog/Button hiện chỉ chuột + Esc), tránh hứa hành vi `Enter` khi widget chưa hỗ trợ. Nếu sau này bổ sung điều hướng bàn phím cho Button, áp dụng chung và test riêng.
- Khi đang ở `EVALUATION`, sự kiện phím không được chuyển tiếp xuống `GameScreen`/`Board`; `App.handle_key` xử lý các phím đặc biệt của Evaluation trước khi gọi `handle_event` màn (hoặc `EvaluationScreen.handle_event` xử lý nếu App chỉ định tuyến thô). Chỉ một nơi chịu trách nhiệm mỗi phím để tránh bước nhảy đôi.

### 7.7. Ràng buộc kế thừa, tạo sẵn màn và tương thích

| Quy tắc | Cách tuân thủ |
|---|---|
| Không quá 2 tầng kế thừa | `EvaluationScreen` chỉ kế thừa `Screen`; không có lớp con của `EvaluationScreen`/`Dialog`/`Board`. Widget tái dùng `Button`/`Label` (kế thừa `Sprite`). |
| Composition over inheritance | `EvaluationScreen` *có* các `Button`/`Label` và bộ đọc snapshot; `GameFlow` *có* `EvaluationService`; `GameScreen` *có* `Board`; không kế thừa để tái dùng logic. |
| Enum + màn tạo sẵn | Thêm đúng `ScreenState.EVALUATION`; `App.screens` tạo `EvaluationScreen(self.flow)` một lần; chuyển cảnh chỉ qua `navigate()` + `show_snapshot()`. Không tạo `EvaluationScreen` trong callback, không cờ `showing_evaluation`. |
| Modal không dùng cho toàn màn | Dialog chỉ dùng xác nhận Đầu hàng/thông báo ngắn; màn đánh giá là state riêng, không phải `App.dialog`. |
| Tunables tập trung | Mọi trọng số, cache, autoplay, kích thước/màu/typography mới trong `settings.py`; UI chỉ đọc hằng. |
| Asset/text | Không thêm ảnh chứa chữ; dùng `assets.load`/`assets.font(size, unicode=True)`; nút/label tiếng Việt `unicode=True`; không hard-code đường dẫn ảnh trong `evaluationScreen.py`. |
| Save tương thích | Save mới chỉ thêm khóa tùy chọn vào JSON hiện có; save cũ thiếu khóa vẫn nạp; không đổi `"mode"`, `"rule"`, `"status"`, `"moves"`, cấu trúc tệp; Evaluation không đọc/ghi trực tiếp `SaveStore`/session. |
| Story cô lập | Không thêm `EVALUATION` vào luồng Story; không đổi `StoryGameScreen`/`StoryBattle`/`StoryVM`; kiểm thử hồi quy Story vẫn phải xanh. |

### 7.8. Thay đổi `GameScreen.handle_event()` khi lượt AI (điểm dễ sinh lỗi)

Hiện khi `_is_opponent_turn()` đúng, `GameScreen` không gọi `super().handle_event()` mà tự chuyển sự kiện cho một số nút (Save, Save As, Undo, Rematch, Home, Settings). Sau khi thêm nút:

- `Resign`: bị vô hiệu trong lượt AI bởi `after_move()`/`_sync_action_buttons()`; callback `request_resign()` cũng kiểm tra lại và trả `False`. Có thể không đưa vào danh sách chuyển tiếp lượt AI; dù có đưa, `Button.handle_event` từ chối khi disabled. Không được để nó rơi vào nhánh `super()` khi đang lượt AI.
- `Game Evaluation`: bị vô hiệu khi chưa terminal, nên cũng không có hiệu lực trong lượt AI; khi terminal `_is_opponent_turn()` trả `False`, sự kiện đi qua `super()` bình thường.
- Không đổi danh sách chuyển tiếp hiện có cho các nút cũ. Cần test hồi quy: trong lúc AI suy luận, click Resign/Đánh giá không mở dialog/không chuyển màn/không làm mất nước AI; Undo khi AI suy luận vẫn hoạt động như hiện tại (hủy inference, hoàn tác đúng).
- Khi `after_move()` chạy sau mỗi thay đổi, trạng thái nút được đồng bộ từ `board.is_over`, `session.mode`, `board.current_player`. Không giữ biến boolean riêng cho trạng thái nút; nếu cần cache hiển thị, suy ra từ dữ liệu chuẩn.

---

## 8. F — Trải nghiệm người dùng (UX) và văn bản giao diện

### 8.1. Nguyên tắc UX

1. **Luật chơi hiển thị rõ trên nút:** người chơi biết vì sao nút mờ; không có nút nào "trông bấm được" nhưng im lặng thất bại.
2. **Không tai nạn:** Đầu hàng phải xác nhận; không gán phím tắt trực tiếp cho Đầu hàng; Undo bị khóa và làm mờ rõ sau khi ván kết thúc.
3. **Read-only là tức thời:** màn đánh giá không có nút nào có thể sửa ván (không Save, không Rematch, không Undo, không Settings/Home); ngoài `Quay lại ván` chỉ có điều hướng xem.
4. **Không chờ mới thấy gì:** bàn phát lại, timeline và trạng thái kết quả hiện ngay; điểm hiện dần kèm chỉ báo "Đang đánh giá…", không bao giờ hiển thị số 0 giả khi chưa có kết quả.
5. **Màu không phải tín hiệu duy nhất:** trạng thái thắng/đầu hàng/hòa luôn có chữ; ô nước vừa đi có tọa độ chữ; tuyến thắng có nhãn; điểm có dấu `+`/`-` và tên người chơi.
6. **Tiếng Việt có dấu đúng font:** mọi chuỗi mới dùng `unicode=True`; không để lỗi ô vuông hoặc mất dấu trên `Button`, `Label`, `Dialog`.

### 8.2. Trạng thái nút trên `GameScreen`

| Bối cảnh | `Undo` | `Đầu hàng` (Resign) | `Đánh giá` (Game Evaluation) | `Rematch` / Save / Save As / Home / Settings |
|---|---|---|---|---|
| Ván mới, chưa có nước | Mờ | Bật (SELF_PLAY: X được; COMPUTER: X được) | Mờ | Giữ nguyên như hiện tại |
| Đang chơi, lượt người chơi | Bật nếu có nước | **Bật**: SELF_PLAY người tới lượt; COMPUTER X | Mờ | Giữ nguyên |
| COMPUTER, lượt AI đang suy luận | **Bật** nếu có nước (hủy inference khi bấm) — giữ hồi quy cũ | **Mờ**, không nhận click/callback | Mờ | Save/Save As/Undo/Rematch/Home/Settings vẫn chuyển tiếp trong lượt AI như hiện tại |
| COMPUTER, AI vừa đi xong (ván chưa kết thúc) | **Bật** nếu có nước (đã về lượt X) | **Bật** (đã về lượt X, X được đầu hàng) | Mờ | Giữ nguyên |
| COMPUTER, AI vừa thắng (terminal) | **Mờ** | **Mờ** | **Bật** (terminal) | Giữ nguyên; Rematch bật |
| SELF_PLAY vừa có người thắng | **Mờ** | **Mờ** | **Bật** | Giữ nguyên; Rematch bật |
| SELF_PLAY vừa hòa | **Mờ** | **Mờ** | **Bật** | Giữ nguyên |
| Vừa đầu hàng thành công | **Mờ** | **Mờ** | **Bật** | Giữ nguyên |
| Nạp save terminal (thắng/hòa/đầu hàng cũ hay mới) | **Mờ** | **Mờ** | **Bật** | Giữ nguyên |
| Nạp save đang chơi | Bật nếu có nước | Theo lượt/mode như đang chơi | Mờ | Giữ nguyên |
| Đang mở dialog | Không nhận sự kiện | Không nhận sự kiện | Không nhận sự kiện | Dialog chặn sự kiện |
| `EVALUATION` | Không có nút này / Ctrl+Z vô hiệu | Không có nút này | Không có nút này (chỉ `Quay lại ván`) | Không có trên màn đánh giá |
| Story Game / Story Scene | Giữ nguyên hành vi Story | Không có nút mới | Không có nút mới | Giữ nguyên |

- Nút mờ dùng trạng thái `disabled` sẵn có của `Button` (không phản hồi click trái; vẫn vẽ mờ). Kiểm tra cả hai lớp: `Button.enabled` và callback kiểm tra lại luật (phòng thủ).
- Tooltip không bắt buộc trong v1; lý do mờ được giải thích ngắn qua nhãn trạng thái (ví dụ sau đầu hàng: `"Bạn đã đầu hàng — AI thắng"`) và kiến thức luật hiển thị ngay trên nút.
- Không ẩn nút Đầu hàng/Đánh giá để tránh bố cục nhảy; chỉ làm mờ và vô hiệu. Khi terminal, Đánh giá sáng lên, Đầu hàng mờ đi — đúng nhịp điệu thị giác.

### 8.3. Hộp thoại xác nhận Đầu hàng

Dùng `Dialog` hiện có, không thêm lớp con; không cần nhập liệu. Toàn bộ chữ tiếng Việt có dấu truyền `unicode=True` để action button dùng font unicode.

| Chế độ / lượt | Tiêu đề dialog | Nút xác nhận | Nút hủy | Ghi chú |
|---|---|---|---|---|
| SELF_PLAY, lượt X | `"X đầu hàng?"` | `"Đầu hàng"` | `"Hủy"` | Người X thua, O thắng. |
| SELF_PLAY, lượt O | `"O đầu hàng?"` | `"Đầu hàng"` | `"Hủy"` | Người O thua, X thắng. |
| COMPUTER, lượt X | `"Bạn chắc chắn muốn đầu hàng?"` | `"Đầu hàng"` | `"Hủy"` | Bạn (X) thua, AI (O) thắng. |
| COMPUTER, lượt AI O | Không mở | Không có | Không có | Nút đã mờ, callback trả `False`; không bao giờ hỏi. |

- Hành động `"Hủy"` đóng dialog, giữ nguyên ván (không ghi `.tmp`, không đổi dirty, không bật/tắt nút). `Esc` khi dialog mở cũng là hủy.
- Hành động `"Đầu hàng"` đóng dialog rồi thực thi ngay (không hỏi lần hai): kiểm tra lại điều kiện, hủy inference, cập nhật bàn, nhãn, nút; ván chuyển terminal. Nếu giữa chừng trạng thái không còn hợp lệ (hiếm, lỗi logic), đóng dialog và không làm gì.
- Thứ tự nút theo quy ước `Dialog` hiện hành; nút xác nhận nên dùng màu đỏ (destructive) nếu tham số màu của Dialog cho phép, nếu không giữ style chung; chữ là tín hiệu chính.
- Không có âm thanh mới trong v1 (tránh phụ thuộc asset chưa có).

### 8.4. Văn bản trạng thái trên `GameScreen` sau đầu hàng

Các trạng thái cũ giữ nguyên chuỗi hiện tại (`X wins!`, `O wins!`, `Draw`, `You win!`, `AI wins!`, `Your turn (X)`, `AI turn (O)`) để không phá thói quen/test. Riêng đầu hàng thêm chuỗi mới, dùng `status_label` đã chuyển `unicode=True`:

| Tình huống | Chuỗi đề xuất trên `status_label` |
|---|---|
| SELF_PLAY, X đầu hàng | `"O thắng (X đầu hàng)"` |
| SELF_PLAY, O đầu hàng | `"X thắng (O đầu hàng)"` |
| COMPUTER, X (bạn) đầu hàng | `"Bạn đã đầu hàng — AI thắng"` |
| COMPUTER, O/AI không bao giờ đầu hàng | Không áp dụng |

- Phản ứng bot COMPUTER giữ nguyên theo `status`: O thắng → thoại `bot_win`, eval hiển thị phía bot `+1.0` (như hiện tại); không thêm loại thoại mới trong v1. Điều này tránh phải sửa `botDialogue.py`/`BotDialogueController` ngoài phạm vi.
- Sau khi Rematch / ván mới: `status_label` trở lại `Your turn (X)` / `Turn: X`, metadata đầu hàng bị xóa, nút Đánh giá mờ, Undo mờ (chưa có nước).
- Màu trạng thái: có thể dùng màu nhấn đỏ/amber nhẹ cho dòng đầu hàng nếu có hỗ trợ màu label; nếu không, giữ `STATUS_COLOR` như hiện tại để giảm thay đổi.

### 8.5. Màn Đánh giá — phân cấp thông tin và văn bản

**Thứ tự đọc mắt:** (1) Kết quả + điểm ván → (2) Bàn cờ & thế cờ hiện tại → (3) Diễn biến → (4) Chú giải/chất lượng. Không đưa timeline hay chi tiết kỹ thuật lên trước kết quả.

| Vùng | Nội dung hiển thị | Trạng thái chưa có điểm / fallback |
|---|---|---|
| Header | `Đánh giá ván đấu`; dòng meta `Luật: <rule_label> · Chế độ: <Local PvP/Vs AI>`; nút `Quay lại ván` | Luôn có ngay. |
| Tổng kết | Dòng outcome (bảng dưới); hai số lớn `X +67`, `O -67` (hoặc tên `Bạn (X)`, `AI (O)`); nhãn `Điểm ván`; dòng `Kết quả: ±100 · Chất lượng: ≈ ...` | Khi đang tính: hiển thị outcome ngay, điểm lớn `…`/`Đang tính…`; thanh tiến độ; khi xong cập nhật một lần, không nhấp nháy số trung gian. Fallback: thêm dòng nhỏ `Đang dùng đánh giá dự phòng cho một phần ván.` |
| Thế cờ hiện tại | `Thế cờ ban đầu` / `Nước k / N` / `Kết quả — <mốc>`; `Vừa đi: Hàng r, Cột c — X/O`; `Điểm thế cờ: X +P · O -P`; nhãn sự kiện `Tuyến thắng` / `Hòa — bàn đã đầy` / `O đã đầu hàng`… | Nếu khung chưa có điểm: `Đang đánh giá thế cờ này…`; vẫn vẽ quân, nước vừa đi, tuyến thắng và mốc đầu hàng (không phụ thuộc điểm). |
| Diễn biến | `Diễn biến`; timeline 0..M (M = N, hoặc N + 1 khung kết quả đầu hàng); marker hiện tại; nhãn mốc đầu/cuối; khi kéo/click cập nhật ngay thế cờ | Timeline dựng từ frames ngay cả khi điểm chưa xong; marker chọn khung độc lập với điểm. |
| Chú giải/trạng thái | Ký hiệu màu + chữ cho X, O, nước vừa đi, tuyến thắng, đầu hàng; tiến độ `Đã đánh giá k / N thế cờ`; gợi ý phím `← → · Home/End · Space · Esc` | Progress 0 ban đầu; khi xong chuyển `Đã đánh giá xong` (hoặc ẩn progress). |
| Thanh điều khiển | `Đầu`, `Trước`, `Sau`, `Cuối`, `Tự phát`/`Tạm dừng` | Nút đầu/trước mờ ở khung đầu; sau/cuối mờ ở khung cuối; `Tự phát` mờ nếu chỉ có 1 khung (không thể phát). |

**Tên gọi người chơi:**

| Chế độ | X | O |
|---|---|---|
| `SELF_PLAY` | `X` | `O` |
| `COMPUTER` | `Bạn (X)` | `AI (O)` |

**Câu outcome trong panel tổng kết (tiếng Việt có dấu):**

| Kết thúc | Câu outcome (ví dụ COMPUTER dùng tên thay thế tương ứng) |
|---|---|
| X thắng bằng chuỗi | `"X thắng — chuỗi thắng hợp lệ"` (có thể thêm `rule_label` nếu ngắn); COMPUTER: `"Bạn (X) thắng — chuỗi thắng hợp lệ"` |
| O thắng bằng chuỗi | `"O thắng — chuỗi thắng hợp lệ"`; COMPUTER: `"AI (O) thắng — chuỗi thắng hợp lệ"` |
| Hòa bàn đầy | `"Hòa — bàn đã đầy"` |
| O đầu hàng | `"X thắng — O đầu hàng"` |
| X đầu hàng (SELF_PLAY) | `"O thắng — X đầu hàng"` |
| X đầu hàng (COMPUTER) | `"AI (O) thắng — Bạn (X) đầu hàng"` |

- Không dùng từ "thắng" cho hòa; không dùng "Đầu hàng" như một nước đi (không đánh số nước cho khung kết quả đầu hàng).
- Điểm hiển thị dạng `+67`, `-67`, `0`; với `0` không thêm dấu; không hiển thị `-0`. Có thể dùng màu cyan cho X, magenta cho O như phong cách bàn cờ; màu không thay thế ký hiệu chữ/số.
- Thứ tự vẽ trên bàn đánh giá: nền bàn → ô nước vừa đi (amber) → tuyến thắng (emerald) → quân X/O (để không che quân, học từ `Board._redraw`) → marker mốc. Với khung kết quả đầu hàng: giữ nguyên bàn cuối, không tô tuyến thắng giả; hiển thị badge/nhãn `"O đã đầu hàng"` (hoặc `"Bạn đã đầu hàng"`) ở panel thế cờ/timeline.
- Khung 0 không có nước vừa đi; panel ghi `"Thế cờ ban đầu"`, không hiện toạ độ giả.
- Bố cục dùng font unicode cho toàn bộ tiêu đề/nội dung tiếng Việt; số và ký hiệu Latin có thể cùng font unicode để đồng nhất. Kiểm tra chuỗi dài (`Bạn đã đầu hàng — AI thắng`) không tràn panel/mép phải.

### 8.6. Tương tác timeline, tự phát và điều hướng chuột/phím

**Mô hình chỉ số khung:**

- Gọi `frames` là danh sách khung phát lại: với ván thường `M = N` (khung 0..N); với ván đầu hàng, thêm một khung kết quả để `M = N + 1` (khung 0..N là các thế sau từng nước, khung N+1 là khung kết quả đầu hàng cùng bàn với N). `frame_index` ∈ `[0, M]`.
- Mở màn đánh giá: mặc định đặt `frame_index = M` (khung cuối/kết quả) để thấy ngay kết quả; tắt tự phát.
- `Đầu`: đặt 0. `Cuối`: đặt M. `Trước`: `max(0, i-1)`. `Sau`: `min(M, i+1)`. Các nút tương ứng bị vô hiệu ở biên; bấm phím ở biên là no-op.
- Timeline: vẽ trong vùng `track_left..track_right`; click tại `x` ánh xạ tới chỉ số `clamp(round((x - track_left) / (track_right - track_left) * M), 0, M)`; nếu `M = 0` luôn chọn 0. Chỉ số chọn được kẹp biên. Với ván tối đa, mỗi khung cách nhau ~2,6 px tại bề rộng 592 px, nên ưu tiên click + phím mũi tên để chọn chính xác; không bắt buộc kéo trong v1. Nếu làm kéo: chỉ cập nhật khi nút chuột trái đang giữ trong vùng timeline và thả ra ngoài vẫn kẹp biên; không kéo quân.
- `Tự phát`: bật thì sau mỗi khoảng `GAME_EVAL_AUTOPLAY_MS` (mặc định đề xuất 700 ms) tiến một khung; nhãn đổi thành `Tạm dừng`. Đến khung cuối thì tự dừng và nhãn trở lại `Tự phát`. Bật tự phát khi đang ở cuối sẽ đặt về 0 rồi phát lại từ đầu. Bất kỳ thao tác thủ công nào (click timeline, Đầu/Trước/Sau/Cuối, phím mũi tên/Home/End) đều **tạm dừng tự phát** trước khi đổi khung (trừ thao tác bật/tắt chính nút tự phát). Thời gian dùng đồng hồ UI (`pygame.time.get_ticks()` hoặc tương đương đã có trong repo), không ảnh hưởng điểm số.
- `Esc`/`Quay lại ván`: hủy tự phát, gọi `flow.close_evaluation()`, về `GAME`. Trước khi về có thể dừng tác vụ đánh giá; không có dialog xác nhận vì không làm mất dữ liệu.
- Khi quay lại `GAME`, màn chơi ở đúng trạng thái terminal như trước: nhãn kết quả, Đánh giá bật, Đầu hàng mờ, Undo mờ, Rematch bật. Người dùng có thể Save/Save As/Rematch/Home/Settings tiếp tục.
- Trong màn đánh giá, mọi click ngoài nút/timeline là no-op; click vào bàn cờ không đổi dữ liệu, không mở dialog, không đóng màn.

### 8.7. Luồng người dùng điển hình

| # | Kịch bản | Các bước chính | Kết quả mong đợi |
|---|---|---|---|
| **U1** | Chơi xong và xem đánh giá | Đi nước thắng → nhãn trạng thái thắng → `Undo` mờ, `Đánh giá` sáng → click `Đánh giá` | Mở màn đánh giá ở khung cuối; thấy outcome, điểm hoặc "Đang tính…", bàn cuối, tuyến thắng; trở về ván nguyên trạng. |
| **U2** | Xem lại từng nước | Trong đánh giá: click `Đầu`/`Trước`/`Sau`/`Cuối`, hoặc `←`/`→`, `Home`/`End`, click timeline | Khung, nhãn nước, điểm thế cờ, nước vừa đi, tuyến thắng cập nhật đúng; tới biên thì nút/phím tương ứng no-op; ván gốc không đổi. |
| **U3** | Tự phát | Click `Tự phát` (hoặc `Space`) | Chỉ số tự tăng theo chu kỳ; tới cuối tự dừng; thao tác tay bất kỳ dừng tự phát. |
| **U4** | Đầu hàng SELF_PLAY | Đến lượt mình, click `Đầu hàng` → dialog `"X đầu hàng?"` → Hủy lần 1; mở lại → `"Đầu hàng"` | Hủy: không đổi gì. Xác nhận: X thua/O thắng theo `status`, nhãn `"O thắng (X đầu hàng)"`, `Đầu hàng`+`Undo` mờ, `Đánh giá` sáng; mở đánh giá thấy mốc `"O đã đầu hàng"` không có tuyến thắng. |
| **U5** | Đầu hàng COMPUTER | Lượt X: click `Đầu hàng` → `"Bạn chắc chắn muốn đầu hàng?"` → xác nhận; thử khi lượt AI | Lượt X: thành công, nhãn `"Bạn đã đầu hàng — AI thắng"`, AI không đi thêm. Lượt AI: nút mờ, click không mở dialog, AI vẫn đi bình thường. |
| **U6** | Nạp save terminal | Continue → chọn save đã thắng/hòa/đầu hàng cũ | Ván mở ở trạng thái terminal; Undo mờ; Đánh giá sáng; Ctrl+Z không đổi gì; đánh giá phát lại đúng từ `moves` đã lưu. |
| **U7** | Rời đánh giá rồi đóng ứng dụng | Trong đánh giá nhấn nút đóng cửa sổ → dialog leave guard hiện hành | Có thể Yes (lưu nếu cần) / No (không lưu) / Cancel (ở lại đánh giá). Không mất ván ngoài ý muốn. |
| **U8** | Fallback | Ván terminal, bộ ước lượng thiếu/lỗi | Vẫn mở đánh giá; bàn/timeline hiện ngay; điểm dùng heuristic dự phòng; có ghi chú nhỏ; không crash, không hiện lỗi kỹ thuật. |
| **U9** | Story Mode | Vào Story, chơi battle | Không có nút Đầu hàng/Đánh giá mới; Esc/Story hoạt động y như trước; không tạo `user_data` đánh giá hay save cổ điển. |

### 8.8. Khả năng truy cập và chất lượng hiển thị (mức v1)

- Nút có kích thước tối thiểu 160×48 trên GameScreen; nút điều khiển đánh giá 100×40; văn bản tương phản cao trên nền tối (`TEXT_COLOR`/`CAPTION_COLOR`); không dùng màu làm dấu hiệu duy nhất.
- Không yêu cầu điều hướng bàn phím cho nút (Button hiện chỉ chuột); các chức năng xem lại có phím tắt tương đương. Nếu muốn mở rộng accessibility toàn diện, ghi ở câu hỏi mở/P4.
- Văn bản không bị cắt ở kích thước 1280×720; nhãn dài có thể dùng cỡ chữ nhỏ hơn hoặc rút gọn (`Bạn đã đầu hàng` thay vì cả câu) nếu đo thực tế thấy tràn; ưu tiên giữ đủ nghĩa.
- Không thêm hiệu ứng nặng/hoạt ảnh nền phức tạp vào `EvaluationScreen` để tránh giảm FPS; có thể tái dùng chuyển cảnh mờ hiện có của `App.navigate`.

---

## 9. G — Lộ trình triển khai, kiểm thử, QA và nghiệm thu

### 9.1. Tổng quan 4 giai đoạn

| Giai đoạn | Mục tiêu | Phụ thuộc | Sản phẩm chính | Điều kiện thoát |
|---|---|---|---|---|
| **P1 — Khóa Undo hậu ván + Đầu hàng + lưu trữ** | Luật terminal đúng, đầu hàng hoạt động và bền qua save | Không (nền hiện tại) | Sửa `board.py`, `gameScreen.py`, `flow.py`, `settings.py` (nhãn/nút), cập nhật/thêm test `smoke_test.py` | Test Undo cũ được cập nhật + test mới A/B xanh; toàn bộ smoke xanh; chưa cần Evaluation. |
| **P2 — Lõi đánh giá & điểm số** | Snapshot, phát lại, mô hình điểm, fallback, async/cache | P1 (metadata đầu hàng để dựng khung kết quả); có thể phát triển song song một phần nếu chốt schema snapshot trước | `gameEvaluation.py`, test thuần cho C/D (frames, điểm, bất biến, async/cache) | Ví dụ số khớp tuyệt đối; property/invariant test xanh; không import pygame/UI; smoke xanh. |
| **P3 — `EvaluationScreen` & tích hợp UI/điều hướng** | Người dùng mở/xem/đóng đánh giá an toàn | P1 + P2 | `evaluationScreen.py`; sửa `states.py`, `app.py`, `flow.py`, `gameScreen.py`, `settings.py`; test UI/luồng; QA tay | Màn đánh giá tạo sẵn hoạt động; trạng thái nút/điều hướng/read-only đúng; hồi quy Story xanh; QA 1280×720 đạt. |
| **P4 — Gia cố phát hành (và Story đánh giá nếu được duyệt riêng)** | Ổn định, hiệu năng, tùy chọn mở rộng | P1–P3 | Hồ sơ hiệu năng, rà soát i18n/layout, tài liệu; tùy chọn adapter Story được phê duyệt | Checklist phát hành xanh; không mở khóa phạm vi v1 ngoài duyệt. |

- **Không bắt buộc làm P4 mới phát hành v1.** Sau P3, tính năng A–F đã đủ điều kiện phát hành; P4 là giai đoạn ổn định hóa và quyết định phạm vi mở rộng.
- Mỗi giai đoạn là một đơn vị có thể kiểm thử độc lập; không triển khai nửa vời UI trước khi P2 có bất biến điểm. P1 có thể phát hành riêng như bản vá luật chơi nếu muốn.

### 9.2. Chi tiết P1 — Khóa Undo, Đầu hàng, tương thích save

**Công việc:**

1. `Board`: thêm `end_reason`, `resigned_by`; cập nhật `reset()`, `undo()` khóa terminal, `_update_status()`, `place()` (không tự đặt lại metadata khi terminal), `resign(loser)`, `to_state()`/`load_state()` chuẩn hóa save cũ; giữ `status` hiện có.
2. `GameScreen`: `status_label` unicode; thêm hai nút Đầu hàng/Đánh giá (P1 có thể thêm nút Đầu hàng và chỗ cho Đánh giá disabled, hoặc chỉ Đầu hàng nếu muốn phát hành P1 độc lập); `arrange()`; `undo()` chặn terminal sớm; `after_move()` đồng bộ trạng thái nút/phản ứng/nhãn đầu hàng; `resign_allowed/request_resign/resign`; cập nhật danh sách nút chuyển tiếp lượt AI; `handle_event`.
3. `GameFlow`: `confirm_resign()`; `undo()` giữ ủy quyền; bảo đảm leave/save flow không đổi.
4. `settings.py`: kích thước/màu/vị trí nút mới, hằng nhãn nếu theo quy ước repo.
5. `smoke_test.py`: viết lại 4 nhóm test terminal Undo cũ; thêm test A/B; test save cũ/mới.

**Rủi ro & giảm thiểu P1:**

| Rủi ro | Tác động | Giảm thiểu |
|---|---|---|
| Test cũ khẳng định Undo được sau thắng/hòa sẽ đỏ | Chặn CI tinh thần (smoke) | Chủ động sửa kỳ vọng theo luật mới, không nới lỏng test khác; ghi chú rõ trong commit/PR. |
| Khóa `Board.undo()` ảnh hưởng StoryBattle hoặc đường khác | Hồi quy Story | Rà soát mọi lời gọi `.undo(`; chạy toàn bộ nhóm Story trong smoke; nếu Story cần xóa quân sau kết thúc thì dùng API chuyên biệt hiện có (`reset`/`clear_stones`), không nới khóa terminal. |
| `to_state()` thêm khóa làm vỡ test so sánh dict hoặc save cũ | Test đỏ, save lỗi | Chỉ ghi khóa mới khi có giá trị (ván đang chơi giữ nguyên cấu trúc cũ); `load_state` bỏ qua khóa thiếu/lạ; bổ sung test save cũ không có metadata. |
| Save đầu hàng hỏng lại bị tô `win_cells` | Hiển thị sai tuyến thắng | Nhánh resign không gọi `_win_run`; test trường hợp bàn có tình cờ chuỗi 5 nhưng lý do là đầu hàng. |
| Nút mới đè bàn/cột phải ở 1280×720 | Giảm UX | Dùng vị trí đáy trái/phải đã tính; test hình học rect không giao nhau; QA ảnh chụp màn hình. |
| Trạng thái nút lệch sau Undo/Rematch/nạp save | Người dùng bấm nhầm hoặc không mở được đánh giá | Đồng bộ duy nhất trong `after_move()` từ dữ liệu chuẩn; test tổ hợp trạng thái. |

### 9.3. Chi tiết P2 — Lõi đánh giá và điểm số

**Công việc:**

1. `gameEvaluation.py`: dataclass bất biến; hàm định dạng/kẹp/làm tròn; heuristic dự phòng; cổng `PositionEvaluator` và adapter; dựng snapshot/frames từ state; công thức `q/Q/R/S`; kiểm tra trọng số; dịch vụ async + token + cache LRU + đóng.
2. Test thuần trong `smoke_test.py` (hoặc tệp test thuần được smoke gọi, nhưng để đơn giản nên đặt trong `smoke_test.py`): frames từ moves cho ván thường/đầu hàng/0 nước; terminal ép điểm; ví dụ số; bất biến D; lỗi evaluator/fallback; async/cache/cancel; xác định.
3. Không đưa bất kỳ mã pygame/UI nào vào `gameEvaluation.py`; không đọc checkpoint bảo vệ; không cần khởi tạo AI thật trong test.

**Rủi ro & giảm thiểu P2:**

| Rủi ro | Tác động | Giảm thiểu |
|---|---|---|
| Sai quy ước góc nhìn X/O hoặc quên đổi dấu | Điểm sai dấu, vi phạm zero-sum | Viết test bảng chân trị trước; adapter là nơi duy nhất đổi dấu; property test `E_X + E_O = 0`. |
| Làm tròn hai lần hoặc banker's rounding | Lệch 1 điểm, tổng khác 0 | Giữ phân số tới cuối; hàm round half-away riêng có test `±2,5`; chỉ một lần làm tròn `S`; `E_O = -S`. |
| Ván hòa/đầu hàng méo công thức | Tranh chấp điểm, đảo dấu người thắng | Chốt bảng D5–D8 và ví dụ; test `Q` cực đại khi đầu hàng vẫn không đảo dấu; test 0 nước. |
| Bộ ước lượng ngoài ném lỗi/treo/không thread-safe | Crash UI hoặc treo ứng dụng | Gọi trên worker riêng, bọc try từng khung, fallback; không chờ ở UI; token bỏ kết quả muộn; một worker; đóng worker khi thoát. |
| Dùng chung bàn sống hoặc cache lẫn evaluator/trọng số | Rò rỉ dữ liệu, kết quả lẫn giữa ván | Snapshot bất biến, không tham chiếu Board; khóa cache gồm luật/phiên bản evaluator; không cache `S`; test D12/D13. |
| Determinism bị phá bởi thứ tự hoàn tất | Kết quả đổi giữa các lần mở | Gán kết quả theo chỉ số khung; không dùng random/clock trong công thức; test chạy lặp. |
| Công thức phức tạp gây khó bảo trì | Lỗi tương lai | Hàm nhỏ tách biệt (frames, estimate, quality, final); docstring công thức; test ví dụ số cố định. |

### 9.4. Chi tiết P3 — Màn đánh giá và tích hợp

**Công việc:**

1. `states.py`: thêm `ScreenState.EVALUATION`.
2. `evaluationScreen.py`: `EvaluationScreen(Screen)`; layout vùng; vẽ bàn từ frame; timeline; các nút; phím; tự phát; hiển thị loading/fallback; callback đóng.
3. `flow.py`: sở hữu `EvaluationService`, `current evaluation`, `request_evaluation`, `close_evaluation`; reset khi new_game/continue/rời ván; `confirm_resign` đã có từ P1.
4. `app.py`: tạo sẵn `EvaluationScreen`; dict `screens`; `navigate()` chuẩn bị snapshot; `handle_event`/`handle_key` Esc/E/Ctrl+...; QUIT từ Evaluation qua leave guard; đóng dịch vụ khi thoát; không gọi `advance_inference` ngoài GAME.
5. `gameScreen.py`: nút Đánh giá, nhãn/trạng thái, API snapshot cho flow; đảm bảo handle_event lượt AI không lọt nút mới.
6. `settings.py`: hằng bố cục/màu/typography/autoplay của Evaluation.
7. `smoke_test.py`: test màn hình, điều hướng, bố cục, sự kiện, async/fallback với App headless; QA tay.

**Rủi ro & giảm thiểu P3:**

| Rủi ro | Tác động | Giảm thiểu |
|---|---|---|
| `App.handle_key` xử lý phím khi ở Evaluation rơi vào nhánh `in_game()`/Settings | Ctrl+S mở dialog Save hoặc Ctrl+Z lọt vào ván | Thêm nhánh trạng thái rõ ràng; sửa `handle_key`/`in_game` hoặc điều kiện save/undo chỉ `GAME`; test Ctrl+S/Z/click ở Evaluation. |
| Quên xử lý QUIT ở Evaluation | Mất ván chưa lưu hoặc thoát ngay không hỏi | `handle_event(QUIT)` đưa Evaluation vào leave guard; test với flow quit spy; QA tay. |
| Màn được tạo lại hoặc dùng cờ boolean | Vi phạm kiến trúc, rò rỉ worker | `EvaluationScreen` tạo một lần trong `App.screens`; `show_snapshot` chỉ nạp lại; test `id` object không đổi qua nhiều lần mở. |
| Kết quả nền cũ ghi đè sau khi mở ván khác | Hiển thị điểm sai ván | Epoch/token trong mọi kết quả; bỏ kết quả sai epoch; hủy khi rời; test mở → đóng → ván mới → mở. |
| Rò rỉ sự kiện click bàn hoặc màn cũ | Sửa ván khi đang xem | Evaluation không gọi Board thật; event chỉ xử lý nút/timeline/phím; test bàn gốc bất biến sau click loạn. |
| Layout tràn/che ở 1280×720 hoặc fullscreen | UX hỏng | Dùng hằng + công thức từ mép; `_laid_out_size=None` khi mở; test hình học rect; QA ảnh chụp; kiểm tra chuỗi dài. |
| Phím Esc/phím mũi tên vừa xử lý ở App vừa Screen → nhảy đôi | Điều hướng sai | Một chủ sở hữu cho mỗi phím; test số bước thay đổi đúng 1. |
| Nạp snapshot từ save cũ thiếu metadata | Crash khi đánh giá | Dùng đúng pipeline chuẩn hóa của `Board.load_state()`; snapshot chỉ đọc dữ liệu đã chuẩn hóa; test save cũ. |
| Story bị ảnh hưởng bởi enum trạng thái/ESC | Hỏng luồng Story | Không thêm nhánh Story vào Evaluation; chạy toàn bộ test Story; QA nhanh Story hub/game. |

### 9.5. Chi tiết P4 — Gia cố phát hành và mở rộng có kiểm soát

**Công việc bắt buộc cho phát hành ổn định:**

1. Đo hiệu năng thực tế với ván tối đa 225 nước và bộ ước lượng thật (nếu đã tích hợp) hoặc fallback; xác nhận UI không giật, thời gian dựng khung nhỏ, bộ nhớ cache ổn định.
2. Rà soát toàn bộ chuỗi tiếng Việt trên font unicode ở 1280×720 và fullscreen; rà soát giới hạn độ dài/trạng thái nút.
3. Rà soát tài liệu (README/AGENTS không tự ý sửa trong phạm vi này; chỉ đề xuất cập nhật ở việc khác nếu được yêu cầu).
4. Chạy lại smoke nhiều lần, kiểm tra với save cũ (tạo fixture tạm) và save mới, Story toàn bộ.
5. Cân nhắc bổ sung hướng dẫn người dùng ngắn (nếu dự án có tài liệu người dùng) về luật khóa Undo, đầu hàng và điểm đánh giá.

**Tùy chọn mở rộng (chỉ làm khi được duyệt rõ ràng):**

- **Đánh giá Story Mode:** cần adapter riêng cho `StoryBattle`/kịch bản; không tái dùng máy móc mô hình ván cờ 5 quân vì Story có HP, item, kịch bản, checkpoint, nhánh kết thúc. Nếu làm, phải giữ `STORY_GAME`/`STORY_SCENE` riêng hoặc thêm state mới có kiểm soát, không đụng `flow.session`.
- **Bộ ước lượng mạnh hơn từ kế hoạch AI:** tích hợp qua `PositionEvaluator` với adapter chuẩn hóa góc nhìn; benchmark thời gian/khung; không làm chậm mở màn hoặc chặn UI. Không đọc/sửa `docs/AI_UPGRADE_PLAN.md` trong phạm vi tài liệu này.
- **Lưu lịch sử đánh giá/xếp hạng nhiều ván:** ngoài phạm vi v1; nếu làm cần thiết kế lưu trữ riêng, không nhét vào save hiện tại nếu chưa có migration.

**Rủi ro P4:** thay đổi phạm vi (scope creep) làm trễ phát hành; giảm thiểu bằng cổng duyệt rõ ràng, mặc định chỉ gia cố/QA. Rủi ro thay đổi checkpoint/bộ ước lượng ngoài phạm vi làm hỏng kết quả; giảm thiểu bằng fallback, test spy và không sửa tệp checkpoint trong repo này.

### 9.6. Kế hoạch bổ sung `src/smoke_test.py`

#### 9.6.1. Các test hiện có phải sửa (bắt buộc)

| Vị trí/hành vi trong `smoke_test.py` | Sửa thành |
|---|---|
| Nhóm SELF_PLAY thắng chuỗi rồi Undo (khoảng giữa mục Luật chơi/self-play) | Sau khi ván terminal: Undo button disabled; `game.undo()`/`flow.undo()` trả `False`; `board.moves`, `status`, `win_cells`, `grid` giữ nguyên; gọi lại nhiều lần vẫn không đổi; session không nhận thêm lần ghi `.tmp`. |
| Nhóm SELF_PLAY hòa rồi Undo | Tương tự: hòa là terminal, Undo bị khóa; `status` vẫn `draw`. |
| Nhóm COMPUTER X thắng rồi Undo | Undo bị khóa; trạng thái X thắng và phản ứng bot `player_win` giữ nguyên. |
| Nhóm COMPUTER O thắng rồi Undo | Undo bị khóa; trạng thái O thắng và phản ứng bot `bot_win` giữ nguyên. |
| Các test Undo trước terminal (self-play; COMPUTER cặp X+O; COMPUTER khi AI đang suy luận) | **Giữ nguyên kỳ vọng**; nếu cần chỉ cập nhật vị trí click do nút mới (không đổi vị trí nút cũ). |
| Test duyệt/tìm nút/sprites hoặc so sánh dict state chính xác | Cập nhật để chấp nhận 2 nút mới và các khóa metadata mới (hoặc giữ cấu trúc cũ khi ván chơi nếu chọn bỏ khóa `None`). |
| Test hồi quy Story và các nhóm khác | Không đổi kỳ vọng; chạy lại toàn bộ để xác nhận khóa `Board.undo()` không ảnh hưởng. |

#### 9.6.2. Test mới theo A–F (đề xuất tên nhóm)

| Nhóm | Kịch bản/assert chính |
|---|---|
| **A — Board** | Với cả `x_wins`, `o_wins`, `draw` và resign tạo qua API: lưu ảnh chụp state trước, gọi `Board.undo()` → `None`, ảnh chụp sau bằng trước. Bàn `playing` có nước → undo vẫn trả tuple và cập nhật đúng. Bàn rỗng → `None`. |
| **A — Game/Flow** | Terminal mọi đường (place thắng/hòa, resign, load save terminal): `undo_button.enabled is False`; `game.undo()` `False`; `flow.undo()` `False`; `flow.after_move`/session dirty không đổi so với trước khi gọi. Ctrl+Z mô phỏng qua `App.handle_key` ở GAME terminal không đổi gì. |
| **A — Hồi quy trước terminal** | Chạy lại kịch bản self-play undo 1 nước; COMPUTER undo cặp; COMPUTER undo khi inference đang chờ (dùng FakeOpponent/AI worker giả hoặc cơ chế test hiện có) và xác nhận kết quả AI đến muộn bị bỏ. |
| **A — Reset metadata** | Sau undo hợp lệ từ thế chưa terminal (metadata vốn đã `None`), `end_reason`/`resigned_by` vẫn `None`; sau rematch/new_game/load ván mới cũng `None`. |
| **B — Board.resign** | Từ chối bàn terminal; từ chối player không hợp lệ; từ chối loser không phải current_player nếu triển khai theo quy tắc đó; chấp nhận X/O đúng lượt; `status` là bên đối diện thắng; `end_reason="resign"`; `resigned_by` đúng; `win_cells=[]`; `last_move` giữ nguyên; `current_player` giữ nguyên; không gọi `on_move`; gọi lần 2 trả `False` không đổi. |
| **B — SELF_PLAY UX/luồng** | X tới lượt: `resign_allowed`; click nút mở dialog đúng tiêu đề; bấm `Hủy`/Esc đóng, state/status/session y nguyên; mở lại, bấm `Đầu hàng`: status/metadata/nhãn đúng; Undo mờ; Evaluation (nếu P3) bật; `.tmp` được tạo/cập nhật như `after_move`. Lặp lại cho O tới lượt. |
| **B — COMPUTER** | Lượt X: cho phép, xác nhận thành công → X thua (`o_wins`, `resigned_by=X`); inference không còn chạy và kết quả AI giả đến muộn không đặt quân. Lượt AI (`current_player=O`, kể cả đang inference): nút Đầu hàng mờ; gọi thẳng `request_resign()` trả `False`, không dialog, state/session không đổi; AI vẫn đi bình thường. Sau terminal: `request_resign()` trả `False`. Không có test nào cho AI tự gọi resign. |
| **B — Save** | Save sau thắng/hòa/đầu hàng; nạp lại qua `Session.load` (bằng store tạm) kiểm tra `status`, `end_reason`, `resigned_by`, `win_cells`, `moves`, `mode`; ván đầu hàng không có `win_cells`; save cũ thiếu khóa vẫn nạp và `end_reason` suy luận đúng cho thắng/hòa/đang chơi; save hỏng metadata resignation được chuẩn hóa an toàn; mở save terminal Undo vẫn khóa. |
| **C — Availability/Architecture** | `ScreenState.EVALUATION` tồn tại; `App.screens[EVALUATION]` là `EvaluationScreen` tạo sẵn; cùng object id qua nhiều lần mở; `request_evaluation()` `False` khi chưa terminal/đang dialog/không ở GAME; `True` khi terminal; sau mở, `App.state==EVALUATION`, `App.dialog is None`; back/Esc về GAME, board/session/dirty không đổi. |
| **C — Đọc-only** | Trong Evaluation gọi thử các phím Ctrl+Z/Ctrl+S/Ctrl+Shift+S và click bàn: không đổi `board.moves/status/grid`, không mở dialog Save, không ghi store; `GameScreen` không được gọi `advance_inference`. Mở đánh giá từ save terminal hoạt động; save đang chơi không mở được. |
| **C — Story isolation** | Các test Story hiện hữu vẫn xanh; thêm assert Story screens không dùng `ScreenState.EVALUATION`, không tạo file SaveStore ngoài temp; `Board.undo()` khóa terminal không làm Story battle hỏng (các test engine hiện có bao phủ). |
| **D — Frames** | Dựng frames từ ván 3 nước: độ dài 4, toạ độ/last_move/current_player đúng; ván thắng chuỗi: frame cuối terminal, `win_cells` đúng; hòa: frame cuối `terminal=True`, `win_cells=[]`; đầu hàng 0 nước: chỉ frame 0 + result frame; đầu hàng sau 2 nước: frames 0..2 không terminal + result frame; `end_reason` đúng; không tham chiếu list sống. |
| **D — Điểm** | Test trực tiếp hàm round (gồm `±2,5`, `0`), clamp; ví dụ 1 cho `S=+67` (E `+67/-67`), ví dụ 2 cho `+66/-66`, ví dụ 3 cho `-65/+65`, ví dụ hòa cho kết quả số học đúng; `R/Q/S` đều biên; property D1–D14; evaluator giả trả `+1/-1/0/1.5/-1.5/NaN/None/raise`; heuristic fallback xác định; terminal không gọi evaluator; `w_R>w_Q` không đảo dấu; trọng số lỗi rơi về mặc định. |
| **D — Async/Cache** | Với evaluator giả đếm lời gọi (không dùng AI thật): mỗi khung thường gọi đúng một lần; cache hit giữa hai lần mở cùng thế cờ; đổi luật/evaluator không dùng nhầm cache; cancel/token cũ không ghi đè snapshot mới; service.close() không treo; lỗi từng khung không lan; kết quả độc lập thứ tự xử lý (nếu test được bằng evaluator giả có trì hoãn có kiểm soát, tránh test flaky bằng chờ mỏi). |
| **E — Kiến trúc/Layout** | `EvaluationScreen` là lớp con trực tiếp của `Screen`; `Board`/`Dialog` không có lớp con mới; `EvaluationScreen` không nằm trong `Dialog`; rect các nút mới và cũ trên `GameScreen` không giao nhau, nằm trong cửa sổ 1280×720, không giao rect bàn; rect các vùng Evaluation không tràn cửa sổ; `_laid_out_size` được reset khi show snapshot. |
| **F — Tương tác** | Hàm/mô phỏng bấm nút Đầu/Trước/Sau/Cuối và phím mũi tên/Home/End: chỉ số luôn trong `[0, M]`, mỗi lần một bước, biên vô hiệu; click timeline tại nhiều vị trí ánh xạ đúng và kẹp biên; auto phát với đồng hồ giả tiến đúng nhịp, dừng ở cuối, dừng khi thao tác thủ công; nút `Tự phát` đổi nhãn; `M=0` (đầu hàng ngay) xử lý an toàn; nhãn tiếng Việt có dấu được tạo không lỗi font. |
| **F — Trở về** | Sau khi điều hướng loanh quanh các khung rồi `Quay lại ván`/Esc: `App.state==GAME`, `board` gốc y hệt trước khi mở; nhãn trạng thái, trạng thái nút không đổi; `evaluation snapshot` bị hủy/bỏ token; mở lại lần 2 vẫn dùng cùng thẻ màn nhưng dữ liệu được nạp mới. |

#### 9.6.3. Nguyên tắc test

- Không phụ thuộc checkpoint thật `caro_model.pth`/`vncaromodel.pth`/`caro-ai-item-v1.pt` cho test đánh giá; dùng evaluator giả/fallback để chạy nhanh, xác định, không cần GPU.
- Không ghi vào `user_data/` thật; tiếp tục dùng `SaveStore(<temp dir>)`, `config.use_file(<temp>)`, các hook `use_file()` sẵn có.
- Không dùng `sleep` dài/không xác định; các tương tác AI/async dùng cơ chế chờ có giới hạn như test hiện tại hoặc service giả đồng bộ.
- Mọi test UI chạy headless không cần display; dùng `pygame.event.Event`/`press`/`click` hiện có.

### 9.7. Kiểm thử tay (manual QA) — checklist

| Mã | Các bước | Kỳ vọng |
|---|---|---|
| **Q1** | Chạy `python src/main.py`, cửa sổ 1280×720; New Game → Local PvP → luật Normal. Quan sát bố cục. | Nút Đầu hàng (đáy trái) và Đánh giá (đáy phải) hiển thị tiếng Việt có dấu, không đè nút Home/Settings/bàn/cột phải; Đánh giá mờ; Đầu hàng bật; Undo mờ khi chưa đi. |
| **Q2** | Chơi vài nước; bấm Đầu hàng, chọn Hủy (và thử lại bằng Esc); rồi mở lại, bấm Đầu hàng xác nhận. | Hủy/Esc không đổi bàn, lượt, nhãn, nút. Xác nhận: nhãn `O thắng (X đầu hàng)` (hoặc `X thắng (O đầu hàng)` nếu O kết thúc), Đầu hàng+Undo mờ, Đánh giá sáng; nước cuối không bị xóa; Ctrl+Z không có tác dụng. |
| **Q3** | Với ván SELF_PLAY trên, bấm Đánh giá → xem khung cuối → Đầu → phát từng bước → Cuối → bật Tự phát → thao tác tay → Esc. | Mở ở khung cuối; điểm/kết quả hiển thị dần hoặc ngay; timeline/nút/phím đúng; tự phát dừng khi chạm cuối/thao tác tay; quay lại GAME nguyên trạng, Đánh giá vẫn mở lại được. |
| **Q4** | Tạo ván COMPUTER (Vs AI): ngay sau nước X, khi AI đang suy luận, thử bấm Đầu hàng và Đánh giá; chờ AI đi xong; đến lượt X bấm Đầu hàng → xác nhận. | Trong lượt AI cả hai nút mờ, click không mở dialog/không chuyển màn; AI vẫn đi xong. Lượt X đầu hàng thành công: `Bạn đã đầu hàng — AI thắng`; AI không đi thêm; Đánh giá hoạt động. |
| **Q5** | Chơi kết thúc bằng chuỗi thắng ở cả luật Normal và Vietnamese (có thể dùng bàn nhỏ/nước nhanh); thử Undo sau khi thắng; mở đánh giá. | Undo mờ và Ctrl+Z không đổi gì; tuyến thắng xanh đúng trên bàn gốc và bàn đánh giá; outcome ghi đúng loại chuỗi hợp lệ; điểm hiển thị đối kháng. |
| **Q6** | Dùng save fixture (tạm, không đụng save thật) cho ván hòa bàn đầy, ván thắng cũ thiếu metadata, ván đầu hàng mới; Continue lần lượt. | Mở đúng trạng thái; Undo mờ; Đánh giá sáng; ván cũ thiếu metadata vẫn hiển thị đúng; ván đầu hàng không có tuyến xanh giả; Ctrl+Z vô hiệu. |
| **Q7** | Trong màn đánh giá: thử Ctrl+Z, Ctrl+S, Ctrl+Shift+S, click vào bàn cờ, click ngoài vùng; đóng cửa sổ bằng nút X; thử Cancel/No/Yes ở leave guard (dùng ván chưa lưu). | Phím/click không đổi ván, không mở Save; đóng cửa sổ hiện đúng hộp thoại rời ván; Cancel ở lại Evaluation; Yes/No xử lý đúng như ở GAME. |
| **Q8** | Trong màn đánh giá: F11 fullscreen rồi quay lại cửa sổ; thử với ván dài (gần đầy bàn nếu có fixture) và ván 0 nước đầu hàng. | Bố cục không tràn/không đè ở 1280×720 và fullscreen; timeline/controls hoạt động với ván dài; ván 0 nước hiển thị khung ban đầu + kết quả, không crash, nút điều hướng hợp lý. |
| **Q9** | Chạy tình huống fallback: dùng cấu hình/test tiêm evaluator lỗi hoặc tạm chạy bản build không có bộ ước lượng ngoài (không đổi/xóa checkpoint được bảo vệ); mở đánh giá. | Vẫn mở, hiện chữ "Đang đánh giá…" rồi điểm dự phòng; có ghi chú fallback; không stack trace, không treo, mở lại vẫn ổn định. |
| **Q10** | Chơi nhanh một phần Story Mode (vào hub, một battle/đoạn hội thoại, Esc). | Không xuất hiện nút Đầu hàng/Đánh giá mới; Esc hoạt động như cũ; không tạo save cổ điển; không lỗi font/tiếng Việt. |
| **Q11** | Đổi username có dấu tiếng Việt (nếu có trong Story) và kiểm tra các chuỗi mới trên màn hình. | Không ô vuông/mất dấu ở nút, dialog, nhãn trạng thái, panel đánh giá. |

- QA nên chụp ảnh màn hình 1280×720 cho các trạng thái: ván đang chơi có nút mới; dialog xác nhận; ván vừa đầu hàng; Evaluation khung cuối thắng; Evaluation khung đầu; Evaluation đang tính/fallback; nếu repo có thư mục `docs/screenshots` có thể lưu ảnh minh họa khi triển khai (không bắt buộc trong bước tài liệu này).

### 9.8. Tiêu chí nghiệm thu (Definition of Done)

| Mã | Tiêu chí | Cách xác nhận |
|---|---|---|
| **AC-A** | Không còn bất kỳ đường nào hoàn tác được ván đã kết thúc bằng chuỗi, hòa hoặc đầu hàng (nút, Ctrl+Z, `GameScreen.undo`, `GameFlow.undo`, save terminal); Undo trước terminal giữ nguyên, kể cả cặp nước COMPUTER và khi AI đang suy luận. | Test A + hồi quy cũ xanh; QA Q2/Q5/Q6. |
| **AC-B** | Đầu hàng đúng người/đúng lượt theo cả hai mode; SELF_PLAY cả người đang tới lượt; COMPUTER chỉ X ở lượt X, AI không bao giờ, lượt AI bị vô hiệu và callback từ chối; có xác nhận/Hủy; hủy inference; metadata + status + save cũ/mới tương thích; đánh giá khả dụng sau đầu hàng. | Test B + save tests + QA Q2/Q3/Q4/Q6. |
| **AC-C** | Chỉ ván terminal cổ điển mở được `EvaluationScreen`; màn là một object tạo sẵn, chuyển bằng `ScreenState.EVALUATION`; phát lại read-only có điều hướng; quay lại `GAME` không đổi ván/session; không gọi AI khi ở Evaluation; save terminal nạp được mở được; Story hoàn toàn không bị ảnh hưởng; không lưu dữ liệu đánh giá vào save/session/store. | Test C + QA Q3/Q7/Q10. |
| **AC-D** | Điểm luôn là số nguyên `[-100,+100]`; `E_X+E_O=0`; đổi góc nhìn đổi dấu; làm tròn half-away một lần; kết quả thắng/hòa/đầu hàng đúng bảng; trọng số mặc định hợp lệ và bảo toàn dấu người thắng; fallback/xác định/cache/cancel/async đúng; các ví dụ số cho kết quả như tài liệu. | Test D + property tests; QA Q8/Q9. |
| **AC-E** | Kiến trúc đúng: 2 mô-đun mới camelCase; không thêm lớp con cho Board/Dialog/EvaluationScreen; màn tạo sẵn; settings chứa tham số; asset/font đúng quy ước; save tương thích; không sửa tệp cấm/không đọc ghi kế hoạch anh em; bố cục 1280×720 không chồng lấn. | Rà soát mã + test E + QA Q1. |
| **AC-F** | UX hoàn chỉnh: trạng thái nút rõ; xác nhận đầu hàng đúng văn bản; nhãn/trạng thái tiếng Việt có dấu đúng font; màn đánh giá có outcome, điểm, thế cờ, timeline, điều khiển chuột/phím, tự phát, loading/fallback; luồng trở về/đóng ứng dụng an toàn. | QA Q1–Q11 + test F. |
| **AC-G** | `python src/smoke_test.py` chạy xanh toàn bộ (gồm Story) sau từng giai đoạn; các assert cũ mâu thuẫn được cập nhật có chủ đích; test mới bao phủ A–F; QA tay ký xác nhận; không có lỗi console/exception khi dùng bình thường. | Chạy lệnh smoke; biên bản QA. |

### 9.9. Rủi ro tổng hợp và biện pháp

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| Thay đổi luật Undo làm người dùng bỡ ngỡ hoặc test cũ hiểu nhầm | Trung bình | Thông báo qua trạng thái nút mờ + ghi chú phát hành; test cập nhật rõ ràng; không giữ hành vi cũ nửa vời. |
| Công thức điểm bị hiểu sai (nhất là góc nhìn O, hòa, đầu hàng) | Cao | Tài liệu bảng công thức + ví dụ số + test D1–D14; một nguồn tính canon duy nhất; không round hai bên. |
| Bộ ước lượng ngoài lỗi/không có/không tương thích | Trung bình | Cổng adapter, fallback heuristic đầy đủ, test bơm lỗi; không phụ thuộc checkpoint trong test. |
| Đồng bộ nút/AI worker gây race (đầu hàng khi AI trả kết quả, rời màn khi đang tính) | Cao | Hủy + token/epoch + kiểm tra lại tiền điều kiện; worker riêng; test kết quả muộn; không thao tác UI từ thread nền. |
| Rò rỉ trạng thái giữa ván đánh giá và ván chơi | Cao | Snapshot bất biến; `EvaluationScreen` không chạm session/Board; phím Save/Undo bị chặn ở Evaluation; test C/F. |
| Bố cục tràn ở cửa sổ nhỏ/fullscreen/chuỗi dài | Trung bình | Hằng layout + kiểm tra 1280×720 & fullscreen; `_laid_out_size=None`; QA ảnh; thông báo giới hạn kích thước tối thiểu nếu cần. |
| Save cũ/hỏng metadata gây crash | Trung bình | Chuẩn hóa thủ công, test save cũ và dữ liệu hỏng; không bịa tuyến thắng; log cảnh báo. |
| Tăng độ phức tạp vượt KISS | Trung bình | Chỉ 2 mô-đun mới, tái dùng Button/Label/Dialog/Screen/SaveStore; không thêm hệ plugin; P4 không bắt buộc. |
| Story hồi quy do enum/Board | Trung bình | Không nhánh Story vào Evaluation; chạy toàn bộ smoke Story sau P1 và P3; QA Q10. |

### 9.10. Câu hỏi mở cần chốt trước khi triển khai chi tiết

| # | Câu hỏi | Đề xuất mặc định trong tài liệu | Ảnh hưởng nếu đổi |
|---|---|---|---|
| 1 | Điểm ván hòa nên luôn `0/0` hay vẫn cộng thành phần chất lượng `w_Q·Q`? | Giữ công thức thống nhất: kết quả hòa `R=0`, `S=round(w_Q·Q)`; có thể ra `0` hoặc vài điểm nghiêng bên chơi tốt hơn. | Nếu muốn hòa luôn `0/0`, đặt cờ chính sách hoặc `w_Q` áp dụng riêng; đơn giản nhất ép `S=0` khi `draw` và hiển thị `Q` riêng. Cần chốt với sản phẩm. |
| 2 | `w_R/w_Q` mặc định và ngưỡng `w_R > w_Q` có được giữ cố định? | `0,65/0,35`; luôn kiểm tra `w_R > w_Q`. | Đổi trọng số chỉ cần sửa `settings.py`; nếu vi phạm `w_R > w_Q` sẽ phá bất biến dấu người thắng, cần chặn/validate. |
| 3 | Có cần phím tắt cho Đầu hàng không? | Không; chỉ nút + xác nhận. | Có thể thêm phím nhưng phải luôn qua dialog và tránh xung đột. |
| 4 | Có giữ `E` làm phím mở Đánh giá không, hay chỉ dùng chuột? | Có `E` khi ván terminal, không xung đột phím hiện tại. | Dễ bỏ nếu người dùng thấy bất ngờ. |
| 5 | Nhãn nút mới nên tiếng Việt (`Đầu hàng`, `Đánh giá`) hay tiếng Anh đồng bộ các nút cũ (`Save`, `Undo`, `Rematch`)? | Tiếng Việt có dấu cho tính năng mới; các nút cũ giữ nguyên trong v1. | Nếu muốn đồng nhất toàn bộ, cần đợt i18n riêng và rà soát test chuỗi cũ. |
| 6 | Trạng thái sau đầu hàng nên tiếng Việt hay tiếng Anh (`"Bạn đã đầu hàng — AI thắng"` vs `"You resigned"`)? | Tiếng Việt cho trạng thái đầu hàng mới; trạng thái cũ giữ nguyên. | Chỉ ảnh hưởng chuỗi hiển thị và font `status_label`. |
| 7 | Bộ ước lượng thật (từ hướng nâng cấp AI) có sẵn hợp đồng fixed-X chưa, hay phải adapter đổi dấu từ side-to-move? | `gameEvaluation` nhận fixed-X; adapter chịu trách nhiệm đổi dấu và được test riêng khi tích hợp. | Nếu chưa có, fallback heuristic đủ cho v1; tích hợp sau không đổi lõi. |
| 8 | Có cần timeout cứng cho evaluator để tránh treo vĩnh viễn không? | Không dùng timeout kill thread trong v1; worker riêng + cancel/token + fallback lỗi; UI không chờ. | Nếu backend có nguy cơ treo cao, cân nhắc tiến trình/worker có giới hạn hoặc bỏ gọi evaluator sau cờ lỗi — thiết kế bổ sung. |
| 9 | Có triển khai đánh giá Story trong P4 không? | Không mặc định; chỉ làm khi có yêu cầu và adapter riêng. | Mở rộng phạm vi đáng kể: HP/item/kịch bản/checkpoint khác hoàn toàn mô hình cờ; cần kế hoạch riêng. |
| 10 | Có cần lưu điểm/lịch sử đánh giá vào đĩa hoặc hiển thị trong Continue không? | Không trong v1; Continue giữ nguyên danh sách save hiện tại; đánh giá tính lại khi mở. | Nếu làm, cần thiết kế migration/lưu trữ riêng và không phá cấu trúc save. |
| 11 | Kích thước cửa sổ nhỏ hơn 1280×720 có cần bố cục đáp ứng đầy đủ không? | Tối ưu và nghiệm thu tại 1280×720 + fullscreen; cửa sổ nhỏ hơn là hạn chế đã biết như các màn hiện tại. | Nếu cần responsive hoàn toàn, tăng đáng kể công layout/test cho mọi màn. |
| 12 | Có cần hỗ trợ bàn phím đầy đủ (focus/Enter) cho Button/Dialog không? | Không trong v1; giữ chuột + Esc như hiện tại; chỉ phím tắt xem lại và `E`. | Nếu cần accessibility toàn diện, nên làm ở hạng mục riêng cho toàn bộ widget. |
| 13 | Thứ tự nút xác nhận/Hủy và màu destructive có khớp `Dialog` hiện tại không? | Dùng đúng cơ chế `Dialog` sẵn có; nếu chưa hỗ trợ màu riêng thì không thêm phức tạp; chữ là tín hiệu chính. | Có thể chỉnh nhẹ UI Dialog nếu cần nhưng phải không tạo lớp con mới. |

---

## 10. Kết luận kế hoạch

- Thiết kế giữ **một nguồn sự thật** cho luật ván (`Board.status` + `end_reason`/`resigned_by`), **một màn chuyên trách** cho đánh giá (`EvaluationScreen` tạo sẵn qua `ScreenState.EVALUATION`) và **một mô hình điểm chuẩn theo X** với bất biến đối kháng tuyệt đối.
- Các thay đổi được chia thành P1 (luật khóa Undo + Đầu hàng + save), P2 (lõi đánh giá/điểm), P3 (UI/điều hướng) và P4 (ổn định/mở rộng tùy chọn), mỗi giai đoạn có cổng kiểm thử rõ ràng và giữ toàn bộ Story Mode cô lập.
- `src/smoke_test.py` là lưới an toàn bắt buộc: các test Undo terminal cũ phải được cập nhật có chủ đích; các test Undo trước terminal, Story và lưu trữ phải tiếp tục xanh. Các câu hỏi sản phẩm còn mở (đặc biệt quy tắc điểm ván hòa và phạm vi P4) được nêu rõ với mặc định đề xuất để chốt trước khi viết mã.

