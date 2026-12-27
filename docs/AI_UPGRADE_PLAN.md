# Kế hoạch nâng cấp thuật toán AI — Caro Classic & Story Mode

> **Trạng thái:** Đề xuất kỹ thuật (chưa triển khai code).  
> **Repo:** `E:\mastercarogame`, nhánh `tuan5`, HEAD `0ca09eb` (Python 3.14 + pygame-ce, flat modules trong `src/`).  
> **Ngày lập:** 26/12/2026.  
> **Phạm vi:** chỉ mô tả kế hoạch/phương án; không sửa code, không đụng file untracked của người dùng (`caro-ai-item-v1.pt`, `kich_ban_storymode_day_du.docx`), không sửa `AGENTS.md`.  
> **Liên quan:** `AGENTS.md`, `README.md`, `ARCHITECTURE.md`, `docs/AI_ITEM_TRAINING_PLAN.md`, và feature “Game Evaluation sau ván đấu” (đặc tả ở tài liệu khác).

---

## 0. Tóm tắt điều hành

Hệ thống hiện có **hai họ AI độc lập**, cùng tồn tại nhưng chưa chia sẻ tầng đánh giá vị trí:

| Họ AI | Hiện trạng chính | Đề xuất cốt lõi | Ưu tiên |
| :--- | :--- | :--- | :--- |
| **Classic (Normal/Vietnam)** | `GomokuNet` 3 kênh (own/enemy/empty), 32ch, 5 ResBlock, policy 225 + value; hybrid V9.1: tactical 1 ply, VCF giới hạn, lookahead rộng `(10,4)`, PUCT tối đa 48 simulation, **không có time budget / transposition table / opening book**, worker 1 luồng, `value` trả về theo góc nhìn bên đi. | Giữ checkpoint tương thích; bọc `GomokuNet` bằng **tactical-first hybrid search**: threat-space + VCF/VCT đúng luật Normal/Vietnam, iterative deepening PUCT hoặc alpha-beta có TT, quiescence solver, time/node budget, candidate pruning, fallback V9.1 heuristic, và **hợp đồng đánh giá dùng chung**. | **P0–P1** |
| **Story (Items & Combat)** | `StoryItemNet` khớp `caro-ai-item-v1.pt` (19 kênh = 3 board + 16 scalar, 13 logits item, value head). Chọn **greedy masked argmax** item rồi move, không lookahead, value head bị bỏ (`_value`), `dark_lock` không có logit/không bao giờ được chọn, encoder thiếu inventory/stage flags, inference **đồng bộ trên main thread** trong `update()`. | Giữ loader v1; thêm **tactical/safety layer** tức thời (legal, lethal, sinh tồn, item planning, dùng được `dark_lock`), rồi **joint-action search** trên bản sao `StoryBattle` (expectimax/beam/MCTS có budget), stage-aware evaluation; nâng model v2 với inventory + dark_lock logit; tách inference async. | **P0–P1** |

**Nguyên tắc xuyên suốt:** mọi thành phần mới chỉ *đọc* trạng thái qua **view bất biến** (không mutate `Board`/`StoryBattle` đang chạy), trả về **giá trị thô `[-1, 1]`** (góc nhìn cố định X/PLAYER) và **điểm chuẩn hóa `[-100, +100]`**; có fallback tất định khi thiếu/hỏng checkpoint; mọi tham số nằm trong `settings.py`; module mới đặt tên camelCase; chạy `python src/smoke_test.py` sau mỗi thay đổi.

---

## 1. Hiện trạng và điểm nghẽn

### 1.1. AI Classic (PvP / Vs AI theo luật Normal & Vietnam)

**Thành phần đang có**

| File / lớp | Vai trò thực tế |
| :--- | :--- |
| `src/modelPlayer.py` → `GomokuNet` | CNN 3 kênh input (`own`, `enemy`, `empty`), 32 kênh, 5 ResBlock; policy conv 1×1 → 225 logits; value head từ đặc trưng flatten → 1 giá trị `tanh`. |
| `src/modelPlayer.py` → `CHECKPOINT_RULES`, `MODEL_METADATA` | Chỉ nhận checkpoint legacy: `rule="freestyle"` + `format_version=91` → luật `normal`; `rule="caro-vn-overline-always-edge-blocked"` + `format_version="91-vn-2"` → luật `vietnam`. |
| `src/modelPlayer.py` → `ModelPlayer` | `MODES=("hybrid","cnn")`; `choose_move(board)` nhận snapshot; `hybrid()` gồm policy/value agreement shortcut, VCF, lookahead 1-ply, PUCT tối đa 48 simulation (stage `(8,24,48)`); heuristic V9.1 (`point`, `tactical`, `vietnam_tactical`, `rank`, `candidates`, `four_creators`…). Trả `search_meta` (`value`, `reason`, `simulations`…). |
| `src/modelPlayer.py` → Numba `@njit` | `win`, `threats`, `forks`, `vcf_inner`, `vietnam_vcf_inner`, `vcf_move`, `defense_proof`, `simulate`, `progressive_mcts`… chạy trên mảng numpy/bitboard sao chép từ `Board`. |
| `src/modelPlayer.py` → `SearchPosition` / `SearchNode` / `search_prior` | Tái sử dụng subtree gốc khi `AI_REUSE_TREE=True`, đồng bộ qua `history_id`/`moves`; **không có transposition table** cho các node trong cây. |
| `src/gameScreen.py` → `InferenceBoard` | Snapshot frozen dataclass (grid/moves/current_player/rule) để đưa sang worker. |
| `src/gameScreen.py` → `_choose_move`, `advance_inference`, `cancel_inference` | `ThreadPoolExecutor(max_workers=1)`, `torch.set_num_threads(1)`; cache `ModelPlayer` theo `(bot_id, rule_key, mode, model_path)`; `undo()` hủy inference; trả `(move, eval_value)` từ `search_meta["value"]`. |
| `src/botRoster.py`, `src/botScreen.py`, `src/botChooser.py` | 4 bot built-in (`aiko`/`ren` cnn normal, `yuki` hybrid normal, `kaito` hybrid vietnam) + custom bot; bot portrait phản ứng theo `_bot_eval` (`>=0.25` happy, `<=-0.25` tense). |
| `src/benchmark_elo.py` | CLI `--rule normal|vietnam --games N`, chỉ đấu các bot có sẵn trong roster; `vietnam` hiện chỉ có **1 bot** nên không chạy được vòng tròn/so sánh. |
| `training/colab_train_caro_bots.ipynb` | Notebook mẫu chứa `GomokuNet` + `save_checkpoint` (metadata `format_version=91`, `encoding="own,enemy,empty"`…); **không có training loop hoàn chỉnh**. |
| `src/settings.py` (dòng 85–103) | `AI_VCF_DEPTH=3`, `AI_VCF_NODES=180`, `AI_DEFENSIVE_VCF_DEPTH=2`, `AI_DEFENSIVE_VCF_NODES=40`, `AI_LOOKAHEAD_WIDTHS=(10,4)`, `AI_LOOKAHEAD_POLICY_WEIGHT=0.08`, `AI_LOOKAHEAD_VALUE_CLIP=0.98`, `AI_AGREEMENT_MARGIN=0.20`, `AI_AGREEMENT_POLICY=0.50`, `AI_AGREEMENT_VALUE=-0.65`, `AI_MCTS_WIDTHS=(20,8)`, `AI_MCTS_HEURISTIC_MASS=0.15`, `AI_MCTS_PUCT=1.6`, `AI_MCTS_STAGES=(8,24,48)`, `AI_MCTS_RUNNER_VISITS=2`, `AI_MCTS_VISIT_SHARE=0.55`, `AI_MCTS_Q_GAP=0.22`, `AI_REUSE_TREE=True`. |

**Điểm nghẽn cụ thể**

1. **Không có ngân sách thời gian.** Số simulation cố định `(8,24,48)` và node VCF cố định; máy chậm/nhanh đều cùng độ sâu, không tận dụng thời gian rảnh, cũng không có hard deadline để bảo vệ UI.
2. **Tìm kiếm nông và thiếu TT.** Lookahead chỉ 1 ply + value neural; MCTS chỉ tối đa 48 visit; không có bảng chuyển vị (cùng thế cờ đạt bằng nhiều thứ tự nước bị đánh giá lại), không có iterative deepening, không có giải quyết quiescence sau khi cắt nhánh.
3. **Chất lượng đánh giá phụ thuộc checkpoint cố định.** Value head `GomokuNet` nén toàn bộ đặc trưng conv qua flatten; policy có thể bỏ sót nước thắng/đỡ trong nhánh khi agreement shortcut kích hoạt sớm.
4. **Quy tắc Vietnam dễ sai biên.** `vietnam_tactical`, `vietnam_vcf_inner`, `defense_proof` viết riêng song song `NormalRule`/`VietnamRule`; các trường hợp 5 quân bị chặn 2 đầu, rìa bàn tính là chặn, chuỗi ≥6 luôn thắng cần test đối chiếu `WinRule.accepts` để tránh lệch logic.
5. **Hợp đồng đánh giá chưa tồn tại.** `search_meta` chỉ lộ `value` (góc nhìn bên đi, không chuẩn hóa), không tách kết quả terminal khỏi điểm chiến thuật, không có `score` `[-100,100]`, không dùng được cho Game Evaluation sau ván.
6. **Đo lường và dữ liệu yếu.** `benchmark_elo.py` không nhận checkpoint/wo cũ-mới, không có seed kiểm soát, không có khoảng tin cậy; notebook train chưa có vòng lặp; không có replay/self-play pipeline; không có versioning checkpoint ngoài `format_version` legacy.
7. **Fallback chưa được định nghĩa như một contract.** Khi thiếu checkpoint, `modelPlayer` hiện phụ thuộc nhánh heuristic nội bộ; chưa có hàm thuần túy, tất định, tách biệt để test và tái sử dụng cho Story/Evaluation.

### 1.2. AI Story Mode (Items & Combat)

**Thành phần đang có**

| File / lớp | Vai trò thực tế |
| :--- | :--- |
| `src/storyModelPlayer.py` → `StoryItemNet` | Khớp chính xác `CaroItemNet32x5` của checkpoint `caro-ai-item-v1.pt`: `conv_init` 19→32, 5 ResBlock, `policy_conv1` 1×1 32→16, `policy_conv2` 1×1 → 1 (225 board logits), `item_head` `Linear(32+16=48, 64) → ReLU → Linear(64, 13)`; value head 4ch×225→64→1 `tanh`. |
| `src/storyModelPlayer.py` → metadata & mask | `INPUT_PLANES=3`, `EXTRA_CHANNELS=16`, `TOTAL_CHANNELS=19`; `CHECKPOINT_METADATA={"size": 15, "win_len": 5, "base_dmg": 10}` được kiểm tra strict; `MODEL_ITEM_KEYS` dài 13: `None, cookie, apple, ice_cream, bad_apple, calculus_test, cheat_sheet, mu_jersey, shield, holy_water, calculator, lock, chocolate_bar`; **`dark_lock` không có logit** và bị loại khỏi `item_action_mask`; index 0 luôn bị loại khỏi item action; item passive (`cheat_sheet`) không dùng chủ động. |
| `src/storyModelPlayer.py` → `encode_state` | 3 plane board theo góc nhìn `player` + 16 scalar điền đều 1 kênh: `hp/max_hp` (2), `combo/10` (2), `shield` (2), `holy_turns/2` (2), `move_locked` (2), `choco_turns/2` (2), `cheat_sheet_available` (2), `base_dmg/30` (2). Không mã hóa inventory, `dark_lock`, `used_item`, lượt, hay tham số stage. |
| `src/storyModelPlayer.py` → `StoryModelPlayer` | `predict` trả board logits, item logits, value; `choose_turn_action(battle)` chọn **greedy masked argmax item độc lập** (bỏ qua value `_value`), rồi **greedy argmax board**; nếu bị khóa thì `end_turn`; trả `{"item_slot", "move", "end_turn"}`. |
| `src/storyModelPlayer.py` → `StoryFallbackOpponent` | Tất định: hồi máu bằng cookie/apple/ice_cream khi mất máu; chọn giữa bàn rồi điểm kề cận; `end_turn` khi bị khóa. |
| `src/storyGameScreen.py` → `_opponent_controller`, `_request_ai_action`, `_run_ai_turn` | `_ai_controls(player) = STORY_AI_ENABLED and player == ENEMY`; lazy-load `StoryModelPlayer(settings.STORY_AI_CHECKPOINT)`, lỗi → fallback; `_run_ai_turn()` được gọi **mỗi frame `update()` trên main thread** (không worker), dừng khi `is_over`/interlude/`flow.dialog_active`/sai lượt; chặn click item và End Turn của đối thủ. |
| `src/storyBattle.py` → `StoryBattle` | Engine đầy đủ: HP/DMG/Combo mỗi bên, 3 slot item, tối đa 1 item/lượt; line 5 gây `base_damage + combo`, xóa quân, combo reset nếu không có line; hết bàn không có line → phạt `2 × enemy base_dmg` + reset bàn; Lock khóa move (vẫn dùng item/End Turn); Dark lock bỏ qua toàn bộ lượt; Chocolate bar xóa shield/holy/lock/dark lock và chặn item 2 lượt; Shield chặn đòn line/attack (trừ self/unblockable); Holy water giảm 2 damage; `cannot_lose` kẹp HP player ≥1; Cheat sheet tự hồi sinh (`cheat_sheet_hp=1`) và bản `trung_phase1` có `cheat_sheet_tear`; `revive_hp` một lần (Kiệt 30); item ngẫu nhiên: `bad_apple` 80% +2, `mu_jersey` 50% self, `calculator` xóa ô ngẫu nhiên; `enemy_item_cycle`/`player_item_cycle` tự cấp item khi slot trống; `events`, `log`, `_sync_board` cập nhật `Board` mỗi thao tác. |
| `src/settings.py` → `STORY_BATTLES` | 12 stage (`tutorial_khoa` có `cannot_lose`, …, `kiet` `revive_hp=30`, `trung_phase1` HP 250/DMG 25, player HP 100/DMG 30, `cheat_sheet_tear=True`, `auto_enemy_item=True`, `enemy_item_cycle` có `dark_lock`, interlude ngưỡng 200/125/60). |
| `src/settings.py` (Story AI) | `STORY_AI_ENABLED=True`, `STORY_AI_CHECKPOINT="caro-ai-item-v1.pt"` (đường dẫn repo root, `resolve_checkpoint_path` xử lý tương đối/tuyệt đối), `STORY_ITEM_SLOTS=3`, `STORY_ITEM_USES_PER_TURN=1`, `STORY_HOLY_WATER_REDUCTION=2`, `STORY_CHEAT_SHEET_HP=1`, `STORY_PENALTY_MULTIPLIER=2`, `STORY_DROP_ENABLED=False`. |
| `git 2aa3f66` (tham khảo) `caro_ai.py`, `train.py` | Env cũ `CaroItemEnv` (item id 1–11, 13; **không có `dark_lock`**; `item_interval=3` tự rút item ngẫu nhiên; không có stage config/cycle/revive/cannot_lose/cheat tear; `use_item` id 13 chocolate không xét `item_block_owner`; reward/train script PPO-like `episodes=6000`, `save_every=100`, lr `3e-5`, freeze encoder 80 episode) **khác đáng kể** so với `StoryBattle` hiện tại. |

