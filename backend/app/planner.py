"""Gán tự động nhiều đơn – nhiều xe (chiều đi) bằng ALNS, chạy nền; xác nhận phương án thành các chuyến.
FR-037/040/048/084/087/096, NFR-004/021."""
import datetime as dt, threading, time, traceback, math
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import HTTPException
from . import core, hos, solver as S
from .core import audit, haversine, ROAD_FACTOR
from . import logic as L

JOBS = {}                 # (tenant_id, run_id) -> {"cancel": bool, "started": float, "limit": int}
_lock = threading.Lock()


# ---------- ma trận khoảng cách ----------
def build_matrix(conn, loc_ids):
    """Ma trận km/phút giữa các địa điểm. Lấy từ bộ nhớ đệm; thiếu thì tính (OSRM nếu ít cặp, ngược lại Haversine×hệ số đường bộ) và lưu đệm."""
    ids = list(dict.fromkeys(loc_ids)); n = len(ids); ix = {l: i for i, l in enumerate(ids)}
    km = [[0.0] * n for _ in range(n)]; mn = [[0] * n for _ in range(n)]
    got = set()
    for r in conn.execute("""SELECT from_location_id AS a,to_location_id AS b,distance_km,duration_min
            FROM Distance_Cache_Entries WHERE from_location_id = ANY(%s) AND to_location_id = ANY(%s)
            AND NOT (%s AND provider='haversine' AND computed_at < now() - interval '1 day')""",
            (ids, ids, bool(core.OSRM_URL))).fetchall():
        i, j = ix[r["a"]], ix[r["b"]]; km[i][j] = float(r["distance_km"]); mn[i][j] = int(r["duration_min"]); got.add((i, j))
    miss = [(i, j) for i in range(n) for j in range(n) if i != j and (i, j) not in got]
    if miss:
        pos = {r["location_id"]: r for r in conn.execute("SELECT location_id,latitude,longitude FROM Locations WHERE location_id = ANY(%s)", (ids,)).fetchall()}
        for l in ids:
            if pos[l]["latitude"] is None: raise HTTPException(422, f"Địa điểm {l} chưa có tọa độ")
        ins = []
        use_dist = len(miss) <= 300
        for i, j in miss:
            if use_dist:
                k, m = core.distance(conn, ids[i], ids[j])
            else:
                a, b = pos[ids[i]], pos[ids[j]]
                k = round(haversine((float(a["latitude"]), float(a["longitude"])), (float(b["latitude"]), float(b["longitude"]))) * ROAD_FACTOR, 2)
                m = int(round(k / 50 * 60)); ins.append((ids[i], ids[j], k, m))
            km[i][j] = k; mn[i][j] = m
        if ins:
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO Distance_Cache_Entries VALUES(%s,%s,%s,%s,'haversine',now()) ON CONFLICT DO NOTHING", ins)
    return ix, km, mn


def _mins(t, base): return (t - base).total_seconds() / 60.0


