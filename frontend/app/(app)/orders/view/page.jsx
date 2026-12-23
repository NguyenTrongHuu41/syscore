"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { use, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ArrowRight, Pencil } from "lucide-react";
import { EditOrderModal, OrderChanges, OrderAttachments } from "@/components/OrderPanels";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Definition, StatusBadge, Button, Skeleton, ErrorBox, ReasonModal, useToast } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { money, num, dtFull } from "@/lib/format";

function Inner() {
  const id = useSearchParams().get("id"); const { data: o, loading, error, reload } = useApi("/orders/" + id); const { can } = useAuth(); const toast = useToast();
  const [cancel, setCancel] = useState(false); const [edit, setEdit] = useState(false); const [rk, setRk] = useState(0);
  if (loading) return <Skeleton className="h-96" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const OPEN = ["Chờ phân công", "Đã phân công", "Đã ghép chiều về", "Chờ lấy hàng", "Đang lấy hàng", "Đã lấy hàng", "Đang giao hàng"]; const canEdit = can("orders", "edit") && OPEN.includes(o.status);
  const canCancel = can("orders", "edit") && !["Đã hủy", "Giao thành công", "Giao một phần", "Giao không thành công"].includes(o.status) && !o.trip_id;
  return (
    <>
      <PageHeader back={<Link href="/orders" className="inline-flex items-center gap-1 text-sm text-ink3 hover:text-ink mb-2"><ChevronLeft size={16} />Đơn hàng</Link>}
        title={<span className="flex items-center gap-3 flex-wrap">{o.order_code}<StatusBadge status={o.status} /></span>} sub={`${o.customer_name} · tiếp nhận ${dtFull(o.received_at)}`}
        actions={<>{o.trip_id && <Link href={"/trips/view/?id=" + o.trip_id}><Button>Xem chuyến {o.trip_code}</Button></Link>}{canEdit && <Button icon={Pencil} onClick={() => setEdit(true)}>Sửa đơn</Button>}{canCancel && <Button variant="danger" onClick={() => setCancel(true)}>Hủy đơn</Button>}</>} />
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <Card><CardHeader title="Hành trình" />
            <div className="px-5 pb-5 grid sm:grid-cols-[1fr_auto_1fr] gap-4 items-start">
              <div className="rounded-lg bg-surface2 p-4"><p className="text-xs text-ink3">Lấy hàng</p><p className="font-medium mt-1">{o.pickup_address}</p><p className="text-xs text-ink3 mt-2 tnum">{dtFull(o.pickup_from)} → {dtFull(o.pickup_to)}</p></div>
              <ArrowRight className="text-ink3 hidden sm:block mt-8" />
              <div className="rounded-lg bg-surface2 p-4"><p className="text-xs text-ink3">Giao hàng</p><p className="font-medium mt-1">{o.delivery_address}</p><p className="text-xs text-ink3 mt-2 tnum">{dtFull(o.delivery_from)} → {dtFull(o.delivery_to)}</p></div>
            </div></Card>
          {(o.parent_order_id || o.original_weight_kg != null) && <Card><CardHeader title="Lấy hàng một phần" />
            <div className="px-5 pb-5 space-y-2 text-sm">
              {o.parent_order_id && <p>Phần còn lại từ <Link className="text-brand underline" href={`/orders/view/?id=${o.parent_order_id}`}>{o.parent_order_code || `đơn #${o.parent_order_id}`}</Link></p>}
              {o.original_weight_kg != null && <p>Thực lấy {num(o.weight_kg, 2)} / {num(o.original_weight_kg, 2)} kg. Đã tách {num(o.original_weight_kg - o.weight_kg, 2)} kg sang {o.remainder_order_id ? <Link className="text-brand underline" href={`/orders/view/?id=${o.remainder_order_id}`}>{o.remainder_order_code || `đơn #${o.remainder_order_id}`}</Link> : "đơn riêng"}.</p>}
              <p className="text-ink3">Cước hiển thị chỉ tính cho phần hàng của đơn này.</p>
            </div></Card>}
          <Card><CardHeader title="Hàng hóa và cước" />
            <div className="px-5 pb-5"><Definition cols={3} items={[["Hàng hóa", o.cargo_name], ["Loại hàng", o.cargo_type], ["Số lượng", num(o.quantity, 2) + " kiện"], ["Khối lượng", num(o.weight_kg, 2) + " kg"], ["Thể tích", num(o.volume_m3, 2) + " m³"], ["Cước vận chuyển", money(o.freight_price)], ["Mức ưu tiên", o.priority + " / 5"], ["Kênh tiếp nhận", o.source_channel], ["Ghi chú", o.note]]} /></div></Card>
          <Card><CardHeader title="Yêu cầu vận chuyển đặc biệt" />
            <div className="px-5 pb-5"><Definition cols={3} items={[["Bảo quản", o.storage_condition], ["Loại xe mong muốn", o.preferred_vehicle_type || "Không yêu cầu"], ["Hàng dễ vỡ", o.is_fragile ? "Có" : "Không"], ["Yêu cầu xếp dỡ", o.handling_requirements], ["Yêu cầu xử lý riêng", o.special_requirements]]} /></div></Card>
          <OrderAttachments id={id} canEdit={can("orders", "edit") && o.status !== "Đã hủy"} />
        </div>
        <div className="space-y-4 self-start">
        <Card><CardHeader title="Lịch sử trạng thái" />
          <ol className="px-5 pb-5 relative">
            {o.history.map((h, i) => (
              <li key={i} className="relative pl-6 pb-5 last:pb-0">
                {i < o.history.length - 1 && <span className="absolute left-[5px] top-3 bottom-0 w-px bg-line" />}
                <span className={"absolute left-0 top-1.5 size-[11px] rounded-full border-2 border-surface " + (i === o.history.length - 1 ? "bg-brand ring-2 ring-brands" : "bg-line2")} />
                <p className="text-sm font-medium">{h.new_status}</p>
                <p className="text-xs text-ink3 tnum">{dtFull(h.changed_at)}{h.changed_by ? " · " + h.changed_by : ""}</p>
                {h.reason && <p className="text-xs text-ink2 mt-1">Lý do: {h.reason}</p>}
              </li>))}
          </ol></Card>
        <OrderChanges id={id} refreshKey={o.version} />
        </div>
      </div>
      {edit && <EditOrderModal key={o.version} o={o} open onClose={() => setEdit(false)} onSaved={reload} />}
      <ReasonModal open={cancel} onClose={() => setCancel(false)} title="Hủy đơn hàng" danger confirmText="Hủy đơn" description="Đơn đã hủy không thể khôi phục. Lý do sẽ được lưu vào lịch sử."
        onSubmit={async (reason) => { await api(`/orders/${id}/cancel`, { method: "POST", body: { reason } }); toast("Đã hủy đơn hàng"); reload(); }} />
    </>
  );
}

export default function Page() { return <Suspense fallback={<div className="skeleton h-96" />}><Inner /></Suspense>; }
