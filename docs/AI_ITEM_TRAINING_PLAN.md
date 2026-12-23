# Kế hoạch huấn luyện AI cho Story Mode (Items & Combat)

Tài liệu này là kế hoạch kỹ thuật để huấn luyện AI biết **kết hợp đặt quân và sử dụng vật phẩm**
theo `game_mechanics_items_specification (2).md`, phục vụ cho Story Mode (3 màn: Normal Enemy,
Boss, Final Boss). Hiện tại Story Mode chạy chế độ 2 người chơi cục bộ (người thứ hai điều khiển
quân địch) để luật và giao diện ổn định trước; khi AI sẵn sàng, chỉ cần thay người chơi thứ hai
bằng policy đã huấn luyện mà không đổi luật.

Mục tiêu cuối cùng:

- Một policy duy nhất (hoặc một checkpoint theo giai đoạn) điều khiển quân địch trong Story Mode,
  biết chọn nước đi trên bàn cờ **và** thời điểm/loại vật phẩm để dùng.
- Tương thích với hạ tầng `ModelPlayer` hiện có: cùng kiến trúc `GomokuNet` (15×15, 3 kênh
  `own, enemy, empty`, 32 kênh, 5 residual block, policy/value head) để có thể khởi tạo từ
  `caro_model.pth` / `vncaromodel.pth`.
- Không phá vỡ PvP, Vs AI và các checkpoint hiện tại.

---

## 1. Đặc tả bài toán dưới dạng MDP

### 1.1. Tác nhân & lượt

- Mỗi bên (`X` = Player, `O` = Enemy) có HP, base DMG, Combo, 3 ô vật phẩm độc lập.
- Story Mode dùng **Normal rule** (5+ quân liên tiếp), nhưng khi có hàng 5:
  - Gây `base_dmg + combo` (trước khi tăng combo), sau đó **xóa hàng 5** khỏi bàn cờ.
  - Combo của bên đó `+1`.
  - Kết thúc lượt không tạo được hàng 5 → Combo về `0`.
- Một lượt của một bên gồm:
  1. (Tùy chọn) dùng **tối đa 1 vật phẩm** nếu không bị chặn và vật phẩm không passive.
  2. Đặt 1 quân vào ô trống → kết thúc lượt.
  - Ngoại lệ: nếu đang bị **Lock** (không được đặt quân), bên đó vẫn được dùng tối đa 1 vật
    phẩm rồi bấm **End Turn**.
  - **Dark lock** bỏ qua toàn bộ lượt kế tiếp (không đặt quân, không dùng vật phẩm), reset
    Combo của bên bị khóa.
- Khi bàn cờ đầy mà không có hàng 5 (không thể đi): bên đến lượt nhận
  `2 × base_dmg đối thủ`, bàn cờ reset, vẫn tiếp tục lượt với bàn mới.
- Trận kết thúc khi một bên HP về `0` (Cheat sheet có thể cứu 1 lần/copy trừ khi đang bị
  Chocolate bar chặn). Chết cả hai do Calculus test = Draw.

Điểm quyết định của policy vì vậy là **từng nước đi nguyên tử** trong một lượt:

- `PLACE(cell)` — 225 hành động (ô trống), kết thúc lượt; có thể gây damage + xóa hàng 5.
- `USE_ITEM(slot)` — 3 hành động (slot 0/1/2), chỉ hợp lệ khi `can_use_item(current_player, slot)`.
- `END_TURN` — 1 hành động, chỉ hợp lệ khi đang bị Lock (`can_end_turn()`).

Tổng không gian hành động: **229**.

> Lưu ý: dùng vật phẩm **trước** khi đặt quân. Sau khi đặt quân, lượt kết thúc ngay, nên
> policy chỉ cần tối đa 2 quyết định trong một lượt (dùng item → đặt quân). Khi bị Lock: dùng
> item → End Turn (hoặc End Turn luôn).

### 1.2. Quan sát (State)

Trạng thái đầy đủ là Markov (mọi thứ đều nhìn thấy được; các yếu tố ngẫu nhiên chỉ nằm ở
chuyển trạng thái):

1. **Bàn cờ 15×15**: giữ nguyên 3 kênh `own, enemy, empty` như `encode(cells, player)` của
   `ModelPlayer` (góc nhìn của bên đang ra quyết định).
