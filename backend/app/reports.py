"""Báo cáo và dashboard: chỉ tiêu có định nghĩa thống nhất, mẫu báo cáo, lọc/nhóm, so sánh kỳ, truy xuất dữ liệu nguồn, báo cáo chiều về,
xuất Excel/PDF có kiểm soát quyền và ghi nhật ký. FR-157/164–173, NFR-039."""
import datetime as dt, io, os
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from .core import TxRoute, get_conn, require, audit

router = APIRouter(route_class=TxRoute)
TZ = "Asia/Ho_Chi_Minh"


def rows(conn, sql, params=()): return conn.execute(sql, params).fetchall()


# Định nghĩa chỉ tiêu: biểu thức tổng hợp trên CTE t, điều kiện chọn các chuyến cấu thành (dùng khi truy xuất nguồn)
IND = {
    "TRIPS": ("count(*)", "TRUE"),
    "TRIPS_DONE": ("count(*) FILTER (WHERE status='Hoàn thành')", "status='Hoàn thành'"),
    "ORDERS": ("coalesce(sum(n_orders),0)", "n_orders>0"),
    "KM": ("round(coalesce(sum(km),0)::numeric,1)", "km IS NOT NULL"),
    "LOAD_UTIL": ("round(avg(100*w/nullif(cap,0))::numeric,1)", "w>0"),
    "ON_TIME": ("round((100.0*sum(d_ontime)/nullif(sum(d_stops),0))::numeric,1)", "d_stops>0"),
    "REVENUE": ("coalesce(sum(a_rev),0)", "a_rev IS NOT NULL"),
    "COST": ("coalesce(sum(a_cost),0)", "a_cost IS NOT NULL"),
    "PROFIT": ("coalesce(sum(a_profit),0)", "a_profit IS NOT NULL"),
    "MARGIN": ("round((100.0*sum(a_profit)/nullif(sum(a_rev),0))::numeric,1)", "a_rev IS NOT NULL"),
    "REV_PER_KM": ("round((sum(a_rev)/nullif(sum(km) FILTER (WHERE a_rev IS NOT NULL),0))::numeric,0)", "a_rev IS NOT NULL"),
    "COST_PER_KM": ("round((sum(a_cost)/nullif(sum(km) FILTER (WHERE a_cost IS NOT NULL),0))::numeric,0)", "a_cost IS NOT NULL"),
    "PLAN_PROFIT": ("coalesce(sum(p_rev-p_cost),0)", "p_rev IS NOT NULL"),
    "COST_VARIANCE": ("coalesce(sum(a_cost-p_cost) FILTER (WHERE a_cost IS NOT NULL AND p_cost IS NOT NULL),0)", "a_cost IS NOT NULL AND p_cost IS NOT NULL"),
    "BACKHAUL_TRIPS": ("count(*) FILTER (WHERE direction='về')", "direction='về'"),
    "BACKHAUL_PROFIT": ("coalesce(sum(a_profit) FILTER (WHERE direction='về'),0)", "direction='về' AND a_profit IS NOT NULL"),
    "EMPTY_KM_SAVED": ("round(coalesce(sum(empty_saved),0)::numeric,1)", "empty_saved>0"),
}
GROUPS = {
    "none": ("'Tổng'", None),
    "day": (f"to_char(date_trunc('day', ts AT TIME ZONE '{TZ}'),'YYYY-MM-DD')", "Ngày"),
    "week": (f"to_char(date_trunc('week', ts AT TIME ZONE '{TZ}'),'YYYY-MM-DD')", "Tuần (bắt đầu từ)"),
    "month": (f"to_char(date_trunc('month', ts AT TIME ZONE '{TZ}'),'YYYY-MM')", "Tháng"),
    "vehicle": ("plate_no", "Xe"),
    "driver": ("driver_name", "Tài xế"),
    "direction": ("direction", "Chiều"),
    "vehicle_type": ("vehicle_type_name", "Loại xe"),
}


class Filt(BaseModel):
    date_from: dt.date
    date_to: dt.date
    direction: Optional[str] = None
    vehicle_id: Optional[int] = None
    driver_id: Optional[int] = None
    vehicle_type_id: Optional[int] = None
    customer_id: Optional[int] = None