**Điểm nghẽn cụ thể**

1. **Không có tìm kiếm/lookahead.** Item và nước đi được chọn độc lập bằng argmax 1 bước; không thấy nước 5 sắp tới, không thấy combo tiềm năng, không thấy đòn kết liễu của đối thủ sau 1–2 lượt; value head không được dùng để xếp hạng.
2. **Không dùng được `dark_lock`.** `dark_lock` là item epic chỉ có trong Story, có sức mạnh bỏ lượt đối thủ, nhưng checkpoint v1 không có output logit → AI không bao giờ chủ động dùng dù đang giữ trong slot.
3. **Mù thông tin quan trọng.** Encoder 19 kênh không thấy inventory của hai bên, không thấy `dark_lock`, `item_block`, `used_item`, số lượt, stage id / ngưỡng HP / `cheat_sheet_tear`, `revive_hp` đã dùng chưa. Model v1 vì vậy không thể học “giữ item cho phase sau” hay “đừng tiêu item khi sắp ăn tear”.
4. **Bỏ qua ngẫu nhiên và stage objective.** Các item xác suất (`bad_apple`, `mu_jersey`, `calculator`), auto cycle item, `cannot_lose`, revive 1 lần, ngưỡng interlude của Phase 1 đều không được mô hình hóa trong quyết định. Một hành động “đánh đổi HP để lấy combo” có thể tốt ở stage thường nhưng sai ở `tutorial_khoa` hoặc `trung_phase1`.
5. **Inference chặn UI.** `_run_ai_turn()` chạy đồng bộ trong `update()`; nếu thêm search sâu, frame sẽ đứng; chưa có cơ chế hủy khi mở dialog/interlude/đổi stage hay undo (Story hiện không undo nhưng cần hủy khi rời battle).
6. **Đánh giá không tách được terminal/chiến thuật.** Kết quả ván Story là HP/trạng thái `winner`, không phải ±1 đơn thuần; chưa có hàm chuẩn cho “giá trị vị trí `[-1,1]`” và “điểm `[-100,100]`” dùng chung với Classic/Game Evaluation.
7. **Thiếu hạ tầng huấn luyện đồng bộ với engine.** `StoryBattle` gắn với `Board` sprite (`_redraw()` mỗi lần đặt quân), khó clone nhanh cho search/training; env cũ `CaroItemEnv` lệch luật so với `StoryBattle`; tài liệu `docs/AI_ITEM_TRAINING_PLAN.md` cũ mô tả thiết kế 229 action/3 stage/`storyCore.py` **chưa được triển khai** và cần được thay bằng kế hoạch này.

### 1.3. Ràng buộc dự án bắt buộc tôn trọng

- OOP, SOLID, composition over inheritance; **tối đa 2 tầng kế thừa** (không tính lớp pygame); không thêm subclass cho `Screen`/`Dialog`.
- Chuyển cảnh bằng `ScreenState` enum + các screen được tạo sẵn trong `App.__init__`; không thêm boolean flag trạng thái màn hình.
- Mọi tham số tinh chỉnh nằm trong `settings.py`; module mới đặt tên camelCase; không tạo package.
- Mọi hiển thị qua `assets.load()/font()`; chữ tiếng Việt phải `unicode=True` (nếu UI mới xuất hiện); ảnh/asset hiện có không đổi.
- `python src/smoke_test.py` (headless) phải xanh sau mỗi thay đổi; test không phụ thuộc GPU/checkpoint bắt buộc (test checkpoint thật chỉ chạy nếu file tồn tại, như hiện nay).
- Không sửa/xóa `caro-ai-item-v1.pt`, `kich_ban_storymode_day_du.docx`, `caro_model.pth`, `vncaromodel.pth`; nếu sinh checkpoint mới phải là file mới có metadata phiên bản rõ ràng.

---

## 2. Mục tiêu và KPI đo lường

### 2.1. Mục tiêu sản phẩm

| Mã | Mục tiêu | Diễn giải |
| :--- | :--- | :--- |
| G1 | **Mạnh hơn ở cả 2 luật Classic** | AI nâng cấp thắng AI hiện tại (V9.1) ở Normal và Vietnam trên cùng checkpoint, cùng thời gian suy nghĩ. |
| G2 | **Đúng luật tuyệt đối** | Mọi terminal/threat trong search khớp `NormalRule`/`VietnamRule` (kể cả rìa bàn, 5 bị chặn 2 đầu, ≥6). |
| G3 | **Story AI biết dùng item & chiến thuật** | Chọn hành động (item + ô) có lookahead; dùng được `dark_lock`; không thua vì bỏ qua đòn kết liễu; tôn trọng objective từng stage. |
| G4 | **Mượt, không treo UI** | Inference Classic và Story chạy ngoài main thread, có deadline và hủy an toàn. |
| G5 | **Hợp đồng đánh giá tái sử dụng** | Một API duy nhất trả giá trị thô `[-1,1]` + điểm `[-100,100]`, góc nhìn cố định X, không mutate; Game Evaluation sau ván dùng lại không cần logic riêng. |
| G6 | **Có thể tái tạo & đo lường** | Seed cố định cho benchmark; replay/checkpoint metadata; fallback tất định khi thiếu/hỏng model. |

### 2.2. KPI định lượng

| Nhóm | Chỉ số | Hiện tại (đo được) | Mục tiêu giai đoạn 1–2 | Cách đo |
| :--- | :--- | :--- | :--- | :--- |
| **Sức mạnh Classic** | Điểm/ELO so với V9.1 cùng luật | Chưa có harness A/B; roster chỉ 2 bot normal, 1 bot vietnam | Thắng ≥ 55% (normal) và ≥ 52% (vietnam) trên ≥ 200 ván/rule, đổi bên, seed cố định; ELO +≥ 40 (K=32, CI 95% không chứa 0) | `aiBenchmark`/`benchmark_elo` mở rộng |
| **Sức mạnh Classic** | Tỷ lệ bỏ lỡ nước thắng/đỡ 1 ply | Chưa đo; tactical heuristic bù | 0% trên bộ test vị trí (≥ 100 thế cờ/luật, gồm Vietnam biên) | Bộ `evalFixtures` + smoke |
| **Sức mạnh Story** | Win-rate trên 12 stage (AI địch là model nâng cấp) | Chưa có benchmark Story | ≥ 60% với stage thường; ≥ 45% với `kiet`, `trung_phase1`; 0 ván thua do không dùng item hợp lệ | `storyBenchmark` (seed, N ván/stage) |
| **Sức mạnh Story** | Tỷ lệ dùng `dark_lock` khi có trong slot và hợp lệ | 0% | ≥ 80% tình huống “dùng tốt hơn hoặc tương đương” theo oracle heuristic | Bộ test hành vi + thống kê ván |
| **Latency Classic** | p50 / p95 thời gian trả nước đi (CPU 4 nhân, `torch.set_num_threads(1)`) | Cố định theo sim, chưa đo | p50 ≤ 350 ms, p95 ≤ 900 ms (mặc định `AI_TIME_BUDGET_MS=600`); không frame nào block > 16 ms | `time.perf_counter` trong benchmark + log |
| **Latency Story** | p50 / p95 `choose_turn_action` | 1 forward CNN (vài chục ms) | p50 ≤ 250 ms, p95 ≤ 700 ms (`STORY_AI_TIME_BUDGET_MS=500`) | Tương tự |
| **Ổn định** | Không crash/Illegal move khi timeout, hủy, checkpoint lỗi | Có fallback cơ bản | 100% smoke test xanh; 10.000 ván self-play ngẫu nhiên không lỗi | Smoke + fuzz test |
| **Bộ nhớ** | RSS tăng thêm khi bật AI nâng cấp | Chưa đo (model + numba) | ≤ +150 MB so với hiện tại (TT giới hạn kích thước, không rò rỉ worker) | Đo `psutil`/tracemalloc trong benchmark |
| **Tất định** | Cùng seed + cùng trạng thái + cùng budget → cùng nước đi (fallback & chế độ tất định) | V9.1 gần tất định | 100% với `AI_DETERMINISTIC=True`; search có RNG chỉ khi bật | Test lặp 20 lần |
| **Chất lượng dữ liệu** | Replay/checkpoint có metadata & hash | Notebook rời rạc | 100% checkpoint mới có `format_version`, `rule`, `arch`, `git_commit`, `data_hash`, `eval_result` | Script kiểm tra metadata |
| **Tương thích** | Load `caro_model.pth`, `vncaromodel.pth`, `caro-ai-item-v1.pt` | Có smoke | Giữ nguyên 100%, không đổi hành vi khi `AI_V2_ENABLED=False` | Smoke legacy hiện có |

**Ngân sách thời gian mặc định:** Classic `AI_TIME_BUDGET_MS=600` (soft), `AI_HARD_TIME_BUDGET_MS=1100` (deadline cứng worker); Story `STORY_AI_TIME_BUDGET_MS=500`, `STORY_AI_HARD_TIME_BUDGET_MS=900`. Khi timeout, luôn trả nước hợp lệ tốt nhất đã tìm được (best-so-far) hoặc fallback.

---

## 3. Kiến trúc nâng cấp đề xuất

### 3.1. Kiến trúc tổng thể (phân lớp theo composition)

```
┌──────────────────────────────────────────────────────────────────────┐
│ UI / Screens (giữ nguyên ScreenState, không thêm subclass Screen)   │
│  GameScreen ── async worker ──► ClassicAdvisor          (mới)       │
│  StoryGameScreen ─ async worker ─► StoryAdvisor         (mới)       │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ chỉ gọi qua interface tất định
┌──────────────────────────────▼───────────────────────────────────────┐
│ positionEval.py  (Hợp đồng đánh giá dùng chung — mục 4)              │
│  PositionView (immutable) · TerminalInfo · EvalResult                │
│  evaluateClassic() · evaluateStory() · toGameEvaluation()           │
└───────────────┬──────────────────────────────┬───────────────────────┘
                │                              │
┌───────────────▼──────────────┐  ┌────────────▼────────────────────────┐
│ classicRules.py / classicSearch.py │  │ storyView.py / storySearch.py  │
│  bitboard, WinRule parity     │  │  clone state, legal joint action,  │
│  VCF/VCT, TT, PVS/PUCT, time  │  │  chance nodes, expectimax/beam,    │
│  fallback V9.1 (từ modelPlayer)│ │  stage-aware eval, dark_lock       │
└───────────────┬──────────────┘  └────────────┬────────────────────────┘
                │ neural value/policy            │ neural value/policy (v1/v2)
        ┌───────▼────────┐              ┌────────▼──────────┐
        │ ModelPlayer    │              │ StoryModelPlayer  │
        │ (GomokuNet 91) │              │ (StoryItemNet v1/v2)│
        └────────────────┘              └───────────────────┘
```

Quy tắc phụ thuộc: `positionEval` **không import** `modelPlayer`/`storyModelPlayer`/`pygame`; nó chỉ nhận view thuần dữ liệu và evaluator callback (dependency injection). `classicSearch`/`storySearch` không chạm `Board`/`StoryBattle` sống. UI chỉ điều phối worker + hiển thị.

### 3.2. Kiến trúc AI Classic

#### 3.2.1. Chế độ và luồng quyết định

Giữ `ModelPlayer.MODES = ("hybrid", "cnn")` và thêm mode mới (mặc định tắt cho tới khi đạt KPI):

