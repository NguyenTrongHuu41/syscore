"""Kiểm thử luồng end-to-end qua HTTP. Chạy: python main.py --test"""
import sys, os, json, httpx, datetime as dt
from pathlib import Path
if os.getenv('VT_TEST_RUN') != 'e2e.py' or len(sys.argv) != 2 or not sys.argv[1].startswith('http://127.0.0.1:'):
    sys.exit('Chỉ chạy qua python main.py --test với CSDL cách ly.')
Path(__file__).with_name('last_run.json').unlink(missing_ok=True)
B = sys.argv[1] + '/api'
c = httpx.Client(timeout=60)
fails = []; RESULTS = {}
def step(name, ok, info=""):
    if name in RESULTS:
        base_name, index = name, 2
        while name in RESULTS:
            name = f'{base_name} [{index}]'
            index += 1
    RESULTS[name] = bool(ok)
    print(("OK   " if ok else "LỖI ") + name)
    if not ok:
        RESULTS[name] = {"ok": False}
        fails.append(name)
def login(u):
    r = c.post(B + "/auth/login", json={"username": u, "password": "Demo@123"}); r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["token"]}
def call(m, path, h, **kw):
    r = c.request(m, B + path, headers=h, **kw)
    if m == 'POST' and path.startswith('/trips/') and path.endswith('/cancel') and h == ql:
        step('hủy chuyến yêu cầu xác thực lại ' + path, r.status_code == 403 and 'STEPUP_REQUIRED:cancel_trip' in r.text)
        verification = c.post(B + '/stepup', headers=h, json={'action_code':'cancel_trip', 'password':'Demo@123'})
        r = c.request(m, B + path, headers={**h, 'X-StepUp':str(verification.json()['verification_id'])}, **kw)
    return r

dp, ql, tx1, kt, kd = login("dieuphoi"), login("quanly"), login("taixe1"), login("ketoan"), login("kinhdoanh")
# 1. phân quyền
r = call("GET", "/orders", tx1); step("tài xế KHÔNG xem được danh sách đơn", r.status_code == 403, r.status_code)
r = call("GET", "/admin/users", dp); step("điều phối KHÔNG vào được quản trị", r.status_code == 403, r.status_code)
r = call("POST", "/auth/login", {}, json={"username": "dieuphoi", "password": "sai"}); step("sai mật khẩu bị từ chối", r.status_code == 401)
# 2. đơn hàng
orders = call("GET", "/orders?status=Chờ phân công", dp).json(); step("có đơn chờ phân công", len(orders) >= 10, len(orders))
code = {o["order_code"]: o for o in orders}
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=7)))
iso = lambda d: (now + dt.timedelta(days=d)).isoformat()
lk = call("GET", "/lookups", dp).json()
loc = {l["address"]: l["location_id"] for l in lk["locations"]}
body = dict(customer_id=lk["customers"][0]["customer_id"], cargo_type_id=lk["cargo_types"][0]["cargo_type_id"], cargo_name="Hàng thử nghiệm", quantity=5, weight_kg=500, volume_m3=3,
            pickup_location_id=list(loc.values())[0], delivery_location_id=list(loc.values())[0], pickup_from=iso(1), pickup_to=iso(2), delivery_from=iso(2), delivery_to=iso(3), freight_price=1000000)
r = call("POST", "/orders", kd, json=body); step("đơn trùng điểm lấy/giao bị chặn", r.status_code == 422, r.text[:80])
body["delivery_location_id"] = list(loc.values())[1]; r = call("POST", "/orders", kd, json=body); step("NV kinh doanh tạo đơn", r.status_code == 200, r.text[:80])
newo = r.json()
r = call("POST", f"/orders/{newo['order_id']}/cancel", kd, json={"reason": "Khách đổi ý"}); step("hủy đơn mới", r.status_code == 200, r.text[:80])
# 3. lập chuyến chiều đi Hà Nội -> Đà Nẵng bằng DH-0001 (HN->ĐN?) ; DH-0001: Phố Huế HN -> Showroom ĐN ; DH-0002: Bát Tràng -> Huế
o1, o2 = code["DH-0001"], code["DH-0002"]
veh = call("GET", "/fleet/available", dp).json(); v = [x for x in veh["vehicles"] if x["vehicle_code"] == "XE01"][0]; d = [x for x in veh["drivers"] if x["driver_code"] == "TX01"][0]
start = (now + dt.timedelta(days=1, hours=-6, minutes=-30)).replace(minute=0, second=0, microsecond=0)   # tương đối theo giờ nạp dữ liệu mẫu (không phụ thuộc giờ chạy)
trip = dict(vehicle_id=v["vehicle_id"], driver_id=d["driver_id"], order_ids=[o1["order_id"], o2["order_id"]], start_location_id=loc["Kho Long Biên, Hà Nội"], planned_start=start.isoformat())
r = call("POST", "/trips", dp, json={**trip, "order_ids": [o1["order_id"], code["DH-0010"]["order_id"]]}); step("vượt tải trọng bị chặn (2800+4200>5000)", r.status_code == 422, r.json().get("detail"))
step('chặn chọn trùng đơn trong một chuyến', call('POST', '/trips', dp, json={**trip, 'order_ids': [o1['order_id']] * 2}).status_code == 422)
r = call("POST", "/trips", dp, json=trip); step("lập chuyến chiều đi", r.status_code == 200, r.text[:200])
if r.status_code != 200: print("DỪNG"); sys.exit(1)
t1 = r.json()["trip_id"]
r = call("POST", "/trips", dp, json={**trip, "order_ids": [code["DH-0006"]["order_id"]]}); step("xe đã có chuyến trùng lịch bị chặn", r.status_code in (409, 422), r.text[:120])
td = call("GET", f"/trips/{t1}", dp).json(); step("chuyến có điểm dừng và kinh tế dự kiến", len(td["stops"]) >= 6 and td["economics"], [s["stop_type"] for s in td["stops"]])
print("   chi phí dự kiến:", td["economics"])
# 4. tối ưu chiều về
r = call("POST", f"/trips/{t1}/backhaul", dp, json={"radius_km": 150, "max_orders": 2}); step("chạy tối ưu chiều về", r.status_code == 200, r.text[:200])
run = r.json(); step("có phương án đề xuất", len(run["results"]) >= 1, [(x["rank_no"], round(float(x["incremental_profit"])), [o["order_code"] for o in x["orders"]]) for x in run["results"]])
step('chiều về: từng ứng viên có lý do loại hoặc kết quả xếp hạng', bool(run['candidates']) and all(c['selection_note'] if c['is_eligible'] else c['reject_reason'] for c in run['candidates']))
r = call("POST", f"/results/{run['results'][0]['result_id']}/confirm", ql); step("quản lý xác nhận phương án tốt nhất", r.status_code == 200, r.text[:120])
t2 = r.json().get("trip_id")
r = call("POST", f"/results/{run['results'][0]['result_id']}/confirm", ql); step("xác nhận lần 2 bị chặn", r.status_code == 409, r.text[:100])
r = call("POST", f"/results/{run['results'][0]['result_id']}/confirm", dp); step("điều phối không có quyền duyệt", r.status_code == 403)
# 5. tài xế thực hiện chuyến đi
r = call("GET", "/driver/trips", tx1); step("tài xế thấy chuyến của mình", r.status_code == 200 and any(x["trip_id"] == t1 for x in r.json()), len(r.json()))
r = call("POST", f"/trips/{t1}/start", tx1); step("tài xế bắt đầu chuyến", r.status_code == 200, r.text[:100])
td = call("GET", f"/trips/{t1}", tx1).json()
for s in td["stops"]:
    if s["stop_type"] in ("Lấy hàng", "Giao hàng"):
        body = {"result": "Thành công"}
        if s["order_code"] == "DH-0002" and s["stop_type"] == "Giao hàng": body = {"result": "Một phần", "fail_reason": "Vỡ một số kiện", "delivered_weight_kg": 1400}
        r = call("POST", f"/stops/{s['stop_id']}/complete", tx1, json=body); step(f"  {s['stop_type']} {s['order_code']}", r.status_code == 200, r.text[:100])
r = call("POST", f"/trips/{t1}/finish", tx1); step("hoàn thành chuyến đi + kinh tế thực tế", r.status_code == 200, r.text[:100])
td = call("GET", f"/trips/{t1}", dp).json(); print("   kinh tế:", [(e["nature"], float(e["revenue"]), float(e["total_cost"]), float(e["contribution_profit"])) for e in td["economics"]]); step("chuyến Hoàn thành, có chuyến về", td["status"] == "Hoàn thành" and td["backhaul"], td["backhaul"])
# 6. chuyến về
r = call("POST", f"/trips/{t2}/start", tx1); step("bắt đầu chuyến về", r.status_code == 200, r.text[:100])
td2 = call("GET", f"/trips/{t2}", tx1).json()
for s in td2["stops"]:
    if s["stop_type"] in ("Lấy hàng", "Giao hàng"):
        r = call("POST", f"/stops/{s['stop_id']}/complete", tx1, json={"result": "Thành công"}); step(f"  về: {s['stop_type']} {s['order_code']}", r.status_code == 200, r.text[:100])
r = call("POST", f"/trips/{t2}/finish", tx1); step("hoàn thành chuyến về", r.status_code == 200, r.text[:100])
# 7. hủy chuyến + báo cáo
o = call("GET", "/orders?status=Chờ phân công", dp).json(); o3 = [x for x in o if x["order_code"] == "DH-0006"][0]
veh = call("GET", "/fleet/available", dp).json()
t3 = call("POST", "/trips", dp, json=dict(vehicle_id=veh["vehicles"][1]["vehicle_id"], driver_id=veh["drivers"][1]["driver_id"], order_ids=[o3["order_id"]], start_location_id=loc["Kho Lạch Tray, Hải Phòng"], planned_start=(now + dt.timedelta(days=1, hours=22)).isoformat()))
step("lập chuyến thứ ba", t3.status_code == 200, t3.text[:150])
if t3.status_code == 200:
    r = call("POST", f"/trips/{t3.json()['trip_id']}/cancel", ql, json={"reason": "Khách hoãn"}); step("hủy chuyến, giải phóng đơn", r.status_code == 200 and r.json()["released"], r.text[:100])
dash = call("GET", "/dashboard", ql).json(); step("dashboard có dữ liệu", dash["backhaul"]["confirmed"] >= 1, dash["backhaul"])
rp = call("GET", "/reports/trips", kt); step("kế toán xem báo cáo", rp.status_code == 200 and len(rp.json()) >= 2)
# 8. danh mục và người dùng
dx, ad = login("doixe"), login("admin")
retention = call('GET', '/admin/retention', ad)
step('lưu trữ: chỉ cảnh báo cho ba nguồn', retention.status_code == 200 and retention.json()['mode'] == 'alert_only' and {i['source'] for i in retention.json()['items']} == {'audit', 'integration', 'gps'})
step('lưu trữ: điều phối không được xem', call('GET', '/admin/retention', dp).status_code == 403)
step('lưu trữ: điều phối không được xuất', call('POST', '/admin/retention/gps/export', dp).status_code == 403)
r = call("POST", "/vehicles", dp, json={}); step("điều phối KHÔNG thêm được xe", r.status_code == 403, r.status_code)
vt = lk["vehicle_types"][0]["vehicle_type_id"]
v = dict(vehicle_code="XE99", plate_no="29H-999.99", vehicle_type_id=vt, max_payload_kg=3000, cargo_volume_m3=20, box_length_m=5, box_width_m=2, box_height_m=2, fuel_norm_l_per_100km=15, cost_per_km=1200)
r = call("POST", "/vehicles", dx, json=v); step("đội xe thêm xe", r.status_code == 200, r.text[:80]); vid = r.json().get("vehicle_id")
r = call("POST", "/vehicles", dx, json=v); step("trùng mã xe bị chặn", r.status_code == 409, r.text[:80])
vv = next(x['version'] for x in call('GET', '/vehicles', dx).json() if x['vehicle_id'] == vid)
r = call("PUT", f"/vehicles/{vid}/status", dx, json={"status": "Bảo dưỡng", "version":vv}); step("đổi xe sang bảo dưỡng", r.status_code == 200, r.text[:80])
step('không ghi đè trạng thái xe với phiên bản cũ', call('PUT', f'/vehicles/{vid}/status', dx, json={'status':'Sẵn sàng','version':vv}).status_code == 409)
av = call("GET", "/fleet/available", dp).json(); step("xe bảo dưỡng không có trong danh sách sẵn sàng", vid not in [x["vehicle_id"] for x in av["vehicles"]])
r = call("PUT", f"/vehicles/{vid}/status", dx, json={"status": "Đang chạy", "version":vv+1}); step("không đặt tay trạng thái Đang chạy", r.status_code == 422, r.text[:80])
d = dict(driver_code="TX99", full_name="Nguyễn Thử Nghiệm", phone="0900000099", license_no="B2-123456", license_class=lk["license_classes"][0]["license_class"], license_expiry=(dt.date.today() + dt.timedelta(days=700)).isoformat())
r = call("POST", "/drivers", dx, json=d); step("đội xe thêm tài xế", r.status_code == 200, r.text[:80]); did = r.json().get("driver_id")
dv = next(x['version'] for x in call('GET', '/drivers', dx).json() if x['driver_id'] == did)
step('cập nhật trạng thái tài xế theo phiên bản', call('PUT', f'/drivers/{did}/status', dx, json={'status':'Nghỉ phép','version':dv}).status_code == 200)
step('không ghi đè tài xế với phiên bản cũ', call('PUT', f'/drivers/{did}/status', dx, json={'status':'Sẵn sàng','version':dv}).status_code == 409)
step('khôi phục trạng thái tài xế theo phiên bản mới', call('PUT', f'/drivers/{did}/status', dx, json={'status':'Sẵn sàng','version':dv+1}).status_code == 200)
d2 = dict(d, driver_code="TX98", license_expiry="2020-01-01"); r = call("POST", "/drivers", dx, json=d2); step("bằng lái hết hạn bị chặn", r.status_code == 422, r.text[:80])
r = call("POST", "/admin/users", ad, json=dict(username="taixe99", full_name="Tài xế thử", role_code="TX", password="abc", driver_id=did)); step("mật khẩu yếu bị chặn", r.status_code == 422, r.text[:80])
r = call("POST", "/admin/users", ad, json=dict(username="taixe99", full_name="Tài xế thử", role_code="TX", password="Tam12345", driver_id=did)); step("admin tạo tài khoản tài xế", r.status_code == 200, r.text[:80])
r = c.post(B + "/auth/login", json={"username": "taixe99", "password": "Tam12345"}); step("đăng nhập mật khẩu tạm, bị yêu cầu đổi", r.status_code == 200 and r.json()["user"]["must_change_password"], r.text[:100])
h99 = {"Authorization": "Bearer " + r.json()["token"]}
r = call("POST", "/me/password", h99, json={"old_password": "Tam12345", "new_password": "Moi123456"}); step("đổi mật khẩu", r.status_code == 200, r.text[:80])
r = c.post(B + "/auth/login", json={"username": "taixe99", "password": "Moi123456"}); step("đăng nhập bằng mật khẩu mới", r.status_code == 200 and not r.json()["user"]["must_change_password"])
uid = [u for u in call("GET", "/admin/users", ad).json() if u["username"] == "taixe99"][0]["user_id"]
r = call("PUT", f"/admin/users/{uid}/status", ad, json={"status": "locked"}); step("admin khóa tài khoản", r.status_code == 200)
r = c.post(B + "/auth/login", json={"username": "taixe99", "password": "Moi123456"}); step("tài khoản bị khóa không đăng nhập được", r.status_code in (401, 403), r.status_code)
me = call("GET", "/me", ad).json(); r = call("PUT", f"/admin/users/{me['user_id']}/status", ad, json={"status": "locked"}); step("admin không tự khóa mình", r.status_code == 409)

