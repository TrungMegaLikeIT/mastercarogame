# Multiplayer cho Caro — giải pháp, cách kết nối 2 máy, các trường hợp cơ bản

> Trạng thái: multiplayer **đã được cài đặt** trong repo (P2P UDP), không phải đề xuất.
> Tài liệu này giải thích nó hoạt động thế nào, cách hai máy tìm thấy nhau, và những gì có thể xảy ra.

---

## 0. TL;DR

| Câu hỏi | Trả lời ngắn |
|---|---|
| Kiểu multiplayer? | **P2P ngang hàng, không server**. 1 máy làm host, 1 máy join. |
| Giao thức? | **UDP + JSON datagram**, tự cài reliability nhẹ (seq/ACK/resend). |
| Cổng? | Mặc định **UDP 5555** (`settings.UDP_DEFAULT_PORT`), ai cũng đổi được. |
| Chia quân? | Host = **X**, guest = **O**; rematch thì **đổi quân**. |
| Bao nhiêu người? | **2**. Người thứ 3 nhận `BUSY` → "Room is full". |
| Có lưu ván online không? | **Không**. Save/autosave bị tắt ở chế độ ONLINE. |
| Chạy ở đâu? | LAN (cùng wifi) chạy ngay; internet cần port-forward hoặc VPN. |

Lý do chọn hướng này: repo chỉ có `pygame-ce`, không có backend, không có CI. Một relay server sẽ
kéo theo hạ tầng, deploy, chi phí — trái với KISS mà `note.md` yêu cầu. P2P UDP cho phép hai máy
trong cùng mạng chơi được với **0 dòng hạ tầng**, và vẫn nâng cấp lên relay sau nếu cần.

---

## 1. Multiplayer nằm ở đâu trong code

Không có package mới, không có tầng kế thừa mới. Tất cả là **composition**:

```
src/
  udpPeer.py       # UdpPeer — transport duy nhất: socket, handshake, seq/ACK, keepalive
  onlineScreen.py  # OnlineScreen(Screen) — lobby: Host Room / Join Room / Back
  states.py        # ScreenState.{SINGLE_MODE,MULTI_MODE,OFFLINE,ONLINE}, PlayMode.ONLINE
  flow.py          # GameFlow — điều phối: host_online/join_online/_handle_peer_event
  gameScreen.py    # GameScreen — local_player, peer_label, rematch, chặn đánh sai lượt
  settings.py      # toàn bộ tunable mạng (port, timeout, interval)
```

Luồng màn hình (`ScreenState`, enum chứ không phải boolean):

```
START ──► MULTI_MODE ──┬──► OFFLINE  (2 người 1 máy)
                       └──► ONLINE   ──► GAME
```

`App.__init__` dựng **một lần** cả 7 màn hình; `OnlineScreen.configure()` chỉ reset UI. Không có
màn hình nào bị tạo lại khi chuyển cảnh — đúng quy ước của dự án.

**Điểm mấu chốt về kiến trúc:** `Board` là nguồn sự thật duy nhất của nước đi.
`Board.place(row, col)` đã có sẵn kiểm tra hợp lệ (`is_over`, toạ độ, ô trống) và tự tính thắng/thua/hòa.
Multiplayer **không viết lại luật**, chỉ chuyển toạ độ qua mạng rồi gọi lại `place()`. Hai máy chạy
cùng một luật tất định ⇒ cùng một chuỗi nước đi cho ra cùng một bàn cờ.

---

## 2. Cách hai máy kết nối

### 2.1 Vai trò

| | Host | Guest |
|---|---|---|
| Bind socket | `0.0.0.0:<port>` (mặc định **5555**, nhập `0` = port ngẫu nhiên) | `0.0.0.0:0` (port ngẫu nhiên) |
| Khởi đầu | `STATE_HOSTING`, chờ | `STATE_CONNECTING`, gửi `HELLO` |
| Quân | **X** (đi trước) | **O** |
| Địa chỉ peer | học được từ gói `HELLO` đầu tiên | biết trước (`ip:port` nhập tay) |

Host không cần biết IP của guest. Guest **phải** biết IP (và port) của host.

### 2.2 Bắt tay (handshake)

```mermaid
sequenceDiagram
    participant G as Guest
    participant H as Host
    Note over H: host() bind 0.0.0.0:5555 → HOSTING
    loop mỗi 400ms tới khi hết 8s
        G->>H: HELLO {name, proto:1}
    end
    H-->>G: WELCOME {name, host_piece:1, guest_piece:2}
    Note over G: CONNECTED, local_piece = O
    Note over H: CONNECTED, local_piece = X
    G->>H: MOVE {seq:1, row, col, player:2}
    H-->>G: ACK {seq:1}
    H->>G: PING {ts}
    G-->>H: PONG {ts}
    G->>H: BYE (x2) khi rời phòng
```

