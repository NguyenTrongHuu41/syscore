"""Kinh tế vận tải: đơn giá chi phí có hiệu lực theo kỳ (FR-100), chi phí thực tế kèm chứng từ (FR-101/102),
nguyên nhân chênh lệch (FR-112), chi phí phát sinh chiều về (FR-113), đối chiếu dự kiến–thực tế (FR-116), so sánh phương án A/B (FR-119)."""
import datetime as dt
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .core import TxRoute, get_conn, require, audit, setting
from .logic import cat_ids, plan_cost
from .accounting import record_route

router = APIRouter(route_class=TxRoute)


def rows(conn, sql, params=()): return conn.execute(sql, params).fetchall()


# ===================== đơn giá (FR-100) =====================
@router.get("/api/finance/categories")
def categories(user=Depends(require("finance")), conn=Depends(get_conn)):
    return rows(conn, "SELECT category_id,code,name,is_direct FROM Cost_Categories ORDER BY category_id")


@router.get("/api/finance/cost-params")
def cost_params(user=Depends(require("finance")), conn=Depends(get_conn)):
    return rows(conn, """SELECT p.param_id,k.code,k.name AS category_name,p.vehicle_type_id,vt.name AS vehicle_type_name,p.unit_price,p.unit,p.valid_from,p.valid_to,
        (p.valid_from<=current_date AND (p.valid_to IS NULL OR p.valid_to>=current_date)) AS is_current
        FROM Cost_Parameters p JOIN Cost_Categories k USING(category_id) LEFT JOIN Vehicle_Types vt USING(vehicle_type_id) ORDER BY k.code,vt.name NULLS FIRST,p.valid_from DESC""")


class ParamIn(BaseModel):
    category_code: str
    vehicle_type_id: Optional[int] = None
    unit_price: float = Field(ge=0)
    unit: str = Field(min_length=1, max_length=20)
    valid_from: dt.date


@router.post("/api/finance/cost-params")
def add_param(b: ParamIn, user=Depends(require("finance", "add")), conn=Depends(get_conn)):
    """Đơn giá mới có hiệu lực từ ngày chỉ định; đơn giá đang áp dụng cùng khoản mục/loại xe tự kết thúc vào ngày liền trước."""
    cat = conn.execute("SELECT category_id FROM Cost_Categories WHERE code=%s", (b.category_code,)).fetchone()
    if not cat: raise HTTPException(404, "Không tìm thấy khoản mục chi phí")
    if b.vehicle_type_id and not conn.execute("SELECT 1 FROM Vehicle_Types WHERE vehicle_type_id=%s", (b.vehicle_type_id,)).fetchone():
        raise HTTPException(404, "Không tìm thấy loại xe")
    same = "category_id=%s AND vehicle_type_id IS NOT DISTINCT FROM %s"
    if conn.execute(f"SELECT 1 FROM Cost_Parameters WHERE {same} AND valid_from>=%s", (cat["category_id"], b.vehicle_type_id, b.valid_from)).fetchone():
        raise HTTPException(409, "Đã có đơn giá hiệu lực từ ngày này hoặc muộn hơn cho cùng khoản mục/loại xe. Hãy chọn ngày hiệu lực muộn hơn")
    conn.execute(f"UPDATE Cost_Parameters SET valid_to=%s,version=version+1 WHERE {same} AND valid_from<%s AND (valid_to IS NULL OR valid_to>=%s)",
                 (b.valid_from - dt.timedelta(days=1), cat["category_id"], b.vehicle_type_id, b.valid_from, b.valid_from))
    pid = conn.execute("INSERT INTO Cost_Parameters(category_id,vehicle_type_id,unit_price,unit,valid_from) VALUES(%s,%s,%s,%s,%s) RETURNING param_id",
                       (cat["category_id"], b.vehicle_type_id, b.unit_price, b.unit, b.valid_from)).fetchone()["param_id"]
    audit(conn, user["user_id"], "config", "Cost_Parameters", pid, {"khoản mục": b.category_code, "đơn giá": b.unit_price, "từ ngày": str(b.valid_from), "loại xe": b.vehicle_type_id})
    return {"param_id": pid}


