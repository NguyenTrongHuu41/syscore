ALTER TABLE Orders
  ADD COLUMN parent_order_id BIGINT UNIQUE REFERENCES Orders(order_id) ON DELETE RESTRICT,
  ADD COLUMN original_weight_kg NUMERIC(10,2),
  ADD CONSTRAINT ck_pickup_parent CHECK (parent_order_id <> order_id),
  ADD CONSTRAINT ck_pickup_original CHECK (original_weight_kg > weight_kg);

-- 06_tenancy already generated the original FK trigger before this column existed.
CREATE TRIGGER trg_pickup_tenant_fk BEFORE INSERT OR UPDATE OF parent_order_id ON Orders
  FOR EACH ROW EXECUTE FUNCTION tenant_fk_check('parent_order_id:orders:order_id');

-- Legacy partial pickups were removed from the trip, not split. Do not infer a split from them.
ALTER TABLE Trip_Stops
  ADD COLUMN picked_weight_kg NUMERIC(10,2),
  DROP CONSTRAINT ck_trip_stops_t3,
  ADD CONSTRAINT ck_trip_stops_t3 CHECK (result IS DISTINCT FROM 'Một phần' OR
    CASE WHEN stop_type='Lấy hàng' THEN picked_weight_kg IS NOT NULL ELSE delivered_weight_kg IS NOT NULL END) NOT VALID,
  ADD CONSTRAINT ck_pickup_weight CHECK (picked_weight_kg IS NULL OR
    (stop_type='Lấy hàng' AND result IS NOT NULL AND result IN ('Thành công','Một phần') AND picked_weight_kg>0));
