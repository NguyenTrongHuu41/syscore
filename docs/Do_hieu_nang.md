# Kết quả đo hiệu năng

- Máy đo: Windows-11-10.0.26300-SP0 · CPU 12 luồng logic · Python 3.15.2 · PostgreSQL nhúng, cùng máy với server.
- Số đơn giả lập: 10000. 10 luồng đọc dùng chung tài khoản, 40 yêu cầu mỗi API. Không đo ghi đồng thời.
- Ngưỡng: NFR-001 p95 ≤ 2000 ms; NFR-002 ≤ 3000 ms; NFR-003 ≤ 10000 ms.

| API | NFR | p50 (ms) | p95 (ms) | max (ms) | lỗi | Kết luận |
|---|---|---|---|---|---|---|
| /orders?page=1&page_size=25&sort_by=weight | NFR-001/007 | 650 | 798 | 952 | 0 | ĐẠT |
| /orders?page=1&page_size=25&q=Hà+Nội | NFR-002 | 722 | 1838 | 1963 | 0 | ĐẠT |
| /orders?page=3&status=Chờ+phân+công | NFR-002 | 636 | 736 | 755 | 0 | ĐẠT |
| /trips?page=1 | NFR-001 | 160 | 182 | 190 | 0 | ĐẠT |
| /dashboard | NFR-003 | 190 | 221 | 273 | 0 | ĐẠT |
| /reports/trips | NFR-003 | 130 | 195 | 233 | 0 | ĐẠT |
| /lookups | NFR-001 | 145 | 196 | 218 | 0 | ĐẠT |

Lưu ý trung thực: đo trên một máy, không có độ trễ mạng, không có TLS/proxy; chỉ là bằng chứng sơ bộ. Cần đo lại trên hạ tầng triển khai thật.