# ===================== chi phí thực tế (FR-101/102/113) =====================
class CostIn(BaseModel):
    category_code: str
    amount: Optional[float] = Field(None, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)
    quantity: Optional[float] = Field(None, ge=0)
    incurred_at: dt.date
    document_ref: str = Field(min_length=1, max_length=500)
    note: Optional[str] = Field(None, max_length=255)
    is_backhaul_incremental: Optional[bool] = None
    customer_id: Optional[int] = None


def close_accounts(conn, trip, end, uid):
    tid = trip['trip_id']
    minutes = max(1, round((end - trip['actual_start']).total_seconds() / 60))
    km = record_route(conn, trip, end, minutes)
    source = 'GPS' if km is not None else 'Ước tính'
    if km is None:
        route = conn.execute("SELECT total_distance_km FROM Routes WHERE trip_id=%s AND route_type='Kế hoạch'", (tid,)).fetchone()
        km = float(route['total_distance_km']) if route else None
    vehicle = conn.execute('SELECT * FROM Vehicles WHERE vehicle_id=%s', (trip['vehicle_id'],)).fetchone()
    amounts = plan_cost(conn, vehicle, km or 0, minutes)
    ids = cat_ids(conn)
    for code in ('FUEL', 'WEAR', 'DRV'):
        if km is None and code != 'DRV':
            continue
        conn.execute("""INSERT INTO Costs(trip_id,category_id,nature,amount,calculated_amount,incurred_at,is_backhaul_incremental,recorded_by,data_source,note)
            VALUES(%s,%s,'Thực tế',%s,%s,now(),%s,%s,%s,%s)""",
            (tid, ids[code], amounts[code], amounts[code], trip['direction'] == 'về', uid, source,
             f'Định mức · {minutes} phút' if code == 'DRV' else f'Định mức · {km} km'))
    return {**refresh_actual(conn, tid, uid), 'distance_km': km, 'distance_source': source}


def refresh_actual(conn, tid, uid):
    # Chứng từ thay thế định mức cùng khoản mục; xóa chứng từ cuối khôi phục đúng giá lúc chốt.
    conn.execute("""UPDATE Costs SET calculated_amount=amount WHERE trip_id=%s AND nature='Thực tế'
        AND data_source='Giả lập' AND calculated_amount IS NULL AND category_id IN
        (SELECT category_id FROM Cost_Categories WHERE code IN ('FUEL','WEAR','DRV'))""", (tid,))
    conn.execute("""UPDATE Costs c SET amount=CASE WHEN EXISTS (
        SELECT FROM Costs m WHERE m.trip_id=c.trip_id AND m.category_id=c.category_id
        AND m.nature='Thực tế' AND m.data_source='Nhập tay') THEN 0 ELSE c.calculated_amount END
        WHERE c.trip_id=%s AND c.calculated_amount IS NOT NULL""", (tid,))
    totals = conn.execute("""SELECT coalesce(sum(amount),0) AS cost,
        CASE WHEN bool_or(data_source IN ('Ước tính','Giả lập') AND amount>0) THEN 'Ước tính'
             WHEN bool_or(data_source='GPS' AND amount>0) THEN 'GPS' ELSE 'Nhập tay' END AS source
        FROM Costs WHERE trip_id=%s AND nature='Thực tế'""", (tid,)).fetchone()
    cost = totals['cost']
    rev = conn.execute("""SELECT coalesce(sum(x.actual_revenue),0) AS revenue FROM Trip_Orders x
        WHERE trip_id=%s AND is_active AND EXISTS (SELECT FROM Trip_Stops s WHERE s.trip_id=x.trip_id
        AND s.order_id=x.order_id AND s.stop_type='Giao hàng' AND s.result IN ('Thành công','Một phần'))""", (tid,)).fetchone()['revenue']
    conn.execute("""INSERT INTO Economic_Results(trip_id,nature,revenue,total_cost,contribution_profit,calculated_at,calculated_by,data_source)
        VALUES(%s,'Thực tế',%s,%s,%s,now(),%s,%s) ON CONFLICT(trip_id,nature) DO UPDATE SET
        revenue=excluded.revenue,total_cost=excluded.total_cost,contribution_profit=excluded.contribution_profit,
        calculated_at=now(),calculated_by=excluded.calculated_by,data_source=excluded.data_source""", (tid, rev, cost, rev - cost, uid, totals['source']))
    return {'revenue': float(rev), 'cost': float(cost), 'profit': float(rev - cost), 'data_source': totals['source']}


