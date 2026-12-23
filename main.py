#!/usr/bin/env python3
"""Vận Tải Pro: khởi chạy toàn bộ hệ thống bằng một lệnh.

    python main.py              chạy hệ thống (CSDL nhúng + API + giao diện), mở trình duyệt
    python main.py --reset-db   xóa dữ liệu, nạp lại dữ liệu mẫu rồi chạy
    python main.py --test       chạy bộ kiểm thử đầu-cuối trên CSDL tạm rồi thoát

Lần chạy đầu tự cài thư viện còn thiếu và tạo CSDL (mất 1–3 phút)."""
import argparse, os, secrets, socket, subprocess, sys, threading, time, webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, ".data")
sys.path.insert(0, os.path.join(ROOT, "backend"))

ACCOUNTS = [("dieuphoi", "Điều phối"), ("quanly", "Quản lý vận tải (được chốt phương án)"), ("kinhdoanh", "Kinh doanh"), ("doixe", "Quản lý đội xe"),
            ("ketoan", "Kế toán"), ("giamdoc", "Giám đốc"), ("taixe1", "Tài xế"), ("taixe2", "Tài xế"), ("admin", "Quản trị")]


def say(m): print(m, flush=True)


def ensure_python():
    if sys.version_info < (3, 10):
        sys.exit(f"Cần Python 3.10 trở lên (đang là {sys.version.split()[0]}). Tải bản mới tại python.org.")


def ensure_deps(need_embedded):
    mods = {"fastapi": "fastapi", "uvicorn": "uvicorn", "psycopg": "psycopg[binary]", "jwt": "PyJWT", "bcrypt": "bcrypt", "httpx": "httpx", "multipart": "python-multipart", "cryptography": "cryptography", "segno": "segno", "openpyxl": "openpyxl", "reportlab": "reportlab"}
    if need_embedded: mods["pixeltable_pgserver"] = "pixeltable-pgserver"
    import importlib.util
    missing = [pkg for mod, pkg in mods.items() if importlib.util.find_spec(mod) is None]
    if not missing: return
    say(f"Cài thư viện còn thiếu: {', '.join(missing)} …")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", os.path.join(ROOT, "requirements.txt")])
    if r.returncode:
        sys.exit("Cài thư viện thất bại. Kiểm tra kết nối Internet rồi chạy lại, hoặc chạy: pip install -r requirements.txt")


def load_env():
    p = os.path.join(ROOT, ".env")
    if not os.path.exists(p): return
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def jwt_secret(data):
    if os.getenv("JWT_SECRET"): return os.environ["JWT_SECRET"]
    p = os.path.join(data, "secret.key")
    if not os.path.exists(p):
        os.makedirs(data, exist_ok=True); open(p, "w").write(secrets.token_hex(32))
    return open(p).read().strip()


def enc_key(data):
    if os.getenv("ENC_KEY"): return os.environ["ENC_KEY"]
    p = os.path.join(data, "enc.key")
    if not os.path.exists(p):
        os.makedirs(data, exist_ok=True); open(p, "w").write(secrets.token_hex(32))
    return open(p).read().strip()


def app_db_password(data):
    if os.getenv("APP_DB_PASSWORD"): return os.environ["APP_DB_PASSWORD"]
    p = os.path.join(data, "app_db.key")
    if not os.path.exists(p):
        os.makedirs(data, exist_ok=True); open(p, "w").write(secrets.token_hex(16))
    return open(p).read().strip()


def start_database(data):
    """Trả về DSN. Dùng DATABASE_URL nếu có, nếu không thì chạy PostgreSQL nhúng trong .data/pgdata."""
    if os.getenv("DATABASE_URL"):
        say("CSDL: dùng PostgreSQL theo DATABASE_URL"); return os.environ["DATABASE_URL"]
    try:
        import pixeltable_pgserver as pgserver
    except Exception as e:
        sys.exit(f"Không nạp được PostgreSQL nhúng ({e}).\nCách khác: cài PostgreSQL 16, tạo CSDL rỗng rồi đặt DATABASE_URL trong file .env (xem .env.example).")
    say("CSDL: khởi động PostgreSQL nhúng …")
    os.makedirs(data, exist_ok=True)
    try:
        srv = pgserver.get_server(os.path.join(data, "pgdata"), cleanup_mode="stop")
    except Exception as e:
        sys.exit(f"PostgreSQL nhúng không khởi động được: {e}\nNếu thấy thông báo thiếu thư viện Visual C++, cài 'Microsoft Visual C++ Redistributable 2015-2022' rồi chạy lại.\nHoặc dùng PostgreSQL riêng qua DATABASE_URL (xem .env.example).")
    return srv.get_uri()


def free_port(host, want):
    for p in range(want, want + 20):
        with socket.socket() as s:
            if s.connect_ex((host, p)) != 0: return p
    sys.exit(f"Các cổng {want}–{want+19} đều đang bận. Đặt PORT khác trong .env.")


