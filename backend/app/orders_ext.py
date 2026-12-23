"""G5 — đơn hàng, danh mục, nhập liệu:
sửa đơn có lịch sử thay đổi + khóa lạc quan (FR-010, NFR-056), yêu cầu đặc biệt (FR-003), tài liệu đính kèm (FR-005),
khách hàng/địa điểm ngừng giao dịch (FR-006), geocoding (FR-035), xe/tài xế đủ điều kiện theo khoảng thời gian (FR-027),
nhập Excel hàng loạt, sửa khách hàng/địa điểm có khóa lạc quan."""
import base64, io, os, re, uuid, datetime as dt
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .core import TxRoute, get_conn, require, audit, current_user
from .security import enc, dec
from . import hos, geo

router = APIRouter(route_class=TxRoute)
UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(os.path.dirname(__file__), "..", "..", ".data", "uploads"))
TZ = dt.timezone(dt.timedelta(hours=7))
STORAGE = ("Thường", "Mát", "Lạnh", "Đông lạnh")
OPEN_STATES = ("Chờ phân công", "Đã phân công", "Đã ghép chiều về", "Chờ lấy hàng", "Đang lấy hàng", "Đã lấy hàng", "Đang giao hàng")


def rows(conn, sql, params=()): return conn.execute(sql, params).fetchall()


# ===================== kiểm tra + tạo đơn dùng chung =====================
def validate_order(conn, d, old=None):
    """d: dict giá trị cuối cùng của đơn. Ném 422 nếu sai; kiểm khách hàng/địa điểm còn giao dịch (FR-006)."""
    if d["pickup_location_id"] == d["delivery_location_id"]: raise HTTPException(422, "Điểm lấy hàng và điểm giao hàng phải khác nhau")
    if d["pickup_from"] > d["pickup_to"] or d["delivery_from"] > d["delivery_to"]: raise HTTPException(422, "Khung giờ không hợp lệ (từ phải trước đến)")
    if d["pickup_from"] > d["delivery_from"] or d["pickup_to"] > d["delivery_to"]: raise HTTPException(422, "Khung giờ giao phải sau khung giờ lấy hàng")
    if d.get("storage_condition", "Thường") not in STORAGE: raise HTTPException(422, "Điều kiện bảo quản không hợp lệ")
    c = conn.execute("SELECT name,is_active FROM Customers WHERE customer_id=%s", (d["customer_id"],)).fetchone()
    if not c: raise HTTPException(422, "Khách hàng không tồn tại")
    if not c["is_active"] and (old is None or old["customer_id"] != d["customer_id"]):
        raise HTTPException(422, f"Khách hàng '{c['name']}' đã ngừng giao dịch, không thể tạo hoặc chuyển đơn cho khách này")
    for k, lab in (("pickup_location_id", "lấy hàng"), ("delivery_location_id", "giao hàng")):
        l = conn.execute("SELECT address,is_active FROM Locations WHERE location_id=%s", (d[k],)).fetchone()
        if not l: raise HTTPException(422, f"Điểm {lab} không tồn tại")
        if not l["is_active"] and (old is None or old[k] != d[k]): raise HTTPException(422, f"Điểm {lab} '{l['address']}' đã ngừng sử dụng")
    if not conn.execute("SELECT 1 FROM Cargo_Types WHERE cargo_type_id=%s", (d["cargo_type_id"],)).fetchone(): raise HTTPException(422, "Loại hàng không tồn tại")
    if d.get("preferred_vehicle_type_id") and not conn.execute("SELECT 1 FROM Vehicle_Types WHERE vehicle_type_id=%s", (d["preferred_vehicle_type_id"],)).fetchone():
        raise HTTPException(422, "Loại xe mong muốn không tồn tại")


def insert_order(conn, user, d, source="Thực tế"):
    validate_order(conn, d)
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('order_code'))")
    n = conn.execute("SELECT coalesce(max(substring(order_code from '[0-9]+$')::int),0)+1 AS n FROM Orders WHERE order_code ~ '^DH-[0-9]+$'").fetchone()["n"]
    r = conn.execute("""INSERT INTO Orders(order_code,customer_id,cargo_type_id,cargo_name,quantity,weight_kg,volume_m3,pickup_location_id,delivery_location_id,
        pickup_from,pickup_to,delivery_from,delivery_to,freight_price,priority,source_channel,note,preferred_vehicle_type_id,storage_condition,is_fragile,
        handling_requirements,special_requirements,received_by,received_at,status,updated_at)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),'Chờ phân công',now()) RETURNING order_id,order_code""",
                     (f"DH-{n:04d}", d["customer_id"], d["cargo_type_id"], d["cargo_name"], d["quantity"], d["weight_kg"], d["volume_m3"], d["pickup_location_id"], d["delivery_location_id"],
                      d["pickup_from"], d["pickup_to"], d["delivery_from"], d["delivery_to"], d["freight_price"], d.get("priority", 3), d.get("source_channel", "Điện thoại"), d.get("note"),
                      d.get("preferred_vehicle_type_id"), d.get("storage_condition", "Thường"), bool(d.get("is_fragile")), d.get("handling_requirements"), d.get("special_requirements"), user["user_id"])).fetchone()
    conn.execute("INSERT INTO Order_Status_Changes(order_id,old_status,new_status,changed_at,changed_by) VALUES(%s,NULL,'Chờ phân công',now(),%s)", (r["order_id"], user["user_id"]))
    audit(conn, user["user_id"], "create", "Orders", r["order_id"], {"order_code": r["order_code"], "source": source})
    return r