def _cte(f: Filt, extra_where=""):
    if f.date_to < f.date_from or (f.date_to - f.date_from).days > 800:
        raise HTTPException(422, "Khoảng thời gian không hợp lệ hoặc vượt quá 800 ngày")
    w = ["tr.status<>'Đã hủy'", f"COALESCE(tr.actual_start,tr.planned_start)>=(%s::date::timestamp AT TIME ZONE '{TZ}')",
         f"COALESCE(tr.actual_start,tr.planned_start)<((%s::date + 1)::timestamp AT TIME ZONE '{TZ}')"]
    p = [f.date_from, f.date_to]
    for col, val in (("tr.direction", f.direction), ("tr.vehicle_id", f.vehicle_id), ("tr.driver_id", f.driver_id), ("v.vehicle_type_id", f.vehicle_type_id)):
        if val is not None: w.append(f"{col}=%s"); p.append(val)
    p.append(f.customer_id)
    # Mỗi đơn đóng góp khối lượng thực lấy trên từng chặng đến điểm dỡ. Làm tròn lũy kế để không lệch tổng.
    sql = f"""WITH base AS (
        SELECT tr.trip_id,tr.trip_code,tr.direction,tr.status,COALESCE(tr.actual_start,tr.planned_start) AS ts,tr.vehicle_id,tr.driver_id,v.plate_no,
        v.vehicle_type_id,vt.name AS vehicle_type_name,d.full_name AS driver_name,v.max_payload_kg AS cap,
        ea.total_cost,ep.revenue AS plan_rev,ep.total_cost AS plan_cost,ra.route_id AS actual_route,
        coalesce(ra.total_distance_km,rt.total_distance_km) AS km,
        CASE WHEN ra.route_id IS NOT NULL THEN 'GPS' WHEN rt.route_id IS NOT NULL THEN 'Ước tính' ELSE 'Thiếu' END AS distance_source,
        (SELECT coalesce(sum(r.empty_km_saved),0) FROM Result_Vehicles rv JOIN Optimization_Results r USING(result_id) WHERE rv.backhaul_trip_id=tr.trip_id) AS empty_saved
        FROM Trips tr JOIN Vehicles v USING(vehicle_id) JOIN Drivers d ON d.driver_id=tr.driver_id LEFT JOIN Vehicle_Types vt ON vt.vehicle_type_id=v.vehicle_type_id
        LEFT JOIN Economic_Results ea ON ea.trip_id=tr.trip_id AND ea.nature='Thực tế' LEFT JOIN Economic_Results ep ON ep.trip_id=tr.trip_id AND ep.nature='Dự kiến'
        LEFT JOIN Routes rt ON rt.trip_id=tr.trip_id AND rt.route_type='Kế hoạch'
        LEFT JOIN Routes ra ON ra.trip_id=tr.trip_id AND ra.route_type='Thực tế' WHERE {' AND '.join(w)}),
    target AS (SELECT %s::bigint AS cid),
    loads AS (
        SELECT x.trip_id,o.customer_id,o.weight_kg,o.delivery_to,g.actual_arrival,
            coalesce(o.freight_price,0)+coalesce(o.other_revenue,0) AS planned,
            CASE WHEN g.result IN ('Thành công','Một phần') THEN x.actual_revenue END AS delivered,
            CASE WHEN l.result IN ('Thành công','Một phần') AND g.result IS NOT NULL AND l.picked_weight_kg>0
                 AND leg.n=g.sequence_no-l.sequence_no AND leg.km>0 THEN l.picked_weight_kg*leg.km/1000 END AS tkm
        FROM base b JOIN Trip_Orders x USING(trip_id) JOIN Orders o USING(order_id)
        LEFT JOIN Trip_Stops l ON l.trip_id=x.trip_id AND l.order_id=x.order_id AND l.stop_type='Lấy hàng'
        LEFT JOIN Trip_Stops g ON g.trip_id=x.trip_id AND g.order_id=x.order_id AND g.stop_type='Giao hàng'
        LEFT JOIN LATERAL (SELECT count(*) AS n,sum(rd.distance_km) AS km FROM Route_Details rd
            WHERE rd.route_id=b.actual_route AND rd.sequence_no>=l.sequence_no AND rd.sequence_no<g.sequence_no) leg ON true
        WHERE x.is_active),
    shares AS (
        SELECT trip_id,customer_id,sum(tkm) AS own_tkm,
            CASE WHEN count(*)=count(tkm) THEN sum(tkm) END AS valid_tkm,
            sum(planned) AS planned,sum(delivered) AS delivered,sum(weight_kg) AS weight,count(*) AS orders,
            count(actual_arrival) AS stops,count(*) FILTER(WHERE actual_arrival<=delivery_to) AS ontime
        FROM loads GROUP BY trip_id,customer_id),
    weights AS (
        SELECT s.*,CASE WHEN bool_and(valid_tkm IS NOT NULL) OVER (PARTITION BY trip_id)
            THEN sum(valid_tkm) OVER (PARTITION BY trip_id) END AS total_tkm,
            sum(valid_tkm) OVER (PARTITION BY trip_id ORDER BY customer_id) AS running
        FROM shares s),
    selected AS (
        SELECT trip_id,sum(planned) AS planned,sum(delivered) AS delivered,sum(weight) AS weight,sum(orders) AS orders,
            sum(stops) AS stops,sum(ontime) AS ontime,max(total_tkm) AS total_tkm,sum(own_tkm) AS own_tkm,
            max(running)/nullif(max(total_tkm),0) AS upper_share,
            (max(running)-sum(own_tkm))/nullif(max(total_tkm),0) AS lower_share
        FROM weights CROSS JOIN target WHERE cid IS NULL OR customer_id=cid GROUP BY trip_id),
    cost_split AS (
        SELECT c.trip_id,sum(c.amount) FILTER (WHERE c.customer_id IS NULL) AS shared,
            sum(c.amount) FILTER (WHERE c.customer_id=cid OR cid IS NULL AND c.customer_id IS NOT NULL) AS direct,
            sum(c.amount) FILTER (WHERE c.customer_id IS NOT NULL AND s.customer_id IS NULL) AS orphan
        FROM Costs c JOIN base b USING(trip_id) CROSS JOIN target LEFT JOIN shares s ON s.trip_id=c.trip_id AND s.customer_id=c.customer_id
        WHERE c.nature='Thực tế' GROUP BY c.trip_id),
    allocated AS (
        SELECT b.*,coalesce(s.orders,0) AS n_orders,coalesce(s.weight,0) AS w,coalesce(s.stops,0) AS d_stops,coalesce(s.ontime,0) AS d_ontime,
            CASE WHEN b.status='Hoàn thành' THEN coalesce(s.delivered,0) END AS a_rev,
            CASE WHEN cid IS NULL THEN b.plan_rev WHEN b.plan_rev IS NOT NULL THEN s.planned END AS p_rev,
            CASE WHEN cid IS NULL THEN b.plan_cost ELSE round(b.plan_cost*s.upper_share,2)-round(b.plan_cost*s.lower_share,2) END AS p_cost,
            CASE WHEN b.status='Hoàn thành' THEN s.own_tkm END AS tonne_km,
            CASE WHEN b.status='Hoàn thành' THEN coalesce(c.direct,0)-CASE WHEN cid IS NULL THEN coalesce(c.orphan,0) ELSE 0 END ELSE 0 END AS direct_cost,
            CASE WHEN b.status='Hoàn thành' THEN coalesce(c.orphan,0)+CASE WHEN c.trip_id IS NULL THEN coalesce(b.total_cost,0)
                WHEN s.total_tkm IS NULL THEN coalesce(c.shared,0) ELSE 0 END ELSE 0 END AS unallocated_cost,
            CASE WHEN b.status='Hoàn thành' THEN CASE WHEN cid IS NULL THEN b.total_cost ELSE coalesce(c.direct,0)+
                coalesce(round(c.shared*s.upper_share,2)-round(c.shared*s.lower_share,2),0) END END AS a_cost
        FROM base b CROSS JOIN target LEFT JOIN selected s USING(trip_id) LEFT JOIN cost_split c USING(trip_id)
        WHERE cid IS NULL OR s.orders>0),
    t AS (SELECT *,a_rev-a_cost AS a_profit FROM allocated) """
    return sql, p


