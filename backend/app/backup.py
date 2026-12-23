"""Sao lưu / khôi phục PostgreSQL bằng pg_dump/pg_restore (FR-182/184, NFR-012/026)."""
import os, glob, shutil, hashlib, subprocess, datetime as dt, time, threading, psycopg
from psycopg.conninfo import make_conninfo

BACKUP_DIR = os.getenv("BACKUP_DIR", os.path.join(os.path.dirname(__file__), "..", "..", ".data", "backups"))


def pg_bin(name):
    d = os.getenv("PG_BIN_DIR")
    if d and os.path.exists(os.path.join(d, name)): return os.path.join(d, name)
    try:
        import pixeltable_pgserver
        for p in sorted(glob.glob(os.path.join(os.path.dirname(pixeltable_pgserver.__file__), "pginstall*", "bin", "*")), reverse=True):
            if os.path.basename(p) in (name, name + ".exe"): return p
    except Exception:
        pass
    p = shutil.which(name)
    if not p: raise RuntimeError(f"Không tìm thấy {name}. Cài PostgreSQL client hoặc đặt PG_BIN_DIR.")
    return p


def run_backup(admin_dsn, outdir=None):
    outdir = os.path.abspath(outdir or BACKUP_DIR); os.makedirs(outdir, exist_ok=True)
    f = os.path.join(outdir, "vantai_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S") + ".dump")
    r = subprocess.run([pg_bin("pg_dump"), "-Fc", "--no-owner", "-f", f, admin_dsn], capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        if os.path.exists(f): os.remove(f)
        raise RuntimeError((r.stderr or "pg_dump lỗi").strip().splitlines()[-1][:400])
    h = hashlib.sha256(open(f, "rb").read()).hexdigest()
    return f, os.path.getsize(f), h


def _restore_dump(dsn, dump, *, clean=False):
    args = [pg_bin("pg_restore"), "--single-transaction", "--no-owner"]
    if clean:
        args.extend(["--clean", "--if-exists"])
    r = subprocess.run([*args, "-d", dsn, dump], capture_output=True, text=True, timeout=1800 if clean else 900)
    if r.returncode:
        detail = r.stderr.strip() or "pg_restore lỗi"
        raise RuntimeError(detail.splitlines()[-1][:400])


def verify_restore(admin_dsn, dump):
    """Kiểm thử khôi phục (NFR-026): nạp bản sao lưu vào CSDL tạm, đếm số bảng/dòng, rồi xóa CSDL tạm."""
    name = "vt_verify_" + str(int(time.time()))
    with psycopg.connect(admin_dsn, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    try:
        dsn2 = make_conninfo(admin_dsn, dbname=name)
        _restore_dump(dsn2, dump)
        with psycopg.connect(dsn2) as c:
            tables = c.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='public'").fetchone()[0]
            users = c.execute("SELECT count(*) FROM Users").fetchone()[0]
            tenants = c.execute("SELECT count(*) FROM Tenants").fetchone()[0]
        return {"tables": tables, "users": users, "tenants": tenants}
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def restore(admin_dsn, dump):
    """Khôi phục toàn bộ CSDL từ bản sao lưu (thao tác của người vận hành nền tảng)."""
    _restore_dump(admin_dsn, dump, clean=True)


def record_backup(admin_dsn, trigger, user_id=None, tenant_id=None, verification_id=None):
    """Chạy sao lưu và ghi Backup_Jobs cho mọi tenant (hoặc một tenant). Trả về danh sách job_id."""
    with psycopg.connect(admin_dsn) as c:
        tids = [tenant_id] if tenant_id else [r[0] for r in c.execute("SELECT tenant_id FROM Tenants WHERE status='active'").fetchall()]
        try:
            f, size, sha = run_backup(admin_dsn)
            keep = int(c.execute("SELECT COALESCE(min(setting_value::int),30) FROM System_Settings WHERE setting_key='backup_retention_days'").fetchone()[0])
            res, err = "Thành công", None
        except Exception as e:
            f = size = sha = keep = None; res, err = "Thất bại", str(e)[:480]
        ids = []
        for t in tids:
            ids.append(c.execute("""INSERT INTO Backup_Jobs(tenant_id,job_type,trigger_type,started_at,finished_at,result,size_bytes,file_ref,checksum,retain_until,requested_by,verification_id,error_message)
                VALUES(%s,'Sao lưu',%s,now(),now(),%s,%s,%s,%s,CURRENT_DATE+COALESCE(%s,30),%s,%s,%s) RETURNING backup_id""",
                (t, trigger, res, size, f, sha, keep, user_id if t == tenant_id else None, verification_id if t == tenant_id else None, err)).fetchone()[0])
        c.commit()
    purge_old(admin_dsn)
    return ids, res, err


def purge_old(admin_dsn):
    with psycopg.connect(admin_dsn) as c:
        for (f,) in c.execute("""SELECT DISTINCT file_ref FROM Backup_Jobs b WHERE file_ref IS NOT NULL
                 AND NOT EXISTS (SELECT 1 FROM Backup_Jobs x WHERE x.file_ref=b.file_ref AND x.retain_until>=CURRENT_DATE)""").fetchall():
            try: os.remove(f)
            except OSError: pass


def scheduler(admin_dsn, every_hours=24, poll=600):
    """Sao lưu tự động hằng ngày (NFR-012): nếu chưa có bản thành công trong 24 giờ thì chạy."""
    def loop():
        while True:
            try:
                with psycopg.connect(admin_dsn) as c:
                    last = c.execute("SELECT max(finished_at) FROM Backup_Jobs WHERE result='Thành công' AND job_type='Sao lưu'").fetchone()[0]
                if last is None or (dt.datetime.now(dt.timezone.utc) - last).total_seconds() > every_hours * 3600:
                    record_backup(admin_dsn, "Tự động")
            except Exception:
                pass
            time.sleep(poll)
    threading.Thread(target=loop, daemon=True).start()