| Mode | Hành vi | Khi nào dùng |
| :--- | :--- | :--- |
| `cnn` | Policy/value thuần, 1 forward; fallback tactical nếu nước không hợp lệ | Bot yếu (`aiko`, `ren`) giữ nguyên hành vi cũ; so sánh baseline |
| `hybrid` | **V9.1 hiện tại** (đóng băng làm baseline/fallback) | Rollback nhanh khi `AI_V2_ENABLED=False` |
| `hybrid_v2` (mới) | Pipeline mục 3.2.2: terminal → threat proof → iterative deepening search có TT + time budget → neural priors/value → best-so-far | Bot mạnh (`yuki`, `kaito`) hoặc mọi bot khi bật `AI_V2_ENABLED` |

#### 3.2.2. Pipeline `hybrid_v2` (classic)

```
function chooseMoveV2(view, rule, budget):
    # view: ClassicPositionView bất biến, góc nhìn X cố định
    if terminal(view, rule) != None: return terminalInfo
    cands = candidateMoves(view, rule, width=AI_CANDIDATE_WIDTH)  # ưu tiên nước thắng/đỡ, neighbor, neural policy top-K
    # 1) Lưới an toàn: thắng ngay / đỡ bắt buộc (rule-correct)
    w = immediateWin(view, rule)
    if w: return w
    threats = opponentImmediateWins(view, rule)
    if len(threats) >= 1: cands = restrictToBlocks(threats)   # nếu nhiều hơn 1 → thường thua, vẫn chọn tốt nhất
    # 2) Chứng minh chiến thuật (threat-space) có giới hạn node/thời gian
    vcf = vcfProof(view, rule, depth=AI_VCF_DEPTH, nodes=AI_VCF_NODES, deadline)
    if vcf: return vcf.move
    # 3) Iterative deepening với ngân sách thời gian
    best = firstCandidate(cands)
    for depth in 2..AI_MAX_DEPTH:
        if elapsed() > budget.soft: break
        result = (AI_SEARCH_ALGO == "alphabeta")
                 ? pvsWithTT(view, rule, depth, cands, tt, deadline)
                 : puctWithTime(view, rule, visitsStage, tt, deadline)
        if result.valid: best = result.move
        if result.provenWin: break
        if elapsed() > budget.soft: break
    # 4) Quiescence: kiểm tra lại chuỗi threat/four sau nước tốt nhất nếu còn ngân sách
    best = quiescenceCheck(view, rule, best, depth=AI_QUIESCENCE_DEPTH, deadline)
    return move(best, evalResultFromSearch(...))
```

**Các thành phần chính**

| Thành phần | Mô tả | Ghi chú triển khai |
| :--- | :--- | :--- |
| **Bitboard view** (`classicRules.py`) | 2 bitboard 225-bit cho X/O hoặc mảng int8 bất biến; precompute line masks cho 4 hướng; `WinRule.accepts` được tái hiện bằng hàm thuần `isWinAt(bitboard, move, rule)` + `findWinningRuns`. | Unit test đối chiếu `NormalRule.accepts`/`VietnamRule.accepts` trên mọi run length 1..15 và 4 tổ hợp `open_start/open_end`, kể cả rìa bàn. |
| **Terminal & threat extraction** | Phát hiện win 5+ (Normal), win đúng 5 trừ khi cả 2 đầu bị chặn, ≥6 luôn thắng, rìa = bị chặn (Vietnam); phân loại open/closed four, open/closed three, broken three, fork, double-four. | Với Vietnam: “open four” = dãy 4 có **2 đầu thắng** (đặt vào đầu nào cũng tạo 5 hợp lệ); “closed four” chỉ có 1 điểm thắng → đối thủ chặn được bằng 1 nước. |
| **VCF/VCT solver** | Mở rộng `vcf_inner`/`vietnam_vcf_inner` hiện có thành chứng minh forced-win/four-chain có node budget và deadline; thêm `vctProof` (three-chain) nếu đủ thời gian. | Không sửa hành vi cũ; tách hàm thuần trong `classicThreats.py`, `ModelPlayer` import lại. |
| **Alpha-beta PVS + TT** | Dùng khi nhánh hẹp/threat-space; TT key = Zobrist 64-bit (board X, board O, side, rule); lưu `(depth, bound, value, bestMove, generation)`; giới hạn `AI_TT_ENTRIES`. | Nếu chọn PUCT làm mặc định, TT vẫn dùng để cache eval neural và terminal của node lá. |
| **PUCT có time budget** | Kế thừa ý tưởng `progressive_mcts`/`simulate` hiện tại: prior = `policySoftmax` (top-K) trộn heuristic `AI_MCTS_HEURISTIC_MASS`; Q = giá trị trung bình từ góc nhìn bên đi; backprop đổi dấu theo ply; mở rộng cho tới khi hết `soft budget` hoặc đạt `AI_MAX_NODES`/`AI_MAX_VISITS`. | Batch leaf eval (nhiều leaf/1 lần `infer`) giữ throughput; tái sử dụng subtree gốc như `AI_REUSE_TREE` nhưng chỉ khi history khớp. |
| **Neural priors/value** | `GomokuNet` policy → prior; value → leaf value; policy/value agreement shortcut chỉ giữ cho `hybrid` cũ, bỏ ở `hybrid_v2` (hoặc chỉ khi candidate duy nhất là nước thắng đã chứng minh). | Thêm batch `infer_batch` để gom leaf; chuẩn hóa value về góc nhìn X qua adapter. |
| **Fallback V9.1** | Khi không có checkpoint hoặc checkpoint lỗi: dùng `point`/`tactical`/`vietnam_tactical`/`candidates` hiện có, thêm `vcfMove` giới hạn, không cần torch; tất định. | Đóng gói thành `HeuristicClassicEvaluator` thuần, test không cần model |
| **Opening book (tùy chọn, P2)** | File JSON nhỏ (`assets`? không, `data/openingBook.json` hoặc `training/` output) chứa chuỗi nước khai cuộc theo luật + số lần/chất lượng; chỉ áp dụng khi đúng lịch sử và còn ngân sách. | Bật/tắt `AI_OPENING_BOOK_ENABLED`; bỏ qua nếu lệch luật/không khớp. |

#### 3.2.3. So sánh phương án tìm kiếm Classic

| Tiêu chí | PUCT MCTS có time budget (khuyến nghị mặc định) | Alpha-beta/PVS + TT (khuyến nghị bổ trợ cho threat-space) | Chỉ tăng simulation V9.1 (thay đổi tối thiểu) |
| :--- | :--- | :--- | :--- |
| Độ mạnh trên bàn 15×15 mở | Tốt khi có prior neural, mở rộng dần theo thời gian | Rất mạnh trong nhánh threat hẹp; nhánh rộng dễ bùng nổ | Cải thiện ít, trần ở ~48 sim |
| Dùng policy/value neural | Tự nhiên (prior + leaf eval, batch) | Dùng policy để sắp thứ tự nước + value cắt tỉa | Có nhưng chỉ ở root/1-ply |
| Kiểm chứng chiến thuật | Cần thêm solver VCF/VCT riêng | Tự nhiên chứng minh win/loss trong độ sâu | VCF hiện có giới hạn node nhỏ |
| Ngân sách thời gian | Dễ (kiểm tra deadline mỗi N simulation) | Cần iterative deepening + kiểm tra deadline giữa node | Chưa có |
| Rủi ro triển khai | Trung bình: cần TT/caching, quản lý bộ nhớ cây | Cao hơn: move ordering, TT bound, null-window, đúng luật Vietnam | Thấp nhất |
| **Quyết định** | **Mặc định `AI_SEARCH_ALGO="puct"`** | Bật tự động cho nhánh bắt buộc (có threat) và test oracle; có thể chuyển `"alphabeta"` sau khi benchmark | Giữ `hybrid` cũ làm baseline/fallback |

#### 3.2.4. Ước lượng độ phức tạp & bộ nhớ

- Mỗi node PUCT: ~40–64 byte (move, visits, valueSum, children index); giới hạn `AI_MAX_NODES=2000` mỗi lượt → cây ≤ ~0,2 MB; TT toàn cục `AI_TT_ENTRIES=100_000` (≈ 8–12 MB) được clear thế hệ, không tăng vô hạn.
- Batch inference: gom tối đa `AI_INFER_BATCH=8` leaf mỗi lần forward; với CPU 1 thread, 1 forward `GomokuNet` 32ch/5block tốn vài ms → 600 ms đủ cho hàng chục batch + hàng trăm simulation.
- Mọi vòng lặp phải kiểm tra `deadline` sau mỗi batch/node và trả best-so-far.

### 3.3. Kiến trúc AI Story Mode

#### 3.3.1. Bản sao trạng thái cho tìm kiếm (`storyView.py`)

`StoryBattle` hiện gắn với `Board` pygame và ghi `events/log` mỗi thao tác. Để search/training không mutate ván đang chạy:

- Tạo **snapshot bất biến** `StoryStateView` (frozen dataclass hoặc NamedTuple):
  - `board`: tuple 225 int (0/PLAYER/ENEMY) hoặc 2 bitboard;
  - `current_player`, `player_turn_counts[2]`, `hp[2]`, `max_hp[2]`, `base_damage[2]`, `combo[2]`;
  - `items[2]`: 3 slot (id hoặc `None`); `item_uses_this_turn`, `items_blocked_until`, `item_block_owner`;
  - hiệu ứng: `shield[2]`, `holy_until[2]`, `move_lock[2]`, `dark_lock[2]`, `cheat_sheet_used[2]`, `cheat_sheet_tear_used`, `revived`, `mu_revive_used`;
  - `stage_key`, `stage_params` (HP/DMG/lượt auto item/`enemy_item_cycle`/`player_item_cycle`/`cannot_lose`/`revive_hp`/`cheat_sheet_tear`/ngưỡng interlude), `turn_number`;
  - `rng_state` (chỉ để tái tạo kết quả ngẫu nhiên khi mô phỏng; search dùng kỳ vọng/xác suất thay vì rút ngẫu nhiên thật).
- Cung cấp `cloneForSearch(view)` và `applyActionDeterministic(view, action, chance_outcome)` **thuần chức năng** (không đụng pygame). Bản thân `StoryBattle` giữ nguyên là nguồn chân lý; thêm hàm `toView(battle)` chỉ đọc.
- **Đồng bộ luật:** xây `storyEnv.py` (headless, thao tác trên `StoryStateView`) phục vụ search + training; bắt buộc test parity: chạy cùng chuỗi action/seed trên `StoryBattle` thật và `storyEnv`, so sánh board/HP/combo/item/effects/winner sau từng bước. Không sửa `StoryBattle` trừ khi cần hook đọc trạng thái thuần (không đổi hành vi, không tăng inheritance).

#### 3.3.2. Không gian hành động

Một “nước đi” của AI Story là **cặp (item, board_move)** hoặc `end_turn`:

- `item_slot ∈ {None, 0, 1, 2}` nhưng chỉ hợp lệ nếu `battle.can_use_item` tương ứng (chưa dùng item lượt này, không bị `items_blocked`, slot có item, không passive). Bao gồm **cả `dark_lock`** (khác model v1 bị mask).
- `board_move ∈ {(r,c) ô trống}` nếu không bị `move_lock`; nếu `move_lock` hiện hành thì chỉ `end_turn` + item hợp lệ.
- Tổng hành động lý thuyết mỗi lượt ≤ `(1 + 3) × 225 ≈ 900`, thực tế sau pruning còn ~30–150:
  - board candidate: nước tạo line 5 ngay (thắng/đòn), nước chặn line 5 của đối thủ, nước kề quân hiện có (neighbor trong bán kính 1–2), top-K neural policy, nước trung tâm/khu vực combo; giới hạn `STORY_AI_BOARD_WIDTH`.
  - item candidate: tất cả item chủ động hợp lệ hiện có (≤ 3) + `None`; không bỏ sót `dark_lock`.
- Với item xác suất, sinh **chance node** sau khi dùng item:
  - `bad_apple`: 80% +2 HP đối thủ (event `+2`?), 20% không? (theo mã: 80% gây +2 máu đối thủ — cần test oracle theo `StoryBattle.use_item`), model kỳ vọng `E[V] = p*V(hit) + (1-p)*V(miss)`.
  - `mu_jersey`: 50% trúng đối thủ / 50% trúng bản thân → kỳ vọng 2 nhánh.
  - `calculator`: xóa 1 ô ngẫu nhiên trong các ô có quân → kỳ vọng trên phân phối đều (hoặc lấy top-N ô quan trọng nếu giới hạn budget).
  - `enemy_item_cycle`/`player_item_cycle`: xác định theo `STORY_BATTLES[stage]`, không ngẫu nhiên; `STORY_DROP_ENABLED=False` mặc định nên không cần random drop; nếu sau này bật, xử lý như chance node hoặc tắt trong search.
- Chế độ xác suất: `STORY_AI_CHANCE_MODE="expected"` (khuyến nghị) hoặc `"worst"` (maximin cho stage khó/boss); cấu hình trong `settings.py`.

#### 3.3.3. Pipeline `StoryAdvisor` (mới)

