"use client";
import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { ChevronLeft } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Field, Input, Select, Textarea, Button, useToast, Skeleton } from "@/components/ui";
import { toLocalInput, fromLocalInput } from "@/lib/format";

export default function NewOrder() {
  const { data: lk, loading } = useApi("/lookups"); const router = useRouter(); const toast = useToast();
  const d = (h) => toLocalInput(new Date(Date.now() + h * 3600e3));
  const [f, setF] = useState({ customer_id: "", cargo_type_id: "", cargo_name: "", quantity: 1, weight_kg: "", volume_m3: "", pickup_location_id: "", delivery_location_id: "", pickup_from: d(24), pickup_to: d(28), delivery_from: d(40), delivery_to: d(72), freight_price: "", priority: 3, note: "", preferred_vehicle_type_id: "", storage_condition: "Thường", is_fragile: false, handling_requirements: "", special_requirements: "" });
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const body = { ...f, customer_id: +f.customer_id, cargo_type_id: +f.cargo_type_id, quantity: +f.quantity, weight_kg: +f.weight_kg, volume_m3: +f.volume_m3, pickup_location_id: +f.pickup_location_id, delivery_location_id: +f.delivery_location_id, freight_price: +f.freight_price, priority: +f.priority,
        pickup_from: fromLocalInput(f.pickup_from), pickup_to: fromLocalInput(f.pickup_to), delivery_from: fromLocalInput(f.delivery_from), delivery_to: fromLocalInput(f.delivery_to), note: f.note || null, preferred_vehicle_type_id: f.preferred_vehicle_type_id ? +f.preferred_vehicle_type_id : null, handling_requirements: f.handling_requirements || null, special_requirements: f.special_requirements || null };
      const r = await api("/orders", { method: "POST", body }); toast(`Đã tạo đơn ${r.order_code}`); router.push("/orders/view/?id=" + r.order_id);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  if (loading) return <Skeleton className="h-96" />;
  const locOpts = lk.locations.map((l) => <option key={l.location_id} value={l.location_id}>{l.address}</option>);
  return (
    <form onSubmit={submit} className="max-w-3xl">
      <PageHeader back={<Link href="/orders" className="inline-flex items-center gap-1 text-sm text-ink3 hover:text-ink mb-2"><ChevronLeft size={16} />Đơn hàng</Link>} title="Tạo đơn hàng" sub="Đơn mới được đặt ở trạng thái Chờ phân công" />
      <div className="space-y-4">
        <Card><CardHeader title="Khách hàng và hàng hóa" />
          <div className="px-5 pb-5 grid sm:grid-cols-2 gap-4">
            <Field label="Khách hàng" required className="sm:col-span-2"><Select required value={f.customer_id} onChange={set("customer_id")}><option value="">Chọn khách hàng…</option>{lk.customers.map((c) => <option key={c.customer_id} value={c.customer_id}>{c.name}</option>)}</Select></Field>
            <Field label="Loại hàng" required><Select required value={f.cargo_type_id} onChange={set("cargo_type_id")}><option value="">Chọn loại hàng…</option>{lk.cargo_types.map((c) => <option key={c.cargo_type_id} value={c.cargo_type_id}>{c.name}{c.required_capability_code ? " (cần thiết bị đặc biệt)" : ""}</option>)}</Select></Field>
            <Field label="Tên hàng hóa" required><Input required value={f.cargo_name} onChange={set("cargo_name")} placeholder="VD: Thực phẩm đóng gói" /></Field>
            <Field label="Số lượng (kiện)" required><Input type="number" min="1" required value={f.quantity} onChange={set("quantity")} /></Field>
            <Field label="Khối lượng (kg)" required><Input type="number" min="1" step="any" required value={f.weight_kg} onChange={set("weight_kg")} /></Field>
            <Field label="Thể tích (m³)" required><Input type="number" min="0.1" step="any" required value={f.volume_m3} onChange={set("volume_m3")} /></Field>
          </div></Card>
        <Card><CardHeader title="Địa điểm và thời gian" sub="Giao hàng phải sau lấy hàng" />
          <div className="px-5 pb-5 grid sm:grid-cols-2 gap-4">
            <Field label="Điểm lấy hàng" required><Select required value={f.pickup_location_id} onChange={set("pickup_location_id")}><option value="">Chọn địa điểm…</option>{locOpts}</Select></Field>
            <Field label="Điểm giao hàng" required><Select required value={f.delivery_location_id} onChange={set("delivery_location_id")}><option value="">Chọn địa điểm…</option>{locOpts}</Select></Field>
            <Field label="Lấy hàng từ" required><Input type="datetime-local" required value={f.pickup_from} onChange={set("pickup_from")} /></Field>
            <Field label="Lấy hàng đến" required><Input type="datetime-local" required value={f.pickup_to} onChange={set("pickup_to")} /></Field>
            <Field label="Giao hàng từ" required><Input type="datetime-local" required value={f.delivery_from} onChange={set("delivery_from")} /></Field>
            <Field label="Giao hàng đến" required><Input type="datetime-local" required value={f.delivery_to} onChange={set("delivery_to")} /></Field>
          </div></Card>
        <Card><CardHeader title="Cước và ghi chú" />
          <div className="px-5 pb-5 grid sm:grid-cols-2 gap-4">
            <Field label="Cước vận chuyển (₫)" required><Input type="number" min="1" required value={f.freight_price} onChange={set("freight_price")} /></Field>
            <Field label="Mức ưu tiên" hint="1 thấp — 5 cao"><Select value={f.priority} onChange={set("priority")}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</Select></Field>
            <Field label="Ghi chú" className="sm:col-span-2"><Textarea value={f.note} onChange={set("note")} placeholder="Yêu cầu xếp dỡ, liên hệ…" /></Field>
          </div></Card>
        <Card><CardHeader title="Yêu cầu vận chuyển đặc biệt" sub="Hệ thống dùng các yêu cầu này khi chọn xe (bảo quản lạnh cần xe có thùng lạnh; loại xe mong muốn được tuân thủ)" />
          <div className="px-5 pb-5 grid sm:grid-cols-2 gap-4">
            <Field label="Điều kiện bảo quản"><Select value={f.storage_condition} onChange={set("storage_condition")}>{["Thường", "Mát", "Lạnh", "Đông lạnh"].map((x) => <option key={x}>{x}</option>)}</Select></Field>
            <Field label="Loại phương tiện mong muốn"><Select value={f.preferred_vehicle_type_id} onChange={set("preferred_vehicle_type_id")}><option value="">Không yêu cầu</option>{lk.vehicle_types.map((t) => <option key={t.vehicle_type_id} value={t.vehicle_type_id}>{t.name}</option>)}</Select></Field>
            <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={f.is_fragile} onChange={(e) => setF((x) => ({ ...x, is_fragile: e.target.checked }))} className="size-4" />Hàng dễ vỡ</label>
            <Field label="Yêu cầu xếp dỡ"><Input value={f.handling_requirements} onChange={set("handling_requirements")} placeholder="VD: Xếp tối đa 2 tầng" maxLength={255} /></Field>
            <Field label="Yêu cầu xử lý riêng"><Input value={f.special_requirements} onChange={set("special_requirements")} placeholder="VD: Giao trước 10h" maxLength={500} /></Field>
          </div></Card>
        {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-4 py-3">{err}</p>}
        <div className="flex justify-end gap-2 pt-2"><Link href="/orders"><Button variant="ghost" type="button">Hủy</Button></Link><Button variant="primary" type="submit" loading={busy}>Tạo đơn hàng</Button></div>
      </div>
    </form>
  );
}