Cả hai bên nhận sự kiện `("connected", {"peer_name", "local_piece"})` → `GameFlow._start_online_game()`
→ `session.start_new(PlayMode.ONLINE)` + `game.start_online(local_piece, peer_name)` → vào `GAME`.

### 2.3 Trong cùng LAN (wifi nhà / phòng lab)

1. Máy A: **Multi Mode → Online → Host Room**. Màn hình hiện `Hosting at 192.168.1.7:5555`.
2. Máy B: **Multi Mode → Online**, gõ `192.168.1.7` (hoặc `192.168.1.7:5555`) → **Join Room**.
3. Xong. Không cần cấu hình gì thêm.

`local_ip()` lấy IP LAN bằng cách mở một UDP socket tới `8.8.8.8` rồi đọc `getsockname()` — không
gửi gói tin nào, chỉ để hệ điều hành chọn interface. Fallback: `gethostbyname(gethostname())`, cuối
cùng là `127.0.0.1`.

**Windows Firewall** sẽ hỏi quyền ở lần host đầu tiên — phải **Allow**, nếu chặn thì guest chỉ thấy
"Connection timed out".

### 2.4 Qua internet

P2P UDP không tự xuyên NAT. Ba cách, xếp theo độ đơn giản:

| Cách | Việc phải làm | Ghi chú |
|---|---|---|
| **VPN ảo** (Tailscale / ZeroTier / Radmin) | Cài, đăng nhập, dùng IP ảo của host | **Khuyến nghị**. Không đụng router, không cần port-forward. |
| **Port forward** | Router → forward UDP 5555 → IP LAN của host; guest dùng IP public | Cần IP public thật (nhiều ISP dùng CGNAT thì bó tay). |
| **Relay server** | Viết thêm transport TCP/UDP + server | Việc của phiên bản sau — xem §8. |

Không có STUN/hole-punching, không có UPnP: đó là cố ý, để tránh phụ thuộc dịch vụ ngoài.

### 2.5 Kiểm tra input trước khi mở socket

`parse_bind_port()` / `parse_endpoint()` chặn lỗi trước khi socket tồn tại:

- Port không phải số → `ValueError("Port must be a number")`
- Port ngoài `0..65535` → `"Port must be 0-65535"`
- Host: `""` → `"Enter host IP"`
- Host có nhiều dấu `:` (IPv6) → `"Invalid IP format"`
- `getaddrinfo` thất bại → `"Invalid IP or host"`

Mọi lỗi này được bắt trong `GameFlow.host_online/join_online` và hiện lên `OnlineScreen` qua
`set_error()` — không crash, không traceback ra console.

---

## 3. Giao thức

Một datagram = một JSON object UTF-8, tối đa `UDP_BUFFER_SIZE` (4 KB). Không có byte đóng gói,
không có version nhị phân — dễ debug bằng tcpdump/Wireshark, dễ log.

| Type | Chiều | Payload | Ý nghĩa |
|---|---|---|---|
| `HELLO` | guest → host | `name`, `proto:1` | xin vào phòng, lặp 400 ms |
| `WELCOME` | host → guest | `name`, `host_piece`, `guest_piece` | nhận, gán quân |
| `BUSY` | host → guest lạ | `reason` | phòng đã đủ 2 người |
| `MOVE` | 2 chiều | `seq`, `row`, `col`, `player` | nước đi, **có** seq |
| `ACK` | 2 chiều | `seq` | xác nhận đã nhận `MOVE` |
| `REMATCH_REQ` | 2 chiều | `seq`, `round` | xin đổi ván, **có** seq |
| `PING` / `PONG` | 2 chiều | `ts` | keepalive 2 s |
| `BYE` | 2 chiều | — | rời phòng, gửi 2 lần |

### Reliability nhẹ, tự viết

UDP không bảo đảm gì, nên `UdpPeer` tự lo 4 thứ tối thiểu:

1. **Chống mất gói**: `MOVE`/`REMATCH_REQ` được lưu vào `self.pending[seq]`, gửi lại mỗi
   `UDP_RESEND_INTERVAL_MS = 250` ms cho tới khi nhận `ACK` cùng seq.
2. **Chống trùng**: bên nhận so `seq <= in_seq` → bỏ qua (nhưng **vẫn ACK**, để bên gửi thôi resend).
3. **Chống chết im lặng**: `PING` mỗi `2000` ms; không nhận được gì trong
   `UDP_PEER_TIMEOUT_MS = 8000` ms → `("disconnected", "Connection lost")`.
