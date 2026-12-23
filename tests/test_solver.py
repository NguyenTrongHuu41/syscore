"""Kiểm thử bộ tối ưu ALNS (không cần cơ sở dữ liệu): đối chiếu mô phỏng với logic.simulate, so với nghiệm tối ưu tuyệt đối, đo hiệu năng.
Chạy: python tests/test_solver.py [--bench]   -> ghi tests/solver_report.json"""
import sys, os, json, math, random, time, datetime as dt
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from app import solver as S, logic, hos  # noqa

HP = {"cont": 240, "brk": 15, "day": 600, "week": 2880, "wrest": 1440, "enforce": 1, "rest": 720}
BASE = dt.datetime(2026, 1, 5, 0, 0, tzinfo=dt.timezone.utc)
rep = {}; fails = []


def check(name, ok, info=""):
    print(("OK   " if ok else "LỖI ") + name + (" | " + str(info) if info else "")); rep[name] = {"ok": bool(ok), "info": str(info)}
    if not ok: fails.append(name)


def hav(a, b):
    R = 6371.0; p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1]); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def make(n, m, seed, span=1.0, tight=1.0, cap=(5000, 40), far=False):
    rng = random.Random(seed)
    lat0, lon0 = 21.0, 105.8
    pts = [(lat0, lon0)] + [(lat0 + rng.uniform(-span, span) * (6 if far else 1), lon0 + rng.uniform(-span, span)) for _ in range(2 * n)]
    N = len(pts); km = [[0.0] * N for _ in range(N)]; mn = [[0] * N for _ in range(N)]
    for i in range(N):
        for j in range(N):
            if i != j: k = round(hav(pts[i], pts[j]) * 1.35, 2); km[i][j] = k; mn[i][j] = int(round(k / 50 * 60))
    orders = []; dorders = []
    for k in range(n):
        pl, dl = 1 + 2 * k, 2 + 2 * k
        pf = rng.uniform(0, 600); pt = pf + rng.uniform(240, 600) * tight
        df = pf + rng.uniform(60, 300); dtt = max(pt, df) + rng.uniform(300, 900) * tight
        w = rng.uniform(300, 2200); vv = rng.uniform(2, 14); rev = rng.uniform(1.5e6, 5e6)
        orders.append({"pl": pl, "dl": dl, "pf": pf, "pt": pt, "df": df, "dt": dtt, "ps": 15, "ds": 15, "w": w, "v": vv, "rev": rev})
        d = lambda x: BASE + dt.timedelta(minutes=x)
        dorders.append({"order_id": k, "pickup_location_id": pl, "delivery_location_id": dl, "pickup_from": d(pf), "pickup_to": d(pt), "delivery_from": d(df), "delivery_to": d(dtt), "pickup_service_min": 15, "delivery_service_min": 15})
    vehicles = [{"start": 0, "end": 0, "t0": 0.0, "cap_w": cap[0], "cap_v": cap[1], "c_km": 9000.0, "c_min": 1100.0, "max_orders": 99, "ok": set(range(n))} for _ in range(m)]
    return S.Inst(orders, vehicles, km, mn, HP), dorders


# 1. mô phỏng nhanh == logic.simulate (kể cả nghỉ 15' và nghỉ qua đêm)
bad = 0; tot = 0; rest_cases = 0
for seed in range(60):
    inst, dord = make(4, 1, seed, span=1.0, tight=3.0, far=(seed % 2 == 0))
    rng = random.Random(seed); ks = list(range(4)); rng.shuffle(ks); ks = ks[:rng.randint(1, 4)]
    stops = [2 * k for k in ks]; ds = [2 * k + 1 for k in ks]
    route = stops[:]; 
    for d in ds: route.insert(rng.randint(route.index(d - 1) + 1, len(route)), d)
    e = inst.route_eval(0, route)
    dstops = [logic.order_stops(dord[s >> 1])[s & 1] for s in route]
    dist = lambda a, b: (inst.km[a][b], inst.mn[a][b])
    r = logic.simulate(dist, 0, dstops, BASE, HP, 0)
    tot += 1
    if (e is None) != (r is None): bad += 1; continue
    if e is None: continue
    if r["rests"]: rest_cases += 1
    if abs(e[1] - r["km"]) > 0.05 or abs(e[2] - r["minutes"]) > 1.01 or abs((r["end_time"] - BASE).total_seconds() / 60 - e[3]) > 1.01: bad += 1
