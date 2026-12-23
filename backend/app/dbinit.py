"""Khởi tạo CSDL: nạp schema, trigger, dữ liệu danh mục, đa tenant (RLS) và dữ liệu mẫu khi CSDL còn trống."""
import glob, os, psycopg, psycopg.sql
from psycopg.conninfo import make_conninfo

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
SQL_DIR = os.path.join(ROOT, "database")


def is_initialized(dsn):
    with psycopg.connect(dsn) as c:
        return bool(c.execute("SELECT to_regclass('public.roles') IS NOT NULL").fetchone()[0])


def _base_scripts(production):
    for path in sorted(glob.glob(os.path.join(SQL_DIR, "*.sql"))):
        name = os.path.basename(path)
        if production and name == "04_seed_system_settings.sql":
            continue  # Installed per tenant by create_tenant.
        if production and name == "05_seed_demo.sql":
            continue
        if production and name == "06_tenancy.sql":
            yield "production_catalog.sql", _read_sql(os.path.join(SQL_DIR, "templates", "production_catalog.sql"))
        sql = _read_sql(path)
        if production and name == "06_tenancy.sql":
            demo = "INSERT INTO Tenants(code,name) VALUES('demo','Công ty Demo');"
            if sql.count(demo) != 1:
                raise RuntimeError("Kiểm tra lại seed tenant trước khi triển khai.")
            sql = sql.replace(demo, "")
        yield name, sql


def _read_sql(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def check_production(c):
    if c.execute("SELECT EXISTS (SELECT FROM public.Tenants WHERE lower(trim(code))='demo')").fetchone()[0]:
        raise RuntimeError("Không thể dùng CSDL demo cho production.")
    # The original seeded accounts share one hash. Check each tenant even under FORCE RLS.
    for (tid,) in c.execute("SELECT tenant_id FROM public.Tenants").fetchall():
        c.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tid),))
        if c.execute("""SELECT EXISTS (SELECT FROM public.Users WHERE tenant_id=%s AND
                password_hash='$2b$10$G9lqetDXru/90qTVEB5kXOSCfji0RydEeNDIYdUdLRAdulSfdF2dS')""", (tid,)).fetchone()[0]:
            raise RuntimeError("CSDL còn tài khoản mẫu.")
    c.execute("SELECT set_config('app.tenant_id', '', true)")
    if not c.execute("""SELECT EXISTS (SELECT FROM pg_roles r WHERE rolname='vt_app'
            AND rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
            AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid))""").fetchone()[0]:
        raise RuntimeError("Cần vai trò vt_app riêng, không đặc quyền.")


def check_runtime(dsn):
    with psycopg.connect(dsn) as c:
        check_production(c)
        if not c.execute("""SELECT current_user='vt_app' AND row_security_active('public.users')
                            AND row_security_active('public.orders')""").fetchone()[0]:
            raise RuntimeError("RLS chưa hoạt động.")
        versions = {r[0] for r in c.execute("SELECT version FROM public.Schema_Migrations")}
        if any(os.path.basename(f).split('_')[0] not in versions for f in glob.glob(os.path.join(MIG_DIR, '*.sql'))):
            raise RuntimeError("Cần chạy --migrate.")


def init_db(dsn, reset=False, log=print, *, production=False):
    if production and reset:
        raise RuntimeError("Không hỗ trợ reset production.")
    with psycopg.connect(dsn, autocommit=False) as c:
        # READ COMMITTED: recheck the schema only after the preceding initializer commits.
        c.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        c.execute("SELECT pg_advisory_xact_lock(824041789110)")
        c.execute("SET LOCAL search_path = public")
        if reset:
            log("Xóa dữ liệu cũ…")
            c.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
        fresh = not c.execute("SELECT to_regclass('public.roles') IS NOT NULL").fetchone()[0]
        if fresh:
            for name, sql in _base_scripts(production):
                log(f"Nạp {name}")
                c.execute(sql)
        elif not c.execute("SELECT to_regclass('public.tenants') IS NOT NULL").fetchone()[0]:
            raise RuntimeError("CSDL cũ chưa hỗ trợ đa tenant — cần nâng cấp thủ công.")
        if production:
            check_production(c)
        apply_migrations(c, log, fresh=fresh)
        if production:
            c.execute("REVOKE ALL ON Schema_Migrations FROM vt_app; GRANT SELECT ON Schema_Migrations TO vt_app")
    return fresh


