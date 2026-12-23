"use client";
import { useState, useMemo, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ChevronLeft, ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Field, Input, Select, Button, Skeleton, Empty, useToast, Meter, Badge } from "@/components/ui";
import { toLocalInput, fromLocalInput, num, money } from "@/lib/format";

function Form() {
  const sp = useSearchParams(); const router = useRouter(); const toast = useToast();
  const { data: orders, loading: l1 } = useApi("/orders?status=" + encodeURIComponent("Chờ phân công"));
  const { data: fleet, loading: l2 } = useApi("/fleet/available"); const { data: lk } = useApi("/lookups");
  const [sel, setSel] = useState(() => (sp.get("order") ? [+sp.get("order")] : []));
  const [vid, setVid] = useState(""); const [did, setDid] = useState(""); const [start, setStart] = useState(""); const [when, setWhen] = useState(toLocalInput(new Date(Date.now() + 26 * 3600e3)));
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const chosen = useMemo(() => (orders || []).filter((o) => sel.includes(o.order_id)), [orders, sel]);
  const veh = fleet?.vehicles.find((v) => v.vehicle_id === +vid);
  const w = chosen.reduce((a, o) => a + +o.weight_kg, 0), v = chosen.reduce((a, o) => a + +o.volume_m3, 0);
  const toggle = (id) => setSel((s) => s.includes(id) ? s.filter((x) => x !== id) : s.length >= 8 ? s : [...s, id]);
  const submit = async (e) => {
    e.preventDefault(); setErr(""); if (!sel.length) return setErr("Chọn ít nhất một đơn hàng");
    setBusy(true);
    try {
      const startLoc = start || String(chosen[0].order_id && lk.locations.find((l) => l.address === chosen[0].pickup_address)?.location_id);
      const r = await api("/trips", { method: "POST", body: { vehicle_id: +vid, driver_id: +did, order_ids: sel, start_location_id: +startLoc, planned_start: fromLocalInput(when) } });
      toast(`Đã lập chuyến ${r.trip_code} · ${num(r.km, 0)} km`); router.push("/trips/view/?id=" + r.trip_id);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  if (l1 || l2 || !lk) return <Skeleton className="h-96" />;
  return (
    <form onSubmit={submit}>
      <PageHeader back={<Link href="/trips" className="inline-flex items-center gap-1 text-sm text-ink3 hover:text-ink mb-2"><ChevronLeft size={16} />Chuyến xe</Link>} title="Lập chuyến" sub="Chọn tối đa 8 đơn. Hệ thống sắp xếp điểm dừng và kiểm tra tải trọng, bằng lái, thiết bị." />
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <Card className="lg:col-span-3 self-start"><CardHeader title="1. Chọn đơn hàng" sub={`${orders.length} đơn chờ phân công`} />
          {orders.length === 0 ? <Empty title="Không còn đơn chờ phân công" /> :
            <ul className="px-3 pb-3 max-h-[560px] overflow-auto">{orders.map((o) => { const on = sel.includes(o.order_id); return (
              <li key={o.order_id}><label className={"flex gap-3 items-start p-3 rounded-lg cursor-pointer transition " + (on ? "bg-brands" : "hover:bg-surface2")}>
                <input type="checkbox" className="mt-1 size-4 accent-[var(--brand)]" checked={on} disabled={!on && sel.length >= 8} onChange={() => toggle(o.order_id)} />
                <div className="flex-1 min-w-0"><div className="flex items-center gap-2"><span className="font-medium tnum">{o.order_code}</span><span className="text-sm text-ink2 truncate">{o.customer_name}</span></div>
                  <p className="text-sm text-ink2 flex items-center gap-1.5 mt-0.5">{o.pickup_province}<ArrowRight size={12} className="text-ink3" />{o.delivery_province}</p>
                  <p className="text-xs text-ink3 mt-0.5">{o.cargo_name} · {num(o.weight_kg)} kg · {num(o.volume_m3, 1)} m³</p></div>
                <span className="text-sm tnum text-ink2">{money(o.freight_price)}</span></label></li>); })}</ul>}
        </Card>
        <div className="lg:col-span-2 space-y-4 self-start">
          <Card><CardHeader title="2. Xe và tài xế" />
            <div className="px-5 pb-5 space-y-4">
              <Field label="Xe" required><Select required value={vid} onChange={(e) => setVid(e.target.value)}><option value="">Chọn xe sẵn sàng…</option>{fleet.vehicles.map((x) => <option key={x.vehicle_id} value={x.vehicle_id}>{x.vehicle_code} · {x.vehicle_type} · {num(x.max_payload_kg)} kg</option>)}</Select></Field>
              <Field label="Tài xế" required><Select required value={did} onChange={(e) => setDid(e.target.value)}><option value="">Chọn tài xế sẵn sàng…</option>{fleet.drivers.map((x) => <option key={x.driver_id} value={x.driver_id}>{x.full_name} · hạng {x.license_class}</option>)}</Select></Field>
              <Field label="Điểm xuất phát" hint="Mặc định là điểm lấy hàng đầu tiên"><Select value={start} onChange={(e) => setStart(e.target.value)}><option value="">Điểm lấy hàng đầu tiên</option>{lk.locations.map((l) => <option key={l.location_id} value={l.location_id}>{l.address}</option>)}</Select></Field>
              <Field label="Giờ xuất phát" required><Input type="datetime-local" required value={when} onChange={(e) => setWhen(e.target.value)} /></Field>
            </div></Card>
          <Card><CardHeader title="Tổng hàng đã chọn" sub={chosen.length ? `${chosen.length} đơn · Tỷ lệ nếu chở cùng lúc. Khi lập chuyến, hệ thống kiểm tra tải từng chặng.` : "Chưa chọn đơn"} />
            <div className="px-5 pb-5 space-y-4"><Meter label="Khối lượng" value={w} max={veh ? +veh.max_payload_kg : 0} unit="kg" /><Meter label="Thể tích" value={v} max={veh ? +veh.cargo_volume_m3 : 0} unit="m³" />
              {!veh && <p className="text-xs text-ink3">Chọn xe để xem mức sử dụng tải.</p>}</div></Card>
          {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-4 py-3">{err}</p>}
          <Button variant="primary" type="submit" loading={busy} className="w-full">Lập chuyến</Button>
        </div>
      </div>
    </form>
  );
}
export default function NewTrip() { return <Suspense fallback={<Skeleton className="h-96" />}><Form /></Suspense>; }