def wait_ready(url, timeout=60):
    import httpx
    t = time.time()
    while time.time() - t < timeout:
        try:
            if httpx.get(url + "/api/health", timeout=2).status_code == 200: return True
        except Exception: pass
        time.sleep(0.4)
    return False


def production_config(args):
    mode = os.getenv("APP_ENV", "demo").strip().lower()
    if mode == "demo":
        return False
    if mode != "production":
        sys.exit("APP_ENV phải là demo hoặc production.")
    if args.reset_db or args.restore or args.backup:
        sys.exit("Production: dùng sao lưu và phục hồi của nhà cung cấp PostgreSQL.")
    if args.new_tenant and args.new_tenant[0].strip().lower() == "demo":
        sys.exit("Mã tenant demo được dành riêng.")
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    try:
        db = conninfo_to_dict(os.environ["DATABASE_URL"])
    except Exception:
        sys.exit("Production: DATABASE_URL không hợp lệ.")
    if (not all(db.get(k) for k in ("host", "dbname", "user")) or db.get("sslmode") != "verify-full"
            or any(not host or host.startswith(("/", "@")) for host in db["host"].split(",")) or "service" in db):
        sys.exit("Production: cần PostgreSQL qua TCP với sslmode=verify-full.")
    if args.migrate or args.new_tenant:
        if db["user"] == "vt_app" or len(db.get("password", "").strip()) < 16:
            sys.exit("Production: cần DSN chủ sở hữu để nâng cấp hoặc tạo tenant.")
    else:
        if db["user"] != "vt_app" or "password" in db:
            sys.exit("Production: dùng DATABASE_URL của vt_app và APP_DB_PASSWORD riêng.")
        keys = [os.getenv(name, "") for name in ("JWT_SECRET", "ENC_KEY", "APP_DB_PASSWORD")]
        if len(set(keys)) != 3 or any(len(k) < 32 or len(set(k)) < 10 or not k.isprintable()
                                      or k.strip() != k or k.lower().startswith(("change", "replace", "doi-khoa", "example")) for k in keys):
            sys.exit("Production: JWT_SECRET, ENC_KEY và APP_DB_PASSWORD phải mạnh, độc lập, tối thiểu 32 ký tự.")
        os.environ["DATABASE_URL"] = make_conninfo(**db, password=keys[2])
    os.environ.pop("ADMIN_DATABASE_URL", None)
    os.environ.setdefault("OSRM_URL", "")
    return True