4. **Chống lệch thứ tự**: `seq` tăng đơn điệu; gói tới muộn bị loại.

Không có cửa sổ trượt, không có retransmit toàn bộ, không có checksum riêng (UDP đã có). Với 1 nước
đi mỗi vài giây thì thế là đủ — **không cần TCP**, và TCP sẽ chặn main loop.

### Không có thread, không có queue

Đây là quyết định quan trọng nhất: **socket là non-blocking và được poll trong main loop**.

```python
# App.step() → flow.tick() → peer.poll()
def poll(self, now=None):
    while True:
        try:
            raw, addr = self.sock.recvfrom(...)
        except BlockingIOError:
            break
        ...
```

`flow.tick()` chạy mỗi frame (60 FPS) nên độ trễ phản hồi mạng ≤ ~16 ms, kể cả khi cửa sổ bị
drag. Không có `threading`, không có `queue`, không có race condition với pygame — mọi thứ ở
main thread, đúng yêu cầu "pygame phải chạy ở main thread".

---

## 4. Một ván online diễn ra thế nào

1. `HELLO`/`WELCOME` → cả hai vào `GAME`, host `local_player = X`, guest `local_player = O`.
2. Host bấm ô (7,7) → `Board.place()` đặt X **cục bộ ngay** (phản hồi tức thì, không chờ mạng)
   → `on_move` → `GameScreen.after_move()` → `flow.after_move()` → `peer.send_move(7, 7, 1)`.
3. Guest `poll()` nhận `MOVE` → gửi `ACK` → phát `("move", 7, 7, 1)` →
   `flow._handle_peer_event` kiểm tra `board.current_player == 1` → `place(7,7)` với cờ
   `_applying_remote = True` để **không gửi ngược lại** (chống echo).
4. Lặp lại. Ai đặt quân cuối thì `Board._update_status()` phát hiện thắng/hòa **cục bộ**; bên kia
   tính lại y hệt khi áp nước đi đó, nên hai bên kết luận giống nhau mà không cần gói "GAME_OVER".
5. Bàn hết nước (`is_over`) → hiện nút **Rematch**. Một bên bấm → gửi `REMATCH_REQ`; bên kia bấm →
   cả hai `_maybe_start_rematch()`: `round_id += 1`, **đổi quân**, reset bàn.
6. Một bên bấm Home → dialog "Do you want to quit?" → Yes → `peer.close(notify=True)` gửi `BYE` ×2
   → bên kia nhận `("disconnected", "Opponent left the game")`.

---

## 5. Các trường hợp cơ bản và cách xử lý

### 5.1 Kết nối

| Tình huống | Chuyện gì xảy ra | Người dùng thấy |
|---|---|---|
| Nhập IP rác `999.1.1.1` | `getaddrinfo` fail | `Invalid IP or host` ngay, không mở socket |
| Nhập IP đúng nhưng host chưa host | `HELLO` lặp 400 ms, hết 8 s | `Connection timed out` |
| Host ở subnet khác / firewall chặn | như trên (UDP im lặng) | `Connection timed out` |
| Port host đã bị process khác giữ | `bind` raise `OSError` | thông báo lỗi hệ thống, ở lại lobby |
| Người thứ 3 join | host trả `BUSY` | `Room is full`, guest về `idle` |
| Guest bấm Cancel Join | `close(notify=True)`, socket đóng | về `idle` |
| Mất gói `HELLO` đầu | tự khỏi — gửi lại mỗi 400 ms | chỉ chậm vài trăm ms |
| Mất gói `WELCOME` | host thấy guest `HELLO` lần nữa và `out_seq == in_seq == 0` → gửi lại `WELCOME` | tự hồi phục |

### 5.2 Trong ván

