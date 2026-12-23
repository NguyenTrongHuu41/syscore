# Vận Tải Pro: quản lý vận tải và tối ưu khai thác chiều về

Bản demo chạy trực tiếp bằng `main.py`. SaaS cần Linux, HTTPS và PostgreSQL riêng. Xem [kế hoạch và điều kiện phát hành](docs/Ke_hoach_hoan_thien.md) và [hướng dẫn production](docs/production.md).

## Thay đổi cần lưu ý khi nâng cấp

- Đồng bộ API và bản tĩnh cùng lúc. Các yêu cầu PUT đổi trạng thái xe, tài xế và giá trị cấu hình phải gửi `version` từ bản ghi lúc bắt đầu chỉnh sửa. Nếu nhận HTTP 409, tải lại để đối chiếu trước khi sửa, không tự động ghi đè. Migration 008 và 010 tạo chỉ mục, nên chạy trong cửa sổ bảo trì.
- [Kịch bản tách biệt](docs/FR-177.md) dùng `python scenario.py run chieu-ve --port 8110`. [Lưu giữ](docs/NFR-057.md) chỉ cảnh báo, không tự xóa.
- Đo GPS ngắn trên PostgreSQL thử riêng: `python -B main.py --test --perf --gps-seconds 30 --port 8096 --no-browser`. Lệnh tạo lại CSDL benchmark. Không chạy đồng thời hai phép đo trên cùng thư mục. Xem [kết quả GPS](tests/gps_report.json).

## Chạy trong VS Code

