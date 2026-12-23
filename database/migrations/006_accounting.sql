ALTER TABLE Costs ADD COLUMN IF NOT EXISTS customer_id BIGINT REFERENCES Customers(customer_id),
                  ADD COLUMN IF NOT EXISTS calculated_amount NUMERIC(14,2) CHECK (calculated_amount >= 0);
COMMENT ON COLUMN Costs.calculated_amount IS 'Định mức khi chốt chuyến; amount bằng 0 khi có chứng từ thay thế cùng khoản mục.';
CREATE UNIQUE INDEX IF NOT EXISTS uq_cost_calculated ON Costs(trip_id,category_id) WHERE calculated_amount IS NOT NULL;
ALTER TABLE Costs DROP CONSTRAINT IF EXISTS ck_costs_data_source;
ALTER TABLE Costs ADD CONSTRAINT ck_costs_data_source CHECK (data_source IN ('Thực tế','Giả lập','Nhập tay','GPS','Ước tính'));
ALTER TABLE Economic_Results DROP CONSTRAINT IF EXISTS ck_economic_results_data_source;
ALTER TABLE Economic_Results ADD CONSTRAINT ck_economic_results_data_source CHECK (data_source IN ('Thực tế','Giả lập','Nhập tay','GPS','Ước tính'));
UPDATE Indicator_Catalog SET name='Quãng đường', description='GPS khi đủ dữ liệu, nếu không dùng quãng đường kế hoạch (ước tính)' WHERE indicator_code='KM';
DO $$
BEGIN
 IF NOT EXISTS (SELECT FROM pg_trigger WHERE tgrelid='costs'::regclass AND tgname='trg_tenant_cost_customer') THEN
   CREATE TRIGGER trg_tenant_cost_customer BEFORE INSERT OR UPDATE OF customer_id ON Costs
     FOR EACH ROW EXECUTE FUNCTION tenant_fk_check('customer_id:customers:customer_id');
 END IF;
END $$;
