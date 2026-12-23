-- 001: cho phép chuyến 'Có sự cố' quay lại 'Chờ khởi hành' (BE-01). Idempotent.
INSERT INTO Status_Transitions(entity_type,from_status,to_status) VALUES ('trip','Có sự cố','Chờ khởi hành') ON CONFLICT DO NOTHING;