1. Cài **Python 3.10 trở lên** (python.org, tick "Add python.exe to PATH") và VS Code với tiện ích *Python*.
2. VS Code: **File → Open Folder**, chọn thư mục `VanTaiPro` này.
3. Mở `main.py`, bấm nút ▶ **Run Python File** (hoặc `F5`). Hoặc mở terminal (Ctrl+`) và chạy `python main.py`.
4. Lần đầu, chương trình tự cài thư viện và tạo CSDL (1–3 phút, cần Internet). Xong sẽ tự mở trình duyệt tại **http://localhost:8000**.
5. Dừng: `Ctrl+C` trong terminal. Lần sau chạy lại `main.py`, dữ liệu vẫn còn (lưu ở thư mục `.data/`).

| Lệnh | Tác dụng |
|---|---|
| `python main.py` | chạy hệ thống |
| `python main.py --test --perf --port 8096 --no-browser` | đo đọc trên dữ liệu giả lập riêng trong `.data/benchmark` |
| `python main.py --test` | chỉ dùng PostgreSQL nhúng, khóa và bản sao lưu riêng trong `.data/test/`; bỏ qua `.env` và `DATABASE_URL`, đặt lại CSDL kiểm thử mỗi lần chạy |
| `python main.py --port 9000 --no-browser` | đổi cổng, không mở trình duyệt |

Trong VS Code có sẵn 3 cấu hình chạy ở mục Run and Debug (F5): chạy, chạy và xóa dữ liệu, kiểm thử.

## Bảo toàn dữ liệu khi nâng cấp

- Không kết hợp `--test`, `--reset-db`, `--backup`, `--restore` hoặc `--new-tenant` trong cùng một lần chạy. `--reset-db` vẫn xóa dữ liệu của CSDL được cấu hình.
- Docker Compose lưu PostgreSQL trong volume `pgdata`, khóa và bản sao lưu mặc định trong `appdata`. **Trước khi tạo lại container cũ**, sao lưu `/srv/.data` từ container ứng dụng và chuyển vào volume mới trước lần khởi động đầu tiên. Giữ nguyên `ENC_KEY` nếu đã cấu hình, lưu bản dự phòng khóa riêng ngoài máy chủ. Không dùng `docker compose down -v` nếu cần giữ dữ liệu.
- Khôi phục dùng một giao dịch PostgreSQL; mã thoát khác 0 của `pg_restore` là lỗi. Kiểm tra bản sao lưu và khóa trên môi trường riêng trước khi khôi phục thật.

## Tài khoản demo (mật khẩu `Demo@123`)

`dieuphoi` (điều phối), `quanly` (được chốt phương án chiều về), `kinhdoanh`, `doixe`, `ketoan`, `giamdoc`, `taixe1`/`taixe2` (tài xế, giao diện điện thoại), `admin`.

## Luồng demo (5 phút)

1. `dieuphoi` → Lập chuyến với DH-0001, XE01 và tài xế tương ứng tài khoản thử.
2. `quanly` → mở chuyến chờ khởi hành hoặc đang vận chuyển → **Tìm chiều về** → so sánh và chốt nếu có phương án phù hợp.
3. Tài xế được phân công → Bắt đầu → xác nhận từng điểm dừng → Hoàn thành.
4. Kết quả kinh tế (kế hoạch và thực tế), Tổng quan, `admin` xem nhật ký.
5. Mới: `doixe` → **Danh mục** thêm xe, tài xế; `admin` → **Quản trị** thêm người dùng, khóa/mở khóa, đặt lại mật khẩu (người dùng bị buộc đổi mật khẩu ở lần đăng nhập đầu).

## Cấu trúc dự án

```
VanTaiPro/
├─ main.py              điểm khởi chạy duy nhất
├─ requirements.txt
├─ .env.example         cấu hình tùy chọn (cổng, DATABASE_URL, OSRM_URL)
├─ backend/app/         API FastAPI
│   ├─ api.py           các endpoint + phục vụ giao diện web
│   ├─ core.py          kết nối, JWT, phân quyền, nhật ký, khoảng cách
│   ├─ logic.py         chi phí, sắp điểm dừng, kiểm tra phân công, tối ưu chiều về
│   └─ dbinit.py        nạp schema và dữ liệu mẫu
├─ database/            01_schema … 05_seed_demo (ERD v2.2: 56 bảng, trigger R1–R10)
├─ frontend/            mã nguồn giao diện Next.js (chỉ cần khi muốn sửa giao diện)
├─ web/                 giao diện đã build sẵn, do API phục vụ
├─ tests/e2e.py         kiểm thử đầu-cuối
├─ docs/                DESIGN.md
├─ docker/              tùy chọn chạy bằng Docker
└─ .data/               (tự tạo) CSDL nhúng, khóa JWT
```

## Sửa giao diện (không bắt buộc)

Cần Node.js 20+. Trong thư mục `frontend`: `npm ci`, rồi `npm run build`, sau đó chép `frontend/out` thành `web` (xóa `web` cũ). Muốn xem thay đổi ngay: chạy `python main.py` ở một terminal, `npm run dev` ở terminal khác và mở http://localhost:3000.

## Dùng PostgreSQL riêng thay cho bản nhúng

Sao chép `.env.example` thành `.env`, bỏ dấu `#` ở dòng `DATABASE_URL=…` và điền đúng thông tin. Cần tạo sẵn CSDL rỗng; `main.py` tự nạp schema. Nếu PostgreSQL nhúng không chạy được trên máy bạn (ví dụ thiếu Visual C++ Redistributable), đây là cách dự phòng.

## Lịch sử phiên bản (không dùng làm hướng dẫn vận hành)

- Giao diện được build thành site tĩnh và phục vụ chung cổng với API.
- ERD: ba ràng buộc EXCLUDE (xe/tài xế không trùng lịch, khoảng hiệu lực tham số chi phí không chồng) viết lại bằng `int8range(x,x,'[]') &&` thay cho `btree_gist`, để chạy được trên PostgreSQL nhúng. Ý nghĩa giữ nguyên, đã kiểm thử.
- Nâng cấp: trang Danh mục (thêm khách hàng, địa điểm, xe, tài xế; đổi trạng thái), quản lý người dùng, đổi mật khẩu và buộc đổi mật khẩu tạm, khóa JWT tự sinh cho từng máy, tự chọn cổng trống, tự khởi tạo CSDL.

## Giới hạn của phiên bản đầu, không phản ánh bản hiện hành

- Đã kiểm thử trên Linux. **Chưa chạy thử trên Windows**; nếu gặp lỗi khi khởi động CSDL nhúng, dùng PostgreSQL riêng như trên.
- Chưa có MFA và Row-Level Security; quyền kiểm ở tầng API.
- Chi phí thực tế dùng quãng đường kế hoạch, chưa nhận GPS.
- OSRM công cộng cần Internet; mất kết nối thì tự dùng đường chim bay × 1.35.
- Chưa có màn hình sửa thông tin chi tiết của xe/tài xế sau khi tạo (chỉ đổi trạng thái).

## Bản 3 (giai đoạn G1): đa khách hàng, bảo mật, sao lưu

- **Đa khách hàng (SaaS):** mọi bảng nghiệp vụ có `tenant_id` + Row-Level Security; ứng dụng kết nối bằng vai trò `vt_app` (không phải superuser). Tạo khách hàng mới: `python main.py --new-tenant MA "Tên công ty" ten_admin` (in mật khẩu tạm; phải đổi khi đăng nhập lần đầu). Khách hàng mới mặc định BẬT bắt buộc MFA và xác thực lại; tenant `demo` thì tắt để dễ trình diễn (Quản trị > Cấu hình: `mfa_enforce`, `stepup_enforce`).
- **MFA TOTP** (Google/Microsoft Authenticator): nút khiên ở góc dưới thanh bên.
- **Xác thực lại (step-up)** trước: duyệt/từ chối phương án, quản lý người dùng, đổi cấu hình, sao lưu.
- **Mã hóa cột** điện thoại/email/số GPLX bằng AES-256-GCM. Khóa ở `.data/enc.key` (hoặc biến `ENC_KEY`). **Mất khóa = mất dữ liệu đã mã hóa**, hãy sao lưu khóa riêng.
- **Sao lưu:** tự động mỗi 24 giờ, thủ công ở Quản trị > Sao lưu, hoặc `python main.py --backup`. Khôi phục: `python main.py --restore tệp.dump` (xóa dữ liệu hiện tại). Bản sao lưu chứa mọi khách hàng nên khôi phục do người vận hành nền tảng làm.

- Kiểm thử: `python main.py --test` (93 bước). Ma trận truy vết: `docs/traceability/` (chạy `python build_matrix.py` sau khi test để cập nhật bằng chứng).

## Bản 4 (giai đoạn G2: vận hành, GPS, giờ làm việc tài xế)

**GPS** (Quản trị → GPS: đăng ký thiết bị, cấp khóa API hiện một lần, cần step-up):
- `POST /api/gps/ingest` JSON ≤500 điểm, header `X-Api-Key`.
- `GET /api/gps/osmand?key=...` giao thức OsmAnd/Traccar.
- Ứng dụng tài xế tự gửi vị trí (30 giây/lần) khi có chuyến chạy.
- Chưa thử với thiết bị phần cứng thật.

**Giờ làm việc (HOS)**, cấu hình ở Quản trị → Cấu hình:
- Cơ sở: Luật TTATGTĐB 2024 Đ.64 (lái liên tục ≤4 giờ), sửa đổi bởi Luật 118/2025/QH15 (hiệu lực 01/07/2026), Bộ luật Lao động 2019 Đ.105/110/111.
- Hệ thống tự chèn nghỉ 15 phút mỗi 4 giờ lái và nghỉ qua đêm; kiểm tra giờ/ca, 7 ngày, nghỉ tuần.
- Tham số có thể chỉnh; cần đối chiếu pháp lý trước khi triển khai thực tế.

**Khác:** lịch nghỉ tài xế, bảo dưỡng xe, bản đồ trực tiếp, cảnh báo chậm/mất GPS (quét tự động nền), điều chỉnh kế hoạch có duyệt, chứng từ giao nhận (ảnh/PDF), sự cố.

Kiểm thử: `python main.py --test` (137 bước). Ma trận truy vết: `docs/traceability/`.

## Bản 5 (giai đoạn G3: tối ưu)

**Gán tự động nhiều đơn – nhiều xe** (menu "Gán tự động", `POST /api/planning/auto`):
- Thuật toán ALNS (Ropke & Pisinger, Transportation Science 2006): dựng nghiệm bằng chèn regret, sau đó lặp phá/sửa với mô phỏng luyện kim và trọng số toán tử tự thích nghi. Mã ở `backend/app/solver.py` (chỉ dùng thư viện chuẩn).
- Ràng buộc: khung giờ lấy/giao, lấy trước giao, tải trọng và thể tích dọc tuyến, năng lực xe, hạng GPLX, xe bảo dưỡng, xe/tài xế đã có chuyến, nghỉ 15 phút mỗi 4 giờ lái và nghỉ qua đêm (cùng logic với `logic.simulate`).
- Mục tiêu: lợi nhuận, chi phí, quãng đường hoặc thời gian. Giới hạn thời gian chạy cấu hình được (2–600 giây).
- Chạy nền (không chặn thao tác khác), có tiến độ, hủy được, mỗi khách hàng một lần chạy tại một thời điểm.
- Kết quả: tối đa 3 phương án, danh sách đơn chưa gán kèm nguyên nhân, thống kê (số vòng lặp, cải thiện so với nghiệm đầu). Quản lý xác nhận → tạo một chuyến cho mỗi xe.

**Chiều về** dùng cùng bộ giải, ghép tới 6 đơn cho một xe (trước đây vét cạn tối đa 3 đơn).

**Đo kiểm** (`tests/test_solver.py`): mô phỏng nhanh khớp `logic.simulate` 60/60 tuyến (có nghỉ qua đêm); đạt tối ưu tuyệt đối trên 20 bài nhỏ; 50 đơn/10 xe chạy 60 giây cải thiện khoảng 35% so với nghiệm đầu. Dữ liệu đo là tổng hợp trên ma trận đường chim bay ×1,35, cần đo lại trên hạ tầng thật.



## Bản 6 (G4) – Kinh tế, dashboard, báo cáo

- **Đơn giá có hiệu lực** (Tài chính > Đơn giá): đơn giá mới tự đóng đơn giá cũ; đơn giá theo loại xe ghi đè đơn giá chung.
- **Chi phí thực tế** theo chuyến, bắt buộc số chứng từ, kiểm tra số tiền = đơn giá × số lượng; kết quả kinh tế "Thực tế" tính lại tự động.
- **Đối chiếu dự kiến – thực tế** theo khoản mục, giải trình chênh lệch vượt ngưỡng (`variance_note_pct`).
- **So sánh phương án A (về rỗng) / B (ghép đơn)** cho chuyến chiều về.
- **Báo cáo**: 17 chỉ tiêu, nhóm theo ngày/tuần/tháng/xe/tài xế/hướng/loại xe, so sánh hai kỳ, drill-down tới chuyến, mẫu báo cáo do quản trị quản lý, xuất Excel/PDF (cần quyền xuất, có nhật ký). Dashboard có dải KPI 30 ngày.
- Font PDF DejaVu kèm theo trong `backend/app/fonts`.

- Chưa kiểm chứng: xuất PDF trên Windows, kiểm thử giao diện thủ công trên trình duyệt thật.

## Bản 7 (G5) – Đơn hàng, danh mục, nhập liệu

- **Sửa đơn** có lịch sử từng trường (cũ/mới, người sửa, thời điểm), khóa lạc quan theo số phiên bản (đơn, khách hàng, địa điểm); đơn đã vào kế hoạch chỉ sửa được ghi chú/yêu cầu đặc biệt.
- **Yêu cầu đặc biệt**: bảo quản mát/lạnh/đông lạnh (cần thùng lạnh), hàng dễ vỡ, xếp dỡ, loại xe mong muốn — áp dụng khi phân công thủ công và khi tối ưu.
- **Tài liệu đính kèm** đơn (PNG/JPG/PDF/DOCX/XLSX ≤10 MB, kiểm tra nội dung thật). Thư mục lưu: `UPLOAD_DIR` (mặc định `.data/uploads`).
- **Khách hàng/địa điểm ngừng giao dịch** không tạo được đơn mới.
- **Geocoding**: chuẩn hóa địa chỉ, tra danh mục, ước lượng mức tỉnh/thành kèm cảnh báo. Đặt biến môi trường `GEOCODER_URL` (tương thích Nominatim) để có độ chính xác mức địa chỉ.
- **Xe/tài xế đủ điều kiện** theo khoảng thời gian (`GET /api/fleet/eligible`).
- **Nhập Excel** khách hàng/địa điểm/đơn hàng: tải mẫu, kiểm tra thử, báo lỗi theo dòng.
- **Phân trang + sắp xếp** phía máy chủ: đơn hàng, khách hàng, địa điểm, chuyến.

- Chưa kiểm chứng: geocoding dịch vụ thật, tải tệp trên Windows, trình duyệt thật ngoài ảnh chụp tự động.

## Bản 8 (G5.5) – Làm sạch lỗi từ báo cáo kiểm định
Sửa các lỗi vòng đời chuyến (sự cố trước xuất phát, chạy chồng xe/tài xế, hủy sau lấy hàng, hủy chuyến về), mã đơn/chuyến trùng khi đồng thời, lỗi 500 do múi giờ/mật khẩu dài, nhãn chi phí, rò rỉ danh sách khách hàng, phản hồi cũ ở giao diện, khóa phiên bản thư viện. Chi tiết: `docs/Doi_chieu_kiem_dinh.md`.

## Bản 9 (G6 rút gọn)
Khung migration (`database/migrations/`, bảng `Schema_Migrations`; nâng cấp CSDL cũ không cần `--reset-db`), kiểm tra GPLX hết hạn khi lập chuyến (BE-07), không ghim khoảng cách dự phòng (BE-18), đo hiệu năng (`python main.py --test --perf --no-browser`, kết quả `docs/Do_hieu_nang.md`), CI (`.github/workflows/ci.yml`, chưa chạy thử). Phần còn thiếu: `docs/Bao_cao_phan_can_bo_sung.md`.