# ===================== sửa đơn + lịch sử (FR-010, NFR-056) =====================
LABELS = {"customer_id": "Khách hàng", "cargo_type_id": "Loại hàng", "cargo_name": "Tên hàng", "quantity": "Số lượng", "weight_kg": "Khối lượng (kg)", "volume_m3": "Thể tích (m³)",
          "pickup_location_id": "Điểm lấy hàng", "delivery_location_id": "Điểm giao hàng", "pickup_from": "Lấy hàng từ", "pickup_to": "Lấy hàng đến", "delivery_from": "Giao hàng từ",
          "delivery_to": "Giao hàng đến", "freight_price": "Cước (VND)", "priority": "Độ ưu tiên", "preferred_vehicle_type_id": "Loại xe mong muốn", "storage_condition": "Điều kiện bảo quản",
          "note": "Ghi chú", "special_requirements": "Yêu cầu đặc biệt", "handling_requirements": "Yêu cầu xếp dỡ", "is_fragile": "Hàng dễ vỡ"}
CORE = {"customer_id", "cargo_type_id", "cargo_name", "quantity", "weight_kg", "volume_m3", "pickup_location_id", "delivery_location_id", "pickup_from", "pickup_to",
        "delivery_from", "delivery_to", "freight_price", "priority", "preferred_vehicle_type_id", "storage_condition"}


class OrderEdit(BaseModel):
    version: int
    customer_id: Optional[int] = None; cargo_type_id: Optional[int] = None; cargo_name: Optional[str] = Field(None, min_length=1, max_length=150)
    quantity: Optional[float] = Field(None, gt=0); weight_kg: Optional[float] = Field(None, gt=0); volume_m3: Optional[float] = Field(None, gt=0)
    pickup_location_id: Optional[int] = None; delivery_location_id: Optional[int] = None
    pickup_from: Optional[dt.datetime] = None; pickup_to: Optional[dt.datetime] = None; delivery_from: Optional[dt.datetime] = None; delivery_to: Optional[dt.datetime] = None
    freight_price: Optional[float] = Field(None, gt=0); priority: Optional[int] = Field(None, ge=1, le=5)
    preferred_vehicle_type_id: Optional[int] = None; storage_condition: Optional[str] = None
    note: Optional[str] = Field(None, max_length=500); special_requirements: Optional[str] = Field(None, max_length=500)
    handling_requirements: Optional[str] = Field(None, max_length=255); is_fragile: Optional[bool] = None
    clear_preferred_vehicle_type: bool = False


def _same(a, b):
    if isinstance(a, (Decimal, int, float)) and isinstance(b, (Decimal, int, float)) and not isinstance(a, bool): return float(a) == float(b)
    if isinstance(a, dt.datetime) and isinstance(b, dt.datetime): return a == b
    return (a or None) == (b or None) if not isinstance(a, bool) and not isinstance(b, bool) else bool(a) == bool(b)


def _show(conn, k, v):
    if v is None: return None
    if k == "customer_id": r = conn.execute("SELECT name FROM Customers WHERE customer_id=%s", (v,)).fetchone(); return r["name"] if r else str(v)
    if k == "cargo_type_id": r = conn.execute("SELECT name FROM Cargo_Types WHERE cargo_type_id=%s", (v,)).fetchone(); return r["name"] if r else str(v)
    if k in ("pickup_location_id", "delivery_location_id"): r = conn.execute("SELECT address FROM Locations WHERE location_id=%s", (v,)).fetchone(); return r["address"] if r else str(v)
    if k == "preferred_vehicle_type_id": r = conn.execute("SELECT name FROM Vehicle_Types WHERE vehicle_type_id=%s", (v,)).fetchone(); return r["name"] if r else str(v)
    if isinstance(v, dt.datetime): return v.astimezone(TZ).strftime("%d/%m/%Y %H:%M")
    if isinstance(v, bool): return "Có" if v else "Không"
    if isinstance(v, Decimal): return format(v.normalize(), "f")
    return str(v)


