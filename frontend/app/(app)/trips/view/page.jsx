"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { use, useState } from "react";
import Link from "next/link";
import { ChevronLeft, Play, Pause, Ban, Repeat2, CheckCheck, AlertTriangle } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Definition, StatusBadge, Badge, Button, Skeleton, ErrorBox, ReasonModal, useToast, Table } from "@/components/ui";
import MapView from "@/components/MapView";
import { useAuth } from "@/lib/auth";
import { PlanChanges } from "@/components/FleetOps";
import { TripCosts } from "@/components/CostPanel";
import { money, num, dtFull, dtShort } from "@/lib/format";
import { tripActions } from "@/lib/delivery.mjs";

function Inner() {
  const id = useSearchParams().get("id"); const { data: t, loading, error, reload } = useApi("/trips/" + id); const { can, me } = useAuth(); const toast = useToast();
  const [modal, setModal] = useState(null);
  if (loading) return <Skeleton className="h-[600px]" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const actions = tripActions(t);
  const plan = t.economics.find((e) => e.nature === "Dự kiến"), act = t.economics.find((e) => e.nature === "Thực tế");
  const act_ = (path, body) => async () => { await api(`/trips/${id}/${path}`, { method: "POST", body }); toast("Đã cập nhật chuyến"); reload(); };
  const markers = t.stops.map((s, i) => ({ lat: +s.latitude, lng: +s.longitude, n: i + 1, label: `${s.stop_type}: ${s.address}`, kind: s.stop_type === "Lấy hàng" ? "pickup" : s.stop_type === "Giao hàng" ? "delivery" : i === 0 ? "start" : "end" }));
  const lines = [{ coords: markers.map((m) => [m.lng, m.lat]), color: t.direction === "về" ? "#A8530B" : "#3452D9" }];
  const canBackhaul = t.direction === "đi" && !t.backhaul && ["Đang vận chuyển", "Chờ khởi hành", "Có sự cố"].includes(t.status) && can("planning", "add");
  return (
    <>
      <PageHeader back={<Link href="/trips" className="inline-flex items-center gap-1 text-sm text-ink3 hover:text-ink mb-2"><ChevronLeft size={16} />Chuyến xe</Link>}
        title={<span className="flex items-center gap-3 flex-wrap">{t.trip_code}<StatusBadge status={t.status} />{t.direction === "về" && <Badge tone="brand">Chiều về</Badge>}</span>}
        sub={`${t.start_province} → ${t.end_province} · ${t.vehicle_code} (${t.plate_no}) · ${t.driver_name}`}
        actions={<>
          {canBackhaul && <Link href={`/trips/backhaul/?id=${id}`}><Button variant="primary" icon={Repeat2}>Tìm chiều về</Button></Link>}
          {t.status === "Đang vận chuyển" && can("trips", "edit") && <Button icon={Pause} onClick={() => setModal("pause")}>Tạm dừng</Button>}
          {t.status === "Tạm dừng" && can("trips", "edit") && <Button icon={Play} onClick={() => setModal("resume")}>Tiếp tục</Button>}
          {["Chờ khởi hành", "Tạm dừng"].includes(t.status) && can("trips", "delete") && <Button variant="danger" icon={Ban} onClick={() => setModal("cancel")}>Hủy chuyến</Button>}
        </>} />
      {t.backhaul && <Link href={"/trips/view/?id=" + t.backhaul.backhaul_trip_id} className="block mb-4 rounded-xl border border-ok/30 bg-oks px-4 py-3 text-sm text-ok hover:brightness-95"><span className="font-medium">Đã chốt chiều về {t.backhaul.backhaul_code}</span> · lợi nhuận tăng thêm {money(t.backhaul.incremental_profit)} · giảm {num(t.backhaul.empty_km_saved)} km chạy rỗng →</Link>}
      {t.outbound_code && <Link href={"/trips/view/?id=" + t.outbound_trip_id} className="block mb-4 rounded-xl border border-line bg-surface2 px-4 py-3 text-sm text-ink2 hover:bg-surface3">Chuyến chiều về của <b>{t.outbound_code}</b> →</Link>}
      <div className="grid xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 space-y-4">
          <Card><div className="p-3"><MapView markers={markers} lines={lines} height={340} /></div></Card>
          <Card><CardHeader title="Điểm dừng" sub={t.route ? `${num(t.route.total_distance_km, 1)} km · ${Math.round(t.route.total_duration_min / 60 * 10) / 10} giờ lái xe` : ""} />
            <ol className="px-5 pb-4">{t.stops.map((s, i) => (
              <li key={s.stop_id} className="flex gap-4 py-3 border-t border-line first:border-0">
                <span className="size-7 rounded-full bg-surface3 text-ink2 grid place-items-center text-xs font-semibold tnum shrink-0">{i + 1}</span>
                <div className="flex-1 min-w-0"><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{s.stop_type}</span>{s.order_code && <span className="text-xs text-ink3 tnum">{s.order_code}</span>}
                  {s.result && <Badge tone={s.result === "Thành công" ? "ok" : s.result === "Một phần" ? "warn" : "bad"} dot>{s.result}</Badge>}</div>
                  <p className="text-sm text-ink2">{s.address}</p>{s.fail_reason && <p className="text-xs text-bad mt-0.5">Lý do: {s.fail_reason}</p>}</div>
                <div className="text-right text-xs text-ink3 tnum shrink-0"><p>Dự kiến {dtShort(s.planned_arrival)}</p>{s.actual_arrival && <p className="text-ink2">Thực tế {dtShort(s.actual_arrival)}</p>}</div>
              </li>))}</ol></Card>
          {t.incidents.length > 0 && <Card><CardHeader title="Sự cố" />
            <ul className="px-5 pb-4 divide-y divide-line">{t.incidents.map((i) => (
              <li key={i.incident_id} className="py-3 flex items-start gap-3"><AlertTriangle size={16} className="text-warn mt-0.5" /><div className="flex-1 text-sm"><p className="font-medium">{i.incident_type} <span className="text-ink3 font-normal tnum text-xs">{dtShort(i.occurred_at)}</span></p><p className="text-ink2">{i.description}</p></div>
                {i.status !== "Đã xử lý" ? (can("trips", "edit") && <Button size="sm" icon={CheckCheck} onClick={() => setModal({ resolve: i.incident_id })}>Đã xử lý</Button>) : <Badge tone="ok">Đã xử lý</Badge>}</li>))}</ul></Card>}
        </div>
        <div className="space-y-4">
          {can("trips") && <Card><PlanChanges tripId={t.trip_id} status={t.status} can={can} /></Card>}
          {can("finance") && ["Đang vận chuyển", "Tạm dừng", "Hoàn thành"].includes(t.status) && <Card><TripCosts tripId={t.trip_id} status={t.status} can={can} onChange={reload} /></Card>}
          <Card><CardHeader title="Kinh tế chuyến" />
            <div className="px-5 pb-5"><table className="w-full text-sm tnum"><thead><tr className="text-xs text-ink3"><th className="text-left font-medium pb-2"></th><th className="text-right font-medium pb-2">Dự kiến</th><th className="text-right font-medium pb-2">Thực tế</th></tr></thead>
              <tbody>{[["Doanh thu", "revenue"], ["Chi phí", "total_cost"], ["Lợi nhuận", "contribution_profit"]].map(([l, k], i) => (
                <tr key={k} className={i === 2 ? "border-t border-line font-semibold" : ""}><td className="py-1.5 text-ink2">{l}</td><td className="text-right">{plan ? money(plan[k]) : "—"}</td><td className={"text-right " + (act && i === 2 && +act[k] < 0 ? "text-bad" : "")}>{act ? money(act[k]) : "—"}</td></tr>))}</tbody></table>
              {t.costs.length > 0 && <div className="mt-4 pt-3 border-t border-line space-y-1">{t.costs.filter((c) => c.nature === (act ? "Thực tế" : "Dự kiến")).map((c) => <div key={c.code + c.nature} className="flex justify-between text-xs text-ink3"><span>{c.name}</span><span className="tnum">{money(c.amount)}</span></div>)}</div>}</div></Card>
          <Card><CardHeader title="Thông tin chuyến" />
            <div className="px-5 pb-5"><Definition cols={1} items={[["Khởi hành dự kiến", dtFull(t.planned_start)], ["Kết thúc dự kiến", dtFull(t.planned_end)], t.actual_start && ["Khởi hành thực tế", dtFull(t.actual_start)], t.actual_end && ["Kết thúc thực tế", dtFull(t.actual_end)], ["Tải còn trống", `${num(t.residual_weight_kg)} kg · ${num(t.residual_volume_m3, 1)} m³`], t.direction === "về" ? null : ["Quãng rỗng về kho", t.empty_return_km != null ? num(t.empty_return_km, 1) + " km" : "—"]]} /></div></Card>
          <Card><CardHeader title="Đơn trong chuyến" />
            <ul className="px-5 pb-4 divide-y divide-line">{t.orders.map((o) => <li key={o.order_id}><Link href={"/orders/view/?id=" + o.order_id} className="py-2.5 flex items-center gap-2 text-sm hover:text-brand"><span className="tnum font-medium">{o.order_code}</span><span className="flex-1 text-ink3 truncate">{o.customer_name}</span><StatusBadge status={o.status} /></Link></li>)}</ul></Card>
          <Card><CardHeader title="Lịch sử trạng thái" />
            <ol className="px-5 pb-5 space-y-3">{t.history.map((h, i) => <li key={i} className="text-sm"><p className="font-medium">{h.new_status}</p><p className="text-xs text-ink3 tnum">{dtFull(h.changed_at)}{h.changed_by ? " · " + h.changed_by : ""}</p>{h.reason && <p className="text-xs text-ink2">{h.reason}</p>}</li>)}</ol></Card>
        </div>
      </div>
      <ReasonModal open={modal === "pause"} onClose={() => setModal(null)} title="Tạm dừng chuyến" onSubmit={(reason) => act_("pause", { reason })()} confirmText="Tạm dừng" />
      <ReasonModal open={modal === "resume"} onClose={() => setModal(null)} title="Tiếp tục chuyến" onSubmit={(reason) => act_("resume", { reason })()} confirmText="Tiếp tục" maxLength={235} />
      <ReasonModal open={modal === "cancel"} onClose={() => setModal(null)} title="Hủy chuyến" danger confirmText="Hủy chuyến" description="Các đơn trong chuyến sẽ được trả về Chờ phân công." onSubmit={(reason) => act_("cancel", { reason })()} />
      <ReasonModal open={!!modal?.resolve} onClose={() => setModal(null)} title="Xử lý sự cố" label="Biện pháp đã thực hiện" confirmText="Đánh dấu đã xử lý" onSubmit={async (reason) => { await api(`/incidents/${modal.resolve}/resolve`, { method: "POST", body: { reason } }); toast("Đã xử lý sự cố"); reload(); }} />
    </>
  );
}

export default function Page() { return <Suspense fallback={<div className="skeleton h-96" />}><Inner /></Suspense>; }