| Tình huống | Xử lý |
|---|---|
| **Đánh sai lượt** | Hai lớp chặn: `GameScreen.update()` đặt `board.interactive = False` khi không phải lượt mình, và `flow._handle_peer_event` bỏ `MOVE` nếu `board.current_player != player`. Ô của đối thủ không nhận click. |
| **Click vào ô đã có quân** | `Board.place()` trả `False`, không gửi gì. |
| **Click ngoài bàn** | `cell_at()` trả `None`. |
| **Mất gói `MOVE`** | resend 250 ms, tối đa tới khi có `ACK` hoặc timeout 8 s. |
| **Gói `MOVE` đến 2 lần** | `seq <= in_seq` → bỏ, vẫn ACK. Bàn cờ không bị đặt 2 lần. |
| **Gói đến sai thứ tự** | seq thấp hơn bị loại; seq cao hơn được nhận. |
| **Rớt mạng / tắt wifi** | 8 s không nhận gì → `Connection lost` → dialog, `board.interactive = False`, nhãn "Disconnected". |
| **Đối thủ bấm Home/Yes** | nhận `BYE` → dialog "Opponent left the game", bàn bị khoá, **không** hiện Rematch. |
| **Đối thủ tắt app đột ngột (kill)** | như rớt mạng: timeout 8 s. |
| **Host thoát trước** | guest nhận `BYE` hoặc timeout → cùng một kết cục. |
| **Cả hai cùng bấm Rematch** | `_maybe_start_rematch()` chỉ chạy khi `rematch_local and rematch_remote`, đổi quân đúng 1 lần, `round_id += 1`. |
| **Rematch khi đang chơi dở** | nút Rematch chỉ được add vào sprite group khi `board.is_over`; ngoài ra `request_rematch()` trả sớm nếu chưa `CONNECTED`. |
| **Đối thủ bấm Rematch trước** | `set_peer_rematch()` đổi nhãn thành "`<tên>` wants rematch!" — chỉ là thông báo, không tự reset. |
| **Bàn đầy → hòa** | bên đặt nước cuối tính `STATUS_DRAW`; bên kia tính lại y hệt. Không có gói riêng. |
| **Thắng 5 quân** | như trên, `status` được tính lại cục bộ ở cả hai. |

### 5.3 Save / thoát / vòng đời

| Tình huống | Hành vi |
|---|---|
| **Ctrl+S khi online** | `flow.save()` return sớm (`session.mode == ONLINE`). Nút Save/Save As **bị remove khỏi sprite group**. |
| **Autosave 45 s** | `session.tick()` return sớm ở chế độ ONLINE. Không tạo `session.tmp`. |
| **`dirty()` khi online** | luôn `False` → leave guard không hỏi lưu. |
| **Home / Esc / QUIT khi online** | vẫn hỏi "Do you want to quit?" → Yes → không hỏi save → gửi `BYE` → về `START`. |
| **Back từ lobby** | `flow.leave_online()` → `peer.close(notify=True)` → về `MULTI_MODE`. |
| **Continue** | danh sách lọc theo `PlayMode`; ván online không bao giờ được ghi nên không xuất hiện. |
| **Mở ván offline cũ** | `PlayMode.from_save()` đọc `mode`; file thiếu `mode` (định dạng cũ) → mặc định `OFFLINE`. |

---

## 6. Điểm yếu đã biết (và cách vá)

Đây là phần `note.md` nói "chưa đạt chuẩn production". Nói thẳng:

1. **Không có server authority.** Mỗi máy tự đặt nước của mình rồi gửi. Client sửa code có thể gửi
   `MOVE` sai lượt, sai toạ độ, hoặc gửi liên tục. Hiện chỉ chặn được ở mức "sai lượt" chứ không
   chặn được "gửi 5 nước một lúc".
   → *Vá:* host thành trọng tài — guest gửi `MOVE_REQ`, host `place()` rồi broadcast `MOVE` đã xác nhận
   kèm `seq` của host. Guest chỉ áp dụng nước host gửi.

2. **Không có hash/desync check.** Hai bàn cờ lệch nhau thì không ai biết. Bù lại, luật tất định nên
   lệch chỉ xảy ra khi gói bị mất theo cách đặc biệt.
   → *Vá:* mỗi 10 nước gửi `{count: len(moves), hash: crc32(moves_json)}`; lệch → xin `SYNC`
   toàn bộ `board.to_state()` (đã có sẵn `to_state()`/`load_state()`).

3. **Không reconnect.** Rớt mạng = hết ván. `BYE`/timeout là chung thân.
   → *Vá:* giữ `round_id` + `moves` đã ACK; cho phép `HELLO` với `round_id` cũ để xin `SYNC` lại.
   Hiện `_on_hello` khi đang `CONNECTED` sẽ trả `BUSY` — cần nới cho trường hợp trùng `peer_addr`.

4. **Không mã hoá, không xác thực.** Ai biết IP:port đều join được; nội dung JSON đọc được.
   → *Vá:* thêm `token` trong `WELCOME`/`HELLO`; hoặc chuyển sang TLS nếu qua internet.

5. **UDP qua NAT đối xứng / CGNAT không đi được.** Đã nêu ở §2.4.
   → *Vá:* relay server hoặc TURN.

6. **Chưa lưu ván online.** Cố ý: file save là khái niệm của chế độ offline, và lưu nửa ván online
   rồi mở lại một mình là vô nghĩa.

7. **`close(notify=True)` chỉ gửi `BYE` khi đang `CONNECTED`.** Nếu đang `CONNECTING` mà huỷ thì peer
   bên kia chỉ biết qua timeout. Chấp nhận được (8 s), nhưng có thể gửi `BYE` cả ở `CONNECTING`.

