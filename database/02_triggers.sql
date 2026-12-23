-- ============================================================
-- triggers.sql — Ràng buộc nghiệp vụ không biểu diễn được bằng CHECK/FK
-- Nạp SAU schema.sql. (Quy tắc 5 "khoảng hiệu lực chi phí không chồng" đã
-- được cài bằng EXCLUDE ex_cost_params_period trong schema.sql.)
-- ============================================================

-- R2: chuyến về phải trỏ tới chuyến đi gốc có direction='đi'
CREATE FUNCTION fn_trip_outbound_dir() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.outbound_trip_id IS NOT NULL AND
     (SELECT direction FROM Trips WHERE trip_id=NEW.outbound_trip_id) IS DISTINCT FROM 'đi' THEN
    RAISE EXCEPTION 'R2: chuyến gốc % không phải chuyến đi', NEW.outbound_trip_id USING ERRCODE='23514';
  END IF; RETURN NEW; END $$;
CREATE TRIGGER tg_trip_outbound_dir BEFORE INSERT OR UPDATE OF outbound_trip_id ON Trips
  FOR EACH ROW EXECUTE FUNCTION fn_trip_outbound_dir();

-- R1: Result_Vehicles — chuyến về thuộc đúng phương án (chuyến gốc theo từng xe, v2.1)
CREATE FUNCTION fn_result_vehicle_trip() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_base BIGINT; v_out BIGINT; v_combo BIGINT; v_bad INT;
BEGIN
  IF NEW.backhaul_trip_id IS NULL THEN RETURN NEW; END IF;
  SELECT COALESCE(pv.base_trip_id, r.base_trip_id), o.combo_id INTO v_base, v_combo
    FROM Optimization_Results o JOIN Planning_Runs r ON r.run_id=o.run_id
    LEFT JOIN Planning_Run_Vehicles pv ON pv.run_id=r.run_id AND pv.vehicle_id=NEW.vehicle_id
    WHERE o.result_id=NEW.result_id;
  SELECT outbound_trip_id INTO v_out FROM Trips WHERE trip_id=NEW.backhaul_trip_id;
  IF v_out IS DISTINCT FROM v_base THEN
    RAISE EXCEPTION 'R1: outbound_trip_id (%) của chuyến về khác chuyến gốc (%) của xe trong lần chạy', v_out, v_base USING ERRCODE='23514'; END IF;
  SELECT count(*) INTO v_bad FROM Trip_Orders t
    WHERE t.trip_id=NEW.backhaul_trip_id AND t.is_active
      AND NOT EXISTS (SELECT 1 FROM Combo_Orders c WHERE c.combo_id=v_combo AND c.order_id=t.order_id);
  IF v_bad>0 THEN RAISE EXCEPTION 'R1: chuyến về chứa % đơn ngoài tổ hợp của phương án', v_bad USING ERRCODE='23514'; END IF;
  RETURN NEW; END $$;
CREATE TRIGGER tg_result_vehicle_trip BEFORE INSERT OR UPDATE ON Result_Vehicles
  FOR EACH ROW EXECUTE FUNCTION fn_result_vehicle_trip();