def run_report(conn, codes, f: Filt, group="none", *, scenario=None):
    for c in codes:
        if c not in IND: raise HTTPException(422, f"Chỉ tiêu không tồn tại: {c}")
    if group not in GROUPS: raise HTTPException(422, "Cách nhóm không hợp lệ")
    if f.date_to < f.date_from: raise HTTPException(422, "Khoảng thời gian không hợp lệ")
    if (f.date_to - f.date_from).days > 800: raise HTTPException(422, "Khoảng thời gian tối đa 800 ngày")
    cte, p = _cte(f); key = GROUPS[group][0]
    sel = ", ".join(f"{IND[c][0]} AS \"{c}\"" for c in codes)
    data = rows(conn, f"{cte} SELECT {key} AS k, {sel} FROM t GROUP BY 1 ORDER BY 1", p)
    tot = rows(conn, f"""{cte} SELECT {sel},count(*) FILTER(WHERE distance_source='GPS') AS gps_trips,
        count(*) FILTER(WHERE distance_source='Ước tính') AS estimated_trips,
        count(*) FILTER(WHERE distance_source='Thiếu') AS missing_trips,
        coalesce(sum(direct_cost),0) AS direct_cost,coalesce(sum(unallocated_cost),0) AS unallocated_cost,
        coalesce(sum(a_cost-direct_cost),0) AS remaining_cost,sum(tonne_km) AS tonne_km FROM t""", p)[0]
    accounting = {k: _n(tot[k]) for k in ('gps_trips','estimated_trips','missing_trips','direct_cost','unallocated_cost','tonne_km')}
    accounting['shared_cost'] = _n(tot['remaining_cost'] - (tot['unallocated_cost'] if f.customer_id is None else 0))
    notes = [f"Quãng đường: GPS {tot['gps_trips']} chuyến · Ước tính theo kế hoạch {tot['estimated_trips']} · Thiếu {tot['missing_trips']}. Chi phí tự tính theo định mức.",
             "Kết quả lập kế hoạch không phải điều phối GPS thời gian thực.",
             "Dữ liệu giả lập chỉ chứng minh khả năng của mô hình trong kịch bản đã thử."]
    if scenario:
        notes.insert(0, f'GIẢ LẬP · Kịch bản {scenario}: đơn hàng, chi phí và kết quả đánh giá không phải số liệu kinh doanh.')
    if f.customer_id is not None:
        notes.append(f'Khách hàng #{f.customer_id}: chỉ đơn còn hiệu lực, doanh thu thực giao. Km và km rỗng tiết kiệm tính trên cả chuyến liên quan.')
    measured = 'chưa đủ dữ liệu' if tot['tonne_km'] is None else f"{tot['tonne_km']:,.3f} tấn-km"
    notes.append(f"Trực tiếp: {tot['direct_cost']:,.2f} ₫ · Chung đã phân bổ theo tấn-km thực chở từng chặng: {accounting['shared_cost']:,.2f} ₫ · Đo được: {measured}.")
    notes.append(f"Chưa phân bổ trên các chuyến liên quan: {tot['unallocated_cost']:,.2f} ₫ (thiếu dữ liệu chặng, tải hoặc khách; không tính vào chi phí riêng của khách).")
    cat = {r["indicator_code"]: r for r in rows(conn, "SELECT * FROM Indicator_Catalog WHERE indicator_code = ANY(%s)", (list(codes),))}
    return {"group": group, "group_label": GROUPS[group][1], "filters": f.model_dump(mode="json"), "accounting": accounting, "notes": notes,
            "columns": [{"code": c, "name": cat[c]["name"], "unit": cat[c]["unit"]} for c in codes if c in cat],
            "rows": [{"key": r["k"], **{c: _n(r[c]) for c in codes}} for r in data], "totals": {c: _n(tot[c]) for c in codes}}


