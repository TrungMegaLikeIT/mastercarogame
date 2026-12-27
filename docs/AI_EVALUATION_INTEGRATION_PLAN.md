# Kế hoạch tích hợp Đánh giá AI và Đánh giá Hậu ván (AI × Game Evaluation)

> **Loại tài liệu:** Thiết kế tích hợp + lộ trình triển khai hợp nhất (chỉ tài liệu, **không kèm/sửa mã nguồn**).
> **Trạng thái:** Đề xuất để chốt trước khi triển khai; phán quyết các điểm mâu thuẫn giữa hai kế hoạch anh em.
> **Mốc khảo sát:** nhánh `tuan5`, HEAD `0ca09eb`; Python 3.14 + `pygame-ce`; chạy `python src/main.py` từ gốc repo; kiểm thử hồi quy `python src/smoke_test.py`.
> **Tài liệu đầu vào (không sửa trong bước này):**
> - `docs/AI_UPGRADE_PLAN.md` — gọi tắt **AI** (kế hoạch nâng cấp AI Classic & Story).
> - `docs/POSTGAME_EVALUATION_PLAN.md` — gọi tắt **PG** (kế hoạch khóa Undo, Đầu hàng, Đánh giá hậu ván).
> **Không được sửa:** mã nguồn, `AGENTS.md`, `caro-ai-item-v1.pt`, `kich_ban_storymode_day_du.docx`, `docs/AI_ITEM_TRAINING_PLAN.md`, **AI** và **PG**.
> **Phạm vi v1:** đánh giá hậu ván và đầu hàng cho lối chơi cổ điển (`GameScreen`: `PlayMode.SELF_PLAY` và `PlayMode.COMPUTER`, hai luật `normal`/`vietnam`). Đánh giá/Đầu hàng cho Story **để sau**, không làm trong v1.

---

## 1. Phán quyết điều hành

### 1.1 Kết luận tổng quát

Không thể triển khai nguyên văn cả **AI** lẫn **PG** vì hai tài liệu cùng định nghĩa một lớp đánh giá thế cờ, cùng sở hữu heuristic dự phòng, cùng quy đổi điểm về `[-100, 100]`, nhưng lại dùng hai bộ API, hai góc nhìn dấu và hai mục đích khác nhau (AI ra quyết định so với Game Evaluation chấm điểm hậu ván). Nếu ghép máy móc sẽ tạo ra:

1. **Hai nguồn sự thật** cho phép đánh giá thế cờ (`positionEval.py` của AI và `gameEvaluation.py` của PG), dẫn tới kết quả lệch nhau giữa HUD/bot và màn hình đánh giá.
2. **Lẫn thang điểm:** `EvalResult.score` của AI là điểm hỗ trợ ra quyết định (trộn mô hình + chiến thuật), không phải điểm ván `S = w_R·R + w_Q·Q` của PG.
3. **Làm tròn hai lần** nếu AI trả `score` đã nhân 100 rồi PG lại nhân 100/làm tròn lần nữa.
4. **Mơ hồ khi đầu hàng:** AI giả định Game Evaluation tự tạo `TerminalInfo(reason="resign")`, còn PG định nghĩa đầu hàng là hành vi của `Board` với `resigned_by`, `end_reason`, khóa Undo và ảnh hưởng tới `Q`.
5. **Xung đột trạng thái/khóa Undo:** PG khóa Undo khi ván kết thúc; AI lại mô tả `undo()` hủy inference và tăng `history_id`. Cần chỉ rõ đường thoát sớm khi terminal và đường hủy worker khi còn giữa ván.
6. **Xung đột tên và kiến trúc:** AI nói “không thay `ScreenState`”, PG thêm `ScreenState.EVALUATION`; PG đề xuất tiền tố `EVAL_*` nhưng repo đã có `EVAL_LINE_INTERVAL`/`EVAL_SPIKE_THRESHOLD` cho hội thoại bot; cần thống nhất namespace, màn hình tạo sẵn, kế thừa và font Unicode.
7. **Khoảng trống phạm vi:** Story bị hoãn ở PG nhưng AI có hợp đồng đánh giá Story; v1 chỉ Classic; cần chốt fallback khi checkpoint thiếu/lỗi, kiểm thử không cần torch, worker bất đồng bộ tách biệt và tương thích save cũ.

**Phán quyết kiến trúc:** một chiều phụ thuộc, hai tầng rõ ràng:

- `src/positionEval.py` = **nhân ước lượng thế cờ thuần** (kernel): kiểu `PositionState`, protocol `PositionEvaluator`, heuristic dự phòng duy nhất `FallbackEvaluator`/`tacticalClassic`, `terminalClassic`. Chỉ trả **giá trị thô hữu hạn `v ∈ [-1, 1]` theo góc nhìn cố định X** (X luôn dương). Không biết gì về timeline, `P_i`, `Q`, `R`, `S`, UI, save hay Story.
- `src/gameEvaluation.py` = **miền Game Evaluation**: dựng snapshot bất biến, gọi evaluator, kẹp biên và làm tròn **đúng một lần** để ra `P_i`, tính `R`, `Q`, `S`, bảo đảm tổng bằng 0 theo góc nhìn X/O, quản lý cache và kết quả cuối ván.
- `src/evaluationService.py` = **bộ điều phối bất đồng bộ** dùng `ThreadPoolExecutor(max_workers=1)` **riêng** với worker suy luận nước đi của AI; nhận yêu cầu theo `request_id`/`history_id`, hủy logic khi Undo/Home/Resign/ván mới, bỏ kết quả đến muộn.
- `src/evaluationScreen.py` = `EvaluationScreen(Screen)` tạo sẵn một lần trong `App.__init__`, chỉ đọc `GameEvaluation` đã chốt; không gọi evaluator trực tiếp, không sửa `Board`/`GameSession`.

### 1.2 Bảng phán quyết xung đột, khoảng trống và trùng lặp

