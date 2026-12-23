DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM Optimization_Results
    WHERE status = 'Đã xác nhận'
    GROUP BY run_id HAVING count(*) > 1
  ) THEN
    RAISE EXCEPTION 'Có lần chạy đã xác nhận nhiều kết quả';
  END IF;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS uq_confirmed_result_per_run
ON Optimization_Results (run_id) WHERE status = 'Đã xác nhận';
