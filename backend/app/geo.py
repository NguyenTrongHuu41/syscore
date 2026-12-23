"""Chuẩn hóa địa chỉ và xác định tọa độ (FR-035).
Thứ tự: (1) địa chỉ đã có trong danh mục địa điểm; (2) dịch vụ geocoding ngoài tương thích Nominatim nếu đặt GEOCODER_URL
(có ghi nhật ký gọi dịch vụ ngoài); (3) tâm tỉnh/thành xác định từ văn bản địa chỉ — độ chính xác thấp, luôn kèm cảnh báo."""
import os, re, time, unicodedata
import httpx

PROV = {  # tỉnh/thành: (vĩ độ, kinh độ) của trung tâm hành chính — dùng làm ước lượng mức tỉnh
 "Hà Nội": (21.0285, 105.8542), "TP. Hồ Chí Minh": (10.8231, 106.6297), "Hải Phòng": (20.8449, 106.6881), "Đà Nẵng": (16.0544, 108.2022), "Cần Thơ": (10.0452, 105.7469),
 "An Giang": (10.3711, 105.4328), "Bà Rịa - Vũng Tàu": (10.3460, 107.0843), "Bắc Giang": (21.2819, 106.1975), "Bắc Kạn": (22.1470, 105.8348), "Bạc Liêu": (9.2941, 105.7278),
 "Bắc Ninh": (21.1861, 106.0763), "Bến Tre": (10.2434, 106.3756), "Bình Định": (13.7765, 109.2237), "Bình Dương": (10.9804, 106.6519), "Bình Phước": (11.5349, 106.8827),
 "Bình Thuận": (10.9289, 108.1021), "Cà Mau": (9.1769, 105.1524), "Cao Bằng": (22.6657, 106.2522), "Đắk Lắk": (12.6667, 108.0378), "Đắk Nông": (12.0045, 107.6877),
 "Điện Biên": (21.3860, 103.0230), "Đồng Nai": (10.9574, 106.8427), "Đồng Tháp": (10.4602, 105.6329), "Gia Lai": (13.9833, 108.0000), "Hà Giang": (22.8233, 104.9836),
 "Hà Nam": (20.5411, 105.9139), "Hà Tĩnh": (18.3428, 105.9057), "Hải Dương": (20.9373, 106.3146), "Hậu Giang": (9.7845, 105.4701), "Hòa Bình": (20.8171, 105.3376),
 "Hưng Yên": (20.6464, 106.0511), "Khánh Hòa": (12.2388, 109.1967), "Kiên Giang": (10.0125, 105.0809), "Kon Tum": (14.3497, 108.0005), "Lai Châu": (22.3864, 103.4703),
 "Lâm Đồng": (11.9404, 108.4583), "Lạng Sơn": (21.8537, 106.7615), "Lào Cai": (22.4809, 103.9755), "Long An": (10.5359, 106.4136), "Nam Định": (20.4388, 106.1621),
 "Nghệ An": (18.6796, 105.6813), "Ninh Bình": (20.2506, 105.9745), "Ninh Thuận": (11.5646, 108.9886), "Phú Thọ": (21.3227, 105.4020), "Phú Yên": (13.0882, 109.0929),
 "Quảng Bình": (17.4689, 106.6223), "Quảng Nam": (15.5736, 108.4740), "Quảng Ngãi": (15.1205, 108.8044), "Quảng Ninh": (20.9712, 107.0448), "Quảng Trị": (16.8163, 107.1003),
 "Sóc Trăng": (9.6037, 105.9739), "Sơn La": (21.3256, 103.9188), "Tây Ninh": (11.3100, 106.0983), "Thái Bình": (20.4463, 106.3366), "Thái Nguyên": (21.5928, 105.8442),
 "Thanh Hóa": (19.8067, 105.7852), "Thừa Thiên Huế": (16.4637, 107.5909), "Tiền Giang": (10.3600, 106.3600), "Trà Vinh": (9.9347, 106.3453), "Tuyên Quang": (21.8236, 105.2140),
 "Vĩnh Long": (10.2538, 105.9722), "Vĩnh Phúc": (21.3089, 105.6049), "Yên Bái": (21.7168, 104.8986)}
ALIAS = {"TP. Hồ Chí Minh": ["tp hcm", "tphcm", "hcm", "ho chi minh", "sai gon", "saigon", "tp ho chi minh", "thanh pho ho chi minh"],
         "Thừa Thiên Huế": ["hue", "thua thien hue", "tp hue"], "Bà Rịa - Vũng Tàu": ["ba ria vung tau", "brvt", "vung tau", "ba ria"],
         "Hà Nội": ["ha noi", "hn", "tp ha noi"], "Đà Nẵng": ["da nang", "tp da nang"], "Hải Phòng": ["hai phong", "tp hai phong"], "Cần Thơ": ["can tho", "tp can tho"]}