def main():
    ensure_python()
    ap = argparse.ArgumentParser(description="Vận Tải Pro")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--migrate", action="store_true", help="khởi tạo hoặc nâng cấp CSDL production rồi thoát")
    mode.add_argument("--reset-db", action="store_true", help="xóa dữ liệu và nạp lại dữ liệu mẫu")
    mode.add_argument("--test", action="store_true", help="kiểm thử trên PostgreSQL nhúng riêng, bỏ qua DATABASE_URL")
    mode.add_argument("--new-tenant", nargs=3, metavar=("MA", "TEN", "ADMIN_USER"), help="tạo khách hàng (tenant) mới rồi thoát")
    mode.add_argument("--backup", action="store_true", help="sao lưu CSDL ngay rồi thoát")
    mode.add_argument("--restore", metavar="FILE", help="khôi phục CSDL từ tệp .dump (xóa dữ liệu hiện tại) rồi thoát")
    ap.add_argument("--port", type=int); ap.add_argument("--host")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument('--perf', action='store_true', help='đo hiệu năng với --test trên CSDL benchmark riêng')
    ap.add_argument('--gps-seconds', type=int, help='số giây mỗi mức tải GPS trong --test --perf')
    a = ap.parse_args()
    if a.gps_seconds is not None and (not a.perf or not 10 <= a.gps_seconds <= 1800):
        ap.error('--gps-seconds yêu cầu --test --perf và giá trị 10–1800')
    data = DATA
    if a.perf and not a.test:
        ap.error('--perf chỉ dùng cùng --test')
    if a.test:
        a.host = '127.0.0.1'
        data = os.path.join(DATA, 'benchmark' if a.perf else 'test')
        for name in ("DATABASE_URL", "ADMIN_DATABASE_URL", "ENC_KEY", "JWT_SECRET", "APP_DB_PASSWORD", "BACKUP_DIR"):
            os.environ.pop(name, None)
        os.environ["HOST"] = "127.0.0.1"
        os.environ["UPLOAD_DIR"] = os.path.join(data, "uploads")
        os.environ["APP_ENV"] = "demo"
        os.environ.pop("GEOCODER_URL", None)
    else:
        load_env()
    production = production_config(a)
    if not production:
        if a.migrate:
            sys.exit("--migrate yêu cầu APP_ENV=production.")
        ensure_deps(need_embedded=not os.getenv("DATABASE_URL"))

    dsn = start_database(data)
    if a.restore:
        from app import backup as bk
        bk.restore(dsn, a.restore)
        say("Đã khôi phục từ " + a.restore)
        return
    from app.dbinit import init_db, encrypt_existing, check_runtime
    try:
        if production:
            if a.migrate or a.new_tenant:
                init_db(dsn, production=True, log=say)
                if a.migrate:
                    return
            else:
                check_runtime(dsn)
        else:
            os.environ["ENC_KEY"] = enc_key(data)
            os.environ.setdefault("BACKUP_DIR", os.path.join(data, "backups"))
            os.environ["ADMIN_DATABASE_URL"] = dsn
            if init_db(dsn, reset=a.reset_db or a.test, log=lambda m: say("  " + m)):
                say("Đã nạp dữ liệu mẫu.")
            encrypt_existing(dsn)
    except Exception as e:
        if production:
            sys.exit(f"Lỗi CSDL production ({type(e).__name__}); kiểm tra TLS, vai trò, tenant và --migrate.")
        sys.exit(f"Không kết nối/khởi tạo được CSDL: {e}")
    if a.backup:
        from app import backup as bk
        ids, res, err = bk.record_backup(dsn, "Tự động"); say(f"Sao lưu: {res} {err or ''}"); sys.exit(0 if res == "Thành công" else 1)
    if a.new_tenant:
        from app.dbinit import create_tenant
        from app.core import hash_pw
        pw = "Tmp!" + secrets.token_hex(16) + "9"
        create_tenant(dsn, a.new_tenant[0], a.new_tenant[1], a.new_tenant[2], hash_pw(pw), log=say)
        say(f"Tài khoản quản trị: {a.new_tenant[2]} / {pw}  (phải đổi mật khẩu ở lần đăng nhập đầu)"); sys.exit(0)
    os.environ.setdefault("WEB_DIR", os.path.join(ROOT, "web"))
    if production:
        if not os.path.isfile(os.path.join(os.environ["WEB_DIR"], ".production")):
            sys.exit("Cần bản giao diện production (docker/Dockerfile.production).")
        from app.ops import monitor_scheduler
        from app.api import app
        import uvicorn
        monitor_scheduler(dsn)
        uvicorn.run(app, host=a.host or os.getenv("HOST", "127.0.0.1"), port=a.port or int(os.getenv("PORT", "8000")),
                    log_level="warning", access_log=False)
        return
    from app.dbinit import set_app_password, app_dsn
    password = app_db_password(data)
    set_app_password(dsn, password)
    os.environ["DATABASE_URL"] = app_dsn(dsn, password)  # vai trò vt_app: RLS có hiệu lực
    os.environ["JWT_SECRET"] = jwt_secret(data)
    if a.test: os.environ["OSRM_URL"] = ""
    host = a.host or os.getenv("HOST", "127.0.0.1")
    port = free_port(host, a.port or int(os.getenv("PORT", "8000")))
    url = f"http://{host}:{port}"
    if not os.path.isfile(os.path.join(os.environ["WEB_DIR"], "index.html")):
        say("CẢNH BÁO: chưa có thư mục web/ (giao diện). API vẫn chạy tại /docs. Xem README mục 'Build giao diện'.")

    if not a.test:
        from app import backup as bk
        bk.scheduler(dsn)  # sao lưu tự động hằng ngày (NFR-012)
        from app.ops import monitor_scheduler
        monitor_scheduler(dsn)  # giám sát chậm trễ / mất GPS định kỳ
    import uvicorn
    from app.api import app
    cfg = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(cfg)
    th = threading.Thread(target=server.run, daemon=True); th.start()
    if not wait_ready(url): sys.exit("API không khởi động được, xem thông báo lỗi phía trên.")

    if a.test:
        script = 'perf.py' if a.perf else 'e2e.py'
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'tests', script), url],
                           env={**os.environ, 'VT_TEST_RUN': script, 'PYTHONUTF8': '1',
                                'VT_GPS_SECONDS': str(a.gps_seconds or 0)})
        server.should_exit = True; th.join(5); sys.exit(r.returncode)

    say("\n" + "=" * 62)
    say(f"  Vận Tải Pro đang chạy:  {url}")
    say(f"  Tài liệu API:           {url}/docs")
    say("  Mật khẩu mọi tài khoản demo: Demo@123")
    for u, d in ACCOUNTS: say(f"    {u:<10} {d}")
    say("  Nhấn Ctrl+C để dừng.")
    say("=" * 62)
    if not a.no_browser: webbrowser.open(url)
    try:
        while th.is_alive(): th.join(1)
    except KeyboardInterrupt:
        say("\nĐang dừng …"); server.should_exit = True; th.join(5)


if __name__ == "__main__":
    main()
