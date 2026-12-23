# SaaS Linux: Caddy + PostgreSQL được quản lý

Đây là phương án riêng cho **một máy chủ, một tiến trình ứng dụng**. Không ghép với `docker/docker-compose.yml` (demo). Không chạy `uvicorn app.api:app` trực tiếp: sẽ bỏ qua kiểm tra cấu hình. Chạy thử trên staging riêng trước khi mở dịch vụ. Các lệnh dưới đây dành cho người vận hành, từ thư mục gốc trên Linux.

## Chuẩn bị

- Docker Engine, BuildKit, Compose v2 mới. Trỏ DNS A/AAAA của tên miền về máy chủ; cho phép TCP 80/443, tùy chọn UDP 443. Không mở 8000 hay PostgreSQL ra Internet. Caddy tự xin/gia hạn chứng chỉ; không gắn dịch vụ không tin cậy vào mạng Compose vì ứng dụng tin tiêu đề proxy từ Caddy. Không dùng chung miền với bản demo.
- PostgreSQL 16, database UTF-8 và schema `public` riêng, mạng riêng hoặc danh sách IP cho phép; dùng endpoint trực tiếp, TLS xác thực tên máy chủ và CA nhà cung cấp. Không dùng pool kiểu transaction: kết nối API giữ thông tin tenant theo phiên. Bật PITR, snapshot và cảnh báo. Không tái sử dụng database demo, kể cả khi đã đổi mã tenant.
- Tạo trước tài khoản chủ sở hữu schema/bảng, có quyền tạo đối tượng và cấp quyền trong `public`. Tạo riêng role `vt_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB NOREPLICATION`, không thành viên role khác, không sở hữu đối tượng, chỉ có CONNECT trước khi cấp quyền qua migration. Thu hồi CREATE trên `public` từ PUBLIC, không cấp CREATE cho `vt_app`. Đặt mật khẩu qua công cụ quản lý bí mật của nhà cung cấp. Không cần cấp quyền tạo role cho tiến trình web. Tránh extension tạo bảng trong `public` vì script RLS duyệt mọi bảng tại đó.
- Tạo `/etc/vantai/runtime.env` ngoài repo, chủ sở hữu là người triển khai, mode `0600`. Dùng ba giá trị **khác nhau** từ ba lần `openssl rand -hex 32`; APP_DB_PASSWORD phải trùng mật khẩu thật của `vt_app`. Thay mọi chỗ trống; không đưa bí mật vào ảnh, log, tham số lệnh hay Git. Quyền truy cập Docker cho phép đọc biến môi trường. File CA là chứng chỉ công khai PEM, đường dẫn tuyệt đối, UID 10001 phải đọc được. Không dùng `docker compose config` thiếu `--quiet` trong log.

```dotenv
APP_ENV=production
RELEASE=2026-12-22-1
DOMAIN=app.example.org
PG_CA_FILE=/etc/vantai/provider-ca.pem
DATABASE_URL=postgresql://vt_app@db.example.org:5432/vantai?sslmode=verify-full&connect_timeout=10
APP_DB_PASSWORD=
JWT_SECRET=
ENC_KEY=
OSRM_URL=
```

Để trống OSRM_URL để không gửi tọa độ cho bên thứ ba; chỉ cấu hình máy định tuyến đã duyệt. Lưu bản sao ENC_KEY trong kho khóa ngoài máy chủ: mất khóa sẽ không giải mã được dữ liệu và MFA. Không đổi trực tiếp khi đã có dữ liệu. Đổi JWT_SECRET sẽ vô hiệu hóa phiên cũ.

## Khởi tạo và tạo tenant

Chỉ cung cấp `ADMIN_DATABASE_URL` cho công việc quản trị. Dùng URI chủ sở hữu cùng host/database, mật khẩu mạnh ≥16 ký tự được URL-encode và `sslmode=verify-full`. Nạp từ kho bí mật hoặc đọc ẩn bằng Bash bên dưới. Không lưu vào `runtime.env`. Kiểm tra các biến shell trùng tên trước khi chạy vì chúng ưu tiên hơn env-file.