ABBR = [(r"\bTP\.?\s", "Thành phố "), (r"\bTX\.?\s", "Thị xã "), (r"\bTT\.?\s", "Thị trấn "), (r"\bQ\.?\s*(?=\d|[A-ZĐ])", "Quận "), (r"\bP\.?\s*(?=\d|[A-ZĐ])", "Phường "),
        (r"\bH\.?\s+(?=[A-ZĐ])", "Huyện "), (r"\bKCN\b", "Khu công nghiệp"), (r"\bĐ\.?\s+(?=[A-ZĐ])", "Đường ")]


def strip_accents(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn").lower())).strip()


def normalize(addr):
    """Chuẩn hóa: Unicode NFC, gộp khoảng trắng/dấu phẩy, khai triển từ viết tắt phổ biến."""
    a = unicodedata.normalize("NFC", addr or "")
    a = re.sub(r"[;|]+", ",", a); a = re.sub(r"\s*,\s*", ", ", a); a = re.sub(r"(,\s*)+", ", ", a); a = re.sub(r"\s+", " ", a).strip(" ,")
    for pat, rep in ABBR: a = re.sub(pat, rep, a)
    return a


_PI = None
def _index():
    global _PI
    if _PI is None:
        _PI = []
        for name in PROV:
            for k in [strip_accents(name), strip_accents(name.replace("TP. ", "")).replace("thanh pho ", "")] + ALIAS.get(name, []): _PI.append((k, name))
        _PI.sort(key=lambda x: -len(x[0]))
    return _PI


def find_province(text):
    t = " " + strip_accents(text) + " "
    for k, name in _index():
        if f" {k} " in t: return name
    return None


def _log(conn, op, t0, ok, status=None, err=None, user_id=None):
    try:
        conn.execute("INSERT INTO Integration_Logs(service_name,operation,requested_at,duration_ms,result,http_status,error_message,triggered_by) VALUES('Bản đồ',%s,now(),%s,%s,%s,%s,%s)",
                     (op, int((time.time() - t0) * 1000), "Thành công" if ok else "Thất bại", status, None if ok else (err or "lỗi")[:480], user_id))
    except Exception: pass


def geocode(conn, address, province=None, user_id=None):
    norm = normalize(address)
    out = {"normalized": norm, "ok": False, "warnings": [], "province": None, "latitude": None, "longitude": None, "precision": None, "source": None}
    if len(strip_accents(norm)) < 5:
        out["warnings"].append("Địa chỉ quá ngắn hoặc trống"); return out
    prov = find_province(norm) or (find_province(province) if province else None)
    out["province"] = prov
    key = strip_accents(norm)
    for l in conn.execute("SELECT address,province,latitude,longitude FROM Locations").fetchall():
        if strip_accents(normalize(l["address"])) == key:
            out.update(ok=True, latitude=float(l["latitude"]), longitude=float(l["longitude"]), precision="địa chỉ", source="Danh mục địa điểm", province=prov or l["province"]); return out
    url = os.getenv("GEOCODER_URL")
    if url:
        t0 = time.time()
        try:
            r = httpx.get(url, params={"q": norm + ", Việt Nam", "format": "json", "limit": 1, "countrycodes": "vn"}, headers={"User-Agent": "VanTaiPro/1.0"}, timeout=8)
            r.raise_for_status(); j = r.json(); _log(conn, "geocode", t0, True, r.status_code, user_id=user_id)
            if j:
                out.update(ok=True, latitude=float(j[0]["lat"]), longitude=float(j[0]["lon"]), precision="địa chỉ", source="Dịch vụ geocoding"); return out
            out["warnings"].append("Dịch vụ bản đồ không tìm thấy địa chỉ này")
        except Exception as e:
            _log(conn, "geocode", t0, False, getattr(getattr(e, "response", None), "status_code", None), str(e), user_id)
            out["warnings"].append("Không gọi được dịch vụ bản đồ, dùng ước lượng theo tỉnh/thành")
    if not prov:
        out["warnings"].append("Không nhận ra tỉnh/thành trong địa chỉ — hãy bổ sung hoặc nhập tọa độ thủ công"); return out
    la, lo = PROV[prov]
    out.update(ok=True, latitude=la, longitude=lo, precision="tỉnh/thành", source="Ước lượng theo tỉnh/thành")
    out["warnings"].append(f"Chỉ xác định được ở mức {prov}; tọa độ là trung tâm tỉnh/thành, hãy kiểm tra trên bản đồ trước khi lập kế hoạch")
    if not re.search(r"\d", norm): out["warnings"].append("Địa chỉ thiếu số nhà/số đường — độ chính xác thấp")
    return out
