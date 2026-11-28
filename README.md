# Naruto Is Me — All-in-One Altare Edition (No Flash / Ruffle WASM)

Bản đóng gói **1 App duy nhất (All-in-One)** chạy trọn bộ **Frontend + Ruffle WASM + Login Auth + WebSocket Proxy (`/ws`) + Battle Report Proxy (`/rest/battlereport/`) + Assets + Game Server (`naruto`, `foxstorage`, `foxlog`, `redis`)**, tối ưu cho **Altare (4 GB RAM / 40 GB Disk)**.

## Tại sao nên gộp 1 App trên Altare?
- Game gốc dùng TCP socket (`9118`), REST chiến báo (`9130`) và game assets cùng giao tiếp nội bộ qua `127.0.0.1` cực nhanh, không tốn thêm chi phí mạng hay CORS giữa FE & BE.
- 4 GB RAM & 40 GB Disk dư sức chạy đồng thời Python `aiohttp` (~60 MB RAM), `./naruto` (~300–500 MB RAM), `redis-server`, `foxstorage`/`foxlog` và lưu cache trọn 535 MB assets.

## Nội dung tùy chỉnh mới đã tích hợp (`custom_content/`)
- **10 Tướng mới mở khóa (`role id 169..178` trong Tửu quán):**
  - `169` Boruto Uzumaki, `170` Momoshiki Otsutsuki (chân dung anime chính chủ + full hoạt ảnh `.bpa`/`.emc`)
  - `171` Uchiha Madara (`ban1`), `172` Hokage Đệ Nhị (`feijian11`), `173` Hokage Đệ Tam (`rizhan2`), `174` Lôi Ảnh Đệ Tứ (`ai1`)
  - `175` Uchiha Obito, `176` Thủy Ảnh Đệ Ngũ, `177` Thổ Ảnh Đệ Tam, `178` Minato Kim Thân
- **2 Bộ Trang Bị Đỏ (`quality=6`) mới:**
  - LV 110 **Bộ Huyết Ảnh Lục Đạo** (`1123..1823`, Suit `1106`)
  - LV 120 **Bộ Thần Khí Cứu Cực** (`1124..1824`, Suit `1206`)
  - Có sẵn 16 công thức Chế Tạo (`Forge`) + icon riêng.

## Cách Deploy lên Altare từ GitHub
1. Đưa `naruto_server_bundle.tar.gz` (chứa `/811` + `legacy_libs`) và `naruto_assets_bundle.tar.gz` (chứa `config/zh_cn/*` ~535 MB) lên **GitHub Releases (`v1.0`)** của repo này (do GitHub giới hạn file repo < 100 MB, không commit thẳng vào git).
2. Trên Altare, kết nối repo `https://github.com/nguyenkhoi21/narutoisme.git`:
   - Kiểu deploy: **Dockerfile** (khuyên dùng, cài sẵn `redis-server`, `stunnel4`, `postgresql`, `python3-aiohttp`).
   - Biến môi trường (`Environment Variables`):
     - `LOGIN_KEY`: khóa bí mật trong `util.php` của server
     - `SERVER_BUNDLE_URL`: link tải trực tiếp `naruto_server_bundle.tar.gz` trên GitHub Releases
     - `ASSETS_BUNDLE_URL`: link tải trực tiếp `naruto_assets_bundle.tar.gz` trên GitHub Releases
     - `PG_REMOTE_HOST` / `PG_REMOTE_PORT`: nếu dùng DB PostgreSQL ngoài (Neon/Supabase) qua SSL `stunnel4`, hoặc để `USE_LOCAL_PG=1` nếu dùng Postgres trong container.
3. Mở web của Altare và vào chơi trực tiếp trên trình duyệt (không cần Adobe Flash).
