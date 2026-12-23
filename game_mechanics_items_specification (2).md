# Game Mechanics & Items Specification

implement thêm 1 chế độ là story mode, về rule thì lấy normal rule. có nút bấm lên và hiện ra hướng dẫn sơ lược về story mode.
story mode thiết kế giống như các màn chơi ( màn 1,2,3.... ), mỗi màn tăng tiến độ khó, tạm thời hãy chỉ làm 3 màn là normal enemy, boss, final boss
về các ITEM thì hiện tại AI chưa thể kết hợp việc sử dụng item nên chưa cần tích hợp AI, tạm chỉ làm 1 vỏ giao diện
lên kế hoạch training AI
## 1. Chỉ số HP & Sát thương (Stats)

Mỗi bên đều có một lượng HP nhất định. Khi HP của bên nào về `0`, bên đó sẽ thua.

| Đối tượng | HP | Sát thương cơ bản (Base DMG) | Ghi chú |
| :--- | :--- | :--- | :--- |
| **Player** | $50 - 100$ | $1 - 10$ | Phụ thuộc vào level |
| **Normal Enemy** | $50 - 100$ | $5 - 7$ | — |
| **Boss** | $100 - 200$ | $10 - 15$ | — |
| **Final Boss** | $250 \times 2$ | $25$ | 2 giai đoạn/thanh máu |

## 2. Cơ chế Gameplay cốt lõi

* **Hàng 5 (Line of 5):** Khi tạo được một hàng 5, gây sát thương bằng $1 \times \text{base dmg}$ (cộng thêm sát thương từ Combo hiện tại) lên đối thủ, sau đó **xóa hàng 5 đó** khỏi bàn cờ.
* **Combo:**
  * Khởi đầu trận đấu ở mức `0`.
  * Mỗi khi tạo được hàng 5, gây thêm sát thương đúng bằng chỉ số **Combo hiện tại**, sau đó tăng Combo lên $+1$.
  * Nếu kết thúc lượt mà không tạo được hàng 5, Combo bị **reset về `0`**.
* **Sử dụng & Nhận Item:**
  * Mỗi lượt chỉ được dùng tối đa **1 vật phẩm** (`1 item per turn`).
  * **Giới hạn ô chứa:** Mỗi người có tối đa **3 ô items** *(mỗi ô chứa độc lập, không tích stack)*.
  * **Khởi đầu game:** Khi bắt đầu game, mỗi người sẽ được phát **3 items ngẫu nhiên** (độc lập, không tích stack; *Story Mode tính riêng*).
  * **Nhận thêm trong trận:** Cứ mỗi **3 lượt**, sẽ được phát ngẫu nhiên **1 item** *(không dành cho Story Mode)*.  <!-- tính năng này hơi lạ, có thể tạm thời chưa thêm vào -->
  * **Tỉ lệ rơi (Drop Rate):**

    | Nhóm | Tỉ lệ |
    | :--- | :--- |
    | **Epic** | $0.2$ |
    | **Heal** | $0.4$ |
    | **Other** | $1.0$ |

* **Hết nước đi (Can't move):** Nếu không thể thực hiện nước đi hợp lệ, chịu sát thương bằng $2 \times \text{enemy base dmg}$ và **reset lại bàn cờ**.

## 3. Phân loại Vật phẩm (Item Categories)

Item là yếu tố chính tạo ra sự thay đổi trong gameplay, được chia thành 5 nhóm:

1. **Vật phẩm hồi máu (Healing Items):** Hồi một lượng HP nhất định.
2. **Vật phẩm tấn công trực tiếp (Direct Damage Items):** Gây sát thương trực tiếp theo điều kiện.
3. **Vật phẩm phòng thủ (Defensive Items):** Tạo hiệu ứng phòng thủ hoặc giảm sát thương theo điều kiện.
4. **Vật phẩm hỗ trợ (Support / Utility Items):** Gia tăng lợi thế cho bản thân (không ảnh hưởng đến bàn cờ), ví dụ: buff sát thương, buff combo, khóa lượt, xóa hiệu ứng...
5. **Vật phẩm thay đổi (Board Manipulation Items):** Thay đổi trực tiếp bàn cờ (xóa ô, thay đổi trạng thái ô,...).

## 4. Danh sách Vật phẩm chi tiết

| # | Tên vật phẩm | Nhóm | Độ hiếm / Giới hạn | Hiệu ứng |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Cookie** | Hồi máu | Thường | Hồi `5 HP`. |
| 2 | **Apple** | Hồi máu | Thường | Hồi `7 HP`. |
| 3 | **Ice cream** | Hồi máu | Thường | Hồi `10 HP`. |
| 4 | **Bad apple** | Tấn công trực tiếp | Thường | Gây `4 dmg` lên đối thủ (có **80%** tỉ lệ gây thêm `2 dmg`). |
| 5 | **Calculus test** | Tấn công trực tiếp | Thường | Gây `10 dmg` lên **CẢ HAI** bên (không thể kháng/chặn). |
| 6 | **Cheat sheet** | Phòng thủ / Hỗ trợ | **Epic** (Passive) | Chặn chết (Refuse to death), chỉ kích hoạt **1 lần** duy nhất. |
| 7 | **MU Jersey** | Tấn công trực tiếp | **Epic** | Gây `20 dmg` lên **ĐỐI THỦ HOẶC NGƯỜI DÙNG** (ngẫu nhiên/điều kiện). |
| 8 | **Shield** | Phòng thủ | Thường | Chặn đòn tấn công đầu tiên của đối thủ trong lượt kế tiếp. |
| 9 | **Holy water** | Phòng thủ | Thường | Giảm `2 dmg` nhận vào tính từ lúc dùng cho đến hết lượt kế tiếp của bản thân. |
| 10 | **Calculator** | Thay đổi bàn cờ | Thường | Xóa `1` ô ngẫu nhiên trên bàn cờ. |
| 11 | **Lock** | Hỗ trợ | Thường | Khóa nước đi kế tiếp của đối thủ (đối thủ **vẫn có thể** dùng item). |
| 12 | **Dark lock** | Hỗ trợ | **Exclusive** (Story mode only) | Khóa lượt kế tiếp của đối thủ (đối thủ **không thể** dùng item). |
| 13 | **Chocolate bar** | Hỗ trợ | **Epic** | Sau khi dùng, xóa mọi hiệu ứng vật phẩm đang hoạt động và chặn mọi hiệu ứng vật phẩm mới cho đến hết lượt kế tiếp của bản thân. |