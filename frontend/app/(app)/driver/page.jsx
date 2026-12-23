"use client";
import Link from "next/link";
import { ArrowRight, ChevronRight } from "lucide-react";
import { useApi, PageHeader, Card, StatusBadge, Skeleton, Empty, ErrorBox } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { dtShort } from "@/lib/format";

export default function DriverHome() {
  const { data, loading, error, reload } = useApi("/driver/trips"); const { me } = useAuth();
  const active = (data || []).filter((t) => ["Đang vận chuyển", "Có sự cố", "Tạm dừng"].includes(t.status));
  const rest = (data || []).filter((t) => !active.includes(t));
  const Item = ({ t, big }) => (
    <Link href={"/driver/trip/?id=" + t.trip_id}><Card className={"p-4 active:scale-[.99] transition " + (big ? "border-brand ring-1 ring-brands" : "")}>
      <div className="flex items-center justify-between"><span className="font-semibold tnum">{t.trip_code}</span><StatusBadge status={t.status} /></div>
      <p className="mt-2 flex items-center gap-1.5 text-ink2">{t.start_province}<ArrowRight size={14} className="text-ink3" />{t.end_province}</p>
      <div className="mt-2 flex items-center justify-between text-xs text-ink3"><span>{t.vehicle_code} · {t.order_count} đơn · {dtShort(t.planned_start)}</span><ChevronRight size={16} /></div></Card></Link>);
  return (
    <div className="max-w-xl mx-auto">
      <PageHeader title={`Xin chào, ${me?.full_name?.split(" ").slice(-1)[0] || ""}`} sub="Các chuyến được giao cho bạn" />
      <ErrorBox error={error} onRetry={reload} />
      {loading ? <Skeleton className="h-28" /> : (data || []).length === 0 ? <Card><Empty title="Chưa có chuyến được giao" sub="Khi điều phối viên phân công, chuyến sẽ hiện ở đây." /></Card> : <div className="space-y-3">
        {active.length > 0 && <p className="text-xs font-medium uppercase tracking-wide text-ink3">Đang thực hiện</p>}{active.map((t) => <Item key={t.trip_id} t={t} big />)}
        {rest.length > 0 && <p className="text-xs font-medium uppercase tracking-wide text-ink3 pt-2">Sắp tới và đã xong</p>}{rest.map((t) => <Item key={t.trip_id} t={t} />)}</div>}
    </div>
  );
}
