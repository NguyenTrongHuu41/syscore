-- 05_seed_demo.sql — dữ liệu mẫu cho bản demo (mật khẩu mọi tài khoản: Demo@123)
INSERT INTO Roles(role_code,role_name,requires_mfa) VALUES
('DP','Nhân viên điều phối',false),('QLVT','Quản lý vận tải',true),('KD','Nhân viên kinh doanh',false),
('FLEET','Nhân viên quản lý đội xe',false),('KT','Nhân viên kế toán',false),('BGD','Ban giám đốc',false),
('ADMIN','Quản trị hệ thống',true),('TX','Tài xế / NV giao nhận',false);
-- function_code: orders, trips, planning, fleet, finance, reports, admin, driver_ops
INSERT INTO Role_Permissions(role_id,function_code,can_view,can_add,can_edit,can_delete,can_approve,can_export,data_scope)
SELECT r.role_id,f.fc,f.v,f.a,f.e,f.d,f.ap,f.ex,'Toàn bộ' FROM Roles r JOIN (VALUES
('DP','orders',true,true,true,false,false,false),('DP','trips',true,true,true,false,false,false),('DP','planning',true,true,true,false,false,false),('DP','fleet',true,false,false,false,false,false),('DP','finance',true,false,false,false,false,false),('DP','reports',true,false,false,false,false,true),
('QLVT','orders',true,true,true,true,true,false),('QLVT','trips',true,true,true,true,true,false),('QLVT','planning',true,true,true,false,true,false),('QLVT','fleet',true,true,true,false,false,false),('QLVT','finance',true,false,false,false,true,true),('QLVT','reports',true,false,false,false,false,true),
('KD','orders',true,true,true,false,false,false),('KD','trips',true,false,false,false,false,false),
('FLEET','fleet',true,true,true,false,false,false),('FLEET','trips',true,false,false,false,false,false),
('KT','finance',true,true,true,false,false,true),('KT','trips',true,false,false,false,false,false),('KT','reports',true,false,false,false,false,true),('KT','orders',true,false,false,false,false,false),
('BGD','reports',true,false,false,false,false,true),('BGD','finance',true,false,false,false,false,true),('BGD','trips',true,false,false,false,false,false),('BGD','orders',true,false,false,false,false,false),('BGD','planning',true,false,false,false,false,false),
('ADMIN','admin',true,true,true,true,true,true),('ADMIN','fleet',true,true,true,true,false,false),
('TX','driver_ops',true,true,true,false,false,false)
) AS f(rc,fc,v,a,e,d,ap,ex) ON f.rc=r.role_code;
INSERT INTO Users(username,password_hash,full_name,role_id,status,created_at,mfa_enabled) SELECT u.n,'$2b$10$G9lqetDXru/90qTVEB5kXOSCfji0RydEeNDIYdUdLRAdulSfdF2dS',u.fn,r.role_id,'active',now(),false FROM (VALUES
('dieuphoi','Nguyễn Minh Anh','DP'),('quanly','Trần Quốc Bảo','QLVT'),('kinhdoanh','Lê Thu Hà','KD'),('doixe','Phạm Văn Tuấn','FLEET'),
('ketoan','Hoàng Mai Lan','KT'),('giamdoc','Vũ Đức Long','BGD'),('admin','Quản trị hệ thống','ADMIN'),('taixe1','Đỗ Văn Hùng','TX'),('taixe2','Bùi Quang Huy','TX')
) u(n,fn,rc) JOIN Roles r ON r.role_code=u.rc;
INSERT INTO License_Classes VALUES('B2',1,'Hạng B2'),('C',2,'Hạng C'),('D',3,'Hạng D'),('E',4,'Hạng E'),('FC',5,'Hạng FC (đầu kéo)');
INSERT INTO Vehicle_Types(code,name,min_license_class) VALUES('T2','Xe tải 2 tấn','B2'),('T5','Xe tải 5 tấn','C'),('T10','Xe tải 10 tấn','C'),('CTN','Xe container','FC');
INSERT INTO Capabilities VALUES('LANH','Thùng lạnh'),('NANG','Thiết bị nâng hạ');
INSERT INTO Cargo_Types(code,name,special_handling,required_capability_code) VALUES('GEN','Hàng tổng hợp',false,NULL),('FMCG','Hàng tiêu dùng nhanh',false,NULL),('FURN','Nội thất',true,NULL),('COLD','Hàng lạnh',true,'LANH'),('MACH','Máy móc',true,'NANG');
INSERT INTO Customers(name,customer_type,phone,email,address,tax_code,created_at) VALUES
('Công ty CP Thực phẩm Hà Thành','Doanh nghiệp','0243 111 2233','kinhdoanh@hathanh.vn','12 Phố Huế, Hai Bà Trưng, Hà Nội','0101234567',now()),
('Công ty TNHH Nội thất Đà Nẵng Xanh','Doanh nghiệp','0236 222 3344','info@noithatdnx.vn','88 Nguyễn Văn Linh, Đà Nẵng','0401234567',now()),
('Công ty CP Cơ khí Vinh Phát','Doanh nghiệp','0238 333 4455','sales@vinhphat.vn','KCN Bắc Vinh, Nghệ An','2901234567',now()),
('Siêu thị Bình An','Doanh nghiệp','0225 444 5566','mua@binhan.vn','55 Lạch Tray, Hải Phòng','0201234567',now()),
('Công ty TNHH Dược Huế','Doanh nghiệp','0234 555 6677','duoc@hue.vn','7 Hùng Vương, Huế','3301234567',now()),
('Công ty CP Gốm sứ Bát Tràng','Doanh nghiệp','0243 666 7788','gom@battrang.vn','Bát Tràng, Gia Lâm, Hà Nội','0102345678',now());
INSERT INTO Locations(address,province,location_type,customer_id,latitude,longitude,contact_name,contact_phone) VALUES
('Kho Long Biên, Hà Nội','Hà Nội','Kho',NULL,21.0495,105.8890,'Thủ kho Long Biên','0243 700 0001'),
('Kho Phố Huế, Hà Nội','Hà Nội','Khách hàng',1,21.0170,105.8530,'Anh Sơn','0243 111 2233'),
('Làng gốm Bát Tràng, Hà Nội','Hà Nội','Khách hàng',6,20.9760,105.9140,'Chị Hoa','0243 666 7788'),
('Kho Lạch Tray, Hải Phòng','Hải Phòng','Khách hàng',4,20.8350,106.6850,'Anh Dũng','0225 444 5566'),
('KCN Bắc Vinh, Nghệ An','Nghệ An','Khách hàng',3,18.7300,105.6800,'Anh Cường','0238 333 4455'),
('Kho Hùng Vương, Huế','Thừa Thiên Huế','Khách hàng',5,16.4630,107.5860,'Chị Lan','0234 555 6677'),
('Showroom Nguyễn Văn Linh, Đà Nẵng','Đà Nẵng','Khách hàng',2,16.0600,108.2150,'Anh Tâm','0236 222 3344'),
('Kho Hòa Khánh, Đà Nẵng','Đà Nẵng','Kho',NULL,16.0850,108.1500,'Thủ kho Hòa Khánh','0236 700 0002'),
('Kho Ninh Bình','Ninh Bình','Kho',NULL,20.2500,105.9750,'Thủ kho Ninh Bình','0229 700 0003'),
('Kho Thanh Hóa','Thanh Hóa','Kho',NULL,19.8070,105.7760,'Thủ kho Thanh Hóa','0237 700 0004'),
('Kho Hà Tĩnh','Hà Tĩnh','Kho',NULL,18.3430,105.9050,'Thủ kho Hà Tĩnh','0239 700 0005');
INSERT INTO Vehicles(vehicle_code,plate_no,vehicle_type_id,max_payload_kg,cargo_volume_m3,box_length_m,box_width_m,box_height_m,fuel_norm_l_per_100km,cost_per_km,status,created_at) VALUES
('XE01','29C-123.45',2,5000,28,6.2,2.3,2.3,18,2500,'Sẵn sàng',now()),
('XE02','29H-678.90',3,10000,45,7.5,2.4,2.5,26,3200,'Sẵn sàng',now()),
('XE03','30E-246.80',2,5000,26,6.0,2.3,2.2,17,2400,'Sẵn sàng',now()),
('XE04','43C-135.79',1,2000,12,4.2,2.0,2.0,11,1600,'Sẵn sàng',now());
INSERT INTO Vehicle_Capabilities VALUES(3,'LANH'),(2,'NANG');
INSERT INTO Drivers(driver_code,user_id,full_name,phone,license_no,license_no_hash,license_class,license_expiry,status,created_at) VALUES
('TX01',(SELECT user_id FROM Users WHERE username='taixe1'),'Đỗ Văn Hùng','0912 000 111','790123456','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1','C','2031-06-30','Sẵn sàng',now()),
('TX02',(SELECT user_id FROM Users WHERE username='taixe2'),'Bùi Quang Huy','0912 000 222','790123457','bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2','C','2030-12-31','Sẵn sàng',now()),
('TX03',NULL,'Lê Văn Nam','0912 000 333','790123458','ccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc3','C','2029-03-31','Sẵn sàng',now()),
('TX04',NULL,'Nguyễn Thị Hạnh','0912 000 444','790123459','ddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd4','B2','2030-08-31','Sẵn sàng',now());
INSERT INTO Cost_Categories(code,name,is_direct) VALUES('FUEL','Nhiên liệu',true),('WEAR','Hao mòn và bảo dưỡng xe',true),('DRV','Lương tài xế theo giờ',true),('TOLL','Phí cầu đường',true),('LOAD','Bốc dỡ',true),('WAIT','Phí chờ',true),('OTHER','Chi phí khác',false);
INSERT INTO Cost_Parameters(category_id,unit_price,unit,valid_from) VALUES(1,24000,'lít','2026-01-01'),(2,1,'hệ số',  '2026-01-01'),(3,65000,'giờ','2026-01-01');
-- Đơn hàng chờ phân công (cửa sổ thời gian tương đối so với thời điểm nạp)
INSERT INTO Orders(order_code,customer_id,cargo_type_id,cargo_name,quantity,weight_kg,volume_m3,pickup_location_id,delivery_location_id,pickup_from,pickup_to,delivery_from,delivery_to,freight_price,priority,source_channel,received_by,received_at,status,updated_at) VALUES
('DH-0001',1,2,'Thực phẩm đóng gói',120,2800,14,2,7,now()+interval '1 day',now()+interval '1 day 4 hours',now()+interval '1 day 12 hours',now()+interval '3 days',9800000,3,'Điện thoại',1,now(),'Chờ phân công',now()),
('DH-0002',6,3,'Gốm sứ trang trí',60,1500,9,3,6,now()+interval '1 day',now()+interval '1 day 5 hours',now()+interval '1 day 14 hours',now()+interval '3 days',7200000,3,'Email',1,now(),'Chờ phân công',now()),
('DH-0003',2,3,'Bàn ghế showroom',40,2200,16,7,2,now()+interval '1 day 18 hours',now()+interval '4 days',now()+interval '2 days',now()+interval '5 days',11500000,4,'Điện thoại',1,now(),'Chờ phân công',now()),
('DH-0004',5,2,'Dược phẩm thông thường',80,900,5,6,4,now()+interval '1 day 16 hours',now()+interval '4 days',now()+interval '2 days',now()+interval '5 days',8600000,4,'Email',1,now(),'Chờ phân công',now()),
('DH-0005',3,5,'Máy gia công cơ khí',6,3600,10,5,3,now()+interval '1 day 12 hours',now()+interval '4 days',now()+interval '2 days',now()+interval '5 days',6900000,3,'Cổng đặt hàng',1,now(),'Chờ phân công',now()),
('DH-0006',4,2,'Hàng tiêu dùng siêu thị',200,3100,18,4,5,now()+interval '1 day',now()+interval '3 days',now()+interval '2 days',now()+interval '5 days',7400000,3,'Điện thoại',1,now(),'Chờ phân công',now()),
('DH-0007',2,3,'Nội thất đóng thùng',55,1900,13,8,3,now()+interval '1 day 20 hours',now()+interval '4 days',now()+interval '2 days',now()+interval '5 days',10200000,5,'Email',1,now(),'Chờ phân công',now()),
('DH-0008',3,1,'Phụ tùng thay thế',90,1100,6,5,1,now()+interval '1 day 10 hours',now()+interval '4 days',now()+interval '2 days',now()+interval '5 days',4300000,2,'Điện thoại',1,now(),'Chờ phân công',now()),
('DH-0009',5,2,'Vật tư y tế',70,600,4,6,3,now()+interval '1 day 14 hours',now()+interval '4 days',now()+interval '2 days',now()+interval '5 days',5200000,3,'Email',1,now(),'Chờ phân công',now()),
('DH-0010',1,2,'Thực phẩm khô',150,4200,22,2,8,now()+interval '1 day',now()+interval '1 day 6 hours',now()+interval '1 day 15 hours',now()+interval '3 days',12600000,2,'Điện thoại',1,now(),'Chờ phân công',now());