def _n(v):
    return float(v) if v is not None and not isinstance(v, (int, float)) else v


def _filt(date_from, date_to, direction=None, vehicle_id=None, driver_id=None, vehicle_type_id=None, customer_id=None):
    return Filt(date_from=date_from, date_to=date_to, direction=direction, vehicle_id=vehicle_id, driver_id=driver_id, vehicle_type_id=vehicle_type_id, customer_id=customer_id)


def period_range(ptype, on: dt.date, dfrom=None, dto=None):
    if ptype == "Ngày": return on, on
    if ptype == "Tuần": s = on - dt.timedelta(days=on.weekday()); return s, s + dt.timedelta(days=6)
    if ptype == "Tháng": s = on.replace(day=1); e = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1); return s, e
    if ptype == "Quý":
        m = 3 * ((on.month - 1) // 3) + 1; s = dt.date(on.year, m, 1); e = (dt.date(on.year + (m == 10), (m + 3 - 1) % 12 + 1, 1)) - dt.timedelta(days=1); return s, e
    if ptype == "Năm": return dt.date(on.year, 1, 1), dt.date(on.year, 12, 31)
    if not dfrom or not dto: raise HTTPException(422, "Mẫu báo cáo 'Tùy chọn' cần ngày bắt đầu và kết thúc")
    return dfrom, dto


# ===================== danh mục chỉ tiêu, mẫu báo cáo (FR-157) =====================
@router.get("/api/reports/indicators")
def indicators(user=Depends(require("reports")), conn=Depends(get_conn)):
    return rows(conn, "SELECT indicator_code,name,unit,description FROM Indicator_Catalog ORDER BY indicator_code")


def _tpl(conn, tid=None):
    q = "SELECT t.template_id,t.code,t.name,t.description,t.period_type,t.is_active,coalesce(array_agg(i.indicator_code ORDER BY i.display_order) FILTER (WHERE i.indicator_code IS NOT NULL),'{}') AS indicators FROM Report_Templates t LEFT JOIN Report_Template_Indicators i USING(template_id)"
    if tid: return rows(conn, q + " WHERE t.template_id=%s GROUP BY t.template_id", (tid,))
    return rows(conn, q + " GROUP BY t.template_id ORDER BY t.template_id")


@router.get("/api/report-templates")
def templates(user=Depends(require("reports")), conn=Depends(get_conn)):
    return _tpl(conn)


class TplIn(BaseModel):
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=3, max_length=150)
    description: Optional[str] = Field(None, max_length=500)
    period_type: str = Field(pattern="^(Ngày|Tuần|Tháng|Quý|Năm|Tùy chọn)$")
    indicators: List[str] = Field(min_length=1, max_length=20)
    is_active: bool = True


