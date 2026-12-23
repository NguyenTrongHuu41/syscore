"""Kết nối CSDL, xác thực JWT, phân quyền, đổi trạng thái theo ma trận, khoảng cách."""
import os, math, time, json, datetime as dt
import jwt, bcrypt, psycopg
from psycopg.rows import dict_row
from fastapi import Depends, HTTPException, Header, Request
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse

DSN = os.getenv("DATABASE_URL", "postgresql://app:app@localhost:5432/vantai")
SECRET = os.getenv("JWT_SECRET", "doi-khoa-bi-mat-nay-khi-trien-khai-that-0123456789")
OSRM_URL = os.getenv("OSRM_URL", "https://router.project-osrm.org")
ROAD_FACTOR = 1.35


def _token_tenant(authorization):
    if authorization and authorization.lower().startswith("bearer "):
        try:
            return int(jwt.decode(authorization[7:], SECRET, algorithms=["HS256"])["tid"])
        except Exception:
            return None
    return None


def get_conn(request: Request, authorization: str = Header(None)):
    """Một kết nối cho mỗi yêu cầu; đặt tenant (RLS) từ JWT; giao dịch chốt trong TxRoute."""
    conn = getattr(request.state, "conn", None)
    if conn is None:
        conn = psycopg.connect(DSN, row_factory=dict_row, autocommit=False)
        request.state.conn = conn
        tid = _token_tenant(authorization)
        if tid is not None:  # không có tenant => RLS không trả dòng nào (fail-closed)
            conn.execute("SELECT set_config('app.tenant_id', %s, false)", (str(tid),))
            conn.commit()
    try:
        yield conn
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
        conn.close()
        request.state.conn = None


class TxRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request):
            try:
                response = await original(request)
            except Exception:
                c = getattr(request.state, "conn", None)
                if c is not None:
                    try: c.rollback()
                    except Exception: pass
                raise
            c = getattr(request.state, "conn", None)
            if c is not None:
                try:
                    c.commit()
                except psycopg.Error as e:
                    c.rollback()
                    return JSONResponse({"detail": _msg(e)}, status_code=409)
            return response
        return handler


def _msg(e):
    m = str(e).splitlines()[0]
    return m.replace("ERROR:  ", "")


# ---------- xác thực ----------
def hash_pw(p):
    if len(p.encode()) > 72: raise HTTPException(422, "Mật khẩu tối đa 72 byte (khoảng 72 ký tự không dấu)")
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt(10)).decode()
def check_pw(p, h): return len(p.encode()) <= 72 and bcrypt.checkpw(p.encode(), h.encode())