---

## 7. Cách chạy và kiểm thử

Chạy 2 instance (2 cửa sổ) trên cùng máy để thử nhanh:

```
python src/main.py      # cửa sổ 1 → Multi Mode → Online → Host Room (port 0 cho tiện)
python src/main.py      # cửa sổ 2 → Multi Mode → Online → 127.0.0.1 + port ở cửa sổ 1 → Join Room
```

`python src/smoke_test.py` đã bao gồm **một ván online đầy đủ trên localhost**, headless:

- host bind port `0`, guest join `127.0.0.1:<port>`
- peer thứ 3 nhận `BUSY`
- guest bấm ô khi tới lượt X → `board.moves == []` (bị chặn)
- host thắng 5 quân → cả hai `STATUS_X_WINS`, nhãn "You win!" / "You lose!"
- rematch → đổi quân, bàn rỗng
- guest Home → Yes → host nhận "Opponent left the game"

Muốn thêm test: `parse_endpoint` với IPv6, port âm, port > 65535; `UdpPeer` với `now` giả để test
timeout/resend mà không phải `sleep`.

---

## 8. Nếu sau này cần internet không cần VPN

Chỗ cần thay **chỉ là `UdpPeer`**. `GameFlow` chỉ biết 3 thứ: `poll() -> events`, `send_move()`,
`close()`. Nên có thể thay bằng:

- `TcpPeer` — socket TCP, đóng gói bằng `\n`-delimited JSON. Bỏ được toàn bộ seq/ACK/resend
  (TCP lo rồi), nhưng phải giữ non-blocking để không chặn main loop.
- `RelayPeer` — nối tới server, server forward giữa 2 phòng. Xuyên NAT 100%, và tiện làm trọng tài
  (§6.1) → giải quyết luôn vấn đề gian lận.

Cả hai đều giữ nguyên `ScreenState.ONLINE`, `OnlineScreen`, `play_mode`, leave guard. Đó là lợi ích
của việc tách transport ra khỏi gameplay ngay từ đầu.

---

## 9. Bảng file liên quan

| File | Vai trò trong multiplayer |
|---|---|
| `src/udpPeer.py` | Toàn bộ transport: socket, handshake, seq/ACK, resend, PING/PONG, BYE, rematch. Không kế thừa lớp nào. |
| `src/onlineScreen.py` | Lobby: ô IP, ô port, Host/Join/Cancel, hiển thị IP LAN. |
| `src/flow.py` | `host_online`, `join_online`, `cancel_online`, `leave_online`, `request_rematch`, `_handle_peer_event`, `_start_online_game`; `tick()` gọi `peer.poll()`. |
| `src/gameScreen.py` | `local_player`, `peer_label`, `start_online`, `_is_opponent_turn`, `_sync_mode_widgets`, `set_peer_disconnected`. |
| `src/states.py` | `ScreenState.{SINGLE_MODE,MULTI_MODE,OFFLINE,ONLINE}`, `PlayMode.ONLINE`, `PlayMode.from_save`. |
| `src/session.py` | Chặn `.tmp`/save/autosave khi `PlayMode.ONLINE`. |
| `src/app.py` | `MENU_PARENT` (Back đi đâu), `navigate(ONLINE)` → `configure()`. |
| `src/settings.py` | `UDP_DEFAULT_PORT`, `UDP_CONNECT_TIMEOUT_MS`, `UDP_RESEND_INTERVAL_MS`, `UDP_PING_INTERVAL_MS`, `UDP_PEER_TIMEOUT_MS`, `UDP_HELLO_INTERVAL_MS`, `UDP_BUFFER_SIZE`. |
| `src/smoke_test.py` | Ván online 2 peer trên localhost + BUSY + chặn sai lượt + rematch + disconnect. |

---

# Phụ lục A — Hai máy ở `192.168.x.y` không kết nối được

> Phần này chỉ bổ sung, không sửa nội dung §0–§9 ở trên.

## A.1 Kết luận trước

`192.168.x.y` là **địa chỉ riêng (RFC 1918)**. Nó chỉ có nghĩa **bên trong một mạng LAN cụ thể**. Code
hiện tại đang gửi UDP thẳng tới địa chỉ đó — nên:

- Nếu hai máy **cùng một LAN** và router cho phép hai client nói chuyện với nhau → chạy được.
- Nếu hai máy **khác LAN** (khác nhà, khác router, hoặc một máy là VM sau NAT ảo) → **không bao giờ**
  chạy được, vì không có đường định tuyến nào tới `192.168.x.y` của máy kia. Gói tin bị router bỏ.

