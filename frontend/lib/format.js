export const money = (n) => n == null ? "—" : new Intl.NumberFormat("vi-VN").format(Math.round(Number(n))) + " ₫";
export const moneyShort = (n) => { n = Number(n || 0); const a = Math.abs(n); if (a >= 1e9) return (n / 1e9).toFixed(2).replace(/\.?0+$/, "") + " tỷ"; if (a >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + " tr"; if (a >= 1e3) return (n / 1e3).toFixed(0) + " k"; return String(Math.round(n)); };
export const num = (n, d = 0) => n == null ? "—" : new Intl.NumberFormat("vi-VN", { maximumFractionDigits: d }).format(Number(n));
const f = (o) => (v) => v ? new Intl.DateTimeFormat("vi-VN", { ...o, timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(v)) : "—";
export const dtShort = f({ day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
export const dtFull = f({ day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
export const dShort = f({ day: "2-digit", month: "2-digit", year: "numeric" });
export const tShort = f({ hour: "2-digit", minute: "2-digit" });
// Giờ nghiệp vụ Việt Nam, không phụ thuộc múi giờ của máy nhập liệu.
export const toLocalInput = (d) => new Date(new Date(d).getTime() + 7 * 3600e3).toISOString().slice(0, 16);
export const fromLocalInput = (s) => new Date(`${s}+07:00`).toISOString();
export const businessDate = (d = Date.now()) => toLocalInput(d).slice(0, 10);

// Sắc thái cho từng trạng thái (đơn hàng và chuyến)
export const TONE = {
  "Chờ phân công": "neutral", "Đã phân công": "info", "Đã ghép chiều về": "brand", "Chờ lấy hàng": "info", "Đang lấy hàng": "brand", "Đã lấy hàng": "brand", "Đang giao hàng": "brand",
  "Giao thành công": "ok", "Giao một phần": "warn", "Giao không thành công": "bad", "Đã hủy": "muted",
  "Chờ khởi hành": "info", "Đang vận chuyển": "brand", "Tạm dừng": "warn", "Có sự cố": "bad", "Hoàn thành": "ok",
  "Đề xuất": "brand", "Đã xác nhận": "ok", "Bị loại": "muted", "Sẵn sàng": "ok", "Đang chạy": "brand", "Bảo dưỡng": "warn", "Hư hỏng": "bad", "Ngừng hoạt động": "muted",
  "Mới": "bad", "Đã xử lý": "ok", "active": "ok", "locked": "bad", "disabled": "muted", "Thành công": "ok", "Thất bại": "bad", "Một phần": "warn",
};