def make_token(user, minutes=30):
    """Token trượt: hết hạn sau `minutes` phút không hoạt động (NFR-032); mỗi yêu cầu hợp lệ được cấp token mới."""
    return jwt.encode({"sub": str(user["user_id"]), "tid": int(user["tenant_id"]), "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes)}, SECRET, "HS256")


def current_user(request: Request, authorization: str = Header(None), conn=Depends(get_conn)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Chưa đăng nhập")
    try:
        uid = int(jwt.decode(authorization[7:], SECRET, algorithms=["HS256"])["sub"])
    except Exception:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn")
    u = conn.execute("""SELECT u.user_id,u.tenant_id,u.username,u.full_name,u.status,u.must_change_password,u.mfa_enabled,r.role_id,r.role_code,r.role_name,r.requires_mfa
                        FROM Users u JOIN Roles r USING(role_id) WHERE u.user_id=%s""", (uid,)).fetchone()
    if not u or u["status"] != "active":
        raise HTTPException(401, "Tài khoản không hoạt động")
    u["mfa_pending"] = bool(u["requires_mfa"] and not u["mfa_enabled"] and setting(conn, "mfa_enforce", 0))
    request.state.new_token = make_token(u, setting(conn, "session_timeout_min", 30))
    if scenario := getattr(request.app.state, 'scenario', None):
        u['scenario'] = scenario
    return u


def require(func, action="view"):
    col = {"view": "can_view", "add": "can_add", "edit": "can_edit", "delete": "can_delete", "approve": "can_approve", "export": "can_export"}[action]

    def dep(user=Depends(current_user), conn=Depends(get_conn)):
        if user["mfa_pending"]:
            raise HTTPException(403, "MFA_ENROLL: vai trò của bạn bắt buộc đăng ký xác thực hai yếu tố trước khi tiếp tục")
        row = conn.execute(f"SELECT {col} AS ok FROM Role_Permissions WHERE role_id=%s AND function_code=%s", (user["role_id"], func)).fetchone()
        if not row or not row["ok"]:
            raise HTTPException(403, "Vai trò của bạn không có quyền thực hiện thao tác này")
        return user
    return dep


def audit(conn, user_id, action, entity, pk, new=None, old=None):
    conn.execute("INSERT INTO Audit_Logs(user_id,action_type,entity_name,entity_pk,old_values,new_values,logged_at) VALUES(%s,%s,%s,%s,%s,%s,now())",
                 (user_id, action, entity, str(pk), json.dumps(old, default=str, ensure_ascii=False) if old else None,
                  json.dumps(new, default=str, ensure_ascii=False) if new else None))


# ---------- đổi trạng thái (ghi lịch sử TRƯỚC, rồi cập nhật — khớp trigger R3/R6) ----------
def set_status(conn, kind, pk, new, user_id=None, reason=None):
    tbl, idc, hist = ("Orders", "order_id", "Order_Status_Changes") if kind == "order" else ("Trips", "trip_id", "Trip_Status_Changes")
    cur = conn.execute(f"SELECT status FROM {tbl} WHERE {idc}=%s FOR UPDATE", (pk,)).fetchone()
    if not cur:
        raise HTTPException(404, "Không tìm thấy đối tượng")
    old = cur["status"]
    if old == new:
        return
    conn.execute(f"INSERT INTO {hist}({idc},old_status,new_status,changed_at,changed_by,reason) VALUES(%s,%s,%s,now(),%s,%s)", (pk, old, new, user_id, reason))
    timing = ""
    if kind == "trip" and new == "Đang vận chuyển":
        timing = ",actual_start=COALESCE(actual_start,now())"
    elif kind == "trip" and new == "Hoàn thành":
        timing = ",actual_end=now()"
    conn.execute(f"UPDATE {tbl} SET status=%s,updated_at=now(),version=version+1{timing} WHERE {idc}=%s", (new, pk))


def walk(conn, kind, pk, states, user_id=None, reason=None):
    for s in states:
        set_status(conn, kind, pk, s, user_id, reason)


def init_trip_history(conn, trip_id, user_id):
    conn.execute("INSERT INTO Trip_Status_Changes(trip_id,old_status,new_status,changed_at,changed_by) VALUES(%s,NULL,'Chờ khởi hành',now(),%s)", (trip_id, user_id))


# ---------- khoảng cách ----------
_osrm = {"down_until": 0}


def haversine(a, b):
    R = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dphi, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def _loc(conn, lid):
    r = conn.execute("SELECT location_id,address,latitude,longitude FROM Locations WHERE location_id=%s", (lid,)).fetchone()
    if not r or r["latitude"] is None:
        raise HTTPException(422, f"Địa điểm {lid} chưa có tọa độ")
    return r


def distance(conn, from_id, to_id):
    """(km, phút). Ưu tiên bộ nhớ đệm; sau đó OSRM; dự phòng Haversine × hệ số đường bộ."""
    if from_id == to_id:
        return 0.0, 0
    # BE-18: kết quả dự phòng Haversine chỉ có hiệu lực 1 ngày để không "ghim" số liệu ước lượng khi OSRM hoạt động lại
    c = conn.execute("SELECT distance_km,duration_min,provider FROM Distance_Cache_Entries WHERE from_location_id=%s AND to_location_id=%s", (from_id, to_id)).fetchone()
    if c and c["provider"] == "haversine" and OSRM_URL and time.time() > _osrm["down_until"]:
        age = conn.execute("SELECT now()-computed_at > interval '1 day' AS old FROM Distance_Cache_Entries WHERE from_location_id=%s AND to_location_id=%s", (from_id, to_id)).fetchone()
        if age and age["old"]:
            conn.execute("DELETE FROM Distance_Cache_Entries WHERE from_location_id=%s AND to_location_id=%s", (from_id, to_id)); c = None
    if c:
        return float(c["distance_km"]), int(c["duration_min"])
    a, b = _loc(conn, from_id), _loc(conn, to_id)
    km = mins = None
    provider = "haversine"
    if time.time() > _osrm["down_until"] and OSRM_URL:
        t0 = time.time()
        try:
            import httpx
            url = f"{OSRM_URL}/route/v1/driving/{a['longitude']},{a['latitude']};{b['longitude']},{b['latitude']}?overview=false"
            r = httpx.get(url, timeout=3.0)
            r.raise_for_status()
            rt = r.json()["routes"][0]
            km, mins, provider = rt["distance"] / 1000, rt["duration"] / 60, "osrm"
            conn.execute("INSERT INTO Integration_Logs(service_name,operation,requested_at,duration_ms,result) VALUES('Bản đồ','route',now(),%s,'Thành công')", (int((time.time() - t0) * 1000),))
        except Exception as e:
            _osrm["down_until"] = time.time() + 300
            conn.execute("INSERT INTO Integration_Logs(service_name,operation,requested_at,duration_ms,result,error_message) VALUES('Bản đồ','route',now(),%s,'Thất bại',%s)",
                         (int((time.time() - t0) * 1000), (str(e) or e.__class__.__name__)[:200]))
    if km is None:
        km = haversine((float(a["latitude"]), float(a["longitude"])), (float(b["latitude"]), float(b["longitude"]))) * ROAD_FACTOR
        mins = km / 50 * 60
    km, mins = round(km, 2), int(round(mins))
    conn.execute("INSERT INTO Distance_Cache_Entries VALUES(%s,%s,%s,%s,%s,now()) ON CONFLICT DO NOTHING", (from_id, to_id, km, mins, provider))
    return km, mins


def setting(conn, key, default):
    r = conn.execute("SELECT setting_value FROM System_Settings WHERE setting_key=%s", (key,)).fetchone()
    return type(default)(r["setting_value"]) if r else default


# ---------- xác thực lại (step-up, FR-180 / NFR-036) ----------
def stepup(action, func, perm="view", force=False):
    """Dependency: quyền + (nếu cấu hình bật) phiên xác thực lại còn hạn, dùng một lần, đúng hành động."""
    base = require(func, perm)

    def dep(user=Depends(base), conn=Depends(get_conn), x_stepup: str = Header(None)):
        if not force and not setting(conn, "stepup_enforce", 0):
            return user
        ok = False
        if x_stepup and x_stepup.isdigit():
            r = conn.execute("""UPDATE Step_Up_Verifications SET consumed_at=now()
                                WHERE verification_id=%s AND user_id=%s AND action_code=%s AND result='Đạt'
                                  AND consumed_at IS NULL AND expires_at>now() RETURNING 1""", (int(x_stepup), user["user_id"], action)).fetchone()
            ok = bool(r)
            if ok: user["verification_id"] = int(x_stepup)
        if not ok:
            conn.commit()
            raise HTTPException(403, f"STEPUP_REQUIRED:{action}")
        return user
    return dep
