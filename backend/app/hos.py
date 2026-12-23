"""Giờ lái xe / thời giờ làm việc của tài xế (FR-041/083, NFR-050).
Căn cứ: Luật Trật tự, an toàn giao thông đường bộ 2024 Đ.64 (lái liên tục ≤ 4 giờ; sửa đổi bởi Luật 118/2025 từ 01/7/2026: bỏ giới hạn 10 giờ/ngày, giờ làm ngày/tuần theo Bộ luật Lao động);
Bộ luật Lao động 2019 Đ.105 (≤ 8 giờ/ngày hoặc ≤ 10 giờ/ngày nếu quy định theo tuần, ≤ 48 giờ/tuần), Đ.111 (nghỉ hằng tuần ≥ 24 giờ liên tục).
Mọi ngưỡng là tham số hệ thống (System_Settings) để doanh nghiệp điều chỉnh theo quy chế của mình."""
import datetime as dt
from .core import setting

LOCAL = dt.timezone(dt.timedelta(hours=7))


def params(conn):
    return {"cont": setting(conn, "max_continuous_drive_min", 240), "brk": setting(conn, "min_break_min", 15),
            "day": setting(conn, "max_daily_work_min", 600), "week": setting(conn, "max_weekly_work_min", 2880),
            "wrest": setting(conn, "weekly_rest_min", 1440), "enforce": setting(conn, "hos_enforce", 1), "rest": setting(conn, "daily_rest_min", 720)}


