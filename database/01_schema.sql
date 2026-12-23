-- Lược đồ PostgreSQL — Hệ thống quản lý vận tải & tối ưu khai thác chiều về
-- Sinh tự động từ erdmodel.py (56 bảng). UTF-8, PostgreSQL 14+.

SET client_encoding = 'UTF8';

-- [Bảo mật & phân quyền] Vai trò người dùng  (nguồn: NFR-028, NFR-029, NFR-053)
CREATE TABLE Roles (
  role_id BIGINT GENERATED ALWAYS AS IDENTITY,
  role_code VARCHAR(30) NOT NULL UNIQUE,
  role_name VARCHAR(100) NOT NULL,
  requires_mfa BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (role_id)
);
COMMENT ON COLUMN Roles.role_id IS 'Mã vai trò';
COMMENT ON COLUMN Roles.role_code IS 'Mã vai trò (DP, FLEET, ...)';
COMMENT ON COLUMN Roles.role_name IS 'Tên vai trò';
COMMENT ON COLUMN Roles.requires_mfa IS 'Vai trò đặc quyền: bắt buộc MFA khi đăng nhập (NFR-028)';
COMMENT ON TABLE Roles IS 'Vai trò người dùng';

-- [Bảo mật & phân quyền] Quyền xem/thêm/sửa/xóa theo vai trò và chức năng  (nguồn: NFR-029, 030, 036, 053, 054)
CREATE TABLE Role_Permissions (
  role_id BIGINT NOT NULL,
  function_code VARCHAR(30) NOT NULL,
  can_view BOOLEAN NOT NULL,
  can_add BOOLEAN NOT NULL,
  can_edit BOOLEAN NOT NULL,
  can_delete BOOLEAN NOT NULL,
  can_approve BOOLEAN NOT NULL DEFAULT FALSE,
  can_export BOOLEAN NOT NULL DEFAULT FALSE,
  data_scope VARCHAR(10) NOT NULL DEFAULT 'Đơn vị' CONSTRAINT ck_role_permissions_data_scope CHECK (data_scope IN ('Toàn bộ','Đơn vị','Cá nhân')),
  PRIMARY KEY (role_id, function_code),
  FOREIGN KEY (role_id) REFERENCES Roles(role_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Role_Permissions.role_id IS 'Vai trò';
COMMENT ON COLUMN Role_Permissions.function_code IS 'Mã chức năng/nhóm UC';
COMMENT ON COLUMN Role_Permissions.can_view IS 'Quyền xem';
COMMENT ON COLUMN Role_Permissions.can_add IS 'Quyền thêm';
COMMENT ON COLUMN Role_Permissions.can_edit IS 'Quyền sửa';
COMMENT ON COLUMN Role_Permissions.can_delete IS 'Quyền xóa';
COMMENT ON COLUMN Role_Permissions.can_approve IS 'Quyền phê duyệt/xác nhận phương án (tách khỏi xem/sửa — NFR-054)';
COMMENT ON COLUMN Role_Permissions.can_export IS 'Quyền xuất/tải báo cáo (tách khỏi xem/sửa — NFR-054)';
COMMENT ON COLUMN Role_Permissions.data_scope IS 'Phạm vi dữ liệu của vai trò với chức năng này (NFR-053)';
COMMENT ON TABLE Role_Permissions IS 'Quyền xem/thêm/sửa/xóa theo vai trò và chức năng';

-- [Bảo mật & phân quyền] Đơn vị tổ chức (phạm vi dữ liệu mà người dùng được xem/thao tác)  (nguồn: NFR-053)
CREATE TABLE Org_Units (
  org_unit_id BIGINT GENERATED ALWAYS AS IDENTITY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  parent_org_unit_id BIGINT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  PRIMARY KEY (org_unit_id),
  CONSTRAINT ck_org_units_t1 CHECK (parent_org_unit_id IS NULL OR parent_org_unit_id<>org_unit_id),
  FOREIGN KEY (parent_org_unit_id) REFERENCES Org_Units(org_unit_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Org_Units.org_unit_id IS 'Mã đơn vị';
COMMENT ON COLUMN Org_Units.code IS 'Mã đơn vị';
COMMENT ON COLUMN Org_Units.name IS 'Tên đơn vị';
COMMENT ON COLUMN Org_Units.parent_org_unit_id IS 'Đơn vị cấp trên';
COMMENT ON COLUMN Org_Units.is_active IS 'Còn sử dụng';
COMMENT ON TABLE Org_Units IS 'Đơn vị tổ chức (phạm vi dữ liệu mà người dùng được xem/thao tác)';

-- [Bảo mật & phân quyền] Tài khoản người dùng nội bộ  (nguồn: NFR-028, 031, 032, 044, 045, 046, 053, 056)
CREATE TABLE Users (
  user_id BIGINT GENERATED ALWAYS AS IDENTITY,
  username VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  role_id BIGINT NOT NULL,
  status VARCHAR(10) NOT NULL CONSTRAINT ck_users_status CHECK (status IN ('active','locked','disabled')),
  failed_login_count INT NOT NULL DEFAULT 0,
  locked_until TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL,
  org_unit_id BIGINT,
  mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
  password_changed_at TIMESTAMPTZ,
  last_login_at TIMESTAMPTZ,
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_users_version CHECK (version>=1),
  PRIMARY KEY (user_id),
  FOREIGN KEY (role_id) REFERENCES Roles(role_id) ON DELETE RESTRICT,
  FOREIGN KEY (org_unit_id) REFERENCES Org_Units(org_unit_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Users.user_id IS 'Mã người dùng';
COMMENT ON COLUMN Users.username IS 'Tên đăng nhập';
COMMENT ON COLUMN Users.password_hash IS 'Mật khẩu băm';
COMMENT ON COLUMN Users.full_name IS 'Họ tên';
COMMENT ON COLUMN Users.role_id IS 'Vai trò';
COMMENT ON COLUMN Users.status IS 'Trạng thái';
COMMENT ON COLUMN Users.failed_login_count IS 'Số lần sai mật khẩu liên tiếp';
COMMENT ON COLUMN Users.locked_until IS 'Khóa đến thời điểm';
COMMENT ON COLUMN Users.created_at IS 'Ngày tạo';
COMMENT ON COLUMN Users.org_unit_id IS 'Đơn vị trực thuộc (xác định phạm vi dữ liệu)';
COMMENT ON COLUMN Users.mfa_enabled IS 'Đã đăng ký yếu tố xác thực thứ hai';
COMMENT ON COLUMN Users.must_change_password IS 'Bắt buộc đổi mật khẩu ở lần đăng nhập kế (sau đặt lại)';
COMMENT ON COLUMN Users.password_changed_at IS 'Lần đổi mật khẩu gần nhất';
COMMENT ON COLUMN Users.last_login_at IS 'Lần đăng nhập thành công gần nhất';
COMMENT ON COLUMN Users.version IS 'Số phiên bản bản ghi (khóa lạc quan)';
COMMENT ON TABLE Users IS 'Tài khoản người dùng nội bộ';

-- [Bảo mật & phân quyền] Phiên xác thực lại cho thao tác quan trọng (dùng một lần)  (nguồn: NFR-028, NFR-054; UC-008)
CREATE TABLE Step_Up_Verifications (
  verification_id BIGINT GENERATED ALWAYS AS IDENTITY,
  user_id BIGINT NOT NULL,
  action_code VARCHAR(40) NOT NULL,
  entity_name VARCHAR(50),
  entity_pk VARCHAR(50),
  result VARCHAR(10) NOT NULL CONSTRAINT ck_step_up_verifications_result CHECK (result IN ('Đạt','Không đạt')),
  verified_at TIMESTAMPTZ NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  consumed_at TIMESTAMPTZ,
  PRIMARY KEY (verification_id),
  CONSTRAINT ck_step_up_verifications_t1 CHECK (expires_at>verified_at),
  CONSTRAINT ck_step_up_verifications_t2 CHECK (consumed_at IS NULL OR result='Đạt'),
  FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Step_Up_Verifications.verification_id IS 'Mã xác thực lại';
COMMENT ON COLUMN Step_Up_Verifications.user_id IS 'Người xác thực';
COMMENT ON COLUMN Step_Up_Verifications.action_code IS 'Thao tác quan trọng cần xác thực (xóa/sửa dữ liệu gốc, xác nhận phương án, xuất báo cáo, sao lưu…)';
COMMENT ON COLUMN Step_Up_Verifications.entity_name IS 'Bảng đối tượng thao tác';
COMMENT ON COLUMN Step_Up_Verifications.entity_pk IS 'Khóa bản ghi đối tượng';
COMMENT ON COLUMN Step_Up_Verifications.result IS 'Kết quả';
COMMENT ON COLUMN Step_Up_Verifications.verified_at IS 'Thời điểm xác thực';
COMMENT ON COLUMN Step_Up_Verifications.expires_at IS 'Hết hiệu lực lúc';
COMMENT ON COLUMN Step_Up_Verifications.consumed_at IS 'Đã dùng cho thao tác lúc (một lần)';
COMMENT ON TABLE Step_Up_Verifications IS 'Phiên xác thực lại cho thao tác quan trọng (dùng một lần)';

-- [Bảo mật & phân quyền] Nhật ký thao tác quan trọng (truy vết)  (nguồn: NFR-031, 050; FR-009)
CREATE TABLE Audit_Logs (
  log_id BIGINT GENERATED ALWAYS AS IDENTITY,
  user_id BIGINT,
  action_type VARCHAR(20) NOT NULL CONSTRAINT ck_audit_logs_action_type CHECK (action_type IN ('login','logout','create','update','delete','status_change','export','approve','config','backup','restore','mfa','unlock')),
  entity_name VARCHAR(50) NOT NULL,
  entity_pk VARCHAR(50) NOT NULL,
  old_values TEXT,
  new_values TEXT,
  logged_at TIMESTAMPTZ NOT NULL,
  ip_address VARCHAR(45),
  verification_id BIGINT,
  PRIMARY KEY (log_id),
  FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (verification_id) REFERENCES Step_Up_Verifications(verification_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Audit_Logs.log_id IS 'Mã nhật ký';
COMMENT ON COLUMN Audit_Logs.user_id IS 'Người thực hiện (NULL = hệ thống/job tự động/khách tự đặt)';
COMMENT ON COLUMN Audit_Logs.action_type IS 'Loại thao tác';
COMMENT ON COLUMN Audit_Logs.entity_name IS 'Bảng bị tác động';
COMMENT ON COLUMN Audit_Logs.entity_pk IS 'Khóa bản ghi bị tác động';
COMMENT ON COLUMN Audit_Logs.old_values IS 'Giá trị cũ (JSON)';
COMMENT ON COLUMN Audit_Logs.new_values IS 'Giá trị mới (JSON)';
COMMENT ON COLUMN Audit_Logs.logged_at IS 'Thời điểm';
COMMENT ON COLUMN Audit_Logs.ip_address IS 'Địa chỉ IP nguồn thao tác';
COMMENT ON COLUMN Audit_Logs.verification_id IS 'Phiên xác thực lại đã dùng (thao tác quan trọng)';
COMMENT ON TABLE Audit_Logs IS 'Nhật ký thao tác quan trọng (truy vết)';

-- [Bảo mật & phân quyền] Yếu tố xác thực thứ hai của người dùng (MFA)  (nguồn: NFR-028, NFR-055; UC-007)
CREATE TABLE User_Mfa_Factors (
  factor_id BIGINT GENERATED ALWAYS AS IDENTITY,
  user_id BIGINT NOT NULL,
  factor_type VARCHAR(12) NOT NULL CONSTRAINT ck_user_mfa_factors_factor_type CHECK (factor_type IN ('TOTP','OTP email','OTP SMS')),
  secret_enc VARCHAR(255) NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  enrolled_at TIMESTAMPTZ NOT NULL,
  last_used_at TIMESTAMPTZ,
  PRIMARY KEY (factor_id),
  FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN User_Mfa_Factors.factor_id IS 'Mã yếu tố';
COMMENT ON COLUMN User_Mfa_Factors.user_id IS 'Người dùng';
COMMENT ON COLUMN User_Mfa_Factors.factor_type IS 'Loại yếu tố';
COMMENT ON COLUMN User_Mfa_Factors.secret_enc IS 'Bí mật/đích nhận OTP — mã hóa ở tầng ứng dụng';
COMMENT ON COLUMN User_Mfa_Factors.is_active IS 'Đang hiệu lực';
COMMENT ON COLUMN User_Mfa_Factors.enrolled_at IS 'Đăng ký lúc';
COMMENT ON COLUMN User_Mfa_Factors.last_used_at IS 'Dùng gần nhất';
COMMENT ON TABLE User_Mfa_Factors IS 'Yếu tố xác thực thứ hai của người dùng (MFA)';

-- [Danh mục & tài nguyên] Khách hàng  (nguồn: FR-001..006)
CREATE TABLE Customers (
  customer_id BIGINT GENERATED ALWAYS AS IDENTITY,
  name VARCHAR(150) NOT NULL,
  customer_type VARCHAR(12) NOT NULL CONSTRAINT ck_customers_customer_type CHECK (customer_type IN ('Cá nhân','Doanh nghiệp')),
  phone VARCHAR(255) NOT NULL,
  email VARCHAR(255),
  address VARCHAR(255) NOT NULL,
  tax_code VARCHAR(20) UNIQUE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_customers_version CHECK (version>=1),
  PRIMARY KEY (customer_id)
);
COMMENT ON COLUMN Customers.customer_id IS 'Mã khách hàng';
COMMENT ON COLUMN Customers.name IS 'Tên khách hàng';
COMMENT ON COLUMN Customers.customer_type IS 'Cá nhân / doanh nghiệp';
COMMENT ON COLUMN Customers.phone IS 'Điện thoại (mã hóa)';
COMMENT ON COLUMN Customers.email IS 'Email (mã hóa)';
COMMENT ON COLUMN Customers.address IS 'Địa chỉ';
COMMENT ON COLUMN Customers.tax_code IS 'Mã số thuế';
COMMENT ON COLUMN Customers.is_active IS 'Còn giao dịch';
COMMENT ON COLUMN Customers.created_at IS 'Ngày tạo';
COMMENT ON COLUMN Customers.updated_at IS 'Cập nhật lần cuối';
COMMENT ON COLUMN Customers.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Customers IS 'Khách hàng';

-- [Danh mục & tài nguyên] Địa điểm (địa chỉ + tọa độ) dùng chung  (nguồn: FR-034, FR-035)
CREATE TABLE Locations (
  location_id BIGINT GENERATED ALWAYS AS IDENTITY,
  address VARCHAR(255) NOT NULL,
  province VARCHAR(60) NOT NULL,
  location_type VARCHAR(14) NOT NULL DEFAULT 'Khác' CONSTRAINT ck_locations_location_type CHECK (location_type IN ('Kho','Khách hàng','Bãi nghỉ','Khác')),
  customer_id BIGINT,
  contact_name VARCHAR(100),
  contact_phone VARCHAR(255),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  latitude NUMERIC(9,6) CONSTRAINT ck_locations_latitude CHECK (latitude BETWEEN -90 AND 90),
  longitude NUMERIC(9,6) CONSTRAINT ck_locations_longitude CHECK (longitude BETWEEN -180 AND 180),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_locations_version CHECK (version>=1),
  PRIMARY KEY (location_id),
  UNIQUE (address, province),
  FOREIGN KEY (customer_id) REFERENCES Customers(customer_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Locations.location_id IS 'Mã địa điểm';
COMMENT ON COLUMN Locations.address IS 'Địa chỉ';
COMMENT ON COLUMN Locations.province IS 'Tỉnh/thành (bắt buộc, FR-002/011)';
COMMENT ON COLUMN Locations.location_type IS 'Loại điểm';
COMMENT ON COLUMN Locations.customer_id IS 'Khách hàng sở hữu điểm (nếu có)';
COMMENT ON COLUMN Locations.contact_name IS 'Người liên hệ tại điểm';
COMMENT ON COLUMN Locations.contact_phone IS 'SĐT liên hệ tại điểm (mã hóa)';
COMMENT ON COLUMN Locations.is_active IS 'Còn sử dụng';
COMMENT ON COLUMN Locations.latitude IS 'Vĩ độ';
COMMENT ON COLUMN Locations.longitude IS 'Kinh độ';
COMMENT ON COLUMN Locations.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Locations IS 'Địa điểm (địa chỉ + tọa độ) dùng chung';

-- [Danh mục & tài nguyên] Danh mục năng lực/thiết bị đặc thù của xe và yêu cầu của hàng  (nguồn: FR-014, 051, 057)
CREATE TABLE Capabilities (
  capability_code VARCHAR(20),
  name VARCHAR(60) NOT NULL,
  PRIMARY KEY (capability_code)
);
COMMENT ON COLUMN Capabilities.capability_code IS 'Mã năng lực';
COMMENT ON COLUMN Capabilities.name IS 'Tên năng lực';
COMMENT ON TABLE Capabilities IS 'Danh mục năng lực/thiết bị đặc thù của xe và yêu cầu của hàng';

-- [Danh mục & tài nguyên] Loại hàng hóa  (nguồn: FR-036, FR-056)
CREATE TABLE Cargo_Types (
  cargo_type_id BIGINT GENERATED ALWAYS AS IDENTITY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  special_handling BOOLEAN NOT NULL DEFAULT FALSE,
  required_capability_code VARCHAR(20),
  PRIMARY KEY (cargo_type_id),
  FOREIGN KEY (required_capability_code) REFERENCES Capabilities(capability_code) ON DELETE RESTRICT
);
COMMENT ON COLUMN Cargo_Types.cargo_type_id IS 'Mã loại hàng';
COMMENT ON COLUMN Cargo_Types.code IS 'Mã loại hàng';
COMMENT ON COLUMN Cargo_Types.name IS 'Tên loại hàng';
COMMENT ON COLUMN Cargo_Types.special_handling IS 'Cần xử lý đặc biệt';
COMMENT ON COLUMN Cargo_Types.required_capability_code IS 'Năng lực xe mà loại hàng yêu cầu mặc định';
COMMENT ON TABLE Cargo_Types IS 'Loại hàng hóa';

-- [Danh mục & tài nguyên] Hạng giấy phép lái xe và thứ tự (hạng cao hơn lái được hạng thấp hơn)  (nguồn: FR-020)
CREATE TABLE License_Classes (
  license_class VARCHAR(3),
  rank_no INT NOT NULL UNIQUE CONSTRAINT ck_license_classes_rank_no CHECK (rank_no>0),
  description VARCHAR(100) NOT NULL,
  PRIMARY KEY (license_class)
);
COMMENT ON COLUMN License_Classes.license_class IS 'Hạng GPLX';
COMMENT ON COLUMN License_Classes.rank_no IS 'Thứ tự năng lực (số lớn = lái được nhiều loại hơn)';
COMMENT ON COLUMN License_Classes.description IS 'Mô tả';
COMMENT ON TABLE License_Classes IS 'Hạng giấy phép lái xe và thứ tự (hạng cao hơn lái được hạng thấp hơn)';

-- [Danh mục & tài nguyên] Loại xe  (nguồn: FR-017, FR-036)
CREATE TABLE Vehicle_Types (
  vehicle_type_id BIGINT GENERATED ALWAYS AS IDENTITY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  min_license_class VARCHAR(3) NOT NULL,
  PRIMARY KEY (vehicle_type_id),
  FOREIGN KEY (min_license_class) REFERENCES License_Classes(license_class) ON DELETE RESTRICT
);
COMMENT ON COLUMN Vehicle_Types.vehicle_type_id IS 'Mã loại xe';
COMMENT ON COLUMN Vehicle_Types.code IS 'Mã loại xe';
COMMENT ON COLUMN Vehicle_Types.name IS 'Tên loại xe';
COMMENT ON COLUMN Vehicle_Types.min_license_class IS 'Hạng GPLX tối thiểu';
COMMENT ON TABLE Vehicle_Types IS 'Loại xe';

-- [Danh mục & tài nguyên] Quy tắc loại hàng được chở bởi loại xe (tương thích)  (nguồn: FR-036, FR-056 (UC-404))
CREATE TABLE Cargo_Vehicle_Rules (
  cargo_type_id BIGINT NOT NULL,
  vehicle_type_id BIGINT NOT NULL,
  PRIMARY KEY (cargo_type_id, vehicle_type_id),
  FOREIGN KEY (cargo_type_id) REFERENCES Cargo_Types(cargo_type_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_type_id) REFERENCES Vehicle_Types(vehicle_type_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Cargo_Vehicle_Rules.cargo_type_id IS 'Loại hàng';
COMMENT ON COLUMN Cargo_Vehicle_Rules.vehicle_type_id IS 'Loại xe';
COMMENT ON TABLE Cargo_Vehicle_Rules IS 'Quy tắc loại hàng được chở bởi loại xe (tương thích)';

-- [Danh mục & tài nguyên] Phương tiện  (nguồn: FR-017..024)
CREATE TABLE Vehicles (
  vehicle_id BIGINT GENERATED ALWAYS AS IDENTITY,
  vehicle_code VARCHAR(30) NOT NULL UNIQUE,
  plate_no VARCHAR(15) NOT NULL UNIQUE,
  vehicle_type_id BIGINT NOT NULL,
  max_payload_kg NUMERIC(10,2) NOT NULL CONSTRAINT ck_vehicles_max_payload_kg CHECK (max_payload_kg>0),
  cargo_volume_m3 NUMERIC(10,2) NOT NULL CONSTRAINT ck_vehicles_cargo_volume_m3 CHECK (cargo_volume_m3>0),
  box_length_m NUMERIC(5,2) NOT NULL CONSTRAINT ck_vehicles_box_length_m CHECK (box_length_m>0),
  box_width_m NUMERIC(5,2) NOT NULL CONSTRAINT ck_vehicles_box_width_m CHECK (box_width_m>0),
  box_height_m NUMERIC(5,2) NOT NULL CONSTRAINT ck_vehicles_box_height_m CHECK (box_height_m>0),
  fuel_norm_l_per_100km NUMERIC(6,2) NOT NULL CONSTRAINT ck_vehicles_fuel_norm_l_per_100km CHECK (fuel_norm_l_per_100km>0),
  cost_per_km NUMERIC(12,2) NOT NULL CONSTRAINT ck_vehicles_cost_per_km CHECK (cost_per_km>=0),
  status VARCHAR(20) NOT NULL CONSTRAINT ck_vehicles_status CHECK (status IN ('Sẵn sàng','Đang chạy','Bảo dưỡng','Hư hỏng','Ngừng hoạt động')),
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_vehicles_version CHECK (version>=1),
  PRIMARY KEY (vehicle_id),
  FOREIGN KEY (vehicle_type_id) REFERENCES Vehicle_Types(vehicle_type_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Vehicles.vehicle_id IS 'Mã xe';
COMMENT ON COLUMN Vehicles.vehicle_code IS 'Mã phương tiện';
COMMENT ON COLUMN Vehicles.plate_no IS 'Biển số';
COMMENT ON COLUMN Vehicles.vehicle_type_id IS 'Loại xe';
COMMENT ON COLUMN Vehicles.max_payload_kg IS 'Tải trọng tối đa';
COMMENT ON COLUMN Vehicles.cargo_volume_m3 IS 'Thể tích thùng';
COMMENT ON COLUMN Vehicles.box_length_m IS 'Dài thùng xe';
COMMENT ON COLUMN Vehicles.box_width_m IS 'Rộng thùng xe';
COMMENT ON COLUMN Vehicles.box_height_m IS 'Cao thùng xe';
COMMENT ON COLUMN Vehicles.fuel_norm_l_per_100km IS 'Định mức nhiên liệu';
COMMENT ON COLUMN Vehicles.cost_per_km IS 'Định mức chi phí/km riêng của xe (ưu tiên hơn Cost_Parameters khi có)';
COMMENT ON COLUMN Vehicles.status IS 'Tình trạng';
COMMENT ON COLUMN Vehicles.created_at IS 'Ngày tạo';
COMMENT ON COLUMN Vehicles.updated_at IS 'Cập nhật lần cuối';
COMMENT ON COLUMN Vehicles.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Vehicles IS 'Phương tiện';

-- [Danh mục & tài nguyên] Lịch sử bảo dưỡng, sửa chữa  (nguồn: FR-023)
CREATE TABLE Maintenance_Records (
  maintenance_id BIGINT GENERATED ALWAYS AS IDENTITY,
  vehicle_id BIGINT NOT NULL,
  maint_type VARCHAR(20) NOT NULL CONSTRAINT ck_maintenance_records_maint_type CHECK (maint_type IN ('Bảo dưỡng định kỳ','Sửa chữa')),
  description VARCHAR(500) NOT NULL,
  start_at TIMESTAMPTZ NOT NULL,
  end_at TIMESTAMPTZ,
  expected_return_at TIMESTAMPTZ,
  next_maint_date DATE,
  result VARCHAR(255),
  cost NUMERIC(14,2) CONSTRAINT ck_maintenance_records_cost CHECK (cost>=0),
  PRIMARY KEY (maintenance_id),
  CONSTRAINT ck_maintenance_records_t1 CHECK (end_at IS NULL OR end_at>=start_at),
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Maintenance_Records.maintenance_id IS 'Mã bảo dưỡng';
COMMENT ON COLUMN Maintenance_Records.vehicle_id IS 'Xe';
COMMENT ON COLUMN Maintenance_Records.maint_type IS 'Loại';
COMMENT ON COLUMN Maintenance_Records.description IS 'Nội dung bảo dưỡng/sửa chữa';
COMMENT ON COLUMN Maintenance_Records.start_at IS 'Bắt đầu';
COMMENT ON COLUMN Maintenance_Records.end_at IS 'Kết thúc';
COMMENT ON COLUMN Maintenance_Records.expected_return_at IS 'Dự kiến hoạt động lại';
COMMENT ON COLUMN Maintenance_Records.next_maint_date IS 'Thời điểm bảo dưỡng tiếp theo';
COMMENT ON COLUMN Maintenance_Records.result IS 'Kết quả';
COMMENT ON COLUMN Maintenance_Records.cost IS 'Chi phí';
COMMENT ON TABLE Maintenance_Records IS 'Lịch sử bảo dưỡng, sửa chữa';

-- [Danh mục & tài nguyên] Tài xế  (nguồn: FR-013..016, 020, 022, 025)
CREATE TABLE Drivers (
  driver_id BIGINT GENERATED ALWAYS AS IDENTITY,
  driver_code VARCHAR(30) NOT NULL UNIQUE,
  user_id BIGINT UNIQUE,
  full_name VARCHAR(100) NOT NULL,
  phone VARCHAR(255) NOT NULL,
  address VARCHAR(255),
  id_card_no VARCHAR(255),
  license_no VARCHAR(255) NOT NULL,
  license_no_hash CHAR(64) NOT NULL UNIQUE,
  id_card_no_hash CHAR(64) UNIQUE,
  license_class VARCHAR(3) NOT NULL,
  license_expiry DATE NOT NULL,
  status VARCHAR(20) NOT NULL CONSTRAINT ck_drivers_status CHECK (status IN ('Sẵn sàng','Đang chạy','Nghỉ phép','Tạm ngừng','Không đủ điều kiện lái')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_drivers_version CHECK (version>=1),
  PRIMARY KEY (driver_id),
  FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (license_class) REFERENCES License_Classes(license_class) ON DELETE RESTRICT
);
COMMENT ON COLUMN Drivers.driver_id IS 'Mã tài xế';
COMMENT ON COLUMN Drivers.driver_code IS 'Mã tài xế';
COMMENT ON COLUMN Drivers.user_id IS 'Tài khoản (nếu tài xế tự cập nhật)';
COMMENT ON COLUMN Drivers.full_name IS 'Họ tên';
COMMENT ON COLUMN Drivers.phone IS 'Điện thoại (mã hóa)';
COMMENT ON COLUMN Drivers.address IS 'Địa chỉ liên hệ';
COMMENT ON COLUMN Drivers.id_card_no IS 'Số định danh cá nhân (mã hóa)';
COMMENT ON COLUMN Drivers.license_no IS 'Số GPLX (mã hóa)';
COMMENT ON COLUMN Drivers.license_no_hash IS 'Băm có khóa (HMAC-SHA256) của số GPLX — bảo đảm duy nhất khi dữ liệu đã mã hóa';
COMMENT ON COLUMN Drivers.id_card_no_hash IS 'Băm có khóa của số định danh cá nhân — bảo đảm duy nhất';
COMMENT ON COLUMN Drivers.license_class IS 'Hạng GPLX';
COMMENT ON COLUMN Drivers.license_expiry IS 'Ngày hết hạn GPLX';
COMMENT ON COLUMN Drivers.status IS 'Trạng thái';
COMMENT ON COLUMN Drivers.created_at IS 'Tạo lúc';
COMMENT ON COLUMN Drivers.updated_at IS 'Cập nhật lần cuối';
COMMENT ON COLUMN Drivers.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Drivers IS 'Tài xế';

-- [Danh mục & tài nguyên] Lịch làm việc / nghỉ của tài xế  (nguồn: FR-016)
CREATE TABLE Driver_Schedules (
  schedule_id BIGINT GENERATED ALWAYS AS IDENTITY,
  driver_id BIGINT NOT NULL,
  work_date DATE NOT NULL,
  schedule_type VARCHAR(10) NOT NULL CONSTRAINT ck_driver_schedules_schedule_type CHECK (schedule_type IN ('Làm việc','Nghỉ')),
  shift VARCHAR(10) NOT NULL DEFAULT 'FULL' CONSTRAINT ck_driver_schedules_shift CHECK (shift IN ('FULL','AM','PM','NIGHT')),
  start_time TIME,
  end_time TIME,
  PRIMARY KEY (schedule_id),
  UNIQUE (driver_id, work_date, shift),
  CONSTRAINT ck_driver_schedules_t1 CHECK (start_time IS NULL OR end_time IS NULL OR end_time>start_time),
  FOREIGN KEY (driver_id) REFERENCES Drivers(driver_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Driver_Schedules.schedule_id IS 'Mã lịch';
COMMENT ON COLUMN Driver_Schedules.driver_id IS 'Tài xế';
COMMENT ON COLUMN Driver_Schedules.work_date IS 'Ngày';
COMMENT ON COLUMN Driver_Schedules.schedule_type IS 'Loại';
COMMENT ON COLUMN Driver_Schedules.shift IS 'Ca';
COMMENT ON COLUMN Driver_Schedules.start_time IS 'Giờ bắt đầu';
COMMENT ON COLUMN Driver_Schedules.end_time IS 'Giờ kết thúc';
COMMENT ON TABLE Driver_Schedules IS 'Lịch làm việc / nghỉ của tài xế';

-- [Danh mục & tài nguyên] Khoản mục chi phí  (nguồn: FR-072, FR-103)
CREATE TABLE Cost_Categories (
  category_id BIGINT GENERATED ALWAYS AS IDENTITY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  is_direct BOOLEAN NOT NULL,
  PRIMARY KEY (category_id)
);
COMMENT ON COLUMN Cost_Categories.category_id IS 'Mã khoản mục';
COMMENT ON COLUMN Cost_Categories.code IS 'Mã (FUEL, TOLL, LABOR...)';
COMMENT ON COLUMN Cost_Categories.name IS 'Tên khoản mục';
COMMENT ON COLUMN Cost_Categories.is_direct IS 'Chi phí trực tiếp';
COMMENT ON TABLE Cost_Categories IS 'Khoản mục chi phí';

-- [Danh mục & tài nguyên] Đơn giá/định mức chi phí theo thời gian hiệu lực  (nguồn: FR-072 (UC-601))
CREATE TABLE Cost_Parameters (
  param_id BIGINT GENERATED ALWAYS AS IDENTITY,
  category_id BIGINT NOT NULL,
  vehicle_type_id BIGINT,
  unit_price NUMERIC(14,2) NOT NULL CONSTRAINT ck_cost_parameters_unit_price CHECK (unit_price>=0),
  unit VARCHAR(20) NOT NULL,
  valid_from DATE NOT NULL,
  valid_to DATE,
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_cost_parameters_version CHECK (version>=1),
  PRIMARY KEY (param_id),
  UNIQUE (param_id, category_id),
  CONSTRAINT ck_cost_parameters_t1 CHECK (valid_to IS NULL OR valid_to>=valid_from),
  FOREIGN KEY (category_id) REFERENCES Cost_Categories(category_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_type_id) REFERENCES Vehicle_Types(vehicle_type_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Cost_Parameters.param_id IS 'Mã tham số';
COMMENT ON COLUMN Cost_Parameters.category_id IS 'Khoản mục';
COMMENT ON COLUMN Cost_Parameters.vehicle_type_id IS 'Áp dụng cho loại xe (NULL = tất cả)';
COMMENT ON COLUMN Cost_Parameters.unit_price IS 'Đơn giá';
COMMENT ON COLUMN Cost_Parameters.unit IS 'Đơn vị tính';
COMMENT ON COLUMN Cost_Parameters.valid_from IS 'Hiệu lực từ';
COMMENT ON COLUMN Cost_Parameters.valid_to IS 'Hiệu lực đến';
COMMENT ON COLUMN Cost_Parameters.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Cost_Parameters IS 'Đơn giá/định mức chi phí theo thời gian hiệu lực';

-- [Danh mục & tài nguyên] Năng lực/thiết bị đặc thù của từng xe (lạnh, nâng hạ, thùng kín…)  (nguồn: FR-014, 051, 057)
CREATE TABLE Vehicle_Capabilities (
  vehicle_id BIGINT NOT NULL,
  capability_code VARCHAR(30) NOT NULL,
  PRIMARY KEY (vehicle_id, capability_code),
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  FOREIGN KEY (capability_code) REFERENCES Capabilities(capability_code) ON DELETE RESTRICT
);
COMMENT ON COLUMN Vehicle_Capabilities.vehicle_id IS 'Xe';
COMMENT ON COLUMN Vehicle_Capabilities.capability_code IS 'Năng lực';
COMMENT ON TABLE Vehicle_Capabilities IS 'Năng lực/thiết bị đặc thù của từng xe (lạnh, nâng hạ, thùng kín…)';

-- [Danh mục & tài nguyên] Bộ đệm khoảng cách/thời gian di chuyển giữa hai điểm (kết quả dịch vụ bản đồ)  (nguồn: FR-035, 075)
CREATE TABLE Distance_Cache_Entries (
  from_location_id BIGINT NOT NULL,
  to_location_id BIGINT NOT NULL,
  distance_km NUMERIC(10,2) NOT NULL CONSTRAINT ck_distance_cache_entries_distance_km CHECK (distance_km>=0),
  duration_min INT NOT NULL CONSTRAINT ck_distance_cache_entries_duration_min CHECK (duration_min>=0),
  provider VARCHAR(30) NOT NULL,
  computed_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (from_location_id, to_location_id),
  CONSTRAINT ck_distance_cache_entries_t1 CHECK (from_location_id<>to_location_id),
  FOREIGN KEY (from_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (to_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Distance_Cache_Entries.from_location_id IS 'Điểm đi';
COMMENT ON COLUMN Distance_Cache_Entries.to_location_id IS 'Điểm đến';
COMMENT ON COLUMN Distance_Cache_Entries.distance_km IS 'Quãng đường';
COMMENT ON COLUMN Distance_Cache_Entries.duration_min IS 'Thời gian di chuyển (phút)';
COMMENT ON COLUMN Distance_Cache_Entries.provider IS 'Nguồn tính (dịch vụ bản đồ)';
COMMENT ON COLUMN Distance_Cache_Entries.computed_at IS 'Thời điểm tính';
COMMENT ON TABLE Distance_Cache_Entries IS 'Bộ đệm khoảng cách/thời gian di chuyển giữa hai điểm (kết quả dịch vụ bản đồ)';

-- [Đơn hàng] Đơn hàng vận tải  (nguồn: FR-001..012, 071, 135)
CREATE TABLE Orders (
  order_id BIGINT GENERATED ALWAYS AS IDENTITY,
  order_code VARCHAR(30) NOT NULL UNIQUE,
  customer_id BIGINT NOT NULL,
  cargo_type_id BIGINT NOT NULL,
  cargo_name VARCHAR(150) NOT NULL,
  quantity NUMERIC(12,2) NOT NULL CONSTRAINT ck_orders_quantity CHECK (quantity>0),
  pkg_length_cm NUMERIC(8,2) CONSTRAINT ck_orders_pkg_length_cm CHECK (pkg_length_cm>0),
  pkg_width_cm NUMERIC(8,2) CONSTRAINT ck_orders_pkg_width_cm CHECK (pkg_width_cm>0),
  pkg_height_cm NUMERIC(8,2) CONSTRAINT ck_orders_pkg_height_cm CHECK (pkg_height_cm>0),
  weight_kg NUMERIC(10,2) NOT NULL CONSTRAINT ck_orders_weight_kg CHECK (weight_kg>0),
  volume_m3 NUMERIC(10,2) NOT NULL CONSTRAINT ck_orders_volume_m3 CHECK (volume_m3>0),
  pickup_location_id BIGINT NOT NULL,
  delivery_location_id BIGINT NOT NULL,
  pickup_from TIMESTAMPTZ NOT NULL,
  pickup_to TIMESTAMPTZ NOT NULL,
  delivery_from TIMESTAMPTZ NOT NULL,
  delivery_to TIMESTAMPTZ NOT NULL,
  freight_price NUMERIC(14,2) CONSTRAINT ck_orders_freight_price CHECK (freight_price>=0),
  preferred_vehicle_type_id BIGINT,
  storage_condition VARCHAR(12) NOT NULL DEFAULT 'Thường' CONSTRAINT ck_orders_storage_condition CHECK (storage_condition IN ('Thường','Mát','Lạnh','Đông lạnh')),
  is_fragile BOOLEAN NOT NULL DEFAULT FALSE,
  handling_requirements VARCHAR(255),
  required_capability_code VARCHAR(30),
  pickup_service_min INT NOT NULL DEFAULT 0 CONSTRAINT ck_orders_pickup_service_min CHECK (pickup_service_min>=0),
  delivery_service_min INT NOT NULL DEFAULT 0 CONSTRAINT ck_orders_delivery_service_min CHECK (delivery_service_min>=0),
  priority SMALLINT NOT NULL DEFAULT 3 CONSTRAINT ck_orders_priority CHECK (priority BETWEEN 1 AND 5),
  other_revenue NUMERIC(14,2) NOT NULL DEFAULT 0 CONSTRAINT ck_orders_other_revenue CHECK (other_revenue>=0),
  special_requirements VARCHAR(500),
  note VARCHAR(500),
  source_channel VARCHAR(30) NOT NULL,
  received_by BIGINT,
  received_at TIMESTAMPTZ NOT NULL,
  status VARCHAR(25) NOT NULL CONSTRAINT ck_orders_status CHECK (status IN ('Chờ phân công','Đã phân công','Đã ghép chiều về','Chờ lấy hàng','Đang lấy hàng','Đã lấy hàng','Đang giao hàng','Giao thành công','Giao một phần','Giao không thành công','Đã hủy')),
  updated_at TIMESTAMPTZ NOT NULL,
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_orders_version CHECK (version>=1),
  data_source VARCHAR(10) NOT NULL DEFAULT 'Thực tế' CONSTRAINT ck_orders_data_source CHECK (data_source IN ('Thực tế','Giả lập','Nhập tay')),
  PRIMARY KEY (order_id),
  CONSTRAINT ck_orders_t1 CHECK (pickup_from<=pickup_to),
  CONSTRAINT ck_orders_t2 CHECK (delivery_from<=delivery_to),
  CONSTRAINT ck_orders_t3 CHECK (pickup_location_id<>delivery_location_id),
  CONSTRAINT ck_orders_t4 CHECK (pickup_from<=delivery_from),
  CONSTRAINT ck_orders_t5 CHECK (pickup_to<=delivery_to),
  FOREIGN KEY (customer_id) REFERENCES Customers(customer_id) ON DELETE RESTRICT,
  FOREIGN KEY (cargo_type_id) REFERENCES Cargo_Types(cargo_type_id) ON DELETE RESTRICT,
  FOREIGN KEY (pickup_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (delivery_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (preferred_vehicle_type_id) REFERENCES Vehicle_Types(vehicle_type_id) ON DELETE RESTRICT,
  FOREIGN KEY (required_capability_code) REFERENCES Capabilities(capability_code) ON DELETE RESTRICT,
  FOREIGN KEY (received_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Orders.order_id IS 'Mã đơn (khóa)';
COMMENT ON COLUMN Orders.order_code IS 'Mã đơn hiển thị';
COMMENT ON COLUMN Orders.customer_id IS 'Khách hàng';
COMMENT ON COLUMN Orders.cargo_type_id IS 'Loại hàng';
COMMENT ON COLUMN Orders.cargo_name IS 'Tên hàng';
COMMENT ON COLUMN Orders.quantity IS 'Số lượng';
COMMENT ON COLUMN Orders.pkg_length_cm IS 'Dài kiện hàng';
COMMENT ON COLUMN Orders.pkg_width_cm IS 'Rộng kiện hàng';
COMMENT ON COLUMN Orders.pkg_height_cm IS 'Cao kiện hàng';
COMMENT ON COLUMN Orders.weight_kg IS 'Khối lượng';
COMMENT ON COLUMN Orders.volume_m3 IS 'Thể tích';
COMMENT ON COLUMN Orders.pickup_location_id IS 'Điểm lấy';
COMMENT ON COLUMN Orders.delivery_location_id IS 'Điểm giao';
COMMENT ON COLUMN Orders.pickup_from IS 'Lấy từ';
COMMENT ON COLUMN Orders.pickup_to IS 'Lấy đến';
COMMENT ON COLUMN Orders.delivery_from IS 'Giao từ';
COMMENT ON COLUMN Orders.delivery_to IS 'Giao đến';
COMMENT ON COLUMN Orders.freight_price IS 'Giá cước thỏa thuận = doanh thu dự kiến';
COMMENT ON COLUMN Orders.preferred_vehicle_type_id IS 'Loại xe mong muốn';
COMMENT ON COLUMN Orders.storage_condition IS 'Điều kiện bảo quản';
COMMENT ON COLUMN Orders.is_fragile IS 'Hàng dễ vỡ';
COMMENT ON COLUMN Orders.handling_requirements IS 'Yêu cầu xếp dỡ';
COMMENT ON COLUMN Orders.required_capability_code IS 'Năng lực xe bắt buộc';
COMMENT ON COLUMN Orders.pickup_service_min IS 'Thời gian phục vụ tại điểm lấy (phút)';
COMMENT ON COLUMN Orders.delivery_service_min IS 'Thời gian phục vụ tại điểm giao (phút)';
COMMENT ON COLUMN Orders.priority IS 'Độ ưu tiên 1 (cao) … 5';
COMMENT ON COLUMN Orders.other_revenue IS 'Các khoản thu liên quan khác';
COMMENT ON COLUMN Orders.special_requirements IS 'Yêu cầu đặc biệt';
COMMENT ON COLUMN Orders.note IS 'Ghi chú';
COMMENT ON COLUMN Orders.source_channel IS 'Nguồn yêu cầu';
COMMENT ON COLUMN Orders.received_by IS 'Người tiếp nhận (NULL = hệ thống/job tự động/khách tự đặt)';
COMMENT ON COLUMN Orders.received_at IS 'Ngày tiếp nhận';
COMMENT ON COLUMN Orders.status IS 'Trạng thái hiện tại';
COMMENT ON COLUMN Orders.updated_at IS 'Cập nhật gần nhất';
COMMENT ON COLUMN Orders.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON COLUMN Orders.data_source IS 'Nhãn nguồn dữ liệu';
COMMENT ON TABLE Orders IS 'Đơn hàng vận tải';

-- [Đơn hàng] Bảng chuyển đổi trạng thái hợp lệ  (nguồn: FR-121 (UC-703))
CREATE TABLE Status_Transitions (
  entity_type VARCHAR(10) NOT NULL CONSTRAINT ck_status_transitions_entity_type CHECK (entity_type IN ('order','trip')),
  from_status VARCHAR(25) NOT NULL,
  to_status VARCHAR(25) NOT NULL,
  PRIMARY KEY (entity_type, from_status, to_status)
);
COMMENT ON COLUMN Status_Transitions.entity_type IS 'Đối tượng';
COMMENT ON COLUMN Status_Transitions.from_status IS 'Từ trạng thái';
COMMENT ON COLUMN Status_Transitions.to_status IS 'Đến trạng thái';
COMMENT ON TABLE Status_Transitions IS 'Bảng chuyển đổi trạng thái hợp lệ';

-- [Đơn hàng] Lịch sử trạng thái đơn hàng  (nguồn: FR-008, 009, 120, 133)
CREATE TABLE Order_Status_Changes (
  history_id BIGINT GENERATED ALWAYS AS IDENTITY,
  order_id BIGINT NOT NULL,
  old_status VARCHAR(25),
  new_status VARCHAR(25) NOT NULL CONSTRAINT ck_order_status_changes_new_status CHECK (new_status IN ('Chờ phân công','Đã phân công','Đã ghép chiều về','Chờ lấy hàng','Đang lấy hàng','Đã lấy hàng','Đang giao hàng','Giao thành công','Giao một phần','Giao không thành công','Đã hủy')),
  changed_at TIMESTAMPTZ NOT NULL,
  changed_by BIGINT,
  reason VARCHAR(255),
  PRIMARY KEY (history_id),
  CONSTRAINT ck_order_status_changes_t1 CHECK (new_status NOT IN ('Đã hủy','Giao không thành công') OR reason IS NOT NULL),
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT,
  FOREIGN KEY (changed_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Order_Status_Changes.history_id IS 'Mã';
COMMENT ON COLUMN Order_Status_Changes.order_id IS 'Đơn hàng';
COMMENT ON COLUMN Order_Status_Changes.old_status IS 'Trạng thái cũ';
COMMENT ON COLUMN Order_Status_Changes.new_status IS 'Trạng thái mới';
COMMENT ON COLUMN Order_Status_Changes.changed_at IS 'Thời điểm';
COMMENT ON COLUMN Order_Status_Changes.changed_by IS 'Người đổi (NULL = hệ thống/job tự động/khách tự đặt)';
COMMENT ON COLUMN Order_Status_Changes.reason IS 'Lý do';
COMMENT ON TABLE Order_Status_Changes IS 'Lịch sử trạng thái đơn hàng';

-- [Chuyến xe & tuyến] Chuyến xe (chiều đi / chiều về)  (nguồn: FR-037..047, 049, 111..118, 147)
CREATE TABLE Trips (
  trip_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_code VARCHAR(30) NOT NULL UNIQUE,
  vehicle_id BIGINT NOT NULL,
  driver_id BIGINT NOT NULL,
  direction VARCHAR(4) NOT NULL CONSTRAINT ck_trips_direction CHECK (direction IN ('đi','về')),
  outbound_trip_id BIGINT,
  start_location_id BIGINT NOT NULL,
  end_location_id BIGINT NOT NULL,
  planned_start TIMESTAMPTZ NOT NULL,
  planned_end TIMESTAMPTZ NOT NULL,
  actual_start TIMESTAMPTZ,
  actual_end TIMESTAMPTZ,
  residual_weight_kg NUMERIC(10,2) CONSTRAINT ck_trips_residual_weight_kg CHECK (residual_weight_kg>=0),
  residual_volume_m3 NUMERIC(10,2) CONSTRAINT ck_trips_residual_volume_m3 CHECK (residual_volume_m3>=0),
  residual_note VARCHAR(255),
  backhaul_eligible BOOLEAN NOT NULL DEFAULT TRUE,
  empty_return_km NUMERIC(10,2) CONSTRAINT ck_trips_empty_return_km CHECK (empty_return_km>=0),
  status VARCHAR(20) NOT NULL CONSTRAINT ck_trips_status CHECK (status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Hoàn thành','Có sự cố','Đã hủy')),
  confirmed_by BIGINT,
  confirmed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_trips_version CHECK (version>=1),
  PRIMARY KEY (trip_id),
  CONSTRAINT ck_trips_t1 CHECK ((direction='về')=(outbound_trip_id IS NOT NULL)),
  CONSTRAINT ck_trips_t2 CHECK (planned_start<planned_end),
  CONSTRAINT ck_trips_t3 CHECK (actual_end IS NULL OR actual_start IS NOT NULL),
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  FOREIGN KEY (driver_id) REFERENCES Drivers(driver_id) ON DELETE RESTRICT,
  FOREIGN KEY (outbound_trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (start_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (end_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (confirmed_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Trips.trip_id IS 'Mã chuyến';
COMMENT ON COLUMN Trips.trip_code IS 'Mã chuyến hiển thị';
COMMENT ON COLUMN Trips.vehicle_id IS 'Xe';
COMMENT ON COLUMN Trips.driver_id IS 'Tài xế';
COMMENT ON COLUMN Trips.direction IS 'Chiều';
COMMENT ON COLUMN Trips.outbound_trip_id IS 'Chuyến đi gốc (chỉ với chuyến về)';
COMMENT ON COLUMN Trips.start_location_id IS 'Điểm xuất phát';
COMMENT ON COLUMN Trips.end_location_id IS 'Điểm kết thúc';
COMMENT ON COLUMN Trips.planned_start IS 'Xuất phát dự kiến';
COMMENT ON COLUMN Trips.planned_end IS 'Kết thúc dự kiến';
COMMENT ON COLUMN Trips.actual_start IS 'Xuất phát thực tế';
COMMENT ON COLUMN Trips.actual_end IS 'Kết thúc thực tế';
COMMENT ON COLUMN Trips.residual_weight_kg IS 'Tải trọng còn lại sau khi giao chiều đi';
COMMENT ON COLUMN Trips.residual_volume_m3 IS 'Thể tích còn lại';
COMMENT ON COLUMN Trips.residual_note IS 'Hàng/thiết bị còn trên xe';
COMMENT ON COLUMN Trips.backhaul_eligible IS 'Đủ điều kiện khai thác chiều về';
COMMENT ON COLUMN Trips.empty_return_km IS 'Km quay về rỗng thực tế (khi không ghép đơn)';
COMMENT ON COLUMN Trips.status IS 'Trạng thái';
COMMENT ON COLUMN Trips.confirmed_by IS 'Người xác nhận';
COMMENT ON COLUMN Trips.confirmed_at IS 'Thời điểm xác nhận';
COMMENT ON COLUMN Trips.created_at IS 'Tạo lúc';
COMMENT ON COLUMN Trips.updated_at IS 'Cập nhật lần cuối';
COMMENT ON COLUMN Trips.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Trips IS 'Chuyến xe (chiều đi / chiều về)';

-- [Chuyến xe & tuyến] Đơn hàng thuộc chuyến (liên kết N–N)  (nguồn: FR-037, 038, 089, 094, 117)
CREATE TABLE Trip_Orders (
  trip_id BIGINT NOT NULL,
  order_id BIGINT NOT NULL,
  load_status VARCHAR(10) NOT NULL CONSTRAINT ck_trip_orders_load_status CHECK (load_status IN ('Chờ bốc','Đã bốc','Đã dỡ')),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  actual_revenue NUMERIC(14,2) CONSTRAINT ck_trip_orders_actual_revenue CHECK (actual_revenue>=0),
  removed_reason VARCHAR(255),
  PRIMARY KEY (trip_id, order_id),
  CONSTRAINT ck_trip_orders_t1 CHECK (is_active OR removed_reason IS NOT NULL),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Trip_Orders.trip_id IS 'Chuyến';
COMMENT ON COLUMN Trip_Orders.order_id IS 'Đơn hàng';
COMMENT ON COLUMN Trip_Orders.load_status IS 'Trạng thái bốc dỡ';
COMMENT ON COLUMN Trip_Orders.is_active IS 'Còn hiệu lực (FALSE khi chuyến bị hủy/đơn bị gỡ)';
COMMENT ON COLUMN Trip_Orders.actual_revenue IS 'Doanh thu thực nhận của đơn trên chuyến';
COMMENT ON COLUMN Trip_Orders.removed_reason IS 'Lý do gỡ đơn khỏi chuyến (bắt buộc khi is_active=FALSE)';
COMMENT ON TABLE Trip_Orders IS 'Đơn hàng thuộc chuyến (liên kết N–N)';

-- [Chuyến xe & tuyến] Điểm dừng của chuyến  (nguồn: FR-111..113, 122, 123, 125)
CREATE TABLE Trip_Stops (
  stop_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  order_id BIGINT,
  location_id BIGINT NOT NULL,
  stop_type VARCHAR(12) NOT NULL CONSTRAINT ck_trip_stops_stop_type CHECK (stop_type IN ('Lấy hàng','Giao hàng','Xuất phát','Kết thúc')),
  sequence_no INT NOT NULL CONSTRAINT ck_trip_stops_sequence_no CHECK (sequence_no>0),
  planned_arrival TIMESTAMPTZ NOT NULL,
  planned_departure TIMESTAMPTZ,
  actual_arrival TIMESTAMPTZ,
  actual_departure TIMESTAMPTZ,
  result VARCHAR(12) CONSTRAINT ck_trip_stops_result CHECK (result IN ('Thành công','Một phần','Thất bại','Từ chối')),
  fail_reason VARCHAR(255),
  delivered_weight_kg NUMERIC(10,2) CONSTRAINT ck_trip_stops_delivered_weight_kg CHECK (delivered_weight_kg>=0),
  delivered_qty NUMERIC(12,2) CONSTRAINT ck_trip_stops_delivered_qty CHECK (delivered_qty>=0),
  PRIMARY KEY (stop_id),
  UNIQUE (trip_id, sequence_no),
  UNIQUE (stop_id, order_id),
  CONSTRAINT ck_trip_stops_t1 CHECK ((stop_type IN ('Lấy hàng','Giao hàng'))=(order_id IS NOT NULL)),
  CONSTRAINT ck_trip_stops_t2 CHECK (result IS NULL OR result='Thành công' OR fail_reason IS NOT NULL),
  CONSTRAINT ck_trip_stops_t3 CHECK (result IS DISTINCT FROM 'Một phần' OR delivered_weight_kg IS NOT NULL),
  CONSTRAINT ck_trip_stops_t4 CHECK (planned_departure IS NULL OR planned_departure>=planned_arrival),
  CONSTRAINT ck_trip_stops_t5 CHECK (actual_departure IS NULL OR actual_arrival IS NULL OR actual_departure>=actual_arrival),
  CONSTRAINT ck_trip_stops_t6 CHECK (result IS NULL OR stop_type IN ('Lấy hàng','Giao hàng')),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (trip_id, order_id) REFERENCES Trip_Orders(trip_id, order_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Trip_Stops.stop_id IS 'Mã điểm dừng';
COMMENT ON COLUMN Trip_Stops.trip_id IS 'Chuyến';
COMMENT ON COLUMN Trip_Stops.order_id IS 'Đơn hàng (NULL với điểm xuất phát/kết thúc)';
COMMENT ON COLUMN Trip_Stops.location_id IS 'Địa điểm';
COMMENT ON COLUMN Trip_Stops.stop_type IS 'Loại';
COMMENT ON COLUMN Trip_Stops.sequence_no IS 'Thứ tự';
COMMENT ON COLUMN Trip_Stops.planned_arrival IS 'Đến dự kiến';
COMMENT ON COLUMN Trip_Stops.planned_departure IS 'Rời dự kiến';
COMMENT ON COLUMN Trip_Stops.actual_arrival IS 'Đến thực tế';
COMMENT ON COLUMN Trip_Stops.actual_departure IS 'Rời thực tế';
COMMENT ON COLUMN Trip_Stops.result IS 'Kết quả';
COMMENT ON COLUMN Trip_Stops.fail_reason IS 'Lý do không thành công/một phần';
COMMENT ON COLUMN Trip_Stops.delivered_weight_kg IS 'Khối lượng giao thực tế (giao một phần)';
COMMENT ON COLUMN Trip_Stops.delivered_qty IS 'Số lượng giao thực tế';
COMMENT ON TABLE Trip_Stops IS 'Điểm dừng của chuyến';

-- [Chuyến xe & tuyến] Lịch sử trạng thái chuyến  (nguồn: FR-118, 120, 133)
CREATE TABLE Trip_Status_Changes (
  history_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  old_status VARCHAR(20),
  new_status VARCHAR(20) NOT NULL CONSTRAINT ck_trip_status_changes_new_status CHECK (new_status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Hoàn thành','Có sự cố','Đã hủy')),
  changed_at TIMESTAMPTZ NOT NULL,
  changed_by BIGINT,
  reason VARCHAR(255),
  PRIMARY KEY (history_id),
  CONSTRAINT ck_trip_status_changes_t1 CHECK (new_status NOT IN ('Đã hủy','Tạm dừng','Có sự cố') OR reason IS NOT NULL),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (changed_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Trip_Status_Changes.history_id IS 'Mã';
COMMENT ON COLUMN Trip_Status_Changes.trip_id IS 'Chuyến';
COMMENT ON COLUMN Trip_Status_Changes.old_status IS 'Trạng thái cũ';
COMMENT ON COLUMN Trip_Status_Changes.new_status IS 'Trạng thái mới';
COMMENT ON COLUMN Trip_Status_Changes.changed_at IS 'Thời điểm';
COMMENT ON COLUMN Trip_Status_Changes.changed_by IS 'Người đổi (NULL = hệ thống/job tự động/khách tự đặt)';
COMMENT ON COLUMN Trip_Status_Changes.reason IS 'Lý do';
COMMENT ON TABLE Trip_Status_Changes IS 'Lịch sử trạng thái chuyến';

-- [Lập kế hoạch & tối ưu chiều về] Lần lập kế hoạch / tối ưu (chiều đi hoặc chiều về) và điều kiện do điều phối đặt  (nguồn: FR-029, 050, 070, 080, 099)
CREATE TABLE Planning_Runs (
  run_id BIGINT GENERATED ALWAYS AS IDENTITY,
  run_type VARCHAR(10) NOT NULL CONSTRAINT ck_planning_runs_run_type CHECK (run_type IN ('Chiều đi','Chiều về')),
  base_trip_id BIGINT,
  planned_start TIMESTAMPTZ NOT NULL,
  start_location_id BIGINT NOT NULL,
  end_location_id BIGINT NOT NULL,
  search_radius_km NUMERIC(8,2) CONSTRAINT ck_planning_runs_search_radius_km CHECK (search_radius_km>0),
  corridor_width_km NUMERIC(8,2) CONSTRAINT ck_planning_runs_corridor_width_km CHECK (corridor_width_km>0),
  max_transport_hours NUMERIC(5,2) CONSTRAINT ck_planning_runs_max_transport_hours CHECK (max_transport_hours>0),
  max_driver_hours NUMERIC(5,2) CONSTRAINT ck_planning_runs_max_driver_hours CHECK (max_driver_hours>0),
  max_orders_per_trip INT CONSTRAINT ck_planning_runs_max_orders_per_trip CHECK (max_orders_per_trip>0),
  allow_multi_vehicle BOOLEAN NOT NULL DEFAULT FALSE,
  status VARCHAR(10) NOT NULL CONSTRAINT ck_planning_runs_status CHECK (status IN ('Đang chạy','Hoàn tất','Hủy','Lỗi')),
  created_by BIGINT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  completed_at TIMESTAMPTZ,
  objective VARCHAR(12) NOT NULL DEFAULT 'Lợi nhuận' CONSTRAINT ck_planning_runs_objective CHECK (objective IN ('Lợi nhuận','Quãng đường','Thời gian','Chi phí')),
  planned_end TIMESTAMPTZ,
  PRIMARY KEY (run_id),
  CONSTRAINT ck_planning_runs_t1 CHECK ((run_type='Chiều về')=(base_trip_id IS NOT NULL)),
  CONSTRAINT ck_planning_runs_t2 CHECK (planned_end IS NULL OR planned_end>planned_start),
  FOREIGN KEY (base_trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (start_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (end_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (created_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Planning_Runs.run_id IS 'Mã lần chạy';
COMMENT ON COLUMN Planning_Runs.run_type IS 'Loại';
COMMENT ON COLUMN Planning_Runs.base_trip_id IS 'Chuyến đi gốc (với chiều về)';
COMMENT ON COLUMN Planning_Runs.planned_start IS 'Thời điểm bắt đầu lập kế hoạch';
COMMENT ON COLUMN Planning_Runs.start_location_id IS 'Điểm xuất phát';
COMMENT ON COLUMN Planning_Runs.end_location_id IS 'Điểm kết thúc dự kiến (bãi xe, kho…)';
COMMENT ON COLUMN Planning_Runs.search_radius_km IS 'Bán kính tìm đơn';
COMMENT ON COLUMN Planning_Runs.corridor_width_km IS 'Bề rộng hành lang quanh tuyến về';
COMMENT ON COLUMN Planning_Runs.max_transport_hours IS 'Giới hạn thời gian vận chuyển';
COMMENT ON COLUMN Planning_Runs.max_driver_hours IS 'Giới hạn giờ làm việc của tài xế';
COMMENT ON COLUMN Planning_Runs.max_orders_per_trip IS 'Số đơn tối đa/chuyến';
COMMENT ON COLUMN Planning_Runs.allow_multi_vehicle IS 'Cho phép nhiều xe';
COMMENT ON COLUMN Planning_Runs.status IS 'Trạng thái';
COMMENT ON COLUMN Planning_Runs.created_by IS 'Người điều phối';
COMMENT ON COLUMN Planning_Runs.created_at IS 'Thời điểm tạo';
COMMENT ON COLUMN Planning_Runs.completed_at IS 'Thời điểm xong';
COMMENT ON COLUMN Planning_Runs.objective IS 'Mục tiêu tối ưu';
COMMENT ON COLUMN Planning_Runs.planned_end IS 'Hạn kết thúc kế hoạch';
COMMENT ON TABLE Planning_Runs IS 'Lần lập kế hoạch / tối ưu (chiều đi hoặc chiều về) và điều kiện do điều phối đặt';

-- [Lập kế hoạch & tối ưu chiều về] Phương tiện tham gia một lần lập kế hoạch  (nguồn: FR-028, 070)
CREATE TABLE Planning_Run_Vehicles (
  run_id BIGINT NOT NULL,
  vehicle_id BIGINT NOT NULL,
  driver_id BIGINT,
  start_location_id BIGINT,
  end_location_id BIGINT,
  base_trip_id BIGINT,
  baseline_distance_km NUMERIC(10,2) CONSTRAINT ck_planning_run_vehicles_baseline_distance_km CHECK (baseline_distance_km>=0),
  baseline_cost NUMERIC(14,2) CONSTRAINT ck_planning_run_vehicles_baseline_cost CHECK (baseline_cost>=0),
  PRIMARY KEY (run_id, vehicle_id),
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  FOREIGN KEY (driver_id) REFERENCES Drivers(driver_id) ON DELETE RESTRICT,
  FOREIGN KEY (start_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (end_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (base_trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Planning_Run_Vehicles.run_id IS 'Lần chạy';
COMMENT ON COLUMN Planning_Run_Vehicles.vehicle_id IS 'Xe tham gia';
COMMENT ON COLUMN Planning_Run_Vehicles.driver_id IS 'Tài xế dự kiến';
COMMENT ON COLUMN Planning_Run_Vehicles.start_location_id IS 'Điểm bắt đầu riêng của xe';
COMMENT ON COLUMN Planning_Run_Vehicles.end_location_id IS 'Điểm kết thúc riêng của xe';
COMMENT ON COLUMN Planning_Run_Vehicles.base_trip_id IS 'Chuyến đi gốc của xe này (NULL: dùng Planning_Runs.base_trip_id)';
COMMENT ON COLUMN Planning_Run_Vehicles.baseline_distance_km IS 'Quãng đường quay về rỗng của xe (snapshot)';
COMMENT ON COLUMN Planning_Run_Vehicles.baseline_cost IS 'Chi phí quay về rỗng của xe (snapshot)';
COMMENT ON TABLE Planning_Run_Vehicles IS 'Phương tiện tham gia một lần lập kế hoạch';

-- [Chuyến xe & tuyến] Tuyến đường (của chuyến, phương án hoặc tuyến cơ sở của lần lập kế hoạch)  (nguồn: FR-035, 042, 088, 094, 099)
CREATE TABLE Routes (
  route_id BIGINT GENERATED ALWAYS AS IDENTITY,
  owner_type VARCHAR(12) NOT NULL CONSTRAINT ck_routes_owner_type CHECK (owner_type IN ('Chuyến','Cơ sở','Phương án')),
  trip_id BIGINT,
  run_id BIGINT,
  vehicle_id BIGINT,
  route_type VARCHAR(20) NOT NULL CONSTRAINT ck_routes_route_type CHECK (route_type IN ('Kế hoạch','Thực tế','Cơ sở quay về rỗng')),
  total_distance_km NUMERIC(10,2) NOT NULL CONSTRAINT ck_routes_total_distance_km CHECK (total_distance_km>=0),
  total_duration_min INT NOT NULL CONSTRAINT ck_routes_total_duration_min CHECK (total_duration_min>=0),
  created_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (route_id),
  UNIQUE (trip_id, route_type),
  UNIQUE (run_id, vehicle_id, route_type),
  CONSTRAINT ck_routes_t1 CHECK ((owner_type='Chuyến')=(trip_id IS NOT NULL)),
  CONSTRAINT ck_routes_t2 CHECK ((owner_type='Cơ sở')=(run_id IS NOT NULL)),
  CONSTRAINT ck_routes_t3 CHECK ((owner_type='Cơ sở')=(vehicle_id IS NOT NULL)),
  CONSTRAINT ck_routes_t4 CHECK (owner_type<>'Phương án' OR (trip_id IS NULL AND run_id IS NULL)),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  FOREIGN KEY (run_id, vehicle_id) REFERENCES Planning_Run_Vehicles(run_id, vehicle_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Routes.route_id IS 'Mã tuyến';
COMMENT ON COLUMN Routes.owner_type IS 'Loại chủ sở hữu tuyến';
COMMENT ON COLUMN Routes.trip_id IS 'Chuyến (nếu đã xác nhận)';
COMMENT ON COLUMN Routes.run_id IS 'Lần lập kế hoạch (tuyến cơ sở quay về rỗng)';
COMMENT ON COLUMN Routes.vehicle_id IS 'Xe của tuyến cơ sở (owner_type=Cơ sở)';
COMMENT ON COLUMN Routes.route_type IS 'Loại tuyến (đặt rõ khi tạo)';
COMMENT ON COLUMN Routes.total_distance_km IS 'Tổng quãng đường';
COMMENT ON COLUMN Routes.total_duration_min IS 'Tổng thời gian (phút)';
COMMENT ON COLUMN Routes.created_at IS 'Ngày tạo';
COMMENT ON TABLE Routes IS 'Tuyến đường (của chuyến, phương án hoặc tuyến cơ sở của lần lập kế hoạch)';

-- [Chuyến xe & tuyến] Các chặng của tuyến  (nguồn: FR-035, 076)
CREATE TABLE Route_Details (
  detail_id BIGINT GENERATED ALWAYS AS IDENTITY,
  route_id BIGINT NOT NULL,
  sequence_no INT NOT NULL CONSTRAINT ck_route_details_sequence_no CHECK (sequence_no>0),
  from_location_id BIGINT NOT NULL,
  to_location_id BIGINT NOT NULL,
  distance_km NUMERIC(10,2) NOT NULL CONSTRAINT ck_route_details_distance_km CHECK (distance_km>=0),
  duration_min INT NOT NULL CONSTRAINT ck_route_details_duration_min CHECK (duration_min>=0),
  toll_fee NUMERIC(14,2) CONSTRAINT ck_route_details_toll_fee CHECK (toll_fee>=0),
  stop_type VARCHAR(12) CONSTRAINT ck_route_details_stop_type CHECK (stop_type IN ('Lấy hàng','Giao hàng','Kết thúc','Xuất phát')),
  order_id BIGINT,
  planned_arrival TIMESTAMPTZ,
  PRIMARY KEY (detail_id),
  UNIQUE (route_id, sequence_no),
  FOREIGN KEY (route_id) REFERENCES Routes(route_id) ON DELETE RESTRICT,
  FOREIGN KEY (from_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (to_location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Route_Details.detail_id IS 'Mã chặng';
COMMENT ON COLUMN Route_Details.route_id IS 'Tuyến';
COMMENT ON COLUMN Route_Details.sequence_no IS 'Thứ tự';
COMMENT ON COLUMN Route_Details.from_location_id IS 'Điểm đi';
COMMENT ON COLUMN Route_Details.to_location_id IS 'Điểm đến';
COMMENT ON COLUMN Route_Details.distance_km IS 'Khoảng cách';
COMMENT ON COLUMN Route_Details.duration_min IS 'Thời gian (phút)';
COMMENT ON COLUMN Route_Details.toll_fee IS 'Phí cầu đường của chặng';
COMMENT ON COLUMN Route_Details.stop_type IS 'Loại điểm đến của chặng';
COMMENT ON COLUMN Route_Details.order_id IS 'Đơn liên quan';
COMMENT ON COLUMN Route_Details.planned_arrival IS 'Giờ đến dự kiến (ETA)';
COMMENT ON TABLE Route_Details IS 'Các chặng của tuyến';

-- [Chuyến xe & tuyến] Điều chỉnh kế hoạch vận chuyển đã xác nhận  (nguồn: FR-116, FR-120)
CREATE TABLE Trip_Plan_Changes (
  change_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  stop_id BIGINT,
  change_type VARCHAR(20) NOT NULL CONSTRAINT ck_trip_plan_changes_change_type CHECK (change_type IN ('Thời gian giao','Thứ tự điểm dừng','Điểm dừng','Xe/tài xế','Khác')),
  old_value VARCHAR(500),
  new_value VARCHAR(500),
  reason VARCHAR(255) NOT NULL,
  status VARCHAR(10) NOT NULL CONSTRAINT ck_trip_plan_changes_status CHECK (status IN ('Chờ duyệt','Đã duyệt','Từ chối')),
  changed_by BIGINT NOT NULL,
  changed_at TIMESTAMPTZ NOT NULL,
  approved_by BIGINT,
  approved_at TIMESTAMPTZ,
  PRIMARY KEY (change_id),
  CONSTRAINT ck_trip_plan_changes_t1 CHECK ((status='Chờ duyệt')=(approved_by IS NULL AND approved_at IS NULL)),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (stop_id) REFERENCES Trip_Stops(stop_id) ON DELETE RESTRICT,
  FOREIGN KEY (changed_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (approved_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Trip_Plan_Changes.change_id IS 'Mã điều chỉnh';
COMMENT ON COLUMN Trip_Plan_Changes.trip_id IS 'Chuyến';
COMMENT ON COLUMN Trip_Plan_Changes.stop_id IS 'Điểm dừng bị điều chỉnh';
COMMENT ON COLUMN Trip_Plan_Changes.change_type IS 'Loại điều chỉnh';
COMMENT ON COLUMN Trip_Plan_Changes.old_value IS 'Giá trị cũ';
COMMENT ON COLUMN Trip_Plan_Changes.new_value IS 'Giá trị mới';
COMMENT ON COLUMN Trip_Plan_Changes.reason IS 'Lý do';
COMMENT ON COLUMN Trip_Plan_Changes.status IS 'Trạng thái điều chỉnh';
COMMENT ON COLUMN Trip_Plan_Changes.changed_by IS 'Người đề nghị';
COMMENT ON COLUMN Trip_Plan_Changes.changed_at IS 'Thời điểm';
COMMENT ON COLUMN Trip_Plan_Changes.approved_by IS 'Người xác nhận (NULL khi chờ duyệt)';
COMMENT ON COLUMN Trip_Plan_Changes.approved_at IS 'Thời điểm xác nhận (NULL khi chờ duyệt)';
COMMENT ON TABLE Trip_Plan_Changes IS 'Điều chỉnh kế hoạch vận chuyển đã xác nhận';

-- [Chuyến xe & tuyến] Vị trí GPS định kỳ của xe (hệ thống chỉ tiếp nhận dữ liệu từ nguồn bên ngoài)  (nguồn: FR-179..181, NFR-027, NFR-058; UC-714)
CREATE TABLE Vehicle_Positions (
  position_id BIGINT GENERATED ALWAYS AS IDENTITY,
  vehicle_id BIGINT NOT NULL,
  trip_id BIGINT,
  latitude NUMERIC(9,6) NOT NULL CONSTRAINT ck_vehicle_positions_latitude CHECK (latitude BETWEEN -90 AND 90),
  longitude NUMERIC(9,6) NOT NULL CONSTRAINT ck_vehicle_positions_longitude CHECK (longitude BETWEEN -180 AND 180),
  speed_kmh NUMERIC(5,1) CONSTRAINT ck_vehicle_positions_speed_kmh CHECK (speed_kmh IS NULL OR speed_kmh>=0),
  recorded_at TIMESTAMPTZ NOT NULL,
  received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  data_source VARCHAR(10) NOT NULL DEFAULT 'Thực tế' CONSTRAINT ck_vehicle_positions_data_source CHECK (data_source IN ('Thực tế','Giả lập','Nhập tay')),
  PRIMARY KEY (position_id),
  UNIQUE (vehicle_id, recorded_at),
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Vehicle_Positions.position_id IS 'Mã bản ghi vị trí';
COMMENT ON COLUMN Vehicle_Positions.vehicle_id IS 'Xe phát vị trí';
COMMENT ON COLUMN Vehicle_Positions.trip_id IS 'Chuyến đang chạy (NULL nếu xe ngoài chuyến)';
COMMENT ON COLUMN Vehicle_Positions.latitude IS 'Vĩ độ';
COMMENT ON COLUMN Vehicle_Positions.longitude IS 'Kinh độ';
COMMENT ON COLUMN Vehicle_Positions.speed_kmh IS 'Tốc độ (km/h)';
COMMENT ON COLUMN Vehicle_Positions.recorded_at IS 'Thời điểm ghi nhận tại xe';
COMMENT ON COLUMN Vehicle_Positions.received_at IS 'Thời điểm hệ thống nhận';
COMMENT ON COLUMN Vehicle_Positions.data_source IS 'Nhãn nguồn dữ liệu';
COMMENT ON TABLE Vehicle_Positions IS 'Vị trí GPS định kỳ của xe (hệ thống chỉ tiếp nhận dữ liệu từ nguồn bên ngoài)';

-- [Lập kế hoạch & tối ưu chiều về] Tổ hợp đơn ứng viên sơ bộ  (nguồn: FR-061, 065)
CREATE TABLE Candidate_Combos (
  combo_id BIGINT GENERATED ALWAYS AS IDENTITY,
  run_id BIGINT NOT NULL,
  total_weight_kg NUMERIC(10,2) NOT NULL CONSTRAINT ck_candidate_combos_total_weight_kg CHECK (total_weight_kg>=0),
  total_volume_m3 NUMERIC(10,2) NOT NULL CONSTRAINT ck_candidate_combos_total_volume_m3 CHECK (total_volume_m3>=0),
  load_utilization_pct NUMERIC(5,2) NOT NULL CONSTRAINT ck_candidate_combos_load_utilization_pct CHECK (load_utilization_pct BETWEEN 0 AND 100),
  vehicle_id BIGINT,
  PRIMARY KEY (combo_id),
  UNIQUE (combo_id, run_id),
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Candidate_Combos.combo_id IS 'Mã tổ hợp';
COMMENT ON COLUMN Candidate_Combos.run_id IS 'Lần chạy';
COMMENT ON COLUMN Candidate_Combos.total_weight_kg IS 'Tổng khối lượng (snapshot)';
COMMENT ON COLUMN Candidate_Combos.total_volume_m3 IS 'Tổng thể tích (snapshot)';
COMMENT ON COLUMN Candidate_Combos.load_utilization_pct IS 'Mức sử dụng năng lực (snapshot)';
COMMENT ON COLUMN Candidate_Combos.vehicle_id IS 'Xe dự kiến chở tổ hợp';
COMMENT ON TABLE Candidate_Combos IS 'Tổ hợp đơn ứng viên sơ bộ';

-- [Lập kế hoạch & tối ưu chiều về] Phương án tối ưu chiều về (xếp hạng theo lợi nhuận tăng thêm)  (nguồn: FR-068..088, 099..101, 107)
CREATE TABLE Optimization_Results (
  result_id BIGINT GENERATED ALWAYS AS IDENTITY,
  run_id BIGINT NOT NULL,
  combo_id BIGINT NOT NULL,
  rank_no INT NOT NULL CONSTRAINT ck_optimization_results_rank_no CHECK (rank_no>0),
  total_revenue NUMERIC(14,2) NOT NULL,
  total_cost NUMERIC(14,2) NOT NULL CONSTRAINT ck_optimization_results_total_cost CHECK (total_cost>=0),
  total_distance_km NUMERIC(10,2) NOT NULL CONSTRAINT ck_optimization_results_total_distance_km CHECK (total_distance_km>=0),
  incremental_profit NUMERIC(14,2) NOT NULL,
  empty_km_saved NUMERIC(10,2),
  status VARCHAR(12) NOT NULL CONSTRAINT ck_optimization_results_status CHECK (status IN ('Đề xuất','Đã xác nhận','Bị loại')),
  confirmed_by BIGINT,
  confirmed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL,
  reject_reason VARCHAR(255),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_optimization_results_version CHECK (version>=1),
  PRIMARY KEY (result_id),
  UNIQUE (run_id, rank_no),
  CONSTRAINT ck_optimization_results_t1 CHECK (status<>'Đã xác nhận' OR (confirmed_by IS NOT NULL AND confirmed_at IS NOT NULL)),
  CONSTRAINT ck_optimization_results_t2 CHECK (status<>'Bị loại' OR reject_reason IS NOT NULL),
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (confirmed_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (combo_id, run_id) REFERENCES Candidate_Combos(combo_id, run_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Optimization_Results.result_id IS 'Mã phương án';
COMMENT ON COLUMN Optimization_Results.run_id IS 'Lần lập kế hoạch (chứa chuyến đi gốc qua base_trip_id)';
COMMENT ON COLUMN Optimization_Results.combo_id IS 'Tổ hợp được chọn';
COMMENT ON COLUMN Optimization_Results.rank_no IS 'Xếp hạng theo lợi nhuận đóng góp';
COMMENT ON COLUMN Optimization_Results.total_revenue IS 'Doanh thu tăng thêm của phương án';
COMMENT ON COLUMN Optimization_Results.total_cost IS 'Chi phí trực tiếp của phương án chiều về';
COMMENT ON COLUMN Optimization_Results.total_distance_km IS 'Quãng đường chiều về của phương án (snapshot, trùng Routes)';
COMMENT ON COLUMN Optimization_Results.incremental_profit IS 'Lợi nhuận đóng góp tăng thêm so với quay về rỗng (snapshot)';
COMMENT ON COLUMN Optimization_Results.empty_km_saved IS 'Km chạy rỗng giảm so với phương án cơ sở';
COMMENT ON COLUMN Optimization_Results.status IS 'Trạng thái xác nhận';
COMMENT ON COLUMN Optimization_Results.confirmed_by IS 'Người xác nhận';
COMMENT ON COLUMN Optimization_Results.confirmed_at IS 'Thời điểm xác nhận';
COMMENT ON COLUMN Optimization_Results.created_at IS 'Ngày tạo';
COMMENT ON COLUMN Optimization_Results.reject_reason IS 'Lý do loại phương án (FR-084)';
COMMENT ON COLUMN Optimization_Results.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Optimization_Results IS 'Phương án tối ưu chiều về (xếp hạng theo lợi nhuận tăng thêm)';

-- [Lập kế hoạch & tối ưu chiều về] Chỉ số tăng thêm của từng đơn trong phương án chiều về  (nguồn: FR-075..088, 100)
CREATE TABLE Backhaul_Matches (
  match_id BIGINT GENERATED ALWAYS AS IDENTITY,
  result_id BIGINT NOT NULL,
  order_id BIGINT NOT NULL,
  extra_distance_km NUMERIC(10,2),
  extra_revenue NUMERIC(14,2),
  extra_cost NUMERIC(14,2),
  profit NUMERIC(14,2),
  vehicle_id BIGINT,
  pickup_seq INT,
  delivery_seq INT,
  PRIMARY KEY (match_id),
  UNIQUE (result_id, order_id),
  CONSTRAINT ck_backhaul_matches_t1 CHECK (pickup_seq IS NULL OR delivery_seq IS NULL OR pickup_seq<delivery_seq),
  CONSTRAINT ck_backhaul_matches_t2 CHECK (profit IS NULL OR extra_revenue IS NULL OR extra_cost IS NULL OR profit=extra_revenue-extra_cost),
  FOREIGN KEY (result_id) REFERENCES Optimization_Results(result_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Backhaul_Matches.match_id IS 'Mã';
COMMENT ON COLUMN Backhaul_Matches.result_id IS 'Phương án';
COMMENT ON COLUMN Backhaul_Matches.order_id IS 'Đơn ứng viên';
COMMENT ON COLUMN Backhaul_Matches.extra_distance_km IS 'Quãng đường tăng thêm';
COMMENT ON COLUMN Backhaul_Matches.extra_revenue IS 'Doanh thu tăng thêm';
COMMENT ON COLUMN Backhaul_Matches.extra_cost IS 'Chi phí tăng thêm';
COMMENT ON COLUMN Backhaul_Matches.profit IS 'Lợi nhuận tăng thêm của đơn (snapshot)';
COMMENT ON COLUMN Backhaul_Matches.vehicle_id IS 'Xe chở đơn trong phương án';
COMMENT ON COLUMN Backhaul_Matches.pickup_seq IS 'Thứ tự lấy';
COMMENT ON COLUMN Backhaul_Matches.delivery_seq IS 'Thứ tự giao';
COMMENT ON TABLE Backhaul_Matches IS 'Chỉ số tăng thêm của từng đơn trong phương án chiều về';

-- [Lập kế hoạch & tối ưu chiều về] Đơn ứng viên và kết quả sàng lọc/tương thích  (nguồn: FR-046, 056..062, 064)
CREATE TABLE Planning_Candidates (
  run_id BIGINT NOT NULL,
  order_id BIGINT NOT NULL,
  is_eligible BOOLEAN NOT NULL,
  ok_location BOOLEAN,
  ok_direction BOOLEAN,
  ok_weight BOOLEAN,
  ok_volume BOOLEAN,
  ok_cargo BOOLEAN,
  ok_time BOOLEAN,
  distance_to_route_km NUMERIC(10,2) CONSTRAINT ck_planning_candidates_distance_to_route_km CHECK (distance_to_route_km>=0),
  reject_reason VARCHAR(30) CONSTRAINT ck_planning_candidates_reject_reason CHECK (reject_reason IN ('Vị trí','Hướng vận chuyển','Tải trọng','Thể tích','Loại hàng','Thời gian','Không có xe phù hợp','Khoảng cách','Không có lợi nhuận','Khác')),
  checked_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (run_id, order_id),
  CONSTRAINT ck_planning_candidates_t1 CHECK (is_eligible=(reject_reason IS NULL)),
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Planning_Candidates.run_id IS 'Lần chạy';
COMMENT ON COLUMN Planning_Candidates.order_id IS 'Đơn hàng';
COMMENT ON COLUMN Planning_Candidates.is_eligible IS 'Đạt sàng lọc';
COMMENT ON COLUMN Planning_Candidates.ok_location IS 'Đạt vị trí';
COMMENT ON COLUMN Planning_Candidates.ok_direction IS 'Đạt hướng vận chuyển';
COMMENT ON COLUMN Planning_Candidates.ok_weight IS 'Đạt tải trọng';
COMMENT ON COLUMN Planning_Candidates.ok_volume IS 'Đạt thể tích';
COMMENT ON COLUMN Planning_Candidates.ok_cargo IS 'Đạt loại hàng';
COMMENT ON COLUMN Planning_Candidates.ok_time IS 'Đạt thời gian';
COMMENT ON COLUMN Planning_Candidates.distance_to_route_km IS 'Khoảng cách tới tuyến';
COMMENT ON COLUMN Planning_Candidates.reject_reason IS 'Lý do loại / chưa phân bổ';
COMMENT ON COLUMN Planning_Candidates.checked_at IS 'Thời điểm kiểm tra';
COMMENT ON TABLE Planning_Candidates IS 'Đơn ứng viên và kết quả sàng lọc/tương thích';

-- [Lập kế hoạch & tối ưu chiều về] Đơn hàng thuộc tổ hợp  (nguồn: FR-061)
CREATE TABLE Combo_Orders (
  combo_id BIGINT NOT NULL,
  run_id BIGINT NOT NULL,
  order_id BIGINT NOT NULL,
  PRIMARY KEY (combo_id, order_id),
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT,
  FOREIGN KEY (run_id, order_id) REFERENCES Planning_Candidates(run_id, order_id) ON DELETE RESTRICT,
  FOREIGN KEY (combo_id, run_id) REFERENCES Candidate_Combos(combo_id, run_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Combo_Orders.combo_id IS 'Tổ hợp';
COMMENT ON COLUMN Combo_Orders.run_id IS 'Lần chạy (khóa ghép)';
COMMENT ON COLUMN Combo_Orders.order_id IS 'Đơn hàng';
COMMENT ON TABLE Combo_Orders IS 'Đơn hàng thuộc tổ hợp';

-- [Lập kế hoạch & tối ưu chiều về] Xe/tài xế/tuyến của từng xe trong một phương án (phương án nhiều xe)  (nguồn: FR-061, 067, 077, 081, 085)
CREATE TABLE Result_Vehicles (
  result_id BIGINT NOT NULL,
  vehicle_id BIGINT NOT NULL,
  driver_id BIGINT,
  route_id BIGINT UNIQUE,
  backhaul_trip_id BIGINT UNIQUE,
  PRIMARY KEY (result_id, vehicle_id),
  FOREIGN KEY (result_id) REFERENCES Optimization_Results(result_id) ON DELETE RESTRICT,
  FOREIGN KEY (vehicle_id) REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  FOREIGN KEY (driver_id) REFERENCES Drivers(driver_id) ON DELETE RESTRICT,
  FOREIGN KEY (route_id) REFERENCES Routes(route_id) ON DELETE RESTRICT,
  FOREIGN KEY (backhaul_trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Result_Vehicles.result_id IS 'Phương án';
COMMENT ON COLUMN Result_Vehicles.vehicle_id IS 'Xe';
COMMENT ON COLUMN Result_Vehicles.driver_id IS 'Tài xế';
COMMENT ON COLUMN Result_Vehicles.route_id IS 'Tuyến của xe này';
COMMENT ON COLUMN Result_Vehicles.backhaul_trip_id IS 'Chuyến về tạo ra khi xác nhận (nơi DUY NHẤT lưu chuyến về của phương án)';
COMMENT ON TABLE Result_Vehicles IS 'Xe/tài xế/tuyến của từng xe trong một phương án (phương án nhiều xe)';

-- [Lập kế hoạch & tối ưu chiều về] Chi phí theo khoản mục của phương án đề xuất hoặc phương án cơ sở quay về rỗng  (nguồn: FR-076, 086, 088, 096, 097)
CREATE TABLE Plan_Costs (
  plan_cost_id BIGINT GENERATED ALWAYS AS IDENTITY,
  owner_type VARCHAR(12) NOT NULL CONSTRAINT ck_plan_costs_owner_type CHECK (owner_type IN ('Phương án','Cơ sở')),
  result_id BIGINT,
  run_id BIGINT,
  category_id BIGINT NOT NULL,
  amount NUMERIC(14,2) NOT NULL CONSTRAINT ck_plan_costs_amount CHECK (amount>=0),
  param_id BIGINT,
  PRIMARY KEY (plan_cost_id),
  UNIQUE (plan_cost_id, category_id),
  CONSTRAINT ck_plan_costs_t1 CHECK ((owner_type='Phương án')=(result_id IS NOT NULL)),
  CONSTRAINT ck_plan_costs_t2 CHECK ((owner_type='Cơ sở')=(run_id IS NOT NULL)),
  FOREIGN KEY (result_id) REFERENCES Optimization_Results(result_id) ON DELETE RESTRICT,
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (category_id) REFERENCES Cost_Categories(category_id) ON DELETE RESTRICT,
  FOREIGN KEY (param_id) REFERENCES Cost_Parameters(param_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Plan_Costs.plan_cost_id IS 'Mã';
COMMENT ON COLUMN Plan_Costs.owner_type IS 'Loại chủ sở hữu';
COMMENT ON COLUMN Plan_Costs.result_id IS 'Phương án';
COMMENT ON COLUMN Plan_Costs.run_id IS 'Lần chạy (chi phí cơ sở quay về rỗng)';
COMMENT ON COLUMN Plan_Costs.category_id IS 'Khoản mục';
COMMENT ON COLUMN Plan_Costs.amount IS 'Số tiền ước tính (snapshot)';
COMMENT ON COLUMN Plan_Costs.param_id IS 'Định mức đã dùng để tính';
COMMENT ON TABLE Plan_Costs IS 'Chi phí theo khoản mục của phương án đề xuất hoặc phương án cơ sở quay về rỗng';

-- [Lập kế hoạch & tối ưu chiều về] Đơn bắt buộc phải có trong một lần lập kế hoạch  (nguồn: FR-039, 070)
CREATE TABLE Planning_Run_Mandatory_Orders (
  run_id BIGINT NOT NULL,
  order_id BIGINT NOT NULL,
  PRIMARY KEY (run_id, order_id),
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Planning_Run_Mandatory_Orders.run_id IS 'Lần chạy';
COMMENT ON COLUMN Planning_Run_Mandatory_Orders.order_id IS 'Đơn bắt buộc';
COMMENT ON TABLE Planning_Run_Mandatory_Orders IS 'Đơn bắt buộc phải có trong một lần lập kế hoạch';

-- [Thực hiện & sự cố] Sự cố vận chuyển  (nguồn: FR-114, 124, 129, 131)
CREATE TABLE Incidents (
  incident_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  order_id BIGINT,
  incident_type VARCHAR(20) NOT NULL CONSTRAINT ck_incidents_incident_type CHECK (incident_type IN ('Hỏng xe','Tai nạn','Kẹt xe','Hàng hư hỏng','Từ chối nhận hàng','Thời tiết','Khác')),
  occurred_at TIMESTAMPTZ NOT NULL,
  location_id BIGINT,
  description VARCHAR(1000) NOT NULL,
  status VARCHAR(12) NOT NULL CONSTRAINT ck_incidents_status CHECK (status IN ('Mới','Đang xử lý','Đã xử lý')),
  reported_by BIGINT NOT NULL,
  PRIMARY KEY (incident_id),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT,
  FOREIGN KEY (location_id) REFERENCES Locations(location_id) ON DELETE RESTRICT,
  FOREIGN KEY (reported_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Incidents.incident_id IS 'Mã sự cố';
COMMENT ON COLUMN Incidents.trip_id IS 'Chuyến';
COMMENT ON COLUMN Incidents.order_id IS 'Đơn hàng liên quan';
COMMENT ON COLUMN Incidents.incident_type IS 'Loại sự cố';
COMMENT ON COLUMN Incidents.occurred_at IS 'Thời điểm';
COMMENT ON COLUMN Incidents.location_id IS 'Địa điểm';
COMMENT ON COLUMN Incidents.description IS 'Mô tả';
COMMENT ON COLUMN Incidents.status IS 'Trạng thái xử lý';
COMMENT ON COLUMN Incidents.reported_by IS 'Người báo';
COMMENT ON TABLE Incidents IS 'Sự cố vận chuyển';

-- [Thực hiện & sự cố] Lịch sử xử lý sự cố  (nguồn: FR-124)
CREATE TABLE Incident_Actions (
  action_id BIGINT GENERATED ALWAYS AS IDENTITY,
  incident_id BIGINT NOT NULL,
  action_at TIMESTAMPTZ NOT NULL,
  performed_by BIGINT NOT NULL,
  action_text VARCHAR(500) NOT NULL,
  outcome VARCHAR(255),
  PRIMARY KEY (action_id),
  FOREIGN KEY (incident_id) REFERENCES Incidents(incident_id) ON DELETE RESTRICT,
  FOREIGN KEY (performed_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Incident_Actions.action_id IS 'Mã';
COMMENT ON COLUMN Incident_Actions.incident_id IS 'Sự cố';
COMMENT ON COLUMN Incident_Actions.action_at IS 'Thời điểm';
COMMENT ON COLUMN Incident_Actions.performed_by IS 'Người xử lý';
COMMENT ON COLUMN Incident_Actions.action_text IS 'Nội dung xử lý';
COMMENT ON COLUMN Incident_Actions.outcome IS 'Kết quả';
COMMENT ON TABLE Incident_Actions IS 'Lịch sử xử lý sự cố';

-- [Thực hiện & sự cố] Chứng từ giao nhận / tài liệu đơn hàng  (nguồn: FR-115, 123, 124)
CREATE TABLE Delivery_Documents (
  doc_id BIGINT GENERATED ALWAYS AS IDENTITY,
  order_id BIGINT NOT NULL,
  stop_id BIGINT,
  doc_type VARCHAR(20) NOT NULL CONSTRAINT ck_delivery_documents_doc_type CHECK (doc_type IN ('Hình ảnh','Biên bản','Xác nhận','Tài liệu đơn hàng')),
  file_name VARCHAR(255) NOT NULL,
  file_path VARCHAR(500) NOT NULL,
  confirmed_by_name VARCHAR(100),
  confirmed_at TIMESTAMPTZ,
  uploaded_by BIGINT NOT NULL,
  uploaded_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (doc_id),
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT,
  FOREIGN KEY (uploaded_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (stop_id, order_id) REFERENCES Trip_Stops(stop_id, order_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Delivery_Documents.doc_id IS 'Mã chứng từ';
COMMENT ON COLUMN Delivery_Documents.order_id IS 'Đơn hàng';
COMMENT ON COLUMN Delivery_Documents.stop_id IS 'Điểm dừng (nếu có)';
COMMENT ON COLUMN Delivery_Documents.doc_type IS 'Loại';
COMMENT ON COLUMN Delivery_Documents.file_name IS 'Tên tệp';
COMMENT ON COLUMN Delivery_Documents.file_path IS 'Đường dẫn lưu trữ';
COMMENT ON COLUMN Delivery_Documents.confirmed_by_name IS 'Người nhận xác nhận';
COMMENT ON COLUMN Delivery_Documents.confirmed_at IS 'Thời điểm xác nhận';
COMMENT ON COLUMN Delivery_Documents.uploaded_by IS 'Người tải lên';
COMMENT ON COLUMN Delivery_Documents.uploaded_at IS 'Ngày tải lên';
COMMENT ON TABLE Delivery_Documents IS 'Chứng từ giao nhận / tài liệu đơn hàng';

-- [Thực hiện & sự cố] Cảnh báo chậm trễ  (nguồn: FR-125, 126, 132 (UC-708/709))
CREATE TABLE Alerts (
  alert_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  order_id BIGINT,
  alert_type VARCHAR(15) NOT NULL CONSTRAINT ck_alerts_alert_type CHECK (alert_type IN ('Nguy cơ chậm','Đã chậm')),
  delay_minutes INT NOT NULL CONSTRAINT ck_alerts_delay_minutes CHECK (delay_minutes>=0),
  created_at TIMESTAMPTZ NOT NULL,
  status VARCHAR(10) NOT NULL CONSTRAINT ck_alerts_status CHECK (status IN ('Mới','Đã xem','Đã xử lý')),
  acknowledged_by BIGINT,
  acknowledged_at TIMESTAMPTZ,
  PRIMARY KEY (alert_id),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE RESTRICT,
  FOREIGN KEY (acknowledged_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Alerts.alert_id IS 'Mã cảnh báo';
COMMENT ON COLUMN Alerts.trip_id IS 'Chuyến';
COMMENT ON COLUMN Alerts.order_id IS 'Đơn hàng';
COMMENT ON COLUMN Alerts.alert_type IS 'Loại';
COMMENT ON COLUMN Alerts.delay_minutes IS 'Số phút chậm/nguy cơ';
COMMENT ON COLUMN Alerts.created_at IS 'Phát sinh';
COMMENT ON COLUMN Alerts.status IS 'Trạng thái';
COMMENT ON COLUMN Alerts.acknowledged_by IS 'Người xem';
COMMENT ON COLUMN Alerts.acknowledged_at IS 'Thời điểm xem';
COMMENT ON TABLE Alerts IS 'Cảnh báo chậm trễ';

-- [Kinh tế, chi phí & báo cáo] Chi phí của chuyến (dự kiến / thực tế)  (nguồn: FR-072, 094, 102, 103, 105, 108)
CREATE TABLE Costs (
  cost_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  category_id BIGINT NOT NULL,
  nature VARCHAR(10) NOT NULL CONSTRAINT ck_costs_nature CHECK (nature IN ('Dự kiến','Thực tế')),
  unit_price NUMERIC(14,2),
  quantity NUMERIC(12,3),
  param_id BIGINT,
  amount NUMERIC(14,2) NOT NULL CONSTRAINT ck_costs_amount CHECK (amount>=0),
  incurred_at DATE NOT NULL,
  note VARCHAR(255),
  is_backhaul_incremental BOOLEAN NOT NULL DEFAULT FALSE,
  document_ref VARCHAR(500),
  recorded_by BIGINT,
  data_source VARCHAR(10) NOT NULL DEFAULT 'Thực tế' CONSTRAINT ck_costs_data_source CHECK (data_source IN ('Thực tế','Giả lập','Nhập tay')),
  PRIMARY KEY (cost_id),
  UNIQUE (cost_id, trip_id, category_id),
  CONSTRAINT ck_costs_t1 CHECK (unit_price IS NULL OR quantity IS NULL OR amount=ROUND(unit_price*quantity,2)),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (category_id) REFERENCES Cost_Categories(category_id) ON DELETE RESTRICT,
  FOREIGN KEY (recorded_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (param_id, category_id) REFERENCES Cost_Parameters(param_id, category_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Costs.cost_id IS 'Mã chi phí';
COMMENT ON COLUMN Costs.trip_id IS 'Chuyến';
COMMENT ON COLUMN Costs.category_id IS 'Khoản mục';
COMMENT ON COLUMN Costs.nature IS 'Tính chất';
COMMENT ON COLUMN Costs.unit_price IS 'Đơn giá';
COMMENT ON COLUMN Costs.quantity IS 'Số lượng';
COMMENT ON COLUMN Costs.param_id IS 'Định mức đã áp dụng (NULL nếu nhập tay theo chứng từ)';
COMMENT ON COLUMN Costs.amount IS 'Số tiền';
COMMENT ON COLUMN Costs.incurred_at IS 'Ngày phát sinh';
COMMENT ON COLUMN Costs.note IS 'Ghi chú';
COMMENT ON COLUMN Costs.is_backhaul_incremental IS 'Chi phí phát sinh thêm do nhận đơn chiều về';
COMMENT ON COLUMN Costs.document_ref IS 'Chứng từ chi phí (đường dẫn/số chứng từ)';
COMMENT ON COLUMN Costs.recorded_by IS 'Người ghi nhận';
COMMENT ON COLUMN Costs.data_source IS 'Nhãn nguồn dữ liệu';
COMMENT ON TABLE Costs IS 'Chi phí của chuyến (dự kiến / thực tế)';

-- [Kinh tế, chi phí & báo cáo] Kết quả kinh tế dự kiến/thực tế của chuyến  (nguồn: FR-095..110)
CREATE TABLE Economic_Results (
  econ_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  nature VARCHAR(10) NOT NULL CONSTRAINT ck_economic_results_nature CHECK (nature IN ('Dự kiến','Thực tế')),
  revenue NUMERIC(14,2) NOT NULL,
  total_cost NUMERIC(14,2) NOT NULL CONSTRAINT ck_economic_results_total_cost CHECK (total_cost>=0),
  contribution_profit NUMERIC(14,2) NOT NULL,
  calculated_at TIMESTAMPTZ NOT NULL,
  calculated_by BIGINT,
  data_source VARCHAR(10) NOT NULL DEFAULT 'Thực tế' CONSTRAINT ck_economic_results_data_source CHECK (data_source IN ('Thực tế','Giả lập','Nhập tay')),
  PRIMARY KEY (econ_id),
  UNIQUE (trip_id, nature),
  CONSTRAINT ck_economic_results_t1 CHECK (contribution_profit=revenue-total_cost),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (calculated_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Economic_Results.econ_id IS 'Mã';
COMMENT ON COLUMN Economic_Results.trip_id IS 'Chuyến';
COMMENT ON COLUMN Economic_Results.nature IS 'Tính chất';
COMMENT ON COLUMN Economic_Results.revenue IS 'Doanh thu';
COMMENT ON COLUMN Economic_Results.total_cost IS 'Tổng chi phí';
COMMENT ON COLUMN Economic_Results.contribution_profit IS 'Lợi nhuận đóng góp (snapshot)';
COMMENT ON COLUMN Economic_Results.calculated_at IS 'Thời điểm tính';
COMMENT ON COLUMN Economic_Results.calculated_by IS 'Người tính';
COMMENT ON COLUMN Economic_Results.data_source IS 'Nhãn nguồn dữ liệu';
COMMENT ON TABLE Economic_Results IS 'Kết quả kinh tế dự kiến/thực tế của chuyến';

-- [Kinh tế, chi phí & báo cáo] Nguyên nhân chênh lệch chi phí theo khoản mục  (nguồn: FR-103 (UC-608))
CREATE TABLE Cost_Variance_Notes (
  note_id BIGINT GENERATED ALWAYS AS IDENTITY,
  trip_id BIGINT NOT NULL,
  category_id BIGINT NOT NULL,
  cost_id BIGINT,
  plan_cost_id BIGINT,
  cause VARCHAR(500) NOT NULL,
  recorded_by BIGINT NOT NULL,
  recorded_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (note_id),
  UNIQUE (trip_id, category_id),
  FOREIGN KEY (trip_id) REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  FOREIGN KEY (category_id) REFERENCES Cost_Categories(category_id) ON DELETE RESTRICT,
  FOREIGN KEY (recorded_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (cost_id, trip_id, category_id) REFERENCES Costs(cost_id, trip_id, category_id) ON DELETE RESTRICT,
  FOREIGN KEY (plan_cost_id, category_id) REFERENCES Plan_Costs(plan_cost_id, category_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Cost_Variance_Notes.note_id IS 'Mã';
COMMENT ON COLUMN Cost_Variance_Notes.trip_id IS 'Chuyến';
COMMENT ON COLUMN Cost_Variance_Notes.category_id IS 'Khoản mục';
COMMENT ON COLUMN Cost_Variance_Notes.cost_id IS 'Khoản chi thực tế liên quan';
COMMENT ON COLUMN Cost_Variance_Notes.plan_cost_id IS 'Khoản chi ước tính liên quan';
COMMENT ON COLUMN Cost_Variance_Notes.cause IS 'Nguyên nhân';
COMMENT ON COLUMN Cost_Variance_Notes.recorded_by IS 'Người ghi';
COMMENT ON COLUMN Cost_Variance_Notes.recorded_at IS 'Thời điểm';
COMMENT ON TABLE Cost_Variance_Notes IS 'Nguyên nhân chênh lệch chi phí theo khoản mục';

-- [Kinh tế, chi phí & báo cáo] Mẫu báo cáo  (nguồn: FR-153, 154)
CREATE TABLE Report_Templates (
  template_id BIGINT GENERATED ALWAYS AS IDENTITY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(150) NOT NULL,
  description VARCHAR(500),
  period_type VARCHAR(10) NOT NULL CONSTRAINT ck_report_templates_period_type CHECK (period_type IN ('Ngày','Tuần','Tháng','Quý','Năm','Tùy chọn')),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_report_templates_version CHECK (version>=1),
  PRIMARY KEY (template_id)
);
COMMENT ON COLUMN Report_Templates.template_id IS 'Mã mẫu';
COMMENT ON COLUMN Report_Templates.code IS 'Mã mẫu';
COMMENT ON COLUMN Report_Templates.name IS 'Tên báo cáo';
COMMENT ON COLUMN Report_Templates.description IS 'Mô tả mẫu (chỉ tiêu nằm ở Report_Template_Indicators)';
COMMENT ON COLUMN Report_Templates.period_type IS 'Kỳ báo cáo';
COMMENT ON COLUMN Report_Templates.is_active IS 'Đang dùng';
COMMENT ON COLUMN Report_Templates.version IS 'Số phiên bản bản ghi (khóa lạc quan, NFR-056)';
COMMENT ON TABLE Report_Templates IS 'Mẫu báo cáo';

-- [Kinh tế, chi phí & báo cáo] Danh mục chỉ tiêu báo cáo  (nguồn: FR-153; UC-813)
CREATE TABLE Indicator_Catalog (
  indicator_code VARCHAR(30),
  name VARCHAR(150) NOT NULL,
  unit VARCHAR(20),
  description VARCHAR(500),
  PRIMARY KEY (indicator_code)
);
COMMENT ON COLUMN Indicator_Catalog.indicator_code IS 'Mã chỉ tiêu';
COMMENT ON COLUMN Indicator_Catalog.name IS 'Tên chỉ tiêu';
COMMENT ON COLUMN Indicator_Catalog.unit IS 'Đơn vị tính';
COMMENT ON COLUMN Indicator_Catalog.description IS 'Cách tính/ý nghĩa';
COMMENT ON TABLE Indicator_Catalog IS 'Danh mục chỉ tiêu báo cáo';

-- [Kinh tế, chi phí & báo cáo] Chỉ tiêu thuộc mẫu báo cáo (liên kết N–N)  (nguồn: FR-153; UC-813)
CREATE TABLE Report_Template_Indicators (
  template_id BIGINT NOT NULL,
  indicator_code VARCHAR(30) NOT NULL,
  display_order INT NOT NULL CONSTRAINT ck_report_template_indicators_display_order CHECK (display_order>0),
  PRIMARY KEY (template_id, indicator_code),
  UNIQUE (template_id, display_order),
  FOREIGN KEY (template_id) REFERENCES Report_Templates(template_id) ON DELETE RESTRICT,
  FOREIGN KEY (indicator_code) REFERENCES Indicator_Catalog(indicator_code) ON DELETE RESTRICT
);
COMMENT ON COLUMN Report_Template_Indicators.template_id IS 'Mẫu báo cáo';
COMMENT ON COLUMN Report_Template_Indicators.indicator_code IS 'Chỉ tiêu';
COMMENT ON COLUMN Report_Template_Indicators.display_order IS 'Thứ tự hiển thị';
COMMENT ON TABLE Report_Template_Indicators IS 'Chỉ tiêu thuộc mẫu báo cáo (liên kết N–N)';

-- [Cấu hình, tích hợp & vận hành] Tham số cấu hình hệ thống (ngưỡng, thời gian, chính sách lưu trữ)  (nguồn: NFR-032, 044, 057; FR-176..178; UC-009)
CREATE TABLE System_Settings (
  setting_key VARCHAR(60),
  setting_value VARCHAR(255) NOT NULL,
  value_type VARCHAR(8) NOT NULL CONSTRAINT ck_system_settings_value_type CHECK (value_type IN ('int','decimal','bool','text')),
  unit VARCHAR(20),
  min_value NUMERIC(14,2),
  max_value NUMERIC(14,2),
  description VARCHAR(255) NOT NULL,
  updated_by BIGINT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version INT NOT NULL DEFAULT 1 CONSTRAINT ck_system_settings_version CHECK (version>=1),
  PRIMARY KEY (setting_key),
  CONSTRAINT ck_system_settings_t1 CHECK (min_value IS NULL OR max_value IS NULL OR min_value<=max_value),
  FOREIGN KEY (updated_by) REFERENCES Users(user_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN System_Settings.setting_key IS 'Khóa tham số';
COMMENT ON COLUMN System_Settings.setting_value IS 'Giá trị';
COMMENT ON COLUMN System_Settings.value_type IS 'Kiểu giá trị';
COMMENT ON COLUMN System_Settings.unit IS 'Đơn vị';
COMMENT ON COLUMN System_Settings.min_value IS 'Giá trị tối thiểu cho phép';
COMMENT ON COLUMN System_Settings.max_value IS 'Giá trị tối đa cho phép';
COMMENT ON COLUMN System_Settings.description IS 'Ý nghĩa';
COMMENT ON COLUMN System_Settings.updated_by IS 'Người sửa gần nhất';
COMMENT ON COLUMN System_Settings.updated_at IS 'Sửa lần cuối';
COMMENT ON COLUMN System_Settings.version IS 'Số phiên bản (khóa lạc quan)';
COMMENT ON TABLE System_Settings IS 'Tham số cấu hình hệ thống (ngưỡng, thời gian, chính sách lưu trữ)';

-- [Cấu hình, tích hợp & vận hành] Nhật ký gọi dịch vụ bên ngoài (bản đồ, GPS, thông báo…)  (nguồn: NFR-022, 023, 057; UC-011, UC-012)
CREATE TABLE Integration_Logs (
  log_id BIGINT GENERATED ALWAYS AS IDENTITY,
  service_name VARCHAR(20) NOT NULL CONSTRAINT ck_integration_logs_service_name CHECK (service_name IN ('Bản đồ','GPS','Email','SMS','Khác')),
  operation VARCHAR(60) NOT NULL,
  requested_at TIMESTAMPTZ NOT NULL,
  duration_ms INT CONSTRAINT ck_integration_logs_duration_ms CHECK (duration_ms>=0),
  result VARCHAR(10) NOT NULL CONSTRAINT ck_integration_logs_result CHECK (result IN ('Thành công','Thất bại','Quá hạn')),
  http_status SMALLINT,
  error_message VARCHAR(500),
  triggered_by BIGINT,
  run_id BIGINT,
  PRIMARY KEY (log_id),
  CONSTRAINT ck_integration_logs_t1 CHECK (result='Thành công' OR error_message IS NOT NULL),
  FOREIGN KEY (triggered_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (run_id) REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Integration_Logs.log_id IS 'Mã nhật ký';
COMMENT ON COLUMN Integration_Logs.service_name IS 'Dịch vụ';
COMMENT ON COLUMN Integration_Logs.operation IS 'Thao tác gọi';
COMMENT ON COLUMN Integration_Logs.requested_at IS 'Thời điểm gọi';
COMMENT ON COLUMN Integration_Logs.duration_ms IS 'Thời gian phản hồi (ms)';
COMMENT ON COLUMN Integration_Logs.result IS 'Kết quả';
COMMENT ON COLUMN Integration_Logs.http_status IS 'Mã trạng thái HTTP (nếu có)';
COMMENT ON COLUMN Integration_Logs.error_message IS 'Lỗi (khi không thành công)';
COMMENT ON COLUMN Integration_Logs.triggered_by IS 'Người kích hoạt (NULL = hệ thống)';
COMMENT ON COLUMN Integration_Logs.run_id IS 'Lần lập kế hoạch liên quan';
COMMENT ON TABLE Integration_Logs IS 'Nhật ký gọi dịch vụ bên ngoài (bản đồ, GPS, thông báo…)';

-- [Cấu hình, tích hợp & vận hành] Lịch sử sao lưu và khôi phục dữ liệu  (nguồn: NFR-012, 026, 042; UC-010, UC-011)
CREATE TABLE Backup_Jobs (
  backup_id BIGINT GENERATED ALWAYS AS IDENTITY,
  job_type VARCHAR(10) NOT NULL CONSTRAINT ck_backup_jobs_job_type CHECK (job_type IN ('Sao lưu','Khôi phục')),
  trigger_type VARCHAR(10) NOT NULL CONSTRAINT ck_backup_jobs_trigger_type CHECK (trigger_type IN ('Tự động','Thủ công')),
  started_at TIMESTAMPTZ NOT NULL,
  finished_at TIMESTAMPTZ,
  result VARCHAR(10) NOT NULL CONSTRAINT ck_backup_jobs_result CHECK (result IN ('Đang chạy','Thành công','Thất bại')),
  size_bytes BIGINT CONSTRAINT ck_backup_jobs_size_bytes CHECK (size_bytes>=0),
  file_ref VARCHAR(500),
  checksum VARCHAR(64),
  retain_until DATE,
  restored_from_backup_id BIGINT,
  requested_by BIGINT,
  verification_id BIGINT,
  error_message VARCHAR(500),
  PRIMARY KEY (backup_id),
  CONSTRAINT ck_backup_jobs_t1 CHECK ((job_type='Khôi phục')=(restored_from_backup_id IS NOT NULL)),
  CONSTRAINT ck_backup_jobs_t2 CHECK (finished_at IS NULL OR finished_at>=started_at),
  CONSTRAINT ck_backup_jobs_t3 CHECK (result<>'Thất bại' OR error_message IS NOT NULL),
  CONSTRAINT ck_backup_jobs_t4 CHECK (trigger_type='Tự động' OR (requested_by IS NOT NULL AND verification_id IS NOT NULL)),
  FOREIGN KEY (restored_from_backup_id) REFERENCES Backup_Jobs(backup_id) ON DELETE RESTRICT,
  FOREIGN KEY (requested_by) REFERENCES Users(user_id) ON DELETE RESTRICT,
  FOREIGN KEY (verification_id) REFERENCES Step_Up_Verifications(verification_id) ON DELETE RESTRICT
);
COMMENT ON COLUMN Backup_Jobs.backup_id IS 'Mã tác vụ';
COMMENT ON COLUMN Backup_Jobs.job_type IS 'Loại tác vụ';
COMMENT ON COLUMN Backup_Jobs.trigger_type IS 'Cách kích hoạt';
COMMENT ON COLUMN Backup_Jobs.started_at IS 'Bắt đầu';
COMMENT ON COLUMN Backup_Jobs.finished_at IS 'Kết thúc';
COMMENT ON COLUMN Backup_Jobs.result IS 'Kết quả';
COMMENT ON COLUMN Backup_Jobs.size_bytes IS 'Dung lượng tệp sao lưu';
COMMENT ON COLUMN Backup_Jobs.file_ref IS 'Vị trí lưu tệp sao lưu';
COMMENT ON COLUMN Backup_Jobs.checksum IS 'Mã kiểm tra toàn vẹn (SHA-256)';
COMMENT ON COLUMN Backup_Jobs.retain_until IS 'Giữ bản sao lưu đến ngày';
COMMENT ON COLUMN Backup_Jobs.restored_from_backup_id IS 'Bản sao lưu được khôi phục (khi job_type=Khôi phục)';
COMMENT ON COLUMN Backup_Jobs.requested_by IS 'Người yêu cầu (NULL = lịch tự động)';
COMMENT ON COLUMN Backup_Jobs.verification_id IS 'Phiên xác thực lại cho thao tác thủ công';
COMMENT ON COLUMN Backup_Jobs.error_message IS 'Lỗi (khi thất bại)';
COMMENT ON TABLE Backup_Jobs IS 'Lịch sử sao lưu và khôi phục dữ liệu';

-- FK vòng (Trips <-> Planning_Runs) thêm sau khi cả hai bảng đã tạo

-- Chỉ mục cho khóa ngoại và truy vấn thường gặp
CREATE INDEX ix_users_role_id ON Users(role_id);
CREATE INDEX ix_users_org_unit_id ON Users(org_unit_id);
CREATE INDEX ix_audit_logs_user_id ON Audit_Logs(user_id);
CREATE INDEX ix_audit_logs_verification_id ON Audit_Logs(verification_id);
CREATE INDEX ix_locations_customer_id ON Locations(customer_id);
CREATE INDEX ix_cargo_types_required_capability_code ON Cargo_Types(required_capability_code);
CREATE INDEX ix_vehicle_types_min_license_class ON Vehicle_Types(min_license_class);
CREATE INDEX ix_cargo_vehicle_rules_vehicle_type_id ON Cargo_Vehicle_Rules(vehicle_type_id);
CREATE INDEX ix_vehicles_vehicle_type_id ON Vehicles(vehicle_type_id);
CREATE INDEX ix_maintenance_records_vehicle_id ON Maintenance_Records(vehicle_id);
CREATE INDEX ix_drivers_license_class ON Drivers(license_class);
CREATE INDEX ix_driver_schedules_driver_id ON Driver_Schedules(driver_id);
CREATE INDEX ix_cost_parameters_category_id ON Cost_Parameters(category_id);
CREATE INDEX ix_cost_parameters_vehicle_type_id ON Cost_Parameters(vehicle_type_id);
CREATE INDEX ix_orders_customer_id ON Orders(customer_id);
CREATE INDEX ix_orders_cargo_type_id ON Orders(cargo_type_id);
CREATE INDEX ix_orders_pickup_location_id ON Orders(pickup_location_id);
CREATE INDEX ix_orders_delivery_location_id ON Orders(delivery_location_id);
CREATE INDEX ix_orders_preferred_vehicle_type_id ON Orders(preferred_vehicle_type_id);
CREATE INDEX ix_orders_required_capability_code ON Orders(required_capability_code);
CREATE INDEX ix_orders_received_by ON Orders(received_by);
CREATE INDEX ix_order_status_changes_order_id ON Order_Status_Changes(order_id);
CREATE INDEX ix_order_status_changes_changed_by ON Order_Status_Changes(changed_by);
CREATE INDEX ix_trips_vehicle_id ON Trips(vehicle_id);
CREATE INDEX ix_trips_driver_id ON Trips(driver_id);
CREATE INDEX ix_trips_outbound_trip_id ON Trips(outbound_trip_id);
CREATE INDEX ix_trips_start_location_id ON Trips(start_location_id);
CREATE INDEX ix_trips_end_location_id ON Trips(end_location_id);
CREATE INDEX ix_trips_confirmed_by ON Trips(confirmed_by);
CREATE INDEX ix_trip_orders_order_id ON Trip_Orders(order_id);
CREATE INDEX ix_trip_stops_trip_id ON Trip_Stops(trip_id);
CREATE INDEX ix_trip_stops_location_id ON Trip_Stops(location_id);
CREATE INDEX ix_trip_status_changes_trip_id ON Trip_Status_Changes(trip_id);
CREATE INDEX ix_trip_status_changes_changed_by ON Trip_Status_Changes(changed_by);
CREATE INDEX ix_routes_trip_id ON Routes(trip_id);
CREATE INDEX ix_routes_run_id ON Routes(run_id);
CREATE INDEX ix_routes_vehicle_id ON Routes(vehicle_id);
CREATE INDEX ix_route_details_route_id ON Route_Details(route_id);
CREATE INDEX ix_route_details_from_location_id ON Route_Details(from_location_id);
CREATE INDEX ix_route_details_to_location_id ON Route_Details(to_location_id);
CREATE INDEX ix_route_details_order_id ON Route_Details(order_id);
CREATE INDEX ix_optimization_results_run_id ON Optimization_Results(run_id);
CREATE INDEX ix_optimization_results_combo_id ON Optimization_Results(combo_id);
CREATE INDEX ix_optimization_results_confirmed_by ON Optimization_Results(confirmed_by);
CREATE INDEX ix_backhaul_matches_result_id ON Backhaul_Matches(result_id);
CREATE INDEX ix_backhaul_matches_order_id ON Backhaul_Matches(order_id);
CREATE INDEX ix_backhaul_matches_vehicle_id ON Backhaul_Matches(vehicle_id);
CREATE INDEX ix_incidents_trip_id ON Incidents(trip_id);
CREATE INDEX ix_incidents_order_id ON Incidents(order_id);
CREATE INDEX ix_incidents_location_id ON Incidents(location_id);
CREATE INDEX ix_incidents_reported_by ON Incidents(reported_by);
CREATE INDEX ix_incident_actions_incident_id ON Incident_Actions(incident_id);
CREATE INDEX ix_incident_actions_performed_by ON Incident_Actions(performed_by);
CREATE INDEX ix_delivery_documents_order_id ON Delivery_Documents(order_id);
CREATE INDEX ix_delivery_documents_stop_id ON Delivery_Documents(stop_id);
CREATE INDEX ix_delivery_documents_uploaded_by ON Delivery_Documents(uploaded_by);
CREATE INDEX ix_alerts_trip_id ON Alerts(trip_id);
CREATE INDEX ix_alerts_order_id ON Alerts(order_id);
CREATE INDEX ix_alerts_acknowledged_by ON Alerts(acknowledged_by);
CREATE INDEX ix_costs_trip_id ON Costs(trip_id);
CREATE INDEX ix_costs_category_id ON Costs(category_id);
CREATE INDEX ix_costs_param_id ON Costs(param_id);
CREATE INDEX ix_costs_recorded_by ON Costs(recorded_by);
CREATE INDEX ix_economic_results_trip_id ON Economic_Results(trip_id);
CREATE INDEX ix_economic_results_calculated_by ON Economic_Results(calculated_by);
CREATE INDEX ix_cost_variance_notes_trip_id ON Cost_Variance_Notes(trip_id);
CREATE INDEX ix_cost_variance_notes_category_id ON Cost_Variance_Notes(category_id);
CREATE INDEX ix_cost_variance_notes_cost_id ON Cost_Variance_Notes(cost_id);
CREATE INDEX ix_cost_variance_notes_plan_cost_id ON Cost_Variance_Notes(plan_cost_id);
CREATE INDEX ix_cost_variance_notes_recorded_by ON Cost_Variance_Notes(recorded_by);
CREATE INDEX ix_trip_plan_changes_trip_id ON Trip_Plan_Changes(trip_id);
CREATE INDEX ix_trip_plan_changes_stop_id ON Trip_Plan_Changes(stop_id);
CREATE INDEX ix_trip_plan_changes_changed_by ON Trip_Plan_Changes(changed_by);
CREATE INDEX ix_trip_plan_changes_approved_by ON Trip_Plan_Changes(approved_by);
CREATE INDEX ix_planning_runs_base_trip_id ON Planning_Runs(base_trip_id);
CREATE INDEX ix_planning_runs_start_location_id ON Planning_Runs(start_location_id);
CREATE INDEX ix_planning_runs_end_location_id ON Planning_Runs(end_location_id);
CREATE INDEX ix_planning_runs_created_by ON Planning_Runs(created_by);
CREATE INDEX ix_planning_run_vehicles_vehicle_id ON Planning_Run_Vehicles(vehicle_id);
CREATE INDEX ix_planning_run_vehicles_driver_id ON Planning_Run_Vehicles(driver_id);
CREATE INDEX ix_planning_run_vehicles_start_location_id ON Planning_Run_Vehicles(start_location_id);
CREATE INDEX ix_planning_run_vehicles_end_location_id ON Planning_Run_Vehicles(end_location_id);
CREATE INDEX ix_planning_run_vehicles_base_trip_id ON Planning_Run_Vehicles(base_trip_id);
CREATE INDEX ix_planning_candidates_order_id ON Planning_Candidates(order_id);
CREATE INDEX ix_candidate_combos_run_id ON Candidate_Combos(run_id);
CREATE INDEX ix_candidate_combos_vehicle_id ON Candidate_Combos(vehicle_id);
CREATE INDEX ix_combo_orders_run_id ON Combo_Orders(run_id);
CREATE INDEX ix_combo_orders_order_id ON Combo_Orders(order_id);
CREATE INDEX ix_result_vehicles_vehicle_id ON Result_Vehicles(vehicle_id);
CREATE INDEX ix_result_vehicles_driver_id ON Result_Vehicles(driver_id);
CREATE INDEX ix_plan_costs_result_id ON Plan_Costs(result_id);
CREATE INDEX ix_plan_costs_run_id ON Plan_Costs(run_id);
CREATE INDEX ix_plan_costs_category_id ON Plan_Costs(category_id);
CREATE INDEX ix_plan_costs_param_id ON Plan_Costs(param_id);
CREATE INDEX ix_vehicle_capabilities_capability_code ON Vehicle_Capabilities(capability_code);
CREATE INDEX ix_planning_run_mandatory_orders_order_id ON Planning_Run_Mandatory_Orders(order_id);
CREATE INDEX ix_distance_cache_entries_to_location_id ON Distance_Cache_Entries(to_location_id);
CREATE INDEX ix_vehicle_positions_vehicle_id ON Vehicle_Positions(vehicle_id);
CREATE INDEX ix_vehicle_positions_trip_id ON Vehicle_Positions(trip_id);
CREATE INDEX ix_org_units_parent_org_unit_id ON Org_Units(parent_org_unit_id);
CREATE INDEX ix_user_mfa_factors_user_id ON User_Mfa_Factors(user_id);
CREATE INDEX ix_step_up_verifications_user_id ON Step_Up_Verifications(user_id);
CREATE INDEX ix_report_template_indicators_indicator_code ON Report_Template_Indicators(indicator_code);
CREATE INDEX ix_system_settings_updated_by ON System_Settings(updated_by);
CREATE INDEX ix_integration_logs_triggered_by ON Integration_Logs(triggered_by);
CREATE INDEX ix_integration_logs_run_id ON Integration_Logs(run_id);
CREATE INDEX ix_backup_jobs_restored_from_backup_id ON Backup_Jobs(restored_from_backup_id);
CREATE INDEX ix_backup_jobs_requested_by ON Backup_Jobs(requested_by);
CREATE INDEX ix_backup_jobs_verification_id ON Backup_Jobs(verification_id);

-- Chống chồng lấn lịch (FR-079): một xe/tài xế không có hai chuyến chồng thời gian
-- Không dùng btree_gist: so sánh bằng trên số nguyên được viết bằng int8range(x,x,'[]') && để chạy được trên PostgreSQL nhúng (không có contrib).
ALTER TABLE Trips ADD CONSTRAINT ex_trips_vehicle EXCLUDE USING gist (int8range(vehicle_id,vehicle_id,'[]') WITH &&, tstzrange(planned_start,planned_end) WITH &&) WHERE (status<>'Đã hủy');
ALTER TABLE Trips ADD CONSTRAINT ex_trips_driver EXCLUDE USING gist (int8range(driver_id,driver_id,'[]') WITH &&, tstzrange(planned_start,planned_end) WITH &&) WHERE (status<>'Đã hủy');
ALTER TABLE Cost_Parameters ADD CONSTRAINT ex_cost_params_period EXCLUDE USING gist (int8range(category_id,category_id,'[]') WITH &&, int8range(COALESCE(vehicle_type_id,0),COALESCE(vehicle_type_id,0),'[]') WITH &&, daterange(valid_from,COALESCE(valid_to,'infinity'),'[]') WITH &&);

CREATE UNIQUE INDEX ux_trip_orders_active ON Trip_Orders(order_id) WHERE is_active;
CREATE INDEX ix_orders_status ON Orders(status);
CREATE INDEX ix_trips_status ON Trips(status);
CREATE INDEX ix_trips_planned_start ON Trips(planned_start);
CREATE INDEX ix_audit_logs_entity ON Audit_Logs(entity_name, entity_pk);
CREATE INDEX ix_alerts_status ON Alerts(status);
CREATE UNIQUE INDEX ux_user_mfa_active ON User_Mfa_Factors(user_id) WHERE is_active;
CREATE INDEX ix_orders_pending ON Orders(pickup_to) WHERE status='Chờ phân công';
CREATE INDEX ix_orders_received_at ON Orders(received_at DESC);
CREATE INDEX ix_audit_logs_logged_at ON Audit_Logs(logged_at DESC);
CREATE INDEX ix_vehicle_positions_time ON Vehicle_Positions(vehicle_id, recorded_at DESC);
CREATE INDEX ix_integration_logs_time ON Integration_Logs(requested_at DESC);
CREATE INDEX ix_backup_jobs_started ON Backup_Jobs(started_at DESC);
CREATE INDEX ix_costs_trip_nature ON Costs(trip_id, nature);
CREATE INDEX ix_trip_stops_trip_seq ON Trip_Stops(trip_id, sequence_no);

-- Ràng buộc nghiệp vụ cài bằng trigger: xem triggers.sql (R1,R2,R3,R4,R6,R7,R8); R5 (hiệu lực chi phí không chồng) đã là EXCLUDE ex_cost_params_period ở trên.
-- Dữ liệu tham chiếu đề xuất: seed_status_transitions.sql
