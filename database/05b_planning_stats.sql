-- 05b_planning_stats.sql — thống kê mỗi lần chạy tối ưu (FR-037/040/048, NFR-004/021); cô lập theo tenant ở 06_tenancy.sql
CREATE TABLE Planning_Run_Stats (
  run_id BIGINT PRIMARY KEY REFERENCES Planning_Runs(run_id) ON DELETE RESTRICT,
  time_limit_sec INT NOT NULL,
  iterations INT,
  elapsed_sec NUMERIC(10,2),
  initial_objective NUMERIC(18,2),
  final_objective NUMERIC(18,2),
  n_orders INT,
  n_vehicles INT,
  n_unserved INT,
  details JSONB,
  error VARCHAR(500)
);
