# Báo cáo triển khai Gomoku V9.1 Hybrid

## 1. Phạm vi

Game pygame chạy AI Gomoku V9.1 cục bộ trên CPU. Bàn có 15×15 ô, hai bên đi luân phiên, từ năm quân liên tiếp trở lên theo một trong bốn hướng là thắng. Đây là luật Freestyle của cell đầu trong `Caro.ipynb`. Chế độ mặc định Hybrid dùng cùng checkpoint với chế độ CNN-only.

Checkpoint `src/caro_model.pth` chứa trọng số ZKY-compatible 32×5 và có metadata `stage=pretrained`. Đóng góp của lần triển khai này là chuyển search engine trong notebook vào game, nối nó với bàn cờ và kiểm chứng hành vi. Thử nghiệm distillation trong notebook dùng Rapfi và cơ chế chọn champion. Lần chạy được lưu giữ lại pretrained champion, nên kết quả của champion không thể quy cho fine-tuning.

## 2. Kiến trúc mạng

Đầu vào FP32 có dạng `[B, 3, 15, 15]`. Ba kênh nhị phân lần lượt biểu diễn quân của bên đến lượt, quân đối thủ và ô trống. Mỗi ô có đúng một kênh bằng 1. Cả hai màu dùng chung mạng. Action `a = 15 × hàng + cột` được đổi ngược bằng `divmod(a, 15)`.

```mermaid
flowchart TD
    X["Đầu vào [B, 3, 15, 15]"] --> S["Conv 3×3, 32 kênh → BN → ReLU"]
    S --> R["5 residual blocks · [B, 32, 15, 15]"]
    R --> P["Conv 3×3, 16 kênh → BN → ReLU"]
    P --> L["Conv 3×3, 1 kênh → flatten [B, 225]"]
    L --> M["Mask ô đã có quân → policy"]
    R --> V["Conv 1×1, 1 kênh → BN → ReLU"]
    V --> F["Flatten [B, 225] → Linear 128 → ReLU"]
    F --> Y["Linear 1 → tanh → value [B]"]
```

Stem và các convolution 3×3 trong hai nhánh giữ nguyên kích thước không gian bằng padding 1. Mỗi residual block áp dụng Conv–BN–ReLU rồi Conv–BN, cộng kết nối tắt với đầu vào và áp dụng ReLU. Policy head trả một logit cho mỗi ô. Value head trả giá trị trong `[-1, 1]` từ góc nhìn người đang đi. Giá trị này là ước lượng thế cờ.

| Thành phần | Tham số |
| --- | ---: |
| Stem Conv + BatchNorm | 960 |
| 5 residual blocks, mỗi block 18.624 | 93.120 |
| Policy head | 4.801 |
| Value head | 29.092 |
| **Tổng** | **127.973** |

Khi khởi động, `ModelPlayer` kiểm tra metadata V9.1, Freestyle, 15×15, 32×5, encoding và trạng thái directional adapters. Toàn bộ `model_state_dict`, gồm value head và các buffer BatchNorm, được nạp trên CPU với `strict=True`. Hai chế độ dùng `eval()` và `torch.inference_mode()`. SHA-256 của `src/caro_model.pth` giữ nguyên ở `0399db10262916dc0513b4809013c9df2d7072f70a6b675b4f7b978166e84324`.

## 3. Huấn luyện và chọn checkpoint trong notebook

Notebook nạp pretrained `run10_2000.pth` và kiểm tra SHA-256 của nguồn. Baseline thi đấu 40 ván mỗi đối thủ, đạt score 90,0% với D2, 70,0% với D3 và 75,0% với D4. Rapfi cần đạt ít nhất 60% để được dùng làm teacher. Kết quả qualification là 14/16 ván, tương ứng 87,5%.