INSERT INTO Report_Templates(code,name,description,period_type) VALUES
('RPT-DAY','Báo cáo vận hành ngày','Số chuyến, đơn, quãng đường, tải trọng và giao đúng hẹn trong ngày','Ngày'),
('RPT-MONTH','Kết quả kinh doanh tháng','Doanh thu, chi phí, lợi nhuận và biên lợi nhuận theo tháng','Tháng'),
('RPT-BACKHAUL','Hiệu quả khai thác chiều về','Chuyến, lợi nhuận và km rỗng tiết kiệm của chiều về','Tháng');
INSERT INTO Report_Template_Indicators(template_id,indicator_code,display_order)
SELECT t.template_id,i.c,i.o FROM Report_Templates t JOIN (VALUES
('RPT-DAY','TRIPS',1),('RPT-DAY','TRIPS_DONE',2),('RPT-DAY','ORDERS',3),('RPT-DAY','KM',4),('RPT-DAY','LOAD_UTIL',5),('RPT-DAY','ON_TIME',6),
('RPT-MONTH','TRIPS_DONE',1),('RPT-MONTH','REVENUE',2),('RPT-MONTH','COST',3),('RPT-MONTH','PROFIT',4),('RPT-MONTH','MARGIN',5),('RPT-MONTH','REV_PER_KM',6),('RPT-MONTH','COST_PER_KM',7),('RPT-MONTH','COST_VARIANCE',8),
('RPT-BACKHAUL','BACKHAUL_TRIPS',1),('RPT-BACKHAUL','BACKHAUL_PROFIT',2),('RPT-BACKHAUL','EMPTY_KM_SAVED',3),('RPT-BACKHAUL','LOAD_UTIL',4)
) AS i(tc,c,o) ON i.tc=t.code;
