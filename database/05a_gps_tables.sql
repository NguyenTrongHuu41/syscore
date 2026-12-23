-- 05a_gps_tables.sql — thiết bị GPS và khóa API tích hợp (FR-126/142, NFR-027); được cô lập theo tenant ở 06_tenancy.sql
CREATE TABLE Gps_Devices (
  device_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  vehicle_id BIGINT NOT NULL REFERENCES Vehicles(vehicle_id) ON DELETE RESTRICT,
  device_uid VARCHAR(60) NOT NULL UNIQUE,
  label VARCHAR(100),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE Api_Keys (
  key_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  key_hash CHAR(64) NOT NULL UNIQUE,
  purpose VARCHAR(20) NOT NULL CHECK (purpose IN ('GPS')),
  label VARCHAR(100),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_used_at TIMESTAMPTZ
);
CREATE INDEX ix_vehicle_positions_latest ON Vehicle_Positions(vehicle_id, recorded_at DESC);
ALTER TABLE Alerts DROP CONSTRAINT ck_alerts_alert_type;
ALTER TABLE Alerts ADD CONSTRAINT ck_alerts_alert_type CHECK (alert_type IN ('Nguy cơ chậm','Đã chậm','Mất GPS'));
CREATE TABLE Trip_Rests (
  rest_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  trip_id BIGINT NOT NULL REFERENCES Trips(trip_id) ON DELETE RESTRICT,
  rest_start TIMESTAMPTZ NOT NULL,
  rest_end TIMESTAMPTZ NOT NULL,
  CONSTRAINT ck_trip_rests_t1 CHECK (rest_end>rest_start)
);