| ID | Xung đột / khoảng trống | Bằng chứng (file + mục/dòng) | Phán quyết và cách xử lý chính xác |
|---|---|---|---|
| **C1** | Hai API đánh giá thế cờ và hai heuristic dự phòng | **AI** §4.2 (d.356–445): `positionEval.py`, `PositionEvaluator`, `ClassicEvaluator`, `HeuristicClassicEvaluator`, `tacticalClassic`, `terminalClassic`, `evaluateClassic/evaluateStory`; **PG** §5.2 (d.443–481): `gameEvaluation.py`, `PositionEvaluator`, `FallbackEvaluator`, `ClassicEvaluator`; PG §7.1 (d.688–705) liệt kê file. | **Một nguồn sự thật:** `positionEval.py` giữ protocol `PositionEvaluator`, `PositionState`, `FallbackEvaluator` (hợp nhất `HeuristicClassicEvaluator` + `tacticalClassic` + `terminalClassic`), `ClassicEvaluator` chỉ là **adapter mỏng** gọi backend AI nếu có. `gameEvaluation.py` **không định nghĩa lại** protocol/heuristic; chỉ import `PositionEvaluator`/`FallbackEvaluator` từ `positionEval.py`. Xóa/không tạo `HeuristicClassicEvaluator` trùng; mọi tài liệu tham chiếu `FallbackEvaluator` là chuẩn. |
| **C2** | `EvalResult.score` / `toGameEvaluation` bị dùng nhầm làm điểm ván `S` | **AI** §4.2 (d.447–454): `score = 100·clamp(w_m·model_X + w_t·tactical_X, -1, 1)` và `toGameEvaluation(result)` trả `{"scoreX": score, ...}`; **AI** §6.3 P2.3 (d.591, 753) nói Game Evaluation gọi `positionEval` qua `toGameEvaluation`; **PG** §5.5–5.6 (d.512–567): `S = w_R·R + w_Q·Q`, `w_R=0.65`, `w_Q=0.35`. | `EvalResult.score`/`final_value` **chỉ là tín hiệu nội bộ cho AI** (ra nước, hội thoại bot). Game Evaluation **không dùng** `EvalResult.score` để tính `S`; `S` chỉ từ `R` (kết quả cuối) và `Q` (chất lượng nước đi). `toGameEvaluation` bị loại khỏi hợp đồng tích hợp (hoặc giữ như alias nội bộ AI, không được PG gọi). Per-frame `P_i` lấy từ **giá trị thô `v_i`** của evaluator, không lấy từ `score` đã trộn/đã nhân 100. |
| **C3** | Nguy cơ làm tròn hai lần và lệch dấu | **AI** §4.1 (d.340–355) đổi dấu `v_X = v_side_to_move if current_player == X else -v_side_to_move`; **AI** §4.2 (d.447–454) nhân 100; **PG** §5.2 quy tắc 3 (d.462) yêu cầu adapter chuẩn hóa dấu về X; **PG** §5.3 (d.483–498) làm tròn `P_i`; **PG** §5.6 (d.542–567) làm tròn `S`. | Backend **chỉ trả `v` thô, hữu hạn, chưa làm tròn, góc nhìn cố định X**; việc đổi dấu từ góc nhìn bên đi (nếu backend vốn trả theo bên đi) nằm **duy nhất trong adapter** (`to_fixed_x`). `gameEvaluation.py` kẹp `[-1,1]` và làm tròn **một lần** `P_i = round_half_away_from_zero(100·clamp(v_i))`. Khung terminal **không gọi evaluator**, ép `P_N = +100` (X thắng), `-100` (O thắng), `0` (hòa). `S` làm tròn một lần từ `S_raw` chính xác (dùng `Fraction`); `E_X = S`, `E_O = -S`, không làm tròn độc lập hai bên. |
| **C4** | Ngữ nghĩa Đầu hàng mơ hồ, ai được đầu hàng, có tính vào `Q` không | **AI** §4.2 (d.452) và §7.1 giả định 4 (d.764): Game Evaluation tự tạo `TerminalInfo(reason="resign")`, người đầu hàng −100, đối thủ +100, không rõ ai được đầu hàng; **PG** §3 (d.140–258): `Board.resign(loser)`, `end_reason="resign"`, `resigned_by`, `win_cells=[]`, `status` đối thủ thắng, `current_player`/`last_move` giữ nguyên; SELF_PLAY người đang đi được đầu hàng; COMPUTER chỉ người X khi tới lượt X; AI không bao giờ đầu hàng; hủy inference; khóa Undo; có hộp thoại xác nhận; **PG** §5.3–5.4 (d.497–510) và D8 (d.619): khung kết quả tách khỏi khung nước đi, không đưa vào `Q`. | **PG §3 là chuẩn duy nhất.** `Board` sở hữu `end_reason`/`resigned_by` và phương thức `resign(loser)`; `TerminalInfo(reason="resign")` chỉ được dựng từ **snapshot metadata của `Board`** (không do caller tự bịa). `R = +100` nếu X thắng (kể cả O đầu hàng), `R = -100` nếu O thắng (kể cả X đầu hàng). Khung resign là **khung kết quả**, không phải nước đi: không gọi evaluator, không tính `Q`, không thêm vào `moves`. Đánh giá hậu ván vẫn mở sau resign. |
| **C5** | Khóa Undo khi terminal vs hủy inference/tăng `history_id` khi Undo | **PG** §2 A1–A6 (d.76–136): khóa `Board.undo()` khi `is_over`, `GameScreen.undo()` no-op sớm, `GameFlow.undo()` ủy quyền, nút Undo bị vô hiệu, không tạo `.tmp`/không bẩn session; **AI** §6.4 (d.672–687): Classic `undo()` hủy inference, `history_id`/`request_id` chặn kết quả cũ; Story worker không có Undo. | Giữ **A1–A6**. `GameScreen.undo()` kiểm tra `board.is_over` **trước tiên** và trả `False` ngay (không gọi `cancel_inference`, không tăng `_history_id`, không `after_move`). Khi **chưa** terminal: vẫn `cancel_inference()`, tăng `_history_id`, hủy yêu cầu đánh giá đang chờ, rồi mới undo và `after_move`. Khi **resign**: gọi `cancel_inference()` + tăng `_history_id` + hủy yêu cầu đánh giá, sau đó khóa Undo. Kết quả AI/đánh giá đến muộn bị loại bởi `request_id`/`history_id` **và** kiểm tra lại `board.is_over`/`_is_opponent_turn()` trước khi áp dụng. `Board.undo()` khóa không ảnh hưởng Story vì `StoryBattle` không gọi `.undo()` (chỉ `reset`/`clear_stones`). |
| **C6** | Tên module, `ScreenState.EVALUATION`, tiền tố settings, màn hình tạo sẵn, kế thừa, Unicode | **AI** §6.2 (d.630) nói “không thay `ScreenState`”; **PG** §7.1 (d.705) nói không đọc/ghi AI; **PG** §7.2 (d.707–725), §7.5–7.8 (d.773–835) thêm `ScreenState.EVALUATION`, `EvaluationScreen(Screen)`; **PG** §5.2 (d.480) dùng `EVAL_FALLBACK_*` còn §5.6 (d.548–549) dùng `GAME_EVAL_*`; repo `src/settings.py` d.82–83 đã có `EVAL_LINE_INTERVAL`, `EVAL_SPIKE_THRESHOLD` cho `botDialogue.py`; `src/states.py` chưa có `EVALUATION`; `src/app.py` tạo sẵn mọi màn hình trong `App.__init__`; `AGENTS.md` yêu cầu tối đa 2 tầng kế thừa và font Unicode cho tiếng Việt. | **Chốt tên:** `positionEval.py`, `gameEvaluation.py`, `evaluationService.py`, `evaluationScreen.py` (camelCase). **Chốt state:** thêm đúng một giá trị `ScreenState.EVALUATION`; `EvaluationScreen(Screen)` tạo sẵn một lần trong `App.__init__`, không dùng cờ boolean, không kế thừa thêm. **Chốt settings:** không đổi tên `EVAL_LINE_INTERVAL`/`EVAL_SPIKE_THRESHOLD` (thuộc hội thoại bot); đổi `EVAL_FALLBACK_*` thành `GAME_EVAL_FALLBACK_*`; mọi tùy chọn hậu ván dùng tiền tố `GAME_EVAL_*` (ví dụ `GAME_EVAL_ENABLED`, `GAME_EVAL_ASYNC`, `GAME_EVAL_CACHE_CAPACITY`, `GAME_EVAL_RESULT_WEIGHT`, `GAME_EVAL_QUALITY_WEIGHT`), tùy chọn đầu hàng dùng `RESIGN_*`; tùy chọn AI dùng `AI_*`/`AI_EVAL_*`/`AI_V2_ENABLED`; không đặt trọng số hậu ván dưới `EVAL_`. **Unicode:** mọi `Label`/`Button` mới có chữ Việt dùng `unicode=True` (kể cả `status_label` sửa thành `Label(..., unicode=True)` nếu thêm chuỗi tiếng Việt); font lấy từ `assets.font`. **AI sửa câu “không thay ScreenState”** thành “không thêm state ngoài `EVALUATION` đã được PG phê duyệt”. |
| **C7** | Phạm vi Story bị hoãn nhưng AI có hợp đồng Story | **AI** §4.2 có `StoryStateView`/`evaluateStory`; **PG** §4.7 (d.417–421) và §9.10 Q9 (d.1174) loại Story khỏi v1; `src/storyGameScreen.py` d.465–471 có `_ai_blocked`, d.490 `_run_ai_turn`; `src/storyBattle.py` không có `.undo()`. | **v1 chỉ Classic** (`SELF_PLAY`/`COMPUTER`, luật `normal`/`vietnam`). Không thêm nút Đánh giá/Đầu hàng vào `StoryGameScreen`; không gọi `EvaluationService` từ Story. Hợp đồng `StoryStateView`/`evaluateStory` của AI được đánh dấu **hoãn (deferred)** và không được import trong v1; giữ `STORY_AI_ENABLED` nguyên trạng để không hồi quy Story. Khi mở v2 cho Story sẽ dùng lại `PositionEvaluator` với adapter riêng, không tái sử dụng timeline Classic. |
| **C8** | Fallback khi checkpoint thiếu/hỏng/NaN/exception/timeout và kiểm thử không cần torch | **AI** §4.1 (d.340–355) và §6.5 test 12 (d.695–713); **PG** §5.2 bảng fallback (d.466–481), §9.6.3 (d.1113); `src/modelPlayer.py` nạp `torch.load`; `src/storyModelPlayer.py` nạp checkpoint item. | `positionEval.py` chứa **một** `FallbackEvaluator` xác định (deterministic, không dùng torch, không random, không đọc file). `ClassicEvaluator` thử nạp backend AI lazy; nếu thiếu torch/checkpoint, metadata sai, `NaN`/`inf`, exception hoặc vượt ngân sách thời gian thì **trả `None`/ném lỗi đã bắt** để `gameEvaluation.py` chuyển sang `FallbackEvaluator` và ghi cờ `evaluator_id="fallback"`. Không cache kết quả fallback như kết quả model; cache key ghi rõ `evaluator_id` + `contract_version`. Test không cần torch dùng `FallbackEvaluator` hoặc fake evaluator tiêm vào. |
| **C9** | Hai worker bất đồng bộ và kết quả đến muộn | **PG** §6.1 (d.634–637): `EvaluationService` dùng `ThreadPoolExecutor(max_workers=1)` riêng, không có hard timeout kill thread, Q8 (d.1173); **AI** §6.4 (d.672–687): Classic giữ `GameScreen._worker`, Story thêm worker; `src/gameScreen.py` d.37, 219–258 có `_worker`, `cancel_inference`, `advance_inference`, `_history_id`. | **Tách hai worker:** `GameScreen._worker` chỉ cho nước đi AI; `EvaluationService` có executor riêng `max_workers=1`. Không dùng chung executor, không chặn UI. Mọi yêu cầu mang `request_id` tăng đơn điệu + `history_id` của ván + `board_version`; khi Undo/Resign/Home/ván mới tăng `history_id` và đánh dấu hủy. Kết quả đến muộn bị bỏ nếu `request_id` không còn là mới nhất hoặc `history_id` khác hoặc `board.is_over` đã đổi. Không cố kill thread đang chạy; chỉ bỏ kết quả và giới hạn cache. |
| **C10** | Tương thích save cũ/mới và việc lưu điểm đánh giá | **PG** §3.4 (d.220–235): save cũ thiếu `end_reason`/`resigned_by` được chuẩn hóa; **PG** §4.6 (d.407–415): đánh giá không lưu vào save; `src/board.py` `to_state`/`load_state` d.263–290; `src/session.py` lưu `"mode"`. | Chỉ thêm **khóa tùy chọn** `end_reason` và `resigned_by` vào state của `Board`; save cũ thiếu hai khóa này được đọc là `end_reason=None` (hoặc suy ra từ `status`/`win_cells`) và `resigned_by=None`. Không thêm điểm `P_i`/`Q`/`S` vào save; mở lại save chỉ dựng lại timeline từ `moves` và tính lại khi mở Đánh giá. Không đổi `format_version` của checkpoint AI; không đổi schema `story.json`. |
| **C11** | Yêu cầu “điểm −100…+100 cho cả hai người, tổng bằng 0” áp dụng cho khung hay cả ván | **PG** §5.1 (d.429–441) và §5.3 (d.483–498): `E_X(i)=P_i`, `E_O(i)=-P_i`; **PG** §5.5–5.6 (d.542–567): `E_X=S`, `E_O=-S`; **AI** `EvalResult` ghi `perspective="X"` nhưng chỉ trả một `score`. | Áp dụng cho **cả hai**: mỗi khung thế cờ có cặp `(E_X(i), E_O(i)) = (P_i, -P_i)`; khung kết quả có `(R, -R)`; toàn ván có `(S, -S)`. Luôn cố định góc nhìn X khi lưu/tính; O chỉ là phép đối dấu. Không hiển thị hai số làm tròn độc lập. Với hòa: `R=0`, `S = round_half_away(GAME_EVAL_QUALITY_WEIGHT · Q)` theo mặc định PG §5.6 (d.566–567), ghi thành quyết định mở Q1 nếu muốn `S=0` tuyệt đối. |
| **C12** | Thiếu test cho đường terminal/resign/async/layout/save cũ và test Undo terminal cũ mâu thuẫn | **PG** §9.6.1 (d.1077–1087) liệt kê test Undo sau thắng/hòa phải viết lại; `src/smoke_test.py` d.340–349 (SELF_PLAY thắng rồi Undo), d.469+ (hòa rồi Undo), d.790+ (COMPUTER X thắng rồi Undo), nhánh O thắng; **PG** §9.6.2–9.6.3 (d.1088–1116); **AI** §6.5 (d.695–713). | Viết lại các test Undo terminal thành **mong đợi khóa Undo** (xem §5.1); giữ test Undo trước terminal (SELF_PLAY, cặp COMPUTER, Undo khi AI đang suy luận). Bổ sung ma trận test §5.2 cho zero-sum, đổi dấu, terminal override, fallback/determinism, không đột biến, không hồi quy Story, resign/undo, hủy async/kết quả muộn, layout 1280×720, save cũ/mới. |

### 1.3 Các bất biến kiến trúc bắt buộc

1. **Một chiều phụ thuộc:** `evaluationScreen.py → evaluationService.py → gameEvaluation.py → positionEval.py`; `gameScreen.py`/`flow.py` chỉ gọi `EvaluationService` hoặc `GameFlow`; `positionEval.py` **không** import `gameEvaluation`, `gameScreen`, `flow`, `pygame`, `torch` (torch chỉ trong adapter lazy).
2. **Một phép làm tròn:** backend trả `v` thô; `gameEvaluation.py` là nơi duy nhất kẹp biên và làm tròn `P_i`, `R`, `Q`, `S`.
3. **Một góc nhìn lưu trữ:** mọi giá trị lưu trong `GameEvaluation` là góc nhìn X; O luôn là `-X`.
4. **Khung terminal không gọi evaluator:** kết quả cuối (`X_WINS`, `O_WINS`, `DRAW`, `RESIGN`) được suy ra từ `Board`/`TerminalInfo`, không phụ thuộc model.
5. **Không đột biến đầu vào:** `PositionState`/`EvalSnapshot` là bản chụp bất biến (tuple grid, không tham chiếu `Board` sống); evaluator không được sửa `Board`, `moves`, `GameSession`, `StoryBattle`.
6. **Không chặn UI:** tính toán đánh giá chạy ngoài luồng sự kiện; màn hình chỉ hiển thị trạng thái “đang tính”/kết quả đã chốt.
7. **Không hồi quy Story:** `STORY_AI_ENABLED` và toàn bộ luồng Story giữ nguyên; v1 không chạm `StoryGameScreen`/`StoryBattle`.
8. **Tương thích ngược:** save cũ vẫn mở được; không bắt buộc torch để chạy game hoặc test Classic.

---

## 2. Kiến trúc đích hợp nhất

### 2.1 Sơ đồ thành phần

```text
+--------------------------- pygame UI / App ---------------------------+
| App.__init__: tạo sẵn StartScreen, ModeScreen, SettingScreen,          |
|   GameScreen, StoryScreen, StorySceneScreen, StoryGameScreen,          |
|   EvaluationScreen(Screen)  <-- MỘT instance, ScreenState.EVALUATION   |
+----------------------+--------------------------+---------------------+
                       |                          |
                       v                          v
             +-------------------+      +----------------------+
             | GameScreen        |      | EvaluationScreen     |
             | - Board           |      | - chỉ đọc snapshot   |
             | - GameSession     |      | - timeline/điểm      |
             | - _worker (AI đi) |      | - nút Quay lại       |
             | - _history_id     |      +----------+-----------+
             +----+---------+----+                 |
                  |         |                      |
       nước đi AI |         | gọi                  | đọc GameEvaluation
                  v         v                      v
        +----------------+  +-------------------------------+
        | ModelPlayer /  |  | EvaluationService             |
        | FakeOpponent   |  | - executor riêng max_workers=1|
        | (chỉ nước đi)  |  | - request_id/history_id       |
        +----------------+  | - LRU cache theo evaluator_id |
                            | - hủy logic, bỏ kết quả muộn  |
                            +---------------+---------------+
                                            |
                                            v
                            +-------------------------------+
                            | gameEvaluation.py             |
                            | - EvalSnapshot (bất biến)     |
                            | - dựng timeline + khung kết   |
                            | - clamp/round MỘT lần         |
                            | - R, Q, S, E_X/E_O            |
                            | - gọi PositionEvaluator       |
                            +---------------+---------------+
                                            |
                                            v
                            +-------------------------------+
                            | positionEval.py               |
                            | - PositionState               |
                            | - PositionEvaluator protocol  |
                            | - FallbackEvaluator (duy nhất)|
                            | - ClassicEvaluator (adapter)  |
                            +---------------+---------------+
                                            |
                              (lazy, tùy chọn, có thể vắng)
                                            v
                            +-------------------------------+
                            | modelPlayer.py / checkpoint   |
                            | caro_model.pth, vncaromodel   |
                            | (torch; không bắt buộc)       |
                            +-------------------------------+
```

