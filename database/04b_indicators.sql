-- 04b_indicators.sql — danh mục chỉ tiêu báo cáo (dùng chung mọi khách hàng; cách tính ở backend/app/reports.py)
INSERT INTO Indicator_Catalog(indicator_code,name,unit,description) VALUES
('TRIPS','Số chuyến','chuyến','Số chuyến không bị hủy trong kỳ'),
('TRIPS_DONE','Số chuyến hoàn thành','chuyến','Chuyến ở trạng thái Hoàn thành'),
('ORDERS','Số đơn vận chuyển','đơn','Tổng số đơn gắn với các chuyến'),
('KM','Quãng đường kế hoạch','km','Tổng quãng đường kế hoạch của các chuyến'),
('LOAD_UTIL','Tỷ lệ lấp đầy tải trọng','%','Trung bình khối lượng hàng / tải trọng xe'),
('ON_TIME','Tỷ lệ giao đúng hẹn','%','Số điểm giao đến trước hạn / số điểm giao đã đến'),
('REVENUE','Doanh thu thực tế','VND','Tổng doanh thu thực nhận của chuyến hoàn thành'),
('COST','Chi phí thực tế','VND','Tổng chi phí thực tế của chuyến hoàn thành'),
('PROFIT','Lợi nhuận đóng góp','VND','Doanh thu trừ chi phí thực tế'),
('MARGIN','Biên lợi nhuận','%','Lợi nhuận / doanh thu'),
('REV_PER_KM','Doanh thu trên km','VND/km','Doanh thu thực tế / quãng đường chuyến hoàn thành'),
('COST_PER_KM','Chi phí trên km','VND/km','Chi phí thực tế / quãng đường chuyến hoàn thành'),
('PLAN_PROFIT','Lợi nhuận dự kiến','VND','Lợi nhuận theo kế hoạch'),
('COST_VARIANCE','Chênh lệch chi phí','VND','Chi phí thực tế trừ chi phí dự kiến (chuyến có đủ hai số liệu)'),
('BACKHAUL_TRIPS','Số chuyến chiều về','chuyến','Chuyến chiều về không bị hủy'),
('BACKHAUL_PROFIT','Lợi nhuận chiều về','VND','Lợi nhuận thực tế của chuyến chiều về'),
('EMPTY_KM_SAVED','Km chạy rỗng tiết kiệm','km','Tổng km rỗng giảm nhờ ghép đơn chiều về đã xác nhận');