```bash
set -euo pipefail
dc() { docker compose --env-file /etc/vantai/runtime.env -f docker/compose.production.yml "$@"; }
dc config --quiet
dc build app
read -rs -p 'Owner DSN: ' ADMIN_DATABASE_URL; echo
export ADMIN_DATABASE_URL
dc run --rm --no-deps migrate
dc run --rm --no-deps migrate python main.py --new-tenant ACME 'Công ty ACME' acme_admin
unset ADMIN_DATABASE_URL
dc up -d --no-build --wait app caddy
curl -fsS https://app.example.org/api/health
```

Lệnh khởi tạo chỉ nạp danh mục chung, không tạo tenant hay người dùng. `--new-tenant` tạo cấu hình riêng, danh mục mặc định và quản trị viên; mã `demo` dành riêng, username duy nhất toàn hệ thống. Chạy lệnh trong terminal riêng không ghi log, chuyển mật khẩu tạm qua kênh bảo mật, đổi mật khẩu và đăng ký MFA ngay. Nếu tạo thêm tenant, dùng đúng ảnh đang chạy, nạp lại DSN quản trị rồi bỏ biến sau lệnh.

Kiểm tra HTTP chuyển sang HTTPS, `/api/health` trả `{"ok":true}`, `/login/` không điền sẵn tài khoản, `/docs` bị chặn, đăng nhập/đổi mật khẩu/MFA, kiểm tra cô lập hai tenant và đọc lại tệp sau khởi động lại. Nếu app không khỏe, kiểm tra CA, mật khẩu, quyền RLS, phiên bản migration và quyền ghi volume uploads. Không hạ mức TLS hoặc cấp quyền chủ sở hữu cho app để chữa lỗi.

## Nâng cấp, sao lưu và phục hồi

- Trước mỗi bản: kiểm tra staging, quét phụ thuộc, lưu tag/digest ảnh đã kiểm thử, snapshot PostgreSQL **và** sao lưu mã hóa volume `uploads` đồng bộ khi dừng ghi. Sao lưu `caddy_data`, `caddy_config` và khóa riêng biệt. Không chạy `down -v`. Theo dõi dung lượng, lỗi TLS/healthcheck và lịch PITR; diễn tập khôi phục định kỳ trên môi trường cô lập. Production dùng sao lưu nhà cung cấp, không dùng lịch pg_dump, `--backup`, `--restore`, `--reset-db` hoặc API sao lưu toàn nền tảng.
- Đổi RELEASE, dựng ảnh mới, dừng app trong cửa sổ bảo trì, cấp DSN quản trị tạm và chạy lại `dc run --rm --no-deps migrate`. Khóa advisory theo giao dịch bao trùm kiểm tra schema, nạp nền hoặc nâng cấp và ghi `Schema_Migrations`. CSDL mới ghi nhận các migration **đã phản ánh trong SQL nền**; khi thêm phiên bản phải cập nhật cả hai. Không thêm COMMIT hoặc DDL ngoài giao dịch vào SQL. CSDL đa tenant hiện có chỉ chạy phiên bản thiếu, không nạp lại seed; CSDL cũ chưa có tenancy cần chuyển đổi riêng. Khi lỗi, giao dịch bị hủy; sửa nguyên nhân trước khi chạy lại.
- Bỏ DSN quản trị, chạy lại `dc up -d --no-build --wait app caddy`, kiểm tra chức năng và health. Nếu cần quay lui sau khi migration đã commit, dừng ghi, khôi phục snapshot/PITR vào database riêng, quyền role, uploads và ENC_KEY tương ứng; dùng ảnh cũ cùng DSN đã kiểm tra, xác nhận dữ liệu trước khi chuyển lưu lượng. Không chỉ hạ phiên bản ảnh khi schema không tương thích.