Nói cách khác: **lỗi này gần như chắc chắn là lỗi mạng, không phải lỗi game.** Cần chứng minh điều đó
trước khi sửa code (xem A.3).

## A.2 Sáu nguyên nhân thật sự, xếp theo tần suất

| # | Nguyên nhân | Dấu hiệu nhận biết |
|---|---|---|
| 1 | **Khác mạng / khác router** — `192.168.1.x` vs `192.168.0.x`, hoặc hai máy ở hai nhà | `ping` fail, `tracert` ra gateway rồi tới internet |
| 2 | **Router bật AP Isolation / Client Isolation** (rất phổ biến ở wifi khách, wifi chung cư, một số router mặc định bật) | Cùng `192.168.1.x`, `ping` fail 100 %, mỗi máy ping được gateway |
| 3 | **"Router ảo" = NAT của máy ảo** (VirtualBox/VMware NAT) | Máy ảo có IP `10.0.2.15` hoặc `192.168.x.x` của `vmnet8`; máy ngoài không vào được |
| 4 | **Windows Firewall chặn inbound UDP** | Máy host hiện `Hosting at ...` nhưng không có ai vào; lần host đầu bấm **Cancel** ở hộp thoại firewall |
| 5 | **Máy có nhiều card mạng** (wifi + LAN + VPN + Hyper-V) → `local_ip()` in ra IP của card *không* dùng được | IP hiện trên màn hình không khớp với IP thật trong `ipconfig` của card đang dùng |
| 6 | **Hai bên gõ khác port** (host để port `0` = port ngẫu nhiên, guest gõ port mặc định 5555) | Host hiện `Hosting at 1.2.3.4:51234`, guest lại join `:5555` |

Nguyên nhân 1–3 là **không thể sửa bằng code**. 4–6 thì sửa được, và nên sửa.

## A.3 Chẩn đoán 5 bước — làm đúng thứ tự

### Bước 1 — Hai máy có cùng subnet không?

Chạy `ipconfig` trên **cả hai** máy, so `IPv4 Address` và `Subnet Mask`:

```
IPv4 Address. . . . . . . . . . . : 192.168.1.7
Subnet Mask . . . . . . . . . . . : 255.255.255.0
Default Gateway . . . . . . . . . : 192.168.1.1
```

- Cùng `192.168.1.` + mask `/24` → cùng LAN, đi tiếp bước 2.
- Khác `192.168.x` → **dừng**, đây là nguyên nhân. Nhảy tới A.4 giải pháp 1.
- Nếu `Default Gateway` khác nhau → khác router → cũng dừng.

### Bước 2 — Có tới được nhau ở tầng 3 không?

Trên máy B:

```
ping 192.168.1.7
```

| Kết quả | Nghĩa |
|---|---|
| Có reply | Đường đi OK → vấn đề ở firewall UDP hoặc port (bước 4, 5) |
| `Destination host unreachable` | Khác mạng, không có route |
| `Request timed out` ×4 | Cùng mạng nhưng bị chặn: **AP isolation** hoặc firewall (ICMP) |
| `General failure` | Card mạng / driver, hiếm |

### Bước 3 — Có thấy nhau ở tầng 2 không?

```
arp -a
```

Nếu thấy MAC của máy kia trong bảng ARP → hai máy **cùng một miền quảng bá**, tức là AP isolation
đang tắt. Nếu không thấy → gần như chắc chắn cùng mạng nhưng bị cô lập, hoặc khác mạng.

### Bước 4 — Test UDP thuần, không dính tới game

Đây là bước quyết định. Nếu test này fail thì **sửa code bao nhiêu cũng vô ích**.

Máy A (host), chạy trước:

```python
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("0.0.0.0", 5555))
print("listening on", s.getsockname())
while True:
    data, addr = s.recvfrom(2048)
    print("got", data, "from", addr)
    s.sendto(b"pong", addr)
```

Máy B (guest):

```python
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3)
s.sendto(b"ping", ("192.168.1.7", 5555))
try:
    print("reply:", s.recvfrom(2048))
except socket.timeout:
    print("KHONG CO TRA LOI -> loi mang, khong phai loi game")
```

| Kết quả | Kết luận |
|---|---|
| `reply: (b'pong', ...)` | UDP thông → lỗi nằm trong game (port gõ sai, firewall chỉ chặn `python.exe`, v.v.) |
| `timeout` | Lỗi mạng: AP isolation / khác mạng / firewall / NAT |
| `ConnectionResetError` trên Windows | Máy tới được nhưng **không có ai listen ở port đó** → gõ sai port, hoặc host chưa bấm Host |

### Bước 5 — Mở firewall (chạy PowerShell **as Administrator** trên máy host)

