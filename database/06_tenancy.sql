-- 06_tenancy.sql — Đa khách hàng (multi-tenant SaaS): cô lập dữ liệu theo tenant bằng Row-Level Security.
-- FR-175 (phân quyền/phạm vi dữ liệu), NFR-053 (cô lập dữ liệu), NFR-040 (bảo mật truy cập).
CREATE TABLE Tenants (
  tenant_id SERIAL PRIMARY KEY,
  code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(150) NOT NULL,
  status VARCHAR(10) NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO Tenants(code,name) VALUES('demo','Công ty Demo');

-- Fail-closed: chưa đặt app.tenant_id thì trả NULL => không thấy dòng nào.
CREATE FUNCTION app_tenant() RETURNS int LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.tenant_id', true), '')::int $$;

-- Trigger bảo vệ khóa ngoại chéo tenant (FK kiểm tra bỏ qua RLS nên cần kiểm riêng).
-- Tham số: 'cột:bảng_cha:cột_cha'. Chạy với quyền người gọi => RLS áp dụng cho bảng cha.
CREATE FUNCTION tenant_fk_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a text; p text[]; v text; ok boolean;
BEGIN
  FOREACH a IN ARRAY TG_ARGV LOOP
    p := string_to_array(a, ':');
    v := to_jsonb(NEW) ->> p[1];
    IF v IS NOT NULL THEN
      EXECUTE format('SELECT EXISTS(SELECT 1 FROM %I WHERE %I::text = $1)', p[2], p[3]) INTO ok USING v;
      IF NOT ok THEN
        RAISE EXCEPTION 'Tham chiếu % -> % không thuộc cùng khách hàng (tenant)', TG_TABLE_NAME || '.' || p[1], p[2]
          USING ERRCODE = '23503';
      END IF;
    END IF;
  END LOOP;
  RETURN NEW;
END $$;

DO $$
DECLARE
  glob text[] := ARRAY['tenants','roles','role_permissions','status_transitions','license_classes','capabilities','indicator_catalog'];
  t record; c record; args text[]; cols text;
BEGIN
  -- 1) cột tenant_id + RLS
  FOR t IN SELECT cx.relname FROM pg_class cx JOIN pg_namespace n ON n.oid=cx.relnamespace
           WHERE n.nspname='public' AND cx.relkind='r' AND NOT (cx.relname = ANY(glob)) LOOP
    EXECUTE format('ALTER TABLE %I ADD COLUMN tenant_id INT NOT NULL DEFAULT 1 REFERENCES Tenants(tenant_id)', t.relname);
    EXECUTE format('ALTER TABLE %I ALTER COLUMN tenant_id SET DEFAULT app_tenant()', t.relname);
    EXECUTE format('CREATE INDEX ix_%s_tenant ON %I(tenant_id)', t.relname, t.relname);
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t.relname);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t.relname);
    IF t.relname = 'users' THEN
      -- đăng nhập: tìm người dùng theo username trước khi biết tenant
      EXECUTE 'CREATE POLICY tenant_isolation ON users USING (tenant_id = app_tenant() OR username = current_setting(''app.login_user'', true)) WITH CHECK (tenant_id = app_tenant())';
    ELSIF t.relname = 'api_keys' THEN
      -- tích hợp GPS: tra khóa theo băm trước khi biết tenant
      EXECUTE 'CREATE POLICY tenant_isolation ON api_keys USING (tenant_id = app_tenant() OR key_hash = current_setting(''app.api_key_hash'', true)) WITH CHECK (tenant_id = app_tenant())';
    ELSE
      EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())', t.relname);
    END IF;
  END LOOP;

  -- 2) ràng buộc UNIQUE theo khóa nghiệp vụ -> theo tenant (cột không phải *_id)
  FOR c IN SELECT con.conname, cl.relname,
                  array_agg(a.attname::text ORDER BY k.ord) AS cols
           FROM pg_constraint con JOIN pg_class cl ON cl.oid=con.conrelid
           JOIN pg_namespace n ON n.oid=cl.relnamespace AND n.nspname='public'
           JOIN LATERAL unnest(con.conkey) WITH ORDINALITY k(attnum,ord) ON true
           JOIN pg_attribute a ON a.attrelid=cl.oid AND a.attnum=k.attnum
           WHERE con.contype='u' AND NOT (cl.relname = ANY(glob)) AND cl.relname <> 'users'
           GROUP BY con.conname, cl.relname LOOP
    IF NOT EXISTS (SELECT 1 FROM unnest(c.cols) x WHERE x LIKE '%\_id') THEN
      cols := array_to_string(c.cols, ',');
      EXECUTE format('ALTER TABLE %I DROP CONSTRAINT %I', c.relname, c.conname);
      EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I UNIQUE (tenant_id,%s)', c.relname, c.conname, cols);
    END IF;
  END LOOP;

  -- 3) trigger kiểm FK chéo tenant (chỉ khi bảng cha cũng thuộc tenant)
  FOR t IN SELECT cl.relname AS child,
                  array_agg(a.attname || ':' || pcl.relname || ':' || pa.attname) AS args,
                  array_agg(a.attname::text) AS cols
           FROM pg_constraint con
           JOIN pg_class cl ON cl.oid=con.conrelid
           JOIN pg_class pcl ON pcl.oid=con.confrelid
           JOIN pg_namespace n ON n.oid=cl.relnamespace AND n.nspname='public'
           JOIN pg_attribute a ON a.attrelid=cl.oid AND a.attnum=con.conkey[1]
           JOIN pg_attribute pa ON pa.attrelid=pcl.oid AND pa.attnum=con.confkey[1]
           WHERE con.contype='f' AND array_length(con.conkey,1)=1
             AND NOT (cl.relname = ANY(glob)) AND NOT (pcl.relname = ANY(glob))
           GROUP BY cl.relname LOOP
    EXECUTE format('CREATE TRIGGER trg_tenant_fk BEFORE INSERT OR UPDATE OF %s ON %I FOR EACH ROW EXECUTE FUNCTION tenant_fk_check(%s)',
                   array_to_string(t.cols, ','), t.child,
                   (SELECT string_agg(quote_literal(x), ',') FROM unnest(t.args) x));
  END LOOP;
END $$;

-- Khóa chính System_Settings theo tenant
ALTER TABLE System_Settings DROP CONSTRAINT IF EXISTS system_settings_pkey;
ALTER TABLE System_Settings ADD PRIMARY KEY (tenant_id, setting_key);

-- Vai trò ứng dụng KHÔNG phải superuser (superuser bỏ qua RLS). Mật khẩu đặt bởi dbinit.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='vt_app') THEN
    CREATE ROLE vt_app LOGIN NOSUPERUSER NOBYPASSRLS;
  END IF;
END $$;
GRANT USAGE ON SCHEMA public TO vt_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO vt_app;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO vt_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO vt_app;
-- Bảng toàn cục: ứng dụng chỉ đọc
REVOKE INSERT,UPDATE,DELETE ON Tenants,Roles,Role_Permissions,Status_Transitions,License_Classes,Capabilities,Indicator_Catalog FROM vt_app;