@router.get('/api/trips/{tid}/cost-customers')
def cost_customers(tid: int, user=Depends(require('finance')), conn=Depends(get_conn)):
    return rows(conn, """SELECT DISTINCT c.customer_id,c.name FROM Trip_Orders x JOIN Orders o USING(order_id)
        JOIN Customers c USING(customer_id) WHERE x.trip_id=%s AND x.is_active ORDER BY c.name""", (tid,))


@router.post("/api/trips/{tid}/costs")
def add_cost(tid: int, b: CostIn, user=Depends(require("finance", "add")), conn=Depends(get_conn)):
    t = conn.execute("SELECT trip_id,status,direction FROM Trips WHERE trip_id=%s FOR UPDATE", (tid,)).fetchone()
    if not t: raise HTTPException(404, "Không tìm thấy chuyến")
    if t["status"] not in ("Đang vận chuyển", "Tạm dừng", "Hoàn thành"): raise HTTPException(409, f"Chuyến đang '{t['status']}', chưa thể ghi chi phí thực tế")
    cat = conn.execute("SELECT category_id FROM Cost_Categories WHERE code=%s", (b.category_code,)).fetchone()
    if not cat: raise HTTPException(404, "Không tìm thấy khoản mục chi phí")
    if b.amount is None and (b.unit_price is None or b.quantity is None): raise HTTPException(422, "Nhập số tiền, hoặc đơn giá và số lượng")
    amount = round(b.amount if b.amount is not None else b.unit_price * b.quantity, 2)
    if b.unit_price is not None and b.quantity is not None and abs(round(b.unit_price * b.quantity, 2) - amount) > 0.005: raise HTTPException(422, "Số tiền không khớp đơn giá × số lượng")
    inc = b.is_backhaul_incremental if b.is_backhaul_incremental is not None else (t["direction"] == "về")
    if b.customer_id is not None and not conn.execute("""SELECT FROM Trip_Orders x JOIN Orders o USING(order_id)
            WHERE x.trip_id=%s AND x.is_active AND o.customer_id=%s""", (tid, b.customer_id)).fetchone():
        raise HTTPException(422, 'Khách hàng không có đơn còn hiệu lực trên chuyến')
    cid = conn.execute("""INSERT INTO Costs(trip_id,category_id,nature,unit_price,quantity,amount,incurred_at,note,is_backhaul_incremental,document_ref,recorded_by,data_source,customer_id)
                          VALUES(%s,%s,'Thực tế',%s,%s,%s,%s,%s,%s,%s,%s,'Nhập tay',%s) RETURNING cost_id""",
                       (tid, cat["category_id"], b.unit_price, b.quantity, amount, b.incurred_at, b.note, inc, b.document_ref, user["user_id"], b.customer_id)).fetchone()["cost_id"]
    audit(conn, user["user_id"], "create", "Costs", cid, {"chuyến": tid, "khoản mục": b.category_code, "số tiền": amount, "chứng từ": b.document_ref})
    econ = refresh_actual(conn, tid, user["user_id"]) if t["status"] == "Hoàn thành" else None
    return {"cost_id": cid, "amount": amount, "economics": econ}


@router.get("/api/trips/{tid}/costs")
def list_costs(tid: int, user=Depends(require("finance")), conn=Depends(get_conn)):
    return rows(conn, """SELECT c.cost_id,c.nature,k.code,k.name,c.amount,c.unit_price,c.quantity,c.incurred_at,c.document_ref,c.note,c.is_backhaul_incremental,c.data_source,u.full_name AS recorded_by,
        c.calculated_amount,c.customer_id,cu.name AS customer_name FROM Costs c JOIN Cost_Categories k USING(category_id)
        LEFT JOIN Customers cu ON cu.customer_id=c.customer_id LEFT JOIN Users u ON u.user_id=c.recorded_by WHERE c.trip_id=%s ORDER BY c.nature,c.cost_id""", (tid,))