-- R3: chuyển trạng thái phải có trong Status_Transitions VÀ liên tục với lịch sử (v2.2)
--     old NULL = khởi tạo, chỉ hợp lệ khi chưa có lịch sử; ngược lại old phải bằng new_status của bản ghi liền trước
--     (nếu chưa có lịch sử thì bằng trạng thái hiện tại của đối tượng). Ứng dụng ghi lịch sử TRƯỚC khi cập nhật status.
CREATE FUNCTION fn_status_transition() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE et TEXT := TG_ARGV[0]; last_st TEXT; cur_st TEXT; has_hist BOOLEAN;
BEGIN
  IF et='order' THEN
    SELECT new_status INTO last_st FROM Order_Status_Changes WHERE order_id=NEW.order_id ORDER BY changed_at DESC, history_id DESC LIMIT 1;
    SELECT status INTO cur_st FROM Orders WHERE order_id=NEW.order_id;
  ELSE
    SELECT new_status INTO last_st FROM Trip_Status_Changes WHERE trip_id=NEW.trip_id ORDER BY changed_at DESC, history_id DESC LIMIT 1;
    SELECT status INTO cur_st FROM Trips WHERE trip_id=NEW.trip_id;
  END IF;
  has_hist := last_st IS NOT NULL;
  IF NEW.old_status IS NULL THEN
    IF has_hist THEN RAISE EXCEPTION 'R3: đã có lịch sử trạng thái, old_status không được NULL' USING ERRCODE='23514'; END IF;
    RETURN NEW;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM Status_Transitions WHERE entity_type=et AND from_status=NEW.old_status AND to_status=NEW.new_status) THEN
    RAISE EXCEPTION 'R3: chuyển trạng thái % không hợp lệ: % -> %', et, NEW.old_status, NEW.new_status USING ERRCODE='23514'; END IF;
  IF NEW.old_status IS DISTINCT FROM COALESCE(last_st,cur_st) THEN
    RAISE EXCEPTION 'R3: old_status (%) không khớp trạng thái hiện tại (%)', NEW.old_status, COALESCE(last_st,cur_st) USING ERRCODE='23514'; END IF;
  RETURN NEW; END $$;
CREATE TRIGGER tg_order_status_transition BEFORE INSERT ON Order_Status_Changes
  FOR EACH ROW EXECUTE FUNCTION fn_status_transition('order');
CREATE TRIGGER tg_trip_status_transition BEFORE INSERT ON Trip_Status_Changes
  FOR EACH ROW EXECUTE FUNCTION fn_status_transition('trip');

-- R4: bảng nhật ký chỉ ghi thêm (append-only)
CREATE FUNCTION fn_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'R4: % là bảng chỉ ghi thêm, không được % ', TG_TABLE_NAME, TG_OP USING ERRCODE='23514'; END $$;
CREATE TRIGGER tg_audit_append_only BEFORE UPDATE OR DELETE ON Audit_Logs FOR EACH ROW EXECUTE FUNCTION fn_append_only();
CREATE TRIGGER tg_ostatus_append_only BEFORE UPDATE OR DELETE ON Order_Status_Changes FOR EACH ROW EXECUTE FUNCTION fn_append_only();
CREATE TRIGGER tg_tstatus_append_only BEFORE UPDATE OR DELETE ON Trip_Status_Changes FOR EACH ROW EXECUTE FUNCTION fn_append_only();

-- R6: khi đổi Orders.status / Trips.status, bản ghi lịch sử mới nhất phải có new_status khớp (kiểm tra cuối giao dịch)
CREATE FUNCTION fn_status_matches_history() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE last_st TEXT; cur_st TEXT;
BEGIN
  IF TG_TABLE_NAME='orders' THEN
    SELECT new_status INTO last_st FROM Order_Status_Changes WHERE order_id=NEW.order_id ORDER BY changed_at DESC, history_id DESC LIMIT 1;
  ELSE
    SELECT new_status INTO last_st FROM Trip_Status_Changes WHERE trip_id=NEW.trip_id ORDER BY changed_at DESC, history_id DESC LIMIT 1;
  END IF;
  -- v2.2: so với trạng thái HIỆN TẠI của dòng (không phải NEW của từng lần UPDATE), để cho phép
  -- nhiều bước chuyển liên tiếp trong cùng một giao dịch (kiểm tra hoãn đến cuối giao dịch).
  IF TG_TABLE_NAME='orders' THEN SELECT status INTO cur_st FROM Orders WHERE order_id=NEW.order_id;
  ELSE SELECT status INTO cur_st FROM Trips WHERE trip_id=NEW.trip_id; END IF;
  IF last_st IS DISTINCT FROM cur_st THEN
    RAISE EXCEPTION 'R6: status % không khớp bản ghi lịch sử mới nhất (%)', cur_st, last_st USING ERRCODE='23514'; END IF;
  RETURN NULL; END $$;