2. **Vector số (numeric features)** — ghép từ `StoryBattle`:
   - `hp_own / max_hp_own`, `hp_enemy / max_hp_enemy`, `bars_own`, `bars_enemy`
     (Final Boss có 2 thanh × 250 HP).
   - `base_damage_own`, `base_damage_enemy` (chuẩn hóa /50).
   - `combo_own`, `combo_enemy` (chia cho 10).
   - `turn_index_own`, `turn_index_enemy`, `item_used_this_turn`.
   - **3 slot vật phẩm của mình** và **3 slot vật phẩm đối thủ**: one-hot 13 item + 1 cho
     `None` → `6 × 14 = 84` chiều.
   - **Hiệu ứng đang hoạt động** cho từng bên:
     - Shield (bool), thời gian còn lại tới hết turn đối thủ.
     - Holy water (bool), thời gian còn lại tới hết lượt kế tiếp của bản thân.
     - Move lock (bool).
     - Dark lock (bool).
     - Chocolate bar: có đang chặn không (bool) + thời gian còn lại + ai là người đặt.
     - Tổng cộng khoảng 12–16 chiều.
   - Tổng vector số khoảng **110–120 chiều**.
3. (Tùy chọn) lịch sử vài sự kiện gần đây (item vừa dùng, damage vừa nhận) nếu muốn policy
   "đọc" được chuỗi combo; giai đoạn đầu không bắt buộc vì bàn cờ + Combo đã đủ thông tin.

**Quy ước chuẩn hóa**: mọi feature số đưa về `[-1, 1]` hoặc `[0, 1]` cố định bằng hằng số trong
`settings.py` (không dùng running mean khi deploy để tránh lệch giữa train/inference).

### 1.3. Hành động hợp lệ (Action Mask)

Mask 229 chiều với quy tắc khớp **chính xác** `StoryBattle`:

- `PLACE(cell)`: hợp lệ khi `not battle.is_over`, `not battle.move_locked(current_player)`,
  ô trống (`grid[r][c] == EMPTY`). Nếu ô đã có quân → mask 0.
- `USE_ITEM(slot)`: đúng bằng `battle.can_use_item(current_player, slot)` (không passive, chưa
  dùng item nào trong lượt, không bị Chocolate bar chặn, ô không rỗng).
- `END_TURN`: đúng bằng `battle.can_end_turn()`.

Bắt buộc: softmax chỉ trên các hành động có mask 1; mọi mẫu rollout phải kiểm tra
`mask.sum() >= 1`. Khi `battle.is_over` thì không gọi policy nữa.

### 1.4. Chuyển trạng thái & yếu tố ngẫu nhiên

- `PLACE`: đặt quân, phát hiện hàng 5 (`Board.last_line`), tính damage, xóa hàng, rồi
  `_finish_turn` + `_begin_turn` (xử lý Combo, hết hiệu ứng, Dark lock tự động skip, phạt
  "không thể đi" nếu bàn đầy).
- `USE_ITEM(slot)`: tiêu hao slot, áp dụng hiệu ứng; các item ngẫu nhiên:
  - Bad apple: 80% +2 damage.
  - MU Jersey: 50% tự đánh mình / 50% đánh đối thủ.
  - Calculator: chọn 1 ô chiếm dụng ngẫu nhiên.
- Khởi đầu trận: 3 item ngẫu nhiên/bên theo trọng số Epic 0.2 / Heal 0.4 / Other 1.0.
- Vì vậy môi trường là **MDP ngẫu nhiên, quan sát đầy đủ**. Có thể tách thành:
  - Trạng thái quyết định (trước khi chọn action).
  - Chance node (sau khi action gây random) — trong PPO chỉ cần cộng reward/transition
    bình thường, bootstrap value tại trạng thái kế tiếp.
  - Trong MCTS (nếu dùng) cần xử lý chance node bằng cách lấy mẫu hoặc kỳ vọng; với các item
    ngẫu nhiên đơn giản, lấy mẫu 1–2 lần hoặc dùng expected value cho Bad apple/MU Jersey.

### 1.5. Reward

Khuyến nghị **sparse terminal + potential-based shaping** để không làm lệch policy tối ưu:

- Terminal: thắng `+1`, thua `−1`, hòa `0`.
- Shaping theo thế năng (potential-based):
  `Φ(s) = w_hp * (hp_own/max_own − hp_enemy/max_enemy) + w_combo * (combo_own − combo_enemy) * 0.05`
  `r_shaping = γ Φ(s') − Φ(s)`.
  Giá trị khởi đầu gợi ý: `w_hp = 0.5`, `w_combo = 0.05`.
- Có thể thêm phạt nhỏ cho hành động không tiến triển (ví dụ `−0.001` mỗi lần End Turn) để
  tránh lạm dụng Lock; nhưng phải kiểm tra không tạo reward hacking (cố tình kéo dài trận).
- Không thưởng trực tiếp cho việc dùng item (tránh policy spam item vô nghĩa); để kết quả trận
  và HP quyết định.

---

## 2. Kiến trúc mạng đề xuất

Tận dụng tối đa `GomokuNet` trong `src/modelPlayer.py`:

```
Board (3×15×15) ──► Conv3×3 ──► 5 × ResidualBlock(32) ──┬──► Policy Conv (board) ──► 225 logits
                                                        ├──► Value Conv ──► flatten 225 ─┐
Numeric state (D) ──► MLP D→128→128 ────────────────────┴──► concat ──► Value MLP ──► 1 value
                                                        └──► Item/Action MLP ──► 4 logits
```

- **Board head**: giữ nguyên `policy_conv1/2` → 225 logits cho `PLACE(cell)`.
- **Item/End head**: lấy feature số sau MLP + pool của trunk (global average pool của 32 kênh
  hoặc flatten value feature) → MLP `(D_mlp + 32) → 64 → 4` cho `USE_ITEM(0..2)` + `END_TURN`.
  - Gộp 225 + 4 = 229 logits, áp mask chung rồi softmax. Cách này giữ tương thích tối đa với
    policy board của checkpoint cũ (có thể khởi tạo `policy_conv` từ `caro_model.pth`).
- **Value head**: thay `value_fc1` hiện tại (chỉ nhận 225 chiều từ board) bằng việc nối thêm
  numeric embedding 128 chiều: `(225 + 128) → 128 → 1`. Cần checkpoint mới cho Story; không ghi
  đè định dạng checkpoint cũ.
- **Metadata checkpoint gợi ý**:
  ```python
  {
    "format_version": 92,
    "rule": "story-normal",
    "encoding": "own,enemy,empty+numeric-v1",
    "board_size": 15,
    "channels": 32,
    "blocks": 5,
    "numeric_dim": D,
    "item_order": ["cookie", "apple", ..., "chocolate_bar"],
  }
  ```
  `ModelPlayer` hiện kiểm tra `format_version` và `rule`; Story cần loader riêng hoặc mở rộng
  `CHECKPOINT_RULES` để không chấp nhận nhầm checkpoint thường.

### Phương án đơn giản hơn (baseline nhanh)

Nếu muốn có AI dùng item sớm trước khi huấn luyện end-to-end:

- Giữ nguyên `GomokuNet` cho board (policy 225 + value).
- Thêm một **item policy rule-based / MLP nhỏ** quyết định dùng item hay không dựa trên state
  numeric (ví dụ: heal khi HP thấp; shield khi đối thủ có Combo cao; calculus khi cả hai thấp;
  bad apple khi có thể kết liễu; lock khi đối thủ sắp tạo threat; chocolate khi đối thủ có
  Cheat sheet / hiệu ứng mạnh).
- Dùng baseline này làm đối thủ tập luyện & mốc đánh giá cho giai đoạn học sâu.

---

## 3. Môi trường huấn luyện & hiệu năng

### 3.1. Tách rules engine khỏi pygame

`StoryBattle` hiện gắn với `Board` (pygame Sprite, load ảnh, `_redraw`) nên chậm nếu chạy hàng
triệu bước. Kế hoạch:

1. Tạo module thuần Python/NumPy `storyCore.py` (hoặc refactor `StoryBattle`) chứa toàn bộ luật
   + item + RNG + action mask, không import pygame, không load asset.
2. `StoryBattle` (UI) chỉ là lớp mỏng bọc `storyCore` và đồng bộ sang `Board` để vẽ.
3. Bộ test parity: chạy cùng chuỗi seed/action trên `StoryBattle` và `storyCore`, so sánh HP,
   Combo, item, hiệu ứng, trạng thái bàn cờ — đảm bảo không lệch luật.
