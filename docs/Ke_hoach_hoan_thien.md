# VanTaiPro — kế hoạch hoàn thiện và nghiệm thu SaaS

**Quyết định: chỉ thử nghiệm nội bộ.** [Ma trận chi tiết](traceability/Ma_tran_truy_vet_FR_NFR.xlsx) là danh sách công việc theo từng mã, gồm nội dung, ưu tiên gốc, hiện trạng, ghi chú, giai đoạn và ca kiểm thử. Lọc cột E khác “Đã có” để xem 63 mục còn mở; lọc thêm cột G “Cần bổ sung bằng chứng” để tìm chức năng đã ghi nhận nhưng chưa có ca E2E tương ứng. Không coi “Đã xong” trong ma trận là biên bản nghiệm thu thực địa.

| Phạm vi | Đã có | Một phần | Chưa | Có ánh xạ E2E, kể cả một phần |
|---|---:|---:|---:|---:|
| 184 FR |151|33|0|57|
| 58 NFR |28|25|5|18|

## Đợt bổ sung — kết quả tại máy phát triển

- **FR-166/169:** Lập CD-0001 với hai đơn của hai khách trên trình duyệt. Lọc theo Hà Thành, mở số chuyến và truy cập DH-0001; DH-0002 không hiện. Tối đa 500 chuyến mỗi lần truy xuất. Ngày báo cáo và biểu mẫu giờ vận hành dùng UTC+7.
- Kịch bản dùng sơ đồ ngoại tuyến, đã thấy 6 điểm trên chuyến thử. Trang Gán tự động không tràn ở 320/390/560/768/1280 px khi chưa chạy tối ưu.

- **FR-177:** [Kịch bản riêng](FR-177.md) có cụm PostgreSQL, khóa và tệp riêng. Đã kiểm tra nhãn giao diện, API và XLSX. Chưa hỗ trợ đầy đủ nhãn thực tế/tham khảo trên từng dòng.
- **NFR-057:** [Cảnh báo lưu giữ](NFR-057.md) theo từng doanh nghiệp, ba thời hạn độc lập. Kiểm tra khi mở trang, xuất danh sách mã và thời điểm; không tự xóa. Cần nghiệm thu kho lưu dài hạn, không coi tệp siêu dữ liệu là bản sao lưu.
- **NFR-056:** API kiểm tra `version` khi đổi trạng thái xe, tài xế hoặc tham số, từ chối bản cũ bằng 409. Chưa áp dụng cho mọi thao tác trên chuyến.
- **Điều phối:** chặn đơn trùng; tìm tuyến theo tải và thể tích tại từng chặng thay vì loại cả chuyến theo tổng hàng. Có kiểm thử lấy sau khi đã giao cho cả hai thuật toán.
- **NFR-027:** lượt đầu ghi đủ điểm nhưng p95 danh sách đơn lên tới 4.955 ms. Đã giới hạn phép nối theo trang, thêm chỉ mục theo doanh nghiệp và cập nhật thống kê dữ liệu mẫu. [Lượt đo lại](../tests/gps_report.json): 100/500/1.000 điểm mỗi giây, 30 giây mỗi mức, 48.000 điểm lưu khớp, gửi lại không tăng số điểm. Ba API đọc đạt giới hạn tuyệt đối và p95 không tăng quá 20% so với mốc cùng lượt. Chỉ một thiết bị phát lại theo lô và một luồng đọc cục bộ; không tương đương 5.000 xe. Đo dài bằng `python -B main.py --test --perf --gps-seconds 1800 --port 8096 --no-browser` (30 phút, 5 phút, 30 giây); cần thử thêm nhiều thiết bị thực và tải đa doanh nghiệp.

## Trình tự phát hành