Hai worker hoàn tất 230 ván và thực hiện 3.927 truy vấn teacher. 5.000 vị trí sau thu thập và khử trùng gồm 1.911 correction, 2.199 expert và 890 internal. Có 2.334 nhãn cho bên trắng và tỷ lệ bất đồng giữa student với nhãn là 45,12%. Một phần nhãn thế cờ bắt buộc đến từ tactical solver. Train gồm 4.369 vị trí, holdout gồm 631 vị trí, chia theo ID ván. Tập puzzle Win, Block và Fork có 160 vị trí mỗi loại trong từng split độc lập.

Notebook tinh chỉnh policy bằng AdamW, batch 32, learning rate `1e-4` cho policy và `1e-5` cho backbone, weight decay `1e-4`, gradient clipping 1,0 và tối đa 800 bước. Tỷ lệ replay chiến thuật danh nghĩa 5% được làm tròn thành 2 mẫu trong batch. Augmentation D4 xoay và lật đồng thời bàn và nhãn. Sampling ưu tiên các thế student bất đồng với teacher, giảm trọng số nước bắt buộc và cân bằng hai phía.

Trong 100 bước đầu, chỉ hai convolution của policy head được cập nhật. Từ bước 101 mở thêm hai convolution của residual block cuối. Từ bước 401 có thể mở thêm hai convolution của block áp cuối nếu qua tiêu chí holdout và tactical validation. BatchNorm giữ nguyên tham số và running statistics. Value head được đóng băng trong quá trình tinh chỉnh.

```text
L_policy = -mean(Σ_a π_expert(a|s) log π_student(a|s))
L_KL = mean(KL(π_pretrained || π_student))
L_value = mean((v_student - v_pretrained)²)
L_total = L_policy + 0,3 × L_KL + 1,0 × L_value
```

Policy loss học theo nhãn teacher hoặc solver. KL và value retention giữ hành vi gần pretrained khi backbone thay đổi. Notebook đánh giá rẻ mỗi 50 bước, nội suy checkpoint với pretrained theo `α ∈ {0,25; 0,5; 0,75; 1,0}` rồi đưa tối đa ba ứng viên vào full validation. Champion score có external validation dùng 40% Rapfi score, 30% internal selection, 20% Rapfi white score và 10% tactical accuracy. Khi thiếu external validation, notebook dùng 80% internal selection và 20% tactical accuracy.

Các ứng viên phải tăng score ít nhất 0,015 và đáp ứng giới hạn suy giảm tactical, internal selection và lookahead, cùng điều kiện đối đầu với reference. Cross-entropy trên expert holdout giảm từ 1,750 ở bước 50 xuống 1,561 ở bước 800, còn top-1 ở hai mốc là 53,25% và 53,72%. Ba ứng viên được lưu có champion score 0,37642, 0,36692 và 0,39021, so với pretrained 0,39242. Không có ứng viên được promote. Notebook xuất lại pretrained dưới tên `lastest_model.pth`. Game chỉ nạp checkpoint để inference.

## 4. Luồng Hybrid

```text
Mã hóa bàn hiện tại và suy luận policy, value
Tính tactical mask ở gốc
Nếu thế đã giải hoặc mask chỉ có một ô, chọn ô có policy cao nhất trong mask
Tìm VCF chủ động với độ sâu 3 lượt tấn công và tối đa 180 node
Nếu tìm được chuỗi thắng, trả nước đầu của chuỗi
Hợp tối đa 10 ứng viên policy và 4 ứng viên heuristic trong mask
Chấm lookahead một ply, gồm kiểm tra tactical và VCF phòng thủ
Nếu policy và lookahead đồng thuận đủ mạnh, trả nước của lookahead
Chạy PUCT theo các mốc 8, 24 và 48 mô phỏng mới
Trả nước có nhiều lượt thăm nhất khi đạt điều kiện dừng
```

### Tactical Solver và xếp hạng ứng viên