4. Hoặc tối thiểu: môi trường train dùng `StoryBattle` với SDL dummy, nhưng chấp nhận chậm hơn
   ~50–100×; chỉ phù hợp prototype nhỏ.

### 3.2. Interface môi trường

```python
obs = env.reset(stage_index, seed)        # -> observation dict {board, numeric, mask}
obs, reward, done, info = env.step(action)  # action in 0..228
```

- Hỗ trợ batch/vector env (8–64 bản song song, mỗi bản 1 trận; có thể dùng multiprocessing hoặc
  gom batch qua NumPy).
- Tự động chọn bên điều khiển (AI đi O, người đi X khi triển khai; self-play đi cả hai bên).
- Seed cố định cho mỗi ván để tái lập kết quả đánh giá.
- Cung cấp `legal_actions()` và kiểm tra assertion không có action ngoài mask.

---

## 4. Lộ trình huấn luyện

### Giai đoạn 0 — Hạ tầng & đánh giá (1–2 ngày)

- Hoàn thiện `storyCore.py` + parity test với `StoryBattle` (nằm trong `smoke_test.py`).
- Viết encoder observation cố định, lưu `numeric_dim`, `item_order`.
- Xây các bot đối thủ để làm benchmark:
  1. `RandomBot` (hành động hợp lệ ngẫu nhiên).
  2. `GreedyBoardBot` (chỉ đặt quân theo heuristic `rank` / `point` hiện có, không item).
  3. `HeuristicItemBot` (board heuristic + luật dùng item thủ công).
  4. `PastCheckpointBot` (các policy cũ trong league).
- Định nghĩa script đánh giá round-robin, tính win-rate, Elo, HP margin, số lượt trung bình.

### Giai đoạn 1 — Khởi tạo từ checkpoint board (2–3 ngày)

- Load `caro_model.pth` (freestyle) vào trunk + board policy head.
- Đóng băng trunk một thời gian ngắn hoặc fine-tune với learning rate nhỏ.
- Khởi tạo item/end head ngẫu nhiên; value head mới với numeric input.
- **Behavioral cloning / warm-up**:
  - Thu thập dữ liệu từ `HeuristicItemBot` (ít nhất 100k–500k quyết định) trên cả 3 màn.
  - Train cross-entropy cho board policy (từ dữ liệu bot hoặc từ checkpoint board hiện có)
    và cho item head (bắt chước heuristic).
  - Kiểm tra policy sau warm-up không tệ hơn bot board thuần.

### Giai đoạn 2 — Self-play PPO (chính)

Đề xuất **PPO với action masking** (ổn định với yếu tố ngẫu nhiên của item, dễ mở rộng) trước,
sau đó mới cân nhắc MCTS expert iteration nếu cần tăng độ mạnh.

- Mỗi ván: self-play 2 bên dùng cùng policy hiện tại (hoặc policy cũ trong league với xác suất
  nhất định); cả hai bên có thể dùng item.
- Thu rollout song song, tính GAE (`γ = 0.995`, `λ = 0.95`).
- PPO loss: clipped ratio `ε = 0.2`, value loss MSE, entropy bonus `0.01` giảm dần về `0.001`.
- Chuẩn hóa advantage theo batch; gradient clip `0.5`.
- Optimizer AdamW, `lr = 3e-4` (warm-up) → `1e-4`, batch 256–1024 quyết định, 4–8 epoch/update.
- Curriculum theo màn (xem mục 5): bắt đầu Stage 1 (Normal Enemy), sau khi đạt ngưỡng mới mở
  Stage 2/3 và lấy mẫu hỗn hợp cả 3 màn.
- Lưu checkpoint mỗi 100k–200k bước; đánh giá định kỳ với toàn bộ benchmark + checkpoint cũ.

### Giai đoạn 3 — League & chống quên lãng

- Duy trì pool gồm: checkpoint hiện tại, 5–10 checkpoint gần nhất, các bot heuristic, có thể
  thêm "exploiter" chuyên khai thác điểm yếu (ví dụ spam Lock/Shield).
