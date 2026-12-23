> **Tài liệu lịch sử.** Xem [kế hoạch và bằng chứng hiện hành](Ke_hoach_hoan_thien.md) trước khi sử dụng. Đã có kiểm tra bộ giải 50 đơn/10 xe, lịch sao lưu demo và ràng buộc xác nhận phương án. Production dùng sao lưu của nhà cung cấp PostgreSQL. Không đặt lại dữ liệu để nâng cấp.

# Đối chiếu báo cáo kiểm định bản MVP với VanTaiPro (G5.5)

Phương pháp: chạy thật trên server (probe) hoặc đọc mã; mỗi lỗi đã sửa có bước hồi quy trong `tests/e2e.py` (khối "G5.5").

| Mã | Lỗi | Tình trạng ở VanTaiPro | Bằng chứng |
|---|---|---|---|
| BE-01 | Sự cố trước xuất phát làm chuyến kẹt | Mắc → ĐÃ SỬA (về lại "Chờ khởi hành", thêm chuyển trạng thái) | e2e "BE-01 …" |
| BE-02 | Hai chuyến cùng xe/tài xế chạy chồng; giải phóng sai; chuyến về xuất phát khi chuyến đi chưa xong | Mắc → ĐÃ SỬA (kiểm tra khi xuất phát, chỉ giải phóng khi không còn chuyến khác) | e2e "BE-02 …" |
| BE-03 | Hủy chuyến về không cập nhật phương án | Mắc → ĐÃ SỬA (phương án bị loại; chặn hủy chuyến đi khi chuyến về còn hiệu lực) | e2e "BE-03 …" |
| BE-04 | Hủy sau lấy hàng để đơn treo | Mắc → ĐÃ SỬA (chặn hủy, hướng dẫn hoàn tất giao/ghi nhận kết quả) | e2e "BE-04 …" |
| BE-09 | Rò rỉ danh sách khách hàng cho tài xế qua /lookups | Mắc → ĐÃ SỬA | e2e "BE-09 …" |
| BE-12 | `or 15` đổi 0 phút thành 15 | Mắc → ĐÃ SỬA (`_svc`) | e2e "BE-12 …" |
| BE-13 | Chi phí ước tính ghi nhãn "Thực tế" | Mắc → ĐÃ SỬA (nguồn dữ liệu "Giả lập" cho đến khi có GPS/chi phí thực) | mã `finish_trip` |
| BE-14 | `order_id` sự cố không thuộc chuyến | Mắc → ĐÃ SỬA | e2e "BE-14 …" |
| BE-15 | 500 khi giờ trộn có/không múi giờ; 500 khi mật khẩu >72 byte | Mắc → ĐÃ SỬA (không múi giờ = UTC+7; mật khẩu dài bị từ chối; `DataError` → 422) | e2e "BE-15 …" |
| BE-16 | Không khóa phiên bản thư viện | Mắc → ĐÃ SỬA (cận trên trong requirements.txt + requirements.lock) | tệp |
| BE-19 | Trùng mã đơn/chuyến khi đồng thời | Mắc → ĐÃ SỬA (khóa tư vấn theo giao dịch) | e2e "BE-19 …" |
| FE-10 | Phản hồi cũ ghi đè phản hồi mới trong `useApi` | Mắc → ĐÃ SỬA | `ui.jsx` |
| FE-02, FE-03, BE-08, BE-21 | Điều hướng theo quyền; trạng thái lỗi/đang tải; khóa mặc định; phân trang | Không mắc / đã xử lý ở G1–G5 | mã |

## Chưa xử lý (ghi nhận, đưa vào G6)
BE-05, 06, 07, 10, 11, 18, 20; FE-17; các mục CSDL (lịch sử R3/R6 của đơn mẫu, nhiều kết quả xác nhận trong một lần chạy); TOP-12 (đồng bộ README). Chưa có khung migration: CSDL đã tạo từ bản cũ cần `--reset-db` để nhận bảng chuyển trạng thái mới.