```
function chooseStoryAction(view, budget) -> ActionPlan:
    if terminal(view): return none
    legal = enumerateTurnActions(view, width=STORY_AI_BOARD_WIDTH)  # gồm (item_slot, move) + end_turn
    # 1) Lớp an toàn tức thời (không cần neural):
    lethal = actionsLeadingToEnemyDeath(view, legal)            # line 5 + dmg/combo, calculus, etc.
    if lethal: return bestLethal(lethal)
    survival = actionsPreventingOwnDeathNextTurn(view, legal)   # đỡ line 5, heal/shield/holy, dark_lock/lock chặn nhịp
    # 2) Đánh giá thô từng hành động bằng heuristic + neural value/policy
    scored = []
    for a in legal:
        for outcome in chanceOutcomes(view, a):                 # thường 1 outcome; item xác suất → 2..3
            s = applyActionDeterministic(view, a, outcome)
            q = evaluateStoryState(s, perspective=PLAYER, stage=view.stage_key)
                + STORY_AI_POLICY_BONUS * policyLogProb(a)
            scored.append((a, expected(q)))
    # 3) Tìm kiếm độ sâu giới hạn trên top-K hành động (beam / expectimax / MCTS nhỏ)
    top = topK(scored, STORY_AI_TOP_K)
    best = top[0].a
    if budget.allows():
        best = searchStory(view, top, depth=STORY_AI_SEARCH_DEPTH,
                           beam=STORY_AI_BEAM_WIDTH, deadline=budget.soft,
                           chanceMode=STORY_AI_CHANCE_MODE)
    # 4) Chốt hành động: ưu tiên lethal/survival đã chứng minh; kiểm tra lại legality
    return validate(best)
```

**Tìm kiếm:** chọn 1 trong 2 họ (hoặc kết hợp như Classic):

- **Expectimax/Beam có depth 2–4** (khuyến nghị mặc định vì branching sau pruning nhỏ, dễ đúng luật và đúng xác suất): mỗi lượt duyệt top-K hành động; với chance node lấy kỳ vọng; cắt nhánh bằng `alpha-beta` hoặc chỉ giữ beam top-B mỗi tầng; đánh giá node lá bằng `evaluateStoryState`.
- **MCTS nhỏ cho hành động-turn** (tùy chọn): mỗi simulation = 1 lượt đầy đủ (item + move), rollout ngắn hoặc value neural; dùng khi branching lớn/stage nhiều item; time budget như Classic.

**Hàm đánh giá `evaluateStoryState` (stage-aware):**

```
raw = w_hp   * normalize(hp[PLAYER] - hp[ENEMY])        # chênh HP, chuẩn hóa theo max_hp hai bên
    + w_combo*(tanh((combo[PLAYER] - combo[ENEMY]) / 3))
    + w_board* boardTactical(view)                        # threat/cơ hội line 5 cho từng bên, theo lượt
    + w_items* itemEconomy(view)                          # giá trị item còn lại, item blocking, slot
    + w_eff  * effectValue(view)                          # shield/holy/lock/dark_lock/cheat sheet/revive còn
    + w_temp * tempo(view)                                # bên nào sắp đi, move_lock, dark_lock
raw = clamp(raw, -1, 1)
```

- Với `perspective=PLAYER`, `raw` là giá trị cho người chơi; trả thêm `raw` góc nhìn X/PLAYER và `score = 100 * raw`.
- Trọng số `STORY_AI_EVAL_WEIGHTS` nằm trong `settings.py`, có bộ mặc định theo nhóm stage:
  - **Sinh tồn** (`tutorial_khoa` có `cannot_lose`): ưu tiên không chết/không bỏ lỡ lethal, giữ HP; trọng số thắng tuyệt đối vẫn là terminal.
  - **Thường** (`tra_sua`…`hoc_bong`): cân bằng HP/combo/item.
  - **Boss** (`kiet` có revive 30; `trung_phase1` ngưỡng 200/125/60, `cheat_sheet_tear`, `auto_enemy_item`, cycle có `dark_lock`): tăng trọng số sinh tồn, giữ Cheat sheet để tear, tính trước ngưỡng interlude và khả năng revive; nếu `cheat_sheet_used`/`tear` đã xảy ra, giảm trọng số item phòng thủ tương ứng.
- Terminal Story: một bên HP ≤ 0 sau khi đã xử lý `revive_hp`/`cheat_sheet`/`cannot_lose` → ±1; hòa (cả hai chết cùng lúc) → 0. `cheat_sheet_tear`/scripted Phase 2/Nhánh A không nằm trong search thông thường (xử lý ở flow như hiện tại); nếu trạng thái search chạm nhánh kịch bản, trả giá trị terminal tương ứng.

#### 3.3.4. Nâng cấp model Story (`StoryItemNet` v2 — tương thích ngược)

| Thành phần | v1 (giữ nguyên loader) | v2 đề xuất |
| :--- | :--- | :--- |
| Input | 3 plane + 16 scalar (19 kênh) | 3 plane + **inventory 2 bên** (2×13 kênh nhị phân/count chuẩn hóa) + scalar mở rộng: `dark_lock`, `item_block`, `used_item`, `turn/30`, `stage_id embedding`, `cheat_sheet_tear`, `revive_used`, `cannot_lose`, `threshold progress`; tổng đề xuất 3 + 26 + ~24 = ~53 kênh (hoặc inventory nén 2×7 nhóm). Giữ đúng thứ tự 19 kênh đầu để có thể khởi tạo từ trọng số v1 nếu muốn. |
| Board policy | 225 logits | 225 logits (giữ nguyên) |
| Item head | 13 logits (không có `dark_lock`) | **14 logits**: 13 cũ + `dark_lock` (index 13), hoặc tổng quát `1 + len(ITEM_ACTIONS)` tính từ catalog; mask theo inventory/legality |
| Value head | 4ch×225→64→1 `tanh` | Giữ kiến trúc (hoặc thêm global pooling nhánh phụ) nhưng **target/calibration** rõ: giá trị từ góc nhìn bên đi, dùng trong search; thêm optional `Q` head cho cặp (item, vùng board)? (không bắt buộc giai đoạn đầu) |
| Metadata | `{"size":15,"win_len":5,"base_dmg":10}` strict | `format_version="story-item-v2"`, `size`, `win_len`, `base_dmg`, `input_channels`, `extra_channels`, `item_keys` đầy đủ gồm `dark_lock`, `inventory_encoding`, `stage_features`, `training_config`, `git_commit`; loader v1 vẫn nhận metadata cũ; v2 không load nhầm v1. |
| Chọn hành động | greedy item rồi move | Base policy v2 cho item prior + board prior + value; `StoryAdvisor` dùng prior làm candidate + tie-break; nếu không có v2 thì dùng prior v1 trừ `dark_lock` (được xử lý bởi lớp luật/heuristic). |

**Lưu ý checkpoint người dùng:** `caro-ai-item-v1.pt` phải tiếp tục chạy được nguyên trạng (smoke test hiện có kiểm tra strict metadata, 101 state entries, shape output, hành vi argmax). Mọi thay đổi v2 đặt sau nhánh `STORY_AI_MODEL_VERSION`/metadata detection; mặc định v1 khi chưa có checkpoint v2 hợp lệ.

#### 3.3.5. So sánh phương án cho Story

| Phương án | Ưu | Nhược | Khuyến nghị |
| :--- | :--- | :--- | :--- |
| **A. Chỉ sửa heuristic + greedy v1** (thêm rule ưu tiên lethal/heal, dùng `dark_lock` bằng luật) | Rất nhanh triển khai, rủi ro thấp, cải thiện ngay các lỗi rõ ràng | Không nhìn trước 2–3 lượt; item/board vẫn tách rời; trần sức mạnh thấp | **P0 bắt buộc** (lớp an toàn, fallback, chạy được với v1) |
| **B. Joint-action search + v1 prior** (không cần train checkpoint mới) | Cải thiện lớn về chiến thuật, dùng được `dark_lock`, đúng stage objective, tận dụng checkpoint hiện có | Search cần clone state nhanh + async; branching item×board cần prune tốt; v1 không có prior cho `dark_lock` | **P0–P1, mặc định** sau lớp A |
| **C. Train v2 + search (AlphaZero/PPO style)** | Trần mạnh cao nhất, prior/value hợp lý cho item planning, tổng quát hóa stage | Cần dữ liệu/GPU/thời gian, rủi ro overfit stage, phức tạp vận hành | **P1–P2**, sau khi có `storyEnv` parity + benchmark |
| **D. Học end-to-end không search** | Đơn giản inference | Khó đảm bảo không bỏ lỡ nước thắng/đỡ, không đúng luật tuyệt đối | Không chọn |

---

## 4. Hợp đồng Evaluation dùng chung (cho AI và Game Evaluation)

### 4.1. Nguyên tắc

1. **Góc nhìn cố định X / PLAYER.** `value_raw` và `score` luôn tính cho phía X (Classic) hoặc PLAYER (Story), bất kể ai đang là `current_player`. Mọi giá trị neural trả theo bên đi phải đổi dấu khi cần:
   - Classic: `v_X = v_side_to_move if current_player == PLAYER_X else -v_side_to_move`.
   - Story: `v_PLAYER = v_model if model_player == StoryBattle.PLAYER else -v_model` (vì `encode_state` xoay theo `player`).
2. **Hai thang đo tách biệt:**
   - `model_value_raw ∈ [-1, +1]` — giá trị thô từ model/search/fallback (trước hoặc sau trộn chiến thuật, ghi rõ nguồn).
   - `score ∈ [-100, +100]` — điểm chuẩn hóa cuối cùng = `100 * final_value`, `final_value ∈ [-1, +1]`.
   - Với terminal: `final_value = +1` (X/PLAYER thắng), `-1` (thua), `0` (hòa); `score = ±100 / 0`.
3. **Kết hợp terminal + chiến thuật:**
   - Nếu terminal: kết quả terminal **áp đảo** (không trộn) → `final_value = terminal_result`.
   - Nếu chưa terminal: `final_value = clamp(w_model * model_component + w_tactic * tactical_component, -1, 1)`, với `model_component` lấy từ neural (hoặc fallback heuristic) và `tactical_component` từ bộ chấm chiến thuật theo luật/stage; mặc định `w_model + w_tactic = 1`, `w_tactic = AI_EVAL_TACTICAL_WEIGHT` (Classic) / `STORY_AI_TAC_WEIGHT` (Story). Nếu không có model: `w_model = 0`, `model_component = 0`, dùng fallback heuristic làm `tactical_component` để đảm bảo tất định.
4. **Không mutate.** Hàm đánh giá chỉ nhận view bất biến (`ClassicPositionView`/`StoryStateView`/`InferenceBoard` hoặc mapping đã chuẩn hóa); không sửa `Board`, `StoryBattle`, `battle.rng`, `events`, `log`, không gọi `_redraw()`, không gọi pygame.
5. **Fallback tất định.** Khi thiếu checkpoint, checkpoint sai metadata, lỗi torch, hoặc hết thời gian: trả về kết quả từ `HeuristicClassicEvaluator` / `StoryFallbackEvaluator` (thuần Python/numba, không RNG) với `source="fallback"`; cùng đầu vào → cùng đầu ra.
6. **Không phụ thuộc UI/thread.** Hàm thuần, có thể gọi từ worker hoặc trực tiếp trong test; không giữ tham chiếu tới screen/flow.

### 4.2. Kiểu dữ liệu & chữ ký Python (mô tả, không phải code triển khai)

```python
# positionEval.py — không import pygame / torch / modelPlayer
from dataclasses import dataclass, field
from typing import Literal, Mapping, Sequence, Protocol

Perspective = Literal["X"]          # cố định
RuleKey = Literal["normal", "vietnam"]

@dataclass(frozen=True)
class TerminalInfo:
    is_terminal: bool
    result: float                    # +1 X/PLAYER thắng, -1 thua, 0 hòa, 0.0 nếu chưa terminal
    reason: str                      # "five", "vietnam_five", "overline", "draw", "hp_zero", ...
    winner: int | None               # PLAYER_X/PLAYER_O (1|2) hoặc None

@dataclass(frozen=True)
class EvalBreakdown:
    model_value_raw: float           # [-1,1], theo X/PLAYER; 0.0 nếu không có model
    tactical_value: float            # [-1,1], theo X/PLAYER
    terminal_value: float | None     # [-1,1] nếu terminal
    final_value: float               # [-1,1]
    score: float                     # [-100,+100]
    weights: Mapping[str, float] = field(default_factory=dict)
    tactical_terms: Mapping[str, float] = field(default_factory=dict)

@dataclass(frozen=True)
class EvalResult:
    breakdown: EvalBreakdown
    terminal: TerminalInfo
    perspective: Perspective = "X"
    source: str = "fallback"         # "model", "search", "fallback", "terminal", "oracle"
    best_action: object | None = None  # (row,col) hoặc StoryAction; không bắt buộc
    principal_variation: Sequence[object] = ()
    confidence: float = 0.0          # [0,1], tùy nguồn (vd search visit share)
    deterministic: bool = True

class ClassicEvaluator(Protocol):
    def __call__(self, view: "ClassicPositionView", rule: RuleKey) -> float: ...  # [-1,1] góc nhìn X

class StoryEvaluator(Protocol):
    def __call__(self, view: "StoryStateView", stage_key: str) -> float: ...      # [-1,1] góc nhìn PLAYER

# ---- Terminal (thuần luật, tái sử dụng bởi search & evaluation) ----
def terminalClassic(view: "ClassicPositionView", rule: RuleKey) -> TerminalInfo: ...
def terminalStory(view: "StoryStateView") -> TerminalInfo: ...

# ---- Chiến thuật theo luật / stage ----
def tacticalClassic(view: "ClassicPositionView", rule: RuleKey) -> float:
    """[-1,1] góc nhìn X: open/closed four, fork, VCF tiềm năng, chặn threat.
    Normal: 5+ thắng. Vietnam: đúng 5 trừ khi cả 2 đầu bị chặn, rìa = chặn, >=6 luôn thắng."""
def tacticalStory(view: "StoryStateView", stage_key: str) -> float:
    """[-1,1] góc nhìn PLAYER: chênh HP, combo, threat board, giá trị item/hiệu ứng, tempo, stage objective."""

# ---- Hàm đánh giá công khai ----
def evaluateClassic(
    view: "ClassicPositionView",
    rule: RuleKey,
    *,
    evaluator: ClassicEvaluator | None = None,   # None → fallback heuristic
    weights: Mapping[str, float] | None = None,  # mặc định settings
) -> EvalResult: ...

def evaluateStory(
    view: "StoryStateView",
    stage_key: str,
    *,
    evaluator: StoryEvaluator | None = None,
    weights: Mapping[str, float] | None = None,
) -> EvalResult: ...

# ---- Tiện ích cho việc chấm nước đi / Game Evaluation ----
def terminalToScore(info: TerminalInfo) -> float: ...          # +100 / -100 / 0
def blendValues(model_v: float, tactical_v: float, terminal: TerminalInfo,
                w_model: float, w_tactic: float) -> EvalBreakdown: ...

def evaluateClassicMove(
    before: "ClassicPositionView", move: tuple[int, int], rule: RuleKey,
    *, evaluator: ClassicEvaluator | None = None,
) -> EvalResult:
    """Đánh giá vị trí SAU nước move (không mutate before), góc nhìn X."""

def evaluateStoryAction(
    before: "StoryStateView", action: "StoryAction", stage_key: str,
    *, evaluator: StoryEvaluator | None = None,
    chance_mode: Literal["expected", "worst"] = "expected",
) -> EvalResult:
    """Kỳ vọng (hoặc worst-case) giá trị sau hành động, góc nhìn PLAYER."""
```

