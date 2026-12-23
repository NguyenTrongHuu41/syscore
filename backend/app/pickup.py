"""Split a locked pickup order inside the stop completion transaction."""
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException

from .core import audit


LABELS = {"weight_kg": "Khối lượng (kg)", "volume_m3": "Thể tích (m³)", "quantity": "Số lượng",
          "freight_price": "Cước (VND)", "other_revenue": "Thu khác (VND)"}
CENT = Decimal("0.01")


def allocate(order, weight):
    total = order["weight_kg"]
    if weight is None or not 0 < weight < total:
        raise HTTPException(422, "Khối lượng thực lấy phải lớn hơn 0 và nhỏ hơn khối lượng đơn")
    picked = {"weight_kg": weight}
    for field in ("quantity", "volume_m3", "freight_price", "other_revenue"):
        value = order[field]
        if value is None:
            picked[field] = None
            continue
        # Use whole units where possible for packages and VND; subtract to preserve totals.
        unit = CENT
        if field != "volume_m3" and value == int(value) and (field != "quantity" or value >= 2):
            unit = Decimal(1)
        part = (value * weight / total).quantize(unit, rounding=ROUND_HALF_UP)
        if field in ("quantity", "volume_m3"):
            if value < 2 * unit:
                raise HTTPException(422, f"{LABELS[field]} quá nhỏ để tách đơn")
            part = min(max(part, unit), value - unit)
        picked[field] = part
    remaining = {k: order[k] - v if v is not None else None for k, v in picked.items()}
    return picked, remaining


def split_pickup(conn, order, weight, uid, sid, reason):
    picked, remaining = allocate(order, weight)
    oid = order["order_id"]
    child = conn.execute("""INSERT INTO Orders(
        parent_order_id,order_code,customer_id,cargo_type_id,cargo_name,quantity,pkg_length_cm,pkg_width_cm,pkg_height_cm,
        weight_kg,volume_m3,pickup_location_id,delivery_location_id,pickup_from,pickup_to,delivery_from,delivery_to,
        freight_price,preferred_vehicle_type_id,storage_condition,is_fragile,handling_requirements,required_capability_code,
        pickup_service_min,delivery_service_min,priority,other_revenue,special_requirements,note,source_channel,
        received_by,received_at,status,updated_at,data_source)
        SELECT order_id,%s,customer_id,cargo_type_id,cargo_name,%s,pkg_length_cm,pkg_width_cm,pkg_height_cm,
        %s,%s,pickup_location_id,delivery_location_id,pickup_from,pickup_to,delivery_from,delivery_to,
        %s,preferred_vehicle_type_id,storage_condition,is_fragile,handling_requirements,required_capability_code,
        pickup_service_min,delivery_service_min,priority,%s,special_requirements,note,source_channel,
        %s,now(),'Chờ phân công',now(),data_source FROM Orders WHERE order_id=%s RETURNING order_id,order_code""",
        (f"DH-CL-{oid}", remaining["quantity"], remaining["weight_kg"], remaining["volume_m3"],
         remaining["freight_price"], remaining["other_revenue"], uid, oid)).fetchone()
    conn.execute("""INSERT INTO Order_Status_Changes(order_id,old_status,new_status,changed_at,changed_by,reason)
        VALUES(%s,NULL,'Chờ phân công',now(),%s,%s)""",
        (child["order_id"], uid, f"Phần còn lại từ {order['order_code']}: {remaining['weight_kg']} kg. {reason}"[:255]))
    conn.execute("""UPDATE Orders SET original_weight_kg=weight_kg,weight_kg=%s,volume_m3=%s,quantity=%s,
        freight_price=%s,other_revenue=%s,updated_at=now(),version=version+1 WHERE order_id=%s""",
        (weight, picked["volume_m3"], picked["quantity"], picked["freight_price"], picked["other_revenue"], oid))
    for field, label in LABELS.items():
        if order[field] != picked[field]:
            conn.execute("""INSERT INTO Order_Changes(order_id,field_name,field_label,old_value,new_value,version_after,changed_by)
                VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                (oid, field, label, str(order[field]), str(picked[field]), order["version"] + 1, uid))
    link = {"remainder_order_id": child["order_id"], "remainder_order_code": child["order_code"]}
    audit(conn, uid, "create", "Orders", child["order_id"], {**remaining, "parent_order_id": oid, "stop_id": sid, "reason": reason})
    audit(conn, uid, "update", "Orders", oid, {**picked, **link, "stop_id": sid, "reason": reason}, {k: order[k] for k in picked})
    return {**link, "remaining_weight_kg": remaining["weight_kg"]}
