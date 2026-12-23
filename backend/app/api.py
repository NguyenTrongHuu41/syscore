import datetime as dt, json, psycopg
from fastapi.responses import JSONResponse
from typing import Optional, List
from fastapi import FastAPI, Depends, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from .core import *
from .core import _msg
from .logic import *
from .core import stepup
from .security import *
from fastapi import Request, Header, Response

app = FastAPI(title="Hệ thống quản lý vận tải và tối ưu khai thác chiều về", version="1.0")
app.router.route_class = TxRoute
from .ops import router as ops_router
app.include_router(ops_router)
from .retention import router as retention_router
app.include_router(retention_router)
from .finance import router as finance_router
from .reports import router as reports_router
app.include_router(finance_router)
app.include_router(reports_router)
from .orders_ext import router as orders_ext_router, insert_order
app.include_router(orders_ext_router)
from .paging import run_paged


@app.exception_handler(psycopg.errors.DataError)
async def data_handler(request, exc):
    return JSONResponse({"detail": "Dữ liệu không hợp lệ: " + str(exc).splitlines()[0][:150]}, status_code=422)


@app.exception_handler(psycopg.errors.IntegrityError)
async def integrity_handler(request, exc):
    return JSONResponse({"detail": _msg(exc)}, status_code=409)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def rows(conn, sql, params=()):
    return conn.execute(sql, params).fetchall()


# ===================== xác thực =====================
class Login(BaseModel):
    username: str
    password: str
    otp: Optional[str] = None


@app.middleware("http")
async def sliding_session(request, call_next):
    resp = await call_next(request)
    t = getattr(request.state, "new_token", None)
    if t and resp.status_code < 400: resp.headers["X-Refresh-Token"] = t
    return resp


@app.post("/api/auth/login")
def login(b: Login, conn=Depends(get_conn)):
    conn.execute("SELECT set_config('app.login_user', %s, true)", (b.username.strip(),))
    u = conn.execute("SELECT u.*,r.role_code,r.role_name,r.requires_mfa FROM Users u JOIN Roles r USING(role_id) WHERE username=%s FOR UPDATE OF u", (b.username.strip(),)).fetchone()
    bad = HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    if not u: raise bad
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(u["tenant_id"]),))
    if conn.execute("SELECT status FROM Tenants WHERE tenant_id=%s", (u["tenant_id"],)).fetchone()["status"] != "active":
        raise HTTPException(403, "Khách hàng (tenant) đang bị tạm ngưng")
    now_ = dt.datetime.now(dt.timezone.utc)
    if u["locked_until"] and u["locked_until"] > now_:
        raise HTTPException(423, f"Tài khoản tạm khóa đến {u['locked_until'].astimezone().strftime('%H:%M %d/%m')}")
    if u["status"] != "active": raise HTTPException(403, "Tài khoản đã bị vô hiệu hóa")
    if not check_pw(b.password, u["password_hash"]):
        n = (u["failed_login_count"] or 0) + 1
        mx, lock = setting(conn, "max_failed_logins", 5), setting(conn, "lockout_min", 15)
        conn.execute("UPDATE Users SET failed_login_count=%s,locked_until=%s WHERE user_id=%s", (n, now_ + dt.timedelta(minutes=lock) if n >= mx else None, u["user_id"]))
        conn.commit()
        raise bad
    if u["mfa_enabled"]:
        _, sec = user_secret(conn, u["user_id"])
        if not b.otp:
            raise HTTPException(401, "MFA_REQUIRED")
        if not sec or not totp_ok(sec, b.otp):
            n = (u["failed_login_count"] or 0) + 1
            mx, lock = setting(conn, "max_failed_logins", 5), setting(conn, "lockout_min", 15)
            conn.execute("UPDATE Users SET failed_login_count=%s,locked_until=%s WHERE user_id=%s", (n, now_ + dt.timedelta(minutes=lock) if n >= mx else None, u["user_id"]))
            conn.commit()
            raise HTTPException(401, "Mã OTP không đúng")
        conn.execute("UPDATE User_Mfa_Factors SET last_used_at=now() WHERE user_id=%s AND is_active", (u["user_id"],))
    conn.execute("UPDATE Users SET failed_login_count=0,locked_until=NULL,last_login_at=now() WHERE user_id=%s", (u["user_id"],))
    audit(conn, u["user_id"], "login", "Users", u["user_id"])
    pending = bool(u["requires_mfa"] and not u["mfa_enabled"] and setting(conn, "mfa_enforce", 0))
    return {"token": make_token(u, setting(conn, "session_timeout_min", 30)), "mfa_enroll_required": pending, "user": {"user_id": u["user_id"], "username": u["username"], "full_name": u["full_name"], "role_code": u["role_code"], "role_name": u["role_name"], "must_change_password": u["must_change_password"]}}


@app.get("/api/me")
def me(user=Depends(current_user), conn=Depends(get_conn)):
    perms = rows(conn, "SELECT function_code,can_view,can_add,can_edit,can_delete,can_approve,can_export FROM Role_Permissions WHERE role_id=%s", (user["role_id"],))
    user.pop("requires_mfa", None)
    return {**user, "permissions": {p["function_code"]: p for p in perms}}


# ===================== danh mục =====================
@app.get("/api/lookups")
def lookups(user=Depends(current_user), conn=Depends(get_conn)):
    cust = [] if user.get("role_code") == "TX" else dec_rows(rows(conn, "SELECT customer_id,name,phone,address FROM Customers WHERE is_active ORDER BY name"), "phone")
    return {"customers": cust,
            "locations": rows(conn, "SELECT location_id,address,province,location_type,latitude,longitude FROM Locations WHERE is_active ORDER BY province,address"),
            "license_classes": rows(conn, "SELECT license_class,description FROM License_Classes ORDER BY rank_no"),
            "roles": rows(conn, "SELECT role_code,role_name FROM Roles ORDER BY role_id"),
            "cargo_types": rows(conn, "SELECT cargo_type_id,code,name,required_capability_code FROM Cargo_Types ORDER BY name"),
            "vehicle_types": rows(conn, "SELECT vehicle_type_id,code,name FROM Vehicle_Types ORDER BY name")}


class LocationIn(BaseModel):
    address: str = Field(min_length=1, max_length=255); province: Optional[str] = None; latitude: Optional[float] = Field(None, ge=-90, le=90); longitude: Optional[float] = Field(None, ge=-180, le=180)
    location_type: str = "Khách hàng"; customer_id: Optional[int] = None


@app.post("/api/locations")
def add_location(b: LocationIn, user=Depends(require("orders", "add")), conn=Depends(get_conn)):
    from . import geo
    addr, la, lo, prov, warn = geo.normalize(b.address), b.latitude, b.longitude, b.province, []
    if (la is None) != (lo is None): raise HTTPException(422, "Phải nhập đủ cả vĩ độ và kinh độ")
    if la is None:
        g = geo.geocode(conn, addr, b.province, user["user_id"])
        if not g["ok"]: raise HTTPException(422, "Không xác định được tọa độ: " + "; ".join(g["warnings"]))
        la, lo, warn = g["latitude"], g["longitude"], g["warnings"]; prov = prov or g["province"]
    prov = prov or geo.find_province(addr)
    if not prov: raise HTTPException(422, "Thiếu tỉnh/thành")
    r = conn.execute("INSERT INTO Locations(address,province,location_type,customer_id,latitude,longitude) VALUES(%s,%s,%s,%s,%s,%s) RETURNING location_id",
                     (addr, prov, b.location_type, b.customer_id, la, lo)).fetchone()
    audit(conn, user["user_id"], "create", "Locations", r["location_id"], {**b.model_dump(), "address": addr, "latitude": la, "longitude": lo})
    return {**r, "latitude": la, "longitude": lo, "province": prov, "warnings": warn}


class CustomerIn(BaseModel):
    name: str; phone: str; address: str; customer_type: str = "Doanh nghiệp"; email: Optional[str] = None; tax_code: Optional[str] = None


@app.post("/api/customers")
def add_customer(b: CustomerIn, user=Depends(require("orders", "add")), conn=Depends(get_conn)):
    r = conn.execute("INSERT INTO Customers(name,customer_type,phone,email,address,tax_code,created_at) VALUES(%s,%s,%s,%s,%s,%s,now()) RETURNING customer_id",
                     (b.name, b.customer_type, enc(b.phone), enc(b.email), b.address, b.tax_code)).fetchone()
    audit(conn, user["user_id"], "create", "Customers", r["customer_id"], b.model_dump())
    return r


# ===================== đơn hàng =====================
ORDER_SELECT = """SELECT o.order_id,o.order_code,o.status,o.cargo_name,o.quantity,o.weight_kg,o.volume_m3,o.freight_price,o.other_revenue,o.priority,
  o.parent_order_id,o.original_weight_kg,(SELECT child.order_id FROM Orders child WHERE child.parent_order_id=o.order_id) AS remainder_order_id,
  o.pickup_from,o.pickup_to,o.delivery_from,o.delivery_to,o.received_at,o.note,o.source_channel,o.version,o.preferred_vehicle_type_id,o.storage_condition,o.is_fragile,o.handling_requirements,o.special_requirements,o.data_source,
  (SELECT vt.name FROM Vehicle_Types vt WHERE vt.vehicle_type_id=o.preferred_vehicle_type_id) AS preferred_vehicle_type,o.customer_id,o.cargo_type_id,o.pickup_location_id,o.delivery_location_id,
  c.name AS customer_name,ct.name AS cargo_type,
  pl.address AS pickup_address,pl.province AS pickup_province,pl.latitude AS pickup_lat,pl.longitude AS pickup_lng,
  dl.address AS delivery_address,dl.province AS delivery_province,dl.latitude AS delivery_lat,dl.longitude AS delivery_lng,
  (SELECT t.trip_code FROM Trip_Orders x JOIN Trips t USING(trip_id) WHERE x.order_id=o.order_id AND x.is_active LIMIT 1) AS trip_code,
  (SELECT t.trip_id FROM Trip_Orders x JOIN Trips t USING(trip_id) WHERE x.order_id=o.order_id AND x.is_active LIMIT 1) AS trip_id
  FROM Orders o JOIN Customers c USING(customer_id) JOIN Cargo_Types ct USING(cargo_type_id)
  JOIN Locations pl ON pl.location_id=o.pickup_location_id JOIN Locations dl ON dl.location_id=o.delivery_location_id"""


ORDER_FROM = """FROM Orders o JOIN Customers c USING(customer_id) JOIN Cargo_Types ct USING(cargo_type_id)
  JOIN Locations pl ON pl.location_id=o.pickup_location_id JOIN Locations dl ON dl.location_id=o.delivery_location_id"""
ORDER_SORT = {"order_code": "o.order_code", "customer": "c.name", "cargo": "o.cargo_name", "weight": "o.weight_kg", "freight": "o.freight_price", "status": "o.status",
              "received_at": "o.received_at", "pickup_from": "o.pickup_from", "priority": "o.priority", "pickup_province": "pl.province", "delivery_province": "dl.province"}


