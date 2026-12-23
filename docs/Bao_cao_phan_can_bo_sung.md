> **Tài liệu lịch sử.** Xem [kế hoạch và bằng chứng hiện hành](Ke_hoach_hoan_thien.md) trước khi sử dụng. Đã có kiểm tra bộ giải 50 đơn/10 xe, lịch sao lưu demo và ràng buộc xác nhận phương án. Production dùng sao lưu của nhà cung cấp PostgreSQL. Không đặt lại dữ liệu để nâng cấp.

# Báo cáo: những phần cần bổ sung để VanTaiPro hoàn thiện (v9)

Cập nhật 22/12/2026. Trung thực về mức độ: ✔ đã có và có bằng chứng kiểm thử · ◐ có một phần · ✘ chưa có.

## 1. Tóm tắt mức độ phủ yêu cầu
- FR: 150 đầy đủ / 32 một phần / 2 chưa (trên 184). NFR: 28 / 21 / 9 (trên 58). Chi tiết từng mã: `Ma_tran_truy_vet_FR_NFR.xlsx`.
- Mục tiêu "phủ 100% FR/NFR" **chưa đạt**. Phần còn lại chủ yếu thuộc NFR cần hạ tầng thật và một số FR vận hành sâu.

## 2. Việc cần bổ sung, theo mức ưu tiên

### A. Bắt buộc trước khi bán cho khách hàng thật
| # | Hạng mục | Hiện trạng | Cần làm |
|---|---|---|---|
| A1 | Triển khai đám mây (Docker + PostgreSQL quản lý) | ◐ Có `docker/Dockerfile`, `docker-compose.yml` nhưng **chưa từng chạy thử** (máy phát triển không cài được Docker) | Build và chạy thử trên máy có Docker; chạy trên VPS/AWS thật |
| A2 | HTTPS / reverse proxy / bí mật | ✘ Chưa có cấu hình Nginx/Caddy; khóa trong `.data/` | Thêm proxy TLS, nạp bí mật từ biến môi trường hoặc kho bí mật, đổi mật khẩu mẫu `Demo@123` |
| A3 | CI/CD | ◐ Có `.github/workflows/ci.yml` (chưa chạy trên GitHub) | Đẩy lên GitHub, sửa lỗi lần chạy đầu, thêm bước build image và triển khai |
| A4 | Sao lưu tự động theo lịch và khôi phục thảm họa | ◐ Có sao lưu/khôi phục thủ công (`--backup`, `--restore`) | Lịch sao lưu, lưu ngoài máy chủ, diễn tập khôi phục (NFR về RPO/RTO) |
| A5 | Giám sát và cảnh báo | ◐ Chỉ có `/api/health` | Chỉ số (metrics), log tập trung, cảnh báo lỗi/chậm |
| A6 | Kiểm thử bảo mật độc lập | ✘ | Rà soát OWASP, quét thư viện, kiểm thử xâm nhập bởi bên thứ ba |

### B. Yêu cầu phi chức năng chưa có bằng chứng đo trên hạ tầng thật
- Hiệu năng (NFR-001..003, 005, 007): đã đo sơ bộ trên một máy với 10.000 đơn, 10 người dùng đồng thời, tất cả p95 dưới 1,2 giây (xem `Do_hieu_nang.md`). Chưa đo qua mạng, qua TLS, với PostgreSQL riêng; chưa đo kịch bản dài hạn (NFR-006, 009).
- Tối ưu tuyến (NFR-004): thuật toán giới hạn thời gian tính 8 giây nên không vượt 5 phút, nhưng **chưa đo chất lượng nghiệm** với đúng 50 đơn và 10 xe.
- Độ sẵn sàng, chịu lỗi, mở rộng ngang: chỉ chứng minh được khi có nhiều nút và cân bằng tải.
- Trình duyệt/thiết bị và khả năng truy cập (WCAG): chưa kiểm thử đa trình duyệt, chưa kiểm thử trình đọc màn hình; điều hướng bằng bàn phím cho hàng trong bảng (FE-17) chưa làm.

### C. Chức năng còn thiếu hoặc một phần
- Phạm vi dữ liệu theo đơn vị tổ chức (NFR-053): ✘ mới có phân quyền theo vai trò và theo khách hàng (tenant), chưa có theo chi nhánh/đơn vị.
- Chính sách lưu giữ và xóa dữ liệu (NFR-057): ✘.
- Tách người lập và người duyệt báo cáo (NFR-054): ◐.
- Khóa lạc quan cho xe, tài xế, chuyến (NFR-056): ◐ (đã có cho đơn, khách hàng, địa điểm).
- Quản lý danh mục tổng quát (FR-176): ◐.
- Tích hợp GPS: ◐ nhận qua API chuẩn và ứng dụng tài xế; chưa kiểm thử với thiết bị GPS thật của nhà cung cấp.
- Bản đồ: chưa tiếp cận được dịch vụ định tuyến công cộng trong môi trường phát triển nên chỉ kiểm thử với khoảng cách dự phòng Haversine; cần đặt `OSRM_URL` riêng cho sản xuất.
- Ứng dụng tài xế dạng web; chưa có ứng dụng di động gốc, chưa có thông báo đẩy.

### D. Lỗi từ báo cáo kiểm định chưa xử lý
BE-05 (chọn thứ tự theo tổng km), BE-06, BE-10 (km rỗng tiết kiệm tính trên toàn bộ), BE-11 (giới hạn số ứng viên), BE-20, các mục CSDL về lịch sử và nhiều kết quả xác nhận, TOP-12 (README so với API), FE-17. Đã xử lý ở lượt này: BE-07 (GPLX hết hạn khi lập chuyến), BE-18 (không ghim khoảng cách dự phòng quá 1 ngày).

### E. Tài liệu và đào tạo
Hướng dẫn quản trị và vận hành, tài liệu API công khai, hợp đồng mức dịch vụ (SLA), quy trình hỗ trợ, tài liệu đào tạo người dùng: ✘.

## 3. Rủi ro đã biết khi vận hành
- Mất `.data/enc.key` thì dữ liệu mã hóa không thể phục hồi: phải sao lưu khóa riêng, tách khỏi dữ liệu.
- CSDL cũ nâng cấp bằng khung migration (`database/migrations/`); mọi thay đổi schema từ nay phải viết thành tệp migration có số thứ tự.
- Máy phát triển không có Docker; mọi tệp Docker/CI là chưa kiểm chứng.

