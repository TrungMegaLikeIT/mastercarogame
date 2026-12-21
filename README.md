### Đồ án Cờ caro
# nmcnttck

## Cài đặt và chạy trên Windows

Dùng Python 3.14 và chạy các lệnh sau từ thư mục repo.

```powershell
py -3.14 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe src/main.py
```

V9.1 Hybrid là chế độ AI mặc định. Thêm `--ai cnn` để chạy CNN-only.