@app.get("/api/orders")
def list_orders(status: Optional[str] = None, q: Optional[str] = None, customer_id: Optional[int] = None, priority: Optional[int] = None,
                date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None,
                page: Optional[int] = None, page_size: int = 25, sort_by: Optional[str] = None, sort_dir: str = "desc",
                user=Depends(require("orders")), conn=Depends(get_conn)):
    """Không có `page` -> mảng (tối đa 300, dùng cho các màn lập kế hoạch). Có `page` -> {items,total,page,pages} có phân trang + sắp xếp (NFR-018/019)."""
    w, p = "WHERE true", []
    if status: w += " AND o.status=%s"; p.append(status)
    if q: w += " AND (o.order_code ILIKE %s OR c.name ILIKE %s OR o.cargo_name ILIKE %s)"; p += [f"%{q}%"] * 3
    if customer_id: w += " AND o.customer_id=%s"; p.append(customer_id)
    if priority: w += " AND o.priority=%s"; p.append(priority)
    if date_from: w += " AND o.received_at>=%s"; p.append(date_from)
    if date_to: w += " AND o.received_at<%s"; p.append(date_to + dt.timedelta(days=1))
    if page is None:
        return rows(conn, f"{ORDER_SELECT} {w} ORDER BY o.received_at DESC, o.order_id DESC LIMIT 300", p)
    if not q and (sort_by or 'received_at') == 'received_at':
        from .paging import page_args
        page_args(page, page_size, sort_dir)
        direction = 'DESC' if sort_dir == 'desc' else 'ASC'
        order = f'o.received_at {direction} NULLS LAST, o.order_id {direction}'
        total = conn.execute(f'SELECT count(*) AS n FROM Orders o {w}', p).fetchone()['n']
        items = rows(conn, f'''WITH page_ids AS MATERIALIZED (
            SELECT o.order_id FROM Orders o {w} ORDER BY {order} LIMIT %s OFFSET %s)
            {ORDER_SELECT} JOIN page_ids ids ON ids.order_id=o.order_id ORDER BY {order}''',
            [*p, page_size, (page - 1) * page_size])
        return dict(items=items, total=total, page=page, page_size=page_size,
                    pages=max(1, -(-total // page_size)), sort_by='received_at', sort_dir=sort_dir)
    return run_paged(conn, ORDER_SELECT, "SELECT count(*) AS n " + ORDER_FROM, w, p, sort_by, sort_dir, ORDER_SORT, "received_at", "o.order_id", page, page_size)


@app.get("/api/orders/{oid}")
def get_order(oid: int, user=Depends(require("orders")), conn=Depends(get_conn)):
    o = conn.execute(ORDER_SELECT + " WHERE o.order_id=%s", (oid,)).fetchone()
    if not o: raise HTTPException(404, "Không tìm thấy đơn hàng")
    o["history"] = rows(conn, "SELECT h.old_status,h.new_status,h.changed_at,h.reason,u.full_name AS changed_by FROM Order_Status_Changes h LEFT JOIN Users u ON u.user_id=h.changed_by WHERE order_id=%s ORDER BY changed_at,history_id", (oid,))
    return o


VN_TZ = dt.timezone(dt.timedelta(hours=7))


def aware(v):
    """Giờ không kèm múi giờ được hiểu là giờ Việt Nam (UTC+7); luôn trả về giá trị có múi giờ (BE-15)."""
    return v.replace(tzinfo=VN_TZ) if isinstance(v, dt.datetime) and v.tzinfo is None else v


class OrderIn(BaseModel):
    customer_id: int; cargo_type_id: int; cargo_name: str = Field(min_length=1, max_length=150)
    quantity: int = Field(gt=0); weight_kg: float = Field(gt=0); volume_m3: float = Field(gt=0)
    pickup_location_id: int; delivery_location_id: int
    pickup_from: dt.datetime; pickup_to: dt.datetime; delivery_from: dt.datetime; delivery_to: dt.datetime
    freight_price: float = Field(gt=0); priority: int = Field(3, ge=1, le=5)
    source_channel: str = "Điện thoại"; note: Optional[str] = Field(None, max_length=500)
    preferred_vehicle_type_id: Optional[int] = None; storage_condition: str = "Thường"; is_fragile: bool = False
    handling_requirements: Optional[str] = Field(None, max_length=255); special_requirements: Optional[str] = Field(None, max_length=500)

    @field_validator("pickup_from", "pickup_to", "delivery_from", "delivery_to")
    @classmethod
    def _tz(cls, v): return aware(v)


@app.post("/api/orders")
def create_order(b: OrderIn, user=Depends(require("orders", "add")), conn=Depends(get_conn)):
    return insert_order(conn, user, b.model_dump())


class Reason(BaseModel):
    reason: str = Field(min_length=3)


@app.post("/api/orders/{oid}/cancel")
def cancel_order(oid: int, b: Reason, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    o = conn.execute("SELECT status FROM Orders WHERE order_id=%s", (oid,)).fetchone()
    if not o: raise HTTPException(404, "Không tìm thấy đơn hàng")
    if conn.execute("SELECT 1 FROM Trip_Orders WHERE order_id=%s AND is_active", (oid,)).fetchone():
        raise HTTPException(409, "Đơn đang thuộc một chuyến. Hãy gỡ khỏi chuyến hoặc hủy chuyến trước")
    set_status(conn, "order", oid, "Đã hủy", user["user_id"], b.reason)
    audit(conn, user["user_id"], "status_change", "Orders", oid, {"new": "Đã hủy", "reason": b.reason})
    return {"ok": True}


# ===================== đội xe =====================
@app.get("/api/vehicles")
def vehicles(user=Depends(require("fleet")), conn=Depends(get_conn)):
    return rows(conn, """SELECT v.*,t.name AS vehicle_type,t.min_license_class,
       coalesce((SELECT string_agg(c.name,', ') FROM Vehicle_Capabilities vc JOIN Capabilities c USING(capability_code) WHERE vc.vehicle_id=v.vehicle_id),'') AS capabilities
       FROM Vehicles v JOIN Vehicle_Types t USING(vehicle_type_id) ORDER BY vehicle_code""")


@app.get("/api/drivers")
def drivers(user=Depends(require("fleet")), conn=Depends(get_conn)):
    return dec_rows(rows(conn, "SELECT driver_id,driver_code,full_name,phone,license_class,license_expiry,status,user_id,version FROM Drivers ORDER BY driver_code"), "phone")


@app.get("/api/fleet/available")
def available(user=Depends(require("trips")), conn=Depends(get_conn)):
    return {"vehicles": rows(conn, """SELECT v.vehicle_id,v.vehicle_code,v.plate_no,v.max_payload_kg,v.cargo_volume_m3,v.status,t.name AS vehicle_type,
            coalesce((SELECT string_agg(vc.capability_code,',') FROM Vehicle_Capabilities vc WHERE vc.vehicle_id=v.vehicle_id),'') AS caps
            FROM Vehicles v JOIN Vehicle_Types t USING(vehicle_type_id) WHERE v.status='Sẵn sàng' ORDER BY vehicle_code"""),
            "drivers": rows(conn, "SELECT driver_id,driver_code,full_name,license_class,status FROM Drivers WHERE status='Sẵn sàng' ORDER BY driver_code")}


# ===================== chuyến =====================
TRIP_SELECT = """SELECT t.trip_id,t.trip_code,t.direction,t.status,t.planned_start,t.planned_end,t.actual_start,t.actual_end,t.residual_weight_kg,t.residual_volume_m3,
  t.empty_return_km,t.outbound_trip_id,t.version,v.vehicle_code,v.plate_no,d.full_name AS driver_name,d.driver_id,
  sl.address AS start_address,sl.province AS start_province,el.address AS end_address,el.province AS end_province,
  (SELECT count(*) FROM Trip_Orders x WHERE x.trip_id=t.trip_id AND x.is_active) AS order_count,
  (SELECT trip_code FROM Trips o WHERE o.trip_id=t.outbound_trip_id) AS outbound_code
  FROM Trips t JOIN Vehicles v USING(vehicle_id) JOIN Drivers d USING(driver_id)
  JOIN Locations sl ON sl.location_id=t.start_location_id JOIN Locations el ON el.location_id=t.end_location_id"""


TRIP_FROM = """FROM Trips t JOIN Vehicles v USING(vehicle_id) JOIN Drivers d USING(driver_id)
  JOIN Locations sl ON sl.location_id=t.start_location_id JOIN Locations el ON el.location_id=t.end_location_id"""
TRIP_SORT = {"trip_code": "t.trip_code", "planned_start": "t.planned_start", "status": "t.status", "vehicle": "v.vehicle_code", "driver": "d.full_name", "direction": "t.direction"}


@app.get("/api/trips")
def list_trips(status: Optional[str] = None, direction: Optional[str] = None, q: Optional[str] = None, page: Optional[int] = None, page_size: int = 25,
               sort_by: Optional[str] = None, sort_dir: str = "desc", user=Depends(require("trips")), conn=Depends(get_conn)):
    w, p = "WHERE true", []
    if status: w += " AND t.status=%s"; p.append(status)
    if direction: w += " AND t.direction=%s"; p.append(direction)
    if q: w += " AND (t.trip_code ILIKE %s OR v.vehicle_code ILIKE %s OR v.plate_no ILIKE %s OR d.full_name ILIKE %s)"; p += [f"%{q}%"] * 4
    if page is None: return rows(conn, f"{TRIP_SELECT} {w} ORDER BY t.planned_start DESC, t.trip_id DESC LIMIT 200", p)
    return run_paged(conn, TRIP_SELECT, "SELECT count(*) AS n " + TRIP_FROM, w, p, sort_by, sort_dir, TRIP_SORT, "planned_start", "t.trip_id", page, page_size)


def trip_detail(conn, tid):
    t = conn.execute(TRIP_SELECT + " WHERE t.trip_id=%s", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    t["stops"] = rows(conn, """SELECT s.stop_id,s.sequence_no,s.stop_type,s.order_id,o.order_code,s.planned_arrival,s.planned_departure,s.actual_arrival,s.actual_departure,
        s.result,s.fail_reason,s.delivered_weight_kg,s.picked_weight_kg,l.address,l.province,l.latitude,l.longitude,l.contact_name,l.contact_phone,o.cargo_name,o.weight_kg,o.quantity,o.original_weight_kg
        FROM Trip_Stops s JOIN Locations l USING(location_id) LEFT JOIN Orders o USING(order_id) WHERE s.trip_id=%s ORDER BY s.sequence_no""", (tid,))
    t["orders"] = rows(conn, ORDER_SELECT.replace("SELECT o.order_id", "SELECT x.load_status,x.is_active,x.removed_reason,x.actual_revenue,o.order_id", 1)
                       .replace("FROM Orders o", "FROM Trip_Orders x JOIN Orders o ON o.order_id=x.order_id", 1) + " WHERE x.trip_id=%s ORDER BY o.order_code", (tid,))
    t["history"] = rows(conn, "SELECT h.old_status,h.new_status,h.changed_at,h.reason,u.full_name AS changed_by FROM Trip_Status_Changes h LEFT JOIN Users u ON u.user_id=h.changed_by WHERE trip_id=%s ORDER BY changed_at,history_id", (tid,))
    t["economics"] = rows(conn, "SELECT nature,revenue,total_cost,contribution_profit,calculated_at FROM Economic_Results WHERE trip_id=%s ORDER BY nature", (tid,))
    t["costs"] = rows(conn, "SELECT c.nature,k.code,k.name,c.amount FROM Costs c JOIN Cost_Categories k USING(category_id) WHERE trip_id=%s ORDER BY c.nature,k.code", (tid,))
    t["incidents"] = rows(conn, "SELECT incident_id,incident_type,occurred_at,description,status FROM Incidents WHERE trip_id=%s ORDER BY occurred_at DESC", (tid,))
    t["route"] = conn.execute("SELECT route_id,total_distance_km,total_duration_min FROM Routes WHERE trip_id=%s AND route_type='Kế hoạch'", (tid,)).fetchone()
    t["backhaul"] = conn.execute("""SELECT o.result_id,o.incremental_profit,o.empty_km_saved,tt.trip_code AS backhaul_code,tt.trip_id AS backhaul_trip_id
        FROM Result_Vehicles rv JOIN Optimization_Results o USING(result_id) JOIN Planning_Runs r ON r.run_id=o.run_id JOIN Trips tt ON tt.trip_id=rv.backhaul_trip_id
        WHERE r.base_trip_id=%s AND o.status='Đã xác nhận'""", (tid,)).fetchone()
    return t


@app.get("/api/trips/{tid}")
def get_trip(tid: int, user=Depends(current_user), conn=Depends(get_conn)):
    if user["role_code"] == "TX":
        ok = conn.execute("SELECT 1 FROM Trips t JOIN Drivers d USING(driver_id) WHERE t.trip_id=%s AND d.user_id=%s", (tid, user["user_id"])).fetchone()
        if not ok: raise HTTPException(403, "Bạn chỉ được xem chuyến của mình")
    else:
        r = conn.execute("SELECT can_view FROM Role_Permissions WHERE role_id=%s AND function_code='trips'", (user["role_id"],)).fetchone()
        if not r or not r["can_view"]: raise HTTPException(403, "Không có quyền xem chuyến")
    return trip_detail(conn, tid)


class TripIn(BaseModel):
    vehicle_id: int; driver_id: int; order_ids: List[int] = Field(min_length=1, max_length=8)
    start_location_id: int; end_location_id: Optional[int] = None
    planned_start: dt.datetime


@app.post("/api/trips")
def create_trip(b: TripIn, user=Depends(require("trips", "add")), conn=Depends(get_conn)):
    if len(b.order_ids) != len(set(b.order_ids)):
        raise HTTPException(422, 'Danh sách lập chuyến có đơn hàng trùng lặp')
    veh = conn.execute("SELECT * FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (b.vehicle_id,)).fetchone()
    drv = conn.execute("SELECT * FROM Drivers WHERE driver_id=%s FOR UPDATE", (b.driver_id,)).fetchone()
    if not veh or not drv: raise HTTPException(404, "Không tìm thấy xe hoặc tài xế")
    orders = rows(conn, "SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Cargo_Types ct USING(cargo_type_id) WHERE order_id = ANY(%s) ORDER BY o.order_id FOR UPDATE OF o", (sorted(set(b.order_ids)),))
    if len(orders) != len(set(b.order_ids)): raise HTTPException(404, "Có đơn hàng không tồn tại")
    for o in orders:
        if o["status"] != "Chờ phân công": raise HTTPException(409, f"Đơn {o['order_code']} đang '{o['status']}', chỉ đơn 'Chờ phân công' mới lập chuyến được")
    ps = b.planned_start if b.planned_start.tzinfo else b.planned_start.replace(tzinfo=hos.LOCAL)
    minimum = tuple(max(float(o[k]) for o in orders) for k in ('weight_kg', 'volume_m3'))
    check_assignment(conn, veh, drv, orders, (ps, ps + dt.timedelta(hours=1)), peak=minimum)
    end = b.end_location_id or max(orders, key=lambda o: (o['delivery_to'], o['order_id']))['delivery_location_id']
    capacity = (float(veh['max_payload_kg']), float(veh['cargo_volume_m3']))
    seq = best_sequence(conn, b.start_location_id, orders, ps, end_loc=end, capacity=capacity)
    if not seq: raise HTTPException(422, "Chưa tìm được tuyến thỏa tải trọng, thể tích và khung giờ lấy/giao. Hãy đổi xe, giờ xuất phát hoặc bỏ bớt đơn")
    tid, code = persist_trip(conn, user, veh, drv, "đi", None, b.start_location_id, end, orders, seq, ps, ["Đã phân công", "Chờ lấy hàng"])
    return {"trip_id": tid, "trip_code": code, "km": seq["km"]}


RUNNING = ("Đang vận chuyển", "Tạm dừng", "Có sự cố")


def busy_elsewhere(conn, tid, vehicle_id, driver_id):
    """Chuyến khác đã xuất phát (chưa kết thúc) đang giữ xe hoặc tài xế."""
    return conn.execute("""SELECT trip_code FROM Trips WHERE trip_id<>%s AND actual_start IS NOT NULL AND status = ANY(%s)
                           AND (vehicle_id=%s OR driver_id=%s) LIMIT 1""", (tid, list(RUNNING), vehicle_id, driver_id)).fetchone()


def release_resources(conn, tid, t):
    """Chỉ trả xe/tài xế về 'Sẵn sàng' khi không còn chuyến khác đang chạy (BE-02)."""
    for tbl, col, val in (("Vehicles", "vehicle_id", t["vehicle_id"]), ("Drivers", "driver_id", t["driver_id"])):
        if not conn.execute(f"SELECT 1 FROM Trips WHERE trip_id<>%s AND actual_start IS NOT NULL AND status = ANY(%s) AND {col}=%s", (tid, list(RUNNING), val)).fetchone():
            conn.execute(f"UPDATE {tbl} SET status='Sẵn sàng',updated_at=now() WHERE {col}=%s AND status='Đang chạy'", (val,))


@app.post("/api/trips/{tid}/start")
def start_trip(tid: int, user=Depends(require("driver_ops", "edit")), conn=Depends(get_conn)):
    t = conn.execute("SELECT t.*,d.user_id AS driver_user FROM Trips t JOIN Drivers d USING(driver_id) WHERE trip_id=%s FOR UPDATE OF t", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    if t["driver_user"] != user["user_id"]: raise HTTPException(403, "Đây không phải chuyến của bạn")
    if t["status"] not in ("Chờ khởi hành", "Tạm dừng", "Có sự cố") or t["actual_start"] or t["actual_end"]:
        raise HTTPException(409, "Chuyến đã khởi hành hoặc không thể xuất phát")
    ensure_incidents_resolved(conn, tid)
    # Serialize competing departures even when only one resource is shared.
    conn.execute("SELECT vehicle_id FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (t["vehicle_id"],))
    conn.execute("SELECT driver_id FROM Drivers WHERE driver_id=%s FOR UPDATE", (t["driver_id"],))
    b = busy_elsewhere(conn, tid, t["vehicle_id"], t["driver_id"])
    if b: raise HTTPException(409, f"Xe hoặc tài xế đang thực hiện chuyến {b['trip_code']}, hãy kết thúc chuyến đó trước")
    start_at = dt.datetime.now(dt.timezone.utc)
    planned_duration = max(dt.timedelta(minutes=5), t["planned_end"] - t["planned_start"])
    completed_stop = conn.execute("SELECT actual_departure FROM Trip_Stops WHERE trip_id=%s AND actual_departure IS NOT NULL ORDER BY sequence_no DESC LIMIT 1", (tid,)).fetchone()
    if completed_stop:
        start_at = max(start_at, completed_stop['actual_departure'])
    projected_end = start_at + planned_duration
    veh = conn.execute("SELECT * FROM Vehicles WHERE vehicle_id=%s", (t["vehicle_id"],)).fetchone()
    drv = conn.execute("SELECT * FROM Drivers WHERE driver_id=%s", (t["driver_id"],)).fetchone()
    order_rows = rows(conn, "SELECT o.*,ct.required_capability_code AS cargo_cap FROM Orders o JOIN Trip_Orders x USING(order_id) JOIN Cargo_Types ct USING(cargo_type_id) WHERE x.trip_id=%s AND x.is_active", (tid,))
    order_by_id = {o['order_id']: o for o in order_rows}
    route = rows(conn, "SELECT order_id,stop_type,location_id FROM Trip_Stops WHERE trip_id=%s AND stop_type IN ('Lấy hàng','Giao hàng') AND result IS NULL ORDER BY sequence_no", (tid,))
    peak = peak_load([(s['stop_type'], order_by_id[s['order_id']]) for s in route if s['order_id'] in order_by_id])
    if not veh or not drv: raise HTTPException(409, "Phương tiện hoặc tài xế không còn khả dụng")
    check_assignment(conn, veh, drv, order_rows, (start_at, projected_end), peak=peak, current_trip=t,
                     start_location_id=route[0]['location_id'] if route else t['start_location_id'],
                     end_location_id=t['end_location_id'])
    rests = rows(conn, "SELECT rest_start,rest_end FROM Trip_Rests WHERE trip_id=%s", (tid,))
    hos.enforce(conn, t["driver_id"], start_at, projected_end, exclude_trip=tid, rests=[(r['rest_start'],r['rest_end']) for r in rests if r['rest_start'] >= start_at])
    if t["direction"] == "về":
        o = conn.execute("SELECT trip_code,status FROM Trips WHERE trip_id=%s", (t["outbound_trip_id"],)).fetchone()
        if o and o["status"] != "Hoàn thành": raise HTTPException(409, f"Chuyến đi {o['trip_code']} chưa hoàn thành ('{o['status']}'), chưa thể xuất phát chiều về")
    departure = conn.execute("""UPDATE Trip_Stops SET actual_arrival=now(),actual_departure=now()
        WHERE trip_id=%s AND stop_type='Xuất phát' AND actual_departure IS NULL""", (tid,))
    if departure.rowcount != 1: raise HTTPException(409, "Điểm xuất phát không hợp lệ")
    set_status(conn, "trip", tid, "Đang vận chuyển", user["user_id"], "Tài xế xác nhận xuất phát")
    for r in rows(conn, "SELECT order_id FROM Trip_Orders WHERE trip_id=%s AND is_active", (tid,)):
        set_status(conn, "order", r["order_id"], "Đang lấy hàng", user["user_id"])
    conn.execute("UPDATE Vehicles SET status='Đang chạy',updated_at=now() WHERE vehicle_id=%s", (t["vehicle_id"],))
    conn.execute("UPDATE Drivers SET status='Đang chạy',updated_at=now() WHERE driver_id=%s", (t["driver_id"],))
    audit(conn, user["user_id"], "status_change", "Trips", tid, {"new": "Đang vận chuyển"})
    return {"ok": True}


from decimal import Decimal
from .pickup import split_pickup


class StopDone(BaseModel):
    result: str = "Thành công"            # Thành công | Một phần | Thất bại | Từ chối
    fail_reason: Optional[str] = Field(None, max_length=255)
    picked_weight_kg: Optional[Decimal] = Field(None, gt=0, max_digits=10, decimal_places=2)
    delivered_weight_kg: Optional[Decimal] = Field(None, gt=0, max_digits=10, decimal_places=2)
    delivered_quantity: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=2)


@app.post("/api/stops/{sid}/complete")
def complete_stop(sid: int, b: StopDone, user=Depends(require("driver_ops", "edit")), conn=Depends(get_conn)):
    s = conn.execute("""SELECT s.*,t.status AS trip_status,t.trip_id,d.user_id AS driver_user FROM Trip_Stops s JOIN Trips t USING(trip_id) JOIN Drivers d ON d.driver_id=t.driver_id
                        WHERE s.stop_id=%s FOR UPDATE OF t,s""", (sid,)).fetchone()
    if not s: raise HTTPException(404, "Không tìm thấy điểm dừng")
    if s["driver_user"] != user["user_id"]: raise HTTPException(403, "Đây không phải chuyến của bạn")
    if s["trip_status"] != "Đang vận chuyển": raise HTTPException(409, f"Chuyến đang '{s['trip_status']}', không cập nhật được điểm dừng")
    if s["stop_type"] not in ("Lấy hàng", "Giao hàng"): raise HTTPException(422, "Điểm dừng này không có kết quả lấy/giao")
    if s["result"]: raise HTTPException(409, "Điểm dừng đã được cập nhật")
    if conn.execute("SELECT 1 FROM Trip_Stops WHERE trip_id=%s AND sequence_no<%s AND stop_type IN ('Lấy hàng','Giao hàng') AND result IS NULL AND order_id IN (SELECT order_id FROM Trip_Orders WHERE trip_id=%s AND is_active)", (s["trip_id"], s["sequence_no"], s["trip_id"])).fetchone():
        raise HTTPException(409, "Hãy hoàn thành các điểm dừng trước đó theo đúng thứ tự")
    if b.result not in ("Thành công", "Một phần", "Thất bại", "Từ chối"): raise HTTPException(422, "Kết quả không hợp lệ")
    if b.result != "Thành công" and not (b.fail_reason or "").strip(): raise HTTPException(422, "Bắt buộc nhập lý do khi không thành công hoàn toàn")
    pickup = s["stop_type"] == "Lấy hàng"
    o = conn.execute("""SELECT o.*,x.load_status FROM Orders o JOIN Trip_Orders x USING(order_id)
        WHERE x.order_id=%s AND x.trip_id=%s AND x.is_active FOR UPDATE OF o,x""", (s["order_id"], s["trip_id"])).fetchone()
    expected = ("Đang lấy hàng", "Chờ bốc") if pickup else ("Đang giao hàng", "Đã bốc")
    if not o or (o["status"], o["load_status"]) != expected:
        raise HTTPException(409, "Đơn không còn ở trạng thái lấy/giao trên chuyến này")
    uid = user["user_id"]
    info = {}
    picked = delivered = quantity = None
    if pickup:
        if b.delivered_weight_kg is not None or b.delivered_quantity is not None:
            raise HTTPException(422, "Điểm lấy hàng không nhận số liệu giao hàng")
        if b.result == "Một phần":
            picked = b.picked_weight_kg
            info = split_pickup(conn, o, picked, uid, sid, b.fail_reason.strip())
        elif b.result == "Thành công":
            picked = o["weight_kg"]
        if b.picked_weight_kg is not None and b.picked_weight_kg != picked:
            raise HTTPException(422, "Khối lượng thực lấy không khớp kết quả lấy hàng")
    elif b.picked_weight_kg is not None:
        raise HTTPException(422, "Chỉ ghi khối lượng thực lấy tại điểm lấy hàng")
    elif b.result == "Một phần":
        delivered, quantity = b.delivered_weight_kg, b.delivered_quantity
        if delivered is None or delivered >= o["weight_kg"]:
            raise HTTPException(422, "Khối lượng giao một phần phải lớn hơn 0 và nhỏ hơn khối lượng đơn")
        if quantity is not None and (quantity != int(quantity) or quantity >= o["quantity"]):
            raise HTTPException(422, "Số kiện giao một phần phải là số nguyên dương nhỏ hơn số kiện của đơn")
    elif b.result == "Thành công":
        delivered, quantity = o["weight_kg"], o["quantity"]
    conn.execute("""UPDATE Trip_Stops SET actual_arrival=coalesce(actual_arrival,now()),actual_departure=now(),
        result=%s,fail_reason=%s,picked_weight_kg=%s,delivered_weight_kg=%s,delivered_qty=%s WHERE stop_id=%s""",
        (b.result, b.fail_reason, picked, delivered, quantity, sid))
    if pickup:
        if picked is not None:
            conn.execute("UPDATE Trip_Orders SET load_status='Đã bốc' WHERE trip_id=%s AND order_id=%s", (s["trip_id"], s["order_id"]))
            reason = f"Lấy {picked}/{o['weight_kg']} kg, phần còn lại: {info['remainder_order_code']}. {b.fail_reason}"[:255] if info else None
            set_status(conn, "order", s["order_id"], "Đã lấy hàng", uid, reason)
            set_status(conn, "order", s["order_id"], "Đang giao hàng", uid)
        else:   # lấy hàng thất bại → trả đơn về chờ phân công, gỡ khỏi chuyến
            reason = f"Lấy hàng không thành công: {b.fail_reason}"[:255]
            conn.execute("UPDATE Trip_Orders SET is_active=false,removed_reason=%s WHERE trip_id=%s AND order_id=%s", (reason, s["trip_id"], s["order_id"]))
            set_status(conn, "order", s["order_id"], "Chờ phân công", uid, reason)
            conn.execute("UPDATE Trip_Stops SET result='Thất bại',fail_reason=%s WHERE trip_id=%s AND order_id=%s AND stop_type='Giao hàng' AND result IS NULL", (b.fail_reason, s["trip_id"], s["order_id"]))
    else:
        rev = (o["freight_price"] or Decimal(0)) + o["other_revenue"]
        if b.result == "Thành công":
            walk(conn, "order", s["order_id"], ["Giao thành công"], uid)
        elif b.result == "Một phần":
            rev = rev * delivered / o["weight_kg"]
            walk(conn, "order", s["order_id"], ["Giao một phần"], uid, b.fail_reason)
        else:
            rev = 0
            walk(conn, "order", s["order_id"], ["Giao không thành công"], uid, b.fail_reason)
        conn.execute("UPDATE Trip_Orders SET load_status='Đã dỡ',actual_revenue=%s WHERE trip_id=%s AND order_id=%s", (round(rev, 2), s["trip_id"], s["order_id"]))
    if pickup:
        info["picked_weight_kg"] = picked
    audit(conn, uid, "update", "Trip_Stops", sid, {"result": b.result, "reason": b.fail_reason, **info})
    return {"ok": True, **info}


@app.post("/api/trips/{tid}/finish")
def finish_trip(tid: int, user=Depends(require("driver_ops", "edit")), conn=Depends(get_conn)):
    t = conn.execute("SELECT t.*,d.user_id AS driver_user FROM Trips t JOIN Drivers d USING(driver_id) WHERE trip_id=%s FOR UPDATE OF t", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    if t["driver_user"] != user["user_id"]: raise HTTPException(403, "Đây không phải chuyến của bạn")
    if t["status"] not in ("Đang vận chuyển", "Có sự cố") or not t["actual_start"] or t["actual_end"]:
        raise HTTPException(409, "Chỉ hoàn thành chuyến đã xuất phát và đang vận chuyển hoặc có sự cố")
    if conn.execute("SELECT 1 FROM Incidents WHERE trip_id=%s AND status<>'Đã xử lý' LIMIT 1", (tid,)).fetchone():
        raise HTTPException(409, "Cần xử lý hết sự cố trước khi hoàn thành chuyến")
    end = conn.execute("SELECT now() AS ended").fetchone()["ended"]
    if end <= t["actual_start"]: raise HTTPException(409, "Thời điểm kết thúc phải sau khi xuất phát")
    if conn.execute("SELECT 1 FROM Trip_Stops WHERE trip_id=%s AND stop_type IN ('Lấy hàng','Giao hàng') AND result IS NULL", (tid,)).fetchone():
        raise HTTPException(409, "Còn điểm dừng chưa có kết quả lấy/giao")
    conn.execute("UPDATE Trip_Stops SET actual_arrival=now() WHERE trip_id=%s AND stop_type='Kết thúc'", (tid,))
    set_status(conn, "trip", tid, "Hoàn thành", user["user_id"])
    release_resources(conn, tid, t)
    from .finance import close_accounts
    economics = close_accounts(conn, t, end, user["user_id"])
    audit(conn, user["user_id"], "status_change", "Trips", tid, {"new": "Hoàn thành", **economics})
    return {"ok": True, **economics}


class TripReason(BaseModel):
    model_config = {"str_strip_whitespace": True}
    reason: str = Field(min_length=3, max_length=235)

def lock_trip(conn, tid):
    t = conn.execute("SELECT * FROM Trips WHERE trip_id=%s FOR UPDATE", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    return t

def ensure_incidents_resolved(conn, tid):
    if conn.execute("SELECT 1 FROM Incidents WHERE trip_id=%s AND status<>'Đã xử lý'", (tid,)).fetchone():
        raise HTTPException(409, "Cần xử lý hết sự cố trước khi xuất phát hoặc tiếp tục")

@app.post("/api/trips/{tid}/pause")
def pause_trip(tid: int, b: TripReason, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    t = lock_trip(conn, tid)
    if t["status"] not in ("Đang vận chuyển", "Có sự cố"):
        raise HTTPException(409, f"Không thể tạm dừng chuyến đang '{t['status']}'")
    set_status(conn, "trip", tid, "Tạm dừng", user["user_id"], b.reason)
    audit(conn, user["user_id"], "status_change", "Trips", tid, {"new": "Tạm dừng", "reason": b.reason})
    return {"ok": True}

@app.post("/api/trips/{tid}/resume")
def resume_trip(tid: int, b: TripReason, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    t = lock_trip(conn, tid)
    if t["status"] != "Tạm dừng": raise HTTPException(409, "Chuyến không ở trạng thái tạm dừng")
    if not t["actual_start"]: raise HTTPException(409, "Tài xế phải xác nhận xuất phát trước")
    ensure_incidents_resolved(conn, tid)
    set_status(conn, "trip", tid, "Đang vận chuyển", user["user_id"], b.reason)
    audit(conn, user["user_id"], "status_change", "Trips", tid, {"new": "Đang vận chuyển", "reason": b.reason})
    return {"ok": True}

@app.post("/api/trips/{tid}/cancel")
def cancel_trip(tid: int, b: TripReason, user=Depends(stepup('cancel_trip', 'trips', 'edit', force=True)), conn=Depends(get_conn)):
    t = lock_trip(conn, tid)
    if t["status"] not in ("Chờ khởi hành", "Tạm dừng", "Có sự cố") or t["actual_start"] or t["actual_end"]:
        raise HTTPException(409, "Chỉ được hủy chuyến chưa từng khởi hành")
    if conn.execute("""SELECT 1 FROM Trip_Stops WHERE trip_id=%s AND stop_type='Xuất phát' AND actual_departure IS NOT NULL
        UNION ALL SELECT 1 FROM Trip_Status_Changes WHERE trip_id=%s AND new_status='Đang vận chuyển'""", (tid, tid)).fetchone():
        raise HTTPException(409, "Chuyến đã có lịch sử khởi hành")
    child = conn.execute("SELECT trip_code FROM Trips WHERE outbound_trip_id=%s AND status NOT IN ('Đã hủy','Hoàn thành') LIMIT 1", (tid,)).fetchone()
    if child: raise HTTPException(409, f"Chuyến về {child['trip_code']} còn hiệu lực, hãy hủy chuyến về trước")
    set_status(conn, "trip", tid, "Đã hủy", user["user_id"], b.reason)
    if t["direction"] == "về":
        conn.execute("""UPDATE Optimization_Results SET status='Bị loại',reject_reason=%s,version=version+1 WHERE status='Đã xác nhận' AND result_id IN
                        (SELECT result_id FROM Result_Vehicles WHERE backhaul_trip_id=%s)""", (f"Chuyến về đã hủy: {b.reason}", tid))
    released = []
    for r in rows(conn, "SELECT x.order_id,o.status,o.order_code FROM Trip_Orders x JOIN Orders o USING(order_id) WHERE x.trip_id=%s AND x.is_active ORDER BY x.order_id FOR UPDATE OF x,o", (tid,)):
        if r["status"] not in ("Chờ lấy hàng", "Đang lấy hàng"):
            raise HTTPException(409, f"Không thể giải phóng đơn {r['order_code']} đang '{r['status']}'")
        conn.execute("UPDATE Trip_Orders SET is_active=false,removed_reason=%s WHERE trip_id=%s AND order_id=%s", (f"Hủy chuyến: {b.reason}", tid, r["order_id"]))
        set_status(conn, "order", r["order_id"], "Chờ phân công", user["user_id"], f"Hủy chuyến: {b.reason}")
        released.append(r["order_code"])
    audit(conn, user["user_id"], "status_change", "Trips", tid, {"new": "Đã hủy", "reason": b.reason, "giải phóng": released})
    return {"ok": True, "released": released}


class IncidentIn(BaseModel):
    model_config = {"str_strip_whitespace": True}
    incident_type: str; description: str = Field(min_length=3, max_length=1000); order_id: Optional[int] = None

@app.post("/api/trips/{tid}/incidents")
def report_incident(tid: int, b: IncidentIn, user=Depends(require("driver_ops", "add")), conn=Depends(get_conn)):
    t = conn.execute("SELECT t.*,d.user_id AS du FROM Trips t JOIN Drivers d USING(driver_id) WHERE trip_id=%s FOR UPDATE OF t", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    if t["du"] != user["user_id"]: raise HTTPException(403, "Đây không phải chuyến của bạn")
    if t["status"] not in ("Đang vận chuyển", "Chờ khởi hành"): raise HTTPException(409, f"Chuyến đang '{t['status']}'")
    if b.order_id is not None and not conn.execute("SELECT 1 FROM Trip_Orders WHERE trip_id=%s AND order_id=%s AND is_active", (tid, b.order_id)).fetchone():
        raise HTTPException(422, "Đơn hàng không thuộc chuyến này")
    r = conn.execute("INSERT INTO Incidents(trip_id,order_id,incident_type,occurred_at,description,status,reported_by) VALUES(%s,%s,%s,now(),%s,'Mới',%s) RETURNING incident_id", (tid, b.order_id, b.incident_type, b.description, user["user_id"])).fetchone()
    set_status(conn, "trip", tid, "Có sự cố", user["user_id"], f"{b.incident_type}: {b.description}"[:255])
    audit(conn, user["user_id"], "create", "Incidents", r["incident_id"], b.model_dump())
    return r


@app.post("/api/incidents/{iid}/resolve")
def resolve_incident(iid: int, b: TripReason, user=Depends(require("trips", "edit")), conn=Depends(get_conn)):
    i = conn.execute("SELECT * FROM Incidents WHERE incident_id=%s FOR UPDATE", (iid,)).fetchone()
    if not i: raise HTTPException(404, "Không tìm thấy sự cố")
    if i["status"] == "Đã xử lý": raise HTTPException(409, "Sự cố đã xử lý")
    t = lock_trip(conn, i["trip_id"])
    conn.execute("INSERT INTO Incident_Actions(incident_id,action_at,performed_by,action_text,outcome) VALUES(%s,now(),%s,%s,'Đã xử lý')", (iid, user["user_id"], b.reason))
    conn.execute("UPDATE Incidents SET status='Đã xử lý' WHERE incident_id=%s", (iid,))
    if t["status"] == "Có sự cố" and not conn.execute("SELECT 1 FROM Incidents WHERE trip_id=%s AND status<>'Đã xử lý'", (i["trip_id"],)).fetchone():
        new = "Đang vận chuyển" if t["actual_start"] else "Chờ khởi hành"
        set_status(conn, "trip", i["trip_id"], new, user["user_id"], b.reason)
        audit(conn, user["user_id"], "status_change", "Trips", i["trip_id"], {"new": new, "reason": b.reason})
    return {"ok": True}


@app.get("/api/driver/trips")
def driver_trips(user=Depends(require("driver_ops")), conn=Depends(get_conn)):
    return rows(conn, TRIP_SELECT + " WHERE d.user_id=%s ORDER BY t.planned_start DESC", (user["user_id"],))


# ===================== tối ưu chiều về =====================
class BackhaulIn(BaseModel):
    radius_km: float = Field(150, gt=0, le=600); max_orders: int = Field(2, ge=1, le=6)


@app.post("/api/trips/{tid}/backhaul")
def backhaul(tid: int, b: BackhaulIn, user=Depends(require("planning", "add")), conn=Depends(get_conn)):
    rid = run_backhaul(conn, user, tid, b.radius_km, b.max_orders)
    return get_run(rid, user, conn)


# ===================== gán tự động nhiều đơn – nhiều xe (chạy nền) =====================
class AutoIn(BaseModel):
    start_location_id: int
    planned_start: dt.datetime
    time_limit_sec: int = Field(30, ge=2, le=600)
    objective: str = Field("Lợi nhuận", pattern="^(Lợi nhuận|Chi phí|Quãng đường|Thời gian)$")
    max_orders: int = Field(8, ge=1, le=20)
    order_ids: Optional[List[int]] = None


@app.post("/api/planning/auto")
def auto_plan(b: AutoIn, bg: BackgroundTasks, user=Depends(require("planning", "add")), conn=Depends(get_conn)):
    from . import planner
    tid = conn.execute("SELECT app_tenant() AS t").fetchone()["t"]
    if any(k[0] == tid for k in planner.JOBS): raise HTTPException(409, "Đang có một lần gán tự động chạy. Hãy chờ hoàn tất hoặc hủy trước khi chạy lại")
    if len(planner.JOBS) >= 4: raise HTTPException(429, "Hệ thống đang xử lý nhiều lần tối ưu. Vui lòng thử lại sau ít phút")
    if not conn.execute("SELECT 1 FROM Locations WHERE location_id=%s", (b.start_location_id,)).fetchone(): raise HTTPException(404, "Không tìm thấy điểm xuất phát")
    if b.planned_start.tzinfo is None:
        b.planned_start = b.planned_start.replace(tzinfo=hos.LOCAL)
    rid = planner.create_run(conn, user, b.model_dump())
    bg.add_task(planner.run_job, tid, rid, {"user_id": user["user_id"]}, b.model_dump())
    return {"run_id": rid, "status": "Đang chạy"}


@app.get("/api/planning/auto")
def auto_runs(user=Depends(require("planning")), conn=Depends(get_conn)):
    return rows(conn, """SELECT r.run_id,r.created_at,r.status,r.objective,r.planned_start,s.time_limit_sec,s.elapsed_sec,s.n_orders,s.n_vehicles,s.n_unserved,
        (SELECT count(*) FROM Optimization_Results o WHERE o.run_id=r.run_id AND o.status='Đã xác nhận') AS confirmed
        FROM Planning_Runs r JOIN Planning_Run_Stats s USING(run_id) WHERE r.run_type='Chiều đi' ORDER BY r.run_id DESC LIMIT 30""")


@app.get("/api/planning/auto/{rid}")
def auto_run(rid: int, user=Depends(require("planning")), conn=Depends(get_conn)):
    from . import planner
    run = conn.execute("""SELECT r.*,s.time_limit_sec,s.iterations,s.elapsed_sec,s.initial_objective,s.final_objective,s.n_orders,s.n_vehicles,s.n_unserved,s.details,s.error,l.address AS depot_address
        FROM Planning_Runs r JOIN Planning_Run_Stats s USING(run_id) JOIN Locations l ON l.location_id=r.start_location_id WHERE r.run_id=%s AND r.run_type='Chiều đi'""", (rid,)).fetchone()
    if not run: raise HTTPException(404, "Không tìm thấy lần chạy")
    tid = conn.execute("SELECT app_tenant() AS t").fetchone()["t"]
    run["progress"] = planner.progress(tid, rid)
    ini, fin = run["initial_objective"], run["final_objective"]
    run["improvement_pct"] = round(100 * (float(ini) - float(fin)) / abs(float(ini)), 1) if ini and fin and float(ini) else None
    run["unserved"] = rows(conn, """SELECT c.order_id,o.order_code,o.cargo_name,o.weight_kg,
        CASE WHEN c.reject_reason='Khác' THEN 'Có xe tương thích nhưng chưa ghép được trong phương án tốt nhất tìm thấy'
             ELSE c.reject_reason END AS reject_reason FROM Planning_Candidates c JOIN Orders o USING(order_id)
        WHERE c.run_id=%s AND NOT c.is_eligible ORDER BY o.order_code""", (rid,))
    res = rows(conn, "SELECT * FROM Optimization_Results WHERE run_id=%s ORDER BY rank_no", (rid,))
    for r in res:
        r["vehicles"] = rows(conn, """SELECT rv.vehicle_id,v.vehicle_code,v.plate_no,v.max_payload_kg,d.full_name AS driver_name,rv.route_id,rv.backhaul_trip_id AS trip_id,t.trip_code,rt.total_distance_km,rt.total_duration_min
            FROM Result_Vehicles rv JOIN Vehicles v USING(vehicle_id) JOIN Drivers d USING(driver_id) JOIN Routes rt USING(route_id) LEFT JOIN Trips t ON t.trip_id=rv.backhaul_trip_id WHERE rv.result_id=%s ORDER BY v.vehicle_code""", (r["result_id"],))
        for v in r["vehicles"]:
            v["stops"] = rows(conn, """SELECT d.sequence_no,d.stop_type,d.planned_arrival,d.distance_km,t.address,t.province,o.order_code,o.weight_kg,
                sum(CASE d.stop_type WHEN 'Lấy hàng' THEN o.weight_kg WHEN 'Giao hàng' THEN -o.weight_kg ELSE 0 END)
                    OVER (ORDER BY d.sequence_no) AS onboard_kg
                FROM Route_Details d JOIN Locations t ON t.location_id=d.to_location_id LEFT JOIN Orders o ON o.order_id=d.order_id WHERE d.route_id=%s ORDER BY d.sequence_no""", (v["route_id"],))
            v["load_kg"] = max((s["onboard_kg"] for s in v["stops"]), default=0)
        r["costs"] = rows(conn, "SELECT k.code,k.name,p.amount FROM Plan_Costs p JOIN Cost_Categories k USING(category_id) WHERE result_id=%s", (r["result_id"],))
        r["order_count"] = conn.execute("SELECT count(*) AS n FROM Backhaul_Matches WHERE result_id=%s", (r["result_id"],)).fetchone()["n"]
    run["results"] = res
    return run


@app.delete("/api/planning/auto/{rid}")
def auto_cancel(rid: int, user=Depends(require("planning", "add")), conn=Depends(get_conn)):
    from . import planner
    tid = conn.execute("SELECT app_tenant() AS t").fetchone()["t"]
    if not planner.cancel(tid, rid): raise HTTPException(409, "Lần chạy không còn đang xử lý")
    return {"ok": True}


@app.get("/api/planning/runs/{rid}")
def get_run(rid: int, user=Depends(require("planning")), conn=Depends(get_conn)):
    run = conn.execute("""SELECT r.*,t.trip_code AS base_code,prv.baseline_distance_km,prv.baseline_cost,sl.address AS here_address,el.address AS depot_address
        FROM Planning_Runs r JOIN Trips t ON t.trip_id=r.base_trip_id JOIN Planning_Run_Vehicles prv USING(run_id)
        JOIN Locations sl ON sl.location_id=r.start_location_id JOIN Locations el ON el.location_id=r.end_location_id WHERE r.run_id=%s""", (rid,)).fetchone()
    if not run: raise HTTPException(404, "Không tìm thấy lần chạy")
    run["candidates"] = rows(conn, """SELECT c.order_id,o.order_code,o.cargo_name,o.weight_kg,pl.province AS pickup_province,dl.province AS delivery_province,c.is_eligible,c.ok_location,c.ok_direction,c.ok_weight,c.ok_volume,c.ok_cargo,c.ok_time,c.distance_to_route_km,c.reject_reason,c.selection_note
        FROM Planning_Candidates c JOIN Orders o USING(order_id) JOIN Locations pl ON pl.location_id=o.pickup_location_id JOIN Locations dl ON dl.location_id=o.delivery_location_id WHERE c.run_id=%s ORDER BY c.is_eligible DESC,o.order_code""", (rid,))
    res = rows(conn, "SELECT * FROM Optimization_Results WHERE run_id=%s ORDER BY rank_no", (rid,))
    for r in res:
        r["orders"] = rows(conn, """SELECT m.order_id,o.order_code,o.cargo_name,o.weight_kg,m.pickup_seq,m.delivery_seq,m.extra_revenue,m.profit,pl.address AS pickup_address,dl.address AS delivery_address,pl.province AS pickup_province,dl.province AS delivery_province
            FROM Backhaul_Matches m JOIN Orders o USING(order_id) JOIN Locations pl ON pl.location_id=o.pickup_location_id JOIN Locations dl ON dl.location_id=o.delivery_location_id WHERE m.result_id=%s ORDER BY m.pickup_seq""", (r["result_id"],))
        r["costs"] = rows(conn, "SELECT k.code,k.name,p.amount FROM Plan_Costs p JOIN Cost_Categories k USING(category_id) WHERE result_id=%s", (r["result_id"],))
        r["route"] = rows(conn, """SELECT d.sequence_no,d.distance_km,d.duration_min,d.stop_type,d.planned_arrival,f.address AS from_address,f.latitude AS from_lat,f.longitude AS from_lng,t.address AS to_address,t.latitude AS to_lat,t.longitude AS to_lng
            FROM Result_Vehicles rv JOIN Route_Details d USING(route_id) JOIN Locations f ON f.location_id=d.from_location_id JOIN Locations t ON t.location_id=d.to_location_id WHERE rv.result_id=%s ORDER BY d.sequence_no""", (r["result_id"],))
        r["load_pct"] = conn.execute("SELECT load_utilization_pct FROM Candidate_Combos WHERE combo_id=%s", (r["combo_id"],)).fetchone()["load_utilization_pct"]
        bt = conn.execute("SELECT t.trip_id,t.trip_code FROM Result_Vehicles rv JOIN Trips t ON t.trip_id=rv.backhaul_trip_id WHERE rv.result_id=%s", (r["result_id"],)).fetchone()
        r["backhaul_trip"] = bt
    run["results"] = res
    run["baseline_route"] = rows(conn, """SELECT f.latitude AS from_lat,f.longitude AS from_lng,t.latitude AS to_lat,t.longitude AS to_lng FROM Planning_Runs r JOIN Locations f ON f.location_id=r.start_location_id JOIN Locations t ON t.location_id=r.end_location_id WHERE r.run_id=%s""", (rid,))
    return run


@app.get("/api/trips/{tid}/runs")
def trip_runs(tid: int, user=Depends(require("planning")), conn=Depends(get_conn)):
    return rows(conn, """SELECT r.run_id,r.created_at,r.status,r.search_radius_km,r.max_orders_per_trip,(SELECT count(*) FROM Optimization_Results o WHERE o.run_id=r.run_id) AS result_count,
       (SELECT count(*) FROM Optimization_Results o WHERE o.run_id=r.run_id AND o.status='Đã xác nhận') AS confirmed FROM Planning_Runs r WHERE base_trip_id=%s ORDER BY run_id DESC""", (tid,))


@app.post("/api/results/{rid}/confirm")
def confirm(rid: int, user=Depends(stepup("approve_plan", "planning", "approve")), conn=Depends(get_conn)):
    tid, code = confirm_result(conn, user, rid)
    return {"trip_id": tid, "trip_code": code}


@app.post("/api/results/{rid}/reject")
def reject(rid: int, b: Reason, user=Depends(stepup("approve_plan", "planning", "approve")), conn=Depends(get_conn)):
    r = conn.execute("SELECT status FROM Optimization_Results WHERE result_id=%s FOR UPDATE", (rid,)).fetchone()
    if not r: raise HTTPException(404, "Không tìm thấy phương án")
    if r["status"] != "Đề xuất": raise HTTPException(409, f"Phương án đang '{r['status']}'")
    conn.execute("UPDATE Optimization_Results SET status='Bị loại',reject_reason=%s,version=version+1 WHERE result_id=%s", (b.reason, rid))
    audit(conn, user["user_id"], "approve", "Optimization_Results", rid, {"loại": b.reason})
    return {"ok": True}


# ===================== báo cáo =====================
@app.get("/api/dashboard")
def dashboard(user=Depends(require("reports")), conn=Depends(get_conn)):
    k = {}
    k["orders_by_status"] = rows(conn, "SELECT status,count(*) AS n FROM Orders GROUP BY status ORDER BY n DESC")
    k["trips_by_status"] = rows(conn, "SELECT status,count(*) AS n FROM Trips GROUP BY status ORDER BY n DESC")
    k["backhaul"] = conn.execute("""SELECT count(*) AS confirmed,coalesce(sum(incremental_profit),0) AS profit,coalesce(sum(empty_km_saved),0) AS empty_km FROM Optimization_Results WHERE status='Đã xác nhận'""").fetchone()
    k["econ"] = rows(conn, "SELECT nature,count(*) AS trips,coalesce(sum(revenue),0) AS revenue,coalesce(sum(total_cost),0) AS cost,coalesce(sum(contribution_profit),0) AS profit FROM Economic_Results GROUP BY nature")
    k["fleet"] = rows(conn, "SELECT status,count(*) AS n FROM Vehicles GROUP BY status")
    k["pending_orders"] = conn.execute("SELECT count(*) AS n FROM Orders WHERE status='Chờ phân công'").fetchone()["n"]
    k["recent"] = rows(conn, "SELECT l.logged_at,l.action_type,l.entity_name,l.entity_pk,u.full_name FROM Audit_Logs l LEFT JOIN Users u USING(user_id) WHERE l.action_type<>'login' ORDER BY l.log_id DESC LIMIT 8")
    return k


@app.get("/api/reports/trips")
def report_trips(user=Depends(require("reports")), conn=Depends(get_conn)):
    return rows(conn, """SELECT t.trip_id,t.trip_code,t.direction,t.status,t.planned_start,v.vehicle_code,
        max(CASE WHEN e.nature='Dự kiến' THEN e.revenue END) AS plan_revenue, max(CASE WHEN e.nature='Dự kiến' THEN e.total_cost END) AS plan_cost, max(CASE WHEN e.nature='Dự kiến' THEN e.contribution_profit END) AS plan_profit,
        max(CASE WHEN e.nature='Thực tế' THEN e.revenue END) AS actual_revenue, max(CASE WHEN e.nature='Thực tế' THEN e.total_cost END) AS actual_cost, max(CASE WHEN e.nature='Thực tế' THEN e.contribution_profit END) AS actual_profit
        FROM Trips t JOIN Vehicles v USING(vehicle_id) LEFT JOIN Economic_Results e USING(trip_id) GROUP BY t.trip_id,v.vehicle_code ORDER BY t.planned_start DESC LIMIT 100""")


# ===================== quản trị =====================


@app.get("/api/admin/audit")
def admin_audit(user_id: Optional[int] = None, action: Optional[str] = None, entity: Optional[str] = None, q: Optional[str] = None,
                date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None, limit: int = Query(200, le=1000), offset: int = 0,
                user=Depends(require("admin")), conn=Depends(get_conn)):
    """Tra cứu nhật ký kiểm toán, lọc theo người thực hiện, thời gian, loại thao tác, đối tượng (FR-183)."""
    w, p = [], []
    if user_id: w.append("l.user_id=%s"); p.append(user_id)
    if action: w.append("l.action_type=%s"); p.append(action)
    if entity: w.append("l.entity_name=%s"); p.append(entity)
    if date_from: w.append("l.logged_at>=%s"); p.append(date_from)
    if date_to: w.append("l.logged_at<%s"); p.append(date_to + dt.timedelta(days=1))
    if q: w.append("(l.entity_pk ILIKE %s OR l.new_values ILIKE %s OR l.old_values ILIKE %s)"); p += [f"%{q}%"] * 3
    return rows(conn, "SELECT l.log_id,l.logged_at,l.action_type,l.entity_name,l.entity_pk,l.old_values,l.new_values,u.full_name FROM Audit_Logs l LEFT JOIN Users u USING(user_id)"
                + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY l.log_id DESC LIMIT %s OFFSET %s", (*p, limit, offset))


@app.get("/api/admin/integration-logs")
def admin_integration(user=Depends(require("admin")), conn=Depends(get_conn)):
    return rows(conn, "SELECT log_id,service_name,operation,requested_at,duration_ms,result,error_message FROM Integration_Logs ORDER BY log_id DESC LIMIT 100")




# ===================== danh mục (khách hàng, địa điểm, xe, tài xế) =====================
import hashlib, re


def _pw_ok(p):
    if len(p) < 8 or not re.search(r"[A-Za-z]", p) or not re.search(r"\d", p):
        raise HTTPException(422, "Mật khẩu tối thiểu 8 ký tự, gồm cả chữ và số")


CUST_SEL = "SELECT customer_id,name,customer_type,phone,email,address,tax_code,is_active,version FROM Customers"
CUST_SORT = {"name": "name", "customer_type": "customer_type", "address": "address", "created_at": "created_at", "is_active": "is_active"}
LOC_SEL = "SELECT l.location_id,l.address,l.province,l.location_type,l.latitude,l.longitude,l.is_active,l.version,c.name AS customer_name FROM Locations l LEFT JOIN Customers c USING(customer_id)"
LOC_SORT = {"address": "l.address", "province": "l.province", "location_type": "l.location_type", "customer": "c.name", "is_active": "l.is_active"}


@app.get("/api/master/customers")
def m_customers(q: Optional[str] = None, active: Optional[bool] = None, page: Optional[int] = None, page_size: int = 25, sort_by: Optional[str] = None, sort_dir: str = "asc",
                user=Depends(require("orders")), conn=Depends(get_conn)):
    w, p = "WHERE true", []
    if q: w += " AND (name ILIKE %s OR address ILIKE %s OR tax_code ILIKE %s)"; p += [f"%{q}%"] * 3
    if active is not None: w += " AND is_active=%s"; p.append(active)
    if page is None: return dec_rows(rows(conn, f"{CUST_SEL} {w} ORDER BY name", p), "phone", "email")
    out = run_paged(conn, CUST_SEL, "SELECT count(*) AS n FROM Customers", w, p, sort_by, sort_dir, CUST_SORT, "name", "customer_id", page, page_size)
    dec_rows(out["items"], "phone", "email"); return out


@app.get("/api/master/locations")
def m_locations(q: Optional[str] = None, province: Optional[str] = None, active: Optional[bool] = None, page: Optional[int] = None, page_size: int = 25, sort_by: Optional[str] = None, sort_dir: str = "asc",
                user=Depends(require("orders")), conn=Depends(get_conn)):
    w, p = "WHERE true", []
    if q: w += " AND (l.address ILIKE %s OR l.province ILIKE %s)"; p += [f"%{q}%"] * 2
    if province: w += " AND l.province=%s"; p.append(province)
    if active is not None: w += " AND l.is_active=%s"; p.append(active)
    if page is None: return rows(conn, f"{LOC_SEL} {w} ORDER BY l.province,l.address", p)
    return run_paged(conn, LOC_SEL, "SELECT count(*) AS n FROM Locations l LEFT JOIN Customers c USING(customer_id)", w, p, sort_by, sort_dir, LOC_SORT, "province", "l.location_id", page, page_size)


class ActiveIn(BaseModel):
    is_active: bool


@app.put("/api/customers/{cid}/active")
def customer_active(cid: int, b: ActiveIn, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    if not conn.execute("UPDATE Customers SET is_active=%s,updated_at=now(),version=version+1 WHERE customer_id=%s RETURNING 1", (b.is_active, cid)).fetchone():
        raise HTTPException(404, "Không tìm thấy khách hàng")
    audit(conn, user["user_id"], "update", "Customers", cid, {"is_active": b.is_active}); return {"ok": True}


@app.put("/api/locations/{lid}/active")
def location_active(lid: int, b: ActiveIn, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    if not conn.execute("UPDATE Locations SET is_active=%s,version=version+1 WHERE location_id=%s RETURNING 1", (b.is_active, lid)).fetchone():
        raise HTTPException(404, "Không tìm thấy địa điểm")
    audit(conn, user["user_id"], "update", "Locations", lid, {"is_active": b.is_active}); return {"ok": True}


class VehicleIn(BaseModel):
    vehicle_code: str = Field(min_length=2, max_length=30); plate_no: str = Field(min_length=4, max_length=15); vehicle_type_id: int
    max_payload_kg: float = Field(gt=0); cargo_volume_m3: float = Field(gt=0)
    box_length_m: float = Field(gt=0); box_width_m: float = Field(gt=0); box_height_m: float = Field(gt=0)
    fuel_norm_l_per_100km: float = Field(gt=0); cost_per_km: float = Field(ge=0)
    capabilities: List[str] = []


@app.post("/api/vehicles")
def add_vehicle(b: VehicleIn, user=Depends(require("fleet", "add")), conn=Depends(get_conn)):
    r = conn.execute("""INSERT INTO Vehicles(vehicle_code,plate_no,vehicle_type_id,max_payload_kg,cargo_volume_m3,box_length_m,box_width_m,box_height_m,fuel_norm_l_per_100km,cost_per_km,status,created_at)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Sẵn sàng',now()) RETURNING vehicle_id""",
        (b.vehicle_code.strip(), b.plate_no.strip(), b.vehicle_type_id, b.max_payload_kg, b.cargo_volume_m3, b.box_length_m, b.box_width_m, b.box_height_m, b.fuel_norm_l_per_100km, b.cost_per_km)).fetchone()
    for c in b.capabilities:
        conn.execute("INSERT INTO Vehicle_Capabilities(vehicle_id,capability_code) VALUES(%s,%s)", (r["vehicle_id"], c))
    audit(conn, user["user_id"], "create", "Vehicles", r["vehicle_id"], b.model_dump()); return r


class StatusIn(BaseModel):
    status: str


class FleetStatusIn(StatusIn):
    version: int = Field(ge=1)

@app.put("/api/vehicles/{vid}/status")
def vehicle_status(vid: int, b: FleetStatusIn, user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    v = conn.execute("SELECT status,version FROM Vehicles WHERE vehicle_id=%s FOR UPDATE", (vid,)).fetchone()
    if not v: raise HTTPException(404, "Không tìm thấy xe")
    if v['version'] != b.version: raise HTTPException(409, 'Xe đã thay đổi, tải lại danh sách trước khi cập nhật.')
    if b.status not in ("Sẵn sàng", "Bảo dưỡng", "Hư hỏng", "Ngừng hoạt động"): raise HTTPException(422, "Trạng thái không hợp lệ (trạng thái 'Đang chạy' do hệ thống tự đặt)")
    if v["status"] == "Đang chạy": raise HTTPException(409, "Xe đang chạy chuyến, không đổi trạng thái được")
    if conn.execute("SELECT 1 FROM Trips WHERE vehicle_id=%s AND status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Có sự cố') LIMIT 1", (vid,)).fetchone() and b.status != "Sẵn sàng":
        raise HTTPException(409, "Xe còn chuyến chưa hoàn thành, hãy hủy hoặc hoàn thành chuyến trước")
    conn.execute("UPDATE Vehicles SET status=%s,updated_at=now(),version=version+1 WHERE vehicle_id=%s", (b.status, vid))
    audit(conn, user["user_id"], "update", "Vehicles", vid, {"status": b.status}, {"status": v["status"]}); return {"ok": True}


class DriverIn(BaseModel):
    driver_code: str = Field(min_length=2, max_length=30); full_name: str = Field(min_length=2); phone: str = Field(min_length=8)
    license_no: str = Field(min_length=5); license_class: str; license_expiry: dt.date
    id_card_no: Optional[str] = None; address: Optional[str] = None


@app.post("/api/drivers")
def add_driver(b: DriverIn, user=Depends(require("fleet", "add")), conn=Depends(get_conn)):
    if b.license_expiry <= dt.date.today(): raise HTTPException(422, "Bằng lái đã hết hạn")
    h = lambda x: hashlib.sha256(x.strip().upper().encode()).hexdigest()
    r = conn.execute("""INSERT INTO Drivers(driver_code,full_name,phone,address,id_card_no,id_card_no_hash,license_no,license_no_hash,license_class,license_expiry,status)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Sẵn sàng') RETURNING driver_id""",
        (b.driver_code.strip(), b.full_name.strip(), enc(b.phone), b.address, enc(b.id_card_no), h(b.id_card_no) if b.id_card_no else None, enc(b.license_no), h(b.license_no), b.license_class, b.license_expiry)).fetchone()
    audit(conn, user["user_id"], "create", "Drivers", r["driver_id"], {"driver_code": b.driver_code, "full_name": b.full_name}); return r


@app.put("/api/drivers/{did}/status")
def driver_status(did: int, b: FleetStatusIn, user=Depends(require("fleet", "edit")), conn=Depends(get_conn)):
    d = conn.execute("SELECT status,version FROM Drivers WHERE driver_id=%s FOR UPDATE", (did,)).fetchone()
    if not d: raise HTTPException(404, "Không tìm thấy tài xế")
    if d['version'] != b.version: raise HTTPException(409, 'Tài xế đã thay đổi, tải lại danh sách trước khi cập nhật.')
    if b.status not in ("Sẵn sàng", "Nghỉ phép", "Tạm ngừng", "Không đủ điều kiện lái"): raise HTTPException(422, "Trạng thái không hợp lệ (trạng thái 'Đang chạy' do hệ thống tự đặt)")
    if d["status"] == "Đang chạy": raise HTTPException(409, "Tài xế đang chạy chuyến, không đổi trạng thái được")
    if conn.execute("SELECT 1 FROM Trips WHERE driver_id=%s AND status IN ('Chờ khởi hành','Đang vận chuyển','Tạm dừng','Có sự cố') LIMIT 1", (did,)).fetchone() and b.status != "Sẵn sàng":
        raise HTTPException(409, "Tài xế còn chuyến chưa hoàn thành, hãy hủy hoặc hoàn thành chuyến trước")
    conn.execute("UPDATE Drivers SET status=%s,updated_at=now(),version=version+1 WHERE driver_id=%s", (b.status, did))
    audit(conn, user["user_id"], "update", "Drivers", did, {"status": b.status}, {"status": d["status"]}); return {"ok": True}


# ===================== người dùng =====================
class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-z0-9._-]+$"); full_name: str = Field(min_length=2); role_code: str; password: str
    driver_id: Optional[int] = None


@app.post("/api/admin/users")
def add_user(b: UserIn, user=Depends(require("admin", "add")), conn=Depends(get_conn)):
    _pw_ok(b.password)
    role = conn.execute("SELECT role_id,role_code FROM Roles WHERE role_code=%s", (b.role_code,)).fetchone()
    if not role: raise HTTPException(422, "Vai trò không tồn tại")
    if b.driver_id and role["role_code"] != "TX": raise HTTPException(422, "Chỉ gán hồ sơ tài xế cho vai trò Tài xế")
    r = conn.execute("INSERT INTO Users(username,password_hash,full_name,role_id,status,created_at,must_change_password) VALUES(%s,%s,%s,%s,'active',now(),true) RETURNING user_id",
                     (b.username, hash_pw(b.password), b.full_name.strip(), role["role_id"])).fetchone()
    if b.driver_id:
        if not conn.execute("UPDATE Drivers SET user_id=%s,updated_at=now() WHERE driver_id=%s AND user_id IS NULL RETURNING 1", (r["user_id"], b.driver_id)).fetchone():
            raise HTTPException(409, "Hồ sơ tài xế không tồn tại hoặc đã gắn với tài khoản khác")
    audit(conn, user["user_id"], "create", "Users", r["user_id"], {"username": b.username, "role": b.role_code}); return r


@app.put("/api/admin/users/{uid}/status")
def user_status(uid: int, b: StatusIn, user=Depends(stepup("admin_user", "admin", "edit")), conn=Depends(get_conn)):
    if b.status not in ("active", "locked", "disabled"): raise HTTPException(422, "Trạng thái không hợp lệ")
    if uid == user["user_id"] and b.status != "active": raise HTTPException(409, "Không thể tự khóa hoặc vô hiệu hóa chính mình")
    if not conn.execute("UPDATE Users SET status=%s,failed_login_count=0,locked_until=NULL,version=version+1 WHERE user_id=%s RETURNING 1", (b.status, uid)).fetchone():
        raise HTTPException(404, "Không tìm thấy người dùng")
    audit(conn, user["user_id"], "unlock" if b.status == "active" else "update", "Users", uid, {"status": b.status}); return {"ok": True}


class PwIn(BaseModel):
    password: str


@app.post("/api/admin/users/{uid}/reset-password")
def reset_password(uid: int, b: PwIn, user=Depends(stepup("admin_user", "admin", "edit")), conn=Depends(get_conn)):
    _pw_ok(b.password)
    if not conn.execute("UPDATE Users SET password_hash=%s,must_change_password=true,failed_login_count=0,locked_until=NULL,password_changed_at=now() WHERE user_id=%s RETURNING 1", (hash_pw(b.password), uid)).fetchone():
        raise HTTPException(404, "Không tìm thấy người dùng")
    audit(conn, user["user_id"], "update", "Users", uid, {"reset_password": True}); return {"ok": True}


class ChangePw(BaseModel):
    old_password: str; new_password: str


@app.post("/api/me/password")
def change_password(b: ChangePw, user=Depends(current_user), conn=Depends(get_conn)):
    h = conn.execute("SELECT password_hash FROM Users WHERE user_id=%s FOR UPDATE", (user["user_id"],)).fetchone()["password_hash"]
    if not check_pw(b.old_password, h): raise HTTPException(422, "Mật khẩu hiện tại không đúng")
    _pw_ok(b.new_password)
    if b.new_password == b.old_password: raise HTTPException(422, "Mật khẩu mới phải khác mật khẩu cũ")
    conn.execute("UPDATE Users SET password_hash=%s,must_change_password=false,password_changed_at=now() WHERE user_id=%s", (hash_pw(b.new_password), user["user_id"]))
    audit(conn, user["user_id"], "update", "Users", user["user_id"], {"change_password": True}); return {"ok": True}


# sửa danh sách người dùng: thêm cột cho màn hình quản trị
@app.get("/api/admin/users")
def admin_users(user=Depends(require("admin")), conn=Depends(get_conn)):
    return rows(conn, "SELECT u.user_id,u.username,u.full_name,r.role_code,r.role_name,u.status,u.last_login_at,u.failed_login_count,u.must_change_password,u.mfa_enabled FROM Users u JOIN Roles r USING(role_id) ORDER BY u.user_id")


@app.get("/api/admin/drivers-free")
def drivers_free(user=Depends(require("admin")), conn=Depends(get_conn)):
    return rows(conn, "SELECT driver_id,driver_code,full_name FROM Drivers WHERE user_id IS NULL ORDER BY driver_code")



# ===================== MFA, step-up, cấu hình =====================
class OtpIn(BaseModel):
    otp: str


@app.post("/api/me/mfa/setup")
def mfa_setup(user=Depends(current_user), conn=Depends(get_conn)):
    if user["mfa_enabled"]: raise HTTPException(409, "Đã bật MFA; hãy tắt/thu hồi trước khi đăng ký lại")
    conn.execute("DELETE FROM User_Mfa_Factors WHERE user_id=%s AND NOT is_active", (user["user_id"],))
    sec = new_secret()
    conn.execute("INSERT INTO User_Mfa_Factors(user_id,factor_type,secret_enc,is_active,enrolled_at) VALUES(%s,'TOTP',%s,false,now())", (user["user_id"], enc(sec)))
    uri = otpauth_uri(sec, user["username"])
    return {"secret": sec, "otpauth_uri": uri, "qr_svg": qr_svg(uri)}


@app.post("/api/me/mfa/confirm")
def mfa_confirm(b: OtpIn, user=Depends(current_user), conn=Depends(get_conn)):
    fid, sec = user_secret(conn, user["user_id"], active=False)
    if not sec: raise HTTPException(409, "Chưa bắt đầu đăng ký MFA")
    if not totp_ok(sec, b.otp): raise HTTPException(422, "Mã OTP không đúng")
    conn.execute("UPDATE User_Mfa_Factors SET is_active=true,last_used_at=now() WHERE factor_id=%s", (fid,))
    conn.execute("UPDATE Users SET mfa_enabled=true,version=version+1 WHERE user_id=%s", (user["user_id"],))
    audit(conn, user["user_id"], "mfa", "Users", user["user_id"], {"enroll": "TOTP"}); return {"ok": True}


@app.post("/api/me/mfa/disable")
def mfa_disable(b: OtpIn, user=Depends(current_user), conn=Depends(get_conn)):
    if user["requires_mfa"] and setting(conn, "mfa_enforce", 0): raise HTTPException(403, "Vai trò của bạn bắt buộc dùng MFA")
    _, sec = user_secret(conn, user["user_id"])
    if not sec or not totp_ok(sec, b.otp): raise HTTPException(422, "Mã OTP không đúng")
    conn.execute("UPDATE User_Mfa_Factors SET is_active=false WHERE user_id=%s", (user["user_id"],))
    conn.execute("UPDATE Users SET mfa_enabled=false,version=version+1 WHERE user_id=%s", (user["user_id"],))
    audit(conn, user["user_id"], "mfa", "Users", user["user_id"], {"revoke": "TOTP"}); return {"ok": True}


@app.post("/api/admin/users/{uid}/mfa-reset")
def mfa_reset(uid: int, user=Depends(stepup("admin_user", "admin", "edit")), conn=Depends(get_conn)):
    """Thu hồi yếu tố thứ hai của người dùng (mất điện thoại) — FR-179."""
    if not conn.execute("UPDATE Users SET mfa_enabled=false,version=version+1 WHERE user_id=%s RETURNING 1", (uid,)).fetchone():
        raise HTTPException(404, "Không tìm thấy người dùng")
    conn.execute("UPDATE User_Mfa_Factors SET is_active=false WHERE user_id=%s", (uid,))
    audit(conn, user["user_id"], "mfa", "Users", uid, {"reset_by_admin": True}); return {"ok": True}


class StepUpIn(BaseModel):
    action_code: str
    password: Optional[str] = None
    otp: Optional[str] = None


@app.post("/api/stepup")
def stepup_verify(b: StepUpIn, user=Depends(current_user), conn=Depends(get_conn)):
    """Xác thực lại trước thao tác quan trọng: OTP nếu đã bật MFA, ngược lại mật khẩu. Kết quả được ghi nhận (đạt/không đạt)."""
    ttl = setting(conn, "stepup_valid_sec", 300)
    if user["mfa_enabled"]:
        _, sec = user_secret(conn, user["user_id"]); ok = bool(sec and b.otp and totp_ok(sec, b.otp))
    else:
        h = conn.execute("SELECT password_hash FROM Users WHERE user_id=%s", (user["user_id"],)).fetchone()["password_hash"]
        ok = bool(b.password and check_pw(b.password, h))
    r = conn.execute("INSERT INTO Step_Up_Verifications(user_id,action_code,result,verified_at,expires_at) VALUES(%s,%s,%s,now(),now()+make_interval(secs=>%s)) RETURNING verification_id",
                     (user["user_id"], b.action_code, "Đạt" if ok else "Không đạt", ttl)).fetchone()
    conn.commit()
    if not ok: raise HTTPException(401, "Xác thực lại không đạt")
    return {"verification_id": r["verification_id"], "valid_sec": ttl}


class SettingIn(BaseModel):
    value: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=1)


@app.get("/api/admin/settings")
def get_settings(user=Depends(require("admin")), conn=Depends(get_conn)):
    return rows(conn, "SELECT setting_key,setting_value,value_type,unit,min_value,max_value,description,updated_at,version FROM System_Settings ORDER BY setting_key")


@app.put("/api/admin/settings/{key}")
def put_setting(key: str, b: SettingIn, user=Depends(stepup("config", "admin", "edit")), conn=Depends(get_conn)):
    from decimal import Decimal, InvalidOperation
    r = conn.execute("SELECT value_type,min_value,max_value,setting_value,version FROM System_Settings WHERE setting_key=%s FOR UPDATE", (key,)).fetchone()
    if not r: raise HTTPException(404, "Không có tham số này")
    if r['version'] != b.version:
        raise HTTPException(409, 'Tham số đã thay đổi. Tải lại và kiểm tra giá trị mới trước khi lưu.')
    try:
        v = Decimal(b.value) if r['value_type'] in ('int', 'decimal') else b.value
        if isinstance(v, Decimal) and not v.is_finite(): raise ValueError
        if r['value_type'] == 'int':
            if v != v.to_integral_value() or not b.value.strip().lstrip('+-').isdecimal(): raise ValueError
            b.value = str(int(b.value))
    except (ValueError, InvalidOperation):
        raise HTTPException(422, "Giá trị không đúng kiểu")
    if r["value_type"] in ("int", "decimal") and ((r["min_value"] is not None and v < r["min_value"]) or (r["max_value"] is not None and v > r["max_value"])):
        raise HTTPException(422, f"Giá trị phải trong khoảng {r['min_value']}–{r['max_value']}")
    conn.execute("UPDATE System_Settings SET setting_value=%s,updated_by=%s,updated_at=now(),version=version+1 WHERE setting_key=%s", (b.value, user["user_id"], key))
    audit(conn, user["user_id"], "config", "System_Settings", key, {"value": b.value}, {"value": r["setting_value"]}); return {"ok": True}


# ===================== sao lưu / khôi phục =====================
import os
from . import backup as bk


def _admin_dsn():
    d = os.getenv("ADMIN_DATABASE_URL")
    if not d: raise HTTPException(503, "Chưa cấu hình ADMIN_DATABASE_URL cho sao lưu")
    return d


@app.get("/api/admin/backups")
def list_backups(user=Depends(require("admin")), conn=Depends(get_conn)):
    return rows(conn, "SELECT b.backup_id,b.job_type,b.trigger_type,b.started_at,b.finished_at,b.result,b.size_bytes,b.checksum,b.retain_until,b.error_message,u.full_name AS requested_by FROM Backup_Jobs b LEFT JOIN Users u ON u.user_id=b.requested_by ORDER BY b.backup_id DESC LIMIT 100")


@app.post("/api/admin/backups")
def run_backup_now(user=Depends(stepup("backup", "admin", "approve", force=True)), conn=Depends(get_conn)):
    conn.commit()  # giải phóng khóa trước khi sao lưu
    ids, res, err = bk.record_backup(_admin_dsn(), "Thủ công", user["user_id"], user["tenant_id"], user["verification_id"])
    if res != "Thành công": raise HTTPException(500, "Sao lưu thất bại: " + (err or ""))
    audit(conn, user["user_id"], "backup", "Backup_Jobs", ids[0], {"result": res}); return {"backup_id": ids[0], "result": res}


@app.post("/api/admin/backups/{bid}/verify")
def verify_backup(bid: int, user=Depends(stepup("backup", "admin", "approve", force=True)), conn=Depends(get_conn)):
    """Kiểm thử khôi phục: nạp bản sao lưu vào CSDL tạm và đếm bảng/dòng (NFR-026)."""
    r = conn.execute("SELECT file_ref,checksum,result FROM Backup_Jobs WHERE backup_id=%s", (bid,)).fetchone()
    if not r or r["result"] != "Thành công" or not r["file_ref"] or not os.path.exists(r["file_ref"]): raise HTTPException(404, "Không có tệp sao lưu")
    import hashlib as _h
    if _h.sha256(open(r["file_ref"], "rb").read()).hexdigest() != r["checksum"]: raise HTTPException(409, "Tệp sao lưu bị thay đổi (sai mã kiểm tra)")
    conn.commit()
    try: info = bk.verify_restore(_admin_dsn(), r["file_ref"])
    except Exception as e: raise HTTPException(500, "Khôi phục thử thất bại: " + str(e))
    audit(conn, user["user_id"], "restore", "Backup_Jobs", bid, {"verify": info}); return {"ok": True, **info}

@app.get("/api/health")
def health(conn=Depends(get_conn)):
    conn.execute("SELECT 1"); return {"ok": True}


# ===================== phục vụ giao diện web (bản build tĩnh) =====================
import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
WEB_DIR = os.getenv("WEB_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "web"))
if os.path.isdir(WEB_DIR):
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