Solver quét các cửa sổ năm ô theo hàng, cột và hai đường chéo. Bốn quân cùng phía và một ô trống tạo một nước thắng. Nếu bên đang đi có nước thắng thì ưu tiên nước đó. Nếu đối thủ có ít nhất hai nước thắng ngay, solver đánh dấu thế thua và giữ các ô chặn làm lựa chọn. Khi đối thủ có đúng một nước thắng, mask buộc chặn tại ô đó. Một fork tạo hai ô thắng riêng biệt sau cùng một nước, nên solver đánh dấu thế thắng khi đã kiểm tra theo thứ tự trên.

Ở gốc, khi đối thủ có thể tạo fork, solver loại những ứng viên để lại fork nếu vẫn còn ứng viên an toàn. Ứng viên thường là ô trống trong khoảng hai hàng và hai cột từ quân đã đặt, với ô giữa là điểm bắt đầu của bàn trống. Heuristic xếp hạng theo `100 × điểm tấn công + 105 × điểm phòng thủ − khoảng cách Manhattan tới tâm`. Điểm mẫu xét chuỗi liền, số đầu mở và mẫu đứt đoạn trong cửa sổ năm ô.

### VCF và phòng thủ

VCF tìm chuỗi nước tạo đe dọa thắng bằng bốn quân. Một nước sinh hai ô thắng và không cho đối thủ thắng ngay kết thúc chứng minh. Khi chỉ có một ô thắng, solver giả lập nước chặn bắt buộc rồi tiếp tục tìm trong giới hạn độ sâu và số node. Hết ngân sách trả về trạng thái chưa chứng minh được.

Ở lookahead, nếu đối thủ đã có nước tạo bốn trên bàn gốc, engine kiểm tra VCF phía đối thủ sau mỗi ứng viên chưa được tactical solver giải. Kiểm tra phòng thủ dùng độ sâu 2 và tối đa 40 node theo notebook.

### Lookahead và góc nhìn value

Lookahead xét trạng thái sau một nước. Trạng thái kết thúc hoặc tactical proof cung cấp giá trị chính xác. Nếu cần dùng mạng, trạng thái con được encode từ phía đối thủ, suy luận theo batch và chấm `clip(-v_con, -0,98, 0,98)` để đưa về phía đang chọn nước. Điểm cuối là `value + 0,08 × ln(max(policy, 1e-8))`. Khi có phương án an toàn, ứng viên bị chứng minh thua bị loại. Engine đi ngay khi ứng viên tốt nhất trùng argmax policy trong tactical mask, chênh điểm lớn hơn 0,20, policy lớn hơn 0,50 và value lớn hơn −0,65.

### Progressive MCTS và tái sử dụng cây

Prior gồm tối đa 20 ô theo policy và tối đa 8 ô theo heuristic, qua tactical mask. Nếu có ứng viên heuristic, 15% khối lượng prior được chia đều cho chúng. Mỗi cạnh lưu số lần thăm `N` và tổng value `W`. PUCT chọn cạnh có prior dương và điểm lớn nhất.

```text
Q(s,a) = W(s,a) / max(N(s,a), 1)
U(s,a) = 1,6 × P(s,a) × sqrt(1 + Σ_b N(s,b)) / (1 + N(s,a))
chọn argmax(Q + U)
```

Mỗi mô phỏng đi xuống tới trạng thái kết thúc, tactical proof hoặc lá cần mạng. Khi backup, value đổi dấu qua mỗi cạnh do hai bên luân phiên. Tại các mốc 8/24/48 mô phỏng mới, engine có thể dừng nếu nước thứ hai có ít nhất 2 lượt thăm, nước dẫn đầu chiếm ít nhất 55%, chênh Q lớn hơn 0,22 và nước dẫn đầu ổn định từ mốc trước hoặc trùng nước lookahead.