def breaks_needed(since, leg_min, limit):
    """Số lần nghỉ phải chèn trong một chặng và quãng lái còn lại sau lần nghỉ cuối."""
    total = since + leg_min
    nb = max(0, (total - 1) // limit)
    return nb, total - nb * limit


def advance(t, worked, minutes, P, rests):
    """Làm việc liên tục `minutes` phút từ t; nếu vượt giờ làm tối đa trong ngày thì chèn nghỉ qua đêm (ghi vào rests)."""
    while worked + minutes > P["day"]:
        avail = max(0, P["day"] - worked)
        t += dt.timedelta(minutes=avail); minutes -= avail
        rests.append((t, t + dt.timedelta(minutes=P["rest"]))); t += dt.timedelta(minutes=P["rest"]); worked = 0
    return t + dt.timedelta(minutes=minutes), worked + minutes


def _subtract(iv, cuts):
    out = []
    for s, e in iv:
        cur = s
        for cs, ce in sorted(cuts):
            if ce <= cur or cs >= e: continue
            if cs > cur: out.append((cur, cs))
            cur = max(cur, ce)
        if cur < e: out.append((cur, e))
    return out


def _busy(conn, driver_id, lo, hi, exclude_trip=None):
    r = conn.execute("""SELECT COALESCE(actual_start,planned_start) AS s, COALESCE(actual_end,planned_end) AS e FROM Trips
                        WHERE driver_id=%s AND status<>'Đã hủy' AND (%s::bigint IS NULL OR trip_id<>%s)
                          AND COALESCE(actual_end,planned_end)>%s AND COALESCE(actual_start,planned_start)<%s""", (driver_id, exclude_trip, exclude_trip, lo, hi)).fetchall()
    iv = [(x["s"], x["e"]) for x in r]
    cuts = [(x["rest_start"], x["rest_end"]) for x in conn.execute("""SELECT rest_start,rest_end FROM Trip_Rests tr JOIN Trips t USING(trip_id)
                WHERE t.driver_id=%s AND t.status<>'Đã hủy' AND rest_end>%s AND rest_start<%s""", (driver_id, lo, hi)).fetchall()]
    return _subtract(iv, cuts)


def _merge(iv):
    out = []
    for s, e in sorted(iv):
        if out and s <= out[-1][1]: out[-1] = (out[-1][0], max(out[-1][1], e))
        else: out.append((s, e))
    return out


def _minutes(iv, lo, hi):
    return sum(max(0, (min(e, hi) - max(s, lo)).total_seconds()) for s, e in iv) / 60


def check_hos(conn, driver_id, start, end, exclude_trip=None, rests=()):
    """Trả về danh sách vi phạm (rỗng = đạt) khi gán tài xế làm việc trong [start,end]."""
    P = params(conn); v = []
    # 1. ngày nghỉ / nghỉ phép
    d0, d1 = start.astimezone(LOCAL).date(), end.astimezone(LOCAL).date()
    for r in conn.execute("SELECT work_date FROM Driver_Schedules WHERE driver_id=%s AND schedule_type='Nghỉ' AND work_date BETWEEN %s AND %s AND shift='FULL' ORDER BY work_date", (driver_id, d0, d1)).fetchall():
        v.append(f"Tài xế nghỉ ngày {r['work_date']:%d/%m/%Y}")
    # 2. giờ làm trong ngày (kèm các chuyến khác đã xếp)
    others = _busy(conn, driver_id, start - dt.timedelta(days=8), end + dt.timedelta(days=8), exclude_trip)
    allv = _merge(others + _subtract([(start, end)], list(rests)))
    # ca làm việc = chuỗi công việc cách nhau < thời gian nghỉ tối thiểu giữa hai ngày làm việc; tổng giờ làm của ca <= giới hạn ngày
    shifts, cur = [], None
    for s_, e_ in allv:
        if cur and (s_ - cur[1]).total_seconds() / 60 < P["rest"]: cur = [cur[0], e_, cur[2] + (e_ - s_).total_seconds() / 60]
        else:
            if cur: shifts.append(cur)
            cur = [s_, e_, (e_ - s_).total_seconds() / 60]
    if cur: shifts.append(cur)
    for s_, e_, m in shifts:
        if m > P["day"] and s_ < end and e_ > start:
            v.append(f"Ca làm việc từ {s_.astimezone(LOCAL):%d/%m %H:%M}: {m/60:.1f} giờ, vượt {P['day']/60:.0f} giờ/ngày hoặc thiếu nghỉ {P['rest']/60:.0f} giờ giữa hai ngày làm việc")
    # 3. giờ làm trong tuần (cửa sổ 7 ngày kết thúc tại end và bắt đầu tại start)
    for lo, hi in ((end - dt.timedelta(days=7), end), (start, start + dt.timedelta(days=7))):
        m = _minutes(allv, lo, hi)
        if m > P["week"]: v.append(f"Trong 7 ngày làm {m/60:.1f} giờ, vượt {P['week']/60:.0f} giờ/tuần"); break
    # 4. nghỉ hằng tuần liên tục
    lo, hi = end - dt.timedelta(days=7), end
    gaps, cur = [], lo
    for s, e in allv:
        if e <= lo or s >= hi: continue
        gaps.append((max(s, lo) - cur).total_seconds() / 60); cur = max(cur, min(e, hi))
    gaps.append((hi - cur).total_seconds() / 60)
    if max(gaps) < P["wrest"] and _minutes(allv, lo, hi) > 0:
        v.append(f"Không có quãng nghỉ liên tục ≥ {P['wrest']/60:.0f} giờ trong 7 ngày")
    return v


def enforce(conn, driver_id, start, end, exclude_trip=None, rests=()):
    from fastapi import HTTPException
    v = check_hos(conn, driver_id, start, end, exclude_trip, rests)
    if v and params(conn)["enforce"]:
        raise HTTPException(422, "Vi phạm giờ lái xe/thời giờ làm việc: " + "; ".join(v))
    return v


def vehicle_blocked(conn, vehicle_id, start, end):
    return conn.execute("""SELECT maint_type,start_at,COALESCE(end_at,expected_return_at) AS back FROM Maintenance_Records
                           WHERE vehicle_id=%s AND start_at<%s AND COALESCE(end_at,expected_return_at,'infinity'::timestamptz)>%s LIMIT 1""", (vehicle_id, end, start)).fetchone()


def shift_work_min(conn, driver_id, end):
    """Số phút đã làm trong ca hiện tại của tài xế tính đến thời điểm `end`."""
    P = params(conn)
    iv = _merge(_busy(conn, driver_id, end - dt.timedelta(days=3), end))
    tot, prev = 0.0, None
    for s_, e_ in iv:
        e_ = min(e_, end)
        if prev is not None and (s_ - prev).total_seconds() / 60 >= P["rest"]: tot = 0.0
        tot += max(0, (e_ - s_).total_seconds()) / 60; prev = e_
    return tot