**Quy tắc luồng:** `GameScreen`/`GameFlow` chỉ gọi `EvaluationService` (hoặc `GameFlow` mở `EvaluationScreen`); `EvaluationScreen` không gọi `positionEval` trực tiếp; `positionEval` không biết `Board`, `pygame`, `GameSession`, `StoryBattle`.

### 2.2 Bảng trách nhiệm

| Thành phần | Trách nhiệm chính | Không được làm | Phụ thuộc |
|---|---|---|---|
| `src/positionEval.py` | Định nghĩa `PositionState`, protocol `PositionEvaluator`, `FallbackEvaluator` xác định, `terminalClassic`, adapter `ClassicEvaluator` gọi model AI lazy; chuẩn hóa dấu về X. | Không tính `P_i`/`Q`/`R`/`S`; không làm tròn; không đọc/ghi save; không import `pygame`/`gameEvaluation`; không tự tạo `TerminalInfo`. | Chỉ stdlib; torch/modelPlayer chỉ import lazy bên trong adapter. |
| `src/gameEvaluation.py` | `EvalSnapshot`, `EvalFrame`, `TerminalInfo`, `GameEvaluation`; dựng timeline từ snapshot; gọi evaluator/fallback; kẹp biên + làm tròn một lần; tính `R`, `Q`, `S`; bảo đảm `E_O = -E_X`. | Không đột biến `Board`/`GameSession`; không gọi UI; không tự bịa kết quả terminal; không lưu vào save. | `positionEval.py`; `Fraction`/`math` stdlib. |
| `src/evaluationService.py` | Hàng đợi yêu cầu nền, executor riêng `max_workers=1`, `request_id`/`history_id`, cache LRU theo khóa đầy đủ, hủy logic, trả kết quả qua callback/polling an toàn. | Không dùng chung `GameScreen._worker`; không kill thread; không cache kết quả fallback như model; không chặn UI. | `gameEvaluation.py`, `positionEval.py`, `settings.py`. |
| `src/evaluationScreen.py` | `EvaluationScreen(Screen)` hiển thị timeline, điểm X/O, `S`, lý do kết thúc, trạng thái đang tính/lỗi; nút Quay lại; xử lý phím tắt; layout 1280×720. | Không gọi evaluator trực tiếp; không sửa `Board`/`GameSession`; không tạo state mới ngoài `ScreenState.EVALUATION`. | `Screen`, `Label(unicode=True)`, `Button(unicode=True)`, `GameEvaluation` đã chốt. |
| `src/board.py` | Thêm `end_reason`, `resigned_by`, `resign(loser)`, khóa `undo()` khi `is_over`; serialize tùy chọn hai khóa mới; giữ nguyên hành vi đặt quân/luật. | Không gọi evaluator; không lưu điểm; không đổi hành vi `StoryBattle` (không dùng `.undo()`). | `gameRule.py` hiện có. |
| `src/gameScreen.py` | Nút Đánh giá/Đầu hàng; gọi `EvaluationService` khi ván kết thúc hoặc khi mở màn; hủy/tăng `history_id` đúng lúc; chặn click khi AI đi; giữ `_worker` chỉ cho nước đi. | Không tự tính `P/Q/R/S`; không gọi `positionEval` trực tiếp; không dùng chung executor đánh giá. | `Board`, `GameSession`, `EvaluationService`, `GameFlow`. |
| `src/flow.py` | Điều phối mở `EvaluationScreen`, xác nhận Đầu hàng, khóa Undo terminal, không tạo `.tmp`/không bẩn session khi terminal; giữ nguyên luồng Story. | Không sửa `StoryBattle`; không lưu điểm đánh giá. | `GameScreen`, `EvaluationService`, `App.navigate`. |
| `src/app.py` | Tạo sẵn `EvaluationScreen`; thêm `ScreenState.EVALUATION`; định tuyến event/phím; `in_game()` không coi Evaluation là ván đang chơi nếu không cần; giữ `dialog_active`. | Không tạo màn hình mới mỗi lần chuyển; không dùng cờ boolean thay state. | `states.py`, các màn hình tạo sẵn. |
| `src/settings.py` | Thêm `GAME_EVAL_*`, `RESIGN_*`, `AI_EVAL_*`, `AI_V2_ENABLED`; giữ nguyên `EVAL_LINE_INTERVAL`/`EVAL_SPIKE_THRESHOLD` cho bot dialogue. | Không đổi tên/ý nghĩa biến `EVAL_*` hiện có; không để trọng số hậu ván dưới tiền tố `EVAL_`. | Không phụ thuộc module khác. |

### 2.3 Kiểu dữ liệu, hợp đồng và công thức chuẩn

#### 2.3.1 `PositionState` (bất biến, góc nhìn trung lập)

```python
@dataclass(frozen=True)
class PositionState:
    rule_key: str                 # "normal" | "vietnam"
    rows: int                     # 15
    cols: int                     # 15
    win_length: int               # 5
    grid: tuple[tuple[int, ...], ...]  # 0 rỗng, 1 X, 2 O; tuple lồng nhau
    current_player: str           # "X" | "O" (bên sẽ đi tiếp)
    moves: tuple[tuple[int, int, str], ...]  # (row, col, "X"/"O") theo thứ tự
    last_move: tuple[int, int] | None
    status: str                   # "playing" | "x_wins" | "o_wins" | "draw"
    end_reason: str | None        # None | "line" | "full" | "resign"
    resigned_by: str | None       # None | "X" | "O"
    board_version: int            # tăng mỗi lần Board thay đổi hợp lệ
```

- `PositionState` **không** chứa tham chiếu `Board`; `gameEvaluation.py` tạo bằng cách sao chép tuple từ snapshot.
- Với khung terminal, `PositionState` vẫn có thể được tạo để mô tả trạng thái, nhưng `gameEvaluation.py` **không gọi** `evaluator.evaluate` cho khung đó.

#### 2.3.2 Protocol `PositionEvaluator`

```python
class PositionEvaluator(Protocol):
    evaluator_id: str             # "fallback-v1", "caro_model-v1", "vncaromodel-v1", ...
    contract_version: int         # AI_EVAL_CONTRACT_VERSION, hiện đề xuất 1

    def evaluate(self, state: PositionState) -> float | None:
        """Trả v thô, hữu hạn, CHƯA làm tròn, góc nhìn cố định X:
        v > 0 tốt cho X, v < 0 tốt cho O, v in [-1, 1].
        Trả None hoặc ném exception nếu không đánh giá được (thiếu torch,
        checkpoint lỗi, NaN/inf, hết ngân sách...). Không được sửa state.
        """
```

**Hợp đồng bắt buộc:**

1. Giá trị trả về phải là `float` hữu hạn (`math.isfinite`); nếu không, coi như lỗi và chuyển fallback.
2. **Không làm tròn** trong evaluator; không nhân 100; không trả điểm theo bên đi.
3. Nếu backend vốn trả theo bên đi (`v_side_to_move`), adapter phải đổi dấu **một lần**:
   `v_X = v_side_to_move if state.current_player == "X" else -v_side_to_move`.
4. Evaluator không được đọc `GameSession`, không ghi file, không đổi `Board`, không gọi `pygame`.
5. `FallbackEvaluator` là evaluator **duy nhất** không phụ thuộc torch; `ClassicEvaluator` có thể bọc `FallbackEvaluator` hoặc trả `None` để tầng trên fallback. Không có heuristic dự phòng thứ hai trong `gameEvaluation.py`.

#### 2.3.3 `TerminalInfo`, `EvalFrame`, `GameEvaluation`

```python
@dataclass(frozen=True)
class TerminalInfo:
    reason: str                   # "line" | "full" | "resign"
    winner: str | None            # "X" | "O" | None
    resigned_by: str | None       # "X" | "O" | None
    move_count: int
    final_status: str             # "x_wins" | "o_wins" | "draw"

@dataclass(frozen=True)
class EvalFrame:
    index: int                    # 0..N cho khung thế cờ; khung kết quả riêng
    kind: str                     # "position" | "result"
    p_x: int                      # P_i hoặc R, góc nhìn X, [-100, 100]
    e_x: int                      # = p_x
    e_o: int                      # = -p_x
    source: str                   # "model" | "fallback" | "terminal" | "resign"
    evaluator_id: str             # evaluator đã tạo ra khung (hoặc "terminal")
    cached: bool = False

@dataclass(frozen=True)
class GameEvaluation:
    frames: tuple[EvalFrame, ...] # khung thế cờ 0..N + khung kết quả (nếu có)
    result_frame: EvalFrame | None
    r: int                        # R ∈ {-100, 0, +100}
    q: Fraction                   # Q chính xác (chưa làm tròn)
    s: int                        # S = round_half_away(w_R*R + w_Q*Q)
    e_x: int                      # = S
    e_o: int                      # = -S
    terminal: TerminalInfo
    evaluator_id: str             # evaluator chính (hoặc "fallback")
    contract_version: int
    complete: bool                # True khi mọi khung cần thiết đã có giá trị
    error: str | None = None      # lỗi không chặn (nếu có), không chứa điểm giả
```

#### 2.3.4 Công thức và quy tắc làm tròn

```text
clamp(v) = max(-1.0, min(1.0, v))
round_half_away(x) = sign(x) * floor(abs(x) + 0.5)   # x hữu hạn; 0.5 -> 1, -0.5 -> -1

# Khung thế cờ i = 0..N (khung 0 là trạng thái ban đầu; khung N là sau nước cuối)
# Nếu khung i là terminal (chuỗi thắng hoặc hòa):
P_i = +100 nếu X thắng; -100 nếu O thắng; 0 nếu hòa
# Ngược lại:
v_i = evaluator(PositionState(khung i))       # thô, chưa làm tròn, góc nhìn X
v_i = clamp(v_i, -1.0, +1.0)
P_i = round_half_away(100 * v_i)              # làm tròn MỘT lần, số nguyên [-100, 100]

E_X(i) = P_i ; E_O(i) = -P_i

# Khung kết quả do đầu hàng (không phải nước đi):
P_result = R = +100 nếu O đầu hàng (X thắng), -100 nếu X đầu hàng (O thắng)
E_X(result) = R ; E_O(result) = -R
# Khung kết quả không tạo q_k và không được đưa vào Q.

# Kết quả ván R (góc nhìn X):
R = +100 nếu X thắng (chuỗi hoặc O đầu hàng)
R = -100 nếu O thắng (chuỗi hoặc X đầu hàng)
R = 0    nếu hòa bàn đầy

# Chất lượng nước đi Q (tính chính xác bằng Fraction):
V_X(k) = P_k ; V_O(k) = -P_k
q_k = (V_m(k) - V_m(k-1)) / 2      # m(k) là người đi nước k
A_X = mean(q_k với k thuộc nước X), hoặc 0 nếu X không đi
A_O = mean(q_k với k thuộc nước O), hoặc 0 nếu O không đi
Q = (A_X - A_O) / 2 = (A_X + (-A_O)) / 2     # Q ∈ [-100, 100], chưa làm tròn

# Điểm ván cuối:
S_raw = w_R * R + w_Q * Q          # Fraction; w_R = GAME_EVAL_RESULT_WEIGHT, w_Q = GAME_EVAL_QUALITY_WEIGHT
S = round_half_away(S_raw)         # làm tròn MỘT lần; clamp [-100, 100] chỉ phòng thủ
E_X(final) = S ; E_O(final) = -S
```

**Ràng buộc trọng số:** `w_R ≥ 0`, `w_Q ≥ 0`, `w_R + w_Q = 1`, `w_R > w_Q`; mặc định `0.65/0.35`. Nếu `settings` vi phạm, ghi log và dùng mặc định (theo PG §5.6 d.551), không văng lỗi.

**Quy tắc bất biến:**

- `P_i`, `R`, `S` là số nguyên; `Q` giữ `Fraction` tới `S_raw`; không làm tròn trung gian.
- `E_X + E_O = 0` tại **mọi** khung và tại kết quả cuối; `E_O` luôn là `-E_X`, không làm tròn độc lập.
- Khung terminal không gọi evaluator; nếu evaluator trả `None`/lỗi/NaN thì dùng `FallbackEvaluator` và đánh dấu `source="fallback"`.
- Hòa bàn đầy: `R = 0`, `S = round_half_away(w_Q * Q)` theo PG §5.6 (d.566–567); đây là mặc định, xem quyết định mở Q1.

### 2.4 Luồng dữ liệu v1 (Classic, `AI_V2_ENABLED=False`)

