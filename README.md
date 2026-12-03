### Đồ án Cờ caro

tuần 1 : 
- Yêu cầu đồ án hiện tại :
    - Game có thể chạy, có màn hình bắt đầu, trong màn hình bắt đầu có 2 nút là start và setting
    - Nút setting sẽ đi tới màn hình setting
    - trong màn hình setting sẽ có nút back quay lại màn hình bắt đầu, tạm thời chưa có setting nào cần tạo
    - khi bấm nút start thì sẽ vào game
    - màn hình game sẽ có bảng cờ caro và 2 nút, 1 nút quay về màn hình bắt đầu, 1 nút đến màn hình setting
    - Sử dụng pygame sprite để render texture, hiện tại chưa có texture thì tạo texture thủ công trong code, texture tạo thủ công chỉ đơn sắc ( mỗi pixel sẽ có chung 4 thuộc tính (r, g, b, a)) 
    
- Thiết kế kiến trúc mã nguồn : 
    - Sử dụng thư viện đồ họa pygame ( đã cài trên máy, dạng pygame-ce ) 
    - Sử dụng lập trình hướng đối tượng
    - tuân thủ nguyên tắc SOLID và các nguyên tắc trong OOP và trong lập trình nói chung ( Composition over inheritance, low coupling high cohesion, KISS,.... )
    - chỉ sử dụng tối đa chỉ 2 tầng kế thừa, không tính tầng kế thừa từ pygame ( ví dụ : pygame.? -> ông nội -> cha -> con )
    - hạn chế sử dụng nhiều biến boolean cho việc chuyển các trạng thái trong game ( start, settings, game ) làm code khó đọc

- khi chuyển từ game state sang setting state thì trong setting state lúc đó cần phải có 2 nút là back to game và back to start, back to start sẽ quay về start screen, khi quay về start screen thì trạng thái của game trở về ban đầu, còn khi back to game sẽ quay trở lại game và game vẫn giữ trạng thái trước khi bấm vào nút setting ở trong game. Còn khi từ menu state tới setting state thì chỉ cần một nút back. tôi đề xuất chèn tham số từ game state vào setting state để tạo thêm một nút back to game. 



tuần 2:
    - Yêu cầu đồ án hiện tại :
        - trước đó ở tuần 1 thì có các btn_* thì tôi bỏ nó vào thư mục removed ( loại bỏ assets khỏi game nhưng vẫn giữ lại để bạn đối chứng ) do là nó đã gắn chữ trên đó, thì thay vì gán chữ thành ảnh thì hãy làm như sau : 
            - tôi có tải lại kenny_ui-pack là các btn được tạo ra từ đó, lấy chung từ button_rectangle_flat.png, ở class button trong game thì hãy thêm variable text vào để biểu thị đó là button tên gì, ví dụ như start button thì sẽ truyền text "start" vào button đó để text hiển thị là "start" trên button đó.
        - màn hình start giờ sẽ là 3 button bao gồm : new game, continue, settings
        - cho phép đặt quân cờ lên bàn, phải hiển thị là lượt của player nào trên UI
        - mặc dù là có player nhưng không phải multiplayer, không cần code tới networking
        - kiểm tra thắng thua hòa của player, player nào thắng thì ghi player đó thắng trên giao diện UI, nếu hòa thì ghi hòa lên
        - tính năng save/load, bộ loader bàn cờ : 
            

            - màn hình giờ có thêm nút là continue, nút start đổi thành new game. thì hiện tại là asset của tôi không có nút tên là new game mà chỉ có nút có chữ start có sẵn, thì tôi đề xuất như sau : một số button trong này
            - khi vào màn hình Game để chơi thì sẽ tạo một file temp, có tính năng auto save sau 1 thời gian cố định, tôi dự kiến là 45 giây.
            
            - khi ở màn hình Game và player đã đánh ít nhất một quân cờ lên bàn cờ, thì khi bấm nút home để chuyển từ game về start hay là bấm nút home khi ở màn hình setting khi có bước chuyển từ màn hình game Game -> setting hay là bấm các phím tắt hay bấm nút pygame.QUIT để thoát game thi sẽ xảy ra trường hợp sau :
                - bàn cờ này được load từ 1 file đã lưu sẵn, lúc này thì sẽ hiện lên box là save / save as.
                - bàn cờ này chưa được load từ file nào cả, 