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
INSERT INTO License_Classes VALUES('B2',1,'Hạng B2'),('C',2,'Hạng C'),('D',3,'Hạng D'),('E',4,'Hạng E'),('FC',5,'Hạng FC (đầu kéo)');
INSERT INTO Capabilities VALUES('LANH','Thùng lạnh'),('NANG','Thiết bị nâng hạ');