# ---------- dựng bài toán từ CSDL ----------
def build_instance(conn, run, order_ids=None, max_orders=8, objective="Lợi nhuận", unserved_penalty=None):
    t0 = run["planned_start"]; depot = run["start_location_id"]
    q = """SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Cargo_Types ct USING(cargo_type_id) WHERE o.status='Chờ phân công'"""
    args = ()
    if order_ids: q += " AND o.order_id = ANY(%s)"; args = (order_ids,)
    orders = conn.execute(q + " ORDER BY o.order_id", args).fetchall()
    horizon = max([o["delivery_to"] for o in orders], default=t0) + dt.timedelta(hours=1)
    # xe + tài xế khả dụng
    rank = {r["license_class"]: r["rank_no"] for r in conn.execute("SELECT license_class,rank_no FROM License_Classes")}
    vt = {r["vehicle_type_id"]: r["min_license_class"] for r in conn.execute("SELECT vehicle_type_id,min_license_class FROM Vehicle_Types")}
    veh_rows = conn.execute("SELECT * FROM Vehicles WHERE status='Sẵn sàng' ORDER BY max_payload_kg DESC,vehicle_id").fetchall()
    drv_rows = [d for d in conn.execute("SELECT * FROM Drivers WHERE status='Sẵn sàng' AND license_expiry>=%s ORDER BY driver_id", (t0.astimezone(hos.LOCAL).date(),)).fetchall()
                if not hos.check_hos(conn, d["driver_id"], t0, t0 + dt.timedelta(hours=1))]
    used_d = set(); fleet = []; skipped = []
    for v in veh_rows:
        if hos.vehicle_blocked(conn, v["vehicle_id"], t0, horizon): skipped.append((v["vehicle_code"], "đang/sắp bảo dưỡng")); continue
        if conn.execute("SELECT 1 FROM Trips WHERE vehicle_id=%s AND status<>'Đã hủy' AND planned_start<%s AND planned_end>%s LIMIT 1", (v["vehicle_id"], horizon, t0)).fetchone():
            skipped.append((v["vehicle_code"], "đã có chuyến trong khung thời gian")); continue
        need = rank[vt[v["vehicle_type_id"]]]
        cand = [d for d in drv_rows if d["driver_id"] not in used_d and rank[d["license_class"]] >= need]
        cand = [d for d in cand if not conn.execute("SELECT 1 FROM Trips WHERE driver_id=%s AND status<>'Đã hủy' AND planned_start<%s AND planned_end>%s LIMIT 1", (d['driver_id'], horizon, t0)).fetchone()]
        if not cand: skipped.append((v["vehicle_code"], "không có tài xế phù hợp hoặc trùng lịch")); continue
        d = min(cand, key=lambda d: (rank[d["license_class"]], d["driver_id"])); used_d.add(d["driver_id"])
        fleet.append((v, d))
    cps = {}
    locs = [depot] + [x for o in orders for x in (o["pickup_location_id"], o["delivery_location_id"])]
    ix, km, mn = build_matrix(conn, locs)
    caps = {}
    for v, _ in fleet:
        caps[v["vehicle_id"]] = {r["capability_code"] for r in conn.execute("SELECT capability_code FROM Vehicle_Capabilities WHERE vehicle_id=%s", (v["vehicle_id"],))}
    so = []
    for o in orders:
        so.append({"pl": ix[o["pickup_location_id"]], "dl": ix[o["delivery_location_id"]], "pf": _mins(o["pickup_from"], t0), "pt": _mins(o["pickup_to"], t0),
                   "df": _mins(o["delivery_from"], t0), "dt": _mins(o["delivery_to"], t0), "ps": L._svc(o["pickup_service_min"]), "ds": L._svc(o["delivery_service_min"]),
                   "w": float(o["weight_kg"]), "v": float(o["volume_m3"]), "rev": L.order_revenue(o)})
    sv = []; inst_hp = hos.params(conn)
    for v, d in fleet:
        ok = set()
        for k, o in enumerate(orders):
            if float(o["weight_kg"]) <= float(v["max_payload_kg"]) and float(o["volume_m3"]) <= float(v["cargo_volume_m3"]) and not (L.need_caps(o) - caps[v["vehicle_id"]]) and L.type_ok(o, v): ok.add(k)
        cp = cps.setdefault(v["vehicle_type_id"], L.cost_params(conn, v["vehicle_type_id"]))
        hp_ = inst_hp
        others_lo = hos._busy(conn, d["driver_id"], t0 - dt.timedelta(days=7), t0, None); others_hi = hos._busy(conn, d["driver_id"], t0, t0 + dt.timedelta(days=7), None)
        used = max(hos._minutes(others_lo, t0 - dt.timedelta(days=7), t0), hos._minutes(others_hi, t0, t0 + dt.timedelta(days=7)))
        sv.append({"budget": max(0.0, hp_["week"] - used), "start": ix[depot], "end": None, "t0": 0.0, "cap_w": float(v["max_payload_kg"]), "cap_v": float(v["cargo_volume_m3"]),
                   "c_km": float(v["fuel_norm_l_per_100km"]) / 100 * cp.get("FUEL", 24000) + float(v["cost_per_km"]) * cp.get("WEAR", 1),
                   "deadline": L.license_deadline(d['license_expiry'], t0),
                   "c_min": cp.get("DRV", 65000) / 60.0, "max_orders": max_orders, "ok": ok})
    inst = S.Inst(so, sv, km, mn, hos.params(conn), objective, unserved_penalty)
    return inst, orders, fleet, ix, skipped


