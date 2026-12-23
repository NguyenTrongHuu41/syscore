"""Phân trang + sắp xếp an toàn (NFR-018/019): khóa sắp xếp qua danh sách trắng, luôn có khóa phụ ổn định, không sửa dữ liệu gốc."""
from fastapi import HTTPException


def page_args(page, page_size, sort_dir):
    if page < 1: raise HTTPException(422, "page phải ≥ 1")
    if not 1 <= page_size <= 200: raise HTTPException(422, "page_size phải từ 1 đến 200")
    if sort_dir not in ("asc", "desc"): raise HTTPException(422, "sort_dir phải là asc hoặc desc")
    return page, page_size


def run_paged(conn, select_sql, count_sql, where, params, sort_by, sort_dir, allowed, default, tiebreak, page, page_size):
    """allowed: {khóa: biểu thức SQL}. Trả {items,total,page,page_size,pages,sort_by,sort_dir}."""
    page_args(page, page_size, sort_dir)
    key = sort_by or default
    if key not in allowed: raise HTTPException(422, f"Không sắp xếp theo '{key}'. Cho phép: {', '.join(sorted(allowed))}")
    total = conn.execute(f"{count_sql} {where}", params).fetchone()["n"]
    d = "ASC" if sort_dir == "asc" else "DESC"
    items = conn.execute(f"{select_sql} {where} ORDER BY {allowed[key]} {d} NULLS LAST, {tiebreak} {d} LIMIT %s OFFSET %s", [*params, page_size, (page - 1) * page_size]).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": max(1, -(-total // page_size)), "sort_by": key, "sort_dir": sort_dir}
