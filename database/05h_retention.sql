-- NFR-057: 06_tenancy adds tenant_id and its index after this script.
-- Audit and integration already have timestamp indexes; GPS only has vehicle-first.
CREATE INDEX IF NOT EXISTS ix_vehicle_positions_retention ON Vehicle_Positions(recorded_at, position_id);