```
netsh advfirewall firewall add rule name="Caro UDP 5555" dir=in action=allow protocol=UDP localport=5555
```

Và kiểm tra profile mạng đang là **Private**, không phải **Public** (Public chặn inbound mạnh hơn):

```
Get-NetConnectionProfile
```

Nếu đang `Public`, đổi: `Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Private`.

## A.4 Giải pháp, xếp theo độ chắc chắn

### 1. VPN overlay — giải pháp số 1 cho case `192.168.x.y` ⭐

Tailscale / ZeroTier / Netbird / Radmin VPN. Cả hai máy cài, đăng nhập cùng một "network", mỗi máy
nhận một IP ảo `100.x.y.z`. Sau đó **dùng IP ảo đó** thay cho `192.168.x.y`.

Vì sao đây là câu trả lời đúng:

- Xuyên NAT, xuyên CGNAT, **không cần port-forward**, không cần IP public.
- Không bị AP isolation ảnh hưởng — traffic đi qua internet chứ không qua wifi LAN.
- Hai máy ở hai nhà, hai tỉnh, hai quốc gia đều chơi được.
- Miễn phí cho 2 người, cài 2 phút, không đụng vào router.
- **Không cần sửa một dòng code nào.**

Quy trình: host bấm **Host Room** → đọc IP `100.x.y.z` trong app VPN → guest gõ IP đó → Join.

### 2. Tắt AP / Client Isolation trên router

Nếu hai máy cùng wifi: vào router (`192.168.1.1`) → Wireless → tìm **AP Isolation**, **Client
Isolation**, **Wireless Isolation**, **BSS Isolation**, **Guest Network** → tắt. Một số router gọi là
"Enable Multi-AP Isolation" hoặc "WiFi Agile".

Nếu đang dùng **wifi khách (guest network)** → chuyển sang wifi chính.

Cảnh báo: mạng chung cư / quán cafe / trường học thường **không cho** bạn tắt → dùng cách 1.

### 3. Port-forward (chỉ khi host có IP public thật)

Kiểm tra CGNAT trước: so IP ở `whatismyip.com` với IP WAN trong trang quản trị router.

- **Khác nhau** → bạn đang sau CGNAT → port-forward **vô nghĩa**. Dùng cách 1.
- **Giống nhau** → router → Port Forwarding → `UDP 5555 → 192.168.1.7:5555`, rồi guest join bằng
  IP public của host.

### 4. Máy ảo: đổi NAT → Bridged

| Chế độ mạng VM | IP nhận được | Hai máy nối được? |
|---|---|---|
| **NAT** (mặc định) | `10.0.2.15` (VirtualBox) / `192.168.x` của `vmnet8` (VMware) | ❌ NAT một chiều, ngoài không vào |
| **Bridged** | IP thật của LAN (`192.168.1.x`) | ✅ Coi như một máy thật trong LAN |
| **Host-Only** | `192.168.56.x` (VirtualBox) / `vmnet1` (VMware) | ✅ Chỉ khi **cả hai** VM cùng host-only network |

Cách sửa: VirtualBox → Settings → Network → **Bridged Adapter**. VMware → **Bridged**.
Hoặc nếu cả hai là VM trên cùng một máy: đặt cả hai vào cùng **Host-Only** network.

Nếu một máy là VM NAT mà không đổi được chế độ: tạo port-forward trong phần NAT settings của
VirtualBox (`Settings → Network → Advanced → Port Forwarding`), chuyển UDP host port → guest port 5555.

### 5. Hai người dùng chung một máy (để test)

```
python src/main.py      # Multi Mode → Online → Host Room, port để "0"
python src/main.py      # Multi Mode → Online → 127.0.0.1 + port vừa hiện → Join Room
```

Đây cũng là cách kiểm tra game có lỗi hay không: nếu `127.0.0.1` chạy được mà LAN không chạy được →
**100 % là lỗi mạng**, không phải lỗi logic multiplayer.

### 6. Bảng chọn nhanh

| Hoàn cảnh | Cách dùng |
|---|---|
| Cùng nhà, cùng wifi | Cách 2 (tắt isolation) hoặc cách 1 |
| Cùng nhà, một máy cắm dây một máy wifi cùng router | Cách 2, hoặc IP đúng của card LAN |
| Hai nhà khác nhau | **Cách 1** |
| Một máy là VM | Cách 4, hoặc cách 1 |
| Wifi công cộng / ký túc xá | **Cách 1** |
| Máy host có IP public thật | Cách 3 |

## A.5 Năm điểm trong code nên sửa để lần sau tự biết lỗi