CREATE CONSTRAINT TRIGGER tg_orders_status_hist AFTER UPDATE OF status ON Orders DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION fn_status_matches_history();
CREATE CONSTRAINT TRIGGER tg_trips_status_hist AFTER UPDATE OF status ON Trips DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION fn_status_matches_history();

-- R7: Trip_Plan_Changes.stop_id (nếu có) phải thuộc trip_id
CREATE FUNCTION fn_plan_change_stop() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.stop_id IS NOT NULL AND (SELECT trip_id FROM Trip_Stops WHERE stop_id=NEW.stop_id) IS DISTINCT FROM NEW.trip_id THEN
    RAISE EXCEPTION 'R7: điểm dừng % không thuộc chuyến %', NEW.stop_id, NEW.trip_id USING ERRCODE='23514'; END IF;
  RETURN NEW; END $$;
CREATE TRIGGER tg_plan_change_stop BEFORE INSERT OR UPDATE OF stop_id,trip_id ON Trip_Plan_Changes
  FOR EACH ROW EXECUTE FUNCTION fn_plan_change_stop();

-- R8 (v2.1): nhật ký tích hợp chỉ ghi thêm
CREATE TRIGGER tg_integration_append_only BEFORE UPDATE OR DELETE ON Integration_Logs FOR EACH ROW EXECUTE FUNCTION fn_append_only();
-- R9 (v2.1): xác thực lại chỉ dùng một lần, không sửa lại kết quả
CREATE FUNCTION fn_stepup_once() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.consumed_at IS NOT NULL THEN RAISE EXCEPTION 'R9: phiên xác thực lại % đã được dùng', OLD.verification_id USING ERRCODE='23514'; END IF;
  IF NEW.result IS DISTINCT FROM OLD.result OR NEW.user_id IS DISTINCT FROM OLD.user_id OR NEW.action_code IS DISTINCT FROM OLD.action_code THEN
    RAISE EXCEPTION 'R9: không được sửa kết quả/đối tượng của phiên xác thực lại' USING ERRCODE='23514'; END IF;
  IF NEW.consumed_at IS NOT NULL AND (NEW.consumed_at>NEW.expires_at OR NEW.result<>'Đạt') THEN
    RAISE EXCEPTION 'R9: phiên xác thực lại hết hạn hoặc không đạt' USING ERRCODE='23514'; END IF;
  RETURN NEW; END $$;
CREATE TRIGGER tg_stepup_once BEFORE UPDATE ON Step_Up_Verifications FOR EACH ROW EXECUTE FUNCTION fn_stepup_once();

-- R10 (v2.2): trạng thái khi tạo mới: đơn luôn 'Chờ phân công', chuyến luôn 'Chờ khởi hành'
CREATE FUNCTION fn_initial_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_TABLE_NAME='orders' AND NEW.status<>'Chờ phân công' THEN
    RAISE EXCEPTION 'R10: đơn mới phải ở trạng thái Chờ phân công (đang là %)', NEW.status USING ERRCODE='23514'; END IF;
  IF TG_TABLE_NAME='trips' AND NEW.status<>'Chờ khởi hành' THEN
    RAISE EXCEPTION 'R10: chuyến mới phải ở trạng thái Chờ khởi hành (đang là %)', NEW.status USING ERRCODE='23514'; END IF;
  RETURN NEW; END $$;
CREATE TRIGGER tg_orders_initial_status BEFORE INSERT ON Orders FOR EACH ROW EXECUTE FUNCTION fn_initial_status();
CREATE TRIGGER tg_trips_initial_status BEFORE INSERT ON Trips FOR EACH ROW EXECUTE FUNCTION fn_initial_status();