**Quy ước cụ thể cho Game Evaluation sau ván:**

- Với mỗi thế cờ/ván, Game Evaluation chỉ cần gọi `evaluateClassic`/`evaluateStory` để lấy `score ∈ [-100,+100]` góc nhìn X/PLAYER; điểm cho người chơi kia = `-score` → tổng 2 người chơi luôn = 0.
- `toGameEvaluation(result)` có thể là helper thuần trong `positionEval.py` hoặc module Game Evaluation tự viết:
  `{"scoreX": result.breakdown.score, "scoreO": -result.breakdown.score, "terminal": terminalInfo, "source": result.source}`.
- **Resign:** Game Evaluation tự tạo `TerminalInfo(is_terminal=True, result=±1, reason="resign")` rồi dùng `terminalToScore` → ±100; không cần AI search. Cần thống nhất ai là người nhận điểm +100 khi đối thủ đầu hàng (giả định trong mục 7).
- **Undo lock:** Game Evaluation khóa undo sau khi ván kết thúc; hợp đồng eval không phụ thuộc lịch sử undo, chỉ đánh giá trạng thái hiện tại; nếu cần chấm chất lượng nước đi, gọi `evaluateClassicMove`/`evaluateStoryAction` trên snapshot trước/sau (bất biến).
- **Điểm kết thúc:** mọi hàm eval khi nhận trạng thái đã kết thúc phải trả terminal ±100/0 bất kể evaluator truyền vào, để Game Evaluation và AI không bao giờ “đánh giá thấp” một nước thắng.

### 4.3. Công thức chi tiết

**Classic (chưa terminal):**

```
tactical_X = clamp(tacticalClassic(view, rule), -1, 1)        # đã ở góc nhìn X
model_X    = clamp(v_side_to_move * sign(current_player == X ? +1 : -1), -1, 1)
final      = clamp(w_m * model_X + w_t * tactical_X, -1, 1)   # mặc định w_m=0.60, w_t=0.40
score      = 100.0 * final
```

Khi `evaluator is None` hoặc lỗi model: `model_X = 0`, `w_m = 0`, `w_t = 1`, `final = tactical_X` (hoặc heuristic fallback đầy đủ V9.1 cho thế cờ) và `source="fallback"`.

**Story (chưa terminal):**

```
tactical_P = clamp(tacticalStory(view, stage_key), -1, 1)
model_P    = clamp(v_model(the current side) * (current == PLAYER ? +1 : -1), -1, 1)
# v_model v1/v2 luôn xuất từ góc nhìn bên được encode; đổi dấu nếu không phải PLAYER
final      = clamp(w_m * model_P + w_t * tactical_P, -1, 1)   # mặc định 0.50 / 0.50
score      = 100.0 * final
```

Terminal Story: `result ∈ {+1,-1,0}` từ `terminalStory` (sau khi xử lý revive/cheat sheet/cannot lose); `final = result`; `score = 100*result`.

**Chuẩn hóa điểm chiến thuật (gợi ý để nằm trong `[-1,1]`):**

- Classic: cộng điểm có trọng số cho threat của X trừ threat của O (four > open three > fork > center/neighbor), chuẩn hóa bằng `tanh(raw / AI_EVAL_TAC_SCALE)`; với Vietnam chỉ tính “winning end” hợp lệ (5 quân một đầu mở hoặc ≥6), không tính dãy 5 bị chặn 2 đầu.
- Story: `raw` như mục 3.3.3, chuẩn hóa `tanh` hoặc clamp; terminal luôn thắng công thức.

### 4.4. Bảo đảm không mutate & tất định

- `ClassicPositionView` / `StoryStateView` dùng tuple/frozenset hoặc bản sao numpy chỉ đọc (`flags.writeable = False`); test sẽ cố tình truyền view rồi so sánh hash/`repr` trước–sau khi gọi `evaluate*`, `terminal*`, `tactical*` để chắc chắn không đổi.
- Test gọi `evaluateStory` với `StoryBattle` đang chạy: `toView(battle)` chụp nhanh, sau đó gọi eval → `battle.events`, `battle.log`, `battle.board.grid`, `battle.rng` không đổi.
- Fallback không dùng `random`/`torch`; nếu search dùng RNG thì seed lấy từ `AI_SEARCH_SEED` (mặc định cố định) và `EvalResult.deterministic=False` khi có RNG.
- Với `evaluateStoryAction` khi chance: `"expected"` trả trung bình có trọng số xác suất; `"worst"` trả giá trị nhỏ nhất theo PLAYER; cả hai không tiêu thụ `battle.rng`.

---

## 5. Lộ trình dữ liệu và huấn luyện

> **Lưu ý trung thực:** huấn luyện/eval bằng GPU hoặc nhiều ván không nằm trong `python src/smoke_test.py`. Smoke test chỉ xác nhận loader, metadata, contract, tính hợp lệ và tất định của fallback; các checkpoint mới chỉ được đưa vào repo/game khi đã qua benchmark và được người dùng chấp thuận. Toàn bộ script train/benchmark đặt dưới `training/` (không import từ `src/`), không thêm dependency bắt buộc mới vào runtime ngoài `requirements.txt` hiện có (`pygame-ce`, `torch`, `numpy`, `numba`).

### 5.1. Classic — dữ liệu, target, vòng lặp

**Nguồn dữ liệu**

| Nguồn | Cách sinh | Mục đích |
| :--- | :--- | :--- |
| Self-play V9.1/V2 | Hai bản checkpoint hiện tại/new đấu nhau, seed cố định, temperature giảm dần (1.0 → 0.3), ghi `(board, side, rule, policy_visits, value, outcome)` | Vòng lặp chính (AlphaZero-style), đặc biệt cho Vietnam nơi dữ liệu ít |
| Replay từ search V2 | Mỗi nước đi lưu `EvalBreakdown` + visit distribution + PV + terminal label | Value/policy distillation, calibration |
| Vị trí chiến thuật tổng hợp | Sinh từ solver VCF/threat + test fixtures (thắng/đỡ 1–2 ply, Vietnam biên) | Hard-example mining, chống bỏ lỡ nước bắt buộc |
| Ván người chơi (tùy chọn) | Chỉ khi có consent/lưu cục bộ; không bắt buộc | Đa dạng khai cuộc, phong cách người |

**Định dạng replay:** 1 file JSONL/`.npz` mỗi lần chạy, header metadata (`git_commit`, `rule`, `model_versions`, `seed`, `games`, `created_at`, `config_hash`); mỗi record tối thiểu: `board_bits`, `side`, `rule`, `policy_target[225]` (visit distribution sau làm mượt Dirichlet), `value_target` (hòa trộn `outcome ∈ {-1,0,1}` và `search_value ∈ [-1,1]` theo `TRAIN_VALUE_OUTCOME_MIX=0.6`), `ply`, `opening_id`.

**Hàm loss đề xuất**

```
L = L_policy + c_v * L_value + c_r * L_rule_aux
L_policy = -Σ_a π_target(a) * log softmax(policy_logits)(a)     # chỉ trên ô trống hợp lệ
L_value  = (v_pred - value_target)^2                            # v_pred ∈ [-1,1] góc nhìn bên đi
L_rule_aux = BCE(dự đoán threat/win-next, nhãn từ solver)        # tùy chọn, giúp Vietnam
```

**Curriculum & opponent pool**

1. **Giai đoạn A:** hành vi V9.1 heuristic + checkpoint legacy; dạy policy bắt chước phân phối visit của search V2.
2. **Giai đoạn B:** self-play với pool gồm: checkpoint mới nhất, 2–3 checkpoint cũ (tránh quên), bot cnn/hybrid legacy (`caro_model.pth`, `vncaromodel.pth`), heuristic thuần; mỗi ván chọn ngẫu nhiên đối thủ có seed.
3. **Giai đoạn C:** hard-example mining từ các ván thua/tactical miss (vị trí có nước thắng bị bỏ lỡ, hoặc thủng defense), oversample 2–5×.
4. **Tách biệt theo luật:** train/eval riêng `normal` và `vietnam` (không dùng chung checkpoint trừ khi huấn luyện đa luật với rule embedding — giai đoạn sau có thể thử). Luôn giữ 1 checkpoint/luật cho tương thích `CHECKPOINT_RULES`.

**Symmetry & augmentation:** 8 phép đối xứng bàn cờ (xoay/gương) cho policy 225 và value giữ nguyên; không lật màu quân (vì X luôn đi trước, value đổi dấu nếu lật màu — có thể dùng như augmentation phụ với nhãn đảo dấu, nhưng cẩn thận luật Vietnam bất đối xứng theo thứ tự ô, đối xứng hình học vẫn đúng).

**Checkpoint & metadata mới**

| Trường | Kiểu | Ý nghĩa |
| :--- | :--- | :--- |
| `format_version` | int | Legacy `91`/`"91-vn-2"` giữ nguyên; bản mới `92` (normal), `"92-vn"` (vietnam) |
| `rule` | str | `"normal"` / `"vietnam"` (hoặc giữ giá trị legacy cho file cũ) |
| `arch` | dict | `{"type": "GomokuNet", "channels": 32, "blocks": 5, "input_planes": 3, "policy_size": 225}` |
| `encoding` | str | `"own,enemy,empty"` |
| `directional_adapters` | int | `0` (giữ kiến trúc legacy cho tới khi có kiến trúc mới) |
| `model_state_dict` | mapping | Trọng số — **tên key tương thích `GomokuNet` để có thể nạp lẫn** |
| `training` | dict | `git_commit`, `data_hash`, `games`, `iter`, `config_hash`, `eval_elo`, `eval_winrate`, `eval_games` |
| `created_at` | ISO str | Thời điểm tạo |

**Tương thích & di trú:** `ModelPlayer` dùng registry `(rule, format_version) -> loader/arch`. Loader mới đọc metadata rồi chọn `GomokuNet` (hoặc kiến trúc tương lai); file legacy vẫn đi đúng nhánh cũ, hành vi không đổi. Nếu `format_version` lạ → log cảnh báo và fallback heuristic, không crash. Không ghi đè `caro_model.pth`/`vncaromodel.pth`; checkpoint mới đặt tên `caro_model_v2.pth`, `vncaromodel_v2.pth` (hoặc thư mục `checkpoints/` được git-ignore/khai báo rõ) và chỉ chọn làm mặc định khi KPI đạt.

### 5.2. Story — dữ liệu, target, vòng lặp

**Môi trường huấn luyện:** `storyEnv.py` (headless) tái hiện chính xác `StoryBattle` + `STORY_BATTLES` (12 stage, item cycle, revive, cheat tear, chance item, board-full penalty). Bắt buộc parity test trước khi dùng để train. Không dùng lại `CaroItemEnv` cũ trừ khi đã port đầy đủ các khác biệt đã liệt kê ở mục 1.2.

**Dữ liệu / target**

| Thành phần | Nội dung |
| :--- | :--- |
| State encoding v2 | 3 plane + inventory 2 bên + scalar mở rộng (mục 3.3.4); v1 encoder giữ nguyên để load checkpoint cũ |
| Policy board target | Visit distribution từ `StoryAdvisor` (search) hoặc phân phối hành động tốt theo oracle; mask ô trống |
| Policy item target | Phân phối trên 14 hành động item (gồm `dark_lock`), gồm cả “không dùng item”; mask theo legality; **không dùng 1 nhãn cho `None` đơn thuần mà giữ xác suất item theo tình huống** |
| Value target | `[−1,1]` góc nhìn bên đi: outcome ±1/0 kết hợp `search_value` (hoặc chênh HP chuẩn hóa `tanh(Δhp / STORY_AI_HP_SCALE)` làm shaping nhẹ ở giai đoạn đầu); terminal luôn ±1/0 |
| Reward (nếu RL/PPO) | `r = 1` thắng, `-1` thua, `0` hòa; shaping nhỏ theo HP/combo/threat chỉ ở giai đoạn đầu và giảm dần về 0 để tránh lệch mục tiêu; phạt dùng item lãng phí có thể học từ search |
| Stage curriculum | (1) stage thường không địch đặc biệt (`tra_sua`, `cu_dem`, `quy`, `giu_cho`, `deadline`, `quang`, `duc`, `thu_thu`, `hoc_bong`); (2) `kiet` (revive 30) + `tutorial_khoa` (`cannot_lose`); (3) `trung_phase1` (HP/DMG khác, tear, auto item, dark_lock) |
| Augmentation | Đối xứng hình học 8 phép trên board + item/effect giữ nguyên; không lật người chơi vì inventory/HP hai bên bất đối xứng, nếu lật phải đổi chỗ toàn bộ state hai bên |

