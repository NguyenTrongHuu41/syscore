DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM Optimization_Results
    WHERE status = 'Đã xác nhận'
    GROUP BY run_id HAVING count(*) > 1
  ) THEN
    RAISE EXCEPTION 'Migration 004 dừng: có lần chạy đã xác nhận nhiều kết quả; cần đối soát thủ công trước khi áp dụng';
  END IF;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS uq_confirmed_result_per_run
ON Optimization_Results (run_id) WHERE status = 'Đã xác nhận';