# ---------- lưu kết quả ----------
def persist_solution(conn, user, run, inst, orders, fleet, ix, pool, stats):
    rid = run["run_id"]; t0 = run["planned_start"]; HP = inst.hp
    inv = {i: l for l, i in ix.items()}
    ids = L.cat_ids(conn); depot = run["start_location_id"]
    dist = lambda a, b: (inst.km[ix[a]][ix[b]], inst.mn[ix[a]][ix[b]])
    for v, d in fleet:
        conn.execute("INSERT INTO Planning_Run_Vehicles(run_id,vehicle_id,driver_id,start_location_id,end_location_id) VALUES(%s,%s,%s,%s,%s)", (rid, v["vehicle_id"], d["driver_id"], depot, depot))
    served_any = set()
    best_served = {orders[s >> 1]["order_id"] for r in pool[0].routes for s in r if not s & 1} if pool else set()
    for p in pool:
        for r in p.routes:
            for s in r: served_any.add(orders[s >> 1]["order_id"])
    reasons = {}
    for k, o in enumerate(orders):
        okv = [vi for vi in range(inst.m) if k in inst.v[vi]["ok"]]
        if o["order_id"] in best_served: reasons[o["order_id"]] = None
        elif not okv: reasons[o["order_id"]] = "Không có xe phù hợp"
        else: reasons[o["order_id"]] = "Khác"
    for k, o in enumerate(orders):
        okv = [vi for vi in range(inst.m) if k in inst.v[vi]["ok"]]
        conn.execute("""INSERT INTO Planning_Candidates(run_id,order_id,is_eligible,ok_location,ok_direction,ok_weight,ok_volume,ok_cargo,ok_time,reject_reason,checked_at)
                        VALUES(%s,%s,%s,NULL,NULL,%s,%s,%s,%s,%s,now())""",
                     (rid, o["order_id"], reasons[o["order_id"]] is None, True if okv else None, True if okv else None,
                      True if okv else None, True if o["order_id"] in best_served else None, reasons[o["order_id"]]))
    results = []
    for rank, sol in enumerate(pool, start=1):
        routes = []
        for vi, r in enumerate(sol.routes):
            if not r: continue
            v, d = fleet[vi]
            stops = []
            for s in r:
                o = orders[s >> 1]; stops.append(L.order_stops(o)[s & 1])
            end_loc = stops[-1][2]
            seq = L.simulate(dist, depot, stops, t0, HP, end_loc)
            if seq is None: routes = None; break
            routes.append((vi, v, d, [orders[s >> 1] for s in r if not s & 1], seq))
        if not routes: continue
        tot_cost = 0; costs_by = {"FUEL": 0, "WEAR": 0, "DRV": 0}; rev = 0.0; km_tot = 0.0; w_tot = v_tot = 0.0; cap_w = 0.0
        per = []
        peak_sum = 0.0
        for vi, v, d, os_, seq in routes:
            peak_sum += L.route_metrics(seq, 0)[0]
            c = L.plan_cost(conn, v, seq["km"], seq["minutes"]); per.append(c)
            for k in costs_by: costs_by[k] += c[k]
            tot_cost += c["TOTAL"]; rev += sum(L.order_revenue(o) for o in os_); km_tot += seq["km"]
            w_tot += sum(float(o["weight_kg"]) for o in os_); v_tot += sum(float(o["volume_m3"]) for o in os_); cap_w += float(v["max_payload_kg"])
        cb = conn.execute("INSERT INTO Candidate_Combos(run_id,total_weight_kg,total_volume_m3,load_utilization_pct,vehicle_id) VALUES(%s,%s,%s,%s,NULL) RETURNING combo_id",
                          (rid, w_tot, v_tot, round(100 * peak_sum / cap_w, 2))).fetchone()["combo_id"]
        for _, _, _, os_, _ in routes:
            for o in os_: conn.execute("INSERT INTO Combo_Orders(combo_id,run_id,order_id) VALUES(%s,%s,%s)", (cb, rid, o["order_id"]))
        res = conn.execute("""INSERT INTO Optimization_Results(run_id,combo_id,rank_no,total_revenue,total_cost,total_distance_km,incremental_profit,empty_km_saved,status,created_at)
                              VALUES(%s,%s,%s,%s,%s,%s,%s,NULL,'Đề xuất',now()) RETURNING result_id""", (rid, cb, rank, rev, tot_cost, km_tot, round(rev - tot_cost))).fetchone()["result_id"]
        for (vi, v, d, os_, seq), c in zip(routes, per):
            rt = conn.execute("INSERT INTO Routes(owner_type,route_type,total_distance_km,total_duration_min,created_at) VALUES('Phương án','Kế hoạch',%s,%s,now()) RETURNING route_id", (seq["km"], seq["minutes"])).fetchone()["route_id"]
            for i, (a, b, dd, m) in enumerate(seq["legs"], start=1):
                stp = seq["plan"][i - 1]
                conn.execute("INSERT INTO Route_Details(route_id,sequence_no,from_location_id,to_location_id,distance_km,duration_min,stop_type,order_id,planned_arrival) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                             (rt, i, a, b, dd, m, stp["stop_type"] if stp["stop_type"] != "Kết thúc" else None, stp["order"]["order_id"] if stp["order"] else None, stp["arrive"]))
            conn.execute("INSERT INTO Result_Vehicles(result_id,vehicle_id,driver_id,route_id) VALUES(%s,%s,%s,%s)", (res, v["vehicle_id"], d["driver_id"], rt))
            pk = {o["order_id"]: {"p": None, "d": None} for o in os_}
            for i, s in enumerate(seq["plan"], start=1):
                if s["order"]: pk[s["order"]["order_id"]]["p" if s["stop_type"] == "Lấy hàng" else "d"] = i
            share = {o["order_id"]: L.order_revenue(o) for o in os_}; tot = sum(share.values()) or 1.0
            for o in os_:
                part = share[o["order_id"]] / tot; ec = round(c["TOTAL"] * part)
                conn.execute("INSERT INTO Backhaul_Matches(result_id,order_id,extra_distance_km,extra_revenue,extra_cost,profit,vehicle_id,pickup_seq,delivery_seq) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                             (res, o["order_id"], round(seq["km"] * part, 2), share[o["order_id"]], ec, share[o["order_id"]] - ec, v["vehicle_id"], pk[o["order_id"]]["p"], pk[o["order_id"]]["d"]))
        for cc in ("FUEL", "WEAR", "DRV"):
            conn.execute("INSERT INTO Plan_Costs(owner_type,result_id,category_id,amount) VALUES('Phương án',%s,%s,%s)", (res, ids[cc], costs_by[cc]))
        results.append(res)
    return results


# ---------- công việc nền ----------
def create_run(conn, user, b):
    """Tạo bản ghi chạy 'Đang chạy' (được chốt trước khi luồng nền bắt đầu)."""
    ps = b["planned_start"] if b["planned_start"].tzinfo else b["planned_start"].replace(tzinfo=hos.LOCAL)
    run = conn.execute("""INSERT INTO Planning_Runs(run_type,planned_start,start_location_id,end_location_id,max_orders_per_trip,allow_multi_vehicle,status,created_by,created_at,objective)
                          VALUES('Chiều đi',%s,%s,%s,%s,true,'Đang chạy',%s,now(),%s) RETURNING run_id""",
                       (ps, b["start_location_id"], b["start_location_id"], b["max_orders"], user["user_id"], b["objective"])).fetchone()
    conn.execute("INSERT INTO Planning_Run_Stats(run_id,time_limit_sec) VALUES(%s,%s)", (run["run_id"], b["time_limit_sec"]))
    audit(conn, user["user_id"], "create", "Planning_Runs", run["run_id"], {"loại": "gán tự động", "giới hạn giây": b["time_limit_sec"]})
    return run["run_id"]


def run_job(tenant_id, run_id, user, b):
    """Chạy trong luồng nền với kết nối riêng (đúng tenant/RLS). NFR-021: không chặn các yêu cầu khác."""
    key = (tenant_id, run_id)
    with _lock: JOBS[key] = {"cancel": False, "started": time.time(), "limit": b["time_limit_sec"]}
    conn = None
    try:
        conn = psycopg.connect(core.DSN, row_factory=dict_row, autocommit=False)
        conn.execute("SELECT set_config('app.tenant_id', %s, false)", (str(tenant_id),)); conn.commit()
        run = conn.execute("SELECT * FROM Planning_Runs WHERE run_id=%s", (run_id,)).fetchone()
        inst, orders, fleet, ix, skipped = build_instance(conn, run, b.get("order_ids"), b["max_orders"], b["objective"])
        conn.commit()
        if not orders: _finish(conn, run_id, "Hoàn tất", {"n_orders": 0, "n_vehicles": len(fleet), "n_unserved": 0, "details": {"ghi_chu": "Không có đơn chờ phân công"}}); return
        if not fleet: _finish(conn, run_id, "Hoàn tất", {"n_orders": len(orders), "n_vehicles": 0, "n_unserved": len(orders), "details": {"ghi_chu": "Không có xe/tài xế khả dụng", "bo_qua_xe": skipped}}); return
        res = S.solve(inst, time_limit=b["time_limit_sec"], seed=b.get("seed", 1), pool_size=3, should_stop=lambda: JOBS.get(key, {}).get("cancel"))
        if JOBS.get(key, {}).get("cancel"):
            conn.execute("UPDATE Planning_Runs SET status='Hủy',completed_at=now() WHERE run_id=%s", (run_id,)); conn.commit(); return
        pool = res["pool"]
        # chỉ giữ các phương án phục vụ nhiều đơn như nghiệm tốt nhất (tránh gợi ý phương án bỏ sót đơn)
        n_best = sum(1 for r in pool[0].routes for s in r if not s & 1)
        pool = [p for p in pool if sum(1 for r in p.routes for s in r if not s & 1) == n_best] or pool[:1]
        persist_solution(conn, user, run, inst, orders, fleet, ix, pool, res)
        best = res["best"]
        det = {"toan_tu": res["stats"], "bo_qua_xe": skipped, "xe_su_dung": sum(1 for r in best.routes if r), "thuat_toan": "ALNS (Ropke & Pisinger 2006)"}
        _finish(conn, run_id, "Hoàn tất", {"iterations": res["iters"], "elapsed_sec": round(res["elapsed"], 2), "initial_objective": res["init_obj"], "final_objective": best.obj,
                                          "n_orders": len(orders), "n_vehicles": len(fleet), "n_unserved": len(best.unserved), "details": det}, planned_end=run["planned_start"] + dt.timedelta(hours=24))
        audit(conn, user["user_id"], "create", "Optimization_Results", run_id, {"phương án": len(pool), "đơn": len(orders), "xe": len(fleet)}); conn.commit()
    except Exception as e:
        try:
            if conn: conn.rollback(); _finish(conn, run_id, "Lỗi", {"n_orders": 0, "n_vehicles": 0, "n_unserved": 0, "details": {}, "error": (str(e) or e.__class__.__name__)[:480]})
        except Exception: pass
        traceback.print_exc()
    finally:
        with _lock: JOBS.pop(key, None)
        if conn:
            try: conn.close()
            except Exception: pass


def _finish(conn, run_id, status, st, planned_end=None):
    conn.execute("UPDATE Planning_Runs SET status=%s,completed_at=now(),planned_end=COALESCE(%s,planned_end) WHERE run_id=%s", (status, planned_end, run_id))
    st = dict(st); det = st.pop("details", {})
    conn.execute("""UPDATE Planning_Run_Stats SET iterations=%s,elapsed_sec=%s,initial_objective=%s,final_objective=%s,n_orders=%s,n_vehicles=%s,n_unserved=%s,details=%s,error=%s WHERE run_id=%s""",
                 (st.get("iterations"), st.get("elapsed_sec"), st.get("initial_objective"), st.get("final_objective"), st.get("n_orders"), st.get("n_vehicles"), st.get("n_unserved"), Jsonb(det), st.get("error"), run_id))
    conn.commit()


def cancel(tenant_id, run_id):
    j = JOBS.get((tenant_id, run_id))
    if j: j["cancel"] = True; return True
    return False


def progress(tenant_id, run_id):
    j = JOBS.get((tenant_id, run_id))
    if not j: return None
    el = time.time() - j["started"]
    return {"elapsed_sec": round(el, 1), "percent": min(99, int(100 * el / max(1, j["limit"])))}


# ---------- xác nhận phương án chiều đi ----------
def confirm_outbound(conn, user, res, run):
    t0 = run["planned_start"]; HP = hos.params(conn); depot = run["start_location_id"]
    dist = lambda a, b: core.distance(conn, a, b)
    rvs = conn.execute("SELECT * FROM Result_Vehicles WHERE result_id=%s ORDER BY vehicle_id", (res["result_id"],)).fetchall()
    out = []
    for rv in rvs:
        veh = conn.execute("SELECT * FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (rv["vehicle_id"],)).fetchone()
        drv = conn.execute("SELECT * FROM Drivers WHERE driver_id=%s FOR UPDATE", (rv["driver_id"],)).fetchone()
        ms = conn.execute("SELECT * FROM Backhaul_Matches WHERE result_id=%s AND vehicle_id=%s", (res["result_id"], rv["vehicle_id"])).fetchall()
        orders = conn.execute("""SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Cargo_Types ct USING(cargo_type_id) WHERE o.order_id = ANY(%s) FOR UPDATE OF o""", ([m["order_id"] for m in ms],)).fetchall()
        for o in orders:
            if o["status"] != "Chờ phân công": raise HTTPException(409, f"Đơn {o['order_code']} không còn ở trạng thái Chờ phân công (đang '{o['status']}'). Hãy chạy lại gán tự động.")
        stops = L.matched_stops(orders, ms)
        end_loc = stops[-1][2]
        seq = L.simulate(dist, depot, stops, t0, HP, end_loc)
        if not seq: raise HTTPException(409, f"Tuyến xe {veh['vehicle_code']} không còn khả thi về khung giờ. Hãy chạy lại gán tự động.")
        tid, code = L.persist_trip(conn, user, veh, drv, "đi", None, depot, end_loc, orders, seq, t0, ["Đã phân công", "Chờ lấy hàng"])
        conn.execute("UPDATE Result_Vehicles SET backhaul_trip_id=%s WHERE result_id=%s AND vehicle_id=%s", (tid, res["result_id"], rv["vehicle_id"]))
        out.append({"trip_id": tid, "trip_code": code, "vehicle_code": veh["vehicle_code"]})
    return out
