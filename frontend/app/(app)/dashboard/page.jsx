"use client";
import Link from "next/link";
import { PackageSearch, Route, Repeat2, TrendingUp, Plus } from "lucide-react";
import { useApi, PageHeader, Stat, Card, CardHeader, Button, Skeleton, ErrorBox, Badge, cx } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { moneyShort, num, money, dtShort } from "@/lib/format";

const BAR = { "Chờ phân công": "bg-ink3/50", "Đã phân công": "bg-info/70", "Đã ghép chiều về": "bg-brand/60", "Chờ lấy hàng": "bg-info", "Đang lấy hàng": "bg-brand/80", "Đã lấy hàng": "bg-brand/80", "Đang giao hàng": "bg-brand", "Giao thành công": "bg-ok", "Giao một phần": "bg-warn", "Giao không thành công": "bg-bad", "Đã hủy": "bg-ink3/30" };
const ACT = { create: "Tạo", update: "Cập nhật", status_change: "Đổi trạng thái", approve: "Phê duyệt", login: "Đăng nhập", config: "Cấu hình" };

export default function Dashboard() {
  const { data, loading, error, reload } = useApi("/dashboard"); const { can } = useAuth(); const kp = useApi(can("reports") ? "/dashboard/kpi?days=30" : null);
  const k = data;
  const trips = (s) => k?.trips_by_status.find((x) => x.status === s)?.n || 0;
  const plan = k?.econ.find((e) => e.nature === "Dự kiến"), act = k?.econ.find((e) => e.nature === "Thực tế");
  const total = k?.orders_by_status.reduce((a, b) => a + b.n, 0) || 0;
  return (
    <>
      <PageHeader title="Tổng quan" sub="Tình hình vận hành và hiệu quả khai thác chiều về"
        actions={<>{can("orders", "add") && <Link href="/orders/new"><Button icon={Plus}>Tạo đơn</Button></Link>}{can("trips", "add") && <Link href="/trips/new"><Button variant="primary" icon={Route}>Lập chuyến</Button></Link>}</>} />
      <ErrorBox error={error} onRetry={reload} />
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {loading ? [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[118px]" />) : <>
          <Stat label="Đơn chờ phân công" value={num(k.pending_orders)} sub="Cần xếp vào chuyến" icon={PackageSearch} tone={k.pending_orders > 0 ? "warn" : undefined} />
          <Stat label="Chuyến đang vận chuyển" value={num(trips("Đang vận chuyển"))} sub={`${num(trips("Chờ khởi hành"))} chuyến chờ khởi hành`} icon={Route} tone="brand" />
          <Stat label="Phương án chiều về đã chốt" value={num(k.backhaul.confirmed)} sub={`${num(k.backhaul.empty_km)} km chạy rỗng được lấp`} icon={Repeat2} />
          <Stat label="Lợi nhuận tăng thêm" value={moneyShort(k.backhaul.profit)} sub="Từ khai thác chiều về" icon={TrendingUp} tone="ok" />
        </>}
      </div>
      {kp.data && <div className="mt-4"><p className="text-xs text-ink3 mb-2">30 ngày gần nhất so với 30 ngày trước đó</p><div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">{kp.data.kpi.filter((x) => ["REVENUE", "PROFIT", "MARGIN", "ON_TIME"].includes(x.code)).map((x) => { const money_ = x.unit === "VND"; const d = x.value != null && x.prev ? Math.round(100 * (x.value - x.prev) / Math.abs(x.prev)) : null; return <Stat key={x.code} label={x.name} value={x.value == null ? "—" : money_ ? moneyShort(x.value) : num(x.value, 1) + (x.unit === "%" ? "%" : "")} sub={d == null ? "Chưa có kỳ trước để so sánh" : (d >= 0 ? "▲ " : "▼ ") + Math.abs(d) + "% so với kỳ trước"} tone={d == null ? undefined : d >= 0 ? "ok" : "bad"} />; })}</div></div>}
      <div className="grid xl:grid-cols-3 gap-4 mt-4">
        <Card className="xl:col-span-2">
          <CardHeader title="Đơn hàng theo trạng thái" sub={loading ? "" : `${num(total)} đơn`} />
          <div className="px-5 pb-5">
            {loading ? <Skeleton className="h-24" /> : <>
              <div className="flex h-3 rounded-full overflow-hidden bg-surface3 gap-px">{k.orders_by_status.map((s) => <div key={s.status} title={`${s.status}: ${s.n}`} className={cx(BAR[s.status] || "bg-ink3")} style={{ width: (s.n / total) * 100 + "%" }} />)}</div>
              <ul className="mt-4 grid sm:grid-cols-2 gap-x-8 gap-y-2">{k.orders_by_status.map((s) => (
                <li key={s.status} className="flex items-center gap-2 text-sm"><span className={cx("size-2.5 rounded-full", BAR[s.status])} /><span className="text-ink2 flex-1">{s.status}</span><span className="tnum font-medium">{s.n}</span></li>))}</ul>
            </>}
          </div>
        </Card>
        <Card>
          <CardHeader title="Kết quả kinh tế" sub="Cộng dồn mọi chuyến" />
          <div className="px-5 pb-5 space-y-4">
            {loading ? <Skeleton className="h-24" /> : [["Dự kiến", plan], ["Thực tế", act]].map(([n, e]) => (
              <div key={n}><div className="flex justify-between text-sm"><span className="text-ink3">{n} {e ? `· ${e.trips} chuyến` : ""}</span><span className={cx("tnum font-semibold", e && Number(e.profit) < 0 ? "text-bad" : "text-ink")}>{e ? money(e.profit) : "—"}</span></div>
                {e && <p className="text-xs text-ink3 tnum mt-0.5">Doanh thu {moneyShort(e.revenue)} − chi phí {moneyShort(e.cost)}</p>}</div>))}
          </div>
        </Card>
      </div>
      <Card className="mt-4">
        <CardHeader title="Hoạt động gần đây" />
        <ul className="px-5 pb-4 divide-y divide-line">
          {loading ? <Skeleton className="h-24 my-2" /> : k.recent.length === 0 ? <li className="py-6 text-sm text-ink3 text-center">Chưa có hoạt động</li> : k.recent.map((r, i) => (
            <li key={i} className="py-2.5 flex items-center gap-3 text-sm"><Badge tone="neutral">{ACT[r.action_type] || r.action_type}</Badge><span className="flex-1 text-ink2">{r.entity_name} <span className="tnum text-ink3">#{r.entity_pk}</span></span><span className="text-ink3 text-xs hidden sm:block">{r.full_name || "Hệ thống"}</span><span className="text-xs text-ink3 tnum w-24 text-right">{dtShort(r.logged_at)}</span></li>))}
        </ul>
      </Card>
    </>
  );
}