@router.put("/api/orders/{oid}")
def edit_order(oid: int, b: OrderEdit, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    cur = conn.execute("SELECT * FROM Orders WHERE order_id=%s FOR UPDATE", (oid,)).fetchone()
    if not cur: raise HTTPException(404, "Không tìm thấy đơn hàng")
    if cur["version"] != b.version:
        raise HTTPException(409, f"Đơn hàng đã được người khác cập nhật (phiên bản hiện tại {cur['version']}, bạn đang sửa phiên bản {b.version}). Hãy tải lại rồi sửa lại.")
    if cur["status"] not in OPEN_STATES: raise HTTPException(409, f"Đơn đang ở trạng thái '{cur['status']}', không thể sửa")
    want = {k: v for k, v in b.model_dump(exclude={"version", "clear_preferred_vehicle_type"}).items() if v is not None}
    if b.clear_preferred_vehicle_type: want["preferred_vehicle_type_id"] = None
    changes = {k: v for k, v in want.items() if not _same(cur[k], v)}
    if not changes: return {"ok": True, "changed": 0, "version": cur["version"]}
    locked = [k for k in changes if k in CORE]
    if locked and cur["status"] != "Chờ phân công":
        raise HTTPException(409, f"Đơn đã vào kế hoạch (trạng thái '{cur['status']}'): chỉ sửa được ghi chú và yêu cầu đặc biệt. Muốn đổi {LABELS[locked[0]].lower()} hãy gỡ đơn khỏi chuyến trước.")
    if cur["status"] in ("Đang lấy hàng", "Đã lấy hàng", "Đang giao hàng") and "priority" in changes: pass
    merged = {**cur, **changes}
    validate_order(conn, merged, old=cur)
    nv = cur["version"] + 1
    conn.execute(f"UPDATE Orders SET {','.join(k + '=%s' for k in changes)},updated_at=now(),version=%s WHERE order_id=%s", [*changes.values(), nv, oid])
    for k, v in changes.items():
        conn.execute("INSERT INTO Order_Changes(order_id,field_name,field_label,old_value,new_value,version_after,changed_by) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                     (oid, k, LABELS[k], _show(conn, k, cur[k]), _show(conn, k, v), nv, user["user_id"]))
    audit(conn, user["user_id"], "update", "Orders", oid, {k: _show(conn, k, v) for k, v in changes.items()}, {k: _show(conn, k, cur[k]) for k in changes})
    return {"ok": True, "changed": len(changes), "version": nv}


@router.get("/api/orders/{oid}/changes")
def order_changes(oid: int, user=Depends(require("orders")), conn=Depends(get_conn)):
    return rows(conn, """SELECT c.change_id,c.field_name,c.field_label,c.old_value,c.new_value,c.version_after,c.changed_at,u.full_name AS changed_by
                         FROM Order_Changes c LEFT JOIN Users u ON u.user_id=c.changed_by WHERE c.order_id=%s ORDER BY c.change_id DESC""", (oid,))


# ===================== tài liệu đính kèm (FR-005) =====================
class AttachIn(BaseModel):
    kind: str = "Khác"; file_name: str = Field(min_length=1, max_length=200); data_base64: str


_ATT = {b"\x89PNG": ("png", "image/png"), b"\xff\xd8\xff": ("jpg", "image/jpeg"), b"%PDF": ("pdf", "application/pdf")}
MAX_ATT = 10 * 1024 * 1024


@router.post("/api/orders/{oid}/attachments")
def add_attachment(oid: int, b: AttachIn, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    o = conn.execute("SELECT status FROM Orders WHERE order_id=%s", (oid,)).fetchone()
    if not o: raise HTTPException(404, "Không tìm thấy đơn hàng")
    if o["status"] == "Đã hủy": raise HTTPException(409, "Đơn đã hủy, không thêm tài liệu")
    if b.kind not in ("Hướng dẫn giao nhận", "Chứng từ yêu cầu", "Hợp đồng", "Khác"): raise HTTPException(422, "Loại tài liệu không hợp lệ")
    try: data = base64.b64decode(b.data_base64.split(",", 1)[-1], validate=True)
    except Exception: raise HTTPException(422, "Dữ liệu tệp không hợp lệ")
    if not data: raise HTTPException(422, "Tệp rỗng")
    if len(data) > MAX_ATT: raise HTTPException(413, "Tệp quá lớn (tối đa 10 MB)")
    hit = next((v for m, v in _ATT.items() if data.startswith(m)), None)
    name = os.path.basename(b.file_name)
    if not hit and data.startswith(b"PK\x03\x04") and name.lower().endswith((".docx", ".xlsx")):   # Office OOXML là gói zip
        ext = name.lower().rsplit(".", 1)[1]; hit = (ext, "application/vnd.openxmlformats-officedocument." + ("wordprocessingml.document" if ext == "docx" else "spreadsheetml.sheet"))
    if not hit: raise HTTPException(415, "Chỉ nhận ảnh PNG/JPG, PDF, Word (.docx) hoặc Excel (.xlsx)")
    tid = conn.execute("SELECT current_setting('app.tenant_id', true) AS t").fetchone()["t"]
    folder = os.path.join(UPLOAD_DIR, tid, "order_attachments", str(oid)); os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, uuid.uuid4().hex + "." + hit[0]); open(path, "wb").write(data)
    r = conn.execute("INSERT INTO Order_Attachments(order_id,kind,file_name,file_path,content_type,size_bytes,uploaded_by) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING attachment_id",
                     (oid, b.kind, name, path, hit[1], len(data), user["user_id"])).fetchone()
    audit(conn, user["user_id"], "create", "Order_Attachments", r["attachment_id"], {"order": oid, "file": name, "size": len(data)})
    return r


@router.get("/api/orders/{oid}/attachments")
def list_attachments(oid: int, user=Depends(require("orders")), conn=Depends(get_conn)):
    return rows(conn, """SELECT a.attachment_id,a.kind,a.file_name,a.content_type,a.size_bytes,a.uploaded_at,u.full_name AS uploaded_by
                         FROM Order_Attachments a LEFT JOIN Users u ON u.user_id=a.uploaded_by WHERE a.order_id=%s ORDER BY a.attachment_id""", (oid,))


@router.get("/api/order-attachments/{aid}/file")
def attachment_file(aid: int, user=Depends(require("orders")), conn=Depends(get_conn)):
    a = conn.execute("SELECT file_path,file_name,content_type FROM Order_Attachments WHERE attachment_id=%s", (aid,)).fetchone()
    if not a or not os.path.exists(a["file_path"]): raise HTTPException(404, "Không tìm thấy tệp")
    return FileResponse(a["file_path"], filename=a["file_name"], media_type=a["content_type"])


@router.delete("/api/order-attachments/{aid}")
def delete_attachment(aid: int, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    a = conn.execute("DELETE FROM Order_Attachments WHERE attachment_id=%s RETURNING order_id,file_name,file_path", (aid,)).fetchone()
    if not a: raise HTTPException(404, "Không tìm thấy tài liệu")
    try: os.remove(a["file_path"])
    except OSError: pass
    audit(conn, user["user_id"], "delete", "Order_Attachments", aid, None, {"order": a["order_id"], "file": a["file_name"]}); return {"ok": True}


# ===================== geocoding (FR-035) =====================
class GeoIn(BaseModel):
    address: str = Field(min_length=1, max_length=255); province: Optional[str] = None


@router.post("/api/geocode")
def geocode_api(b: GeoIn, user=Depends(require("orders")), conn=Depends(get_conn)):
    return geo.geocode(conn, b.address, b.province, user["user_id"])


# ===================== xe/tài xế đủ điều kiện theo khoảng thời gian (FR-027) =====================
@router.get("/api/fleet/eligible")
def eligible(start: dt.datetime, end: dt.datetime, min_payload_kg: float = 0, min_volume_m3: float = 0, capability: Optional[str] = None, vehicle_type_id: Optional[int] = None,
             user=Depends(require("trips")), conn=Depends(get_conn)):
    if end <= start: raise HTTPException(422, "Thời điểm kết thúc phải sau thời điểm bắt đầu")
    if start.tzinfo is None: start = start.replace(tzinfo=TZ)
    if end.tzinfo is None: end = end.replace(tzinfo=TZ)
    P = hos.params(conn)
    vo, vx = [], []
    for v in rows(conn, """SELECT v.vehicle_id,v.vehicle_code,v.plate_no,v.status,v.max_payload_kg,v.cargo_volume_m3,v.vehicle_type_id,t.name AS vehicle_type,t.min_license_class,
            coalesce((SELECT string_agg(vc.capability_code,',') FROM Vehicle_Capabilities vc WHERE vc.vehicle_id=v.vehicle_id),'') AS caps
            FROM Vehicles v JOIN Vehicle_Types t USING(vehicle_type_id) ORDER BY v.vehicle_code"""):
        why = []
        if v["status"] != "Sẵn sàng": why.append(f"Trạng thái '{v['status']}'")
        mt = hos.vehicle_blocked(conn, v["vehicle_id"], start, end)
        if mt: why.append(f"{mt['maint_type']} từ {mt['start_at'].astimezone(TZ):%d/%m %H:%M}")
        tr = conn.execute("""SELECT trip_code FROM Trips WHERE vehicle_id=%s AND status<>'Đã hủy' AND COALESCE(actual_end,planned_end)>%s AND COALESCE(actual_start,planned_start)<%s LIMIT 1""", (v["vehicle_id"], start, end)).fetchone()
        if tr: why.append(f"Đã có chuyến {tr['trip_code']} trùng thời gian")
        if float(v["max_payload_kg"]) < min_payload_kg: why.append(f"Tải trọng {float(v['max_payload_kg']):.0f} kg < yêu cầu")
        if float(v["cargo_volume_m3"]) < min_volume_m3: why.append("Thể tích thùng nhỏ hơn yêu cầu")
        if capability and capability not in v["caps"].split(","): why.append(f"Thiếu năng lực {capability}")
        if vehicle_type_id and v["vehicle_type_id"] != vehicle_type_id: why.append("Khác loại xe yêu cầu")
        (vx if why else vo).append({**{k: v[k] for k in ("vehicle_id", "vehicle_code", "plate_no", "vehicle_type", "max_payload_kg", "cargo_volume_m3", "caps")}, **({"reasons": why} if why else {})})
    rank = {r["license_class"]: r["rank_no"] for r in conn.execute("SELECT license_class,rank_no FROM License_Classes")}
    need = None
    if vehicle_type_id:
        r = conn.execute("SELECT min_license_class FROM Vehicle_Types WHERE vehicle_type_id=%s", (vehicle_type_id,)).fetchone(); need = r and r["min_license_class"]
    do, dx = [], []
    for d in rows(conn, "SELECT driver_id,driver_code,full_name,license_class,license_expiry,status FROM Drivers ORDER BY driver_code"):
        why = []
        if d["status"] != "Sẵn sàng": why.append(f"Trạng thái '{d['status']}'")
        if d["license_expiry"] and d["license_expiry"] < end.date(): why.append(f"GPLX hết hạn {d['license_expiry']:%d/%m/%Y}")
        if need and rank[d["license_class"]] < rank[need]: why.append(f"Hạng GPLX {d['license_class']} < yêu cầu {need}")
        off = conn.execute("SELECT work_date FROM Driver_Schedules WHERE driver_id=%s AND schedule_type='Nghỉ' AND shift='FULL' AND work_date BETWEEN %s AND %s ORDER BY work_date LIMIT 1",
                           (d["driver_id"], start.astimezone(TZ).date(), end.astimezone(TZ).date())).fetchone()
        if off: why.append(f"Nghỉ ngày {off['work_date']:%d/%m}")
        tr = conn.execute("""SELECT trip_code FROM Trips WHERE driver_id=%s AND status<>'Đã hủy' AND COALESCE(actual_end,planned_end)>%s AND COALESCE(actual_start,planned_start)<%s LIMIT 1""", (d["driver_id"], start, end)).fetchone()
        if tr: why.append(f"Đã có chuyến {tr['trip_code']} trùng thời gian")
        used = max(hos._minutes(hos._busy(conn, d["driver_id"], start - dt.timedelta(days=7), start), start - dt.timedelta(days=7), start),
                   hos._minutes(hos._busy(conn, d["driver_id"], start, start + dt.timedelta(days=7)), start, start + dt.timedelta(days=7)))
        left = max(0.0, (P["week"] - used) / 60)
        if left <= 0: why.append("Hết quỹ giờ làm việc trong tuần")
        (dx if why else do).append({"driver_id": d["driver_id"], "driver_code": d["driver_code"], "full_name": d["full_name"], "license_class": d["license_class"], "week_left_h": round(left, 1), **({"reasons": why} if why else {})})
    return {"window": {"start": start, "end": end}, "vehicles": vo, "drivers": do, "excluded": {"vehicles": vx, "drivers": dx}}


# ===================== sửa khách hàng / địa điểm có khóa lạc quan (NFR-056) =====================
class CustomerEdit(BaseModel):
    version: int; name: Optional[str] = Field(None, min_length=1, max_length=150); customer_type: Optional[str] = None
    phone: Optional[str] = Field(None, min_length=3, max_length=40); email: Optional[str] = None; address: Optional[str] = Field(None, min_length=1, max_length=255); tax_code: Optional[str] = Field(None, max_length=20)


@router.put("/api/customers/{cid}")
def edit_customer(cid: int, b: CustomerEdit, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    cur = conn.execute("SELECT * FROM Customers WHERE customer_id=%s FOR UPDATE", (cid,)).fetchone()
    if not cur: raise HTTPException(404, "Không tìm thấy khách hàng")
    if cur["version"] != b.version: raise HTTPException(409, f"Khách hàng đã được người khác cập nhật (phiên bản {cur['version']}). Hãy tải lại rồi sửa lại.")
    if b.customer_type and b.customer_type not in ("Cá nhân", "Doanh nghiệp"): raise HTTPException(422, "Loại khách hàng không hợp lệ")
    ch = {k: v for k, v in b.model_dump(exclude={"version"}).items() if v is not None}
    if not ch: return {"ok": True, "changed": 0, "version": cur["version"]}
    sets = {k: (enc(v) if k in ("phone", "email") else v) for k, v in ch.items()}
    conn.execute(f"UPDATE Customers SET {','.join(k + '=%s' for k in sets)},updated_at=now(),version=version+1 WHERE customer_id=%s", [*sets.values(), cid])
    audit(conn, user["user_id"], "update", "Customers", cid, {k: ("***" if k in ("phone", "email") else v) for k, v in ch.items()})
    return {"ok": True, "changed": len(ch), "version": cur["version"] + 1}


class LocationEdit(BaseModel):
    version: int; address: Optional[str] = Field(None, min_length=1, max_length=255); province: Optional[str] = Field(None, min_length=1, max_length=60)
    location_type: Optional[str] = None; latitude: Optional[float] = Field(None, ge=-90, le=90); longitude: Optional[float] = Field(None, ge=-180, le=180)


@router.put("/api/locations/{lid}")
def edit_location(lid: int, b: LocationEdit, user=Depends(require("orders", "edit")), conn=Depends(get_conn)):
    cur = conn.execute("SELECT * FROM Locations WHERE location_id=%s FOR UPDATE", (lid,)).fetchone()
    if not cur: raise HTTPException(404, "Không tìm thấy địa điểm")
    if cur["version"] != b.version: raise HTTPException(409, f"Địa điểm đã được người khác cập nhật (phiên bản {cur['version']}). Hãy tải lại rồi sửa lại.")
    if b.location_type and b.location_type not in ("Kho", "Khách hàng", "Bãi nghỉ", "Khác"): raise HTTPException(422, "Loại điểm không hợp lệ")
    ch = {k: v for k, v in b.model_dump(exclude={"version"}).items() if v is not None}
    if not ch: return {"ok": True, "changed": 0, "version": cur["version"]}
    conn.execute(f"UPDATE Locations SET {','.join(k + '=%s' for k in ch)},version=version+1 WHERE location_id=%s", [*ch.values(), lid])
    audit(conn, user["user_id"], "update", "Locations", lid, ch)
    return {"ok": True, "changed": len(ch), "version": cur["version"] + 1}


# ===================== nhập Excel hàng loạt =====================
def _norm(s): return geo.strip_accents(str(s or ""))


SPECS = {
    "customers": [("name", "Tên khách hàng", True), ("customer_type", "Loại (Doanh nghiệp/Cá nhân)", False), ("phone", "Điện thoại", True), ("email", "Email", False), ("address", "Địa chỉ", True), ("tax_code", "Mã số thuế", False)],
    "locations": [("address", "Địa chỉ", True), ("province", "Tỉnh/thành", False), ("location_type", "Loại điểm (Kho/Khách hàng/Bãi nghỉ/Khác)", False), ("customer", "Khách hàng", False), ("latitude", "Vĩ độ", False), ("longitude", "Kinh độ", False)],
    "orders": [("customer", "Khách hàng", True), ("cargo_type", "Loại hàng", True), ("cargo_name", "Tên hàng", True), ("quantity", "Số lượng", True), ("weight_kg", "Khối lượng (kg)", True), ("volume_m3", "Thể tích (m3)", True),
               ("pickup", "Điểm lấy hàng (địa chỉ)", True), ("delivery", "Điểm giao hàng (địa chỉ)", True), ("pickup_from", "Lấy hàng từ", True), ("pickup_to", "Lấy hàng đến", True),
               ("delivery_from", "Giao hàng từ", True), ("delivery_to", "Giao hàng đến", True), ("freight_price", "Cước (VND)", True), ("priority", "Ưu tiên (1-5)", False), ("note", "Ghi chú", False)],
}
EXAMPLE = {"customers": ["Công ty ABC", "Doanh nghiệp", "0901234567", "abc@example.vn", "10 Lê Lợi, Quận 1, TP HCM", "0312345678"],
           "locations": ["25 Nguyễn Trãi, Thanh Xuân, Hà Nội", "Hà Nội", "Kho", "", "", ""],
           "orders": ["Công ty ABC", "Hàng tổng hợp", "Thùng carton", 20, 1500, 8, "Địa chỉ điểm lấy đã có trong danh mục", "Địa chỉ điểm giao đã có trong danh mục", "25/12/2026 08:00", "25/12/2026 12:00", "26/12/2026 08:00", "26/12/2026 18:00", 3500000, 3, ""]}
MAX_ROWS = 2000


@router.get("/api/import/{entity}/template")
def import_template(entity: str, user=Depends(require("orders", "add"))):
    if entity not in SPECS: raise HTTPException(404, "Không có loại dữ liệu này")
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Du lieu"
    ws.append([c[1] + (" *" if c[2] else "") for c in SPECS[entity]]); ws.append(EXAMPLE[entity])
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79")
    for i, col in enumerate(ws.columns): ws.column_dimensions[col[0].column_letter].width = 26
    n = wb.create_sheet("Huong dan"); n.append(["Cột có dấu * là bắt buộc. Dòng 2 là dòng mẫu — hãy xóa trước khi nhập. Tối đa 2000 dòng/lần."])
    if entity == "orders": n.append(["Thời gian định dạng dd/mm/yyyy HH:MM (giờ Việt Nam). Khách hàng, loại hàng, điểm lấy/giao phải đã có trong danh mục."])
    buf = io.BytesIO(); wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="mau_nhap_{entity}.xlsx"'})


class ImportIn(BaseModel):
    file_name: str = Field(min_length=1, max_length=200); data_base64: str; dry_run: bool = False


def _dt(v):
    if isinstance(v, dt.datetime): return v.replace(tzinfo=v.tzinfo or TZ)
    if isinstance(v, dt.date): return dt.datetime(v.year, v.month, v.day, tzinfo=TZ)
    s = str(v or "").strip()
    for f in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try: return dt.datetime.strptime(s, f).replace(tzinfo=TZ)
        except ValueError: pass
    raise ValueError(f"Thời gian '{s}' sai định dạng (dd/mm/yyyy HH:MM)")


def _num(v, name, integer=False):
    try: x = float(str(v).replace(",", ".").strip()) if not isinstance(v, (int, float)) else float(v)
    except Exception: raise ValueError(f"{name} phải là số")
    return int(x) if integer else x


def _find(conn, table, col, val, active_col=True):
    key = _norm(val)
    for r in conn.execute(f"SELECT * FROM {table}").fetchall():
        if _norm(r[col]) == key: return r


def _row_customer(conn, user, r):
    if _find(conn, "Customers", "name", r["name"]): raise ValueError("Khách hàng trùng tên đã có trong danh mục")
    typ = str(r.get("customer_type") or "Doanh nghiệp").strip()
    if typ not in ("Doanh nghiệp", "Cá nhân"): raise ValueError("Loại khách hàng phải là Doanh nghiệp hoặc Cá nhân")
    tax = str(r["tax_code"]).strip() if r.get("tax_code") not in (None, "") else None
    if tax and conn.execute("SELECT 1 FROM Customers WHERE tax_code=%s", (tax,)).fetchone(): raise ValueError("Mã số thuế đã tồn tại")
    x = conn.execute("INSERT INTO Customers(name,customer_type,phone,email,address,tax_code,created_at) VALUES(%s,%s,%s,%s,%s,%s,now()) RETURNING customer_id",
                     (str(r["name"]).strip(), typ, enc(str(r["phone"]).strip()), enc(str(r["email"]).strip()) if r.get("email") else None, str(r["address"]).strip(), tax)).fetchone()
    return x["customer_id"], None


def _row_location(conn, user, r):
    addr = geo.normalize(str(r["address"]))
    cust = None
    if r.get("customer"):
        cust = _find(conn, "Customers", "name", r["customer"])
        if not cust: raise ValueError(f"Không tìm thấy khách hàng '{r['customer']}'")
    typ = str(r.get("location_type") or "Khách hàng" if cust else r.get("location_type") or "Khác").strip()
    if typ not in ("Kho", "Khách hàng", "Bãi nghỉ", "Khác"): raise ValueError("Loại điểm không hợp lệ")
    warn = None
    if r.get("latitude") not in (None, "") and r.get("longitude") not in (None, ""):
        la, lo = _num(r["latitude"], "Vĩ độ"), _num(r["longitude"], "Kinh độ")
        if not (-90 <= la <= 90 and -180 <= lo <= 180): raise ValueError("Tọa độ ngoài phạm vi")
        prov = str(r.get("province") or "").strip() or geo.find_province(addr)
    else:
        g = geo.geocode(conn, addr, r.get("province"), user["user_id"])
        if not g["ok"]: raise ValueError("Không xác định được tọa độ: " + "; ".join(g["warnings"]))
        la, lo, prov = g["latitude"], g["longitude"], str(r.get("province") or "").strip() or g["province"]
        if g["precision"] != "địa chỉ": warn = f"Tọa độ chỉ ở mức {g['precision']} — cần kiểm tra"
    if not prov: raise ValueError("Thiếu tỉnh/thành và không suy ra được từ địa chỉ")
    if conn.execute("SELECT 1 FROM Locations WHERE address=%s AND province=%s", (addr, prov)).fetchone(): raise ValueError("Địa điểm đã tồn tại")
    x = conn.execute("INSERT INTO Locations(address,province,location_type,customer_id,latitude,longitude) VALUES(%s,%s,%s,%s,%s,%s) RETURNING location_id", (addr, prov, typ, cust and cust["customer_id"], la, lo)).fetchone()
    return x["location_id"], warn


def _row_order(conn, user, r):
    cust = _find(conn, "Customers", "name", r["customer"])
    if not cust: raise ValueError(f"Không tìm thấy khách hàng '{r['customer']}'")
    ct = _find(conn, "Cargo_Types", "name", r["cargo_type"]) or _find(conn, "Cargo_Types", "code", r["cargo_type"])
    if not ct: raise ValueError(f"Không tìm thấy loại hàng '{r['cargo_type']}'")
    pl, dl = _find(conn, "Locations", "address", r["pickup"]), _find(conn, "Locations", "address", r["delivery"])
    if not pl: raise ValueError(f"Không tìm thấy điểm lấy hàng '{r['pickup']}'")
    if not dl: raise ValueError(f"Không tìm thấy điểm giao hàng '{r['delivery']}'")
    d = dict(customer_id=cust["customer_id"], cargo_type_id=ct["cargo_type_id"], cargo_name=str(r["cargo_name"]).strip(), quantity=_num(r["quantity"], "Số lượng"),
             weight_kg=_num(r["weight_kg"], "Khối lượng"), volume_m3=_num(r["volume_m3"], "Thể tích"), pickup_location_id=pl["location_id"], delivery_location_id=dl["location_id"],
             pickup_from=_dt(r["pickup_from"]), pickup_to=_dt(r["pickup_to"]), delivery_from=_dt(r["delivery_from"]), delivery_to=_dt(r["delivery_to"]),
             freight_price=_num(r["freight_price"], "Cước"), priority=_num(r["priority"], "Ưu tiên", True) if r.get("priority") not in (None, "") else 3,
             note=str(r["note"]).strip() if r.get("note") else None, source_channel="Nhập Excel")
    if min(d["quantity"], d["weight_kg"], d["volume_m3"], d["freight_price"]) <= 0: raise ValueError("Số lượng, khối lượng, thể tích, cước phải > 0")
    if not 1 <= d["priority"] <= 5: raise ValueError("Ưu tiên phải từ 1 đến 5")
    return insert_order(conn, user, d, "Nhập Excel")["order_code"], None


ROWFN = {"customers": _row_customer, "locations": _row_location, "orders": _row_order}


@router.post("/api/import/{entity}")
def import_excel(entity: str, b: ImportIn, user=Depends(require("orders", "add")), conn=Depends(get_conn)):
    if entity not in SPECS: raise HTTPException(404, "Không có loại dữ liệu này")
    try: raw = base64.b64decode(b.data_base64.split(",", 1)[-1], validate=True)
    except Exception: raise HTTPException(422, "Dữ liệu tệp không hợp lệ")
    if len(raw) > 5 * 1024 * 1024: raise HTTPException(413, "Tệp quá lớn (tối đa 5 MB)")
    if not raw.startswith(b"PK\x03\x04"): raise HTTPException(415, "Chỉ nhận tệp Excel .xlsx")
    import openpyxl
    try: ws = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True).worksheets[0]
    except Exception: raise HTTPException(415, "Không đọc được tệp Excel")
    it = ws.iter_rows(values_only=True)
    head = next(it, None)
    if not head: raise HTTPException(422, "Tệp trống")
    spec = SPECS[entity]; col = {}
    for i, h in enumerate(head):
        k = _norm(re.sub(r"\*", "", str(h or "")))
        for key, label, _ in spec:
            if k == _norm(re.sub(r"\*", "", label)) or k == _norm(key): col[key] = i
    miss = [lab for key, lab, req in spec if req and key not in col]
    if miss: raise HTTPException(422, "Thiếu cột bắt buộc: " + ", ".join(miss))
    data = [(n, r) for n, r in enumerate(it, start=2) if any(c not in (None, "") for c in r)]
    if not data: raise HTTPException(422, "Không có dòng dữ liệu")
    if len(data) > MAX_ROWS: raise HTTPException(422, f"Tối đa {MAX_ROWS} dòng mỗi lần nhập")
    ok, errs, warns, created = 0, [], [], []
    with conn.transaction(force_rollback=b.dry_run):
        for n, r in data:
            rec = {key: (r[col[key]] if col[key] < len(r) else None) for key in col}
            try:
                for key, lab, req in spec:
                    if req and rec.get(key) in (None, ""): raise ValueError(f"Thiếu {lab}")
                with conn.transaction():
                    ref, w = ROWFN[entity](conn, user, rec)
                ok += 1; created.append(ref)
                if w: warns.append({"row": n, "message": w})
            except HTTPException as e: errs.append({"row": n, "message": str(e.detail)})
            except ValueError as e: errs.append({"row": n, "message": str(e)})
            except Exception as e: errs.append({"row": n, "message": str(getattr(e, "diag", None) and e.diag.message_primary or e)[:200]})
    out = {"entity": entity, "dry_run": b.dry_run, "total": len(data), "ok": ok, "failed": len(errs), "errors": errs[:200], "warnings": warns[:200], "created": created[:50]}
    if not b.dry_run:
        import json
        bt = conn.execute("INSERT INTO Import_Batches(entity,file_name,total_rows,ok_rows,failed_rows,errors,created_by) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING batch_id",
                          (entity, os.path.basename(b.file_name), len(data), ok, len(errs), json.dumps(errs[:200], ensure_ascii=False), user["user_id"])).fetchone()
        out["batch_id"] = bt["batch_id"]
        audit(conn, user["user_id"], "create", "Import_Batches", bt["batch_id"], {"entity": entity, "ok": ok, "failed": len(errs)})
    return out


@router.get("/api/import/batches")
def import_batches(user=Depends(require("orders")), conn=Depends(get_conn)):
    return rows(conn, "SELECT b.batch_id,b.entity,b.file_name,b.total_rows,b.ok_rows,b.failed_rows,b.created_at,u.full_name AS created_by FROM Import_Batches b LEFT JOIN Users u ON u.user_id=b.created_by ORDER BY b.batch_id DESC LIMIT 50")
