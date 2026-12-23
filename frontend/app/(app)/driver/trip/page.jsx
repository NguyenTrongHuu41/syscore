"use client";
import { Suspense, useEffect, useRef } from "react";
import { useSearchParams } from "next/navigation";
import { use, useState } from "react";
import Link from "next/link";
import { ChevronLeft, Play, Flag, AlertTriangle, MapPin, Phone, Camera, SatelliteDish } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, Badge, StatusBadge, Button, Skeleton, ErrorBox, Modal, Field, Select, Textarea, Input, useToast } from "@/components/ui";
import { dtShort, num } from "@/lib/format";
import { deliveryError, tripActions } from "@/lib/delivery.mjs";
import { useAuth } from "@/lib/auth";

function Inner() {
  const id = useSearchParams().get("id"); const { data: t, loading, error, reload } = useApi("/trips/" + id); const toast = useToast();
  const { can } = useAuth();
  const [quantity, setQuantity] = useState("");
  const [stop, setStop] = useState(null); const [res, setRes] = useState("Thành công"); const [reason, setReason] = useState(""); const [kg, setKg] = useState("");
  const [inc, setInc] = useState(false); const [itype, setItype] = useState("Hỏng xe"); const [idesc, setIdesc] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const run = async (fn, ok) => { setBusy(true); setErr(""); try { await fn(); if (ok) toast(ok); reload(); return true; } catch (e) { setErr(e.message); toast(e.message, "bad"); return false; } finally { setBusy(false); } };
  const [gps, setGps] = useState("off"); const last = useRef(0); const [photo, setPhoto] = useState(null); const [rname, setRname] = useState("");
  useEffect(() => {   // gửi vị trí điện thoại khi chuyến đang chạy (tối đa 1 lần / 30 giây)
    if (t?.status !== "Đang vận chuyển" || !("geolocation" in navigator)) return;
    const w = navigator.geolocation.watchPosition((p) => {
      setGps("on"); if (Date.now() - last.current < 30000) return; last.current = Date.now();
      api("/driver/location", { method: "POST", body: { lat: p.coords.latitude, lon: p.coords.longitude, speed_kmh: p.coords.speed != null ? p.coords.speed * 3.6 : null } }).catch(() => {});
    }, () => setGps("denied"), { enableHighAccuracy: true, maximumAge: 15000 });
    return () => navigator.geolocation.clearWatch(w);
  }, [t?.status]);
  const readB64 = (file) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(file); });
  if (loading) return <Skeleton className="h-96" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const stops = t.stops.map((s) => {
    const order = t.orders.find((o) => o.order_id === s.order_id);
    return { ...s, quantity: s.quantity ?? order?.quantity, original_weight_kg: s.original_weight_kg ?? order?.original_weight_kg,
      remaining_quantity: s.remaining_quantity ?? order?.quantity, remaining_weight_kg: s.remaining_weight_kg ?? s.weight_kg };
  });
  const next = stops.find((s) => ["Lấy hàng", "Giao hàng"].includes(s.stop_type) && !s.result);
  const pickup = stop?.stop_type === "Lấy hàng";
  const actions = tripActions(t);
  const canDrive = can("driver_ops", "edit");
  const complete = async () => {
    const validation = deliveryError(stop, res, reason, quantity, kg);
    if (validation) return setErr(validation);
    const ok = await run(async () => {
      if (photo) await api(`/stops/${stop.stop_id}/documents`, { method: "POST", body: { doc_type: "Hình ảnh", file_name: photo.name, data_base64: await readB64(photo), confirmed_by_name: rname || null } });
      const saved = await api(`/stops/${stop.stop_id}/complete`, { method: "POST", body: {
        result: res, fail_reason: res === "Thành công" ? null : reason.trim(),
        ...(res === "Một phần" ? pickup ? { picked_weight_kg: +kg } : { delivered_quantity: +quantity, delivered_weight_kg: +kg } : {}),
      } });
      toast(saved.remainder_order_code ? `Đã tạo đơn ${saved.remainder_order_code} cho ${num(saved.remaining_weight_kg, 2)} kg còn lại` : "Đã cập nhật điểm dừng");
    });
    if (ok) setStop(null);
  };
  return (
    <div className="max-w-xl mx-auto pb-28">
      <PageHeader back={<Link href="/driver" className="inline-flex items-center gap-1 text-sm text-ink3 mb-2"><ChevronLeft size={16} />Chuyến của tôi</Link>} title={<span className="flex items-center gap-3">{t.trip_code}<StatusBadge status={t.status} /></span>} sub={`${t.start_province} → ${t.end_province} · ${t.vehicle_code}`} />
      {t.status === "Đang vận chuyển" && <p className={"text-xs flex items-center gap-1.5 mb-3 " + (gps === "on" ? "text-ok" : "text-ink3")}><SatelliteDish size={14} />{gps === "on" ? "Đang gửi vị trí cho điều phối" : gps === "denied" ? "Chưa được cấp quyền vị trí: hãy bật định vị cho trình duyệt" : "Đang tìm tín hiệu GPS…"}</p>}
      <ol className="space-y-3">{stops.map((s, i) => { const isNext = next?.stop_id === s.stop_id && t.status === "Đang vận chuyển"; return (
        <li key={s.stop_id}><Card className={"p-4 " + (isNext ? "border-brand ring-2 ring-brands" : s.result ? "opacity-70" : "")}>
          <div className="flex items-start gap-3"><span className="size-8 rounded-full bg-surface3 grid place-items-center text-sm font-semibold tnum shrink-0">{i + 1}</span>
            <div className="flex-1 min-w-0"><div className="flex items-center gap-2 flex-wrap"><b>{s.stop_type}</b>{s.order_code && <span className="text-xs text-ink3 tnum">{s.order_code}</span>}{s.result && <Badge tone={s.result === "Thành công" ? "ok" : s.result === "Một phần" ? "warn" : "bad"} dot>{s.result}</Badge>}</div>
              <p className="text-sm text-ink2 mt-1 flex gap-1.5"><MapPin size={14} className="mt-0.5 shrink-0 text-ink3" />{s.address}</p>
              {s.cargo_name && <p className="text-xs text-ink3 mt-1">{s.cargo_name} · {num(s.quantity, 2)} kiện · {num(s.weight_kg, 2)} kg</p>}
              {s.stop_type === "Lấy hàng" && s.result && (s.picked_weight_kg != null || s.original_weight_kg != null) && <p className="text-sm mt-1">Thực lấy: {num(s.picked_weight_kg ?? s.weight_kg, 2)} kg{s.original_weight_kg && ` · Tách đơn cho ${num(s.original_weight_kg - s.weight_kg, 2)} kg còn lại`}</p>}
              {s.delivered_weight_kg != null && s.stop_type === "Giao hàng" && <p className="text-sm mt-1">Thực giao lần này: {s.delivered_quantity != null && `${num(s.delivered_quantity, 2)} kiện · `}{num(s.delivered_weight_kg, 2)} kg</p>}
              {!s.result && s.remaining_quantity != null && <p className="text-sm text-brand mt-1">Còn lại: {num(s.remaining_quantity, 2)} kiện · {num(s.remaining_weight_kg, 2)} kg</p>}
              {s.fail_reason && <p className="text-xs text-bad mt-1">Lý do: {s.fail_reason}</p>}
              {s.contact_phone && <a href={"tel:" + s.contact_phone} className="text-sm text-brand mt-2 inline-flex items-center gap-1.5"><Phone size={13} />{s.contact_name || "Liên hệ"} · {s.contact_phone}</a>}
              <p className="text-xs text-ink3 mt-1 tnum">Dự kiến {dtShort(s.planned_arrival)}</p>
              {isNext && canDrive && <Button variant="primary" className="w-full mt-3 h-11" onClick={() => { setPhoto(null); setRname(""); setStop(s); setRes("Thành công"); setReason(""); setQuantity(""); setKg(""); setErr(""); }}>Xác nhận {s.stop_type.toLowerCase()}</Button>}</div></div></Card></li>); })}</ol>
      <div className="fixed bottom-0 inset-x-0 z-30 bg-surface/95 backdrop-blur border-t border-line p-3 lg:left-64"><div className="max-w-xl mx-auto flex gap-2">
        {actions.report && can("driver_ops", "add") && <Button icon={AlertTriangle} className="h-11" disabled={busy} onClick={() => { setInc(true); setErr(""); }}>Báo sự cố</Button>}
        {actions.start && canDrive && <Button variant="primary" icon={Play} className="flex-1 h-11" loading={busy} onClick={() => run(() => api(`/trips/${id}/start`, { method: "POST" }), "Đã bắt đầu chuyến")}>Bắt đầu chuyến</Button>}
        {actions.finish && canDrive && <Button variant="primary" icon={Flag} className="flex-1 h-11" disabled={!!next} loading={busy} onClick={() => run(() => api(`/trips/${id}/finish`, { method: "POST" }), "Đã hoàn thành chuyến")}>{next ? "Chưa xong điểm dừng" : "Hoàn thành chuyến"}</Button>}
        {["Có sự cố", "Tạm dừng"].includes(t.status) && !actions.start && <Button disabled={busy} onClick={reload}>Cập nhật trạng thái</Button>}
      </div></div>
      <Modal open={!!stop} onClose={() => setStop(null)} title={stop ? `${stop.stop_type} · ${stop.order_code}` : ""} footer={<><Button variant="ghost" onClick={() => setStop(null)}>Đóng</Button><Button variant="primary" loading={busy} onClick={complete}>Lưu kết quả</Button></>}>
        <div className="space-y-4">
          {stop && <p className="text-sm text-brand">{pickup ? "Cần lấy" : "Còn lại trước lần này"}: {num(stop.remaining_quantity, 2)} kiện · {num(stop.remaining_weight_kg, 2)} kg</p>}
          <Field label="Kết quả"><Select value={res} onChange={(e) => { setRes(e.target.value); setErr(""); }}><option>Thành công</option>{(pickup ? stop.weight_kg > 0.01 : stop?.remaining_quantity > 1 && stop.remaining_weight_kg > 0.01) && <option>Một phần</option>}<option>Thất bại</option><option>Từ chối</option></Select></Field>
          {res === "Một phần" && pickup && <>
            <Field label="Khối lượng thực lấy (kg)" required><Input type="number" min="0.01" max={(stop.weight_kg - 0.01).toFixed(2)} step="0.01" required value={kg} onChange={(e) => setKg(e.target.value)} /></Field>
            {!deliveryError(stop, res, "ok", quantity, kg) && <p className="text-sm text-ink2">Chuyến này giao {num(kg, 2)} kg. Hệ thống sẽ tạo đơn chờ phân công cho {num(stop.weight_kg - kg, 2)} kg còn lại và chia cước theo khối lượng.</p>}
          </>}
          {res === "Một phần" && stop && !pickup && <>
            <Field label="Số kiện thực giao lần này" required><Input type="number" min="1" max={stop.remaining_quantity - 1} step="1" required value={quantity} onChange={(e) => setQuantity(e.target.value)} /></Field>
            <Field label="Khối lượng thực giao lần này (kg)" required><Input type="number" min="0.01" max={(stop.remaining_weight_kg - 0.01).toFixed(2)} step="0.01" required value={kg} onChange={(e) => setKg(e.target.value)} /></Field>
            {!deliveryError(stop, res, "ok", quantity, kg) && <p className="text-sm text-ink2">Sau lần này còn: {num(stop.remaining_quantity - quantity)} kiện · {num(stop.remaining_weight_kg - kg, 2)} kg</p>}
          </>}
          <Field label="Ảnh xác nhận (biên nhận, hàng hóa)" hint="Không bắt buộc"><label className="flex items-center gap-2 h-11 px-3 rounded-lg border border-line cursor-pointer text-sm"><Camera size={16} />{photo ? photo.name : "Chụp / chọn ảnh"}<input type="file" accept="image/*" capture="environment" className="sr-only" onChange={(e) => setPhoto(e.target.files?.[0] || null)} /></label></Field>
          {photo && <Field label="Người nhận hàng xác nhận"><Input value={rname} onChange={(e) => setRname(e.target.value)} placeholder="Họ tên người nhận" /></Field>}
          {res !== "Thành công" && <Field label="Lý do" required><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}
          {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}</div></Modal>
      <Modal open={inc} onClose={() => setInc(false)} title="Báo sự cố" footer={<><Button variant="ghost" onClick={() => setInc(false)}>Đóng</Button><Button variant="danger" loading={busy} onClick={async () => { if (idesc.trim().length < 3) return setErr("Nhập mô tả sự cố"); const ok = await run(() => api(`/trips/${id}/incidents`, { method: "POST", body: { incident_type: itype, description: idesc } }), "Đã gửi báo sự cố"); if (ok) { setInc(false); setIdesc(""); } }}>Gửi báo cáo</Button></>}>
        <div className="space-y-4"><Field label="Loại sự cố"><Select value={itype} onChange={(e) => setItype(e.target.value)}>{["Hỏng xe", "Tai nạn", "Kẹt xe", "Hàng hư hỏng", "Từ chối nhận hàng", "Thời tiết", "Khác"].map((x) => <option key={x}>{x}</option>)}</Select></Field>
          <Field label="Mô tả" required><Textarea value={idesc} onChange={(e) => setIdesc(e.target.value)} /></Field>{err && <p className="text-sm text-bad">{err}</p>}</div></Modal>
    </div>
  );
}

export default function Page() { return <Suspense fallback={<div className="skeleton h-96" />}><Inner /></Suspense>; }