MIG_DIR = os.path.join(SQL_DIR, "migrations")


def apply_migrations(c, log=print, fresh=False):
    """Khung migration có phiên bản (NFR bảo trì/nâng cấp): mỗi tệp database/migrations/NNN_*.sql chạy đúng một lần, ghi vào Schema_Migrations.
    CSDL mới tạo (fresh) đã chứa sẵn các thay đổi trong tệp nền nên chỉ ghi nhận, không chạy lại."""
    c.execute("CREATE TABLE IF NOT EXISTS Schema_Migrations(version VARCHAR(10) PRIMARY KEY, name TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    done = {r[0] for r in c.execute("SELECT version FROM Schema_Migrations")}
    for f in sorted(glob.glob(os.path.join(MIG_DIR, "*.sql"))):
        name = os.path.basename(f); ver = name.split("_")[0]
        if ver in done: continue
        with c.transaction():
            if not fresh:
                log(f"Migration {name}")
                with open(f, encoding="utf-8") as fh: c.execute(fh.read())
            c.execute("INSERT INTO Schema_Migrations(version,name) VALUES(%s,%s)", (ver, name))


def app_dsn(admin_dsn, password):
    """DSN của vai trò vt_app (không phải superuser => RLS có hiệu lực)."""
    return make_conninfo(admin_dsn, user="vt_app", password=password)


def set_app_password(admin_dsn, password):
    with psycopg.connect(admin_dsn, autocommit=True) as c:
        c.execute(psycopg.sql.SQL("ALTER ROLE vt_app WITH LOGIN PASSWORD {}").format(psycopg.sql.Literal(password)))


def create_tenant(admin_dsn, code, name, admin_user, admin_password_hash, log=print):
    """Tạo khách hàng mới: tenant + cấu hình mặc định + 1 tài khoản quản trị (phải đổi mật khẩu lần đầu)."""
    with psycopg.connect(admin_dsn) as c:
        tid = c.execute("INSERT INTO Tenants(code,name) VALUES(%s,%s) RETURNING tenant_id", (code, name)).fetchone()[0]
        c.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tid),))
        for f in (os.path.join(SQL_DIR, "04_seed_system_settings.sql"), os.path.join(SQL_DIR, "templates", "tenant_defaults.sql")):
            with open(f, encoding="utf-8") as fh:
                c.execute(fh.read())
        rid = c.execute("SELECT role_id FROM Roles WHERE role_code='ADMIN'").fetchone()[0]
        c.execute("INSERT INTO Users(username,password_hash,full_name,role_id,status,created_at,must_change_password) VALUES(%s,%s,%s,%s,'active',now(),true)",
                  (admin_user, admin_password_hash, f"Quản trị {name}", rid))
        c.commit()
    log(f"Đã tạo tenant #{tid} ({code})")
    return tid


def encrypt_existing(admin_dsn):
    """Mã hóa các cột nhạy cảm của dữ liệu mẫu đã nạp (NFR-055). Idempotent."""
    from .security import enc
    cols = {"Customers": ("customer_id", ("phone", "email")), "Drivers": ("driver_id", ("phone", "license_no", "id_card_no"))}
    with psycopg.connect(admin_dsn) as c:
        for t, (pk, cs) in cols.items():
            for r in c.execute(f"SELECT {pk},{','.join(cs)} FROM {t}").fetchall():
                new = [enc(v) for v in r[1:]]
                if new != list(r[1:]):
                    c.execute(f"UPDATE {t} SET " + ",".join(f"{x}=%s" for x in cs) + f" WHERE {pk}=%s", (*new, r[0]))
        c.commit()