def _check_ind(conn, codes):
    if len(set(codes)) != len(codes): raise HTTPException(422, "Chỉ tiêu bị trùng trong mẫu")
    have = {r["indicator_code"] for r in rows(conn, "SELECT indicator_code FROM Indicator_Catalog WHERE indicator_code = ANY(%s)", (codes,))}
    miss = [c for c in codes if c not in have or c not in IND]
    if miss: raise HTTPException(422, f"Chỉ tiêu không tồn tại: {', '.join(miss)}")


def _set_ind(conn, tid, codes):
    conn.execute("DELETE FROM Report_Template_Indicators WHERE template_id=%s", (tid,))
    for i, c in enumerate(codes, start=1): conn.execute("INSERT INTO Report_Template_Indicators(template_id,indicator_code,display_order) VALUES(%s,%s,%s)", (tid, c, i))


@router.post("/api/report-templates")
def tpl_create(b: TplIn, user=Depends(require("admin", "add")), conn=Depends(get_conn)):
    _check_ind(conn, b.indicators)
    if conn.execute("SELECT 1 FROM Report_Templates WHERE code=%s", (b.code,)).fetchone(): raise HTTPException(409, "Mã mẫu đã tồn tại")
    tid = conn.execute("INSERT INTO Report_Templates(code,name,description,period_type,is_active) VALUES(%s,%s,%s,%s,%s) RETURNING template_id", (b.code, b.name, b.description, b.period_type, b.is_active)).fetchone()["template_id"]
    _set_ind(conn, tid, b.indicators); audit(conn, user["user_id"], "create", "Report_Templates", tid, b.model_dump()); return {"template_id": tid}


@router.put("/api/report-templates/{tid}")
def tpl_update(tid: int, b: TplIn, user=Depends(require("admin", "edit")), conn=Depends(get_conn)):
    _check_ind(conn, b.indicators)
    if not conn.execute("SELECT 1 FROM Report_Templates WHERE template_id=%s FOR UPDATE", (tid,)).fetchone(): raise HTTPException(404, "Không tìm thấy mẫu")
    if conn.execute("SELECT 1 FROM Report_Templates WHERE code=%s AND template_id<>%s", (b.code, tid)).fetchone(): raise HTTPException(409, "Mã mẫu đã tồn tại")
    conn.execute("UPDATE Report_Templates SET code=%s,name=%s,description=%s,period_type=%s,is_active=%s,version=version+1 WHERE template_id=%s", (b.code, b.name, b.description, b.period_type, b.is_active, tid))
    _set_ind(conn, tid, b.indicators); audit(conn, user["user_id"], "update", "Report_Templates", tid, b.model_dump()); return {"ok": True}


# ===================== chạy báo cáo =====================
def _resolve(conn, template_id, indicators, date_from, date_to, on):
    if template_id:
        t = _tpl(conn, template_id)
        if not t: raise HTTPException(404, "Không tìm thấy mẫu báo cáo")
        t = t[0]
        if not t["is_active"]: raise HTTPException(409, "Mẫu báo cáo đã ngừng sử dụng")
        s, e = period_range(t["period_type"], on or dt.date.today(), date_from, date_to)
        return list(t["indicators"]), s, e, t
    if not indicators: raise HTTPException(422, "Chọn mẫu báo cáo hoặc ít nhất một chỉ tiêu")
    if not date_from or not date_to: raise HTTPException(422, "Cần ngày bắt đầu và kết thúc")
    return [c for c in indicators.split(",") if c], date_from, date_to, None


