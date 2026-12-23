"""NFR-057: on-demand retention alerts and metadata-only exports."""
import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response

from .core import TxRoute, audit, get_conn, require, stepup

router = APIRouter(prefix="/api/admin/retention", route_class=TxRoute)
# Only these fixed identifiers are interpolated into SQL.
SOURCES = {
    "audit": ("Audit_Logs", "logged_at", "log_id", 1825, 365, 36500),
    "integration": ("Integration_Logs", "requested_at", "log_id", 180, 30, 3650),
    "gps": ("Vehicle_Positions", "recorded_at", "position_id", 90, 7, 3650),
}
EXPORT_LIMIT = 1000


def _policy(conn, tenant, source, now):
    _, _, _, default, minimum, maximum = SOURCES[source]
    key = f"retention_{source}_days"
    row = conn.execute("SELECT setting_value FROM System_Settings WHERE tenant_id=%s AND setting_key=%s",
                       (tenant, key)).fetchone()
    try:
        days = Decimal(row["setting_value"] if row else default)
        if not days.is_finite() or not minimum <= days <= maximum or days != int(days):
            raise ValueError
    except (InvalidOperation, TypeError, ValueError):
        raise HTTPException(409, f"Cấu hình {key} không hợp lệ")
    return {"source": source, "days": int(days), "cutoff": now - dt.timedelta(days=int(days))}


@router.get("")
def retention(response: Response, user=Depends(require("admin")), conn=Depends(get_conn)):
    response.headers["Cache-Control"] = "no-store"
    tenant = user["tenant_id"]
    now = dt.datetime.now(dt.timezone.utc)
    items = []
    for source, (table, stamp, *_) in SOURCES.items():
        policy = _policy(conn, tenant, source, now)
        stats = conn.execute(f"""SELECT count(*) AS overdue, min({stamp}) AS oldest
            FROM {table} WHERE tenant_id=%s AND {stamp}<%s""", (tenant, policy["cutoff"])).fetchone()
        items.append({**policy, **stats, "alert": stats["overdue"] > 0})
    return {"mode": "alert_only", "checked_at": now, "items": items}


@router.post("/{source}/export")
def export_metadata(source: Literal["audit", "integration", "gps"], response: Response,
                    user=Depends(stepup("retention_export", "admin", "export")), conn=Depends(get_conn)):
    response.headers["Cache-Control"] = "no-store"
    tenant = user["tenant_id"]
    policy = _policy(conn, tenant, source, dt.datetime.now(dt.timezone.utc))
    table, stamp, pk, *_ = SOURCES[source]
    rows = conn.execute(f"""SELECT {pk} AS id, {stamp} AS recorded_at FROM {table}
        WHERE tenant_id=%s AND {stamp}<%s ORDER BY {stamp}, {pk} LIMIT %s""",
        (tenant, policy["cutoff"], EXPORT_LIMIT + 1)).fetchall()
    summary = {**policy, "count": min(len(rows), EXPORT_LIMIT), "truncated": len(rows) > EXPORT_LIMIT}
    audit(conn, user["user_id"], "export", "Retention", source, summary)
    return {**summary, "records": rows[:EXPORT_LIMIT]}