**Vòng lặp huấn luyện đề xuất:** ưu tiên **imitation + value distillation từ search** (ổn định, không cần reward shaping phức tạp) trước, sau đó **PPO/self-play** với opponent pool gồm: checkpoint v1 (greedy), checkpoint v2 cũ, `StoryFallbackOpponent`, `StoryAdvisor` search ở nhiều mức budget (đóng vai trò “thầy” mạnh hơn). Mỗi iteration: thu thập ván/position từ search → train policy/value → đánh giá bằng `storyBenchmark` → chỉ giữ checkpoint nếu không giảm win-rate trên tập stage giữ chân.

**Checkpoint v2 metadata:** `format_version="story-item-v2"`, `size=15`, `win_len=5`, `base_dmg=10`, `input_channels` (19 hoặc mở rộng), `extra_channels`, `item_keys` (14, có `"dark_lock"`), `inventory_encoding`, `stage_features`, `model_state_dict` với key tương thích `StoryItemNet` v1 cho các nhánh dùng chung (conv/res blocks/policy conv), `training` như trên. Loader `StoryModelPlayer` kiểm tra metadata chặt như hiện tại; nếu không khớp v1/v2 → fallback. Không sửa `caro-ai-item-v1.pt`; checkpoint v2 đặt tên mới (`caro-ai-item-v2.pt`) và chỉ bật khi có file + test.

### 5.3. Harness đánh giá & ELO

| Công cụ | Hiện trạng | Nâng cấp |
| :--- | :--- | :--- |
| `src/benchmark_elo.py` | Chỉ đấu bot trong `botRoster`; round-robin; K=32; không seed/CI; Vietnam chỉ 1 bot | Thêm `--checkpoint-x/--checkpoint-o` (hoặc `--agent` spec), `--mode`, `--rule`, `--games`, `--seed`, `--threads`, `--time-budget-ms`, `--swap-sides`, xuất JSON (win/draw/loss, ELO Δ, CI bootstrap 95%), tách module thuần `aiBenchmark.py` để test headless không cần pygame display; giữ CLI cũ cho roster |
| `storyBenchmark.py` (mới) | Chưa có | Chạy N ván/stage (seed cố định) giữa `StoryAdvisor`/model và các đối thủ (v1 greedy, fallback, search budget thấp/cao); metric: win-rate, trung bình HP còn lại, số lượt, tỷ lệ dùng item, tỷ lệ dùng `dark_lock`, lỗi illegal; xuất JSON + CI |
| `evalFixtures.py` (mới hoặc trong test) | Rải rác trong smoke | Bộ vị trí Classic (normal/Vietnam, thắng/đỡ 1 ply, biên, ≥6, bị chặn 2 đầu, hòa) và Story (lethal, heal, dark lock, chocolate block, revive, tear) kèm đáp án kỳ vọng; dùng chung smoke + benchmark |

**Ngân sách compute ước tính:** Classic self-play 200–500 ván/iteration trên CPU (1 thread/model) mất hàng giờ; khuyến nghị chạy trên GPU/Colab như notebook hiện có, hoặc chỉ huấn luyện nhẹ (fine-tune từ checkpoint legacy) trước. Story 12 stage × 50 ván/stage với search depth 2–3 có thể chạy CPU qua đêm. **Không đưa các bước này vào smoke test.**

---

## 6. Lộ trình triển khai

### 6.1. Các giai đoạn, mốc, ưu tiên, công sức, phụ thuộc

| Giai đoạn | Nội dung chính | Ưu tiên | Công sức ước tính | Phụ thuộc | Đầu ra / mốc kiểm tra |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **P0.1 — Nền tảng & contract** | `positionEval.py`, `ClassicPositionView`/`StoryStateView`, `terminalClassic`/`terminalStory`, `tacticalClassic`/`tacticalStory`, fallback tất định, `toGameEvaluation` helper, test bất biến/góc nhìn X/terminal | **P0** | 2–3 ngày | Không | Smoke test contract xanh; Game Evaluation có thể gọi ngay (kể cả Resign qua `TerminalInfo`) |
| **P0.2 — Story an toàn & `dark_lock` (không cần train)** | `storyView.toView`, `storyEnv` parity, `StoryAdvisor` lớp A (enumerate legal gồm `dark_lock`, lethal/survival, greedy v1 prior + luật), fallback; sửa UI chạy async | **P0** | 3–4 ngày | P0.1 | Không còn bỏ lỡ nước thắng/đỡ 1 lượt; AI dùng `dark_lock` khi hợp lệ; UI không block |
| **P0.3 — Classic tactical/time budget** | `classicRules`, `classicThreats`, VCF/VCT có deadline, PUCT/PVS có time budget + TT + candidate pruning, fallback V9.1 tách hàm thuần, async worker deadline/hủy | **P0** | 4–6 ngày | P0.1 | KPI latency đạt; 0% bỏ lỡ tactical trên fixtures; `hybrid` cũ vẫn rollback được |
| **P1.1 — Story joint search** | `StoryAdvisor` lớp B: expectimax/beam có budget trên top-K hành động, chance kỳ vọng, stage-aware eval, MCTS nhỏ tùy chọn, async + hủy | **P1** | 4–6 ngày | P0.2 | Win-rate stage thường tăng rõ so với greedy v1 trên `storyBenchmark`; Story p95 ≤ 700 ms |
| **P1.2 — Benchmark & dữ liệu** | `aiBenchmark.py` + mở rộng `benchmark_elo.py` (A/B, seed, CI), `storyBenchmark.py`, `evalFixtures.py`, log thống kê | **P1** | 2–3 ngày | P0.3, P1.1 | Chạy được A/B V9.1 vs V2 cho cả normal & vietnam; báo cáo KPI tự động |
| **P1.3 — Classic model v2 (tùy chọn nếu cần)** | Train loop/self-play/replay trong `training/`, checkpoint format `92`/`92-vn`, loader registry, metadata, distillation/hard mining | **P1** | 3–5 ngày code + compute ngoài | P0.3, P1.2 | Checkpoint v2 đạt KPI strength; file legacy vẫn load nguyên trạng |
| **P2.1 — Story model v2** | `StoryItemNet` v2 (inventory + `dark_lock` + stage features), `storyEnv` training/PPO/distill, metadata v2, curriculum 3 nhóm stage | **P2** | 4–7 ngày code + compute ngoài | P1.1, P1.2 | Checkpoint v2 + search thắng v1 + search (hoặc ≥ mục tiêu KPI Story); loader v1 không đổi |
| **P2.2 — Opening book & tinh chỉnh** | Thu thập opening book từ self-play chất lượng cao, tune weights/tham số bằng benchmark, tối ưu batch inference/bộ nhớ | **P2** | 2–4 ngày | P1.3 | Cải thiện nhỏ ổn định, không tăng latency; book tắt được bằng setting |
| **P2.3 — Tích hợp Game Evaluation** | Chốt adapter `toGameEvaluation`, tài liệu API cho agent Game Evaluation, test Resign/Undo-lock ở phía contract | **P1** (phối hợp) | 1 ngày | P0.1 | Game Evaluation dùng lại `evaluate*` không sửa lõi AI |

**Thứ tự thực thi khuyến nghị:** P0.1 → P0.2 (cải thiện người chơi thấy ngay ở Story) → P0.3 → P1.2 → P1.1/P1.3 → P2.1 → P2.2. Có thể song song P0.2 và P0.3 sau P0.1 (không đụng cùng file: Story dùng `storyView/storySearch/storyGameScreen`, Classic dùng `classicRules/classicThreats/classicSearch/modelPlayer/gameScreen`; chỉ `positionEval.py` và `settings.py` cần merge cẩn thận).

### 6.2. Bản đồ thay đổi theo file

**Module mới (camelCase, flat trong `src/`, không tạo package):**

| File mới | Trách nhiệm | Ghi chú thiết kế |
| :--- | :--- | :--- |
| `src/positionEval.py` | Hợp đồng eval dùng chung: dataclass, `terminalClassic/Story`, `tacticalClassic/Story`, `evaluateClassic/Story`, `evaluateClassicMove/StoryAction`, `toGameEvaluation` | Không import pygame/torch/modelPlayer; thuần dữ liệu |
| `src/classicRules.py` | Bitboard/view, terminal & threat detection đúng Normal/Vietnam, đối chiếu `WinRule` | Có thể gộp vào `classicPosition.py` nếu muốn ít file; ưu tiên tách rule khỏi search |
| `src/classicThreats.py` | VCF/VCT solver thuần, move classification (four/three/fork), candidate generation | Hàm Numba tách từ `modelPlayer.py` hoặc gọi lại; không đổi hành vi `hybrid` cũ |
| `src/classicSearch.py` | Pipeline `hybrid_v2`: iterative deepening, PUCT/PVS, TT, quiescence, time budget, trả `EvalResult` + `best_action` | Nhận evaluator callback (neural/fallback), không chạm `Board` |
| `src/classicAdvisor.py` (hoặc trong `classicSearch.py`) | Adapter mỏng cho `GameScreen`/worker: chọn evaluator, gọi search, đóng gói kết quả | Giữ `ModelPlayer` public API cũ |
| `src/storyView.py` | `StoryStateView`, `toView(battle)`, clone/apply thuần, stage params | Không đụng pygame; test parity |
| `src/storyEnv.py` | Môi trường headless cho search/training, parity với `StoryBattle` | Có thể bước đầu là wrapper mô phỏng; đảm bảo random seed inject được |
| `src/storySearch.py` | `enumerateTurnActions`, chance outcomes, heuristic/neural eval, expectimax/beam/MCTS `StoryAdvisor` | Nhận `StoryEvaluator`; hỗ trợ `dark_lock` |
| `src/storyBenchmark.py` | Harness eval Story (CLI + hàm) | Chỉ dùng trong test/CLI, không import từ UI |
| `src/aiBenchmark.py` (hoặc mở rộng `benchmark_elo.py`) | Harness A/B Classic + ELO/CI + JSON | Tách thuần để test headless |
| `src/evalFixtures.py` | Bộ vị trí test dùng chung smoke/benchmark | Chỉ dữ liệu, không side effect |
| `training/caro_train_v2.py` (hoặc notebook mới) | Vòng lặp self-play/teacher-student Classic, replay, metadata | Không nằm trong runtime game |
| `training/story_train_v2.py` | Vòng lặp train Story v2 trên `storyEnv` | Không nằm trong runtime game |
| `training/evalReport.md` / JSON | Báo cáo KPI sau mỗi lần benchmark (tùy chọn, ngoài smoke) | Không commit checkpoint lớn nếu không được duyệt |

**File hiện có cần sửa (tối thiểu, giữ tương thích):**

| File | Thay đổi dự kiến | Rủi ro cần kiểm soát |
| :--- | :--- | :--- |
| `src/modelPlayer.py` | Thêm loader registry cho format `92`, mode `hybrid_v2`, gọi `classicAdvisor`; tách fallback heuristic ra hàm thuần; **giữ nguyên** `GomokuNet`, `CHECKPOINT_RULES`, mode `hybrid`/`cnn`, Numba cũ | Không đổi output khi `AI_V2_ENABLED=False`; smoke legacy giữ nguyên |
| `src/gameScreen.py` | Worker gọi advisor mới; thêm deadline/hủy khi timeout; map `EvalResult` (score/value) sang `_bot_eval`; giữ `InferenceBoard` + cache theo key (thêm version/v2 flag vào key) | Không block main loop; `undo()`/`rematch` hủy future cũ; không đổi state enum |
| `src/storyModelPlayer.py` | Thêm nhận diện metadata v2 + kiến trúc mở rộng (inventory, 14 item logits) bên cạnh v1 strict; giữ nguyên `StoryItemNet` v1 và `MODEL_ITEM_KEYS` cũ; bổ sung `encode_state_v2` | Legacy checkpoint vẫn qua smoke cũ; v2 không làm hỏng v1 |
| `src/storyGameScreen.py` | Thay `_run_ai_turn()` đồng bộ bằng worker async cho `StoryAdvisor` (future + request key + hủy khi interlude/dialog/đổi stage/game over); giữ `FakeStoryOpponent`/controller injection và fallback | Không gọi AI khi `_ai_blocked`; test screen integration hiện có phải xanh; không đổi `ScreenState` |
| `src/storyBattle.py` | Chỉ thêm hàm đọc/thuần nếu cần (`toView` có thể nằm ở `storyView.py` nên ưu tiên không sửa); nếu thêm thì không đổi hành vi, không thêm subclass | Tránh đụng logic luật; parity test bảo vệ |
| `src/settings.py` | Thêm nhóm tunable mới (bảng 6.3) với giá trị mặc định an toàn; giữ nguyên tên cũ | Không xóa/đổi nghĩa biến cũ; comment rõ đơn vị |
| `src/benchmark_elo.py` | Ủy quyền cho `aiBenchmark.py`, thêm CLI flags mới, giữ CLI cũ | Hành vi mặc định tương thích |
| `src/botRoster.py` | (Tùy chọn) thêm bot mới dùng `hybrid_v2`/checkpoint v2 hoặc thêm mode vào custom bot; giữ bot cũ | Nếu không muốn đổi roster, chỉ bật `AI_V2_ENABLED` cho bot hiện có |
| `src/smoke_test.py` | Thêm test contract/eval/fallback/dark_lock/async; **không xóa test cũ** | Giữ thời gian chạy smoke hợp lý (tránh test search lâu > vài giây) |