@router.delete("/api/costs/{cid}")
def delete_cost(cid: int, user=Depends(require("finance", "edit")), conn=Depends(get_conn)):
    conn.execute('SELECT trip_id FROM Trips WHERE trip_id=(SELECT trip_id FROM Costs WHERE cost_id=%s) FOR UPDATE', (cid,))
    c = conn.execute("SELECT * FROM Costs WHERE cost_id=%s FOR UPDATE", (cid,)).fetchone()
    if not c: raise HTTPException(404, "Không tìm thấy khoản chi phí")
    if c["nature"] != "Thực tế" or c["data_source"] != "Nhập tay": raise HTTPException(409, "Chỉ xóa được khoản chi phí thực tế nhập tay; khoản do hệ thống tính phải giữ nguyên")
    if conn.execute("SELECT 1 FROM Cost_Variance_Notes WHERE cost_id=%s", (cid,)).fetchone(): raise HTTPException(409, "Khoản này đang được dùng làm căn cứ cho ghi chú chênh lệch")
    conn.execute("DELETE FROM Costs WHERE cost_id=%s", (cid,))
    audit(conn, user["user_id"], "delete", "Costs", cid, None, {"chuyến": c["trip_id"], "số tiền": float(c["amount"]), "chứng từ": c["document_ref"]})
    st = conn.execute("SELECT status FROM Trips WHERE trip_id=%s", (c["trip_id"],)).fetchone()["status"]
    if st == "Hoàn thành": refresh_actual(conn, c["trip_id"], user["user_id"])
    return {"ok": True}


# ===================== chênh lệch dự kiến – thực tế (FR-112/116) =====================
def variance(conn, tid):
    thr = setting(conn, "variance_note_pct", 10)
    data = rows(conn, """SELECT k.category_id,k.code,k.name,
        coalesce(sum(c.amount) FILTER (WHERE c.nature='Dự kiến'),0) AS planned, coalesce(sum(c.amount) FILTER (WHERE c.nature='Thực tế'),0) AS actual,
        coalesce(sum(c.amount) FILTER (WHERE c.nature='Thực tế' AND c.is_backhaul_incremental),0) AS actual_backhaul_incremental
        FROM Cost_Categories k JOIN Costs c USING(category_id) WHERE c.trip_id=%s GROUP BY k.category_id,k.code,k.name ORDER BY k.category_id""", (tid,))
    notes = {r["category_id"]: r for r in rows(conn, "SELECT n.category_id,n.cause,n.recorded_at,u.full_name FROM Cost_Variance_Notes n JOIN Users u ON u.user_id=n.recorded_by WHERE n.trip_id=%s", (tid,))}
    out = []
    for r in data:
        p, a = float(r["planned"]), float(r["actual"]); diff = a - p
        pct = round(100 * diff / p, 1) if p else (None if not diff else 100.0)
        n = notes.get(r["category_id"])
        out.append({"code": r["code"], "name": r["name"], "planned": p, "actual": a, "diff": diff, "pct": pct, "actual_backhaul_incremental": float(r["actual_backhaul_incremental"]),
                    "needs_note": bool(diff) and (pct is None or abs(pct) >= thr) and not n, "cause": n["cause"] if n else None, "noted_by": n["full_name"] if n else None})
    tot = {"planned": sum(x["planned"] for x in out), "actual": sum(x["actual"] for x in out)}
    tot["diff"] = tot["actual"] - tot["planned"]; tot["pct"] = round(100 * tot["diff"] / tot["planned"], 1) if tot["planned"] else None
    return {"threshold_pct": thr, "items": out, "total": tot}


@router.get("/api/trips/{tid}/variance")
def trip_variance(tid: int, user=Depends(require("finance")), conn=Depends(get_conn)):
    if not conn.execute("SELECT 1 FROM Trips WHERE trip_id=%s", (tid,)).fetchone(): raise HTTPException(404, "Không tìm thấy chuyến")
    return variance(conn, tid)


class NoteIn(BaseModel):
    category_code: str
    cause: str = Field(min_length=5, max_length=500)