- Mỗi trận self-play lấy ngẫu nhiên đối thủ từ pool với tỉ lệ: 50% bản hiện tại, 30% checkpoint
  cũ, 20% heuristic.
- Theo dõi "forgetting": win-rate trên từng màn và từng đối thủ không được giảm quá ngưỡng.

### Giai đoạn 4 — Tinh chỉnh và tích hợp

- Đánh giá trên đúng thông số Story (Player HP 100 / DMG 10; Normal Enemy 100/7; Boss 200/15;
  Final Boss 500 tổng (2 thanh × 250)/25).
- Có thể dùng 1 checkpoint chung cho cả 3 màn (stage features đã nằm trong numeric state) hoặc
  1 checkpoint/màn nếu chất lượng chênh lệch lớn.
- Đo latency CPU (mục tiêu < 100 ms/nước, lý tưởng < 30 ms) và kích thước checkpoint.
- Viết adapter `StoryModelPlayer` (hoặc mở rộng `ModelPlayer`):
  - Nạp lazy giống `GameScreen._opponents`.
  - Trả về action từ policy (có thể dùng hybrid search cho board, nhưng item head lấy từ policy
    / MCTS).
  - Fallback sang `HeuristicItemBot` nếu không tìm thấy checkpoint.
- Trong `StoryGameScreen`: thay nhánh điều khiển Enemy (hiện là click của người thứ hai) bằng
  policy khi bật cờ `settings.STORY_AI_ENABLED` và có model; giữ nguyên luật, hook `_after_action`.
  Có thể giữ chế độ 2 người chơi cục bộ làm lựa chọn/tùy chọn.

---

## 5. Curriculum & cấu hình huấn luyện

| Màn | Stage | Đối thủ | HP | Base DMG | Ghi chú |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Normal Enemy | O | 100 | 7 | Stage khởi đầu, item đơn giản |
| 2 | Boss | O | 200 | 15 | Trận dài hơn, cần quản lý HP/item |
| 3 | Final Boss | O | 250 × 2 | 25 | 2 giai đoạn, burst damage lớn |

- **Bước 1**: chỉ Stage 1, đối thủ là `GreedyBoardBot` → `HeuristicItemBot`.
- **Bước 2**: Stage 1 + 2, đối thủ self-play, tỉ lệ lấy mẫu ván theo màn 50/50.
- **Bước 3**: cả 3 màn, lấy mẫu đều hoặc theo tỉ lệ khó (30/30/40), đối thủ trộn self-play +
  heuristic + league.
- **Bước 4**: huấn luyện với Random item seeds/khởi đầu (môi trường vốn đã random), kiểm tra
  độ ổn định qua nhiều seed; không cần thay đổi chỉ số stage để giữ đúng spec.

Siêu tham số khởi điểm:

```yaml
total_steps: 5e6 - 2e7 (tùy ngân sách GPU/CPU)
parallel_envs: 16 - 64
gamma: 0.995
gae_lambda: 0.95
clip_eps: 0.2
lr: 3e-4 -> 1e-4 (cosine)
entropy_coef: 0.01 -> 0.001
value_coef: 0.5
max_grad_norm: 0.5
batch_actions: 512 - 2048
epochs: 4
minibatch: 256
eval_every: 100k steps (200 ván/màn/đối thủ)
```

Ước lượng ngân sách: mỗi trận Story trung bình 20–60 lượt (tùy HP và item); 5e6 quyết định
tương đương khoảng 100k–200k ván self-play. Với 32 env song song, tốc độ mong đợi phụ thuộc
`storyCore.py` (mục tiêu 1e3–1e4 quyết định/giây trên CPU 8 nhân; nhanh hơn nhiều nếu GPU cho
policy).

---

## 6. Đánh giá & tiêu chí chấp nhận

### Chỉ số

- Win-rate theo từng màn/từng đối thủ (Random, Greedy, Heuristic, past checkpoints).
- Trung bình HP còn lại khi thắng, thời gian trận, tỉ lệ hòa.
- Tỉ lệ sử dụng từng item và số item dùng/trận (chẩn đoán spam hoặc bỏ qua item).
- Tỉ lệ hành động bị mask chọn (phải luôn = 0).
- Elo nội bộ giữa các checkpoint (từ round-robin).
- Latency inference (ms/nước), RAM/VRAM sử dụng.

