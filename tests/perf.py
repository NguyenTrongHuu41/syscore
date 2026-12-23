"""Đo API đọc trên CSDL riêng: python main.py --test --perf. Không chạy trên dữ liệu vận hành."""
import sys, os, time, statistics as st, concurrent.futures as cf, httpx, json, platform
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if os.getenv('VT_TEST_RUN') != 'perf.py' or len(sys.argv) != 2 or not sys.argv[1].startswith('http://127.0.0.1:'):
    sys.exit('Chỉ chạy qua python main.py --test --perf')
base = sys.argv[1]
rows = 10000
B = base + "/api"

def login(u="quanly", p="Demo@123"):
    r = httpx.post(B + "/auth/login", json={"username": u, "password": p}, timeout=20); r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["token"]}

def seed(n):
    import psycopg
    from pathlib import Path
    with psycopg.connect(os.environ['ADMIN_DATABASE_URL']) as c:
        actual = Path(c.execute('SHOW data_directory').fetchone()[0]).resolve()
        if actual != (Path(ROOT) / '.data' / 'benchmark' / 'pgdata').resolve():
            raise RuntimeError('Không phải CSDL benchmark')
        have = c.execute("SELECT count(*) FROM Orders").fetchone()[0]
        if have >= n: return have
        cols = [r[0] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_name='orders' AND column_name NOT IN ('order_id','order_code','version') ORDER BY ordinal_position")]
        cl = ",".join(cols)
        c.execute(f"""INSERT INTO Orders(order_code,{cl}) SELECT 'PF-'||lpad(g::text,6,'0'),{",".join('s.'+x for x in cols)}
                      FROM generate_series(1,%s) g CROSS JOIN LATERAL (SELECT * FROM Orders ORDER BY order_id LIMIT 1 OFFSET (g %% 5)) s""", (n - have,))
        c.execute('ANALYZE Orders')
        return c.execute("SELECT count(*) FROM Orders").fetchone()[0]

def timed(path, h):
    t = time.perf_counter(); r = httpx.get(B + path, headers=h, timeout=60); return (time.perf_counter() - t) * 1000, r.status_code

def run(path, h, n=40, users=10):
    with cf.ThreadPoolExecutor(users) as ex: res = list(ex.map(lambda _: timed(path, h), range(n)))
    ms = sorted(x[0] for x in res); err = sum(1 for x in res if x[1] >= 400)
    return dict(path=path, n=n, users=users, p50=round(st.median(ms)), p95=round(ms[int(len(ms) * .95) - 1]), max=round(ms[-1]), errors=err)

if __name__ == "__main__":
    total = seed(rows)
    seconds = int(os.environ.get('VT_GPS_SECONDS', 0))
    if seconds:
        from gps_load import measure
        measure(B + '/', login, seconds)
        sys.exit(0)
    h = login()
    tests = [("/orders?page=1&page_size=25&sort_by=weight", "NFR-001/007"), ("/orders?page=1&page_size=25&q=Hà+Nội", "NFR-002"), ("/orders?page=3&status=Chờ+phân+công", "NFR-002"),
             ("/trips?page=1", "NFR-001"), ("/dashboard", "NFR-003"), ("/reports/trips", "NFR-003"), ("/lookups", "NFR-001")]
    out = []
    for p, n in tests:
        r = run(p, h); r["nfr"] = n; out.append(r); print(r)
    print("Tổng đơn trong CSDL:", total)
    md = ["# Kết quả đo hiệu năng", "", f"- Máy đo: {platform.platform()} · CPU {os.cpu_count()} luồng logic · Python {platform.python_version()} · PostgreSQL nhúng, cùng máy với server.",
          f"- Số đơn giả lập: {total}. 10 luồng đọc dùng chung tài khoản, 40 yêu cầu mỗi API. Không đo ghi đồng thời.", "- Ngưỡng: NFR-001 p95 ≤ 2000 ms; NFR-002 ≤ 3000 ms; NFR-003 ≤ 10000 ms.", "",
          "| API | NFR | p50 (ms) | p95 (ms) | max (ms) | lỗi | Kết luận |", "|---|---|---|---|---|---|---|"]
    lim = {"NFR-001/007": 2000, "NFR-001": 2000, "NFR-002": 3000, "NFR-003": 10000}
    for r in out: md.append(f"| {r['path']} | {r['nfr']} | {r['p50']} | {r['p95']} | {r['max']} | {r['errors']} | {'ĐẠT' if r['p95'] <= lim[r['nfr']] and r['errors'] == 0 else 'KHÔNG ĐẠT'} |")
    md += ["", "Lưu ý trung thực: đo trên một máy, không có độ trễ mạng, không có TLS/proxy; chỉ là bằng chứng sơ bộ. Cần đo lại trên hạ tầng triển khai thật."]
    open(os.path.join(ROOT, "docs", "Do_hieu_nang.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