**Không tạo/không vi phạm:** không thêm subclass `Screen`/`Dialog`; không thay `ScreenState`; không thêm module đặt tên snake_case (trừ script trong `training/` nếu muốn, nhưng nên camelCase cho nhất quán); không thêm dependency runtime ngoài `requirements.txt`; không sửa/xóa file untracked người dùng.

### 6.3. Tunables mới trong `settings.py` (đề xuất, có thể tinh chỉnh khi benchmark)

| Nhóm | Setting | Mặc định đề xuất | Ý nghĩa |
| :--- | :--- | :--- | :--- |
| Classic chung | `AI_V2_ENABLED` | `False` ban đầu, bật `True` khi đạt KPI | Công tắc rollback toàn bộ V2; `False` → hành vi V9.1 y như hiện tại |
| Classic chung | `AI_TIME_BUDGET_MS` | `600` | Ngân sách mềm cho iterative deepening / MCTS |
| Classic chung | `AI_HARD_TIME_BUDGET_MS` | `1100` | Deadline cứng; quá hạn trả best-so-far/fallback |
| Classic chung | `AI_MAX_DEPTH` | `6` | Độ sâu tối đa PVS / VCT |
| Classic chung | `AI_MAX_NODES` | `2000` | Giới hạn node MCTS / node search mỗi nước |
| Classic chung | `AI_SEARCH_ALGO` | `"puct"` | `"puct"` hoặc `"alphabeta"` |
| Classic chung | `AI_CANDIDATE_WIDTH` | `12` | Số nước ứng viên root sau pruning |
| Classic chung | `AI_QUIESCENCE_DEPTH` | `2` | Độ sâu kiểm tra threat sau nước tốt nhất |
| Classic chung | `AI_TT_ENTRIES` | `100000` | Kích thước transposition table tối đa |
| Classic chung | `AI_INFER_BATCH` | `8` | Số leaf gom mỗi lần gọi model |
| Classic chung | `AI_SEARCH_SEED` | `0` | Seed cho search có RNG; `AI_DETERMINISTIC=True` bỏ RNG |
| Classic chung | `AI_DETERMINISTIC` | `True` | Đảm bảo cùng input → cùng nước đi |
| Classic eval | `AI_EVAL_MODEL_WEIGHT` / `AI_EVAL_TACTICAL_WEIGHT` | `0.60` / `0.40` | Trọng số trộn trong `positionEval` Classic |
| Classic eval | `AI_EVAL_TAC_SCALE` | `20.0` | Hệ số chuẩn hóa `tanh` của điểm chiến thuật |
| Classic book | `AI_OPENING_BOOK_ENABLED` | `False` | Bật/tắt opening book (P2) |
| Classic book | `AI_OPENING_BOOK_PATH` | `"training/openingBook.json"` | Đường dẫn book (tương đối repo root) |
| Story chung | `STORY_AI_TIME_BUDGET_MS` | `500` | Ngân sách mềm cho `StoryAdvisor` |
| Story chung | `STORY_AI_HARD_TIME_BUDGET_MS` | `900` | Deadline cứng worker Story |
| Story chung | `STORY_AI_SEARCH_DEPTH` | `3` | Độ sâu expectimax/beam (tính theo lượt) |
| Story chung | `STORY_AI_BEAM_WIDTH` | `6` | Số hành động giữ lại mỗi tầng |
| Story chung | `STORY_AI_TOP_K` | `10` | Số hành động vào tìm kiếm sâu sau scoring thô |
| Story chung | `STORY_AI_BOARD_WIDTH` | `20` | Số ô ứng viên board mỗi lượt |
| Story chung | `STORY_AI_MAX_NODES` | `400` | Giới hạn node search Story |
| Story chung | `STORY_AI_CHANCE_MODE` | `"expected"` | `"expected"` hoặc `"worst"` |
| Story chung | `STORY_AI_DARK_LOCK_ENABLED` | `True` | Cho phép search/heuristic dùng `dark_lock` dù v1 không có logit |
| Story chung | `STORY_AI_MODEL_VERSION` | `"auto"` | `"auto"` (theo metadata) / `"v1"` / `"v2"` |
| Story eval | `STORY_AI_EVAL_WEIGHTS` | dict trọng số mặc định `hp/combo/board/items/effects/tempo` | Trọng số `evaluateStoryState`; có thể override theo stage |
| Story eval | `STORY_AI_STAGE_WEIGHTS` | dict theo `stage_key` (boss/survival override) | Trọng số riêng cho `tutorial_khoa`, `kiet`, `trung_phase1`… |
| Story eval | `STORY_AI_TAC_WEIGHT` | `0.50` | Trọng số tactical trong blend model/tactical (model còn lại `1 - w`) |
| Story eval | `STORY_AI_POLICY_BONUS` | `0.05` | Hệ số cộng log-prob policy trong scoring hành động |
| Story eval | `STORY_AI_HP_SCALE` | `50.0` | Chuẩn hóa chênh HP cho shaping/value (nếu dùng) |
| Contract | `AI_SCORE_SCALE` | `100.0` | Thang điểm chuẩn hóa `[-100,+100]` |
| Contract | `AI_EVAL_CONTRACT_VERSION` | `1` | Phiên bản hợp đồng eval để Game Evaluation kiểm tra tương thích |
| Benchmark | `BENCH_DEFAULT_GAMES` | `200` | Số ván mặc định cho A/B Classic |
| Benchmark | `BENCH_STORY_GAMES_PER_STAGE` | `50` | Số ván mặc định mỗi stage Story |

### 6.4. Tích hợp async & hiệu năng

**Classic (`GameScreen`):**

- Giữ 1 worker `ThreadPoolExecutor(max_workers=1)` hiện có (đủ vì mỗi ván chỉ 1 AI suy nghĩ); yêu cầu mới mang thêm `request_id`/`(history_id, len(moves), current_player, rule.key, v2_flag)`; nếu state đổi (người chơi đi, undo, rematch, rời màn hình) → future cũ bị bỏ qua/`cancel_inference()`, kết quả cũ không được áp vào bàn.
- Worker nhận snapshot `InferenceBoard` đã bất biến; thời gian search bị chặn bởi `AI_HARD_TIME_BUDGET_MS`; kết quả trả `move` + `EvalResult`/`search_meta`; main thread chỉ áp nước khi `request_id` còn khớp.
- `torch.set_num_threads(1)` giữ nguyên trong worker để tránh tranh chấp; batch inference gom leaf trong `classicSearch`.
- `_bot_eval` dùng `score/100` (góc nhìn bên người chơi? cần đổi dấu theo X/O khi hiển thị biểu cảm bot — hiện `_bot_eval` là giá trị từ góc nhìn AI/bên đi, cần map cẩn thận để không đảo happy/tense). Ghi chú: `EvalResult` luôn góc nhìn X; khi cập nhật portrait cho bot O, dùng `-score/100` hoặc helper `valueForPlayer(result, player)`.

**Story (`StoryGameScreen`):**

- Thay `_run_ai_turn()` đồng bộ bằng cơ chế giống Classic: worker riêng (`ThreadPoolExecutor(max_workers=1)` hoặc shared executor), snapshot `StoryStateView` được chụp trên main thread ngay khi đến lượt AI; worker chạy `StoryAdvisor.choose`; main thread trong `update()` kiểm tra future.
- **Điều kiện hủy/bỏ kết quả:** `is_over`, `_interlude` đang hiện, `flow.dialog_active`, `current_player != ENEMY`, `stage_key` đổi, rời screen; mỗi request có `request_id` tăng dần. Khi future xong nhưng state không còn khớp → hủy kết quả, không áp item/move.
- Trong lúc chờ AI, UI vẫn vẽ bình thường; có thể hiển thị trạng thái “AI đang suy nghĩ” (tùy chọn, dùng asset/label hiện có, không bắt buộc). Không khóa main thread.
- Áp hành động qua đúng các hàm hiện có (`_use_item`, `_place`, `end_turn`) để giữ event/interlude/quip; nếu hành động không còn hợp lệ (hiếm khi do state đổi) → fallback tất định ngay trên main thread.
- Khi `STORY_AI_ENABLED=False` hoặc opponent được inject (`App(story_opponent=...)`): giữ nguyên luồng cũ (không worker) để smoke test hiện tại không đổi hành vi.

**Hiệu năng & bộ nhớ:**

- TT/cache neural có giới hạn kích thước cố định (`AI_TT_ENTRIES`), clear theo thế hệ; không giữ danh sách node vô hạn giữa các ván.
- `StoryAdvisor` clone state bằng cấu trúc phẳng (tuple/bitboard), tránh tạo `Board`/`pygame.Surface`; memory mỗi node search ước tính < 1 KB, beam 6 × depth 3 × branching ~30 → vài nghìn node, vài MB.
- Benchmark latency đo trong worker (không tính thời gian chờ frame) và đo độ trễ phản hồi UI (frame time) để phát hiện block.

### 6.5. Smoke test mới cần bổ sung (`src/smoke_test.py`)

| # | Test | Nội dung kiểm tra |
| :--- | :--- | :--- |
| 1 | `test_eval_contract_shapes` | `EvalResult` trả `model_value_raw/final_value ∈ [-1,1]`, `score ∈ [-100,100]`, `score == 100*final_value`, `perspective=="X"` |
| 2 | `test_eval_terminal_classic_rules` | Normal 5+ thắng; Vietnam: 5 bị chặn 2 đầu không thắng, 5 một đầu mở thắng, rìa tính chặn, ≥6 thắng; terminal luôn `score=±100/0` bất kể evaluator |
| 3 | `test_eval_perspective_fixed_x` | Cùng thế cờ đổi `current_player` X↔O: `model_value_raw` đổi dấu đúng quy ước (khi evaluator giả lập trả theo bên đi), terminal không đổi; Story `PLAYER` cố định |
| 4 | `test_eval_no_mutation` | Trước/sau khi gọi `evaluateClassic/evaluateStory/tactical*` + `toView(battle)`: grid, moves, HP, items, effects, `events`, `log`, `rng` không đổi; view là bất biến |
| 5 | `test_eval_fallback_deterministic` | Không checkpoint/evaluator=None/lỗi giả lập: cùng input gọi 20 lần → cùng `score`, `source=="fallback"`, `deterministic==True` |
| 6 | `test_eval_blend_and_weights` | Terminal override blend; công thức `w_m*model + w_t*tactical`; clamp biên; `terminalToScore` |
| 7 | `test_game_eval_adapter` | `toGameEvaluation` trả 2 điểm `[-100,100]` tổng 0; Resign tạo terminal ±100; Undo-lock độc lập contract |
| 8 | `test_story_dark_lock_action_mask` | `StoryAdvisor` coi `dark_lock` là hành động hợp lệ khi có trong slot, không bị mask bởi model v1; `StoryModelPlayer` v1 vẫn giữ `MODEL_ITEM_KEYS` cũ và hành vi cũ |
| 9 | `test_story_env_parity_storybattle` | Cùng seed + chuỗi hành động trên `StoryBattle` và `storyEnv`: trạng thái/winner khớp sau từng bước (gồm line 5, chocolate, lock, dark_lock, bad_apple/mu_jersey đã seed, board-full penalty) |
| 10 | `test_story_advisor_safety` | Vị trí lethal: chọn nước thắng ngay; vị trí đối thủ sắp có line 5: chọn đỡ/heal/shield/dark_lock đúng; không trả hành động illegal; tất định khi `STORY_AI_DETERMINISTIC=True` |
| 11 | `test_classic_search_budget_and_fallback` | Với evaluator giả chậm, search dừng trước hard deadline, trả nước hợp lệ best-so-far; timeout không crash; TT không làm sai kết quả so với không TT trên bộ fixture nhỏ |
| 12 | `test_classic_fallback_without_torch` | Tắt/giả lập thiếu checkpoint: fallback V9.1 chọn đủ nước thắng/đỡ trên fixture, không import lỗi |
| 13 | `test_async_screen_cancellation` | `GameScreen`/`StoryGameScreen` với advisor giả chậm: đổi state/undo/interlude/dialog → kết quả cũ bị bỏ, không áp nhầm; không gọi AI khi blocked; `STORY_AI_ENABLED=False` giữ luồng cũ |
| 14 | `test_checkpoint_metadata_versions` | Loader nhận legacy `caro_model.pth`, `vncaromodel.pth`, `caro-ai-item-v1.pt`; từ chối metadata sai/thiếu; nhận checkpoint v2 giả lập (nếu file tồn tại hoặc tạo state tạm trong test) |
| 15 | `test_story_benchmark_smoke` | Chạy 1 ván ngắn/stage với seed cố định (hoặc 1–2 stage đại diện) không lỗi illegal, xuất metric cơ bản; không bắt buộc checkpoint thật |