Game chuyển gốc cây xuống nhánh tương ứng với từng nước được đặt. `ModelPlayer._sync_position()` bắt kịp các nước mới từ bản chụp `Board.moves` và đối chiếu lại bàn cùng lượt đi trước khi dùng cây. Các bản chụp của một ván đang mở dùng chung mã lịch sử để giữ khả năng tái sử dụng cây. Chơi lại, rời bàn hoặc nạp lịch sử khác sẽ bỏ cây cũ. Nước gợi ý chưa được chơi không làm thay đổi lịch sử.

### Phản hồi giao diện khi AI đang tính

Luồng chính xử lý cú nhấp, đặt quân X và gọi `pygame.display.flip()` trước khi gửi lượt AI sang worker. Worker nhận bản chụp bất biến của bàn và chỉ trả về tọa độ đề xuất. Luồng chính kiểm tra kết quả đã hoàn tất qua `Future.done()`, rồi cập nhật bàn, nhãn trạng thái và lượt chơi. Các frame tiếp tục xử lý sự kiện, hộp thoại và vẽ trong lúc worker chạy.

AI và Hint dùng chung một worker với tối đa một yêu cầu đang xử lý. Bàn khóa nhập khi tới lượt O và nút Hint tạm khóa khi có yêu cầu. Người chơi vẫn có thể đặt quân X trong lúc Hint đang tính. Khi đó kết quả Hint cũ bị bỏ và lượt O chờ worker rảnh. Kết quả được đối chiếu với mã lịch sử, số nước và bên tới lượt trước khi áp dụng. Reset, nạp ván hoặc rời màn hình bàn làm mất hiệu lực yêu cầu cũ, kể cả khi ván tiếp theo có nước mở đầu giống hệt. Hộp thoại đang mở giữ kết quả ở trạng thái chờ cho tới khi đóng hộp thoại hoặc rời ván.

## 5. So sánh với bản trước

| Mục | CNN-only trước đây | Sau khi khôi phục |
| --- | --- | --- |
| Trọng số nạp | Stem, residual blocks, policy head | Toàn bộ checkpoint, gồm value head |
| Quyết định | Mask ô đã có quân và lấy argmax policy | CNN-only giữ cùng cách quyết định. Hybrid thêm chiến thuật và search |
| Đánh giá trạng thái con | Không dùng | Value head, tactical proof và VCF |
| Trạng thái giữa hai lượt | Không lưu cây search | Hybrid dùng lại subtree hợp lệ |
| Cách gọi từ game | `choose_move(board)` | `choose_move(board)` cho AI và Hint |

## 6. Benchmark gốc trong notebook

Score được tính bằng `(thắng + 0,5 × hòa) / số ván`. Mỗi opening được ghép cặp và đổi bên. Đây là output đã lưu trong `Caro.ipynb`. Độ trễ tại đây được đo theo batch trên CUDA.

| Held-out Raw CNN, 60 ván mỗi đối thủ | Thắng–hòa–thua | Score | Score bên trắng |
| --- | ---: | ---: | ---: |
| Greedy | 56–0–4 | 93,3% | 93,3% |
| D2 | 49–0–11 | 81,7% | 70,0% |
| D3 | 51–0–9 | 85,0% | 80,0% |
| D4 | 41–0–19 | 68,3% | 53,3% |

| Ablation trên cùng opening và checkpoint, 32 ván mỗi cặp | Greedy | D2 | D3 | D4 | ms/nước với D4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw CNN | 90,6% | 93,8% | 84,4% | 87,5% | 0,37 |
| Lookahead | 93,8% | 96,9% | 84,4% | 87,5% | 1,61 |
| Neural2 | 93,8% | 96,9% | 87,5% | 93,8% | 3,56 |
| Neural3 | 96,9% | 93,8% | 90,6% | 78,1% | 8,04 |
| Neural MCTS | 96,9% | 96,9% | 93,8% | 87,5% | 27,31 |
| Hybrid | 96,9% | 96,9% | 93,8% | 90,6% | 15,45 |
| Uniform MCTS | 18,8% | 34,4% | 18,8% | 15,6% | 12,12 |