@router.get("/api/reports/run")
def report_run(template_id: Optional[int] = None, indicators: Optional[str] = None, date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None, on: Optional[dt.date] = None,
               group: str = "none", direction: Optional[str] = None, vehicle_id: Optional[int] = None, driver_id: Optional[int] = None, vehicle_type_id: Optional[int] = None,
               customer_id: Optional[int] = None, user=Depends(require("reports")), conn=Depends(get_conn)):
    codes, s, e, t = _resolve(conn, template_id, indicators, date_from, date_to, on)
    r = run_report(conn, codes, _filt(s, e, direction, vehicle_id, driver_id, vehicle_type_id, customer_id), group, scenario=user.get('scenario'))
    r["template"] = {"template_id": t["template_id"], "name": t["name"], "period_type": t["period_type"]} if t else None
    return r


@router.get("/api/reports/compare")
def report_compare(indicators: str, a_from: dt.date, a_to: dt.date, b_from: dt.date, b_to: dt.date, direction: Optional[str] = None, vehicle_id: Optional[int] = None,
                   driver_id: Optional[int] = None, vehicle_type_id: Optional[int] = None, customer_id: Optional[int] = None, user=Depends(require("reports")), conn=Depends(get_conn)):
    codes = [c for c in indicators.split(",") if c]
    A = run_report(conn, codes, _filt(a_from, a_to, direction, vehicle_id, driver_id, vehicle_type_id, customer_id), scenario=user.get('scenario'))
    B = run_report(conn, codes, _filt(b_from, b_to, direction, vehicle_id, driver_id, vehicle_type_id, customer_id), scenario=user.get('scenario'))
    out = []
    for c in A["columns"]:
        x, y = A["totals"][c["code"]], B["totals"][c["code"]]
        d = None if x is None or y is None else y - x
        out.append({**c, "a": x, "b": y, "delta": d, "delta_pct": round(100 * d / abs(x), 1) if d is not None and x else None})
    return {"a": {"from": a_from, "to": a_to, "notes": A['notes'], "accounting": A['accounting']},
            "b": {"from": b_from, "to": b_to, "notes": B['notes'], "accounting": B['accounting']}, "rows": out}


@router.get("/api/reports/drill")
def report_drill(indicator: str, date_from: dt.date, date_to: dt.date, group: str = "none", key: Optional[str] = None, direction: Optional[str] = None, vehicle_id: Optional[int] = None,
                 driver_id: Optional[int] = None, vehicle_type_id: Optional[int] = None, customer_id: Optional[int] = None, user=Depends(require("reports")), conn=Depends(get_conn)):
    """Các chuyến cấu thành một chỉ tiêu tại một dòng (nhóm) của báo cáo (FR-169/170)."""
    if indicator not in IND: raise HTTPException(422, "Chỉ tiêu không tồn tại")
    if group not in GROUPS: raise HTTPException(422, "Cách nhóm không hợp lệ")
    cte, p = _cte(_filt(date_from, date_to, direction, vehicle_id, driver_id, vehicle_type_id, customer_id))
    p.append(user['role_id'])
    cond = IND[indicator][1]
    if group != "none" and key is not None: cond += f" AND {GROUPS[group][0]}=%s"; p = p + [key]
    return rows(conn, f"""{cte} SELECT trip_id,trip_code,direction,status,ts,plate_no,driver_name,round(km::numeric,1) AS km,n_orders,a_rev AS revenue,a_cost AS cost,a_profit AS profit,p_rev-p_cost AS plan_profit,d_stops,d_ontime,
        distance_source,tonne_km,direct_cost,unallocated_cost,a_cost-direct_cost-{'unallocated_cost' if customer_id is None else '0'} AS shared_cost
        , ARRAY(SELECT json_build_object('order_id',o.order_id,'order_code',o.order_code)
                FROM Trip_Orders x JOIN Orders o USING(order_id) CROSS JOIN target
                WHERE x.trip_id=t.trip_id AND x.is_active AND (cid IS NULL OR o.customer_id=cid)
                  AND EXISTS (SELECT 1 FROM Role_Permissions WHERE role_id=%s AND function_code='orders' AND can_view)
                ORDER BY o.order_code) AS orders
        FROM t WHERE {cond} ORDER BY ts DESC,trip_id DESC LIMIT 500""", p)