1. **Bắt đầu ván:** `GameScreen.new_game()` reset `Board`, `GameSession`, tăng `history_id`, hủy yêu cầu đánh giá cũ; `EvaluationService.reset(history_id)` xóa trạng thái treo (không xóa cache LRU dùng chung nếu khóa còn hợp lệ).
2. **Mỗi nước đi hợp lệ:** `Board.place()` cập nhật `grid/moves/status/win_cells/last_move/board_version`; `GameScreen.after_move()` cập nhật nhãn, gọi `flow.after_move()` (tạo `.tmp` như hiện tại), và nếu ván chưa kết thúc thì **không** gọi đánh giá đồng bộ; chỉ khi người dùng mở Đánh giá hoặc khi ván kết thúc mới yêu cầu `EvaluationService`.
3. **AI đi (COMPUTER):** `GameScreen._worker` vẫn chạy `ModelPlayer.choose_move()` như cũ; `advance_inference()` áp dụng nước đi nếu `request_id`/`history_id` còn hợp lệ và `_is_opponent_turn()`. `_bot_eval` vẫn là giá trị theo góc nhìn bên đi cho hội thoại bot; **không** dùng `_bot_eval` làm nguồn cho `P_i`/`S`.
4. **Mở Đánh giá khi ván đang diễn ra:** `GameFlow.open_evaluation()` chụp `EvalSnapshot` bất biến từ `Board` (không giữ tham chiếu sống), gửi `EvaluationService.request(snapshot, history_id, request_id)`. `EvaluationScreen` hiển thị “Đang tính…” cho khung chưa có; không thay `None` bằng 0 (PG §5.3 d.498). Người dùng có thể quay lại ván; yêu cầu cũ bị hủy logic nếu ván đổi.
5. **Ván kết thúc bằng chuỗi/hòa:** `Board` đặt `status`, `win_cells`, `end_reason="line"` hoặc `"full"`; `GameScreen` khóa click/Undo, hủy inference nếu còn, tăng `history_id` (hoặc đánh dấu terminal), gửi yêu cầu đánh giá cuối. Khung terminal được ép `P_N = ±100/0`; các khung trước đó dùng evaluator/fallback. Khi tất cả khung xong, `GameEvaluation` chốt `R/Q/S`; nút Đánh giá mở `EvaluationScreen`.
6. **Đầu hàng:** người dùng bấm Đầu hàng → hộp thoại xác nhận (`Dialog` hiện có) → `Board.resign(loser)` theo PG §3 (chỉ SELF_PLAY người đang đi; COMPUTER chỉ X khi tới lượt X; AI không bao giờ) → `end_reason="resign"`, `resigned_by`, `status` đối thủ thắng, `win_cells=[]`, `current_player`/`last_move` giữ nguyên → `GameScreen` hủy inference, tăng `history_id`, khóa Undo, gửi yêu cầu đánh giá. Khung kết quả `R=±100` tách khỏi timeline nước đi, không tính `Q`; các nước trước đó vẫn được chấm bình thường.
7. **Undo trước terminal:** `GameScreen.undo()` gọi `cancel_inference()`, tăng `_history_id`, gọi `EvaluationService.cancel(history_id)`, thực hiện undo (1 nước SELF_PLAY; 1 hoặc 2 nước COMPUTER như hiện tại), rồi `after_move()`. Kết quả đánh giá/AI đến muộn bị bỏ.
8. **Undo sau terminal:** `Board.is_over` → `GameScreen.undo()` trả `False` ngay; nút Undo bị vô hiệu; `GameFlow.undo()` không làm gì; không tạo `.tmp`, không đổi `dirty`, không gọi `cancel_inference`/`after_move` (PG A1–A6).
9. **Rời màn Đánh giá:** chỉ `App.navigate(ScreenState.GAME)` hoặc `START`; không ghi điểm vào save; nếu đang tính dở thì hủy yêu cầu (hoặc để hoàn tất trong nền nhưng không áp vào ván mới nhờ `history_id`).

### 2.5 Luồng dữ liệu v2 tùy chọn (AI search-based evaluator)

Mục tiêu v2: cho phép dùng giá trị đánh giá từ tìm kiếm của AI (ví dụ `ModelPlayer.search_meta["value"]` hoặc mạng giá trị mới) làm backend cho `PositionEvaluator`, **không đổi** `gameEvaluation.py`, `EvaluationScreen`, `Board` hay save.

**Điều kiện bật:** `AI_V2_ENABLED = True` **và** `GAME_EVAL_ENABLED = True`; nếu một trong hai tắt, dùng v1 (`FallbackEvaluator` hoặc `ClassicEvaluator` v1). `AI_V2_ENABLED=False` là mặc định an toàn.

**Adapter đề xuất:**

```python
class SearchValueEvaluator:
    """Adapter v2: bọc ModelPlayer/StoryModelPlayer hoặc mạng giá trị.
    Trả v thô góc nhìn X; không làm tròn; không sửa state.
    """
    evaluator_id = "search-value-v2"
    contract_version = 1

    def __init__(self, model_player, *, budget_ms: int = 120):
        self._model = model_player
        self._budget_ms = budget_ms

    def evaluate(self, state: PositionState) -> float | None:
        # 1. Dựng board tạm từ state (không dùng Board sống).
        # 2. Gọi model.evaluate_position(state) hoặc search_meta["value"].
        # 3. Nếu model trả theo bên đi: đổi dấu về X tại đây.
        # 4. Kiểm tra hữu hạn; trả float thô trong [-1, 1] hoặc None.
        ...
```

**Hợp đồng bổ sung cho v2:**

- `modelPlayer.py` có thể thêm `evaluate_position(state) -> float` (hoặc `ModelPlayer` trả `search_meta["value"]`); **không** thay đổi `choose_move()` và không đổi `_bot_eval` hiện có.
- Nếu `AI_V2_ENABLED=True` nhưng checkpoint thiếu/lỗi/không có torch: `SearchValueEvaluator` trả `None`; `gameEvaluation.py` dùng `FallbackEvaluator`; `evaluator_id` ghi `"fallback"`; không crash.
- Cache key phải gồm `evaluator_id` + `contract_version` + `rule_key` + kích thước + `win_length` + `current_player` + `grid` + `moves`/`last_move`/`status` (hoặc hash ổn định của toàn bộ `PositionState`). Không dùng chung cache giữa v1 và v2.
- Không bật v2 cho Story trong v1; `StoryStateView`/`evaluateStory` vẫn deferred.

### 2.6 Thứ tự triển khai đường găng (critical path)

| Bước | Hạng mục | Phụ thuộc | Có thể song song | Đầu ra kiểm chứng |
|---|---|---|---|---|
| **CP0** | Chốt tài liệu tích hợp này + checklist chỉnh sửa AI/PG | — | — | Tài liệu được duyệt; không sửa mã nguồn. |
| **CP1** | `positionEval.py`: `PositionState`, protocol, `FallbackEvaluator`, `terminalClassic`, adapter rỗng | CP0 | Viết test fallback/determinism song song với `gameEvaluation.py` | Test unit không cần torch cho fallback, dấu X, clamp. |
| **CP2** | `gameEvaluation.py`: snapshot, timeline, `R/Q/S`, làm tròn một lần, `E_O=-E_X` | CP1 | Test công thức song song với CP3 | Test zero-sum, terminal override, hòa, resign, không đột biến. |
| **CP3** | `board.py`: `end_reason`, `resigned_by`, `resign()`, khóa `undo()` terminal, serialize tương thích | CP0 | Có thể làm song song CP1/CP2 | Test save cũ/mới, resign SELF_PLAY/COMPUTER, Undo khóa. |
| **CP4** | `evaluationService.py`: executor riêng, `request_id`/`history_id`, cache LRU, hủy logic | CP2 | Làm song song CP5 (UI) | Test hủy/kết quả muộn, không chặn UI, cache key. |
| **CP5** | `evaluationScreen.py` + `states.py` + `app.py`: `ScreenState.EVALUATION`, tạo sẵn, layout 1280×720, Unicode | CP2, CP4 | Có thể dựng khung UI trước khi CP4 xong | Test layout, điều hướng, không tạo lại màn hình. |
| **CP6** | `gameScreen.py` + `flow.py`: nút Đánh giá/Đầu hàng, xác nhận, khóa Undo, hủy worker, không bẩn session | CP3, CP4, CP5 | Test tích hợp song song CP7 | Test luồng đầy đủ SELF_PLAY/COMPUTER, resign, Undo terminal. |
| **CP7** | `settings.py` + adapter AI v1/v2 lazy + cờ rollback | CP1, CP2 | Có thể làm sớm sau CP1 | Test thiếu torch/checkpoint lỗi/NaN → fallback; `AI_V2_ENABLED` tắt. |
| **CP8** | Viết lại smoke test terminal Undo + bổ sung ma trận test §5 | CP3–CP7 | — | `python src/smoke_test.py` xanh, không hồi quy Story. |
| **CP9** | Kiểm thử thủ công 1280×720, save cũ/mới, QA ký | CP8 | — | Checklist §5.4 đạt; DoD từng phase đạt. |

**Đường găng:** CP0 → CP1 → CP2 → CP4 → CP6 → CP8 → CP9. CP3 và CP5 có thể chạy song song sau CP0/CP2; CP7 có thể chạy song song CP3–CP6 sau CP1.

---

## 3. Checklist chỉnh sửa căn chỉnh cho hai tài liệu hiện có

> **Không sửa** `docs/AI_UPGRADE_PLAN.md` và `docs/POSTGAME_EVALUATION_PLAN.md` trong bước này. Checklist dưới đây là việc cần làm ở bước cập nhật tài liệu sau khi kiến trúc tích hợp được duyệt; mỗi mục ghi rõ vị trí hiện tại và nội dung cần sửa.

### 3.1 `docs/AI_UPGRADE_PLAN.md` (gọi tắt **AI**)