| Đấu Rapfi, 24 ván mỗi engine, mức 100 ms | Thắng–hòa–thua | Score | Score bên trắng | ms/nước |
| --- | ---: | ---: | ---: | ---: |
| Raw CNN | 3–0–21 | 12,5% | 0% | 0,49 |
| Lookahead | 4–0–20 | 16,7% | 0% | 1,70 |
| Neural2 | 6–0–18 | 25,0% | 0% | 4,71 |
| Hybrid | 8–0–16 | 33,3% | 0% | 18,42 |

Thử nghiệm thăm dò D5 trên 8 ván mỗi engine cho score 50,0% với Raw CNN, 62,5% với Neural2 và 87,5% với Hybrid. Mẫu nhỏ hạn chế kết luận về thứ hạng hoặc sức mạnh tổng quát.

## 7. Kiểm thử và đo mới trên game

`smoke_test.py` bao quát chơi, lưu, nạp, rematch và các luồng offline/online. `modelPlayerTest.py` kiểm tra checkpoint thật, solver và luồng GUI HvsAI/Hint headless. Các ca worker giữ inference đang chạy có chủ đích để kiểm tra quân X được vẽ trước lúc gửi yêu cầu, hộp thoại vẫn mở được, thao tác lặp không tạo lượt trùng, AI và Hint chạy nối tiếp, và kết quả cũ bị bỏ sau khi thay đổi bàn, rematch hoặc rời rồi mở lại ván.

Bộ phụ thuộc được cài từ `requirements.txt` trong môi trường riêng trên Windows x64 với Python 3.14.10. Các phiên bản đã kiểm thử gồm pygame-ce 2.5.8, PyTorch 2.16.0+cpu, NumPy 2.5.5 và Numba 0.68.1. Smoke test và cả 11 ca trong bộ test model đều đạt trên môi trường này.

Đối chiếu lại trên Python 3.14.10 sau khi chuyển sang worker, dùng 50 thế, cùng checkpoint và các hàm inference trích từ cell 0 của notebook. Tensor đầu vào, logit, value và nước được chọn trùng trên cả 50 thế. Các trường metadata search khớp trong dung sai số thực `1e-7`, gồm số mô phỏng và số visit dùng lại. Có 28 thế dùng lại visit. Các nước được trả qua mốc tối đa MCTS ở 30 thế, đồng thuận policy/value ở 12 thế, dừng sớm ở 2 thế, tactical ở 4 thế và VCF ở 2 thế. Đối chiếu này kiểm tra tương đương trên tập mẫu.

Latency được đo quanh `choose_move()` sau warm-up trên Windows, Python 3.13.17, PyTorch 2.7.0+cpu một thread, NumPy 2.5.5 và Numba 0.68.1. Tập gồm 24 thế được tạo với seed 91 và 4, 8 hoặc 12 nước mở đầu. Mỗi chế độ đo ba lượt qua tập này, tổng 72 lần gọi. Phép đo loại thời gian khởi động, JIT lượt đầu, vẽ GUI và các lần dùng lại cây giữa hai thế khác nhau.

| Chế độ | Số lần gọi | Trung vị (ms) | P95 (ms) |
| --- | ---: | ---: | ---: |
| CNN-only | 72 | 9,45 | 16,05 |
| Hybrid | 72 | 424,21 | 772,73 |

Hai mode chọn khác nhau ở 3/24 thế. Trong 72 lần Hybrid, 45 lần chạy tới mốc tối đa, 9 lần dừng sớm, 9 lần qua đồng thuận policy/value và 9 lần qua tactical. Tập này dùng để so hành vi và latency. Các score thi đấu ở mục 6 lấy từ notebook.

## 8. Tệp triển khai và cách chạy