@router.get("/api/reports/backhaul")
def report_backhaul(date_from: dt.date, date_to: dt.date, user=Depends(require("reports")), conn=Depends(get_conn)):
    """Hiệu quả ghép đơn chiều về: so sánh quay về rỗng (A) với có ghép đơn (B) cho các phương án đã xác nhận (FR-172)."""
    data = rows(conn, """SELECT o.result_id,o.confirmed_at,bt.trip_code AS base_trip,nt.trip_code AS backhaul_trip,o.total_revenue,o.total_cost,o.total_distance_km,o.incremental_profit,coalesce(o.empty_km_saved,0) AS empty_km_saved,
        (SELECT coalesce(sum(amount),0) FROM Plan_Costs pc WHERE pc.owner_type='Cơ sở' AND pc.run_id=r.run_id) AS base_cost,
        (SELECT count(*) FROM Backhaul_Matches m WHERE m.result_id=o.result_id) AS orders
        FROM Optimization_Results o JOIN Planning_Runs r USING(run_id) JOIN Trips bt ON bt.trip_id=r.base_trip_id LEFT JOIN Result_Vehicles rv ON rv.result_id=o.result_id LEFT JOIN Trips nt ON nt.trip_id=rv.backhaul_trip_id
        WHERE o.status='Đã xác nhận' AND r.run_type='Chiều về' AND o.confirmed_at>=%s AND o.confirmed_at<%s ORDER BY o.confirmed_at DESC""", (date_from, date_to + dt.timedelta(days=1)))
    for r in data:
        r["profit_a"] = -float(r["base_cost"]); r["profit_b"] = float(r["total_revenue"]) - float(r["total_cost"])
    tot = {"results": len(data), "orders": sum(r["orders"] for r in data), "revenue": sum(float(r["total_revenue"]) for r in data), "cost_a": sum(float(r["base_cost"]) for r in data),
           "cost_b": sum(float(r["total_cost"]) for r in data), "incremental_profit": sum(float(r["incremental_profit"]) for r in data), "empty_km_saved": sum(float(r["empty_km_saved"]) for r in data)}
    tot["profit_a"] = -tot["cost_a"]; tot["profit_b"] = tot["revenue"] - tot["cost_b"]
    return {"rows": data, "totals": tot}


# ===================== dashboard (FR-165) =====================
@router.get("/api/dashboard/kpi")
def dashboard_kpi(days: int = Query(30, ge=7, le=180), user=Depends(require("reports")), conn=Depends(get_conn)):
    today = dt.date.today(); a = _filt(today - dt.timedelta(days=days - 1), today); b = _filt(today - dt.timedelta(days=2 * days - 1), today - dt.timedelta(days=days))
    codes = ["TRIPS_DONE", "REVENUE", "COST", "PROFIT", "MARGIN", "LOAD_UTIL", "ON_TIME", "BACKHAUL_PROFIT", "EMPTY_KM_SAVED"]
    cur, prev = run_report(conn, codes, a), run_report(conn, codes, b)
    kp = [{**c, "value": cur["totals"][c["code"]], "prev": prev["totals"][c["code"]]} for c in cur["columns"]]
    series = run_report(conn, ["TRIPS_DONE", "REVENUE", "PROFIT"], a, "day")["rows"]
    return {"days": days, "kpi": kp, "series": series}


# ===================== xuất tệp (FR-173, NFR-039) =====================
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")


def _fmt(code, v, unit):
    if v is None: return "—"
    if unit in ("%",): return f"{v:,.1f}%"
    if unit in ("VND", "VND/km"): return f"{v:,.0f}"
    if isinstance(v, float) and v != int(v): return f"{v:,.1f}"
    return f"{int(v):,}"