@router.post("/api/trips/{tid}/variance-notes")
def variance_note(tid: int, b: NoteIn, user=Depends(require("finance", "edit")), conn=Depends(get_conn)):
    v = {x["code"]: x for x in variance(conn, tid)["items"]}
    if b.category_code not in v or not v[b.category_code]["diff"]: raise HTTPException(409, "Khoản mục này không có chênh lệch để ghi nguyên nhân")
    cid = cat_ids(conn)[b.category_code]
    if not conn.execute("UPDATE Cost_Variance_Notes SET cause=%s,recorded_by=%s,recorded_at=now() WHERE trip_id=%s AND category_id=%s RETURNING 1", (b.cause, user["user_id"], tid, cid)).fetchone():
        conn.execute("INSERT INTO Cost_Variance_Notes(trip_id,category_id,cause,recorded_by,recorded_at) VALUES(%s,%s,%s,%s,now())", (tid, cid, b.cause, user["user_id"]))
    audit(conn, user["user_id"], "update", "Cost_Variance_Notes", f"{tid}/{b.category_code}", {"nguyên nhân": b.cause})
    return {"ok": True}


# ===================== so sánh phương án A/B (FR-119, FR-113) =====================
@router.get("/api/results/{rid}/compare")
def compare_ab(rid: int, user=Depends(require("planning")), conn=Depends(get_conn)):
    """A: điều phối thông thường (xe quay về rỗng). B: phương án ghép đơn chiều về. Cùng xe, tài xế, điểm xuất phát/kết thúc, đơn giá và khung giờ."""
    r = conn.execute("""SELECT o.*,pr.run_type,pr.base_trip_id,pr.run_id AS rid,pr.planned_start,pr.end_location_id FROM Optimization_Results o JOIN Planning_Runs pr USING(run_id) WHERE o.result_id=%s""", (rid,)).fetchone()
    if not r: raise HTTPException(404, "Không tìm thấy phương án")
    if r["run_type"] != "Chiều về": raise HTTPException(422, "So sánh A/B áp dụng cho phương án chiều về")
    base_cost = float(conn.execute("SELECT coalesce(sum(amount),0) AS s FROM Plan_Costs WHERE owner_type='Cơ sở' AND run_id=%s", (r["rid"],)).fetchone()["s"])
    base_rt = conn.execute("SELECT total_distance_km,total_duration_min FROM Routes WHERE owner_type='Cơ sở' AND run_id=%s", (r["rid"],)).fetchone()
    cost_b = float(r["total_cost"]); rev_b = float(r["total_revenue"]); km_b = float(r["total_distance_km"])
    km_a = float(base_rt["total_distance_km"]) if base_rt else None
    loaded_km = max(0.0, km_b - (km_a or 0))
    a = {"name": "Phương án A — điều phối thông thường (về rỗng)", "revenue": 0.0, "cost": base_cost, "profit": -base_cost, "distance_km": km_a, "empty_km": km_a, "orders": 0}
    b = {"name": "Phương án B — ghép đơn chiều về", "revenue": rev_b, "cost": cost_b, "profit": rev_b - cost_b, "distance_km": km_b,
         "empty_km": max(0.0, km_a - float(r["empty_km_saved"] or 0)) if km_a is not None else None,
         "orders": conn.execute("SELECT count(*) AS n FROM Backhaul_Matches WHERE result_id=%s", (rid,)).fetchone()["n"]}
    inc_cost = cost_b - base_cost
    return {"result_id": rid, "status": r["status"], "A": a, "B": b,
            "delta": {"revenue": rev_b, "incremental_cost": inc_cost, "incremental_profit": rev_b - inc_cost, "extra_km": loaded_km, "empty_km_saved": float(r["empty_km_saved"] or 0),
                      "profit_improvement": b["profit"] - a["profit"]},
            "conditions": {"vehicle_trip": r["base_trip_id"], "planned_start": r["planned_start"], "end_location_id": r["end_location_id"], "cung_don_gia": True},
            "note": "Chi phí chạy về rỗng vẫn phát sinh ở cả hai phương án; chi phí phát sinh thêm của B = chi phí B − chi phí A."}