| Tệp | Vai trò |
| --- | --- |
| [src/modelPlayer.py](src/modelPlayer.py) | `GomokuNet`, solver, VCF, `lookahead()`, `progressive_mcts()`, đồng bộ cây và `choose_move()` |
| [src/settings.py](src/settings.py) | Ngân sách VCF, chiều rộng ứng viên và các ngưỡng Hybrid |
| [src/main.py](src/main.py) | Nạp model CPU và chọn mode từ CLI |
| [src/app.py](src/app.py) · [src/gameScreen.py](src/gameScreen.py) | Vẽ frame, gửi bản chụp sang worker và áp dụng kết quả trên luồng chính |
| [src/modelPlayerTest.py](src/modelPlayerTest.py) | Kiểm thử, đối chiếu notebook và đo latency |
| [requirements.txt](requirements.txt) | Khai báo pygame-ce, PyTorch, NumPy và Numba |

```powershell
python -m pip install -r requirements.txt
python src/main.py
python src/main.py --ai cnn
python src/smoke_test.py
python src/modelPlayerTest.py
python src/modelPlayerTest.py --notebook "C:\duong-dan\Caro.ipynb" --benchmark
```

Trong game chọn **Single Mode → HvsAI → New Game**. Cả nước của AI và nút Hint dùng đối tượng `ModelPlayer` của tiến trình. Chế độ Hybrid cũng có thể chọn tường minh với `--ai hybrid`.

Hướng dẫn tạo môi trường Python 3.14 trên Windows nằm trong [README.md](README.md).

## 9. Lợi thế, giới hạn và hướng cải tiến

Hybrid có thể chọn ngay nước thắng, chặn bắt buộc hoặc nước mở đầu chuỗi thắng đã chứng minh. Value head và PUCT hỗ trợ các trạng thái cần đánh giá nhiều ứng viên. Tái sử dụng cây giữ lại công việc đã làm khi nước thực tế có trong cây.

VCF giới hạn độ sâu và số node, trong khi search có tối đa 48 mô phỏng mới. Một chuỗi thắng dài có thể vượt ngân sách. Số liệu gốc cũng cho thấy hạn chế rõ rệt khi đối đầu Rapfi, đặc biệt ở bên trắng. Thời gian chờ nước AI phụ thuộc CPU và thời gian JIT, trong khi giao diện tiếp tục vẽ và nhận sự kiện. Một số hàm chiến thuật dùng cache Numba, còn chuỗi VCF đệ quy biên dịch lại ở mỗi tiến trình để tránh lỗi native khi nạp cache. Khi rời ván, tác vụ đã chạy sẽ giải phóng worker sau khi suy luận xong, và kết quả của nó bị bỏ.

## 10. Khác biệt so với môi trường notebook

- Game chạy một bàn trên CPU. Lookahead vẫn batch nhiều trạng thái con, còn MCTS chỉ có một lá cần suy luận mỗi vòng mô phỏng của ván hiện tại. Notebook gộp các lá của nhiều ván song song khi benchmark.
- Notebook sử dụng lớp `Game` nội bộ và dời cây khi gọi `step()`. Game pygame dùng `Board` sẵn có và phát lại phần mới của lịch sử để dời cây. Trạng thái search dùng quy ước `+1/-1/0` của notebook.
- Game cung cấp hai mode CNN-only và Hybrid. Những mode benchmark độc lập như Neural2, Neural3 và Adaptive MCTS thuộc notebook. Logic tìm kiếm dùng bởi Hybrid được tích hợp trong game.
- CNN-only lấy argmax trên logits hợp lệ. Hybrid dùng softmax đã mask giống notebook để có prior và điểm lookahead. Hai cách dùng cùng policy head và checkpoint.

Nguồn đối chiếu là cell 0 của `Caro.ipynb` và `Caro_V9.1_Model_Pipeline.md`. Mạng ở dòng 309–332 của cell, chiến thuật ở dòng 103–213 và 252–272, VCF và Hybrid ở dòng 885–1034. Các số benchmark gốc lấy từ output của cell này.
