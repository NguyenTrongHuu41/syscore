-- Mặc định cho tenant mới (chạy sau 04_seed_system_settings.sql, với app.tenant_id đã đặt)
INSERT INTO Vehicle_Types(code,name,min_license_class) VALUES('T2','Xe tải 2 tấn','B2'),('T5','Xe tải 5 tấn','C'),('T10','Xe tải 10 tấn','C'),('CTN','Xe container','FC');
INSERT INTO Cargo_Types(code,name,special_handling,required_capability_code) VALUES('GEN','Hàng tổng hợp',false,NULL),('FMCG','Hàng tiêu dùng nhanh',false,NULL);
INSERT INTO Cost_Categories(code,name,is_direct) VALUES('FUEL','Nhiên liệu',true),('WEAR','Hao mòn và bảo dưỡng xe',true),('DRV','Lương tài xế theo giờ',true),('TOLL','Phí cầu đường',true),('LOAD','Bốc dỡ',true),('WAIT','Phí chờ',true),('OTHER','Chi phí khác',false);
INSERT INTO Cost_Parameters(category_id,unit_price,unit,valid_from)
SELECT category_id,CASE code WHEN 'FUEL' THEN 24000 WHEN 'WEAR' THEN 1 ELSE 65000 END,CASE code WHEN 'FUEL' THEN 'lít' WHEN 'WEAR' THEN 'hệ số' ELSE 'giờ' END,'2026-01-01' FROM Cost_Categories WHERE code IN ('FUEL','WEAR','DRV') AND tenant_id=app_tenant();
UPDATE System_Settings SET setting_value='1' WHERE setting_key IN ('mfa_enforce','stepup_enforce') AND tenant_id=app_tenant();

INSERT INTO Report_Templates(code,name,description,period_type) VALUES
('RPT-DAY','Báo cáo vận hành ngày','Số chuyến, đơn, quãng đường, tải trọng và giao đúng hẹn trong ngày','Ngày'),
('RPT-MONTH','Kết quả kinh doanh tháng','Doanh thu, chi phí, lợi nhuận và biên lợi nhuận theo tháng','Tháng'),
('RPT-BACKHAUL','Hiệu quả khai thác chiều về','Chuyến, lợi nhuận và km rỗng tiết kiệm của chiều về','Tháng');
INSERT INTO Report_Template_Indicators(template_id,indicator_code,display_order)
SELECT t.template_id,i.c,i.o FROM Report_Templates t JOIN (VALUES
('RPT-DAY','TRIPS',1),('RPT-DAY','TRIPS_DONE',2),('RPT-DAY','ORDERS',3),('RPT-DAY','KM',4),('RPT-DAY','LOAD_UTIL',5),('RPT-DAY','ON_TIME',6),
('RPT-MONTH','TRIPS_DONE',1),('RPT-MONTH','REVENUE',2),('RPT-MONTH','COST',3),('RPT-MONTH','PROFIT',4),('RPT-MONTH','MARGIN',5),('RPT-MONTH','REV_PER_KM',6),('RPT-MONTH','COST_PER_KM',7),('RPT-MONTH','COST_VARIANCE',8),
('RPT-BACKHAUL','BACKHAUL_TRIPS',1),('RPT-BACKHAUL','BACKHAUL_PROFIT',2),('RPT-BACKHAUL','EMPTY_KM_SAVED',3),('RPT-BACKHAUL','LOAD_UTIL',4)
) AS i(tc,c,o) ON i.tc=t.code WHERE t.tenant_id=app_tenant();
