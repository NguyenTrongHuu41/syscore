-- NFR-057: retain all existing per-tenant System_Settings values and source data.
CREATE INDEX IF NOT EXISTS ix_vehicle_positions_retention ON Vehicle_Positions(recorded_at, position_id);