1. [ ] **AI §3.1 (d.127–155) — sơ đồ kiến trúc:** bổ sung `gameEvaluation.py`, `evaluationService.py`, `evaluationScreen.py` vào sơ đồ; vẽ mũi tên một chiều `evaluationScreen → evaluationService → gameEvaluation → positionEval`; ghi rõ `positionEval.py` là kernel, không sở hữu timeline/UI/save.
2. [ ] **AI §4.1 (d.340–355) — dấu và làm tròn:** giữ quy tắc đổi dấu nhưng ghi rõ **chỉ adapter** được đổi dấu từ bên đi sang X; backend trả `v` thô, hữu hạn, **chưa nhân 100, chưa làm tròn, chưa kẹp**; `gameEvaluation.py` mới là nơi kẹp/làm tròn một lần; khung terminal không gọi evaluator.
3. [ ] **AI §4.2 (d.356–445) — hợp đồng `positionEval.py`:** đổi mô tả thành kernel duy nhất: `PositionState`, protocol `PositionEvaluator`, `FallbackEvaluator` (hợp nhất `HeuristicClassicEvaluator` + `tacticalClassic` + `terminalClassic`), `ClassicEvaluator` là adapter mỏng. Xóa định nghĩa heuristic dự phòng trùng; nếu giữ tên cũ thì ghi rõ là alias nội bộ, không phải nguồn sự thật thứ hai.
4. [ ] **AI §4.2 (d.447–454) — `EvalResult.score` và `toGameEvaluation`:** ghi rõ `EvalResult.score`/`final_value` chỉ phục vụ AI (chọn nước, hội thoại bot), **không** dùng cho `P_i`, `Q`, `R`, `S`; bỏ `toGameEvaluation` khỏi hợp đồng tích hợp với Game Evaluation (hoặc đánh dấu deprecated/alias nội bộ AI); thêm cảnh báo không nhân 100/làm tròn trước khi trả `v`.
5. [ ] **AI §4.2 (d.452) và §7.1 giả định 4 (d.764) — đầu hàng:** thay mô tả “Game Evaluation tự tạo `TerminalInfo(reason="resign")`” bằng tham chiếu **PG §3**: `Board.resign(loser)` sở hữu `end_reason="resign"`, `resigned_by`, `status`; `TerminalInfo` chỉ dựng từ snapshot `Board`; AI không bao giờ đầu hàng; SELF_PLAY người đang đi được đầu hàng; COMPUTER chỉ X khi tới lượt X; khung resign không tính `Q`.
6. [ ] **AI §4.2 (d.356–445) — Story:** đánh dấu `StoryStateView`/`evaluateStory` là **deferred trong v1**; ghi rõ v1 chỉ Classic (`SELF_PLAY`/`COMPUTER`, `normal`/`vietnam`); không import/không gọi trong `StoryGameScreen`; giữ `STORY_AI_ENABLED` nguyên trạng.
7. [ ] **AI §6.1 (d.579–593) — bản đồ file:** thêm `positionEval.py` (kernel), `gameEvaluation.py` (domain), `evaluationService.py` (async), `evaluationScreen.py` (UI); ghi rõ `gameEvaluation.py` sở hữu `P/Q/R/S`, `positionEval.py` không sở hữu.
8. [ ] **AI §6.2 (d.595–630) — trạng thái màn hình:** sửa câu “không thay `ScreenState`” (d.630) thành “không thêm state ngoài `ScreenState.EVALUATION` đã được PG phê duyệt”; thêm `EvaluationScreen(Screen)` tạo sẵn một lần trong `App.__init__`; không dùng cờ boolean; không kế thừa quá `Screen`.
9. [ ] **AI §6.3 P2.3 (d.591, 753) — tích hợp Game Evaluation:** thay “Game Evaluation gọi `positionEval` qua `toGameEvaluation`” bằng “Game Evaluation gọi `PositionEvaluator` (kernel) thông qua `gameEvaluation.py`; `toGameEvaluation` không thuộc hợp đồng”; nêu adapter nhận `PositionState` và trả `v` thô.
10. [ ] **AI §6.4 (d.672–687) — Undo và worker:** ghi rõ `GameScreen.undo()` kiểm tra `board.is_over` **trước tiên** và trả `False` ngay (không hủy inference, không tăng `history_id`, không `after_move`) khi terminal; khi chưa terminal vẫn `cancel_inference()` + tăng `history_id` + hủy yêu cầu đánh giá; `EvaluationService` dùng executor **riêng** với `GameScreen._worker`; Story không có Undo.
11. [ ] **AI §6.5 (d.695–713) — kiểm thử:** cập nhật test 12 và bổ sung test không cần torch cho `FallbackEvaluator`; test fallback deterministic; test zero-sum `E_X+E_O=0`; test terminal override; test kết quả muộn bị bỏ; test `AI_V2_ENABLED=False` không đổi hành vi v1.
12. [ ] **AI §6.7 (d.732–753) — settings:** tách rõ namespace: `AI_EVAL_*` cho trọng số/hợp đồng AI, `GAME_EVAL_*` cho hậu ván, `RESIGN_*` cho đầu hàng; không dùng tiền tố `EVAL_*` (đã có `EVAL_LINE_INTERVAL`/`EVAL_SPIKE_THRESHOLD` cho bot dialogue); thêm `AI_V2_ENABLED`, `AI_EVAL_CONTRACT_VERSION`, `GAME_EVAL_ENABLED`, `GAME_EVAL_ASYNC`, `RESIGN_ENABLED`.
13. [ ] **AI §7.1–7.2 (d.759–788) — giả định/câu hỏi mở:** chốt giả định 4 (resign theo PG §3), giả định Story deferred, v1 Classic, hòa `S` theo PG §5.6 hoặc ghi rõ quyết định mở Q1; nêu rõ timeout không kill thread mà chỉ bỏ kết quả muộn; liên kết tài liệu tích hợp này.
14. [ ] **AI §4.4 (d.486–491) — phạm vi:** thêm câu “v1 chỉ Classic; Story evaluation là deferred, không nằm trong DoD v1”; tránh để test/DoD Story chặn phát hành v1.

### 3.2 `docs/POSTGAME_EVALUATION_PLAN.md` (gọi tắt **PG**)

15. [ ] **PG §5.2 (d.443–481) — protocol và fallback:** thay định nghĩa `PositionEvaluator`/`FallbackEvaluator` trùng bằng import từ `positionEval.py`; ghi rõ `positionEval.py` là nguồn sự thật duy nhất của protocol/heuristic; `gameEvaluation.py` chỉ sở hữu timeline/`P/Q/R/S`; đổi `EVAL_FALLBACK_*` (d.480) thành `GAME_EVAL_FALLBACK_*` để không lẫn với `EVAL_*` của bot dialogue.
16. [ ] **PG §5.2 quy tắc 3 (d.462) — dấu:** giữ yêu cầu chuẩn hóa về X nhưng ghi rõ việc đổi dấu nằm **duy nhất trong adapter**; backend trả `v` thô, chưa làm tròn; `gameEvaluation.py` kẹp/làm tròn một lần; không nhận `EvalResult.score` đã nhân 100.
17. [ ] **PG §5.3 (d.483–498) — timeline:** ghi rõ khung terminal **không gọi evaluator**; khung kết quả do đầu hàng tách khỏi dãy nước đi, không tính `Q`; `None` không thay bằng 0; `P_i` chỉ làm tròn một lần từ `v` thô; `E_X(i)=P_i`, `E_O(i)=-P_i`.
18. [ ] **PG §5.4–5.5 (d.500–540) — `R` và `Q`:** giữ bảng `R`; bổ sung ghi chú `resigned_by` lấy từ `Board`; khẳng định khung resign không tạo `q_k`; giữ `Fraction` tới `S_raw`; nêu rõ `Q` không dùng `EvalResult.score`.
19. [ ] **PG §5.6 (d.542–567) — `S` và hòa:** giữ công thức `S = round_half_away(w_R·R + w_Q·Q)`; ghi rõ `E_X=S`, `E_O=-S`; giữ mặc định hòa `S = round_half_away(w_Q·Q)` nhưng đánh dấu là quyết định mở Q1 (nếu muốn hòa tuyệt đối `S=0` thì đổi thành `S=0` khi `R=0`); giữ kiểm tra `w_R+w_Q=1`, `w_R>w_Q`.
20. [ ] **PG §3 (d.140–258) — đầu hàng:** giữ nguyên làm chuẩn; bổ sung liên kết sang AI §4.2/§7.1 để AI không tự tạo `TerminalInfo`; nhấn mạnh AI không bao giờ đầu hàng, COMPUTER chỉ X khi tới lượt X, SELF_PLAY người đang đi, hủy inference, khóa Undo, có hộp thoại xác nhận, vẫn mở đánh giá sau resign.
21. [ ] **PG §2 A1–A6 (d.76–136) — Undo:** bổ sung thứ tự thực thi: `board.is_over` → trả `False` ngay, **không** gọi `cancel_inference`/không tăng `history_id`/không `after_move`; khi chưa terminal thì vẫn hủy inference + tăng `history_id` + hủy yêu cầu đánh giá; khẳng định không tạo `.tmp`/không bẩn session; ghi rõ `StoryBattle` không dùng `.undo()` nên không bị ảnh hưởng.
22. [ ] **PG §4.4 (d.348) và D8 (d.619) — khung kết quả:** thống nhất thuật ngữ “khung kết quả tách khỏi khung nước đi”; khung resign không nằm trong `Q`; nếu ván kết thúc bằng chuỗi/hòa thì khung terminal là `P_N` bị ép và **có** tham gia `q_N` (theo PG §5.5 d.538), còn khung resign thì không.
23. [ ] **PG §6.1 (d.629–682) — async/cache:** ghi rõ `EvaluationService` dùng executor riêng `max_workers=1`, **không** dùng chung `GameScreen._worker`; không kill thread khi quá hạn (chỉ bỏ kết quả muộn); kết quả muộn bị loại bởi `request_id` + `history_id` + kiểm tra `board.is_over`; cache key gồm `evaluator_id` + `contract_version` + toàn bộ `PositionState`; không cache fallback như model; LRU có khóa.
24. [ ] **PG §7.1 (d.688–705) — bản đồ file:** thêm `positionEval.py` (kernel), `gameEvaluation.py` (domain), `evaluationService.py` (async), `evaluationScreen.py` (UI); bỏ câu “không đọc/ghi AI_UPGRADE_PLAN.md” (d.705) và thay bằng “tuân theo `docs/AI_EVALUATION_INTEGRATION_PLAN.md`”; nêu rõ `positionEval.py` không import `gameEvaluation.py`.
25. [ ] **PG §7.2 (d.707–725) — settings:** giữ `GAME_EVAL_*` cho hậu ván, `RESIGN_*` cho đầu hàng; đổi mọi `EVAL_*` còn lại (nếu có) sang `GAME_EVAL_*`; không đổi tên `EVAL_LINE_INTERVAL`/`EVAL_SPIKE_THRESHOLD`; thêm `GAME_EVAL_ENABLED`, `GAME_EVAL_ASYNC`, `GAME_EVAL_CACHE_CAPACITY`, `AI_V2_ENABLED` (nếu tham chiếu v2).
26. [ ] **PG §7.3–7.8 (d.727–835) — API/UI/kế thừa/Unicode:** chốt `EvaluationScreen(Screen)` tạo sẵn một lần trong `App.__init__`; thêm `ScreenState.EVALUATION`; không dùng cờ boolean; không kế thừa quá `Screen`; mọi `Label`/`Button` có chữ Việt dùng `unicode=True` (kể cả `status_label` nếu thêm chuỗi tiếng Việt); giữ xử lý `handle_event` khi AI đang đi; layout kiểm ở 1280×720.
27. [ ] **PG §4.7 (d.417–421) và §9.10 Q9 (d.1174) — Story:** giữ quyết định Story deferred v1; ghi rõ không thêm nút Đánh giá/Đầu hàng vào `StoryGameScreen`; không gọi `EvaluationService` từ Story; giữ `STORY_AI_ENABLED` nguyên trạng; nêu điều kiện mở lại ở v2.
28. [ ] **PG §9.6.1 (d.1077–1087) — smoke test:** ghi rõ các test Undo sau thắng/hòa/COMPUTER X thắng/O thắng phải viết lại thành **Undo bị khóa**; giữ test Undo trước terminal (SELF_PLAY, cặp COMPUTER, Undo khi AI đang suy luận); thêm test resign/Undo terminal, async hủy/kết quả muộn, layout 1280×720, save cũ/mới.
29. [ ] **PG §9.6.3 (d.1113) — không cần torch:** bổ sung test chạy không có torch/checkpoint thiếu/hỏng/NaN/exception → `FallbackEvaluator`; test determinism; test `evaluator_id="fallback"`; test không cache fallback như model.
30. [ ] **PG §9.2–9.5 (d.978–1073) — lộ trình:** căn lại phase theo CP0–CP9 của tài liệu này; thêm cờ rollback `GAME_EVAL_ENABLED`, `GAME_EVAL_ASYNC`, `RESIGN_ENABLED`, `AI_V2_ENABLED`; mỗi phase có DoD và ước lượng công sức tương ứng §4.
31. [ ] **PG §9.9–9.10 (d.1148–1178) — rủi ro/câu hỏi mở:** cập nhật Q1 (hòa `S`), Q8 (timeout không kill thread), Q9 (Story deferred), bổ sung quyết định về v2 evaluator, cache, tương thích save cũ; liên kết §6 của tài liệu này.

---

## 4. Lộ trình triển khai hợp nhất

### 4.1 Nguyên tắc lộ trình

- **Không big-bang:** mỗi phase phải xanh `python src/smoke_test.py` (trừ các test terminal Undo được viết lại đúng ở phase P3/P7) và không hồi quy Story.
- **Tách kernel/domain khỏi UI:** P1–P2 xong và có test unit trước khi chạm `GameScreen`/`App`.
- **Cờ rollback mặc định an toàn:** mọi tính năng mới có thể tắt bằng hằng trong `settings.py`; không cần xóa code khi rollback.
- **Không sửa hai tài liệu AI/PG trong quá trình code:** mọi khác biệt phát sinh ghi vào tài liệu này hoặc issue riêng.

### 4.2 Bảng phase, phụ thuộc, song song, DoD và công sức