### 6.6. Rủi ro & biện pháp giảm thiểu

| Rủi ro | Mức | Dấu hiệu | Giảm thiểu |
| :--- | :--- | :--- | :--- |
| Sai luật Vietnam trong search mới (5 bị chặn 2 đầu, rìa, ≥6) | Cao | Fixture lệch `WinRule.accepts`; AI “tưởng thắng” hoặc bỏ đỡ | `classicRules` đối chiếu `WinRule`; test exhaustive run length/đầu mở; terminal trong eval/search dùng chung 1 hàm |
| Search làm treo UI / frame drop | Cao | Frame > 16 ms khi AI đi; p95 vượt KPI | Worker async + deadline cứng + batch nhỏ; test advisor giả chậm; không gọi search trên main thread |
| Story clone state lệch `StoryBattle` (chance, cycle, revive…) | Cao | Parity test fail; AI chọn hành động vô nghĩa | `storyEnv` parity test bắt buộc trước khi dùng; `StoryBattle` là chân lý; thêm fixture cho từng item/stage đặc biệt |
| `dark_lock` bị dùng sai/không hợp lệ | Trung bình | Smoke mask fail; battle từ chối action | Sinh action qua `StoryStateView` mô phỏng đúng `can_use_item`; validate lại bằng `battle` trước khi áp; test riêng |
| Overfit stage/checkpoint v2 giảm chất lượng stage khác | Trung bình | `storyBenchmark` stage giữ chân tụt | Curriculum 3 nhóm + tập giữ chân mỗi stage; chỉ nhận checkpoint khi không giảm win-rate; giữ v1 làm fallback |
| Checkpoint mới phá vỡ tương thích cũ | Cao | Smoke legacy fail; bot cũ đổi hành vi | Registry format_version; `AI_V2_ENABLED=False` rollback; không sửa file `.pth`/`.pt` cũ; loader strict |
| Tăng bộ nhớ/time do TT/cache/MCTS | Trung bình | RSS tăng, p95 tăng | Giới hạn `AI_TT_ENTRIES`, `AI_MAX_NODES`; clear theo ván/generation; benchmark bộ nhớ |
| Search Story branching item×board bùng nổ | Trung bình | p95 vượt 900 ms, depth không đạt | Prune board theo neighbor/threat/neural top-K; item chỉ ≤ 4 lựa chọn; beam nhỏ; deadline + best-so-far |
| Trọng số heuristic chưa tối ưu gây đánh giá lệch | Trung bình | AI “thủ” quá mức hoặc bỏ combo | Tune bằng benchmark/fixture, đặt trọng số trong `settings.py`, giữ terminal override; thêm test hồi quy hành vi |
| Tốn compute train ngoài phạm vi | Trung bình | Không có checkpoint v2 kịp | P0/P1 Story không phụ thuộc train (dùng v1 + search); train v2 là P2 tùy chọn |
| Xung đột với feature Game Evaluation (agent khác) | Thấp–Trung bình | Hai bên sửa cùng file | Chốt `positionEval.py` là điểm tích hợp duy nhất; Game Evaluation chỉ gọi API, không sửa lõi AI; `AI_EVAL_CONTRACT_VERSION` |
| Tăng thời gian smoke test quá lâu | Thấp | Smoke > vài phút | Dùng evaluator giả, bàn nhỏ/fixture, không chạy checkpoint thật bắt buộc, skip test nặng nếu thiếu torch/GPU |

### 6.7. Tiêu chí chấp nhận (acceptance criteria)

**P0.1 — Contract**
- Tồn tại `positionEval.py` với đủ chữ ký ở mục 4.2 (có thể điều chỉnh chi tiết nhưng giữ tên khái niệm); test 1–7, 14 (phần legacy) xanh.
- `evaluate*` không mutate `Board`/`StoryBattle`; `score ∈ [-100,100]`, tổng 2 phía Game Evaluation = 0; terminal luôn ±100/0; Resign biểu diễn được bằng `TerminalInfo`.

**P0.2 — Story safety + dark_lock**
- `StoryAdvisor` liệt kê đúng legal actions theo `StoryBattle.can_use_item`/move lock; dùng `dark_lock` khi có lợi thế rõ theo bộ test hành vi (≥ 80% tình huống oracle); không bỏ lỡ nước thắng ngay hoặc bước đỡ bắt buộc trên fixtures.
- `storyEnv` parity 100% trên ≥ 500 bước ngẫu nhiên có seed (gồm mọi item/stage đặc biệt); Story AI chạy async, không block main thread; toàn bộ smoke cũ + mới xanh.
- Khi `STORY_AI_ENABLED=False` hoặc inject opponent: hành vi y hệt hiện tại.

**P0.3 — Classic V2**
- `hybrid_v2` đạt KPI latency (p50 ≤ 350 ms, p95 ≤ 900 ms ở mặc định); 0% bỏ lỡ nước thắng/đỡ trên fixtures Normal + Vietnam; terminal nhất quán với `WinRule`.
- A/B harness chạy được với `--checkpoint-x/--checkpoint-o`; `AI_V2_ENABLED=False` cho kết quả/legacy smoke y hệt; fallback tất định không cần torch.

**P1 — Benchmark & Story search**
- `aiBenchmark`/`storyBenchmark` xuất JSON + CI; V2 không tệ hơn V9.1 (mục tiêu thắng ≥ 55% normal, ≥ 52% vietnam, ≥ 200 ván/rule); Story joint search cải thiện win-rate stage thường và ≥ 45% ở `kiet`/`trung_phase1` so với greedy v1 (cùng đối thủ, seed).
- Không rò rỉ bộ nhớ qua 100 ván liên tiếp; hủy future đúng trong mọi chuyển trạng thái screen.

**P2 — Model v2 / opening book / Game Evaluation**
- Checkpoint v2 (nếu triển khai) có metadata đầy đủ, load qua registry, không làm hỏng loader legacy; vượt KPI strength đã đặt và vượt qua tập stage giữ chân; mọi thay đổi được báo cáo bằng benchmark.
- Tài liệu API contract được cập nhật cho Game Evaluation; integration test của họ (nếu có) dùng `positionEval.py` xanh.

---

## 7. Giả định và câu hỏi mở

### 7.1. Giả định

1. **Phạm vi tài liệu:** chỉ là kế hoạch; mọi tên module/hàm/setting là đề xuất có thể đổi khi triển khai, miễn giữ các nguyên tắc: contract bất biến, góc nhìn X/PLAYER cố định, hai thang `[-1,1]`/`[-100,100]`, fallback tất định, module camelCase, tunables trong `settings.py`.
2. **Luật chơi là bất biến:** Normal/Vietnam và toàn bộ cơ chế `StoryBattle` hiện tại không thay đổi trong đợt nâng cấp AI; nếu luật đổi, `positionEval`/`classicRules`/`storyEnv` phải cập nhật đồng bộ và test lại.
3. **Góc nhìn Game Evaluation:** mặc định “người chơi X” ở Classic là người đi trước (PLAYER_X), ở Story là `StoryBattle.PLAYER`; điểm người kia = đối dấu. Nếu Game Evaluation muốn điểm theo “người chơi 1/2” thì adapter map `X/PLAYER` sang người chơi tương ứng.
4. **Resign:** giả định người đầu hàng nhận -100, đối thủ +100 (AI/Game Evaluation tạo `TerminalInfo(reason="resign")`); chưa chốt ai được bấm Resign trong từng mode (xem câu hỏi 4).
5. **Undo lock:** Game Evaluation tự khóa undo sau khi ván kết thúc; hợp đồng eval không quản lý undo. Trong Classic, `undo()` vẫn hủy inference như hiện tại; ở Story hiện không có undo.
6. **Checkpoint người dùng:** `caro-ai-item-v1.pt` là checkpoint hợp lệ đi kèm dự án, dùng làm baseline v1; không sửa/không ghi đè. Checkpoint v2 chỉ được thêm khi có nguồn và được duyệt.
7. **Torch/CPU:** runtime dùng CPU với `torch.set_num_threads(1)` như hiện tại; GPU chỉ dùng khi train/benchmark ngoài game. Nếu máy không có torch/checkpoint, fallback heuristic vẫn chạy đầy đủ.
8. **Không cần UI mới bắt buộc:** feature nâng cấp AI không thêm màn hình mới; nếu thêm nhãn “AI đang suy nghĩ”/import phải dùng asset text hiện có, font `unicode=True` cho tiếng Việt.
9. **Smoke test không cần checkpoint thật:** giữ pattern hiện có: test checkpoint thật chỉ chạy khi file tồn tại; benchmark/train tách khỏi smoke.
10. **Ngân sách thời gian là mục tiêu mềm:** giá trị mặc định đề xuất có thể điều chỉnh sau khi đo trên máy đích; KPI p50/p95 là mục tiêu thiết kế, không phải hằng số cứng trong test.
11. **Tài liệu cũ `docs/AI_ITEM_TRAINING_PLAN.md`:** chỉ tham khảo lịch sử; kế hoạch này thay thế các điểm khác biệt (13 item logits v1 + `dark_lock` bổ sung, `StoryBattle` là chuẩn luật, `storyEnv` thay `CaroItemEnv`/`storyCore`). Không xóa tài liệu cũ.

### 7.2. Câu hỏi mở (cần người dùng/quản lý dự án chốt)

| # | Câu hỏi | Ảnh hưởng | Đề xuất mặc định |
| :--- | :--- | :--- | :--- |
| 1 | Ngân sách thời gian chấp nhận được cho một nước AI Classic/Story trên máy đích (ví dụ 600 ms/500 ms hay 1–2 s)? | KPI latency, độ sâu search, trải nghiệm chơi | Classic 600 ms mềm/1100 ms cứng; Story 500/900 ms; đo lại trên máy chấm |
| 2 | Có cấp nguồn lực train (GPU/Colab) cho checkpoint Classic v2 và Story v2 không, hay chỉ làm search + heuristic trên checkpoint v1? | Phạm vi P1.3/P2.1, thời gian | Làm P0–P1 (search + v1) trước; train v2 là P2 tùy nguồn lực |
| 3 | Game Evaluation tính điểm theo **X/PLAYER** hay theo **người chơi 1/2** (nếu chế độ Tự chơi hai người cùng máy)? | Adapter `toGameEvaluation` | Chốt API trả cả `scoreX/scoreO` + `scoreForPlayer(1/2)`; X = người đi trước |
| 4 | Ai được quyền Resign (cả hai người/chỉ người chơi/AI cũng resign)? Chế độ nào hỗ trợ Resign? | `TerminalInfo(reason="resign")`, điểm ±100 | cả hai phía người chơi trong ván đang chạy; AI không tự resign; ai bấm đầu hàng nhận -100 |
| 5 | “Undo lock” áp dụng sau khi ván kết thúc hay sau khi Resign, có cho phép New Game/Rematch không? | Ranh giới feature Game Evaluation | khóa Undo khi đã terminal (kể cả Resign); Rematch/New Game vẫn mở |
| 6 | Có muốn giữ `dark_lock` là item chỉ Story (không roll ở classic) và có cân nhắc thêm hiệu ứng/logit cho v2 không? | Item catalog, model v2 | Giữ `dark_lock` chỉ Story; v2 thêm logit index 13, catalog không đổi |
| 7 | Có chấp nhận thêm file checkpoint mới vào repo (`caro_model_v2.pth`, `caro-ai-item-v2.pt`, có thể vài MB) không? | Kích thước repo, phân phối | Đặt ngoài git hoặc git-ignore; chỉ commit nếu người dùng đồng ý |
| 8 | Có cần AI tự động mạnh lên cho mọi bot (kể cả `aiko`/`ren` yếu) hay chỉ bot mạnh `yuki`/`kaito` dùng `hybrid_v2`? | Cân bằng roster/ELO hiển thị | Giữ bot yếu dùng `cnn`/`hybrid` cũ; chỉ bot mạnh bật V2, có thể thêm bot V2 mới thay vì đổi ELO cũ |
| 9 | Có cần hiển thị trạng thái “AI đang tính” hoặc hệ số phân tích (score breakdown) cho người chơi xem không? | UI/label, test screen | Không bắt buộc ở P0–P1; nếu hiển thị thì dùng label hiện có, không thêm subclass `Screen` |
| 10 | Có cần lưu lịch sử eval từng nước phục vụ Game Evaluation (replay grading) không, hay Game Evaluation tự chụp snapshot? | Lưu trữ, định dạng save | Game Evaluation tự chụp snapshot qua `toView`/`InferenceBoard`; AI không ghi vào file save |
| 11 | Có chấp nhận thêm test/benchmark chạy lâu ngoài smoke (script riêng, không CI) không? | Quy trình kiểm thử, compute | Có; script `training/`/CLI riêng, smoke chỉ giữ test nhẹ |
| 12 | Có cần hỗ trợ checkpoint encoding mix cho `caro_model.pth` cũ (ví dụ chuyển `freestyle` sang metadata mới) hay giữ nguyên file cũ? | Registry loader | Giữ nguyên file cũ, không migrate; loader đọc cả legacy và v2 |

---

*Hết tài liệu. Mọi thay đổi code tiếp theo nên bắt đầu từ P0.1 `positionEval.py` + test contract, sau đó P0.2 (Story an toàn + `dark_lock`) và P0.3 (Classic search/time budget), luôn chạy `python src/smoke_test.py` từ repo root.*