Đây là các chỗ khiến triệu chứng trở nên khó đoán — sửa sẽ tiết kiệm rất nhiều thời gian debug.

### A.5.1 `local_ip()` chỉ trả **một** IP, và có thể là IP sai

`udpPeer.local_ip()` mở socket tới `8.8.8.8` rồi đọc `getsockname()` — tức là **IP của card theo
default route**. Trên máy có wifi + LAN + VPN + Hyper-V, IP đó có thể không phải card mà peer tới được.

Sửa: liệt kê **tất cả** IPv4 và hiện chúng trong `OnlineScreen` để người dùng chọn:

```python
import socket

def all_local_ips():
    """IPv4 của mọi card mạng, kèm tên card (không cần thư viện ngoài)."""
    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in found and not ip.startswith("127."):
                found.append(ip)
    except socket.gaierror:
        pass
    return found or ["127.0.0.1"]
```

Rồi `Hosting at {ip1} / {ip2} / ...` thay vì một IP duy nhất.

### A.5.2 `ConnectionResetError` đang bị bỏ qua → mất thông tin quý

Trong `UdpPeer.poll()`:

```python
except ConnectionResetError:
    # Windows raises WSAECONNRESET (10054) on ICMP port unreachable.
    continue
```

Trên Windows, `WSAECONNRESET` nghĩa là **máy kia trả về ICMP "port unreachable"** — tức là *đã tới
được máy đó*, chỉ là không có process nào listen ở port ấy. Đây chính là thông tin cần để báo
"gõ sai port" thay vì "timeout". Nên đếm nó:

```python
except ConnectionResetError:
    self.icmp_unreachable += 1
    continue
```

Rồi trong `_step_timers`, khi timeout: nếu `icmp_unreachable > 0` thì
`events.append(("error", "Host reachable but no one is listening - check the port"))`, ngược lại
`"Connection timed out - check firewall, AP isolation or VPN"`. Hai thông báo khác nhau dẫn tới hai
hướng sửa khác nhau.

### A.5.3 Thông báo lỗi quá chung

Hiện chỉ có `"Connection timed out"`. Nên đổi thành câu nói rõ **ba nghi phạm** để người dùng tự xử:

```
"Connection timed out - firewall? AP isolation? different network?"
```

Hoặc chia nhỏ theo số gói đã gửi:

- 0 gói gửi được → lỗi socket/bind
- gửi được, 0 phản hồi, có ICMP → sai port
- gửi được, 0 phản hồi, không ICMP → firewall / khác mạng / AP isolation

### A.5.4 Không có tự tìm host trong LAN (broadcast discovery)

Hiện phải gõ tay IP. Thêm broadcast sẽ bỏ được bước dễ sai nhất (gõ sai IP):

```python
# guest: gửi HELLO tới toàn bộ miền quảng bá
sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
sock.sendto(payload, ("255.255.255.255", settings.UDP_DEFAULT_PORT))
# host đã bind 0.0.0.0 nên nhận được; _on_hello chỉ cần chấp nhận mọi addr khi HOSTING (đã đúng)
```

Host đáp lại `WELCOME` tới `addr` vừa nhận → guest tự biết IP host. **Chỉ hoạt động trong cùng miền
quảng bá** (cùng LAN, không qua router, không qua VPN subnet khác) — tức là tiện, không phải giải pháp
cho A.2 mục 1–3.

Lưu ý: `_on_welcome` đang so `addr == self.peer_addr` khắt khe. Nếu dùng broadcast, phải nới thành
chấp nhận `addr` bất kỳ khi đang `CONNECTING` và gán lại `self.peer_addr = addr`. Nếu không,
`WELCOME` sẽ bị drop im lặng → vẫn "Connection timed out".

### A.5.5 Chỉ hỗ trợ IPv4

`socket.AF_INET` ở mọi chỗ → mạng IPv6-only (một số mạng di động, một số mạng doanh nghiệp) không
dùng được. Ghi nhận là hạn chế đã biết; VPN overlay (A.4.1) che được vì nó cấp IPv4.

## A.6 Checklist 60 giây

1. `ipconfig` cả hai máy → cùng `192.168.x.` chưa?
2. `ping` chéo → có reply?
3. `arp -a` → thấy MAC của nhau?
4. Test UDP thuần (A.3 bước 4) → có `pong`?
5. Firewall rule UDP 5555 đã thêm chưa? Profile đang `Private`?
6. Host đang bind port nào, guest gõ đúng port đó chưa?
7. Nếu 1–4 fail mà không sửa được router → **cài Tailscale**, dùng IP `100.x.y.z`.

Bước 4 là ranh giới: qua được bước 4 thì lỗi ở game, không qua được thì lỗi ở mạng.