| Phase | Mốc / nội dung chính | Phụ thuộc | Có thể song song | Rollback flag | DoD (Definition of Done) | Ước lượng |
|---|---|---|---|---|---|---|
| **P0 — Chốt tích hợp** | Duyệt tài liệu này; chốt checklist §3; chốt Q1–Q8 §6; tạo nhánh/task. | — | — | — | Tài liệu được duyệt; không có thay đổi mã nguồn; danh sách file sẽ chạm được khóa. | 0,5–1 ngày |
| **P1 — Kernel `positionEval.py`** | `PositionState`, protocol `PositionEvaluator`, `FallbackEvaluator` xác định, `terminalClassic`, adapter `ClassicEvaluator` lazy; test không torch. | P0 | Song song P3 (Board) | `GAME_EVAL_ENABLED=False` (chưa nối UI) | Unit test: fallback deterministic; `v` hữu hạn ∈ [-1,1]; đổi dấu X đúng; không đột biến state; không import `pygame`/`gameEvaluation`; chạy được khi không có torch. | 2–3 ngày |
| **P2 — Domain `gameEvaluation.py`** | `EvalSnapshot`, `EvalFrame`, `TerminalInfo`, `GameEvaluation`; dựng timeline; clamp/round một lần; `R/Q/S`; `E_O=-E_X`; xử lý terminal/resign/hòa. | P1 | Song song P3, P5 (khung UI) | `GAME_EVAL_ENABLED=False` | Unit test: zero-sum mọi khung + cuối; terminal override không gọi evaluator; hòa; resign không tính `Q`; `Fraction` không làm tròn trung gian; `w_R/w_Q` validation; không đột biến snapshot. | 3–4 ngày |
| **P3 — `board.py` + save + Undo lock** | `end_reason`, `resigned_by`, `resign(loser)`, khóa `undo()` terminal, serialize tùy chọn, chuẩn hóa save cũ; sửa test terminal Undo. | P0 | Song song P1/P2 | `RESIGN_ENABLED=False` (ẩn nút; `resign()` vẫn có thể test nội bộ) | Test: SELF_PLAY người đang đi đầu hàng; COMPUTER chỉ X tới lượt X; AI không đầu hàng; Undo terminal trả `False`; save cũ mở được; save mới có `end_reason`/`resigned_by`; không tạo `.tmp`/không bẩn session khi terminal. | 2–3 ngày |
| **P4 — `evaluationService.py`** | Executor riêng `max_workers=1`; `request_id`/`history_id`; cache LRU theo khóa đầy đủ; hủy logic; bỏ kết quả muộn; không kill thread. | P2 | Song song P5 | `GAME_EVAL_ASYNC=False` (chạy đồng bộ để debug, có cảnh báo) | Test: không dùng chung `GameScreen._worker`; kết quả muộn bị bỏ sau Undo/Resign/ván mới; cache hit/miss đúng; không cache fallback như model; UI không bị chặn. | 2–3 ngày |
| **P5 — `EvaluationScreen` + `states.py` + `app.py` + settings** | `ScreenState.EVALUATION`; tạo sẵn `EvaluationScreen(Screen)` trong `App.__init__`; layout 1280×720; Unicode; nút Quay lại; hiển thị đang tính/lỗi. | P2 (dữ liệu), P4 (service) | Dựng khung UI song song P4 | `GAME_EVAL_ENABLED=False` (không hiện nút Đánh giá) | Test: chỉ một instance; chuyển state bằng enum; không dùng boolean; layout không tràn 1280×720; chữ Việt bằng `Label/Button(unicode=True)`; không gọi evaluator trực tiếp. | 3–4 ngày |
| **P6 — Tích hợp `gameScreen.py`/`flow.py` + adapter AI v1/v2** | Nút Đánh giá/Đầu hàng; hộp thoại xác nhận; khóa Undo; hủy inference; gọi service; adapter `ClassicEvaluator`/`SearchValueEvaluator`; cờ `AI_V2_ENABLED`. | P3, P4, P5, P1 | Test tích hợp song song P7 | `GAME_EVAL_ENABLED=False`, `RESIGN_ENABLED=False`, `AI_V2_ENABLED=False` | Test tích hợp SELF_PLAY/COMPUTER: ván thường, thắng, hòa, resign, Undo trước terminal, Undo terminal bị khóa; AI vẫn đi đúng; không hồi quy Story; thiếu torch/checkpoint lỗi → fallback. | 3–4 ngày |
| **P7 — Smoke test, QA, tài liệu** | Viết lại test terminal Undo; bổ sung ma trận §5; QA thủ công 1280×720; save cũ/mới; cập nhật tài liệu triển khai (không sửa AI/PG nếu chưa được phép). | P6 | — | Tắt cờ để so sánh hành vi cũ | `python src/smoke_test.py` xanh; checklist §5.4 đạt; không hồi quy Story; không lỗi font tiếng Việt; không rò rỉ worker/thread. | 2–3 ngày |
| **Tổng** | 8 phase | — | P1/P3; P2/P5; P4/P5; P6/P7 | — | Toàn bộ DoD + QA ký | **18–25 ngày người** |

### 4.3 Mốc phát hành

| Mốc | Sau phase | Giá trị có thể demo | Điều kiện chuyển mốc |
|---|---|---|---|
| **M1 — Lõi đánh giá** | P1–P2 | Tính `P_i/Q/R/S` từ snapshot, test unit không cần UI/torch. | Test zero-sum, terminal, fallback, không đột biến xanh. |
| **M2 — Luật chơi hậu ván** | P3 | Đầu hàng, khóa Undo terminal, save tương thích. | Test resign/undo/save cũ xanh; Story không đổi. |
| **M3 — Trải nghiệm đánh giá** | P4–P6 | Nút Đánh giá/Đầu hàng, màn hình timeline, async không chặn UI. | Test tích hợp Classic xanh; layout 1280×720 đạt; cờ rollback hoạt động. |
| **M4 — Phát hành v1** | P7 | Bản v1 Classic hoàn chỉnh, có thể tắt cờ. | Smoke test + QA thủ công + DoD §5.5 đạt. |

### 4.4 Cờ rollback và chiến lược quay lui

| Cờ | Mặc định | Tác dụng khi `False` | Cách quay lui |
|---|---|---|---|
| `GAME_EVAL_ENABLED` | `True` (khi phát hành v1; có thể `False` trong P1–P5) | Ẩn nút Đánh giá; không gọi `EvaluationService`; hành vi game cũ. | Đặt `False` trong `settings.py`, khởi động lại; không cần xóa dữ liệu. |
| `RESIGN_ENABLED` | `True` | Ẩn nút Đầu hàng; `Board.resign()` vẫn tồn tại cho test nhưng UI không gọi. | Đặt `False`; các ván đã resign vẫn đọc được nhờ `end_reason`/`resigned_by`. |
| `GAME_EVAL_ASYNC` | `True` | Chạy đánh giá đồng bộ (chỉ debug/hiệu năng thấp); UI có thể khựng ngắn; không dùng ở phát hành. | Đặt `False` tạm thời khi điều tra race; không thay đổi công thức. |
| `AI_V2_ENABLED` | `False` | Dùng `FallbackEvaluator`/`ClassicEvaluator` v1; không gọi search-value evaluator. | Đặt `False`; cache v2 tách biệt nên không ảnh hưởng cache v1. |
| `STORY_AI_ENABLED` | Giữ nguyên hiện tại | Không thay đổi gì thêm: v1 không chạm Story; cờ này vẫn điều khiển AI Story như trước. | Không đổi giá trị mặc định; nếu có sự cố Story, khôi phục đúng commit trước P6. |
| `AI_EVAL_CONTRACT_VERSION` | `1` | Nếu adapter trả `contract_version` khác, `gameEvaluation.py` từ chối và dùng fallback. | Tăng version khi đổi ngữ nghĩa `v`; rollback bằng cách hạ version + dùng adapter cũ. |
| `GAME_EVAL_CACHE_ENABLED` | `True` | Tắt LRU cache; chậm hơn nhưng dễ tái lập lỗi. | Đặt `False` để điều tra cache; không ảnh hưởng tính đúng đắn. |

**Nguyên tắc rollback:** không xóa `end_reason`/`resigned_by` khỏi save khi tắt cờ; save cũ vẫn đọc được; tắt cờ chỉ ẩn UI/gọi service, không thay đổi schema save hay `story.json`.

---

## 5. Kế hoạch kiểm chứng hợp nhất

### 5.1 Các test smoke hiện có phải viết lại (Undo sau terminal)

`src/smoke_test.py` hiện kiểm tra Undo **sau khi ván kết thúc** được phép mở khóa. Theo PG §2 A1–A6 (d.76–136) và §9.6.1 (d.1077–1087), các kỳ vọng này **mâu thuẫn** với luật khóa Undo terminal và phải viết lại; các test Undo **trước** terminal phải giữ nguyên.

| Vị trí hiện tại | Kỳ vọng cũ | Kỳ vọng mới bắt buộc | Ghi chú |
|---|---|---|---|
| `src/smoke_test.py` d.340–349 — SELF_PLAY X thắng rồi Undo | `game.undo_button.enabled`; click Undo → `STATUS_PLAYING`, `win_cells=[]`, `current_player=X`, ô thắng trống, `last_move` lùi, nhãn “Turn: X”. | Sau thắng: `board.is_over is True`; `board.status == STATUS_X_WINS`; `game.undo_button.enabled is False`; click nút Undo không đổi `grid/moves/status/win_cells/last_move`; `game.undo()` và `flow.undo()` trả `False`; `board.undo()` trả `None`; nhãn vẫn “X wins!”; không tạo `.tmp`/không đổi `dirty`. Sau đó `flow.new_game()` mới reset. | Thay toàn bộ khối d.340–349; giữ test Undo trước terminal ở d.307. |
| `src/smoke_test.py` d.469–479 — SELF_PLAY hòa bàn đầy rồi Undo | Click Undo → `STATUS_PLAYING`, `is_over=False`, `win_cells=[]`, `current_player=O`, ô cuối trống, nhãn “Turn: O”; đặt lại ô cuối → hòa. | Sau hòa: `board.status == STATUS_DRAW`; `board.is_over is True`; `undo_button.enabled is False`; click Undo không đổi `grid/moves/status`; `game.undo()`/`flow.undo()` trả `False`; `board.undo()` trả `None`; nhãn vẫn “Draw”; không có thay đổi session. Muốn chơi lại phải `new_game()`. | Thay khối d.469–479; giữ test tạo thế hòa. |
| `src/smoke_test.py` d.790–801 — COMPUTER X thắng rồi Undo | Click Undo → `STATUS_PLAYING`, `win_cells=[]`, `current_player=X`, `moves` còn `WIN_LENGTH*2-2`, ô thắng trống, nhãn “Your turn (X)”; AI không được gọi lại. | Sau X thắng: `STATUS_X_WINS`; `undo_button.enabled is False`; click Undo không đổi `moves/grid/status`; `game.undo()`/`flow.undo()` trả `False`; `board.undo()` trả `None`; `fake.calls` không tăng; nhãn vẫn “You win!”; không hủy/tăng `history_id` (vì early return trước `cancel_inference`). | Thay khối d.790–801; giữ test AI không gọi lại bằng cách `app.step()` và so `fake.calls`. |
| `src/smoke_test.py` d.803–823 — COMPUTER O thắng rồi Undo | Click Undo → `STATUS_PLAYING`, `win_cells=[]`, `current_player=X`, `moves` còn 8, hai ô bị xóa, nhãn “Your turn (X)”; AI không gọi lại. | Sau O thắng: `STATUS_O_WINS`; `undo_button.enabled is False`; click Undo không đổi `moves/grid/status`; `game.undo()`/`flow.undo()` trả `False`; `board.undo()` trả `None`; `fake.calls` không tăng; nhãn vẫn “AI wins!”. | Thay khối d.803–823. |
| `src/smoke_test.py` d.825–834 — Undo khi AI đang suy luận (trước terminal) | Click Undo → `moves=[]`, `current_player=X`, nhãn “Your turn (X)”, AI không đi muộn. | **Giữ nguyên hành vi**, bổ sung assert `cancel_inference()` được gọi, `history_id` tăng, yêu cầu đánh giá (nếu có) bị hủy, kết quả AI/đánh giá muộn bị bỏ. | Đây là test hồi quy quan trọng cho C5/C9. |
| Các test Undo trước terminal khác (SELF_PLAY d.307+, COMPUTER cặp nước) | Undo 1 nước/cặp nước bình thường. | **Giữ nguyên**; bổ sung kiểm tra `EvaluationService.cancel(history_id)` và không có kết quả cũ áp vào ván. | Không được vô tình khóa Undo giữa ván. |

> **Lưu ý:** nếu có test gọi trực tiếp `board.undo()` sau terminal ở nơi khác, phải đổi kỳ vọng thành `None` và trạng thái không đổi. Không xóa test cũ; chỉ thay kỳ vọng theo luật mới.

### 5.2 Ma trận test ưu tiên (invariant / unit / integration)

Ký hiệu ưu tiên: **P0** = chặn phát hành (phải xanh trước M3/M4); **P1** = quan trọng, phải xanh trước M4; **P2** = bổ sung/độ bền.