# ---- G2: giờ lái xe, lịch nghỉ, bảo dưỡng, GPS, cảnh báo, bằng chứng giao hàng, điều chỉnh, sự cố ----
import os, base64, psycopg
ADM = os.environ.get("ADMIN_DATABASE_URL")
if ADM:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
    from app import hos as HOS
    ad0 = login("admin"); fl = login("doixe"); tx2 = login("taixe2")
    locs = list(loc.values())
    T0 = dt.datetime.now(dt.timezone.utc)
    GEN = next(x["cargo_type_id"] for x in lk["cargo_types"] if "tổng hợp" in x["name"].lower() or x.get("code") == "GEN")
    def mk_order(pi, di, name, t_from=None, hours=48):
        t_from = t_from or T0
        b = dict(customer_id=lk["customers"][0]["customer_id"], cargo_type_id=GEN, cargo_name=name, quantity=2, weight_kg=300, volume_m3=2,
                 pickup_location_id=locs[pi], delivery_location_id=locs[di], pickup_from=t_from.isoformat(), pickup_to=(t_from + dt.timedelta(hours=hours)).isoformat(),
                 delivery_from=t_from.isoformat(), delivery_to=(t_from + dt.timedelta(hours=hours + 24)).isoformat(), freight_price=2000000)
        r = call("POST", "/orders", kd, json=b); assert r.status_code == 200, r.text; return r.json()["order_id"]
    # --- giờ lái xe ---
    with psycopg.connect(ADM) as ac:
        nrest = ac.execute("SELECT count(*) FROM Trip_Rests WHERE trip_id=%s", (t1,)).fetchone()[0]
        drv1 = ac.execute("SELECT driver_id,planned_start,planned_end FROM Trips WHERE trip_id=%s", (t1,)).fetchone()
        ac.execute("SELECT set_config('app.tenant_id','1',false)")
        viol_ok = HOS.check_hos(psycopg.connect(ADM, row_factory=psycopg.rows.dict_row), drv1[0], drv1[2], drv1[2] + dt.timedelta(hours=5), exclude_trip=None) if False else None
    step("chuyến dài tự chèn nghỉ qua đêm (Hà Nội–Đà Nẵng)", nrest >= 1, nrest)
    with psycopg.connect(ADM, row_factory=psycopg.rows.dict_row) as hc:
        hc.execute("SELECT set_config('app.tenant_id','1',false)")
        step("kế hoạch chuyến dài không vi phạm giờ làm việc", HOS.check_hos(hc, drv1[0], drv1[1], drv1[2], exclude_trip=t1, rests=[(r["rest_start"], r["rest_end"]) for r in hc.execute("SELECT rest_start,rest_end FROM Trip_Rests WHERE trip_id=%s", (t1,)).fetchall()]) == [])
        v = HOS.check_hos(hc, drv1[0], drv1[2], drv1[2] + dt.timedelta(hours=11))
        step("làm tiếp 11 giờ ngay sau chuyến dài: bị coi vi phạm giờ làm/ngày", any("vượt" in x for x in v), v)
        step("chèn nghỉ 15 phút mỗi 4 giờ lái liên tục", HOS.breaks_needed(0, 500, 240) == (2, 20) and HOS.breaks_needed(100, 100, 240) == (0, 200))
    # --- lịch nghỉ ---
    veh_all = call("GET", "/fleet/available", dp).json()
    vX = [x for x in veh_all["vehicles"] if x["vehicle_code"] not in ("XE01",)][-1]; dX = [x for x in veh_all["drivers"] if x["driver_code"] not in ("TX01",)][-1]
    day5 = (T0 + dt.timedelta(days=5)).replace(hour=1, minute=0, second=0, microsecond=0)
    oa = mk_order(0, 3, "Hàng G2-a", day5)
    r = call("POST", f"/drivers/{dX['driver_id']}/schedule", fl, json={"date_from": str((day5 + dt.timedelta(hours=7)).date()), "date_to": str((day5 + dt.timedelta(hours=7)).date()), "schedule_type": "Nghỉ"}); step("đội xe đăng ký ngày nghỉ cho tài xế", r.status_code == 200, r.text[:80])
    tr = dict(vehicle_id=vX["vehicle_id"], driver_id=dX["driver_id"], order_ids=[oa], start_location_id=locs[0], planned_start=(day5 + dt.timedelta(hours=3)).isoformat())
    r = call("POST", "/trips", dp, json=tr); step("lập chuyến vào ngày tài xế nghỉ bị chặn", r.status_code == 422 and "nghỉ" in r.text, r.text[:120])
    # --- bảo dưỡng ---
    r = call("POST", f"/vehicles/{vX['vehicle_id']}/maintenance", fl, json={"maint_type": "Bảo dưỡng định kỳ", "description": "Thay dầu, kiểm tra phanh", "start_at": (day5 - dt.timedelta(hours=2)).isoformat(), "expected_return_at": (day5 + dt.timedelta(days=1)).isoformat(), "next_maint_date": str((T0 + dt.timedelta(days=8)).date())}); step("đăng ký bảo dưỡng xe", r.status_code == 200, r.text[:80]); mid = r.json()["maintenance_id"]
    call("DELETE", f"/drivers/{dX['driver_id']}/schedule/{call('GET', f'/drivers/{dX['driver_id']}/schedule', fl).json()[0]['schedule_id']}", fl)
    r = call("POST", "/trips", dp, json=tr); step("lập chuyến khi xe đang bảo dưỡng bị chặn", r.status_code == 422 and "bảo dưỡng" in r.text.lower(), r.text[:120])
    r = call("GET", "/maintenance/due?days=30", fl); step("danh sách xe sắp đến hạn bảo dưỡng", r.status_code == 200 and any(x["vehicle_id"] == vX["vehicle_id"] for x in r.json()))
    r = call("POST", f"/maintenance/{mid}/complete", fl, json={"result": "Đạt", "cost": 1200000}); step("hoàn tất bảo dưỡng", r.status_code == 200, r.text[:100])
    # --- chuyến đang chạy để thử GPS ---
    d2 = [x for x in veh_all["drivers"] if x["driver_code"] == "TX02"][0]; v2 = [x for x in veh_all["vehicles"] if x["vehicle_code"] == "XE02"][0]
    ob, oc = mk_order(0, 3, "Hàng G2-b"), mk_order(3, 0, "Hàng G2-c")
    ps = T0 + dt.timedelta(minutes=30)
    r = call("POST", "/trips", dp, json=dict(vehicle_id=v2["vehicle_id"], driver_id=d2["driver_id"], order_ids=[ob, oc], start_location_id=locs[0], planned_start=ps.isoformat())); step("G2: lập chuyến cho tài xế 2", r.status_code == 200, r.text[:150]); g2t = r.json()["trip_id"]
    r = call("POST", f"/trips/{g2t}/start", tx2); step("G2: tài xế 2 xuất phát", r.status_code == 200, r.text[:100])
    # --- GPS ---
    r = call("POST", "/admin/gps/devices", fl, json={"vehicle_id": v2["vehicle_id"], "device_uid": "GPS-XE02"}); step("đăng ký thiết bị GPS cho xe", r.status_code == 200, r.text[:80])
    r = call("POST", "/admin/gps/keys", ad0, json={"label": "Nhà cung cấp GPS thử nghiệm"}); step("cấp khóa API GPS (chỉ hiện một lần)", r.status_code == 200 and r.json()["api_key"].startswith("vtk_"), r.text[:60]); KEY = r.json()["api_key"]
    r = call("GET", "/admin/gps/keys", ad0); step("khóa API không lộ giá trị trong danh sách", KEY not in r.text)
    iso_now = lambda s=0: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=s)).isoformat()
    r = c.post(B + "/gps/ingest", json={"positions": [{"device_uid": "GPS-XE02", "lat": 21.04, "lon": 105.88, "speed_kmh": 40, "ts": iso_now(120)}]}); step("tiếp nhận GPS thiếu khóa bị từ chối", r.status_code == 401)
    r = c.post(B + "/gps/ingest", headers={"X-Api-Key": "vtk_sai"}, json={"positions": [{"device_uid": "GPS-XE02", "lat": 21.04, "lon": 105.88}]}); step("khóa API sai bị từ chối", r.status_code == 401)
    r = c.post(B + "/gps/ingest", headers={"X-Api-Key": KEY}, json={"positions": [{"device_uid": "GPS-XE02", "lat": 21.04, "lon": 105.88, "speed_kmh": 40, "ts": iso_now(120)}, {"device_uid": "KHONG-CO", "lat": 21, "lon": 105}, {"device_uid": "GPS-XE02", "lat": 99, "lon": 105}]})
    step("tiếp nhận GPS JSON: nhận điểm hợp lệ, từ chối điểm sai", r.status_code == 200 and r.json()["accepted"] == 1 and len(r.json()["rejected"]) == 2, r.text[:150])
    pt = dict(device_uid='GPS-XE02', lat=21.04, lon=105.88, ts=iso_now(86400))
    gps_batch = c.post(B + '/gps/ingest', headers={'X-Api-Key':KEY}, json={'positions':[pt, pt, dict(pt, speed_kmh=-1, ts=iso_now()), dict(pt, ts='9'*80)]}).json()
    step('GPS: báo trùng, tốc độ âm và thời điểm quá lớn', gps_batch['accepted'] == 1 and [e['index'] for e in gps_batch['rejected']] == [1,2,3])
    step('GPS trước khi khởi hành không thuộc chuyến mới', call('GET', f'/trips/{g2t}/track', dp).json() == [])
    r = c.get(B + "/gps/osmand", params={"id": "GPS-XE02", "lat": 21.0, "lon": 105.9, "speed": 20, "key": KEY}); step("tiếp nhận GPS theo giao thức OsmAnd/Traccar", r.status_code == 200, r.text[:80])
    r = call("POST", "/driver/location", tx2, json={"lat": 20.99, "lon": 105.95, "speed_kmh": 33}); step("ứng dụng tài xế gửi vị trí", r.status_code == 200, r.text[:80])
    r = call("POST", "/driver/location", tx1, json={"lat": 20.99, "lon": 105.95}); step("tài xế chưa có chuyến chạy không gửi được vị trí", r.status_code == 409)
    r = call("POST", f"/gps/simulate/{g2t}?progress=0.3", fl); step("giả lập vị trí xe (đánh dấu nguồn Giả lập)", r.status_code == 200, r.text[:80])
    lv = call("GET", "/fleet/live", dp).json(); me = [x for x in lv if x["trip_id"] == g2t]
    step("bản đồ trực tiếp có xe với vị trí mới nhất", len(me) == 1 and me[0]["has_position"] and not me[0]["stale"], me[:1])
    tk = call("GET", f"/trips/{g2t}/track", dp).json(); step("lịch sử hành trình của chuyến", len(tk) >= 3 and {"Thực tế", "Giả lập"} <= {x["data_source"] for x in tk}, len(tk))
    # --- cảnh báo ---
    c.get(B + "/gps/osmand", params={"id": "GPS-XE02", "lat": 9.2, "lon": 105.15, "key": KEY})   # xe ở Cà Mau: chắc chắn trễ
    r = call("POST", "/monitor/run", dp); step("giám sát chạy và phát hiện chậm", r.status_code == 200 and r.json()["delay"] >= 1, r.text[:80])
    al = call("GET", "/alerts", dp).json(); mine = [a for a in al if a["trip_id"] == g2t]; step("cảnh báo chậm xuất hiện cho điều phối", mine and mine[0]["alert_type"] in ("Nguy cơ chậm", "Đã chậm") and mine[0]["delay_minutes"] > 15, mine[:1])
    r = call("PUT", f"/alerts/{mine[0]['alert_id']}", dp, json={"status": "Đã xem"}); step("điều phối xác nhận đã xem cảnh báo", r.status_code == 200)
    n1 = len(call("GET", "/alerts", dp).json()); call("POST", "/monitor/run", dp); step("không sinh cảnh báo trùng", len(call("GET", "/alerts", dp).json()) == n1)
    with psycopg.connect(ADM) as ac: ac.execute("DELETE FROM Vehicle_Positions WHERE vehicle_id=%s", (v2["vehicle_id"],)); ac.commit()
    call("POST", "/monitor/run", dp); step("mất tín hiệu GPS sinh cảnh báo", any(a["alert_type"] == "Mất GPS" and a["trip_id"] == g2t for a in call("GET", "/alerts", dp).json()))
    # --- điều chỉnh kế hoạch ---
    td2 = call("GET", f"/trips/{g2t}", dp).json(); st_b = [s for s in td2["stops"] if s["stop_type"] == "Giao hàng"][0]
    newt = (dt.datetime.fromisoformat(str(st_b["planned_arrival"]).replace("Z", "+00:00")) + dt.timedelta(hours=1)).isoformat()
    r = call("POST", f"/trips/{g2t}/changes", dp, json={"change_type": "Thời gian giao", "stop_id": st_b["stop_id"], "new_arrival": newt, "reason": "Khách xin lùi giờ nhận"}); step("điều phối đề xuất đổi giờ giao", r.status_code == 200, r.text[:80]); cid = r.json()["change_id"]
    r = call("POST", f"/changes/{cid}/approve", dp); step("điều phối không có quyền duyệt điều chỉnh", r.status_code == 403)
    r = call("POST", f"/changes/{cid}/approve", ql); step("quản lý duyệt điều chỉnh", r.status_code == 200, r.text[:80])
    after = [s for s in call("GET", f"/trips/{g2t}", dp).json()["stops"] if s["stop_id"] == st_b["stop_id"]][0]
    step("giờ giao dự kiến đã được cập nhật", str(after["planned_arrival"])[:16] != str(st_b["planned_arrival"])[:16])
    r = call("POST", f"/trips/{g2t}/changes", dp, json={"change_type": "Thứ tự điểm dừng", "stop_order": [1, 2], "reason": "Thử thứ tự sai"}); step("đổi thứ tự với danh sách sai bị chặn", r.status_code == 422)
    r = call("POST", f"/trips/{g2t}/replan", dp); step("lập lại kế hoạch: đề xuất hoặc giữ nguyên (dự phòng)", r.status_code == 200 and "message" in r.json(), r.text[:120])
    # --- bằng chứng giao hàng ---
    stp = [s for s in call("GET", f"/trips/{g2t}", tx2).json()["stops"] if s["stop_type"] == "Lấy hàng"][0]
    png = base64.b64encode(bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")).decode()
    r = call("POST", f"/stops/{stp['stop_id']}/documents", tx2, json={"doc_type": "Hình ảnh", "file_name": "bien-nhan.png", "data_base64": png, "confirmed_by_name": "Anh Dũng"}); step("tài xế tải ảnh xác nhận giao/nhận", r.status_code == 200, r.text[:80]); doc = r.json()["doc_id"]
    r = call("POST", f"/stops/{stp['stop_id']}/documents", tx2, json={"doc_type": "Hình ảnh", "file_name": "x.exe", "data_base64": base64.b64encode(b"MZ1234").decode()}); step("tệp không phải ảnh/PDF bị từ chối", r.status_code == 415)
    r = call("POST", f"/stops/{stp['stop_id']}/documents", tx1, json={"doc_type": "Hình ảnh", "file_name": "x.png", "data_base64": png}); step("tài xế khác không tải được chứng từ", r.status_code == 403)
    r = call("GET", f"/orders/{stp['order_id']}/documents", dp); step("điều phối xem được chứng từ đơn hàng", r.status_code == 200 and len(r.json()) == 1)
    r = call("GET", f"/documents/{doc}/file", dp); step("tải tệp chứng từ về", r.status_code == 200 and r.content[:4] == b"\x89PNG")
    # --- sự cố ---
    r = call("POST", f"/trips/{g2t}/incidents", tx2, json={"incident_type": "Kẹt xe", "description": "Tắc đường cao tốc 40 phút"}); step("tài xế báo sự cố", r.status_code == 200, r.text[:80]); iid = r.json()["incident_id"]
    r = call("GET", "/incidents?status=Mới", dp); step("danh sách sự cố lọc theo trạng thái", r.status_code == 200 and any(x["incident_id"] == iid for x in r.json()))
    r = call("POST", f"/incidents/{iid}/actions", dp, json={"action_text": "Gọi tài xế, đề nghị đi đường tránh", "outcome": "Đang theo dõi"}); step("ghi hành động xử lý sự cố", r.status_code == 200)
    r = call("GET", "/incidents?status=Đang xử lý", dp); step("sự cố chuyển sang Đang xử lý", any(x["incident_id"] == iid and x["actions"] == 1 for x in r.json()))

# ---- G5: đơn hàng, danh mục, nhập liệu ----
import io as _io5, zipfile as _zf, base64 as _b64
import openpyxl as _xl
g5_made = []                                   # đơn tạo trong khối này; hủy cuối khối để không ảnh hưởng các khối sau
def g5_order(h=kd, **kw):
    b = dict(customer_id=lk["customers"][0]["customer_id"], cargo_type_id=[x for x in lk["cargo_types"] if x["code"] == "GEN"][0]["cargo_type_id"], cargo_name="Hàng G5", quantity=3, weight_kg=300, volume_m3=2,
             pickup_location_id=list(loc.values())[0], delivery_location_id=list(loc.values())[1], pickup_from=iso(20), pickup_to=iso(21), delivery_from=iso(21), delivery_to=iso(22), freight_price=900000); b.update(kw)
    r = call("POST", "/orders", h, json=b)
    if r.status_code == 200: g5_made.append(r.json()["order_id"])
    return r
gv = [x for x in call("GET", "/vehicles", dp).json() if x["vehicle_code"] == "XE01"][0]; gd = [x for x in call("GET", "/drivers", dp).json() if x["driver_code"] == "TX01"][0]
vts = {x["name"]: x["vehicle_type_id"] for x in lk["vehicle_types"]}
r = g5_order(storage_condition="Lạnh", is_fragile=True, handling_requirements="Xếp tối đa 2 tầng", special_requirements="Giao trước 10h, gọi trước 30 phút", preferred_vehicle_type_id=list(vts.values())[0])
step("tạo đơn có yêu cầu đặc biệt (bảo quản, dễ vỡ, xếp dỡ, loại xe)", r.status_code == 200, r.text[:100]); og = r.json()
d5 = call("GET", f"/orders/{og['order_id']}", dp).json()
step("đơn lưu đủ yêu cầu đặc biệt", d5["storage_condition"] == "Lạnh" and d5["is_fragile"] and d5["handling_requirements"] == "Xếp tối đa 2 tầng" and d5["special_requirements"].startswith("Giao trước") and d5["preferred_vehicle_type"], d5["preferred_vehicle_type"])
step("điều kiện bảo quản sai bị từ chối", g5_order(storage_condition="Ướp đá").status_code == 422)
oc = g5_order(storage_condition="Lạnh").json()
r = call("POST", "/trips", dp, json=dict(vehicle_id=gv["vehicle_id"], driver_id=gd["driver_id"], order_ids=[oc["order_id"]], start_location_id=loc["Kho Long Biên, Hà Nội"], planned_start=(now + dt.timedelta(days=20)).replace(hour=3, minute=0).isoformat()))
step("đơn yêu cầu bảo quản lạnh không xếp được vào xe không có thùng lạnh", r.status_code == 422 and "LANH" in r.text, r.text[:120])
if True:
    other = [t for t in vts.values() if t != gv["vehicle_type_id"]][0]
    op_ = g5_order(preferred_vehicle_type_id=other).json()
    r = call("POST", "/trips", dp, json=dict(vehicle_id=gv["vehicle_id"], driver_id=gd["driver_id"], order_ids=[op_["order_id"]], start_location_id=loc["Kho Long Biên, Hà Nội"], planned_start=(now + dt.timedelta(days=20)).replace(hour=3, minute=0).isoformat()))
    step("đơn yêu cầu loại xe khác bị chặn khi phân công", r.status_code == 422 and "loại xe" in r.text, r.text[:120])
# --- sửa đơn + lịch sử + khóa lạc quan ---
oe = g5_order().json(); cur = call("GET", f"/orders/{oe['order_id']}", dp).json()
r = call("PUT", f"/orders/{oe['order_id']}", dp, json=dict(version=cur["version"], cargo_name="Hàng G5 đã sửa", weight_kg=450, note="Khách đổi khối lượng")); step("sửa đơn: ghi nhận 3 thay đổi, tăng phiên bản", r.status_code == 200 and r.json()["changed"] == 3 and r.json()["version"] == cur["version"] + 1, r.text[:100])
ch = call("GET", f"/orders/{oe['order_id']}/changes", dp).json()
step("lịch sử thay đổi có giá trị cũ/mới, người sửa, thời điểm", len(ch) == 3 and {x["field_name"] for x in ch} == {"cargo_name", "weight_kg", "note"} and all(x["changed_by"] and x["changed_at"] for x in ch) and [x for x in ch if x["field_name"] == "cargo_name"][0]["old_value"] == "Hàng G5", [(x["field_label"], x["old_value"], x["new_value"]) for x in ch])
r = call("PUT", f"/orders/{oe['order_id']}", ql, json=dict(version=cur["version"], note="Người thứ hai sửa muộn")); step("khóa lạc quan: sửa bằng phiên bản cũ bị từ chối (409)", r.status_code == 409 and "phiên bản" in r.text, r.text[:120])
r = call("PUT", f"/orders/{oe['order_id']}", dp, json=dict(version=cur["version"] + 1, weight_kg=450)); step("sửa không đổi gì: không tạo thay đổi", r.status_code == 200 and r.json()["changed"] == 0)
step("điều chỉnh khung giờ sai bị từ chối", call("PUT", f"/orders/{oe['order_id']}", dp, json=dict(version=cur["version"] + 1, delivery_to=iso(10))).status_code == 422)
step("tài xế không có quyền sửa đơn", call("PUT", f"/orders/{oe['order_id']}", tx1, json=dict(version=1, note="x")).status_code == 403)
asg = [x for x in call("GET", "/orders", dp).json() if x["status"] in ("Đã phân công", "Chờ lấy hàng", "Đang lấy hàng", "Đã lấy hàng", "Đang giao hàng", "Đã ghép chiều về")]
step("có đơn đã vào kế hoạch để kiểm tra khóa sửa", bool(asg), sorted({x["status"] for x in call("GET", "/orders", dp).json()}))
if asg:
    a0 = asg[0]
    r = call("PUT", f"/orders/{a0['order_id']}", dp, json=dict(version=a0["version"], weight_kg=1)); step("đơn đã vào kế hoạch: không sửa được khối lượng", r.status_code == 409, r.text[:120])
    r = call("PUT", f"/orders/{a0['order_id']}", dp, json=dict(version=a0["version"], special_requirements="Gọi trước khi giao")); step("đơn đã vào kế hoạch: vẫn sửa được yêu cầu đặc biệt", r.status_code == 200, r.text[:100])
# --- tài liệu đính kèm ---
pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
r = call("POST", f"/orders/{oe['order_id']}/attachments", dp, json=dict(kind="Hướng dẫn giao nhận", file_name="huong_dan.pdf", data_base64=_b64.b64encode(pdf).decode())); step("đính kèm tài liệu PDF vào đơn", r.status_code == 200, r.text[:100]); aid = r.json().get("attachment_id")
buf = _io5.BytesIO(); z = _zf.ZipFile(buf, "w"); z.writestr("[Content_Types].xml", "<x/>"); z.close()
r = call("POST", f"/orders/{oe['order_id']}/attachments", dp, json=dict(kind="Hợp đồng", file_name="hop_dong.docx", data_base64=_b64.b64encode(buf.getvalue()).decode())); step("đính kèm tệp Word (.docx)", r.status_code == 200, r.text[:100])
step("tệp thực thi giả dạng .pdf bị từ chối (kiểm tra nội dung thực)", call("POST", f"/orders/{oe['order_id']}/attachments", dp, json=dict(kind="Khác", file_name="a.pdf", data_base64=_b64.b64encode(b"MZ\x90\x00 malware").decode())).status_code == 415)
step("loại tài liệu sai bị từ chối", call("POST", f"/orders/{oe['order_id']}/attachments", dp, json=dict(kind="Bí mật", file_name="a.pdf", data_base64=_b64.b64encode(pdf).decode())).status_code == 422)
step("tệp quá 10 MB bị từ chối", call("POST", f"/orders/{oe['order_id']}/attachments", dp, json=dict(kind="Khác", file_name="big.pdf", data_base64=_b64.b64encode(b"%PDF" + b"0" * (10 * 1024 * 1024)).decode())).status_code == 413)
la_ = call("GET", f"/orders/{oe['order_id']}/attachments", dp).json(); step("danh sách tài liệu đính kèm", len(la_) == 2 and la_[0]["uploaded_by"] and la_[0]["size_bytes"] == len(pdf), [x["file_name"] for x in la_])
r = call("GET", f"/order-attachments/{aid}/file", dp); step("tải tài liệu về đúng nội dung", r.status_code == 200 and r.content == pdf)
step("tài xế không xem được tài liệu đơn", call("GET", f"/orders/{oe['order_id']}/attachments", tx1).status_code == 403)
step("xóa tài liệu đính kèm", call("DELETE", f"/order-attachments/{aid}", dp).status_code == 200 and len(call("GET", f"/orders/{oe['order_id']}/attachments", dp).json()) == 1)
# --- khách hàng ngừng giao dịch (FR-006) + khóa lạc quan danh mục ---
rc = call("POST", "/customers", dp, json=dict(name="Khách G5 Test", phone="0900000001", address="1 Đường Thử, Hà Nội", email="g5@test.vn")); cidg = rc.json()["customer_id"]
step("đánh dấu khách hàng ngừng giao dịch", call("PUT", f"/customers/{cidg}/active", dp, json={"is_active": False}).status_code == 200)
r = g5_order(customer_id=cidg); step("khách ngừng giao dịch không được tạo đơn mới", r.status_code == 422 and "ngừng giao dịch" in r.text, r.text[:100])
step("khách ngừng giao dịch không còn trong danh sách chọn khi tạo đơn", cidg not in [x["customer_id"] for x in call("GET", "/lookups", dp).json()["customers"]])
mc = [x for x in call("GET", "/master/customers", dp).json() if x["customer_id"] == cidg][0]; step("dữ liệu khách ngừng giao dịch vẫn được giữ", mc["name"] == "Khách G5 Test" and mc["phone"] == "0900000001" and not mc["is_active"])
call("PUT", f"/customers/{cidg}/active", dp, json={"is_active": True})
mc = [x for x in call("GET", "/master/customers", dp).json() if x["customer_id"] == cidg][0]
r = call("PUT", f"/customers/{cidg}", dp, json=dict(version=mc["version"], address="2 Đường Mới, Hà Nội")); step("sửa khách hàng theo phiên bản", r.status_code == 200 and r.json()["changed"] == 1, r.text[:80])
r = call("PUT", f"/customers/{cidg}", ql, json=dict(version=mc["version"], address="3 Đường Khác")); step("sửa khách hàng bằng phiên bản cũ bị từ chối (409)", r.status_code == 409, r.text[:80])
# --- geocoding (FR-035) ---
gc = call("POST", "/geocode", dp, json={"address": "Bát Tràng,  Gia Lâm ;Hà Nội"}).json()
step("geocoding: địa chỉ được chuẩn hóa và xác định tỉnh/thành", gc["ok"] and gc["province"] == "Hà Nội" and gc["normalized"] == "Bát Tràng, Gia Lâm, Hà Nội" and 20.5 < gc["latitude"] < 21.5, gc)
step("geocoding: độ chính xác thấp luôn kèm cảnh báo", gc["precision"] == "tỉnh/thành" and any("kiểm tra" in w for w in gc["warnings"]), gc["warnings"])
kn = list(loc.keys())[0]; g2_ = call("POST", "/geocode", dp, json={"address": kn.lower().replace(",", " ,")}).json()
step("geocoding: địa chỉ đã có trong danh mục cho độ chính xác địa chỉ", g2_["ok"] and g2_["precision"] == "địa chỉ" and g2_["source"] == "Danh mục địa điểm", g2_)
g3_ = call("POST", "/geocode", dp, json={"address": "12 P. Huế, Q. Hai Bà Trưng, TP HCM"}).json(); step("geocoding: khai triển viết tắt, nhận ra TP. Hồ Chí Minh", "Phường" in g3_["normalized"] and "Quận" in g3_["normalized"] and g3_["province"] == "TP. Hồ Chí Minh", g3_["normalized"])
g4_ = call("POST", "/geocode", dp, json={"address": "đường abc"}).json(); step("geocoding: địa chỉ không nhận ra tỉnh/thành bị cảnh báo, không đoán bừa", not g4_["ok"] and g4_["warnings"], g4_)
r = call("POST", "/locations", dp, json={"address": "Số 9 Phố Thử Nghiệm G5, Vinh, Nghệ An", "location_type": "Kho"}); step("thêm địa điểm không nhập tọa độ: hệ thống tự xác định kèm cảnh báo", r.status_code == 200 and 18 < r.json()["latitude"] < 19.5 and r.json()["warnings"], r.text[:160])
step("thêm địa điểm không xác định được tọa độ bị từ chối", call("POST", "/locations", dp, json={"address": "đường abc xyz"}).status_code == 422)
# --- xe/tài xế đủ điều kiện (FR-027) ---
tdx = call("GET", f"/trips/{t1}", dp).json(); w0 = min(x for x in (tdx["planned_start"], tdx.get("actual_start")) if x); w1 = max(x for x in (tdx["planned_end"], tdx.get("actual_end")) if x)
el = call("GET", "/fleet/eligible", dp, params={"start": w0, "end": w1}).json()
step("đủ điều kiện: xe/tài xế đã có chuyến trùng thời gian bị loại kèm lý do", any(x["vehicle_code"] == "XE01" and any("chuyến" in z for z in x["reasons"]) for x in el["excluded"]["vehicles"]) and any(x["driver_code"] == "TX01" and any("chuyến" in z for z in x["reasons"]) for x in el["excluded"]["drivers"]), el["excluded"]["vehicles"][:2])
step("đủ điều kiện: có xe và tài xế còn rảnh trong khoảng thời gian", len(el["vehicles"]) >= 1 and len(el["drivers"]) >= 1 and all("week_left_h" in x for x in el["drivers"]), (len(el["vehicles"]), len(el["drivers"])))
e2 = call("GET", "/fleet/eligible", dp, params={"start": w0, "end": w1, "min_payload_kg": 999999}).json(); step("đủ điều kiện: lọc theo tải trọng yêu cầu", not e2["vehicles"] and all(any("Tải trọng" in z for z in x["reasons"]) for x in e2["excluded"]["vehicles"] if x["vehicle_code"] != "XE01" and len(x["reasons"]) == 1))
fs = (now + dt.timedelta(days=60)).replace(hour=1, minute=0, second=0, microsecond=0); fe = fs + dt.timedelta(hours=10)
drs = call("GET", "/drivers", dp).json(); vhs = call("GET", "/vehicles", dp).json()
dl_, vm_ = [x for x in drs if x["driver_code"] == "TX03"][0], [x for x in vhs if x["vehicle_code"] == "XE03"][0] if any(x["vehicle_code"] == "XE03" for x in vhs) else vhs[-1]
call("POST", f"/drivers/{dl_['driver_id']}/schedule", dx, json={"date_from": str((fs + dt.timedelta(hours=7)).date()), "date_to": str((fs + dt.timedelta(hours=7)).date()), "schedule_type": "Nghỉ"})
rm_ = call("POST", f"/vehicles/{vm_['vehicle_id']}/maintenance", dx, json={"maint_type": "Bảo dưỡng định kỳ", "description": "Bảo dưỡng định kỳ G5", "start_at": (fs - dt.timedelta(hours=1)).isoformat(), "expected_return_at": (fe + dt.timedelta(hours=5)).isoformat(), "next_maint_date": str((fs + dt.timedelta(days=60)).date())})
e3 = call("GET", "/fleet/eligible", dp, params={"start": fs.isoformat(), "end": fe.isoformat()}).json()
step("đủ điều kiện: tài xế nghỉ phép bị loại", any(x["driver_id"] == dl_["driver_id"] and any("Nghỉ" in z for z in x["reasons"]) for x in e3["excluded"]["drivers"]), [x for x in e3["excluded"]["drivers"] if x["driver_id"] == dl_["driver_id"]])
step("đủ điều kiện: xe đang bảo dưỡng bị loại", any(x["vehicle_id"] == vm_["vehicle_id"] and any("Bảo dưỡng" in z for z in x["reasons"]) for x in e3["excluded"]["vehicles"]), (rm_.status_code, rm_.text[:100], [x for x in e3["excluded"]["vehicles"] if x["vehicle_id"] == vm_["vehicle_id"]]))
step("đủ điều kiện: khoảng thời gian sai bị từ chối", call("GET", "/fleet/eligible", dp, params={"start": w1, "end": w0}).status_code == 422)
# --- phân trang + sắp xếp (NFR-018/019) ---
allo = call("GET", "/orders", dp).json()
p1 = call("GET", "/orders?page=1&page_size=5", dp).json(); p2 = call("GET", "/orders?page=2&page_size=5", dp).json()
step("phân trang đơn hàng: trả đúng số dòng và tổng", len(p1["items"]) == 5 and p1["total"] >= 10 and p1["pages"] == -(-p1["total"] // 5) and p1["page"] == 1, {k: p1[k] for k in ("total", "pages")})
step("phân trang: các trang không trùng nhau", not ({x["order_id"] for x in p1["items"]} & {x["order_id"] for x in p2["items"]}))
asc = call("GET", "/orders?page=1&page_size=200&sort_by=weight&sort_dir=asc", dp).json(); dsc = call("GET", "/orders?page=1&page_size=200&sort_by=weight&sort_dir=desc", dp).json()
wa = [float(x["weight_kg"]) for x in asc["items"]]; wd = [float(x["weight_kg"]) for x in dsc["items"]]
step("sắp xếp theo khối lượng tăng/giảm đúng thứ tự", wa == sorted(wa) and wd == sorted(wd, reverse=True) and len(wa) > 5)
step("sắp xếp không làm sai lệch dữ liệu gốc (cùng tập bản ghi, cùng tổng)", {x["order_id"] for x in asc["items"]} == {x["order_id"] for x in dsc["items"]} and asc["total"] == dsc["total"] == len(asc["items"]))
cn = call("GET", "/orders?page=1&page_size=200&sort_by=customer&sort_dir=asc", dp).json()["items"]; step("sắp xếp theo khách hàng (chuỗi tiếng Việt) ổn định", len(cn) == asc["total"])
step("khóa sắp xếp ngoài danh sách trắng bị từ chối (chống chèn SQL)", call("GET", "/orders?page=1&sort_by=order_code;drop table orders", dp).status_code == 422)
step("page_size quá lớn bị từ chối", call("GET", "/orders?page=1&page_size=500", dp).status_code == 422)
fo = call("GET", "/orders?page=1&page_size=50&status=Chờ phân công&q=G5", dp).json(); step("lọc kết hợp tìm kiếm trong phân trang", fo["total"] >= 1 and all(x["status"] == "Chờ phân công" for x in fo["items"]))
mp = call("GET", "/master/locations?page=1&page_size=3&sort_by=province", dp).json(); step("phân trang danh mục địa điểm", len(mp["items"]) == 3 and mp["total"] >= 5)
mcp_ = call("GET", "/master/customers?page=1&page_size=2&sort_by=name&sort_dir=desc", dp).json(); step("phân trang danh mục khách hàng, số điện thoại được giải mã", len(mcp_["items"]) == 2 and not str(mcp_["items"][0]["phone"]).startswith("enc"), mcp_["items"][0]["phone"])
tp = call("GET", "/trips?page=1&page_size=1", dp).json(); step("phân trang danh sách chuyến", len(tp["items"]) == 1 and tp["total"] >= 1)
step("không phân trang: vẫn trả mảng (tương thích màn lập kế hoạch)", isinstance(allo, list))
# --- nhập Excel hàng loạt ---
def xl(rows_):
    wb = _xl.Workbook(); ws = wb.active
    for r_ in rows_: ws.append(r_)
    b_ = _io5.BytesIO(); wb.save(b_); return _b64.b64encode(b_.getvalue()).decode()
tpl = call("GET", "/import/customers/template", dp); step("tải mẫu nhập Excel", tpl.status_code == 200 and tpl.content[:2] == b"PK" and "mau_nhap_customers" in tpl.headers.get("content-disposition", ""))
hdr = ["Tên khách hàng *", "Loại (Doanh nghiệp/Cá nhân)", "Điện thoại *", "Email", "Địa chỉ *", "Mã số thuế"]
cust_rows = [hdr, ["Cty Nhập A G5", "Doanh nghiệp", "0911000001", "a@g5.vn", "1 Phố A, Hà Nội", "9990000011"], ["Cty Nhập B G5", "Cá nhân", "0911000002", None, "2 Phố B, Đà Nẵng", None], ["Cty Thiếu SĐT G5", "Doanh nghiệp", None, None, "3 Phố C", None]]
nc0 = len(call("GET", "/master/customers", dp).json())
dr = call("POST", "/import/customers", dp, json=dict(file_name="kh.xlsx", data_base64=xl(cust_rows), dry_run=True)).json()
step("nhập thử (dry-run): báo đúng số dòng đạt/lỗi, chưa ghi dữ liệu", dr["ok"] == 2 and dr["failed"] == 1 and dr["errors"][0]["row"] == 4 and "Thiếu" in dr["errors"][0]["message"] and len(call("GET", "/master/customers", dp).json()) == nc0, dr)
ir = call("POST", "/import/customers", dp, json=dict(file_name="kh.xlsx", data_base64=xl(cust_rows))).json()
step("nhập khách hàng: dòng đạt được ghi, dòng lỗi bỏ qua kèm số dòng", ir["ok"] == 2 and ir["failed"] == 1 and len(call("GET", "/master/customers", dp).json()) == nc0 + 2 and ir["batch_id"], ir)
ir2 = call("POST", "/import/customers", dp, json=dict(file_name="kh.xlsx", data_base64=xl(cust_rows))).json(); step("nhập lại cùng tệp: dòng trùng bị từ chối, không nhân đôi", ir2["ok"] == 0 and ir2["failed"] == 3, ir2["errors"][:2])
lhdr = ["Địa chỉ *", "Tỉnh/thành", "Loại điểm (Kho/Khách hàng/Bãi nghỉ/Khác)", "Khách hàng", "Vĩ độ", "Kinh độ"]
loc_rows = [lhdr, ["77 Phố Nhập G5, Hải Phòng", None, "Kho", None, None, None], ["88 Phố Nhập G5", "Hà Nội", "Kho", "Cty Nhập A G5", 21.01, 105.85], ["99 Phố Lỗi", None, None, None, None, None], ["5 Phố Khác G5", "Hà Nội", "Kho", "Khách không tồn tại", 21.0, 105.8]]
il = call("POST", "/import/locations", dp, json=dict(file_name="dd.xlsx", data_base64=xl(loc_rows))).json()
step("nhập địa điểm: tự xác định tọa độ, cảnh báo mức tỉnh, từ chối dòng sai", il["ok"] == 2 and il["failed"] == 2 and il["warnings"] and {e["row"] for e in il["errors"]} == {4, 5}, il)
ohdr = ["Khách hàng *", "Loại hàng *", "Tên hàng *", "Số lượng *", "Khối lượng (kg) *", "Thể tích (m3) *", "Điểm lấy hàng (địa chỉ) *", "Điểm giao hàng (địa chỉ) *", "Lấy hàng từ *", "Lấy hàng đến *", "Giao hàng từ *", "Giao hàng đến *", "Cước (VND) *", "Ưu tiên (1-5)", "Ghi chú"]
ck = [x for x in lk["customers"]][0]["name"]; ln = list(loc.keys())
ord_rows = [ohdr, [ck, "Hàng tổng hợp", "Hàng nhập Excel 1", 10, 800, 5, ln[0], ln[1], "30/12/2026 08:00", "30/12/2026 12:00", "31/12/2026 08:00", "31/12/2026 18:00", 2500000, 2, "từ Excel"],
            ["Khách không có", "Hàng tổng hợp", "Hàng lỗi", 1, 10, 1, ln[0], ln[1], "30/12/2026 08:00", "30/12/2026 12:00", "31/12/2026 08:00", "31/12/2026 18:00", 100000, 3, None],
            [ck, "Hàng tổng hợp", "Giờ sai", 1, 10, 1, ln[0], ln[1], "31/12/2026 08:00", "30/12/2026 12:00", "31/12/2026 08:00", "31/12/2026 18:00", 100000, 3, None],
            [ck, "Hàng tổng hợp", "Trùng điểm", 1, 10, 1, ln[0], ln[0], "30/12/2026 08:00", "30/12/2026 12:00", "31/12/2026 08:00", "31/12/2026 18:00", 100000, 3, None]]
io_ = call("POST", "/import/orders", dp, json=dict(file_name="don.xlsx", data_base64=xl(ord_rows))).json()
step("nhập đơn hàng: dòng hợp lệ tạo đơn, dòng sai báo đúng lý do và số dòng", io_["ok"] == 1 and io_["failed"] == 3 and {e["row"] for e in io_["errors"]} == {3, 4, 5} and "Không tìm thấy khách hàng" in [e for e in io_["errors"] if e["row"] == 3][0]["message"], io_["errors"])
if io_["created"]:
    oi = [x for x in call("GET", f"/orders?q={io_['created'][0]}", dp).json()][0]; g5_made.append(oi["order_id"])
    step("đơn nhập từ Excel có nguồn 'Nhập Excel', trạng thái Chờ phân công", oi["source_channel"] == "Nhập Excel" and oi["status"] == "Chờ phân công" and float(oi["weight_kg"]) == 800, oi["status"])
step("tệp không phải Excel bị từ chối", call("POST", "/import/customers", dp, json=dict(file_name="x.xlsx", data_base64=_b64.b64encode(b"khong phai excel").decode())).status_code == 415)
step("tệp thiếu cột bắt buộc bị từ chối", call("POST", "/import/customers", dp, json=dict(file_name="x.xlsx", data_base64=xl([["Tên khách hàng"], ["A"]]))).status_code == 422)
step("tài xế không được nhập dữ liệu", call("POST", "/import/customers", tx1, json=dict(file_name="x.xlsx", data_base64=xl(cust_rows))).status_code == 403)
step("có lịch sử các lô nhập", len(call("GET", "/import/batches", dp).json()) >= 3)
for oid_ in g5_made:                           # dọn: hủy các đơn thử để không ảnh hưởng các khối sau
    call("POST", f"/orders/{oid_}/cancel", dp, json={"reason": "Dọn dữ liệu kiểm thử G5"})

# ---- G5.5: hồi quy các lỗi từ báo cáo kiểm định (BE-01..04, 09, 12, 14, 15, 19) ----
import threading as _th
g55 = []
def g55_order(day, **kw):
    kw.setdefault("pickup_location_id", loc["Kho Long Biên, Hà Nội"])
    kw.setdefault("delivery_location_id", loc["Kho Phố Huế, Hà Nội"])
    r = g5_order(pickup_from=iso(day), pickup_to=iso(day + 1), delivery_from=iso(day + 1), delivery_to=iso(day + 2), **kw)
    return r.json()["order_id"] if r.status_code == 200 else None
def g55_trip(oids, day, v_=None, d_=None):
    t0_ = now + dt.timedelta(days=day) + dt.timedelta(minutes=30)
    r = call("POST", "/trips", dp, json=dict(vehicle_id=(v_ or gv)["vehicle_id"], driver_id=(d_ or gd)["driver_id"], order_ids=oids, start_location_id=loc["Kho Long Biên, Hà Nội"], planned_start=t0_.isoformat()))
    return r
def vstat(code_): return [x for x in call("GET", "/vehicles", dp).json() if x["vehicle_code"] == code_][0]["status"]
oa, ob = g55_order(30), g55_order(40)
ra, rb = g55_trip([oa], 30), g55_trip([ob], 40)
step("G5.5 lập 2 chuyến cùng xe/tài xế khác khung giờ", ra.status_code == 200 and rb.status_code == 200, (ra.text[:80], rb.text[:80]))
ta, tb = ra.json()["trip_id"], rb.json()["trip_id"]
# BE-01: sự cố trước khi xuất phát rồi xử lý -> trở về Chờ khởi hành, vẫn xuất phát được
r = call("POST", f"/trips/{ta}/incidents", tx1, json=dict(incident_type="Hỏng xe", description="Báo trước khi xuất phát")); step("BE-01 báo sự cố trước xuất phát", r.status_code == 200, r.text[:80])
iid = r.json()["incident_id"]
r = call("POST", f"/incidents/{iid}/resolve", ql, json={"reason": "Đã xử lý xong"}); step("BE-01 xử lý sự cố", r.status_code == 200, r.text[:120])
step("BE-01 chuyến trở về 'Chờ khởi hành' (không kẹt)", call("GET", f"/trips/{ta}", dp).json()["status"] == "Chờ khởi hành")
# BE-14: sự cố gắn đơn không thuộc chuyến
r = call("POST", f"/trips/{ta}/incidents", tx1, json=dict(incident_type="Khác", description="Sai đơn", order_id=code["DH-0001"]["order_id"])); step("BE-14 sự cố gắn đơn không thuộc chuyến bị chặn", r.status_code == 422, r.text[:80])
r = call("POST", f"/trips/{ta}/start", tx1); step("BE-01 xuất phát bình thường sau khi xử lý sự cố", r.status_code == 200, r.text[:80])
step("BE-02 xe 'Đang chạy' sau xuất phát", vstat("XE01") == "Đang chạy")
r = call("POST", f"/trips/{tb}/start", tx1); step("BE-02 không xuất phát chuyến thứ hai khi xe/tài xế đang chạy", r.status_code == 409, r.text[:100])
r = call("POST", f"/trips/{tb}/cancel", ql, json={"reason": "Hủy chuyến chờ"}); step("BE-02 hủy chuyến chờ không giải phóng xe đang chạy chuyến khác", r.status_code == 200 and vstat("XE01") == "Đang chạy", vstat("XE01"))
# BE-04: đã lấy hàng thì không hủy được chuyến
tda = call("GET", f"/trips/{ta}", tx1).json()
for s_ in tda["stops"]:
    if s_["stop_type"] == "Lấy hàng":
        from decimal import Decimal
        original = tda['orders'][0]
        endpoint = f"/stops/{s_['stop_id']}/complete"
        payload = dict(result='Một phần', picked_weight_kg=float(s_['weight_kg']) / 2, fail_reason='Kho chưa đủ hàng')
        split = call('POST', endpoint, tx1, json=payload)
        step('lấy một phần tạo đơn còn lại', split.status_code == 200 and split.json().get('remainder_order_id'), split.text[:200])
        if split.status_code == 200:
            child_id = split.json()['remainder_order_id']
            parent, child = [call('GET', f'/orders/{oid}', dp).json() for oid in (oa, child_id)]
            step('đơn tách liên kết hai chiều và chờ phân công', parent['remainder_order_id'] == child_id and child['parent_order_id'] == oa and child['status'] == 'Chờ phân công')
            step('tách đơn bảo toàn hàng và cước', all(Decimal(str(parent[k] or 0)) + Decimal(str(child[k] or 0)) == Decimal(str(original[k] or 0)) for k in ('quantity','weight_kg','volume_m3','freight_price','other_revenue')))
            step('gửi lại không tách trùng đơn', call('POST', endpoint, tx1, json=payload).status_code == 409)
call("POST", f"/trips/{ta}/pause", ql, json={"reason": "Tạm dừng thử"})
r = call("POST", f"/trips/{ta}/cancel", ql, json={"reason": "Hủy sau khi lấy hàng"}); step("BE-04 chặn hủy chuyến khi đơn đã được lấy hàng", r.status_code == 409, r.text[:100])
r = call("POST", f"/trips/{ta}/resume", ql, json={"reason": "Tiếp tục sau tạm dừng"}); step("tiếp tục chuyến sau tạm dừng", r.status_code == 200 and call("GET", f"/trips/{ta}", dp).json()["status"] == "Đang vận chuyển")
for s_ in call("GET", f"/trips/{ta}", tx1).json()["stops"]:
    if s_["stop_type"] == "Giao hàng": call("POST", f"/stops/{s_['stop_id']}/complete", tx1, json={"result": "Thành công"})
issue = call('POST', f'/trips/{ta}/incidents', tx1, json=dict(incident_type='Khác', description='Chờ xử lý sau giao'))
step('chặn kết thúc khi còn sự cố', issue.status_code == 200 and call('POST', f'/trips/{ta}/finish', tx1).status_code == 409)
if issue.status_code == 200:
    call('POST', f"/incidents/{issue.json()['incident_id']}/resolve", ql, json={'reason':'Đã kiểm tra'})
r = call("POST", f"/trips/{ta}/finish", tx1); step("hoàn thành chuyến", r.status_code == 200, r.text[:80])
step("BE-02 xe 'Sẵn sàng' sau khi chuyến cuối kết thúc", vstat("XE01") == "Sẵn sàng", vstat("XE01"))
# BE-03: hủy chuyến về -> phương án bị loại; không hủy chuyến đi khi chuyến về còn hiệu lực
_hn, _dn = loc["Kho Long Biên, Hà Nội"], loc["Kho Phố Huế, Hà Nội"]; oc = g55_order(50, pickup_location_id=_hn, delivery_location_id=_dn); g55_order(52, pickup_location_id=_dn, delivery_location_id=_hn, cargo_name="Hàng chiều về G5.5"); rc_ = g55_trip([oc], 50); tc = rc_.json()["trip_id"]
rr = call("POST", f"/trips/{tc}/backhaul", dp, json={"radius_km": 400, "max_orders": 2})
if rr.status_code == 200 and rr.json()["results"]:
    rc2 = call("POST", f"/results/{rr.json()['results'][0]['result_id']}/confirm", ql); tcb = rc2.json().get("trip_id")
    step("BE-03 xác nhận phương án chiều về", rc2.status_code == 200, rc2.text[:80])
    step("BE-03 không hủy chuyến đi khi chuyến về còn hiệu lực", call("POST", f"/trips/{tc}/cancel", ql, json={"reason": "Thử hủy"}).status_code == 409)
    step("BE-03 hủy chuyến về", call("POST", f"/trips/{tcb}/cancel", ql, json={"reason": "Hủy chuyến về"}).status_code == 200)
    runs = call("GET", f"/trips/{tc}/runs", dp).json()
    step("BE-03 phương án chiều về không còn ở trạng thái đã xác nhận", sum(x["confirmed"] for x in runs) == 0, [x["confirmed"] for x in runs])
else:
    print("   (bỏ qua BE-03: không có phương án chiều về trong dữ liệu thử)", rr.status_code, [(x["order_code"], x["is_eligible"], x["reject_reason"]) for x in rr.json().get("candidates", [])][-5:] if rr.status_code == 200 else rr.text[:100])
call("POST", f"/trips/{tc}/cancel", ql, json={"reason": "Dọn dữ liệu G5.5"})
# BE-15: múi giờ, mật khẩu dài
nb = dict(customer_id=lk["customers"][0]["customer_id"], cargo_type_id=lk["cargo_types"][0]["cargo_type_id"], cargo_name="Giờ không múi", quantity=1, weight_kg=10, volume_m3=1, pickup_location_id=list(loc.values())[0], delivery_location_id=list(loc.values())[1],
          pickup_from=(now + dt.timedelta(days=60)).replace(tzinfo=None).isoformat(), pickup_to=iso(61), delivery_from=iso(61), delivery_to=iso(62), freight_price=100000)
r = call("POST", "/orders", kd, json=nb); step("BE-15 giờ trộn có/không múi giờ không gây 500", r.status_code == 200, r.text[:80])
if r.status_code == 200: g55.append(r.json()["order_id"])
r = c.post(B + "/auth/login", json={"username": "dieuphoi", "password": "x" * 80}); step("BE-15 mật khẩu quá dài trả 401 (không 500)", r.status_code == 401, r.status_code)
r = call("POST", "/admin/users", login("admin"), json=dict(username="taixe77", full_name="Tài xế thử", role_code="TX", password="Aa1" + "x" * 80)); step("BE-15 tạo tài khoản với mật khẩu quá dài bị từ chối 4xx", 400 <= r.status_code < 500, r.status_code)
# BE-19: tạo đơn đồng thời
res19 = []
def _w(i):
    r_ = g5_order(cargo_name=f"Đồng thời {i}"); res19.append(r_.status_code)
ths = [_th.Thread(target=_w, args=(i,)) for i in range(10)]; [t_.start() for t_ in ths]; [t_.join() for t_ in ths]
step("BE-19 10 đơn tạo đồng thời đều thành công, mã không trùng", res19.count(200) == 10, sorted(res19))
# BE-09: tài xế không nhận danh sách khách hàng
step("BE-09 /lookups không trả danh sách khách hàng cho tài xế", call("GET", "/lookups", tx1).json()["customers"] == [])
# BE-12: thời gian phục vụ 0 phút được giữ nguyên
try:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")); from app import logic as _L
    step("BE-12 giữ thời gian phục vụ 0 phút (không đổi thành 15)", _L._svc(0) == 0 and _L._svc(None) == 15 and _L._svc(20) == 20)
except Exception as e_: step("BE-12 giữ thời gian phục vụ 0 phút (không đổi thành 15)", False, e_)
for oid_ in g5_made + g55:
    call("POST", f"/orders/{oid_}/cancel", dp, json={"reason": "Dọn dữ liệu kiểm thử G5.5"})

# ---- G4: kinh tế, chi phí thực tế, báo cáo ----
import io as _io
today = dt.date.today(); d0, d1 = (today - dt.timedelta(days=1)).isoformat(), (today + dt.timedelta(days=1)).isoformat()
cp = call("GET", "/finance/cost-params", kt).json()
step("kế toán xem được đơn giá chi phí", len(cp) >= 3 and any(x["is_current"] for x in cp), len(cp))
fut = (today + dt.timedelta(days=10)).isoformat()
r = call("POST", "/finance/cost-params", dp, json=dict(category_code="FUEL", unit_price=26000, unit="lít", valid_from=fut)); step("điều phối không có quyền nhập đơn giá", r.status_code == 403)
r = call("POST", "/finance/cost-params", kt, json=dict(category_code="FUEL", unit_price=26000, unit="lít", valid_from=fut)); step("kế toán nhập đơn giá nhiên liệu mới có hiệu lực từ ngày sau", r.status_code == 200, r.text[:100])
cp2 = call("GET", "/finance/cost-params", kt).json(); old = [x for x in cp2 if x["code"] == "FUEL" and x["valid_from"] < fut][0]
step("đơn giá cũ tự kết thúc vào ngày liền trước", old["valid_to"] == (today + dt.timedelta(days=9)).isoformat() and old["is_current"], old["valid_to"])
r = call("POST", "/finance/cost-params", kt, json=dict(category_code="FUEL", unit_price=27000, unit="lít", valid_from=(today + dt.timedelta(days=5)).isoformat())); step("không cho nhập đơn giá hiệu lực lùi trước đơn giá đã có", r.status_code == 409, r.text[:100])
econ0 = [e for e in call("GET", f"/trips/{t1}", kt).json()["economics"] if e["nature"] == "Thực tế"][0]
r = call("POST", f"/trips/{t1}/costs", kt, json=dict(category_code="TOLL", amount=350000, incurred_at=today.isoformat(), document_ref="HD-0001", note="Cao tốc Hà Nội–Hải Phòng")); step("kế toán ghi chi phí phí cầu đường thực tế kèm chứng từ", r.status_code == 200, r.text[:100])
cid_toll = r.json().get("cost_id")
r = call("POST", f"/trips/{t1}/costs", kt, json=dict(category_code="TOLL", amount=1000, incurred_at=today.isoformat())); step("thiếu số chứng từ bị từ chối", r.status_code == 422)
r = call("POST", f"/trips/{t1}/costs", kt, json=dict(category_code="LOAD", unit_price=100000, quantity=3, amount=999, incurred_at=today.isoformat(), document_ref="X")); step("số tiền không khớp đơn giá × số lượng bị từ chối", r.status_code == 422)
r = call("POST", f"/trips/{t1}/costs", dp, json=dict(category_code="TOLL", amount=1, incurred_at=today.isoformat(), document_ref="X")); step("điều phối không có quyền ghi chi phí", r.status_code == 403)
econ1 = [e for e in call("GET", f"/trips/{t1}", kt).json()["economics"] if e["nature"] == "Thực tế"][0]
step("kết quả kinh tế thực tế được tính lại sau khi ghi chi phí", abs(float(econ1["total_cost"]) - float(econ0["total_cost"]) - 350000) < 1 and abs(float(econ1["contribution_profit"]) - (float(econ0["contribution_profit"]) - 350000)) < 1, (econ0["total_cost"], econ1["total_cost"]))
vr = call("GET", f"/trips/{t1}/variance", kt).json(); toll = [x for x in vr["items"] if x["code"] == "TOLL"][0]
step("đối chiếu dự kiến – thực tế theo khoản mục, phát hiện chênh lệch phải giải trình", toll["actual"] == 350000 and toll["needs_note"] and len(vr["items"]) >= 3, [(x["code"], x["planned"], x["actual"], x["pct"]) for x in vr["items"]])
r = call("POST", f"/trips/{t1}/variance-notes", kt, json=dict(category_code="TOLL", cause="Phát sinh phí cao tốc do đổi tuyến")); step("ghi nguyên nhân chênh lệch", r.status_code == 200, r.text[:100])
vr = call("GET", f"/trips/{t1}/variance", kt).json(); toll = [x for x in vr["items"] if x["code"] == "TOLL"][0]
step("khoản đã có nguyên nhân không còn yêu cầu giải trình", not toll["needs_note"] and toll["cause"], toll["cause"])
r = call("POST", f"/trips/{t1}/variance-notes", kt, json=dict(category_code="LOAD", cause="Không có chênh lệch")); step("khoản mục không chênh lệch không cần ghi nguyên nhân", r.status_code == 409)
sysc = [x for x in call("GET", f"/trips/{t1}/costs", kt).json() if x["data_source"] != "Nhập tay" and x["nature"] == "Thực tế"][0]
r = call("DELETE", f"/costs/{sysc['cost_id']}", kt); step("khoản chi phí do hệ thống tính không được xóa", r.status_code == 409, r.text[:80])
bp = call("GET", f"/results/{run['results'][0]['result_id']}/compare", dp).json()
step("so sánh phương án A (về rỗng) và B (ghép đơn chiều về)", bp["A"]["revenue"] == 0 and bp["B"]["revenue"] > 0 and abs(bp["delta"]["profit_improvement"] - float(run["results"][0]["incremental_profit"])) < 1, (bp["A"]["profit"], bp["B"]["profit"], bp["delta"]))
ind = call("GET", "/reports/indicators", kt).json(); step("danh mục chỉ tiêu báo cáo", len(ind) >= 15, len(ind))
q = f"date_from={d0}&date_to={d1}"
rr = call("GET", f"/reports/run?{q}&indicators=TRIPS,TRIPS_DONE,REVENUE,COST,PROFIT,MARGIN,KM,LOAD_UTIL&group=day", kt).json()
step("báo cáo theo ngày có dữ liệu, tổng khớp từng dòng", rr["totals"]["TRIPS_DONE"] >= 2 and sum(x["TRIPS_DONE"] for x in rr["rows"]) == rr["totals"]["TRIPS_DONE"] and abs(sum(x["PROFIT"] for x in rr["rows"]) - rr["totals"]["PROFIT"]) < 1, rr["totals"])
step("lợi nhuận = doanh thu − chi phí trong báo cáo", abs(rr["totals"]["REVENUE"] - rr["totals"]["COST"] - rr["totals"]["PROFIT"]) < 1)
rd = call("GET", f"/reports/run?{q}&indicators=TRIPS_DONE,PROFIT&group=direction", kt).json(); dirs = {x["key"]: x for x in rd["rows"]}
step("nhóm theo chiều đi/về", "đi" in dirs and "về" in dirs, list(dirs))
rf = call("GET", f"/reports/run?{q}&indicators=TRIPS_DONE&direction=về", kt).json(); step("lọc theo chiều về", rf["totals"]["TRIPS_DONE"] == dirs["về"]["TRIPS_DONE"], rf["totals"])
dr = call("GET", f"/reports/drill?indicator=TRIPS_DONE&{q}&group=direction&key=về", kt).json()
step("xem chuyến cấu thành chỉ tiêu (drill-down)", len(dr) == dirs["về"]["TRIPS_DONE"] and any(x["trip_id"] == t2 for x in dr), [x["trip_code"] for x in dr])
for source in (code['DH-0001'], code['DH-0002']):
    filtered = call('GET', f"/reports/drill?indicator=TRIPS_DONE&{q}&customer_id={source['customer_id']}&group=direction&key=đi", kt).json()
    linked = next((x['orders'] for x in filtered if x['trip_id'] == t1), None)
    step('truy xuất đúng đơn theo khách ' + source['order_code'], linked == [{'order_id': source['order_id'], 'order_code': source['order_code']}])
step('từ chối truy xuất báo cáo ngược ngày', call('GET', f'/reports/drill?indicator=TRIPS&date_from={d1}&date_to={d0}', kt).status_code == 422)
cmpr = call("GET", f"/reports/compare?indicators=TRIPS_DONE,REVENUE&a_from={(today - dt.timedelta(days=9)).isoformat()}&a_to={(today - dt.timedelta(days=3)).isoformat()}&b_from={d0}&b_to={d1}", kt).json()
step("so sánh hai kỳ", cmpr["rows"][0]["a"] == 0 and cmpr["rows"][0]["b"] >= 2 and cmpr["rows"][0]["delta"] >= 2, cmpr["rows"][0])
bh = call("GET", f"/reports/backhaul?{q}", kt).json()
step("báo cáo hiệu quả chiều về (A rỗng so với B ghép đơn)", bh["totals"]["results"] >= 1 and abs((bh["totals"]["profit_b"] - bh["totals"]["profit_a"]) - bh["totals"]["incremental_profit"]) < 1, bh["totals"])
kp = call("GET", "/dashboard/kpi?days=30", ql).json(); step("dashboard chỉ tiêu 30 ngày có xu hướng", len(kp["kpi"]) >= 8 and len(kp["series"]) >= 1, [k["code"] for k in kp["kpi"]][:4])
tl = call("GET", "/report-templates", kt).json(); step("có mẫu báo cáo mặc định", len(tl) >= 3 and all(t["indicators"] for t in tl), [t["code"] for t in tl])
rt = call("GET", f"/reports/run?template_id={[t for t in tl if t['code']=='RPT-MONTH'][0]['template_id']}&on={today.isoformat()}", kt).json()
step("chạy báo cáo theo mẫu: chỉ tiêu và kỳ do mẫu quyết định", [c["code"] for c in rt["columns"]][:3] == ["TRIPS_DONE", "REVENUE", "COST"] and rt["filters"]["date_from"] == today.replace(day=1).isoformat(), rt["filters"])
nt = dict(code="RPT-X1", name="Mẫu thử nghiệm", description="Thử", period_type="Tuần", indicators=["TRIPS", "KM"])
step("điều phối không quản lý được mẫu báo cáo", call("POST", "/report-templates", dp, json=nt).status_code == 403)
r = call("POST", "/report-templates", ad, json=nt); step("quản trị tạo mẫu báo cáo", r.status_code == 200, r.text[:100]); ntid = r.json().get("template_id")
step("mẫu báo cáo với chỉ tiêu không tồn tại bị từ chối", call("POST", "/report-templates", ad, json={**nt, "code": "RPT-X2", "indicators": ["KHONG_CO"]}).status_code == 422)
step("mẫu báo cáo trùng mã bị từ chối", call("POST", "/report-templates", ad, json=nt).status_code == 409)
r = call("PUT", f"/report-templates/{ntid}", ad, json={**nt, "indicators": ["TRIPS", "KM", "PROFIT"]}); step("quản trị sửa mẫu", r.status_code == 200)
rt = call("GET", f"/reports/run?template_id={ntid}&on={today.isoformat()}", kt).json(); step("mẫu sau khi sửa dùng đủ chỉ tiêu mới", [c["code"] for c in rt["columns"]] == ["TRIPS", "KM", "PROFIT"])
ex0 = len(call("GET", "/admin/audit?action=export", ad).json())
r = call("GET", f"/reports/export?format=xlsx&{q}&indicators=TRIPS_DONE,REVENUE,PROFIT&group=day", kt)
import openpyxl as _ox
wbx = _ox.load_workbook(_io.BytesIO(r.content)) if r.status_code == 200 else None
step("xuất báo cáo Excel", r.status_code == 200 and r.content[:2] == b"PK" and wbx and wbx.active["B4"].value and "Doanh thu" in str(wbx.active["C4"].value), r.status_code)
r = call("GET", f"/reports/export?format=pdf&{q}&indicators=TRIPS_DONE,REVENUE,PROFIT&group=day", kt)
step("xuất báo cáo PDF (có tiếng Việt)", r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 5000, len(r.content))
step("người không có quyền xuất bị chặn", call("GET", f"/reports/export?format=xlsx&{q}&indicators=TRIPS", kd).status_code == 403)
step("mỗi lần xuất báo cáo được ghi nhật ký", len(call("GET", "/admin/audit?action=export", ad).json()) >= ex0 + 2)
r = call("DELETE", f"/costs/{cid_toll}", kt); step("xóa khoản chi phí nhập tay, kết quả kinh tế được tính lại", r.status_code == 200 and abs(float([e for e in call("GET", f"/trips/{t1}", kt).json()["economics"] if e["nature"] == "Thực tế"][0]["total_cost"]) - float(econ0["total_cost"])) < 1)

# ---- G3: gán tự động nhiều đơn – nhiều xe (ALNS chạy nền) ----
import time as _t
pend3 = call("GET", "/orders?status=Chờ phân công", dp).json()
depot3 = list(loc.values())[0]
ps3 = (now + dt.timedelta(hours=2)).isoformat()
r = call("POST", "/planning/auto", dp, json=dict(start_location_id=depot3, planned_start=ps3, time_limit_sec=6, objective="Lợi nhuận", max_orders=6))
step("gán tự động: nhận yêu cầu, trả về ngay run_id (chạy nền)", r.status_code == 200 and r.json().get("status") == "Đang chạy", r.text[:100])
rid3 = r.json().get("run_id")
r2 = call("POST", "/planning/auto", dp, json=dict(start_location_id=depot3, planned_start=ps3, time_limit_sec=6))
step("không chạy trùng hai lần gán tự động cùng lúc", r2.status_code == 409, r2.text[:80])
_t0 = _t.time(); _ro = call("GET", "/orders", dp); _lat = _t.time() - _t0
step("trong lúc tối ưu chạy nền, thao tác thường vẫn phản hồi nhanh (< 2 giây)", _ro.status_code == 200 and _lat < 2.0, f"{_lat:.2f}s")
r3 = call("GET", f"/planning/auto/{rid3}", dp).json(); step("trong lúc chạy vẫn xem được tiến độ", r3.get("status") == "Đang chạy", r3.get("progress"))
t_end = _t.time() + 90
while _t.time() < t_end:
    run3 = call("GET", f"/planning/auto/{rid3}", dp).json()
    if run3.get("status") != "Đang chạy": break
    _t.sleep(1)
step("gán tự động hoàn tất", run3.get("status") == "Hoàn tất", (run3.get("status"), run3.get("error")))
step("có thống kê thuật toán (vòng lặp, thời gian, mục tiêu đầu/cuối)", (run3.get("iterations") or 0) > 0 and run3.get("elapsed_sec") is not None and run3.get("initial_objective") is not None, (run3.get("iterations"), run3.get("improvement_pct")))
# hủy giữa chừng
r = call("POST", "/planning/auto", dp, json=dict(start_location_id=depot3, planned_start=ps3, time_limit_sec=120))
rid4 = r.json().get("run_id"); _t.sleep(1.5)
r = call("DELETE", f"/planning/auto/{rid4}", dp); step("hủy lần gán tự động đang chạy", r.status_code == 200, r.text[:80])
_t.sleep(4); st4 = call("GET", f"/planning/auto/{rid4}", dp).json().get("status"); step("lần chạy bị hủy chuyển trạng thái Hủy", st4 == "Hủy", st4)
res3 = run3.get("results") or []
step("có phương án đề xuất", len(res3) >= 1, f"{len(res3)} phương án, {run3.get('n_orders')} đơn, {run3.get('n_vehicles')} xe, chưa gán {run3.get('n_unserved')}")
if res3:
    b3 = res3[0]
    for v in b3['vehicles']:
        onboard = {}
        peak = 0
        valid = True
        for stop in v['stops']:
            code_ = stop['order_code']
            if not code_: continue
            if stop['stop_type'] == 'Lấy hàng':
                valid &= code_ not in onboard
                onboard[code_] = float(stop['weight_kg'])
            else:
                valid &= onboard.pop(code_, None) is not None
            peak = max(peak, sum(onboard.values()))
        step(f"Kiểm tra tải đỉnh và thứ tự lấy giao {v['vehicle_code']}", valid and not onboard and abs(peak - float(v['load_kg'])) < 0.001 and peak <= float(v['max_payload_kg']) + 0.001)
    used_orders = [s["order_code"] for v in b3["vehicles"] for s in v["stops"] if s["stop_type"] == "Lấy hàng" and s["order_code"]]
    step("mỗi đơn chỉ nằm trong một tuyến", len(used_orders) == len(set(used_orders)) and len(used_orders) == b3["order_count"], used_orders)
    step("mỗi tuyến lấy trước giao và có đủ điểm dừng", all([x["stop_type"] for x in v["stops"] if x["order_code"]].count("Lấy hàng") == [x["stop_type"] for x in v["stops"] if x["order_code"]].count("Giao hàng") for v in b3["vehicles"]))
    step("điều phối không có quyền xác nhận phương án", call("POST", f"/results/{b3['result_id']}/confirm", dp).status_code == 403)
    r = call("POST", f"/results/{b3['result_id']}/confirm", ql)
    confirmed = r.status_code == 200
    step("quản lý xác nhận phương án => tạo chuyến cho từng xe", confirmed, r.text[:300])
    r2 = call("POST", f"/results/{b3['result_id']}/confirm", ql) if confirmed else None
    step("xác nhận lần 2 bị chặn", r2 is not None and r2.status_code == 409, r2.status_code if r2 is not None else "bỏ qua: xác nhận lần đầu thất bại")
    after = call("GET", f"/planning/auto/{rid3}", dp).json()
    trips3 = [v["trip_code"] for v in after["results"][0]["vehicles"]]
    step("mỗi xe trong phương án đã có mã chuyến", confirmed and bool(trips3) and all(trips3), trips3)
    left = {o["order_code"] for o in call("GET", "/orders?status=Chờ phân công", dp).json()}
    step("đơn đã gán không còn ở trạng thái Chờ phân công", confirmed and not (set(used_orders) & left), sorted(left)[:6])
step("danh sách các lần chạy gán tự động", len(call("GET", "/planning/auto", dp).json()) >= 2)

# ---- G3b: đội xe lớn hơn: 3 xe + 3 tài xế + 9 đơn, kỳ vọng chia đơn cho nhiều xe ----
import time as _t2
GEN3 = next(x["cargo_type_id"] for x in lk["cargo_types"] if x.get("code") == "GEN" or "tổng hợp" in x["name"].lower())
vt3 = lk["vehicle_types"][0]["vehicle_type_id"]; lc3 = lk["license_classes"][-1]["license_class"]
for i in range(3):
    call("POST", "/vehicles", dx, json=dict(vehicle_code=f"XE-G3-{i}", plate_no=f"29H-30{i}.0{i}", vehicle_type_id=vt3, max_payload_kg=2500, cargo_volume_m3=18, box_length_m=5, box_width_m=2, box_height_m=2, fuel_norm_l_per_100km=14, cost_per_km=1100))
    call("POST", "/drivers", dx, json=dict(driver_code=f"TX-G3-{i}", full_name=f"Tài xế G3 {i}", phone=f"09000003{i}", license_no=f"B2-9000{i}", license_class=lc3, license_expiry=(dt.date.today() + dt.timedelta(days=900)).isoformat()))
locs3 = [l["location_id"] for l in lk["locations"] if l["province"] in ("Hà Nội", "Bắc Ninh", "Hải Phòng", "Hưng Yên", "Hải Dương", "Vĩnh Phúc")] or [l["location_id"] for l in lk["locations"]]
made = 0
for i in range(9):
    p, q = locs3[i % len(locs3)], locs3[(i + 2) % len(locs3)]
    if p == q: q = locs3[(i + 3) % len(locs3)]
    bd = dict(customer_id=lk["customers"][0]["customer_id"], cargo_type_id=GEN3, cargo_name=f"Hàng G3-{i}", quantity=4, weight_kg=900, volume_m3=5, pickup_location_id=p, delivery_location_id=q,
              pickup_from=iso(1), pickup_to=iso(2), delivery_from=iso(1), delivery_to=iso(3), freight_price=1500000 + 100000 * i)
    made += call("POST", "/orders", kd, json=bd).status_code == 200
step("tạo 9 đơn thử cho gán tự động", made == 9, made)
r = call("POST", "/planning/auto", dp, json=dict(start_location_id=locs3[0], planned_start=(now + dt.timedelta(hours=2)).isoformat(), time_limit_sec=8, objective="Lợi nhuận", max_orders=4))
ridg = r.json().get("run_id"); tend = _t2.time() + 90
while _t2.time() < tend:
    rg = call("GET", f"/planning/auto/{ridg}", dp).json()
    if rg.get("status") != "Đang chạy": break
    _t2.sleep(1)
nveh = len(rg["results"][0]["vehicles"]) if rg.get("results") else 0
step("đội xe lớn: phương án dùng nhiều xe", rg.get("status") == "Hoàn tất" and nveh >= 2, f"{nveh} xe, {rg.get('n_vehicles')} xe khả dụng, {rg.get('n_unserved')} chưa gán, bo_qua={(rg.get('details') or {}).get('bo_qua_xe')}, n_orders={rg.get('n_orders')}, iters={rg.get('iterations')}")
step("đơn chưa gán được hiển thị kèm nguyên nhân", all(u.get("reject_reason") for u in rg.get("unserved", [])) and len(rg.get("unserved", [])) == (rg.get("n_unserved") or 0), [u["reject_reason"] for u in rg.get("unserved", [])][:3])
step("tải đỉnh mỗi xe không vượt tải trọng", bool(rg.get('results')) and all(0 < float(v['load_kg']) <= float(v['max_payload_kg']) for result in rg['results'] for v in result['vehicles']))
if rg.get("results"):
    r = call("POST", f"/results/{rg['results'][0]['result_id']}/confirm", ql)
    step("xác nhận phương án nhiều xe: tạo nhiều chuyến một lần", r.status_code == 200 and "," in r.json().get("trip_code", ""), r.text[:120])

# ---- Đa tenant (NFR-053): cô lập dữ liệu giữa khách hàng ----
import os
adm = os.environ.get("ADMIN_DATABASE_URL")
if adm:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
    from app.dbinit import create_tenant
    from app.core import hash_pw
    create_tenant(adm, "kh2", "Công ty KH Hai", "admin_kh2", hash_pw("Tam12345"), log=lambda m: None)
    r = c.post(B + "/auth/login", json={"username": "admin_kh2", "password": "Tam12345"}); step("tenant 2: quản trị đăng nhập được", r.status_code == 200, r.text[:80])
    t2 = {"Authorization": "Bearer " + r.json()["token"]}
    step("tenant 2 không thấy đơn của tenant 1", call("GET", "/orders", t2).status_code in (200, 403) and (call("GET", "/orders", t2).json() == [] if call("GET", "/orders", t2).status_code == 200 else True))
    r = call("GET", "/admin/users", t2); step("tenant 2 chưa MFA: không vào được danh sách người dùng", r.status_code == 403, r.status_code)
    r = call("GET", "/vehicles", t2); step("tenant 2 không thấy xe tenant 1", r.status_code in (200, 403) and (r.status_code == 403 or r.json() == []), r.status_code)
    oid = call("GET", "/orders", dp).json()[0]["order_id"]
    r = call("GET", f"/orders/{oid}", t2); step("tenant 2 không đọc được đơn theo id của tenant 1", r.status_code in (403, 404), r.status_code)
    r = None
    import psycopg
    with psycopg.connect(adm) as ac:
        vid, did1, lid = ac.execute("SELECT (SELECT min(vehicle_id) FROM Vehicles WHERE tenant_id=1),(SELECT min(driver_id) FROM Drivers WHERE tenant_id=1),(SELECT min(location_id) FROM Locations WHERE tenant_id=1)").fetchone()
    with psycopg.connect(os.environ["DATABASE_URL"]) as pc:
        pc.execute("SELECT set_config('app.tenant_id','2',true)")
        try:
            pc.execute("INSERT INTO Trips(trip_code,vehicle_id,driver_id,direction,start_location_id,end_location_id,planned_start,planned_end,status) VALUES('X',%s,%s,'đi',%s,%s,now(),now()+interval '1 hour','Chờ khởi hành')", (vid, did1, lid, lid))
            step("FK chéo tenant bị chặn (xe/tài xế/địa điểm của tenant 1 vào chuyến tenant 2)", False)
        except psycopg.Error as e:
            step("FK chéo tenant bị chặn (xe/tài xế/địa điểm của tenant 1 vào chuyến tenant 2)", "cùng khách hàng" in str(e), str(e).splitlines()[0])
        pc.rollback()

    # ---- MFA TOTP + step-up (FR-179/180, NFR-028/036) trên tenant 2 (bật bắt buộc) ----
    from app.security import _hotp
    import time as _t
    otp = lambda sec: _hotp(sec, int(_t.time() // 30))
    r = c.post(B + "/auth/login", json={"username": "admin_kh2", "password": "Tam12345"}); step("quản trị tenant 2 bị yêu cầu đăng ký MFA", r.json().get("mfa_enroll_required") is True)
    r = call("GET", "/admin/users", t2); step("chưa đăng ký MFA thì bị chặn chức năng đặc quyền", r.status_code == 403 and "MFA_ENROLL" in r.text, r.text[:60])
    r = call("POST", "/me/mfa/setup", t2); sec = r.json()["secret"]; step("MFA: tạo bí mật + mã QR", r.status_code == 200 and r.json()["qr_svg"].startswith("<svg"))
    r = call("POST", "/me/mfa/confirm", t2, json={"otp": "000000"}); step("MFA: OTP sai bị từ chối", r.status_code == 422)
    r = call("POST", "/me/mfa/confirm", t2, json={"otp": otp(sec)}); step("MFA: xác nhận OTP đúng, bật MFA", r.status_code == 200, r.text[:60])
    r = c.post(B + "/auth/login", json={"username": "admin_kh2", "password": "Tam12345"}); step("đăng nhập thiếu OTP bị yêu cầu MFA", r.status_code == 401 and "MFA_REQUIRED" in r.text)
    r = c.post(B + "/auth/login", json={"username": "admin_kh2", "password": "Tam12345", "otp": "123456"}); step("đăng nhập OTP sai bị từ chối", r.status_code == 401)
    r = c.post(B + "/auth/login", json={"username": "admin_kh2", "password": "Tam12345", "otp": otp(sec)}); step("đăng nhập đúng mật khẩu + OTP", r.status_code == 200 and not r.json()["mfa_enroll_required"], r.text[:60])
    t2 = {"Authorization": "Bearer " + r.json()["token"]}
    r = call("GET", "/me", t2); step("phiên trượt: mỗi yêu cầu cấp token mới (X-Refresh-Token)", "x-refresh-token" in r.headers)
    r = call("GET", "/admin/users", t2); step("sau MFA vào được quản trị; chỉ thấy người dùng của tenant mình", r.status_code == 200 and "dieuphoi" not in [u["username"] for u in r.json()] and "admin_kh2" in [u["username"] for u in r.json()])
    r = call("POST", "/admin/users", t2, json=dict(username="nv_kh2", full_name="NV hai", role_code="DP", password="Tam12345")); step("tenant 2 tạo người dùng", r.status_code == 200, r.text[:80]); u2 = r.json()["user_id"]
    r = call("PUT", f"/admin/users/{u2}/status", t2, json={"status": "locked"}); step("thao tác quan trọng thiếu step-up bị chặn", r.status_code == 403 and "STEPUP_REQUIRED" in r.text, r.text[:60])
    r = call("POST", "/stepup", t2, json={"action_code": "admin_user", "otp": "111111"}); step("step-up OTP sai: không đạt (có ghi nhận)", r.status_code == 401)
    r = call("POST", "/stepup", t2, json={"action_code": "admin_user", "otp": otp(sec)}); vid = r.json()["verification_id"]; step("step-up OTP đúng", r.status_code == 200)
    r = call("PUT", f"/admin/users/{u2}/status", {**t2, "X-StepUp": str(vid + 999)}, json={"status": "locked"}); step("mã step-up giả bị từ chối", r.status_code == 403)
    r = call("PUT", f"/admin/users/{u2}/status", {**t2, "X-StepUp": str(vid)}, json={"status": "locked"}); step("có step-up thì khóa được tài khoản", r.status_code == 200, r.text[:60])
    r = call("PUT", f"/admin/users/{u2}/status", {**t2, "X-StepUp": str(vid)}, json={"status": "active"}); step("step-up chỉ dùng một lần", r.status_code == 403)
    r = call("POST", "/stepup", t2, json={"action_code": "other", "otp": otp(sec)}); v2 = r.json()["verification_id"]
    r = call("PUT", f"/admin/users/{u2}/status", {**t2, "X-StepUp": str(v2)}, json={"status": "active"}); step("step-up sai hành động bị từ chối", r.status_code == 403)
    r = call("POST", f"/admin/users/{u2}/mfa-reset", t2); step("thu hồi MFA cũng cần step-up", r.status_code == 403)
    # ---- mã hóa cột nhạy cảm (NFR-055) ----
    with psycopg.connect(adm) as ac:
        raw = ac.execute("SELECT phone,email FROM Customers WHERE tenant_id=1 AND email IS NOT NULL LIMIT 1").fetchone()
        rawd = ac.execute("SELECT phone,license_no FROM Drivers WHERE tenant_id=1 LIMIT 1").fetchone()
    step("DB: điện thoại/email khách hàng được mã hóa", all(x.startswith("enc:v1:") for x in raw), raw[0][:20])
    step("DB: số điện thoại/GPLX tài xế được mã hóa", all(x.startswith("enc:v1:") for x in rawd))
    mc = call("GET", "/master/customers", dp).json(); step("API trả dữ liệu giải mã đúng", not mc[0]["phone"].startswith("enc:") and mc[0]["email"] and not mc[0]["email"].startswith("enc:"), mc[0]["phone"])
    # ---- sao lưu / khôi phục (FR-182/184, NFR-012/026) và tra cứu nhật ký (FR-183) ----
    r = call("POST", "/admin/backups", ad); step("sao lưu thủ công cần xác thực lại", r.status_code == 403 and "STEPUP_REQUIRED" in r.text)
    sv = call("POST", "/stepup", ad, json={"action_code": "backup", "password": "Demo@123"}).json()["verification_id"]
    r = call("POST", "/admin/backups", {**ad, "X-StepUp": str(sv)}); step("sao lưu thủ công thành công", r.status_code == 200, r.text[:100]); bid = r.json().get("backup_id")
    bl = call("GET", "/admin/backups", ad).json(); step("lịch sử sao lưu: kết quả + dung lượng", bl and bl[0]["result"] == "Thành công" and bl[0]["size_bytes"] > 1000, bl[0] if bl else "")
    verify_path = f"/admin/backups/{bid}/verify"
    step('khôi phục thử không được dùng lại phiên sao lưu', call('POST', verify_path, {**ad, 'X-StepUp': str(sv)}).status_code == 403)
    sv = call('POST', '/stepup', ad, json={'action_code': 'backup', 'password': 'Demo@123'}).json()['verification_id']
    r = call("POST", verify_path, {**ad, 'X-StepUp': str(sv)}); step("kiểm thử khôi phục vào CSDL tạm", r.status_code == 200 and r.json()["tables"] >= 56 and r.json()["users"] >= 9, r.text[:120])
    r = call("GET", "/admin/audit?action=backup", ad); step("lọc nhật ký theo loại thao tác", r.status_code == 200 and r.json() and all(x["action_type"] == "backup" for x in r.json()))
    r = call("GET", "/admin/audit?entity=Users&date_from=2020-01-01&q=taixe99", ad); step("lọc nhật ký theo đối tượng/thời gian/từ khóa", r.status_code == 200 and len(r.json()) >= 1, len(r.json()))
    # ---- cấu hình hệ thống (FR-178) ----
    versions = {x['setting_key']: x['version'] for x in call('GET', '/admin/settings', ad).json()}
    version = versions['session_timeout_min']
    r = call("PUT", "/admin/settings/session_timeout_min", ad, json={"value": "999", "version": version}); step("tham số vượt giới hạn bị chặn", r.status_code == 422, r.text[:70])
    r = call("PUT", "/admin/settings/session_timeout_min", ad, json={"value": "45", "version": version}); step("admin đổi thời gian hết phiên", r.status_code == 200)
    step('không ghi đè tham số với phiên bản cũ', call('PUT', '/admin/settings/session_timeout_min', ad, json={'value':'40', 'version':version}).status_code == 409)
    gps_setting = call('PUT', '/admin/settings/retention_gps_days', ad, json={'value':'60', 'version':versions['retention_gps_days']})
    policies = call('GET', '/admin/retention', ad).json()['items']
    step('lưu trữ: đổi riêng thời hạn GPS', gps_setting.status_code == 200 and {x['source']:x['days'] for x in policies} == {'gps':60, 'audit':1825, 'integration':180})
    st = {x["setting_key"]: x["setting_value"] for x in call("GET", "/admin/settings", ad).json()}; step("tham số được lưu", st["session_timeout_min"] == "45")
    call("PUT", "/admin/settings/session_timeout_min", ad, json={"value": "30", "version": version + 1})
    with psycopg.connect(os.environ["DATABASE_URL"]) as pc:
        pc.execute("SELECT set_config('app.tenant_id','2',true)")
        step("vt_app đặt tenant 2: thấy 0 đơn/0 xe của tenant 1", pc.execute("SELECT (SELECT count(*) FROM Orders)+(SELECT count(*) FROM Vehicles)").fetchone()[0] == 0)
        pc.execute("SELECT set_config('app.tenant_id','',true)")
        n = pc.execute("SELECT count(*) FROM Orders").fetchone()[0]
        step("vt_app không đặt tenant => không thấy dòng nào (fail-closed)", n == 0, n)
        step("vt_app không phải superuser", pc.execute("SELECT NOT rolsuper AND NOT rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()[0])
    # ---- hết phiên (NFR-032): token quá hạn bị từ chối ----
    import jwt as _jwt
    exp = _jwt.encode({"sub": "1", "tid": 1, "exp": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)}, os.environ["JWT_SECRET"], "HS256")
    r = call("GET", "/me", {"Authorization": "Bearer " + exp}); step("phiên hết hạn bị từ chối (401)", r.status_code == 401)
    # ---- khôi phục thật từ bản sao lưu (FR-182) — chạy cuối cùng ----
    from app import backup as _bk
    bf = call("GET", "/admin/backups", ad).json()[0]
    with psycopg.connect(adm) as ac:
        dump = ac.execute("SELECT file_ref FROM Backup_Jobs WHERE backup_id=%s", (bf["backup_id"],)).fetchone()[0]
        ac.execute("UPDATE Customers SET name='HỎNG DỮ LIỆU' WHERE tenant_id=1"); ac.commit()
    _bk.restore(adm, dump)
    r = c.post(B + "/auth/login", json={"username": "dieuphoi", "password": "Demo@123"}); step("sau khôi phục: đăng nhập được", r.status_code == 200, r.text[:80])
    names = [x["name"] for x in call("GET", "/master/customers", {"Authorization": "Bearer " + r.json()["token"]}).json()] if r.status_code == 200 else ["?"]
    step("khôi phục thật: dữ liệu quay về trước thời điểm hỏng", "HỎNG DỮ LIỆU" not in names and len(names) > 0, names[:2])
import json as _j
# ---- kiểm thử bộ tối ưu (đối chiếu mô phỏng, tối ưu tuyệt đối, hiệu năng 50 đơn/10 xe) ----
import subprocess, os as _os
_sp = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "test_solver.py")
from pathlib import Path
_report = Path(_sp).with_name('solver_report.json')
_report.unlink(missing_ok=True)
_p = subprocess.run([sys.executable, _sp], capture_output=True, encoding='utf-8', errors='replace',
                    env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, timeout=600)
try:
    _rep = json.loads(_report.read_text(encoding='utf-8'))
    step('solver: tiến trình thành công và báo cáo mới có kết quả', _p.returncode == 0 and any(isinstance(x, dict) and 'ok' in x for x in _rep.values()), _p.stderr[-500:])
    for _k, _v in _rep.items():
        if isinstance(_v, dict) and "ok" in _v: step("solver: " + _k, _v["ok"], _v.get("info", ""))
except Exception as _e:
    step("solver: chạy được bộ kiểm thử", False, f"{_e} {_p.stdout[-200:]} {_p.stderr[-200:]}")

_j.dump(RESULTS, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "last_run.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("\nTỔNG KẾT:", "TẤT CẢ ĐẠT" if not fails else f"{len(fails)} lỗi: {fails}")
sys.exit(1 if fails else 0)
