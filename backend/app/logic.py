"""Nghiệp vụ: dựng tuyến, chi phí, tạo chuyến, tối ưu chiều về."""
import itertools, datetime as dt
from fastapi import HTTPException
from .core import distance, set_status, walk, init_trip_history, audit, setting
from . import hos

TZ = dt.timezone.utc


def now(): return dt.datetime.now(TZ)


# ---------- chi phí ----------
def cost_params(conn, vehicle_type_id=None):
    """Đơn giá đang hiệu lực hôm nay; đơn giá riêng theo loại xe ghi đè đơn giá chung (FR-100)."""
    rows = conn.execute("""SELECT c.code,p.unit_price FROM Cost_Parameters p JOIN Cost_Categories c USING(category_id)
                           WHERE p.valid_from<=current_date AND (p.valid_to IS NULL OR p.valid_to>=current_date)
                             AND (p.vehicle_type_id IS NULL OR p.vehicle_type_id=%s) ORDER BY (p.vehicle_type_id IS NOT NULL),p.valid_from""", (vehicle_type_id,)).fetchall()
    return {r["code"]: float(r["unit_price"]) for r in rows}


def plan_cost(conn, veh, km, minutes):
    p = cost_params(conn, veh.get("vehicle_type_id"))
    fuel = km * float(veh["fuel_norm_l_per_100km"]) / 100 * p.get("FUEL", 24000)
    wear = km * float(veh["cost_per_km"]) * p.get("WEAR", 1)
    drv = minutes / 60 * p.get("DRV", 65000)
    d = {"FUEL": round(fuel), "WEAR": round(wear), "DRV": round(drv)}
    d["TOTAL"] = sum(d.values())
    return d


def cat_ids(conn):
    return {r["code"]: r["category_id"] for r in conn.execute("SELECT category_id,code FROM Cost_Categories")}


# ---------- dựng tuyến cho một tập đơn ----------
def order_stops(o):
    return [("Lấy hàng", o, o["pickup_location_id"], o["pickup_from"], o["pickup_to"], _svc(o["pickup_service_min"])),
            ("Giao hàng", o, o["delivery_location_id"], o["delivery_from"], o["delivery_to"], _svc(o["delivery_service_min"]))]