| ID | Ưu tiên | Tầng | Mục tiêu | Kịch bản cụ thể | Kỳ vọng |
|---|---|---|---|---|---|
| **T01** | P0 | Unit/integration | Zero-sum mọi khung và cuối ván | Với SELF_PLAY thắng, hòa, resign; COMPUTER X thắng/O thắng; kiểm mọi `EvalFrame` và `GameEvaluation`. | `e_x + e_o == 0`; `e_o == -e_x`; `P_i ∈ [-100,100]`; `R ∈ {-100,0,100}`; `S ∈ [-100,100]`; `E_X(final)=S`, `E_O(final)=-S`. |
| **T02** | P0 | Unit | Dấu góc nhìn X khi bên đi đổi | Fake evaluator trả `v_side_to_move` (ví dụ +0.4 khi bên đi có lợi); tạo `PositionState` cùng thế cờ nhưng `current_player="X"` và `"O"`; chạy adapter. | Adapter đổi dấu đúng: `v_X = +0.4` nếu bên đi là X, `-0.4` nếu bên đi là O; `P_i` dương khi X có lợi bất kể ai đang đi; không đổi dấu hai lần. |
| **T03** | P0 | Unit | Terminal override, không gọi evaluator | Evaluator giả ném exception/trả `NaN`/tăng bộ đếm; dựng ván kết thúc bằng chuỗi, hòa, resign. | Khung terminal không gọi evaluator (bộ đếm không tăng); `P_N=+100/-100/0`; resign `R=±100`; `source="terminal"/"resign"`; không có `NaN` lan vào `P/Q/S`. |
| **T04** | P0 | Unit | Fallback và tính xác định | Không có torch; checkpoint thiếu; checkpoint sai metadata; evaluator trả `None`, `NaN`, `inf`, ném exception; chạy cùng state 2 lần. | Chuyển `FallbackEvaluator`; `evaluator_id="fallback"`; kết quả lần 1 == lần 2; `v` hữu hạn ∈ [-1,1]; không crash; không cache fallback như model. |
| **T05** | P0 | Unit | Không đột biến đầu vào | Tạo `EvalSnapshot`/`PositionState` từ `Board`; gọi `evaluate`/`build_evaluation`; thử evaluator xấu cố sửa state (nếu có). | `Board.grid/moves/status/win_cells/last_move/current_player` không đổi; `GameSession` không đổi; `PositionState` là frozen/tuple; không có tham chiếu sống tới `Board`. |
| **T06** | P0 | Unit | Làm tròn một lần, half-away | `v = 0.005`, `-0.005`, `0.0049`, `-0.0049`, `1.0`, `-1.0`, `1.2`, `-1.2`; `S_raw` có `.5` và gần `.5`. | `P = +1/-1/0/0/+100/-100/+100/-100`; clamp trước khi nhân; `S` chỉ làm tròn một lần từ `Fraction`; không có dấu hiệu nhân 100 hai lần. |
| **T07** | P0 | Unit | Trọng số `w_R/w_Q` | `w_R=0.65,w_Q=0.35`; thử `w_R=0.5,w_Q=0.5`; `w_R=0.2,w_Q=0.8`; tổng ≠ 1; số âm. | Cấu hình hợp lệ dùng đúng; vi phạm (`w_R<=w_Q`, âm, tổng≠1) ghi log và dùng mặc định `0.65/0.35`; bên thắng luôn `S>0`, bên thua `S<0`. |
| **T08** | P0 | Unit | Resign không tính vào `Q` | Ván có 4 nước rồi X đầu hàng; ván đầu hàng ngay không nước; ván O đầu hàng SELF_PLAY. | Khung resign tách khỏi dãy nước đi; không tạo `q_k`; `Q` chỉ từ các nước trước đó; đầu hàng ngay `Q=0`; `R=±100`; `S` đúng dấu; `resigned_by` đúng. |
| **T09** | P1 | Unit | Hòa bàn đầy và quyết định Q1 | Ván hòa có `Q>0`, `Q<0`, `Q≈0`; kiểm `S`. | Theo mặc định: `R=0`, `S=round_half_away(w_Q*Q)`; nếu chốt Q1 “hòa tuyệt đối” thì test đổi thành `S=0`; tài liệu ghi rõ phương án đã chọn. |
| **T10** | P0 | Unit/integration | Save cũ/mới, không lưu điểm | Save cũ không có `end_reason`/`resigned_by`; save mới có resign; save đang chơi; save kết thúc bằng chuỗi/hòa; lưu rồi mở lại. | Save cũ mở được, mặc định `None`/suy ra đúng; save mới roundtrip đúng; không có khóa `P/Q/S` trong file save; mở lại tính lại được; `story.json` không đổi. |
| **T11** | P0 | Integration | Resign SELF_PLAY | X và O lần lượt là người đang đi; bấm Đầu hàng → Hủy; rồi bấm Đầu hàng → Xác nhận. | Hủy: không đổi gì. Xác nhận: `end_reason="resign"`, `resigned_by` đúng, `status` đối thủ thắng, `win_cells=[]`, `current_player`/`last_move` giữ nguyên; Undo bị khóa; mở Đánh giá được; `R` đúng. |
| **T12** | P0 | Integration | Resign COMPUTER và AI không đầu hàng | X tới lượt X bấm Đầu hàng; thử khi đang lượt AI; kiểm tra AI không bao giờ gọi `resign`. | Chỉ X tới lượt X được đầu hàng; khi lượt AI nút bị chặn/không có; AI không đầu hàng; xác nhận thì `cancel_inference()` + tăng `history_id`; kết quả AI muộn bị bỏ; `R=-100`; Undo khóa. |
| **T13** | P0 | Integration | Undo terminal paths | Chạy lại 4 test đã viết lại §5.1 + test `Board.undo()` trực tiếp sau terminal + test Undo trước terminal. | Terminal: `undo_button.enabled False`, `game.undo()/flow.undo() False`, `board.undo() None`, state không đổi, không `.tmp`/dirty, không gọi `cancel_inference`/`after_move`. Trước terminal: Undo vẫn hoạt động, hủy inference/đánh giá, tăng `history_id`. |
| **T14** | P0 | Integration | Async hủy/kết quả muộn | Fake evaluator chậm; mở Đánh giá; lần lượt Undo, Resign, Home, New Game trước khi kết quả trả về; sau đó để kết quả đến. | UI không treo; kết quả muộn bị bỏ do `request_id`/`history_id`; không cập nhật `EvaluationScreen` của ván mới; không sửa `Board`; executor đánh giá khác `GameScreen._worker`; không có thread bị kill cưỡng bức. |
| **T15** | P1 | Unit/integration | Cache key và LRU | Cùng state gọi 2 lần; đổi `rule_key`, `current_player`, `grid`, `win_length`, `evaluator_id`, `contract_version`; vượt capacity; fallback. | Cùng key + cùng evaluator → hit; khác bất kỳ thành phần nào → miss; v1/v2 không dùng chung cache; fallback không được lưu như model; LRU giới hạn đúng; có khóa thread-safe. |
| **T16** | P0 | Integration | Không hồi quy Story | Chạy toàn bộ test Story hiện có (`smoke_test.py` khoảng d.836–2111); kiểm `StoryGameScreen` không có nút Đánh giá/Đầu hàng; kiểm `StoryBattle` không gọi `.undo()`. | Tất cả test Story xanh; không có `EvaluationService`/`EvaluationScreen` trong luồng Story; `STORY_AI_ENABLED` giữ nguyên; không thay đổi `story.json` schema; không thêm save key Story. |
| **T17** | P1 | Integration/UI | Layout 1280×720 và Unicode | Mở `EvaluationScreen` ở 1280×720 với ván dài, tên tiếng Việt, trạng thái đang tính/lỗi/hoàn tất; kiểm rect các widget. | Không widget nào tràn ngoài màn hình/chồng nhau; chữ tiếng Việt hiển thị đủ dấu bằng `Label/Button(unicode=True)`; timeline cuộn/đọc được; nút Quay lại bấm được; không dùng font `Kenney Future` cho chữ Việt. |
| **T18** | P1 | Integration | State/navigation/pre-created screen | Kiểm `ScreenState.EVALUATION`; vào từ GAME; Esc/Back về GAME; vào lại; kiểm `App.screens` chỉ có một `EvaluationScreen`; kiểm không dùng boolean. | Chuyển state bằng enum; cùng một instance; không tạo lại màn hình; `App.dialog` vẫn là modal duy nhất; `in_game()`/`handle_key` không phá luồng thoát; không mở Evaluation từ START/STORY. |
| **T19** | P1 | Integration | Cờ AI v1/v2 và `_bot_eval` | `AI_V2_ENABLED=False`; `True` với fake search evaluator; thiếu torch/checkpoint lỗi; kiểm hội thoại bot. | Mặc định v1 dùng fallback/classic; v2 chỉ dùng khi bật và có evaluator hợp lệ; lỗi → fallback; `_bot_eval` vẫn theo góc nhìn bên đi cho `botDialogue.on_eval`, không bị đổi dấu nhầm; `S` không lấy từ `_bot_eval`. |
| **T20** | P2 | Integration | Tài nguyên/thread | Mở/đóng Đánh giá nhiều lần; thoát app; kiểm executor shutdown; kiểm cache. | Không rò rỉ thread; `EvaluationService.shutdown()` được gọi khi thoát; cache không vượt capacity; không có warning “QThread destroyed”/tương đương. |

### 5.3 Chiến lược test không cần torch

- **Mặc định:** `python src/smoke_test.py` phải chạy được trong môi trường **không cài torch** cho toàn bộ luồng Classic; chỉ các test tùy chọn của adapter AI mới `pytest.importorskip("torch")` hoặc bỏ qua có kiểm soát.
- **Fake evaluator:** dùng lớp trong test trả `v` cố định hoặc theo bảng; không đọc checkpoint; tiêm qua `EvaluationService(evaluator=...)`/`GameScreen` test hook (không thêm API công khai nếu không cần).
- **Fallback test:** gọi trực tiếp `FallbackEvaluator`; kiểm deterministic bằng cách chạy 2 lần và so tuple kết quả; kiểm không import `torch` bằng cách chạy trong subprocess với `sys.modules["torch"] = None` (hoặc monkeypatch import).
- **Không dùng `random`/thời gian thực** trong test đánh giá; nếu cần mô phỏng chậm, dùng `threading.Event`/hàng đợi có kiểm soát, không `sleep` dài.

### 5.4 Kiểm thử thủ công (QA) bắt buộc

1. **SELF_PLAY — luật `normal`:** chơi tới thắng; thử Undo trước khi thắng (được); thắng xong thử Undo (khóa); mở Đánh giá; xem timeline, điểm X/O, `S`; quay lại; New Game.
2. **SELF_PLAY — luật `vietnam`:** kiểm thắng chặn 2 đầu, thắng 6+; Undo terminal khóa; đánh giá đúng dấu; không lỗi font.
3. **SELF_PLAY — hòa bàn đầy:** kiểm Undo khóa; mở Đánh giá; kiểm `R=0`, `S` theo Q1; nhãn “Draw”.
4. **SELF_PLAY — đầu hàng:** X đầu hàng khi tới lượt X; O đầu hàng khi tới lượt O; hủy hộp thoại; xác nhận; kiểm trạng thái, Undo khóa, đánh giá mở được, `R=±100`, khung resign không tính Q.
5. **COMPUTER — thắng/thua:** X thắng, AI thắng; Undo terminal khóa; AI không bị gọi lại; mở Đánh giá; kiểm điểm.
6. **COMPUTER — đầu hàng:** chỉ X tới lượt X; khi AI đang suy luận không cho đầu hàng; xác nhận hủy inference; kết quả AI muộn không áp; AI không bao giờ đầu hàng.
7. **COMPUTER — Undo giữa ván:** Undo khi AI đang suy luận; Undo cặp nước; kiểm không có nước AI muộn, không có kết quả đánh giá cũ.
8. **Async:** mở Đánh giá khi đang tính; bấm Quay lại ngay; mở lại; kiểm không treo, không hiện kết quả cũ; tắt app khi đang tính.
9. **Save cũ/mới:** mở save cũ không có `end_reason`/`resigned_by`; chơi tiếp; lưu; mở lại; save có resign; kiểm không có điểm đánh giá trong file save; `story.json` không đổi.
10. **Layout/Unicode 1280×720:** mọi màn hình Đánh giá/Đầu hàng với tên người chơi tiếng Việt; không tràn/cắt chữ; font đủ dấu.
11. **Story regression:** vào Story hub, chơi thử battle; không có nút Đánh giá/Đầu hàng; AI Story vẫn hoạt động; Esc về hub/Start đúng.
12. **Không torch:** chạy game Classic không cài torch; mở Đánh giá; phải dùng fallback, không crash, không log lỗi chặn.

