-- 05c_orders_ext.sql — G5: lịch sử thay đổi đơn hàng (FR-010), tài liệu đính kèm (FR-005), lô nhập Excel.
CREATE TABLE Order_Changes (
  change_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id BIGINT NOT NULL REFERENCES Orders(order_id) ON DELETE RESTRICT,
  field_name VARCHAR(40) NOT NULL,
  field_label VARCHAR(60) NOT NULL,
  old_value TEXT,
  new_value TEXT,
  version_after INT NOT NULL,
  changed_by BIGINT REFERENCES Users(user_id) ON DELETE RESTRICT,
  changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_order_changes_order ON Order_Changes(order_id, changed_at);
COMMENT ON TABLE Order_Changes IS 'Lịch sử thay đổi nội dung đơn hàng: từng trường, giá trị cũ/mới, người sửa, thời điểm (FR-010)';

CREATE TABLE Order_Attachments (
  attachment_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id BIGINT NOT NULL REFERENCES Orders(order_id) ON DELETE RESTRICT,
  kind VARCHAR(25) NOT NULL DEFAULT 'Khác' CHECK (kind IN ('Hướng dẫn giao nhận','Chứng từ yêu cầu','Hợp đồng','Khác')),
  file_name VARCHAR(200) NOT NULL,
  file_path VARCHAR(500) NOT NULL,
  content_type VARCHAR(100) NOT NULL,
  size_bytes INT NOT NULL CHECK (size_bytes>0),
  uploaded_by BIGINT REFERENCES Users(user_id) ON DELETE RESTRICT,
  uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_order_attach_order ON Order_Attachments(order_id);
COMMENT ON TABLE Order_Attachments IS 'Tài liệu đính kèm đơn hàng (FR-005)';

CREATE TABLE Import_Batches (
  batch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  entity VARCHAR(20) NOT NULL CHECK (entity IN ('customers','locations','orders')),
  file_name VARCHAR(200) NOT NULL,
  total_rows INT NOT NULL,
  ok_rows INT NOT NULL,
  failed_rows INT NOT NULL,
  errors JSONB,
  created_by BIGINT REFERENCES Users(user_id) ON DELETE RESTRICT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE Import_Batches IS 'Lịch sử nhập dữ liệu hàng loạt từ Excel';

-- Lịch sử thay đổi chỉ ghi thêm (không sửa/xóa)
CREATE TRIGGER tg_order_changes_append_only BEFORE UPDATE OR DELETE ON Order_Changes FOR EACH ROW EXECUTE FUNCTION fn_append_only();
