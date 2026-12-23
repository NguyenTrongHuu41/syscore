"""Vận hành: lịch tài xế, bảo dưỡng, GPS (API chuẩn + app tài xế), theo dõi trực tiếp, cảnh báo chậm/mất tín hiệu,
bằng chứng giao hàng, điều chỉnh kế hoạch khi đang chạy, lập lại kế hoạch theo sự kiện, danh sách sự cố."""
import base64, datetime as dt, hashlib, itertools, math, os, secrets, uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .core import TxRoute, get_conn, current_user, require, stepup, audit, setting, distance, set_status
from . import hos
from .logic import check_assignment

router = APIRouter(route_class=TxRoute)
UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(os.path.dirname(__file__), "..", "..", ".data", "uploads"))


def rows(conn, sql, params=()): return conn.execute(sql, params).fetchall()
def utcnow(): return dt.datetime.now(dt.timezone.utc)


def hav_km(a_lat, a_lon, b_lat, b_lon):
    p = math.pi / 180
    h = math.sin((b_lat - a_lat) * p / 2) ** 2 + math.cos(a_lat * p) * math.cos(b_lat * p) * math.sin((b_lon - a_lon) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


# ===================== lịch tài xế (FR-017/023) =====================
class ScheduleIn(BaseModel):
    date_from: dt.date; date_to: dt.date
    schedule_type: str = "Nghỉ"; shift: str = "FULL"


@router.get("/api/drivers/{did}/schedule")
def get_schedule(did: int, date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None, user=Depends(require("fleet")), conn=Depends(get_conn)):
    return rows(conn, "SELECT schedule_id,work_date,schedule_type,shift FROM Driver_Schedules WHERE driver_id=%s AND work_date BETWEEN %s AND %s ORDER BY work_date",
                (did, date_from or dt.date.today() - dt.timedelta(days=7), date_to or dt.date.today() + dt.timedelta(days=60)))


@router.post("/api/drivers/{did}/schedule")
def set_schedule(did: int, b: ScheduleIn, user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    if b.schedule_type not in ("Làm việc", "Nghỉ") or b.shift not in ("FULL", "AM", "PM", "NIGHT"): raise HTTPException(422, "Loại lịch/ca không hợp lệ")
    if b.date_to < b.date_from or (b.date_to - b.date_from).days > 90: raise HTTPException(422, "Khoảng ngày không hợp lệ (tối đa 90 ngày)")
    if not conn.execute("SELECT 1 FROM Drivers WHERE driver_id=%s", (did,)).fetchone(): raise HTTPException(404, "Không tìm thấy tài xế")
    if b.schedule_type == "Nghỉ":
        lo = dt.datetime.combine(b.date_from, dt.time(0), hos.LOCAL); hi = dt.datetime.combine(b.date_to + dt.timedelta(days=1), dt.time(0), hos.LOCAL)
        c = conn.execute("SELECT trip_code FROM Trips WHERE driver_id=%s AND status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Có sự cố') AND planned_end>%s AND planned_start<%s LIMIT 1", (did, lo, hi)).fetchone()
        if c: raise HTTPException(409, f"Tài xế đã có chuyến {c['trip_code']} trong thời gian nghỉ. Hãy đổi tài xế cho chuyến trước")
    d = b.date_from
    while d <= b.date_to:
        conn.execute("""WITH u AS (UPDATE Driver_Schedules SET schedule_type=%s WHERE driver_id=%s AND work_date=%s AND shift=%s RETURNING 1)
            INSERT INTO Driver_Schedules(driver_id,work_date,schedule_type,shift) SELECT %s,%s,%s,%s WHERE NOT EXISTS (SELECT 1 FROM u)""", (b.schedule_type, did, d, b.shift, did, d, b.schedule_type, b.shift))
        d += dt.timedelta(days=1)
    audit(conn, user["user_id"], "update", "Driver_Schedules", did, {"from": b.date_from, "to": b.date_to, "type": b.schedule_type})
    return {"ok": True}


@router.delete("/api/drivers/{did}/schedule/{sid}")
def del_schedule(did: int, sid: int, user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    if not conn.execute("DELETE FROM Driver_Schedules WHERE schedule_id=%s AND driver_id=%s RETURNING 1", (sid, did)).fetchone(): raise HTTPException(404, "Không tìm thấy")
    return {"ok": True}


# ===================== bảo dưỡng (FR-018/024) =====================
class MaintIn(BaseModel):
    maint_type: str; description: str = Field(min_length=3, max_length=500)
    start_at: dt.datetime; expected_return_at: Optional[dt.datetime] = None; next_maint_date: Optional[dt.date] = None


@router.get("/api/vehicles/{vid}/maintenance")
def list_maint(vid: int, user=Depends(require("fleet")), conn=Depends(get_conn)):
    return rows(conn, "SELECT * FROM Maintenance_Records WHERE vehicle_id=%s ORDER BY start_at DESC", (vid,))


@router.get("/api/maintenance/due")
def maint_due(days: int = 14, user=Depends(require("fleet")), conn=Depends(get_conn)):
    return rows(conn, """SELECT v.vehicle_id,v.vehicle_code,v.plate_no,max(m.next_maint_date) AS next_maint_date FROM Vehicles v JOIN Maintenance_Records m USING(vehicle_id)
                         GROUP BY v.vehicle_id,v.vehicle_code,v.plate_no HAVING max(m.next_maint_date)<=current_date+%s ORDER BY 4""", (days,))


@router.post("/api/vehicles/{vid}/maintenance")
def add_maint(vid: int, b: MaintIn, user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    if b.maint_type not in ("Bảo dưỡng định kỳ", "Sửa chữa"): raise HTTPException(422, "Loại không hợp lệ")
    st = b.start_at if b.start_at.tzinfo else b.start_at.replace(tzinfo=dt.timezone.utc)
    en = (b.expected_return_at if b.expected_return_at is None or b.expected_return_at.tzinfo else b.expected_return_at.replace(tzinfo=dt.timezone.utc))
    if en and en <= st: raise HTTPException(422, "Ngày dự kiến trả xe phải sau ngày bắt đầu")
    v = conn.execute("SELECT status FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (vid,)).fetchone()
    if not v: raise HTTPException(404, "Không tìm thấy xe")
    c = conn.execute("SELECT trip_code FROM Trips WHERE vehicle_id=%s AND status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Có sự cố') AND planned_end>%s AND planned_start<%s LIMIT 1", (vid, st, en or dt.datetime(9999, 1, 1, tzinfo=dt.timezone.utc))).fetchone()
    if c: raise HTTPException(409, f"Xe đang có chuyến {c['trip_code']} trong thời gian bảo dưỡng. Hãy đổi xe cho chuyến trước")
    r = conn.execute("INSERT INTO Maintenance_Records(vehicle_id,maint_type,description,start_at,expected_return_at,next_maint_date) VALUES(%s,%s,%s,%s,%s,%s) RETURNING maintenance_id",
                     (vid, b.maint_type, b.description, st, en, b.next_maint_date)).fetchone()
    if st <= utcnow() and v["status"] == "Sẵn sàng": conn.execute("UPDATE Vehicles SET status='Bảo dưỡng',updated_at=now() WHERE vehicle_id=%s", (vid,))
    audit(conn, user["user_id"], "create", "Maintenance_Records", r["maintenance_id"], {"vehicle": vid, "type": b.maint_type})
    return r


class MaintDone(BaseModel):
    result: Optional[str] = None; cost: Optional[float] = Field(None, ge=0)


@router.post("/api/maintenance/{mid}/complete")
def done_maint(mid: int, b: MaintDone, user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    m = conn.execute("UPDATE Maintenance_Records SET end_at=GREATEST(now(),start_at),result=%s,cost=%s WHERE maintenance_id=%s AND end_at IS NULL RETURNING vehicle_id", (b.result, b.cost, mid)).fetchone()
    if not m: raise HTTPException(404, "Không có lần bảo dưỡng đang mở")
    if not conn.execute("SELECT 1 FROM Maintenance_Records WHERE vehicle_id=%s AND end_at IS NULL AND start_at<=now()", (m["vehicle_id"],)).fetchone():
        conn.execute("UPDATE Vehicles SET status='Sẵn sàng',updated_at=now() WHERE vehicle_id=%s AND status='Bảo dưỡng'", (m["vehicle_id"],))
    audit(conn, user["user_id"], "update", "Maintenance_Records", mid, {"done": True}); return {"ok": True}


# ===================== GPS: thiết bị, khóa API, tiếp nhận =====================
class DeviceIn(BaseModel):
    vehicle_id: int; device_uid: str = Field(min_length=3, max_length=60); label: Optional[str] = None


@router.get("/api/admin/gps/devices")
def gps_devices(user=Depends(require("fleet")), conn=Depends(get_conn)):
    return rows(conn, "SELECT d.device_id,d.device_uid,d.label,d.is_active,v.vehicle_code,v.plate_no,(SELECT max(recorded_at) FROM Vehicle_Positions p WHERE p.vehicle_id=d.vehicle_id) AS last_seen FROM Gps_Devices d JOIN Vehicles v USING(vehicle_id) ORDER BY d.device_id")


@router.post("/api/admin/gps/devices")
def add_device(b: DeviceIn, user=Depends(require("fleet", "add")), conn=Depends(get_conn)):
    if not conn.execute("SELECT 1 FROM Vehicles WHERE vehicle_id=%s", (b.vehicle_id,)).fetchone(): raise HTTPException(404, "Không tìm thấy xe")
    r = conn.execute("INSERT INTO Gps_Devices(vehicle_id,device_uid,label) VALUES(%s,%s,%s) RETURNING device_id", (b.vehicle_id, b.device_uid.strip(), b.label)).fetchone()
    audit(conn, user["user_id"], "create", "Gps_Devices", r["device_id"], {"uid": b.device_uid}); return r


@router.get("/api/admin/gps/keys")
def gps_keys(user=Depends(require("admin")), conn=Depends(get_conn)):
    return rows(conn, "SELECT key_id,label,is_active,created_at,last_used_at FROM Api_Keys ORDER BY key_id DESC")


class KeyIn(BaseModel):
    label: str = Field(min_length=1, max_length=100)


@router.post("/api/admin/gps/keys")
def new_key(b: KeyIn, user=Depends(stepup("config", "admin", "edit")), conn=Depends(get_conn)):
    """Cấp khóa API cho nhà cung cấp GPS. Khóa chỉ hiển thị MỘT lần; hệ thống chỉ lưu giá trị băm SHA-256."""
    k = "vtk_" + secrets.token_urlsafe(30)
    r = conn.execute("INSERT INTO Api_Keys(key_hash,purpose,label) VALUES(%s,'GPS',%s) RETURNING key_id", (hashlib.sha256(k.encode()).hexdigest(), b.label)).fetchone()
    audit(conn, user["user_id"], "config", "Api_Keys", r["key_id"], {"label": b.label}); return {"key_id": r["key_id"], "api_key": k}


@router.delete("/api/admin/gps/keys/{kid}")
def revoke_key(kid: int, user=Depends(stepup("config", "admin", "edit")), conn=Depends(get_conn)):
    if not conn.execute("UPDATE Api_Keys SET is_active=false WHERE key_id=%s RETURNING 1", (kid,)).fetchone(): raise HTTPException(404, "Không tìm thấy")
    audit(conn, user["user_id"], "config", "Api_Keys", kid, {"revoked": True}); return {"ok": True}


def gps_auth(request: Request, conn=Depends(get_conn), x_api_key: str = Header(None), key: str = Query(None)):
    """Xác thực thiết bị/nhà cung cấp GPS bằng khóa API (header X-Api-Key hoặc tham số ?key=)."""
    k = x_api_key or key
    if not k: raise HTTPException(401, "Thiếu khóa API")
    h = hashlib.sha256(k.encode()).hexdigest()
    conn.execute("SELECT set_config('app.api_key_hash', %s, true)", (h,))
    r = conn.execute("SELECT key_id,tenant_id,is_active FROM Api_Keys WHERE key_hash=%s", (h,)).fetchone()
    if not r or not r["is_active"]: raise HTTPException(401, "Khóa API không hợp lệ hoặc đã thu hồi")
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(r["tenant_id"]),))
    conn.execute("UPDATE Api_Keys SET last_used_at=now() WHERE key_id=%s", (r["key_id"],))
    return r


def store_positions(conn, items, source="Thực tế", vehicle_id=None):
    """items: [{device_uid|vehicle_id, lat, lon, speed_kmh, ts}] -> (đã nhận, danh sách bị từ chối)"""
    bad, pending = [], {}
    uids = list({item['device_uid'] for item in items if item.get('device_uid')})
    cache = {r['device_uid']: r['vehicle_id'] for r in conn.execute(
        'SELECT device_uid,vehicle_id FROM Gps_Devices WHERE is_active AND device_uid=ANY(%s)', (uids,))} if uids else {}
    for i, it in enumerate(items):
        try:
            lat, lon = float(it["lat"]), float(it["lon"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180): raise ValueError("toạ độ ngoài phạm vi")
            sp = it.get("speed_kmh"); sp = None if sp is None else float(sp)
            if sp is not None and not 0 <= sp <= 200: raise ValueError("tốc độ vô lý")
            ts = it.get("ts")
            ts = utcnow() if ts is None else (dt.datetime.fromtimestamp(float(ts), dt.timezone.utc) if isinstance(ts, (int, float)) or str(ts).replace(".", "").isdigit() else dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")))
            if ts.tzinfo is None: ts = ts.replace(tzinfo=dt.timezone.utc)
            if ts > utcnow() + dt.timedelta(minutes=5): raise ValueError("thời điểm ở tương lai")
            vid = vehicle_id or cache.get(it.get('device_uid'))
            if vid is None: raise ValueError('Thiết bị chưa đăng ký hoặc đã khóa')
            key = (vid, ts.astimezone(dt.timezone.utc))
            if key in pending: raise ValueError('Trùng xe và thời điểm GPS')
            pending[key] = (i, round(lat, 6), round(lon, 6), sp)
        except (OverflowError, OSError):
            bad.append({'index': i, 'error': 'Thời điểm GPS ngoài phạm vi'})
        except (KeyError, ValueError, TypeError) as e:
            bad.append({"index": i, "error": str(e)})
    if not pending: return 0, bad
    columns = [list(col) for col in zip(*(key + data[1:] for key, data in pending.items()))]
    inserted = conn.execute("""
        INSERT INTO Vehicle_Positions(vehicle_id,trip_id,latitude,longitude,speed_kmh,recorded_at,data_source)
        SELECT p.vid,t.trip_id,p.lat,p.lon,p.speed,p.ts,%s
        FROM unnest(%s::bigint[],%s::timestamptz[],%s::float8[],%s::float8[],%s::float8[]) p(vid,ts,lat,lon,speed)
        LEFT JOIN LATERAL (SELECT trip_id FROM Trips WHERE vehicle_id=p.vid AND actual_start<=p.ts
            AND actual_end IS NULL AND status IN ('Đang vận chuyển','Có sự cố','Tạm dừng')
            ORDER BY actual_start DESC LIMIT 1) t ON true
        ORDER BY p.vid,p.ts ON CONFLICT (vehicle_id,recorded_at) DO NOTHING RETURNING vehicle_id,recorded_at
        """, [source, *columns]).fetchall()
    for row in inserted:
        pending.pop((row['vehicle_id'], row['recorded_at']))
    bad.extend({'index': data[0], 'error': 'Trùng xe và thời điểm GPS'} for data in pending.values())
    return len(inserted), sorted(bad, key=lambda e: e['index'])

def log_integration(conn, op, ok, err=None, ms=0):
    conn.execute("INSERT INTO Integration_Logs(service_name,operation,requested_at,duration_ms,result,error_message) VALUES('GPS',%s,now(),%s,%s,%s)", (op, ms, "Thành công" if ok else "Thất bại", None if ok else (err or "lỗi")[:480]))


class PosIn(BaseModel):
    device_uid: str; lat: float; lon: float; speed_kmh: Optional[float] = None; ts: Optional[str] = None


class IngestIn(BaseModel):
    positions: List[PosIn] = Field(min_length=1, max_length=500)


@router.post("/api/gps/ingest")
def gps_ingest(b: IngestIn, auth=Depends(gps_auth), conn=Depends(get_conn)):
    """Điểm tiếp nhận JSON chuẩn cho nhà cung cấp GPS (tối đa 500 điểm/lần)."""
    ok, bad = store_positions(conn, [p.model_dump() for p in b.positions])
    log_integration(conn, "ingest", not bad or ok > 0, f"{len(bad)} điểm bị từ chối" if bad else None)
    return {"accepted": ok, "rejected": bad}


@router.get("/api/gps/osmand")
def gps_osmand(id: str, lat: float, lon: float, timestamp: Optional[float] = None, speed: Optional[float] = None, auth=Depends(gps_auth), conn=Depends(get_conn)):
    """Giao thức OsmAnd/Traccar (nhiều thiết bị GPS và ứng dụng hỗ trợ): ?id=&lat=&lon=&timestamp=&speed=(hải lý/giờ)&key=."""
    ok, bad = store_positions(conn, [{"device_uid": id, "lat": lat, "lon": lon, "ts": timestamp, "speed_kmh": None if speed is None else speed * 1.852}])
    log_integration(conn, "osmand", not bad, bad[0]["error"] if bad else None)
    if bad: raise HTTPException(422, bad[0]["error"])
    return {"accepted": ok}


class DriverLoc(BaseModel):
    lat: float; lon: float; speed_kmh: Optional[float] = None


@router.post("/api/driver/location")
def driver_location(b: DriverLoc, user=Depends(require("driver_ops", "edit")), conn=Depends(get_conn)):
    """Ứng dụng tài xế gửi vị trí của điện thoại cho chuyến đang chạy."""
    t = conn.execute("SELECT t.vehicle_id FROM Trips t JOIN Drivers d USING(driver_id) WHERE d.user_id=%s AND t.status='Đang vận chuyển' LIMIT 1", (user["user_id"],)).fetchone()
    if not t: raise HTTPException(409, "Bạn chưa có chuyến đang chạy")
    ok, bad = store_positions(conn, [{"lat": b.lat, "lon": b.lon, "speed_kmh": b.speed_kmh}], vehicle_id=t["vehicle_id"])
    if bad: raise HTTPException(422, bad[0]["error"])
    return {"accepted": ok}


@router.post("/api/gps/simulate/{tid}")
def gps_simulate(tid: int, progress: float = Query(0.5, ge=0, le=1), user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    """Giả lập vị trí xe trên đường thẳng giữa các điểm dừng của kế hoạch (phục vụ trình diễn/kiểm thử). Đánh dấu nguồn 'Giả lập'."""
    if os.getenv('APP_ENV', '').strip().lower() == 'production':
        raise HTTPException(403, 'Không tạo vị trí GPS giả lập trên môi trường vận hành')
    t = conn.execute("SELECT vehicle_id,status FROM Trips WHERE trip_id=%s", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    pts = rows(conn, "SELECT l.latitude AS la,l.longitude AS lo FROM Trip_Stops s JOIN Locations l USING(location_id) WHERE s.trip_id=%s ORDER BY s.sequence_no", (tid,))
    pts = [(float(p["la"]), float(p["lo"])) for p in pts]
    if len(pts) < 2: raise HTTPException(422, "Chuyến chưa đủ điểm dừng")
    seg = [hav_km(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1)]; tot = sum(seg) or 1; target = progress * tot; acc = 0
    for i, s in enumerate(seg):
        if acc + s >= target or i == len(seg) - 1:
            f = 0 if s == 0 else min(1, (target - acc) / s); la = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f; lo = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f; break
        acc += s
    ok, bad = store_positions(conn, [{"lat": la, "lon": lo, "speed_kmh": 45}], source="Giả lập", vehicle_id=t["vehicle_id"])
    return {"lat": la, "lon": lo, "accepted": ok}


# ===================== theo dõi trực tiếp =====================
@router.get("/api/fleet/live")
def fleet_live(user=Depends(require("trips")), conn=Depends(get_conn)):
    """Vị trí mới nhất của các xe đang chạy. Lưu ý: kết quả lập kế hoạch + vị trí báo về, không phải điều phối thời gian thực (NFR-058)."""
    stale = setting(conn, "gps_stale_min", 10)
    r = rows(conn, """SELECT t.trip_id,t.trip_code,t.status,v.vehicle_code,v.plate_no,d.full_name AS driver_name,p.latitude,p.longitude,p.speed_kmh,p.recorded_at,p.data_source,
        (SELECT min(s.planned_arrival) FROM Trip_Stops s WHERE s.trip_id=t.trip_id AND s.actual_departure IS NULL AND s.stop_type<>'Xuất phát') AS next_planned_arrival
        FROM Trips t JOIN Vehicles v USING(vehicle_id) JOIN Drivers d USING(driver_id)
        LEFT JOIN LATERAL (SELECT * FROM Vehicle_Positions x WHERE x.trip_id=t.trip_id ORDER BY recorded_at DESC LIMIT 1) p ON true
        WHERE t.status IN ('Đang vận chuyển','Tạm dừng','Có sự cố') ORDER BY t.trip_code""")
    now = utcnow()
    for x in r:
        x["has_position"] = x["recorded_at"] is not None
        x["stale"] = x["recorded_at"] is None or (now - x["recorded_at"]).total_seconds() > stale * 60
    return r


@router.get("/api/trips/{tid}/track")
def trip_track(tid: int, user=Depends(require("trips")), conn=Depends(get_conn)):
    return rows(conn, "SELECT latitude,longitude,speed_kmh,recorded_at,data_source FROM Vehicle_Positions WHERE trip_id=%s ORDER BY recorded_at LIMIT 3000", (tid,))


# ===================== giám sát chậm trễ / mất GPS (FR-135..137,145) =====================
def run_monitor(conn):
    """Quét các chuyến đang chạy của tenant hiện tại: dự báo ETA điểm dừng kế tiếp, sinh cảnh báo chậm / mất tín hiệu GPS,
    và đề xuất lập lại kế hoạch khi đã chậm (FR-088/089)."""
    thr = setting(conn, "delay_threshold_min", 15); stale = setting(conn, "gps_stale_min", 10); spd = setting(conn, "avg_speed_kmh", 45)
    now = utcnow(); out = {"delay": 0, "gps": 0, "replan": 0}
    for t in rows(conn, "SELECT trip_id,vehicle_id FROM Trips WHERE status='Đang vận chuyển'"):
        pos = conn.execute("SELECT latitude,longitude,recorded_at FROM Vehicle_Positions WHERE trip_id=%s AND data_source<>'Giả lập' ORDER BY recorded_at DESC LIMIT 1", (t["trip_id"],)).fetchone()
        if not pos or (now - pos["recorded_at"]).total_seconds() > stale * 60:
            _alert(conn, t["trip_id"], None, "Mất GPS", int(((now - pos["recorded_at"]).total_seconds() // 60) if pos else 0)); out["gps"] += 1
            continue
        nx = conn.execute("""SELECT s.stop_id,s.order_id,s.stop_type,s.planned_arrival,l.latitude,l.longitude FROM Trip_Stops s JOIN Locations l USING(location_id)
                             WHERE s.trip_id=%s AND s.actual_departure IS NULL AND s.stop_type<>'Xuất phát' AND (s.result IS NULL) ORDER BY s.sequence_no LIMIT 1""", (t["trip_id"],)).fetchone()
        if not nx: continue
        km = hav_km(float(pos["latitude"]), float(pos["longitude"]), float(nx["latitude"]), float(nx["longitude"])) * 1.35
        eta = max(now, pos["recorded_at"]) + dt.timedelta(minutes=km / spd * 60)
        late = int((eta - nx["planned_arrival"]).total_seconds() // 60)
        if late >= thr:
            typ = "Đã chậm" if now > nx["planned_arrival"] + dt.timedelta(minutes=thr) else "Nguy cơ chậm"
            _alert(conn, t["trip_id"], nx["order_id"], typ, late); out["delay"] += 1
            if typ == "Đã chậm" and not conn.execute("SELECT 1 FROM Trip_Plan_Changes WHERE trip_id=%s AND status='Chờ duyệt'", (t["trip_id"],)).fetchone():
                if propose_replan(conn, t["trip_id"], None, "Tự động: chuyến đã chậm"): out["replan"] += 1
    return out


def _alert(conn, trip_id, order_id, typ, minutes):
    ex = conn.execute("SELECT alert_id FROM Alerts WHERE trip_id=%s AND alert_type=%s AND order_id IS NOT DISTINCT FROM %s AND status<>'Đã xử lý'", (trip_id, typ, order_id)).fetchone()
    if ex: conn.execute("UPDATE Alerts SET delay_minutes=%s WHERE alert_id=%s", (max(0, minutes), ex["alert_id"]))
    else: conn.execute("INSERT INTO Alerts(trip_id,order_id,alert_type,delay_minutes,created_at,status) VALUES(%s,%s,%s,%s,now(),'Mới')", (trip_id, order_id, typ, max(0, minutes)))


@router.post("/api/monitor/run")
def monitor_run(user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    return run_monitor(conn)


@router.get("/api/alerts")
def list_alerts(status: Optional[str] = None, user=Depends(require("trips")), conn=Depends(get_conn)):
    return rows(conn, """SELECT a.alert_id,a.alert_type,a.delay_minutes,a.created_at,a.status,t.trip_id,t.trip_code,o.order_code,v.plate_no FROM Alerts a JOIN Trips t USING(trip_id) JOIN Vehicles v USING(vehicle_id)
                         LEFT JOIN Orders o ON o.order_id=a.order_id WHERE (%s::text IS NULL OR a.status=%s) ORDER BY a.status='Đã xử lý', a.created_at DESC LIMIT 200""", (status, status))


class AckIn(BaseModel):
    status: str


@router.put("/api/alerts/{aid}")
def ack_alert(aid: int, b: AckIn, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    if b.status not in ("Đã xem", "Đã xử lý"): raise HTTPException(422, "Trạng thái không hợp lệ")
    if not conn.execute("UPDATE Alerts SET status=%s,acknowledged_by=%s,acknowledged_at=now() WHERE alert_id=%s RETURNING 1", (b.status, user["user_id"], aid)).fetchone(): raise HTTPException(404, "Không tìm thấy cảnh báo")
    return {"ok": True}


# ===================== lập lại kế hoạch theo sự kiện + điều chỉnh khi đang chạy (FR-042/088/089/125) =====================
def _remaining(conn, tid):
    return rows(conn, """SELECT s.stop_id,s.order_id,s.stop_type,s.location_id,s.sequence_no,s.planned_arrival,o.pickup_to,o.delivery_to,o.pickup_from,o.delivery_from,
                         COALESCE(CASE s.stop_type WHEN 'Lấy hàng' THEN o.pickup_service_min ELSE o.delivery_service_min END,15) AS svc
                         FROM Trip_Stops s LEFT JOIN Orders o USING(order_id) WHERE s.trip_id=%s AND s.stop_type IN ('Lấy hàng','Giao hàng') AND s.result IS NULL ORDER BY s.sequence_no""", (tid,))


def _eval_order(conn, start_loc, t0, stops, order):
    """(phút trễ tổng, km, lịch) khi đi qua `order` (danh sách chỉ số) từ vị trí/thời điểm xuất phát."""
    cur, t, late, km, sched = start_loc, t0, 0, 0.0, []
    for i in order:
        s = stops[i]; d, m = distance(conn, cur, s["location_id"]); km += d
        arr = t + dt.timedelta(minutes=m)
        win_from = s["pickup_from"] if s["stop_type"] == "Lấy hàng" else s["delivery_from"]
        win_to = s["pickup_to"] if s["stop_type"] == "Lấy hàng" else s["delivery_to"]
        if win_from and arr < win_from: arr = win_from
        if win_to and arr > win_to: late += int((arr - win_to).total_seconds() // 60)
        dep = arr + dt.timedelta(minutes=s["svc"]); sched.append((s["stop_id"], arr, dep)); cur, t = s["location_id"], dep
    return late, km, sched


def propose_replan(conn, tid, user_id, reason):
    """Tìm thứ tự điểm dừng còn lại tốt hơn (ít trễ, ngắn hơn). Có cải thiện → tạo đề xuất chờ duyệt. Không → giữ kế hoạch (phương án dự phòng)."""
    stops = _remaining(conn, tid)
    if len(stops) < 2 or len(stops) > 6: return None
    last = conn.execute("SELECT location_id FROM Trip_Stops WHERE trip_id=%s AND (actual_departure IS NOT NULL OR result IS NOT NULL) ORDER BY sequence_no DESC LIMIT 1", (tid,)).fetchone()
    start = last["location_id"] if last else stops[0]["location_id"]
    cur_order = list(range(len(stops)))
    base = _eval_order(conn, start, utcnow(), stops, cur_order)
    best = (base[0], base[1], cur_order)
    for perm in itertools.permutations(cur_order):
        seen, ok = set(), True
        pending_pick = {s["order_id"] for s in stops if s["stop_type"] == "Lấy hàng"}
        for i in perm:
            s = stops[i]
            if s["stop_type"] == "Lấy hàng": seen.add(s["order_id"])
            elif s["order_id"] in pending_pick and s["order_id"] not in seen: ok = False; break
        if not ok: continue
        e = _eval_order(conn, start, utcnow(), stops, perm)
        if (e[0], e[1]) < (best[0], best[1] - 0.5): best = (e[0], e[1], list(perm))
    if best[2] == cur_order: return None
    new_ids = [stops[i]["stop_id"] for i in best[2]]
    r = conn.execute("""INSERT INTO Trip_Plan_Changes(trip_id,change_type,old_value,new_value,reason,status,changed_by,changed_at)
                        VALUES(%s,'Thứ tự điểm dừng',%s,%s,%s,'Chờ duyệt',%s,now()) RETURNING change_id""",
                     (tid, ",".join(str(s["stop_id"]) for s in stops), ",".join(map(str, new_ids)),
                      f"{reason}. Trễ {base[0]}→{best[0]} phút, quãng đường {base[1]:.0f}→{best[1]:.0f} km", user_id or _sys_user(conn))).fetchone()
    return r["change_id"]


def _sys_user(conn):
    return conn.execute("SELECT user_id FROM Users WHERE status='active' ORDER BY user_id LIMIT 1").fetchone()["user_id"]


@router.post("/api/trips/{tid}/replan")
def replan(tid: int, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    if not conn.execute("SELECT 1 FROM Trips WHERE trip_id=%s AND status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Có sự cố')", (tid,)).fetchone(): raise HTTPException(409, "Chuyến không còn ở trạng thái điều chỉnh được")
    cid = propose_replan(conn, tid, user["user_id"], "Lập lại kế hoạch theo yêu cầu")
    return {"proposed": bool(cid), "change_id": cid, "message": "Đã tạo đề xuất chờ duyệt" if cid else "Kế hoạch hiện tại đã là tốt nhất — giữ nguyên (phương án dự phòng)"}


class ChangeIn(BaseModel):
    change_type: str; reason: str = Field(min_length=3, max_length=255)
    stop_id: Optional[int] = None; new_arrival: Optional[dt.datetime] = None
    stop_order: Optional[List[int]] = None; driver_id: Optional[int] = None; vehicle_id: Optional[int] = None


@router.get("/api/trips/{tid}/changes")
def list_changes(tid: int, user=Depends(require("trips")), conn=Depends(get_conn)):
    return rows(conn, "SELECT c.*,u.full_name AS changed_by_name FROM Trip_Plan_Changes c JOIN Users u ON u.user_id=c.changed_by WHERE trip_id=%s ORDER BY change_id DESC", (tid,))


@router.post("/api/trips/{tid}/changes")
def propose_change(tid: int, b: ChangeIn, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    t = conn.execute("SELECT * FROM Trips WHERE trip_id=%s FOR UPDATE", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    if t["status"] not in ("Chờ khởi hành", "Đang vận chuyển", "Tạm dừng", "Có sự cố"): raise HTTPException(409, "Chuyến đã kết thúc, không điều chỉnh được")
    if b.change_type == "Thời gian giao":
        if not b.stop_id or not b.new_arrival: raise HTTPException(422, "Cần điểm dừng và giờ đến mới")
        s = conn.execute("SELECT planned_arrival,result FROM Trip_Stops WHERE stop_id=%s AND trip_id=%s", (b.stop_id, tid)).fetchone()
        if not s or s["result"]: raise HTTPException(422, "Điểm dừng không hợp lệ hoặc đã hoàn thành")
        old, new = s["planned_arrival"].isoformat(), (b.new_arrival if b.new_arrival.tzinfo else b.new_arrival.replace(tzinfo=dt.timezone.utc)).isoformat()
    elif b.change_type == "Thứ tự điểm dừng":
        cur = [s["stop_id"] for s in _remaining(conn, tid)]
        if not b.stop_order or sorted(b.stop_order) != sorted(cur): raise HTTPException(422, "Danh sách điểm dừng phải gồm đúng các điểm còn lại của chuyến")
        old, new = ",".join(map(str, cur)), ",".join(map(str, b.stop_order))
    elif b.change_type == "Xe/tài xế":
        if not (b.driver_id or b.vehicle_id): raise HTTPException(422, "Cần tài xế hoặc xe mới")
        old, new = f"xe={t['vehicle_id']};tx={t['driver_id']}", f"xe={b.vehicle_id or t['vehicle_id']};tx={b.driver_id or t['driver_id']}"
    else: raise HTTPException(422, "Loại điều chỉnh không hỗ trợ")
    r = conn.execute("INSERT INTO Trip_Plan_Changes(trip_id,stop_id,change_type,old_value,new_value,reason,status,changed_by,changed_at) VALUES(%s,%s,%s,%s,%s,%s,'Chờ duyệt',%s,now()) RETURNING change_id",
                     (tid, b.stop_id, b.change_type, old, new, b.reason, user["user_id"])).fetchone()
    audit(conn, user["user_id"], "create", "Trip_Plan_Changes", r["change_id"], {"type": b.change_type}); return r


def _reschedule(conn, tid, order_ids):
    stops = {s["stop_id"]: s for s in _remaining(conn, tid)}
    seq = [stops[i] for i in order_ids]
    last = conn.execute("SELECT location_id FROM Trip_Stops WHERE trip_id=%s AND (actual_departure IS NOT NULL OR result IS NOT NULL) ORDER BY sequence_no DESC LIMIT 1", (tid,)).fetchone()
    trip = conn.execute("SELECT start_location_id,planned_start FROM Trips WHERE trip_id=%s", (tid,)).fetchone()
    start = last["location_id"] if last else trip["start_location_id"]
    active_order_ids = {r['order_id'] for r in conn.execute("SELECT order_id FROM Trip_Orders WHERE trip_id=%s AND is_active", (tid,)).fetchall()}
    pending = {s['order_id'] for s in seq if s['stop_type'] == 'Lấy hàng'}
    for s in seq:
        if s['stop_type'] == 'Lấy hàng':
            pending.discard(s['order_id'])
        elif s['order_id'] in pending:
            raise HTTPException(422, 'Phải lấy hàng trước khi giao cùng đơn')
    if any(s['order_id'] not in active_order_ids for s in seq):
        raise HTTPException(409, 'Điểm dừng không còn thuộc đơn đang hoạt động của chuyến')
    _, _, sched = _eval_order(conn, start, max(utcnow(), trip['planned_start']), seq, list(range(len(seq))))
    slots = sorted(s['sequence_no'] for s in seq)
    # Temporarily move only pending stops above every occupied slot, including the terminal.
    conn.execute('''UPDATE Trip_Stops SET sequence_no=sequence_no +
        (SELECT max(sequence_no) FROM Trip_Stops WHERE trip_id=%s)
        WHERE trip_id=%s AND stop_id=ANY(%s)''', (tid, tid, order_ids))
    for slot, (sid, arr, dep) in zip(slots, sched, strict=True):
        conn.execute("UPDATE Trip_Stops SET sequence_no=%s,planned_arrival=%s,planned_departure=%s WHERE stop_id=%s", (slot, arr, dep, sid))


@router.post("/api/changes/{cid}/approve")
def approve_change(cid: int, user=Depends(stepup("approve_change", "trips", "approve")), conn=Depends(get_conn)):
    c = conn.execute("SELECT * FROM Trip_Plan_Changes WHERE change_id=%s FOR UPDATE", (cid,)).fetchone()
    if not c: raise HTTPException(404, "Không tìm thấy đề xuất")
    if c["status"] != "Chờ duyệt": raise HTTPException(409, "Đề xuất đã được xử lý")
    t = conn.execute("SELECT * FROM Trips WHERE trip_id=%s FOR UPDATE", (c["trip_id"],)).fetchone()
    if c["change_type"] == "Thời gian giao":
        new = dt.datetime.fromisoformat(c["new_value"])
        conn.execute("UPDATE Trip_Stops SET planned_arrival=%s,planned_departure=GREATEST(%s,COALESCE(planned_departure,%s)) WHERE stop_id=%s", (new, new, new, c["stop_id"]))
    elif c["change_type"] == "Thứ tự điểm dừng":
        ids = [int(x) for x in c["new_value"].split(",")]
        if sorted(ids) != sorted(s["stop_id"] for s in _remaining(conn, c["trip_id"])): raise HTTPException(409, "Điểm dừng đã thay đổi kể từ khi đề xuất; hãy lập lại đề xuất")
        _reschedule(conn, c["trip_id"], ids)
    elif c["change_type"] == "Xe/tài xế":
        kv = dict(x.split("=") for x in c["new_value"].split(";")); nv, nd = int(kv["xe"]), int(kv["tx"])
        if t["status"] != "Chờ khởi hành" and nv != t["vehicle_id"]: raise HTTPException(409, "Chỉ đổi xe khi chuyến chưa khởi hành")
        veh = conn.execute("SELECT * FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (nv,)).fetchone()
        drv = conn.execute("SELECT * FROM Drivers WHERE driver_id=%s FOR UPDATE", (nd,)).fetchone()
        if not veh or not drv: raise HTTPException(409, "Xe hoặc tài xế không còn tồn tại")
        orders = rows(conn, "SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Cargo_Types ct USING(cargo_type_id) JOIN Trip_Orders x ON x.order_id=o.order_id WHERE x.trip_id=%s AND x.is_active", (c["trip_id"],))
        if nv != t["vehicle_id"] or nd != t["driver_id"]:
            if t['status'] != 'Chờ khởi hành' and nd != t['driver_id']:
                raise HTTPException(409, 'Chỉ được đổi tài xế trước khi chuyến khởi hành')
            check_assignment(conn, veh, drv, orders, (t['planned_start'], t['planned_end']), current_trip=t)
            if nd != t["driver_id"]: hos.enforce(conn, nd, t["planned_start"], t["planned_end"], exclude_trip=t["trip_id"])
            conn.execute("UPDATE Trips SET vehicle_id=%s,driver_id=%s,updated_at=now(),version=version+1 WHERE trip_id=%s", (nv, nd, c["trip_id"]))
    conn.execute("UPDATE Trip_Plan_Changes SET status='Đã duyệt',approved_by=%s,approved_at=now() WHERE change_id=%s", (user["user_id"], cid))
    audit(conn, user["user_id"], "approve", "Trip_Plan_Changes", cid, {"type": c["change_type"]}); return {"ok": True}


@router.post("/api/changes/{cid}/reject")
def reject_change(cid: int, user=Depends(stepup("approve_change", "trips", "approve")), conn=Depends(get_conn)):
    if not conn.execute("UPDATE Trip_Plan_Changes SET status='Từ chối',approved_by=%s,approved_at=now() WHERE change_id=%s AND status='Chờ duyệt' RETURNING 1", (user["user_id"], cid)).fetchone(): raise HTTPException(409, "Không tìm thấy đề xuất đang chờ")
    return {"ok": True}


# ===================== bằng chứng giao hàng (FR-124) =====================
class DocIn(BaseModel):
    doc_type: str; file_name: str = Field(min_length=1, max_length=200)
    data_base64: str; confirmed_by_name: Optional[str] = Field(None, max_length=100)


_MAGIC = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"%PDF": ".pdf"}


@router.post("/api/stops/{sid}/documents")
def upload_doc(sid: int, b: DocIn, user=Depends(require("driver_ops", "edit")), conn=Depends(get_conn)):
    s = conn.execute("""SELECT s.stop_id,s.order_id,d.user_id FROM Trip_Stops s JOIN Trips t USING(trip_id) JOIN Drivers d ON d.driver_id=t.driver_id WHERE s.stop_id=%s""", (sid,)).fetchone()
    if not s or not s["order_id"]: raise HTTPException(404, "Không tìm thấy điểm dừng giao/lấy hàng")
    if s["user_id"] != user["user_id"]: raise HTTPException(403, "Đây không phải chuyến của bạn")
    if b.doc_type not in ("Hình ảnh", "Biên bản", "Xác nhận"): raise HTTPException(422, "Loại chứng từ không hợp lệ")
    raw = b.data_base64.split(",", 1)[-1]
    try: data = base64.b64decode(raw, validate=True)
    except Exception: raise HTTPException(422, "Dữ liệu tệp không hợp lệ")
    if len(data) > 5 * 1024 * 1024: raise HTTPException(413, "Tệp quá lớn (tối đa 5 MB)")
    ext = next((e for m, e in _MAGIC.items() if data.startswith(m)), None)
    if not ext: raise HTTPException(415, "Chỉ nhận ảnh PNG/JPG hoặc PDF")
    tid = conn.execute("SELECT current_setting('app.tenant_id', true) AS t").fetchone()["t"]
    folder = os.path.join(UPLOAD_DIR, tid, str(s["order_id"])); os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, uuid.uuid4().hex + ext); open(path, "wb").write(data)
    r = conn.execute("""INSERT INTO Delivery_Documents(order_id,stop_id,doc_type,file_name,file_path,confirmed_by_name,confirmed_at,uploaded_by,uploaded_at)
                        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,now()) RETURNING doc_id""", (s["order_id"], sid, b.doc_type, os.path.basename(b.file_name), path, b.confirmed_by_name, utcnow() if b.confirmed_by_name else None, user["user_id"])).fetchone()
    audit(conn, user["user_id"], "create", "Delivery_Documents", r["doc_id"], {"order": s["order_id"], "type": b.doc_type}); return r


@router.get("/api/orders/{oid}/documents")
def order_docs(oid: int, user=Depends(current_user), conn=Depends(get_conn)):
    if user["role_code"] == "TX" and not conn.execute("SELECT 1 FROM Trip_Orders x JOIN Trips t USING(trip_id) JOIN Drivers d USING(driver_id) WHERE x.order_id=%s AND d.user_id=%s", (oid, user["user_id"])).fetchone(): raise HTTPException(403, "Không có quyền")
    if user["role_code"] != "TX" and not conn.execute("SELECT 1 FROM Role_Permissions WHERE role_id=%s AND function_code IN ('orders','trips') AND can_view", (user["role_id"],)).fetchone(): raise HTTPException(403, "Không có quyền")
    return rows(conn, "SELECT doc_id,stop_id,doc_type,file_name,confirmed_by_name,confirmed_at,uploaded_at FROM Delivery_Documents WHERE order_id=%s ORDER BY doc_id", (oid,))


@router.get("/api/documents/{did}/file")
def doc_file(did: int, user=Depends(current_user), conn=Depends(get_conn)):
    d = conn.execute("SELECT order_id,file_path,file_name FROM Delivery_Documents WHERE doc_id=%s", (did,)).fetchone()
    if not d or not os.path.exists(d["file_path"]): raise HTTPException(404, "Không tìm thấy tệp")
    order_docs(d["order_id"], user, conn)   # dùng lại kiểm tra quyền
    return FileResponse(d["file_path"], filename=d["file_name"])


# ===================== danh sách sự cố (FR-144) =====================
@router.get("/api/incidents")
def list_incidents(status: Optional[str] = None, incident_type: Optional[str] = None, date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None,
                   user=Depends(require("trips")), conn=Depends(get_conn)):
    w, p = [], []
    if status: w.append("i.status=%s"); p.append(status)
    if incident_type: w.append("i.incident_type=%s"); p.append(incident_type)
    if date_from: w.append("i.occurred_at>=%s"); p.append(date_from)
    if date_to: w.append("i.occurred_at<%s"); p.append(date_to + dt.timedelta(days=1))
    return rows(conn, """SELECT i.incident_id,i.incident_type,i.occurred_at,i.description,i.status,t.trip_code,t.trip_id,u.full_name AS reported_by,
        (SELECT count(*) FROM Incident_Actions a WHERE a.incident_id=i.incident_id) AS actions FROM Incidents i JOIN Trips t USING(trip_id) JOIN Users u ON u.user_id=i.reported_by"""
                + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY i.status='Đã xử lý', i.occurred_at DESC LIMIT 300", p)


class ActionIn(BaseModel):
    action_text: str = Field(min_length=3, max_length=500); outcome: Optional[str] = Field(None, max_length=255)


@router.post("/api/incidents/{iid}/actions")
def incident_action(iid: int, b: ActionIn, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    i = conn.execute("UPDATE Incidents SET status=CASE WHEN status='Mới' THEN 'Đang xử lý' ELSE status END WHERE incident_id=%s RETURNING status", (iid,)).fetchone()
    if not i: raise HTTPException(404, "Không tìm thấy sự cố")
    r = conn.execute("INSERT INTO Incident_Actions(incident_id,action_at,performed_by,action_text,outcome) VALUES(%s,now(),%s,%s,%s) RETURNING action_id", (iid, user["user_id"], b.action_text, b.outcome)).fetchone()
    return r


@router.get("/api/incidents/{iid}/actions")
def incident_actions(iid: int, user=Depends(require("trips")), conn=Depends(get_conn)):
    return rows(conn, "SELECT a.action_id,a.action_at,a.action_text,a.outcome,u.full_name FROM Incident_Actions a JOIN Users u ON u.user_id=a.performed_by WHERE incident_id=%s ORDER BY action_id", (iid,))


def monitor_scheduler(admin_dsn, poll_default=60):
    """Luồng nền: định kỳ chạy giám sát cho từng tenant đang hoạt động (chu kỳ theo monitor_interval_sec)."""
    import threading, time, psycopg
    from psycopg.rows import dict_row

    def loop():
        while True:
            wait = poll_default
            try:
                with psycopg.connect(admin_dsn, row_factory=dict_row) as c:
                    for t in c.execute("SELECT tenant_id FROM Tenants WHERE status='active'").fetchall():
                        c.execute("SELECT set_config('app.tenant_id',%s,true)", (str(t["tenant_id"]),))
                        wait = min(wait, setting(c, "monitor_interval_sec", poll_default))
                        run_monitor(c); c.commit()
            except Exception:
                pass
            time.sleep(max(15, wait))
    threading.Thread(target=loop, daemon=True).start()