### 5.5 Tiêu chí thoát (exit criteria)

- Tất cả test **P0** xanh trong `python src/smoke_test.py` (hoặc bộ test headless tương đương) **không cần torch**.
- Tất cả test **P1** xanh trước M4; P2 có thể theo dõi sau phát hành nhưng không được gây crash.
- 12 mục QA thủ công §5.4 đạt, có biên bản kiểm tra 1280×720.
- Không hồi quy Story; `STORY_AI_ENABLED` mặc định không đổi; không sửa `story.json` schema.
- Cờ rollback `GAME_EVAL_ENABLED=False`, `RESIGN_ENABLED=False`, `AI_V2_ENABLED=False` đều cho hành vi cũ ổn định.

---

## 6. Quyết định mở và rủi ro

### 6.1 Quyết định mở cần chốt trước khi code

| ID | Quyết định | Phương án đề xuất (mặc định) | Phương án thay thế | Ảnh hưởng nếu chưa chốt | Hạn chốt |
|---|---|---|---|---|---|
| **Q1** | Điểm ván hòa `S` có được phản ánh `Q` không? | Giữ PG §5.6 (d.566–567): `R=0`, `S = round_half_away(w_Q·Q)`, tức hòa có thể lệch nhẹ trong `[-35, +35]`; hiển thị rõ “Hòa — điểm chất lượng”. | Ép `S=0` khi `R=0` (hòa tuyệt đối `0/0`), bỏ `Q` khỏi điểm cuối ván hòa. | Test T09 và thông điệp UI khác nhau; ảnh hưởng cách người chơi hiểu “tổng bằng 0”. | Trước P2 |
| **Q2** | Có kill thread đánh giá khi quá hạn không? | **Không** (PG Q8 d.1173): chỉ bỏ kết quả muộn bằng `request_id`/`history_id`; giới hạn cache; không dùng `ThreadPoolExecutor` kill cưỡng bức. | Thêm timeout mềm + bỏ qua kết quả; hoặc dùng process riêng (nặng, phức tạp). | Nếu chọn kill thread sẽ phức tạp, dễ treo; nếu không chốt, test async mơ hồ. | Trước P4 |
| **Q3** | Story có được đánh giá/đầu hàng trong v1 không? | **Không** — Story deferred; v1 chỉ Classic; giữ `STORY_AI_ENABLED` nguyên trạng. | Làm Story evaluation/resign ở v2 với adapter `StoryStateView` riêng. | Nếu cố làm v1 sẽ phình phạm vi, đụng `StoryBattle`/`StoryGameScreen`, rủi ro hồi quy cao. | Trước P0 |
| **Q4** | Có bật evaluator AI v2 (search-based) trong v1 không? | **Không** — `AI_V2_ENABLED=False`; v1 dùng `FallbackEvaluator`/`ClassicEvaluator` v1. | Bật v2 khi có checkpoint và test riêng; vẫn giữ fallback. | Nếu bật sớm, phải kiểm thêm chất lượng/dấu/độ trễ của model; không chặn v1. | Trước P6 |
| **Q5** | `ClassicEvaluator` v1 dùng model nào? | Dùng `FallbackEvaluator` xác định cho v1; adapter model (`caro_model.pth`/`vncaromodel.pth`) là tùy chọn lazy, lỗi → fallback. | Dùng thẳng `search_meta["value"]` của `ModelPlayer` làm v1 (rủi ro phụ thuộc torch/độ trễ). | Ảnh hưởng test không torch và chất lượng điểm; cần chốt để tránh hai fallback. | Trước P1 |
| **Q6** | Có lưu `GameEvaluation` vào save không? | **Không** — chỉ lưu `end_reason`/`resigned_by` tùy chọn; mở lại tính lại từ `moves`. | Lưu cache điểm (không khuyến nghị: phình save, lệch phiên bản evaluator). | Nếu lưu, phải có version evaluator và migration; nếu không, save cũ/mới đơn giản. | Trước P3 |
| **Q7** | Ai được đầu hàng trong SELF_PLAY? | Người **đang tới lượt** (PG §3): X khi tới lượt X, O khi tới lượt O; không cho bên không tới lượt đầu hàng. | Cho phép bất kỳ bên nào bấm đầu hàng (dễ hiểu nhầm, không khuyến nghị). | Ảnh hưởng UI nút Đầu hàng và test T11; cần chốt với PG §3. | Trước P3 |
| **Q8** | `status_label` và nhãn mới có dùng tiếng Việt không? | Dùng `Label(unicode=True)`/`Button(unicode=True)` cho mọi chuỗi tiếng Việt; giữ chuỗi tiếng Anh hiện có nếu không đổi UX. | Đổi toàn bộ nhãn sang tiếng Việt (cần rà soát test chuỗi hiện có). | Nếu không chốt, dễ dùng `Kenney Future` thiếu dấu; test chuỗi cũ có thể vỡ. | Trước P5 |
| **Q9** | Có giữ `EVAL_LINE_INTERVAL`/`EVAL_SPIKE_THRESHOLD` nguyên tên không? | **Có** — thuộc hội thoại bot; mọi thứ hậu ván dùng `GAME_EVAL_*`; đầu hàng dùng `RESIGN_*`; AI dùng `AI_*`/`AI_EVAL_*`. | Đổi tên biến cũ (phá vỡ cấu hình/người dùng, không khuyến nghị). | Nếu không chốt, dễ đặt trùng tên hoặc hiểu nhầm `EVAL_*` là hậu ván. | Trước P5 |
| **Q10** | Có cần `AI_EVAL_CONTRACT_VERSION` ngay v1 không? | Có — kiểm tra ở adapter boundary; khác version → fallback; đơn giản, chuẩn bị cho v2. | Bỏ qua ở v1, thêm khi có v2. | Nếu bỏ, v2 dễ trộn cache/ngữ nghĩa cũ; nếu thêm, chi phí rất nhỏ. | Trước P1 |

### 6.2 Bảng rủi ro

| Rủi ro | Xác suất | Tác động | Dấu hiệu / trigger | Giảm thiểu |
|---|---|---|---|---|
| **R1 — Hai nguồn đánh giá vẫn tồn tại** (ai đó giữ `HeuristicClassicEvaluator`/`toGameEvaluation` song song) | Trung bình | Cao: HUD/bot và màn đánh giá lệch nhau, khó debug | Có hai hàm fallback; `S` khác `P` bất thường; test T04/T06 không thống nhất | Checklist §3 bắt buộc; review PR chặn import `positionEval` từ `gameEvaluation` ngoài protocol; một `FallbackEvaluator` duy nhất. |
| **R2 — Làm tròn hai lần / lệch dấu** | Trung bình | Cao: điểm sai, vi phạm zero-sum | `P_i` lệch 1 đơn vị; `E_X+E_O != 0`; dấu đổi khi bên đi đổi | Hợp đồng `v` thô; test T02/T06; chỉ `gameEvaluation.py` được gọi `round_half_away`; review code tìm `*100`/`round` ngoài domain. |
| **R3 — Resign không nhất quán giữa AI và PG** | Trung bình | Cao: khung resign bị tính vào Q, hoặc AI tự tạo terminal, hoặc Undo mở khóa | Test T08/T11/T12 thất bại; save có `resigned_by` sai; AI gọi `resign` | PG §3 là chuẩn; `Board.resign` là nơi duy nhất tạo metadata; AI không có quyền gọi; test tích hợp bắt buộc. |
| **R4 — Race async: kết quả muộn ghi đè ván mới/Undo** | Trung bình | Cao: hiển thị điểm cũ, sửa nhầm state | Test T14 thất bại; mở lại Đánh giá thấy điểm ván trước | `request_id` + `history_id` + `board_version`; kiểm tra lại `board.is_over` trước khi áp; executor riêng; test với evaluator chậm. |
| **R5 — UI treo khi đánh giá hoặc AI suy luận** | Trung bình | Trung bình–cao: trải nghiệm tệ | Vòng lặp sự kiện khựng; test T14/T20 không đạt | Không gọi evaluator trên main thread; `EvaluationService` executor riêng; không dùng chung `GameScreen._worker`; giới hạn cache; đo thời gian phản hồi. |
| **R6 — Không có torch/checkpoint lỗi làm crash Classic** | Trung bình | Cao: người dùng không mở được game/đánh giá | ImportError/OSError/NaN khi mở Đánh giá | `FallbackEvaluator` thuần Python; adapter lazy bắt mọi exception; test T04/T16; `AI_V2_ENABLED=False` mặc định. |
| **R7 — Hồi quy Story do vô tình dùng chung code** | Thấp–trung bình | Cao: hỏng campaign, test Story đỏ | Test T16 đỏ; `StoryGameScreen` gọi `EvaluationService`; `StoryBattle.undo` bị gọi | Không chạm Story trong v1; giữ `STORY_AI_ENABLED`; test Story trong smoke; review diff `story*.py` phải rỗng. |
| **R8 — Xung đột tên settings/state** | Trung bình | Trung bình: cấu hình sai, khó bảo trì | Có `EVAL_*` mới trùng/nhầm với bot dialogue; thêm state ngoài enum; tạo màn hình mỗi lần | Checklist §3; namespace `GAME_EVAL_*`/`RESIGN_*`/`AI_*`; `ScreenState.EVALUATION` duy nhất; test T18. |
| **R9 — Save cũ không mở được hoặc save mới phình** | Thấp–trung bình | Cao: mất dữ liệu người chơi | `load_state` lỗi với save cũ; file save có `P/Q/S`; `story.json` đổi | Chỉ thêm khóa tùy chọn; chuẩn hóa khi đọc; test T10; không lưu điểm; giữ nguyên `story.json`. |
| **R10 — Layout 1280×720 tràn/cắt chữ tiếng Việt** | Trung bình | Trung bình: khó đọc, không đạt QA | Widget ngoài màn hình; dấu tiếng Việt thành ô vuông | Dùng `Label/Button(unicode=True)`; test T17; QA thủ công §5.4 mục 10; kiểm cả tên dài. |
| **R11 — Cache phình hoặc cache sai khóa** | Thấp–trung bình | Trung bình: tốn RAM hoặc điểm sai | Cache hit sai khi đổi luật/bên đi/evaluator; RAM tăng | Khóa đầy đủ gồm `evaluator_id`/`contract_version`/toàn bộ state; LRU có capacity; test T15; tắt cache bằng cờ khi điều tra. |
| **R12 — Phạm vi phình sang Story/v2 làm trễ v1** | Trung bình | Trung bình–cao: không kịp mốc M4 | PR chạm `story*.py`; thêm `evaluateStory` vào v1; bật `AI_V2_ENABLED` mặc định | Chốt Q3/Q4; checklist §3; DoD từng phase; cờ rollback; tách task v2 sau M4. |
| **R13 — Test cũ Undo terminal bị “sửa cho xanh” sai cách** | Thấp–trung bình | Cao: mất luật khóa Undo | Test bị xóa thay vì đổi kỳ vọng; `board.undo()` vẫn mở khóa terminal | Checklist §3 mục 28; §5.1 ghi rõ thay kỳ vọng, không xóa; review diff `smoke_test.py`; test T13. |
| **R14 — Điểm hòa gây tranh cãi với yêu cầu “tổng = 0”** | Trung bình | Trung bình: hiểu nhầm sản phẩm | Người dùng thấy hòa nhưng `S != 0`; phản hồi QA | Chốt Q1 trước P2; UI ghi rõ “Hòa — điểm chất lượng”; nếu chọn phương án thay thế thì đổi test T09 và tài liệu. |

### 6.3 Kết luận

Tài liệu này chốt **một** đường ống đánh giá: `positionEval.py` cung cấp giá trị thô theo góc nhìn X; `gameEvaluation.py` sở hữu timeline, làm tròn một lần và `P/Q/R/S`; `evaluationService.py` chạy nền tách biệt; `evaluationScreen.py` chỉ hiển thị; `Board` sở hữu trạng thái đầu hàng và khóa Undo terminal. Các xung đột C1–C12 được phán quyết dứt điểm, checklist §3 chỉ rõ chỗ cần sửa trong hai tài liệu cũ (không sửa trong bước này), lộ trình §4 chia phase có cờ rollback và DoD, còn §5 khóa hành vi bằng test ưu tiên P0–P2 và QA thủ công. Điều kiện để bắt đầu code là chốt Q1–Q10 (tối thiểu Q1, Q3, Q4, Q5, Q7) và duyệt checklist §3.