1. **P0 — dữ liệu và tiền (nghiệp vụ, kế toán).** Đã tách đơn theo kg thực lấy, giữ liên kết, chống tách lặp và bảo toàn tiền. Ghi nhận doanh thu đã giao, chi phí trực tiếp, chia chi phí chung theo tấn-km thực trên chặng; thiếu căn cứ thì để chưa phân bổ. Trước pilot: đối soát phiếu giao nhiều khách với sổ kế toán, kiểm tra làm tròn, đơn nguyên kiện và các bản ghi cũ thiếu kg. Không tự điền dữ liệu thiếu.
2. **P0 — an toàn điều phối (điều phối, QA).** Đã đồng bộ lịch xe/tài xế với PostgreSQL, tính tải cực đại, giải thích ứng viên, xác thực lại khi hủy, chặn kết thúc khi còn sự cố, tách GPS trước giờ chạy. Còn kiểm tra hủy sau khởi hành nhưng chưa lấy hàng, phương án dự phòng, thay đổi kế hoạch, ETA, giới hạn lái/nghỉ, xung đột cập nhật và tải trên các chặng tuần tự. Chỉ đạt khi không bỏ hàng đang vận chuyển, không đặt trùng và không ghi đè thay đổi của người khác.
3. **P0 — cô lập khách hàng (quản trị, vận hành).** Đã thử khởi tạo production không dữ liệu demo, tenant đầu tiên, RLS và nâng cấp mẫu. Cần kiểm tra đầy đủ vai trò × đơn vị × tenant, kể cả xuất file; chốt chính sách lưu trữ nhật ký/GPS, ngoại lệ pháp lý và kiểm tra bảo vệ dữ liệu độc lập (NFR-040, 057). Không tự động xóa dữ liệu khi chưa có chính sách.
4. **P1 — tính năng và trải nghiệm (sản phẩm, QA).** Hoàn thiện nhãn thực tế/tham khảo/giả lập và quản lý kịch bản FR-177, tách kết quả mô phỏng khỏi số liệu kinh doanh. Rà soát danh mục, tương thích hàng, địa chỉ, các bộ lọc, báo cáo và quyền trên từng dòng ma trận. Thử hành trình đầy đủ trên thiết bị thật, bàn phím, trình đọc màn hình và các trình duyệt mục tiêu. Bổ sung ca kiểm thử có tiêu chí đầu ra cho từng mã còn thiếu bằng chứng.
5. **P0 trước phát hành — hạ tầng (DevOps, chủ hệ thống).** Theo [quy trình production](production.md), thử Linux, Caddy HTTPS và PostgreSQL riêng xác minh chứng thư. Chốt tải mục tiêu, số điểm GPS/giây, RPO/RTO và thời gian đo. Thử GPS thật cùng tải đọc/ghi nhiều tenant, tăng quy mô đội xe và dữ liệu, kiểm tra mở rộng, cảnh báo, sao lưu ngoài máy, khóa riêng, phục hồi PITR và quay lui. Đo mức sẵn sàng tối thiểu 95% trong kỳ kiểm thử, trừ bảo trì báo trước (NFR-006, 010, 013, 014, 027). Chưa có bằng chứng đạt các điều kiện này.

## Bằng chứng cục bộ và cách chạy lại

- Windows, Python trực tiếp: `python -B main.py --test --no-browser` → [322 bước đạt](../tests/last_run.json), gồm [kiểm tra bộ giải](../tests/solver_report.json). Đo riêng bằng `python -B main.py --test --perf --port 8096 --no-browser` → [10.000 đơn, 280 yêu cầu đọc](Do_hieu_nang.md). Hai lệnh tạo lại hai CSDL thử riêng; không dùng để đo sản xuất.
- 28 kiểm thử tập trung đạt với PostgreSQL tạm; khi thiếu `ACCOUNTING_TEST_DSN` kiểm thử SQL kế toán bị bỏ qua. Nâng cấp từ mốc 004 qua 005–008 và 010 hai lần giữ nguyên mã, kg và cước của 10 đơn mẫu. Vẫn phải phục hồi thử bản sao của từng CSDL cũ trước nâng cấp.
- Build Next.js và đối chiếu nội dung bản tĩnh. Trình duyệt cục bộ: đăng nhập, mở đơn bằng Enter, giới hạn tám đơn; thử trang lập chuyến ở 320/390/768/1280 px không tràn trang hay hiện tỷ lệ vô hạn khi chưa chọn xe.
- Sau E2E chạy `python -B docs/traceability/build_matrix.py`. Đối chiếu mã và nội dung với yêu cầu gốc, không đếm ca kiểm thử thay cho số yêu cầu. Ghi rõ môi trường, kết quả và người duyệt từng mục trước khi mở bán.