### Tiêu chí tối thiểu trước khi tích hợp

- Không có lỗi bất biến: HP ≥ 0, item slot hợp lệ, mask đúng, game luôn kết thúc hữu hạn.
- ≥ 95% thắng `RandomBot` trên mọi màn.
- ≥ 75% thắng `GreedyBoardBot` (không item) trên mọi màn.
- ≥ 60% thắng `HeuristicItemBot` trên Stage 1 & 2, ≥ 50% trên Final Boss (hoặc ngang bằng
  bot ở lần đầu, cải thiện dần).
- Không giảm quá 5% win-rate so với checkpoint trước trên bất kỳ màn nào (chống regression).
- Smoke test: thêm `FakeOpponent`/bot cố định để kiểm tra luồng Story Mode với AI không phụ
  thuộc checkpoint thật.

---

## 7. Rủi ro & giảm thiểu

| Rủi ro | Ảnh hưởng | Giảm thiểu |
| :--- | :--- | :--- |
| Lệch luật giữa môi trường train và `StoryBattle` | Policy học luật sai | Tách `storyCore.py` dùng chung + parity test trong `smoke_test.py` |
| Policy bỏ qua item hoặc spam item | Chất lượng kém | Entropy bonus, warm-start từ `HeuristicItemBot`, theo dõi tỉ lệ dùng item |
| Mất cân bằng khối lượng hành động (225 ô vs 3 item) | Item head hiếm khi được chọn | Factored softmax (mask rồi chuẩn hóa), có thể dùng loss weighting hoặc tách quyết định item/board theo bước |
| Reward shaping gây lệch mục tiêu | Policy "farm" HP/combo | Chỉ dùng potential-based shaping; test ablation không shaping |
| Item ngẫu nhiên gây variance cao | Học chậm, đánh giá nhiễu | Nhiều seed, batch lớn, bootstrap value; báo cáo trung bình + độ lệch |
| Overfit vào 1 màn hoặc 1 seed start items | Khái quát kém | Trộn màn, trộn đối thủ, đánh giá nhiều seed, xem xét random hóa nhẹ item rơi khi train |
| Quên kỹ năng board cũ | Chơi board kém đi | Lưu checkpoint, league, đánh giá board thuần trước khi thêm item |
| Đối xứng bàn cờ | Giảm hiệu quả dữ liệu | Có thể augment 8 phép đối xứng D4 cho board (và hoán vị tương ứng của board logits); numeric/item giữ nguyên |
| Checkpoint mới vô tình bị `ModelPlayer` cũ nạp nhầm | Crash/lỗi | Tăng `format_version`, kiểm tra metadata `numeric_dim`, `rule`; loader riêng cho Story |
| Inference chậm khi giao diện chạy | Giật lag | Lazy load, cache model theo rule, giới hạn thời gian tìm kiếm; có fallback bot |

---

## 8. Deliverables & thứ tự công việc

1. `settings.py`: thêm các hằng số liên quan training (trọng số reward shaping, kích thước
   numeric encoder, cờ bật/tắt AI Story) — không ảnh hưởng luật hiện tại.
2. `src/storyCore.py` + parity test trong `src/smoke_test.py`.
3. `training/story_env.py` + `training/story_encode.py`: env vector hóa, encoder state/action
   mask, test round-trip với `StoryBattle`.
4. `training/story_bots.py`: RandomBot, GreedyBoardBot, HeuristicItemBot.
5. `training/train_story_ppo.ipynb` (hoặc script `train_story_ppo.py`): PPO self-play +
   league + checkpoint export định dạng mới.
6. `src/storyModelPlayer.py` (hoặc adapter trong `modelPlayer.py`) + nối vào
   `StoryGameScreen` sau cờ `STORY_AI_ENABLED`.
7. Báo cáo đánh giá (`docs/STORY_AI_EVAL.md`) kèm bảng win-rate, biểu đồ học, checkpoint đề
   xuất.

Thứ tự thực hiện khuyến nghị: (1) → (2) → (3) → (4) → (5) → (6) → (7). Mốc đầu tiên nên làm
ngay là `storyCore.py` + parity test vì nó mở khóa toàn bộ pipeline huấn luyện mà không rủi ro
thay đổi hành vi Story Mode hiện tại.