check("mô phỏng nhanh khớp logic.simulate (60 tuyến ngẫu nhiên)", bad == 0, f"sai lệch {bad}/{tot}; có {rest_cases} tuyến phải nghỉ qua đêm")

# 2. so với nghiệm tối ưu tuyệt đối (1 xe, 3 đơn)
gaps = []
for seed in range(20):
    inst, _ = make(3, 1, 100 + seed, tight=1.5)
    ex, _sub = S.exact_single(inst)
    res = S.solve(inst, time_limit=3, max_iter=400, seed=seed)
    gaps.append((res["best"].obj - ex) / abs(ex) if ex else 0)
check("ALNS đạt tối ưu tuyệt đối trên 20 bài toán nhỏ (1 xe, 3 đơn)", max(gaps) < 1e-6, f"lệch tối đa {max(gaps)*100:.4f}%")

# 3. tính khả thi của mọi tuyến trả về và đủ ràng buộc tải
inst, _ = make(20, 4, 7, tight=2.0)
res = S.solve(inst, time_limit=5, seed=3)
best = res["best"]; okc = True
for vi, r in enumerate(best.routes):
    if r and inst.route_eval(vi, r) is None: okc = False
    pos = {s: i for i, s in enumerate(r)}
    for s in r:
        if not s & 1 and pos.get(s + 1, -1) < pos[s]: okc = False
served = sorted(s >> 1 for r in best.routes for s in r if not s & 1)
check("nghiệm 20 đơn/4 xe: mọi tuyến khả thi, lấy trước giao, mỗi đơn đúng một xe", okc and len(served) == len(set(served)) and len(served) + len(best.unserved) == 20, f"phục vụ {len(served)}/20")
check("ALNS cải thiện nghiệm dựng đầu", best.obj <= res["init_obj"] + 1e-6, f"{res['init_obj']:.0f} -> {best.obj:.0f} ({100*(res['init_obj']-best.obj)/abs(res['init_obj']):.1f}%)")
rep["cải thiện 20 đơn"] = {"init": res["init_obj"], "final": best.obj, "iters": res["iters"]}

# 4. xe nhỏ không nhận đơn quá tải; max_orders được tôn trọng
inst, _ = make(8, 2, 11); inst.v[0]["cap_w"] = 100; inst.v[0]["ok"] = {k for k in range(8) if inst.o[k]["w"] <= 100}
inst.v[1]["max_orders"] = 2
res = S.solve(inst, time_limit=2, seed=1)
check("ràng buộc xe: đơn quá tải không vào xe nhỏ; tối đa số đơn/xe", len(res["best"].routes[1]) <= 4 and not res["best"].routes[0], f"xe1={len(res['best'].routes[1])//2} đơn")

# 5. hiệu năng: 50 đơn / 10 xe (NFR-004: ≤ 5 phút)
if "--bench" in sys.argv or True:
    inst, _ = make(50, 10, 21, tight=2.0, cap=(8000, 50))
    t = time.time(); res = S.solve(inst, time_limit=60, seed=5); el = time.time() - t
    b = res["best"]; used = sum(1 for r in b.routes if r)
    check("hiệu năng NFR-004: 50 đơn / 10 xe xong ≤ 300 giây", el <= 300, f"{el:.1f}s, {res['iters']} vòng lặp")
    check("50 đơn / 10 xe: phục vụ đủ và cải thiện so với nghiệm đầu", len(b.unserved) == 0 and b.obj < res["init_obj"], f"{res['init_obj']:.0f} -> {b.obj:.0f} ({100*(res['init_obj']-b.obj)/res['init_obj']:.1f}%), dùng {used}/10 xe")
    rep["bench_50x10"] = {"seconds": round(el, 1), "iters": res["iters"], "init": res["init_obj"], "final": b.obj, "vehicles_used": used, "unserved": len(b.unserved)}
import platform
rep["thiết bị đo"] = {"cpu": platform.processor() or platform.machine(), "cpu_count": os.cpu_count(), "python": platform.python_version(), "os": platform.platform()}
json.dump(rep, open(os.path.join(ROOT, "tests", "solver_report.json"), "w"), ensure_ascii=False, indent=1)
print("\nTỔNG KẾT:", "TẤT CẢ ĐẠT" if not fails else f"{len(fails)} LỖI: {fails}")
sys.exit(1 if fails else 0)