def simulate(dist, start_loc, seq_stops, t0, HP, fin=None):
    """Mô phỏng một thứ tự điểm dừng cố định (kèm nghỉ bắt buộc). dist(a,b)->(km,phút). Trả None nếu lỡ khung giờ."""
    cur, t, km, legs, plan = start_loc, t0, 0.0, [], []
    since = 0; nbreaks = 0; worked = 0; rests = []
    for st in seq_stops:
        d, m0 = dist(cur, st[2])
        nb, since = hos.breaks_needed(since, m0, HP["cont"]); nbreaks += nb
        t_leg = t
        arr, worked = hos.advance(t, worked, m0 + nb * HP["brk"], HP, rests)   # chèn nghỉ bắt buộc: lái liên tục / nghỉ qua đêm
        if arr < st[3]:                                                         # chờ mở cửa khung giờ (chờ dài >= nghỉ tối thiểu thì tính là nghỉ)
            wait = (st[3] - arr).total_seconds() / 60
            if wait >= HP["rest"]: rests.append((arr, st[3])); worked = 0; arr = st[3]   # chờ dài = nghỉ giữa hai ca
            else: arr, worked = hos.advance(arr, worked, wait, HP, rests)
        if arr > st[4]: return None
        dep, worked = hos.advance(arr, worked, st[5], HP, rests)
        legs.append((cur, st[2], d, int((arr - t_leg).total_seconds() // 60)))
        plan.append({"stop_type": st[0], "order": st[1], "location_id": st[2], "arrive": arr, "depart": dep})
        km += d; cur, t = st[2], dep
        if st[5] >= HP["brk"]: since = 0      # thời gian bốc/dỡ đủ dài được tính là nghỉ
    if fin is not None and fin != cur:
        d, m0 = dist(cur, fin)
        nb, since = hos.breaks_needed(since, m0, HP["cont"]); nbreaks += nb
        t_leg = t; t, worked = hos.advance(t, worked, m0 + nb * HP["brk"], HP, rests)
        legs.append((cur, fin, d, int((t - t_leg).total_seconds() // 60))); km += d
        plan.append({"stop_type": "Kết thúc", "order": None, "location_id": fin, "arrive": t, "depart": None})
    elif fin is not None:
        plan.append({"stop_type": "Kết thúc", "order": None, "location_id": fin, "arrive": t, "depart": None})
    mins = int((t - t0).total_seconds() // 60 - sum((e - s_).total_seconds() for s_, e in rests) // 60)   # thời gian làm việc (không tính nghỉ qua đêm)
    return {"km": round(km, 2), "minutes": mins, "legs": legs, "plan": plan, "end_time": t, "breaks": nbreaks, "rests": rests}


def best_sequence(conn, start_loc, orders, t0, end_loc=None, return_to=None, capacity=None):
    """Hoán vị mọi điểm dừng (lấy trước giao), tôn trọng khung giờ. Trả None nếu bất khả thi.
    Duyệt chính xác tới 4 đơn; với 5–8 đơn, chèn từng cặp lấy/giao vào tuyến khả thi."""
    from functools import lru_cache
    stops = [s for o in orders for s in order_stops(o)]
    best = None
    HP = hos.params(conn)
    @lru_cache(maxsize=None)
    def dist(a, b):
        return distance(conn, a, b)
    fin = return_to or end_loc
    def feasible(path):
        if capacity and any(load > bound + 1e-8 for load, bound in zip(peak_load(path), capacity)):
            return None
        return simulate(dist, start_loc, path, t0, HP, fin)
    if len(orders) > 4:
        for field in ('pickup_to', 'delivery_to', 'pickup_from'):
            path = []
            for order in sorted(orders, key=lambda o: (o[field], o['order_id'])):
                pickup, delivery = order_stops(order)
                choice = None
                for i in range(len(path) + 1):
                    for j in range(i, len(path) + 1):
                        trial = path[:i] + [pickup] + path[i:j] + [delivery] + path[j:]
                        result = feasible(trial)
                        if result and (choice is None or (result['km'], result['end_time']) < choice[:2]):
                            choice = (result['km'], result['end_time'], trial, result)
                if choice is None:
                    break
                path = choice[2]
            else:
                if best is None or choice[0] < best['km']:
                    best = choice[3]
        return best
    for perm in itertools.permutations(range(len(stops))):
        ok = True; seen = set()
        for i in perm:
            if stops[i][0] == "Lấy hàng": seen.add(stops[i][1]["order_id"])
            elif stops[i][1]["order_id"] not in seen: ok = False; break
        if not ok: continue
        r = feasible([stops[i] for i in perm])
        if r and (best is None or r["km"] < best["km"]): best = r
    return best


def matched_stops(orders, matches):
    by_id = {o['order_id']: o for o in orders}
    slots = {}
    for m in matches:
        p, d = m['pickup_seq'], m['delivery_seq']
        order = by_id.pop(m['order_id'], None)
        if not order or not p or not d or p >= d or p in slots or d in slots:
            raise HTTPException(409, 'Thứ tự lấy/giao không hợp lệ. Hãy lập lại phương án.')
        slots[p], slots[d] = order_stops(order)
    if by_id or not slots or set(slots) != set(range(1, len(slots) + 1)):
        raise HTTPException(409, 'Phương án thiếu điểm dừng. Hãy lập lại phương án.')
    return [slots[i] for i in sorted(slots)]


def peak_load(stops):
    """Tải/thể tích đỉnh dọc tuyến (lấy cộng, giao trừ) cho thứ tự điểm dừng cố định."""
    w = v = pw = pv = 0.0
    for st in stops:
        o = st[1]; sg = 1 if st[0] == "Lấy hàng" else -1
        w += sg * float(o["weight_kg"]); v += sg * float(o["volume_m3"]); pw = max(pw, w); pv = max(pv, v)
    return pw, pv


def need_caps(o):
    """Năng lực xe bắt buộc của đơn: theo đơn, theo loại hàng, và thùng lạnh nếu yêu cầu bảo quản mát/lạnh/đông lạnh (FR-003)."""
    c = {x for x in (o.get("required_capability_code"), o.get("cargo_cap")) if x}
    if (o.get("storage_condition") or "Thường") != "Thường": c.add("LANH")
    return c


def type_ok(o, veh):
    p = o.get("preferred_vehicle_type_id")
    return not p or p == veh["vehicle_type_id"]


def license_deadline(expiry, start):
    midnight = dt.datetime.combine(expiry + dt.timedelta(days=1), dt.time.min, hos.LOCAL)
    return (midnight - start).total_seconds() / 60 - 5  # gồm 5 phút kết thúc chuyến


def _validate_assignment_window(conn, veh, drv, start_loc, end_loc, window, current_trip=None):
    """Require enough time to reach the proposed window from adjacent non-cancelled trips."""
    excluded = current_trip['trip_id'] if current_trip else None
    previous = conn.execute("""SELECT trip_id,trip_code,end_location_id,planned_end,actual_end
        FROM Trips WHERE status<>'Đã hủy' AND (vehicle_id=%s OR driver_id=%s)
          AND trip_id IS DISTINCT FROM %s
          AND COALESCE(actual_end,planned_end)<=%s
          AND (actual_start IS NOT NULL OR status NOT IN ('Hoàn thành','Đã hủy'))
        ORDER BY COALESCE(actual_end,planned_end) DESC LIMIT 1""",
        (veh['vehicle_id'], drv['driver_id'], excluded, window[0])).fetchone()
    following = conn.execute("""SELECT trip_id,trip_code,start_location_id,planned_start,actual_start
        FROM Trips WHERE status<>'Đã hủy' AND (vehicle_id=%s OR driver_id=%s)
          AND trip_id IS DISTINCT FROM %s AND COALESCE(actual_start,planned_start)>=%s
          AND (actual_start IS NOT NULL OR status NOT IN ('Hoàn thành','Đã hủy'))
        ORDER BY COALESCE(actual_start,planned_start) LIMIT 1""",
        (veh['vehicle_id'], drv['driver_id'], excluded, window[1])).fetchone()
    from .planner import build_matrix
    if previous:
        if previous['end_location_id'] is None or start_loc is None:
            raise HTTPException(409, f"Không xác định được điểm nối lịch với chuyến {previous['trip_code']}")
        _, _, minutes = build_matrix(conn, [previous['end_location_id'], start_loc])
        gap = (window[0] - (previous.get('actual_end') or previous['planned_end'])).total_seconds() / 60
        required = minutes[0][1]
        if gap < required:
            raise HTTPException(409, f"Không đủ thời gian di chuyển từ chuyến {previous['trip_code']}: cần {required} phút, chỉ có {max(0, gap):.0f} phút")
    if following:
        if end_loc is None or following['start_location_id'] is None:
            raise HTTPException(409, f"Không xác định được điểm nối lịch với chuyến {following['trip_code']}")
        _, _, minutes = build_matrix(conn, [end_loc, following['start_location_id']])
        gap = ((following.get('actual_start') or following['planned_start']) - window[1]).total_seconds() / 60
        required = minutes[0][1]
        if gap < required:
            raise HTTPException(409, f"Không đủ thời gian di chuyển tới chuyến {following['trip_code']}: cần {required} phút, chỉ có {max(0, gap):.0f} phút")


def check_assignment(conn, veh, drv, orders, window=None, peak=None, *, current_trip=None, start_location_id=None, end_location_id=None):
    active = current_trip and current_trip.get('actual_start') is not None
    if veh["status"] != "Sẵn sàng" and not (active and current_trip['vehicle_id'] == veh['vehicle_id']):
        raise HTTPException(422, f"Xe {veh['vehicle_code']} đang ở trạng thái {veh['status']}")
    if drv["status"] != "Sẵn sàng" and not (active and current_trip['driver_id'] == drv['driver_id']):
        raise HTTPException(422, f"Tài xế {drv['full_name']} đang ở trạng thái {drv['status']}")
    rank = {r["license_class"]: r["rank_no"] for r in conn.execute("SELECT license_class,rank_no FROM License_Classes")}
    need = conn.execute("SELECT min_license_class FROM Vehicle_Types WHERE vehicle_type_id=%s", (veh["vehicle_type_id"],)).fetchone()["min_license_class"]
    if rank[drv["license_class"]] < rank[need]:
        raise HTTPException(422, f"Hạng GPLX {drv['license_class']} không đủ điều kiện lái loại xe này (cần tối thiểu {need})")
    if window:
        end_d = window[1].astimezone(hos.LOCAL).date()
        conflict = conn.execute("""SELECT trip_code FROM Trips WHERE status <> 'Đã hủy'
            AND (vehicle_id=%s OR driver_id=%s) AND trip_id IS DISTINCT FROM %s
            AND COALESCE(actual_end,planned_end)>%s AND COALESCE(actual_start,planned_start)<%s
            AND (actual_start IS NOT NULL OR status NOT IN ('Hoàn thành','Đã hủy'))
            LIMIT 1""",
            (veh['vehicle_id'], drv['driver_id'], current_trip['trip_id'] if current_trip else None, window[0], window[1])).fetchone()
        if conflict:
            raise HTTPException(409, f"Xe hoặc tài xế trùng lịch chuyến {conflict['trip_code']}")
        proposed_start = start_location_id if start_location_id is not None else (current_trip.get('start_location_id') if current_trip else (orders[0].get('pickup_location_id') if orders else None))
        proposed_end = end_location_id if end_location_id is not None else (current_trip.get('end_location_id') if current_trip else None)
        _validate_assignment_window(conn, veh, drv, proposed_start, proposed_end, window, current_trip)
        if drv.get("license_expiry") and drv["license_expiry"] < end_d:   # BE-07
            raise HTTPException(422, f"GPLX của {drv['full_name']} hết hạn ngày {drv['license_expiry']:%d/%m/%Y}, trước khi chuyến kết thúc")
        mt = hos.vehicle_blocked(conn, veh["vehicle_id"], *window)
        if mt: raise HTTPException(422, f"Xe {veh['vehicle_code']} có lịch {mt['maint_type'].lower()} từ {mt['start_at']:%d/%m %H:%M}" + (f" đến {mt['back']:%d/%m %H:%M}" if mt["back"] else ""))
    w = sum(float(o["weight_kg"]) for o in orders); v = sum(float(o["volume_m3"]) for o in orders)
    if peak: w, v = peak          # tuyến lấy/giao xen kẽ: kiểm tra theo tải đỉnh dọc đường
    if w > float(veh["max_payload_kg"]): raise HTTPException(422, f"Tổng khối lượng {w:.0f} kg vượt tải trọng xe {float(veh['max_payload_kg']):.0f} kg")
    if v > float(veh["cargo_volume_m3"]): raise HTTPException(422, f"Tổng thể tích {v:.1f} m³ vượt thể tích thùng xe {float(veh['cargo_volume_m3']):.1f} m³")
    caps = {r["capability_code"] for r in conn.execute("SELECT capability_code FROM Vehicle_Capabilities WHERE vehicle_id=%s", (veh["vehicle_id"],))}
    for o in orders:
        miss = need_caps(o) - caps
        if miss:
            raise HTTPException(422, f"Đơn {o['order_code']} yêu cầu năng lực '{', '.join(sorted(miss))}' mà xe không có")
        if not type_ok(o, veh):
            pv = conn.execute("SELECT name FROM Vehicle_Types WHERE vehicle_type_id=%s", (o["preferred_vehicle_type_id"],)).fetchone()["name"]
            raise HTTPException(422, f"Đơn {o['order_code']} yêu cầu loại xe '{pv}'")
    return w, v


def order_revenue(o): return float(o["freight_price"] or 0) + float(o["other_revenue"] or 0)


def _svc(v):
    """Thời gian phục vụ: giữ nguyên 0 phút; chỉ dùng mặc định 15 khi thiếu dữ liệu (BE-12)."""
    return 15 if v is None else int(v)


def new_trip_code(conn, prefix="CD"):
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('trip_code'))")
    n = conn.execute("SELECT count(*) AS n FROM Trips").fetchone()["n"] + 1
    while conn.execute("SELECT 1 FROM Trips WHERE trip_code=%s", (f"{prefix}-{n:04d}",)).fetchone(): n += 1
    return f"{prefix}-{n:04d}"


def persist_trip(conn, user, veh, drv, direction, outbound_id, start_loc, end_loc, orders, seq, planned_start, base_status_path, rev_note=None):
    """Tạo chuyến + đơn + điểm dừng + tuyến kế hoạch + chi phí dự kiến. Trả trip_id."""
    plan = seq["plan"]
    p_end = plan[-1]["arrive"] + dt.timedelta(minutes=5)
    w, v = peak_load([(s['stop_type'], s['order']) for s in plan if s['order']])
    current = conn.execute('SELECT * FROM Trips WHERE trip_id=%s', (outbound_id,)).fetchone() if outbound_id else None
    check_assignment(conn, veh, drv, orders, (planned_start, p_end), peak=(w, v), current_trip=current,
                     start_location_id=start_loc, end_location_id=end_loc)
    hos.enforce(conn, drv["driver_id"], planned_start, p_end, rests=seq.get("rests", ()))
    code = new_trip_code(conn, "CD" if direction == "đi" else "CV")
    tr = conn.execute("""INSERT INTO Trips(trip_code,vehicle_id,driver_id,direction,outbound_trip_id,start_location_id,end_location_id,planned_start,planned_end,
                         residual_weight_kg,residual_volume_m3,backhaul_eligible,status,confirmed_by,confirmed_at,created_at,updated_at)
                         VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Chờ khởi hành',%s,now(),now(),now()) RETURNING trip_id""",
                      (code, veh["vehicle_id"], drv["driver_id"], direction, outbound_id, start_loc, end_loc, planned_start, p_end,
                       max(0.0, float(veh["max_payload_kg"]) - w), max(0.0, float(veh["cargo_volume_m3"]) - v), direction == "đi", user["user_id"])).fetchone()
    tid = tr["trip_id"]
    init_trip_history(conn, tid, user["user_id"])
    for rs, re_ in seq.get("rests", ()):
        conn.execute("INSERT INTO Trip_Rests(trip_id,rest_start,rest_end) VALUES(%s,%s,%s)", (tid, rs, re_))
    for o in orders:
        conn.execute("INSERT INTO Trip_Orders(trip_id,order_id,load_status) VALUES(%s,%s,'Chờ bốc')", (tid, o["order_id"]))
        walk(conn, "order", o["order_id"], base_status_path, user["user_id"])
    conn.execute("INSERT INTO Trip_Stops(trip_id,order_id,location_id,stop_type,sequence_no,planned_arrival,planned_departure) VALUES(%s,NULL,%s,'Xuất phát',1,%s,%s)",
                 (tid, start_loc, planned_start, planned_start))
    for i, s in enumerate(plan, start=2):
        conn.execute("INSERT INTO Trip_Stops(trip_id,order_id,location_id,stop_type,sequence_no,planned_arrival,planned_departure) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                     (tid, s["order"]["order_id"] if s["order"] else None, s["location_id"], s["stop_type"], i, s["arrive"], s["depart"]))
    # tuyến kế hoạch
    rt = conn.execute("INSERT INTO Routes(owner_type,trip_id,route_type,total_distance_km,total_duration_min,created_at) VALUES('Chuyến',%s,'Kế hoạch',%s,%s,now()) RETURNING route_id",
                      (tid, seq["km"], seq["minutes"])).fetchone()
    cur = start_loc
    for i, (a, b, d, m) in enumerate(seq["legs"], start=1):
        stp = plan[i - 1]
        conn.execute("INSERT INTO Route_Details(route_id,sequence_no,from_location_id,to_location_id,distance_km,duration_min,stop_type,order_id,planned_arrival) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                     (rt["route_id"], i, a, b, d, m, stp["stop_type"] if stp["stop_type"] != "Kết thúc" else None, stp["order"]["order_id"] if stp["order"] else None, stp["arrive"]))
    # kinh tế dự kiến
    cost = plan_cost(conn, veh, seq["km"], seq["minutes"])
    ids = cat_ids(conn)
    for c in ("FUEL", "WEAR", "DRV"):
        conn.execute("INSERT INTO Costs(trip_id,category_id,nature,amount,incurred_at,is_backhaul_incremental,recorded_by,data_source) VALUES(%s,%s,'Dự kiến',%s,now(),%s,%s,'Nhập tay')",
                     (tid, ids[c], cost[c], direction == "về", user["user_id"]))
    rev = sum(order_revenue(o) for o in orders)
    conn.execute("INSERT INTO Economic_Results(trip_id,nature,revenue,total_cost,contribution_profit,calculated_at,calculated_by,data_source) VALUES(%s,'Dự kiến',%s,%s,%s,now(),%s,'Nhập tay')",
                 (tid, rev, cost["TOTAL"], rev - cost["TOTAL"], user["user_id"]))
    audit(conn, user["user_id"], "create", "Trips", tid, {"trip_code": code, "orders": [o["order_code"] for o in orders]})
    return tid, code


def route_metrics(seq, baseline_km):
    """Tải trên mỗi chặng là tải trước khi xử lý điểm đến của chặng đó."""
    onboard = set()
    empty = 0.0
    for leg, stop in zip(seq['legs'], seq['plan']):
        if not onboard:
            empty += float(leg[2])
        if stop['order']:
            oid = stop['order']['order_id']
            if stop['stop_type'] == 'Lấy hàng':
                onboard.add(oid)
            else:
                onboard.remove(oid)
    peak, _ = peak_load((s['stop_type'], s['order']) for s in seq['plan'] if s['order'])
    return peak, round(float(baseline_km) - empty, 2)

# ---------- tối ưu chiều về ----------
def run_backhaul(conn, user, trip_id, radius_km=120.0, max_orders=2, rest_min=60):
    base = conn.execute("SELECT * FROM Trips WHERE trip_id=%s FOR UPDATE", (trip_id,)).fetchone()
    if not base: raise HTTPException(404, "Không tìm thấy chuyến")
    if base["direction"] != "đi": raise HTTPException(422, "Chỉ lập phương án chiều về cho chuyến chiều đi")
    if base["status"] not in ("Chờ khởi hành", "Đang vận chuyển"): raise HTTPException(422, f"Chuyến đang ở trạng thái '{base['status']}', không thể lập phương án chiều về")
    if conn.execute("""SELECT 1 FROM Result_Vehicles rv JOIN Optimization_Results o USING(result_id) JOIN Planning_Runs r USING(run_id)
                       WHERE r.base_trip_id=%s AND o.status='Đã xác nhận'""", (trip_id,)).fetchone():
        raise HTTPException(409, "Chuyến này đã có phương án chiều về được xác nhận")
    veh = conn.execute("SELECT * FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (base["vehicle_id"],)).fetchone()
    expiry = conn.execute('SELECT license_expiry FROM Drivers WHERE driver_id=%s', (base['driver_id'],)).fetchone()['license_expiry']
    depot, here = base["start_location_id"], base["end_location_id"]
    t0 = base["planned_end"] + dt.timedelta(minutes=rest_min)
    max_orders = max(1, min(int(max_orders), 6))
    base_km, base_min = distance(conn, here, depot)
    base_cost = plan_cost(conn, veh, base_km, base_min)
    HP = hos.params(conn)
    if hos.shift_work_min(conn, base["driver_id"], base["planned_end"]) + base_min > HP["day"]:
        t0 = base["planned_end"] + dt.timedelta(minutes=HP["rest"])   # tài xế đã làm gần đủ giờ: chiều về chỉ bắt đầu sau khi nghỉ đủ
    ids = cat_ids(conn)

    run = conn.execute("""INSERT INTO Planning_Runs(run_type,base_trip_id,planned_start,start_location_id,end_location_id,search_radius_km,max_orders_per_trip,
                          allow_multi_vehicle,status,created_by,created_at,objective,planned_end) VALUES('Chiều về',%s,%s,%s,%s,%s,%s,false,'Đang chạy',%s,now(),'Lợi nhuận',NULL) RETURNING run_id""",
                       (trip_id, t0, here, depot, radius_km, max_orders, user["user_id"])).fetchone()
    rid = run["run_id"]
    conn.execute("INSERT INTO Planning_Run_Vehicles(run_id,vehicle_id,driver_id,start_location_id,end_location_id,base_trip_id,baseline_distance_km,baseline_cost) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                 (rid, veh["vehicle_id"], base["driver_id"], here, depot, trip_id, base_km, base_cost["TOTAL"]))
    brt = conn.execute("INSERT INTO Routes(owner_type,run_id,vehicle_id,route_type,total_distance_km,total_duration_min,created_at) VALUES('Cơ sở',%s,%s,'Cơ sở quay về rỗng',%s,%s,now()) RETURNING route_id", (rid, veh["vehicle_id"], base_km, base_min)).fetchone()
    for c in ("FUEL", "WEAR", "DRV"):
        conn.execute("INSERT INTO Plan_Costs(owner_type,run_id,category_id,amount) VALUES('Cơ sở',%s,%s,%s)", (rid, ids[c], base_cost[c]))

    caps = {r["capability_code"] for r in conn.execute("SELECT capability_code FROM Vehicle_Capabilities WHERE vehicle_id=%s", (veh["vehicle_id"],))}
    pend = conn.execute("""SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Cargo_Types ct USING(cargo_type_id)
                           WHERE o.status='Chờ phân công' AND o.order_id NOT IN (SELECT order_id FROM Trip_Orders WHERE trip_id=%s)
                           ORDER BY o.order_id FOR UPDATE OF o""", (trip_id,)).fetchall()
    cands = []
    for o in pend:
        reasons = {}
        d_pick, _ = distance(conn, here, o["pickup_location_id"])
        ok_loc = d_pick <= radius_km
        if not ok_loc: reasons["loc"] = f"Điểm lấy hàng cách điểm trả xe {d_pick:.0f} km (> {radius_km:.0f} km)"
        d_del_depot, _ = distance(conn, o["delivery_location_id"], depot)
        ok_dir = d_del_depot <= max(base_km * 0.6, 40) or d_del_depot < base_km
        if ok_dir and d_del_depot >= base_km: ok_dir = False
        if not ok_dir: reasons["dir"] = "Điểm giao không nằm trên hướng về điểm xuất phát"
        ok_w = float(o["weight_kg"]) <= float(veh["max_payload_kg"]); ok_v = float(o["volume_m3"]) <= float(veh["cargo_volume_m3"])
        if not ok_w: reasons["w"] = "Vượt tải trọng xe"
        if not ok_v: reasons["v"] = "Vượt thể tích thùng xe"
        miss = need_caps(o) - caps
        ok_c = not miss and type_ok(o, veh)
        if miss: reasons["c"] = f"Xe thiếu năng lực {', '.join(sorted(miss))}"
        elif not ok_c: reasons["c"] = "Đơn yêu cầu loại xe khác"
        ok_t = None
        if ok_loc and ok_dir and ok_w and ok_v and ok_c:
            sq = best_sequence(conn, here, [o], t0, return_to=depot)
            ok_t = sq is not None
            if not ok_t: reasons["t"] = "Không kịp khung giờ lấy/giao"
        elig = not reasons
        conn.execute("""INSERT INTO Planning_Candidates(run_id,order_id,is_eligible,ok_location,ok_direction,ok_weight,ok_volume,ok_cargo,ok_time,distance_to_route_km,reject_reason,checked_at)
                        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())""",
                     (rid, o["order_id"], elig, ok_loc, ok_dir, ok_w, ok_v, ok_c, ok_t, round(d_pick, 2), None if elig else {'loc':'Vị trí','dir':'Hướng vận chuyển','w':'Tải trọng','v':'Thể tích','c':'Loại hàng','t':'Thời gian'}[next(iter(reasons))]))
        if elig:
            cost = plan_cost(conn, veh, sq['km'], sq['minutes'])
            margin = order_revenue(o) - (cost['TOTAL'] - base_cost['TOTAL'])
            cands.append((margin, o))
    # Giới hạn ma trận khoảng cách, xếp hạng theo lợi nhuận tăng thêm thay vì doanh thu.
    cands.sort(key=lambda pair: (-pair[0], pair[1]['order_id']))
    ranked = cands
    cands = [o for _, o in ranked[:100]]
    combos = []
    if cands:
        from . import planner, solver as S      # ALNS cho tập đơn tới max_orders (thay cho duyệt vét cạn ≤3 đơn)
        ix, km_, mn_ = planner.build_matrix(conn, [here, depot] + [x for o in cands for x in (o["pickup_location_id"], o["delivery_location_id"])])
        cp = cost_params(conn, veh.get("vehicle_type_id")); mnu = lambda t: (t - t0).total_seconds() / 60.0
        so = [{"pl": ix[o["pickup_location_id"]], "dl": ix[o["delivery_location_id"]], "pf": mnu(o["pickup_from"]), "pt": mnu(o["pickup_to"]), "df": mnu(o["delivery_from"]), "dt": mnu(o["delivery_to"]),
               "ps": _svc(o["pickup_service_min"]), "ds": _svc(o["delivery_service_min"]), "w": float(o["weight_kg"]), "v": float(o["volume_m3"]), "rev": order_revenue(o)} for o in cands]
        sv = [{"start": ix[here], "end": ix[depot], "t0": 0.0, "cap_w": float(veh["max_payload_kg"]), "cap_v": float(veh["cargo_volume_m3"]),
               "c_km": float(veh["fuel_norm_l_per_100km"]) / 100 * cp.get("FUEL", 24000) + float(veh["cost_per_km"]) * cp.get("WEAR", 1), "c_min": cp.get("DRV", 65000) / 60.0,
               "deadline": license_deadline(expiry, t0), "max_orders": max_orders, "ok": set(range(len(cands)))}]
        inst = S.Inst(so, sv, km_, mn_, HP, "Lợi nhuận", unserved_penalty=0.0)      # đơn chỉ được ghép khi sinh lời
        out = S.solve(inst, time_limit=8.0, max_iter=1500, seed=7, pool_size=8)
        dist = lambda a, b: (km_[ix[a]][ix[b]], mn_[ix[a]][ix[b]])
        seen = set()
        for sol in out["pool"]:
            r = sol.routes[0]
            if not r: continue
            sub = [cands[s >> 1] for s in r if not s & 1]
            key = frozenset(o["order_id"] for o in sub)
            if key in seen: continue
            seen.add(key)
            sq = simulate(dist, here, [order_stops(cands[s >> 1])[s & 1] for s in r], t0, HP, depot)
            if not sq: continue
            if hos.check_hos(conn, base["driver_id"], t0, sq["end_time"] + dt.timedelta(minutes=5), rests=sq.get("rests", ())): continue   # vi phạm giờ lái xe
            cost = plan_cost(conn, veh, sq["km"], sq["minutes"])
            rev = sum(order_revenue(o) for o in sub)
            combos.append({"orders": sub, "seq": sq, "cost": cost, "rev": rev, "profit": rev - (cost["TOTAL"] - base_cost["TOTAL"]),
                           "w": sum(float(o["weight_kg"]) for o in sub), "v": sum(float(o["volume_m3"]) for o in sub)})
    combos.sort(key=lambda c: -c["profit"])
    keep = [c for c in combos if c["profit"] > 0][:3]
    best_rank = {}
    for rank, combo in enumerate(combos, 1):
        for order in combo['orders']:
            best_rank.setdefault(order['order_id'], (rank, combo['profit']))
    notes = []
    for pos, (margin, order) in enumerate(ranked, 1):
        oid = order['order_id']
        if pos > 100:
            note = f'Hạng {pos} theo lợi nhuận riêng, ngoài 100 đơn đưa vào tối ưu.'
        elif oid not in best_rank:
            note = f'Chưa tìm được tổ hợp hợp lệ trong lượt chạy. Lợi nhuận riêng dự kiến: {margin:.0f} đ.'
        else:
            rank, profit = best_rank[oid]
            if profit <= 0:
                note = f'Tổ hợp tốt nhất tìm được không tăng lợi nhuận ({profit:.0f} đ).'
            elif rank > 3:
                note = f'Tổ hợp tốt nhất tìm được xếp thứ {rank}, chỉ đề xuất 3 phương án đầu.'
            else:
                note = f'Có trong phương án #{rank} (tăng {profit:.0f} đ).'
        notes.append((note, rid, oid))
    if notes:
        with conn.cursor() as cursor:
            cursor.executemany('UPDATE Planning_Candidates SET selection_note=%s WHERE run_id=%s AND order_id=%s', notes)
    results = []
    for rank, c in enumerate(keep, start=1):
        peak, saved = route_metrics(c['seq'], base_km)
        cb = conn.execute("INSERT INTO Candidate_Combos(run_id,total_weight_kg,total_volume_m3,load_utilization_pct,vehicle_id) VALUES(%s,%s,%s,%s,%s) RETURNING combo_id",
                          (rid, c["w"], c["v"], round(100 * peak / float(veh["max_payload_kg"]), 2), veh["vehicle_id"])).fetchone()["combo_id"]
        for o in c["orders"]:
            conn.execute("INSERT INTO Combo_Orders(combo_id,run_id,order_id) VALUES(%s,%s,%s)", (cb, rid, o["order_id"]))
        res = conn.execute("""INSERT INTO Optimization_Results(run_id,combo_id,rank_no,total_revenue,total_cost,total_distance_km,incremental_profit,empty_km_saved,status,created_at)
                              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'Đề xuất',now()) RETURNING result_id""",
                           (rid, cb, rank, c["rev"], c["cost"]["TOTAL"], c["seq"]["km"], round(c["profit"]), saved)).fetchone()["result_id"]
        rt = conn.execute("INSERT INTO Routes(owner_type,route_type,total_distance_km,total_duration_min,created_at) VALUES('Phương án','Kế hoạch',%s,%s,now()) RETURNING route_id", (c["seq"]["km"], c["seq"]["minutes"])).fetchone()["route_id"]
        for i, (a, b, d, m) in enumerate(c["seq"]["legs"], start=1):
            stp = c["seq"]["plan"][i - 1]
            conn.execute("INSERT INTO Route_Details(route_id,sequence_no,from_location_id,to_location_id,distance_km,duration_min,stop_type,order_id,planned_arrival) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                         (rt, i, a, b, d, m, stp["stop_type"] if stp["stop_type"] != "Kết thúc" else None, stp["order"]["order_id"] if stp["order"] else None, stp["arrive"]))
        conn.execute("INSERT INTO Result_Vehicles(result_id,vehicle_id,driver_id,route_id) VALUES(%s,%s,%s,%s)", (res, veh["vehicle_id"], base["driver_id"], rt))
        pk = {o["order_id"]: {"p": None, "d": None} for o in c["orders"]}
        for i, s in enumerate(c["seq"]["plan"], start=1):
            if s["order"]:
                pk[s["order"]["order_id"]]["p" if s["stop_type"] == "Lấy hàng" else "d"] = i
        share = {o["order_id"]: order_revenue(o) for o in c["orders"]}
        tot = sum(share.values()) or 1
        for o in c["orders"]:
            part = share[o["order_id"]] / tot
            extra_km = max(0.0, c["seq"]["km"] - base_km) * part
            conn.execute("INSERT INTO Backhaul_Matches(result_id,order_id,extra_distance_km,extra_revenue,extra_cost,profit,vehicle_id,pickup_seq,delivery_seq) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                         (res, o["order_id"], round(extra_km, 2), share[o["order_id"]], round((c["cost"]["TOTAL"] - base_cost["TOTAL"]) * part), round(share[o["order_id"]] - (c["cost"]["TOTAL"] - base_cost["TOTAL"]) * part), veh["vehicle_id"], pk[o["order_id"]]["p"], pk[o["order_id"]]["d"]))
        for cc in ("FUEL", "WEAR", "DRV"):
            conn.execute("INSERT INTO Plan_Costs(owner_type,result_id,category_id,amount) VALUES('Phương án',%s,%s,%s)", (res, ids[cc], c["cost"][cc]))
        results.append(res)
    conn.execute("UPDATE Planning_Runs SET status='Hoàn tất',completed_at=now(),planned_end=%s WHERE run_id=%s", (t0 + dt.timedelta(hours=24), rid))
    audit(conn, user["user_id"], "create", "Planning_Runs", rid, {"base_trip": trip_id, "kết quả": len(results)})
    return rid


def confirm_result(conn, user, result_id):
    # Khóa lần chạy trước từng kết quả để hai yêu cầu duyệt không khóa chéo nhau.
    lock = conn.execute("""SELECT run_id FROM Optimization_Results WHERE result_id=%s""", (result_id,)).fetchone()
    if not lock: raise HTTPException(404, 'Không tìm thấy phương án')
    conn.execute('SELECT run_id FROM Planning_Runs WHERE run_id=%s FOR UPDATE', (lock['run_id'],))
    res = conn.execute("""SELECT o.*,r.base_trip_id,r.run_id AS rid,r.start_location_id,r.end_location_id,r.planned_start
                          FROM Optimization_Results o JOIN Planning_Runs r USING(run_id) WHERE o.result_id=%s FOR UPDATE OF o""", (result_id,)).fetchone()
    if not res: raise HTTPException(404, "Không tìm thấy phương án")
    if res["status"] != "Đề xuất": raise HTTPException(409, f"Phương án đang ở trạng thái '{res['status']}'")
    run = conn.execute("SELECT * FROM Planning_Runs WHERE run_id=%s", (res["rid"],)).fetchone()
    if run["run_type"] == "Chiều đi":                       # gán tự động nhiều xe: mỗi xe một chuyến
        from . import planner
        trips = planner.confirm_outbound(conn, user, res, run)
        conn.execute("UPDATE Optimization_Results SET status='Đã xác nhận',confirmed_by=%s,confirmed_at=now(),version=version+1 WHERE result_id=%s", (user["user_id"], result_id))
        conn.execute("UPDATE Optimization_Results SET status='Bị loại',reject_reason='Đã xác nhận phương án khác cho cùng lần chạy',version=version+1 WHERE run_id=%s AND result_id<>%s AND status='Đề xuất'", (res["rid"], result_id))
        audit(conn, user["user_id"], "approve", "Optimization_Results", result_id, {"chuyến": [t["trip_code"] for t in trips]})
        return trips[0]["trip_id"], ", ".join(t["trip_code"] for t in trips)
    base = conn.execute("SELECT * FROM Trips WHERE trip_id=%s FOR UPDATE", (res["base_trip_id"],)).fetchone()
    if conn.execute("SELECT 1 FROM Trips WHERE outbound_trip_id=%s AND status<>'Đã hủy'", (res['base_trip_id'],)).fetchone():
        raise HTTPException(409, 'Chuyến đi đã có chuyến về')
    if base['status'] not in ('Chờ khởi hành', 'Đang vận chuyển'):
        raise HTTPException(422, f"Chuyến gốc đang '{base['status']}', không thể xác nhận phương án")
    rv = conn.execute("SELECT * FROM Result_Vehicles WHERE result_id=%s", (result_id,)).fetchone()
    if (rv['vehicle_id'], rv['driver_id']) != (base['vehicle_id'], base['driver_id']) or base['planned_end'] > res['planned_start']:
        raise HTTPException(409, 'Chuyến gốc đã thay đổi. Hãy lập lại phương án.')
    veh = conn.execute("SELECT * FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (rv["vehicle_id"],)).fetchone()
    drv = conn.execute("SELECT * FROM Drivers WHERE driver_id=%s FOR UPDATE", (rv["driver_id"],)).fetchone()
    orders = conn.execute("""SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Cargo_Types ct USING(cargo_type_id)
                             JOIN Combo_Orders c ON c.order_id=o.order_id WHERE c.combo_id=%s ORDER BY o.order_id FOR UPDATE OF o""", (res["combo_id"],)).fetchall()
    for o in orders:
        if o["status"] != "Chờ phân công": raise HTTPException(409, f"Đơn {o['order_code']} không còn ở trạng thái Chờ phân công (đang '{o['status']}'). Hãy lập lại phương án.")
    matches = conn.execute('SELECT order_id,pickup_seq,delivery_seq FROM Backhaul_Matches WHERE result_id=%s', (result_id,)).fetchall()
    stops = matched_stops(orders, matches)
    seq = simulate(lambda a, b: distance(conn, a, b), res['start_location_id'], stops,
                   res['planned_start'], hos.params(conn), res['end_location_id'])
    if not seq: raise HTTPException(409, "Phương án không còn khả thi về khung giờ. Hãy lập lại.")
    tid, code = persist_trip(conn, user, veh, drv, "về", res["base_trip_id"], res["start_location_id"], res["end_location_id"], orders, seq,
                             res["planned_start"], ["Đã ghép chiều về", "Chờ lấy hàng"])
    conn.execute("UPDATE Result_Vehicles SET backhaul_trip_id=%s WHERE result_id=%s", (tid, result_id))
    conn.execute("UPDATE Optimization_Results SET status='Đã xác nhận',confirmed_by=%s,confirmed_at=now(),version=version+1 WHERE result_id=%s", (user["user_id"], result_id))
    conn.execute("UPDATE Optimization_Results SET status='Bị loại',reject_reason='Đã xác nhận phương án khác cho cùng chuyến',version=version+1 WHERE run_id=%s AND result_id<>%s AND status='Đề xuất'", (res["rid"], result_id))
    audit(conn, user["user_id"], "approve", "Optimization_Results", result_id, {"trip_về": code})
    return tid, code