def to_xlsx(title, rep):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Báo cáo"[:31]
    ws["A1"] = title; ws["A1"].font = Font(bold=True, size=14)
    f = rep["filters"]; ws["A2"] = f"Kỳ: {f['date_from']} → {f['date_to']}" + (f" · Nhóm theo: {rep['group_label']}" if rep["group_label"] else "")
    hdr = [rep["group_label"] or "Chỉ tiêu"] + [f"{c['name']} ({c['unit']})" if c["unit"] else c["name"] for c in rep["columns"]]
    for i, h in enumerate(hdr, 1):
        c = ws.cell(row=4, column=i, value=h); c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3A5F"); c.alignment = Alignment(wrap_text=True, vertical="center")
    r0 = 5
    for r in rep["rows"]:
        ws.cell(row=r0, column=1, value=r["key"])
        for j, c in enumerate(rep["columns"], 2): ws.cell(row=r0, column=j, value=r[c["code"]]).number_format = "#,##0.0" if c["unit"] in ("%", "km") else "#,##0"
        r0 += 1
    if rep["group"] != "none":
        ws.cell(row=r0, column=1, value="Tổng cộng").font = Font(bold=True)
        for j, c in enumerate(rep["columns"], 2): x = ws.cell(row=r0, column=j, value=rep["totals"][c["code"]]); x.font = Font(bold=True); x.number_format = "#,##0.0" if c["unit"] in ("%", "km") else "#,##0"
    for i, note in enumerate(rep.get('notes', []), start=r0 + 2):
        ws.merge_cells(start_row=i, end_row=i, start_column=1, end_column=max(5, len(hdr)))
        ws.cell(i, 1, note).alignment = Alignment(wrap_text=True)
        ws.row_dimensions[i].height = 42
    ws.column_dimensions["A"].width = 24
    for j in range(2, len(hdr) + 1): ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = 20
    ws.freeze_panes = "B5"; bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def to_pdf(title, rep):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    pdfmetrics.registerFont(TTFont("VT", os.path.join(FONT_DIR, "DejaVuSans.ttf"))); pdfmetrics.registerFont(TTFont("VT-B", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")))
    bio = io.BytesIO(); doc = SimpleDocTemplate(bio, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=28, bottomMargin=28, title=title)
    h1 = ParagraphStyle("h1", fontName="VT-B", fontSize=15, spaceAfter=4); sm = ParagraphStyle("sm", fontName="VT", fontSize=9, textColor=colors.grey, spaceAfter=10)
    cell = ParagraphStyle("c", fontName="VT", fontSize=8, leading=10); hc = ParagraphStyle("h", fontName="VT-B", fontSize=8, leading=10, textColor=colors.white)
    f = rep["filters"]
    story = [Paragraph(title, h1), Paragraph(f"Kỳ: {f['date_from']} → {f['date_to']}" + (f" · Nhóm theo: {rep['group_label']}" if rep["group_label"] else "") + f" · Lập lúc {dt.datetime.now():%d/%m/%Y %H:%M}", sm)]
    head = [Paragraph(rep["group_label"] or "Chỉ tiêu", hc)] + [Paragraph(f"{c['name']}" + (f" ({c['unit']})" if c["unit"] else ""), hc) for c in rep["columns"]]
    body = [[Paragraph(str(r["key"]), cell)] + [Paragraph(_fmt(c["code"], r[c["code"]], c["unit"]), cell) for c in rep["columns"]] for r in rep["rows"]]
    if rep["group"] != "none": body.append([Paragraph("<b>Tổng cộng</b>", cell)] + [Paragraph(f"<b>{_fmt(c['code'], rep['totals'][c['code']], c['unit'])}</b>", cell) for c in rep["columns"]])
    t = Table([head] + body, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C8CDD3")), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F8")]),
                           ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t, Spacer(1, 8)] + [Paragraph(note, sm) for note in rep.get('notes', [])]
    doc.build(story); return bio.getvalue()


@router.get("/api/reports/export")
def report_export(format: str = Query("xlsx", pattern="^(xlsx|pdf)$"), template_id: Optional[int] = None, indicators: Optional[str] = None, date_from: Optional[dt.date] = None,
                  date_to: Optional[dt.date] = None, on: Optional[dt.date] = None, group: str = "none", direction: Optional[str] = None, vehicle_id: Optional[int] = None,
                  driver_id: Optional[int] = None, vehicle_type_id: Optional[int] = None, customer_id: Optional[int] = None, user=Depends(require("reports", "export")), conn=Depends(get_conn)):
    codes, s, e, t = _resolve(conn, template_id, indicators, date_from, date_to, on)
    scenario = user.get('scenario')
    rep = run_report(conn, codes, _filt(s, e, direction, vehicle_id, driver_id, vehicle_type_id, customer_id), group, scenario=scenario)
    title = t["name"] if t else "Báo cáo vận tải"
    if scenario:
        title = f'GIẢ LẬP · {scenario} · {title}'
    data = to_xlsx(title, rep) if format == "xlsx" else to_pdf(title, rep)
    audit(conn, user["user_id"], "export", "Reports", template_id or "tùy chọn", {"định dạng": format, "chỉ tiêu": codes, "từ": str(s), "đến": str(e), "nhóm": group, "số dòng": len(rep["rows"])})
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "application/pdf"
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="bao-cao-{s}_{e}.{format}"'})
