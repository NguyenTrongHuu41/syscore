"use client";
import { useState, useMemo, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus, Search, PackageSearch, ArrowRight, Upload } from "lucide-react";
import { useApi, PageHeader, Card, Button, Tabs, Table, StatusBadge, Input, ErrorBox, Empty, Pager } from "@/components/ui";
import { ImportModal } from "@/components/ImportModal";
import { useAuth } from "@/lib/auth";
import { money, num, dtShort } from "@/lib/format";

const TABS = [["", "Tất cả"], ["Chờ phân công", "Chờ phân công"], ["Chờ lấy hàng", "Chờ lấy hàng"], ["Đang giao hàng", "Đang giao"], ["Giao thành công", "Thành công"], ["Đã hủy", "Đã hủy"]];
export default function Orders() {
  const [tab, setTab] = useState(""); const [q, setQ] = useState(""); const [dq, setDq] = useState(""); const router = useRouter(); const { can } = useAuth();
  const [page, setPage] = useState(1); const [size, setSize] = useState(25); const [sort, setSort] = useState({ by: "received_at", dir: "desc" }); const [imp, setImp] = useState(false);
  useEffect(() => { const t = setTimeout(() => { setDq(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const qs = new URLSearchParams({ page, page_size: size, sort_by: sort.by, sort_dir: sort.dir, ...(tab && { status: tab }), ...(dq && { q: dq }) });
  const { data, loading, error, reload } = useApi("/orders?" + qs);
  const rows = useMemo(() => (data?.items || []).map((o) => ({ ...o, id: o.order_id })), [data]);
  const onSort = (k) => { setSort((s) => ({ by: k, dir: s.by === k && s.dir === "asc" ? "desc" : "asc" })); setPage(1); };
  return (
    <>
      <PageHeader title="Đơn hàng" sub="Tiếp nhận, theo dõi trạng thái và xếp đơn vào chuyến" actions={can("orders", "add") && <><Button icon={Upload} onClick={() => setImp(true)}>Nhập Excel</Button><Link href="/orders/new"><Button variant="primary" icon={Plus}>Tạo đơn hàng</Button></Link></>} />
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 border-b border-line">
          <Tabs tabs={TABS.map(([v, l]) => ({ value: v, label: l }))} value={tab} onChange={(v) => { setTab(v); setPage(1); }} />
          <div className="relative w-full sm:w-72"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink3" /><Input className="pl-9" placeholder="Tìm mã đơn, khách hàng, hàng hóa…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm đơn hàng" /></div>
        </div>
        <ErrorBox error={error} onRetry={reload} />
        <Table loading={loading} rows={rows} sort={sort} onSort={onSort} onRow={(r) => router.push("/orders/view/?id=" + r.order_id)}
          empty={<Empty icon={PackageSearch} title="Không có đơn hàng phù hợp" sub="Thử đổi bộ lọc hoặc tạo đơn mới." />}
          cols={[
            { key: "order_code", sortKey: "order_code", label: "Mã đơn", render: (r) => <span className="font-medium tnum whitespace-nowrap">{r.order_code}</span> },
            { key: "customer_name", sortKey: "customer", label: "Khách hàng", render: (r) => <div><p className="font-medium">{r.customer_name}</p><p className="text-xs text-ink3">{r.cargo_name}</p></div> },
            { key: "route", label: "Hành trình", render: (r) => <span className="inline-flex items-center gap-1.5 text-ink2">{r.pickup_province}<ArrowRight size={13} className="text-ink3" />{r.delivery_province}</span> },
            { key: "weight_kg", sortKey: "weight", label: "Khối lượng", align: "right", render: (r) => <>{num(r.weight_kg)} kg<p className="text-xs text-ink3">{num(r.volume_m3, 1)} m³</p></> },
            { key: "freight_price", sortKey: "freight", label: "Cước", align: "right", render: (r) => money(r.freight_price) },
            { key: "pickup_from", sortKey: "pickup_from", label: "Lấy hàng từ", render: (r) => <span className="tnum text-ink2 whitespace-nowrap">{dtShort(r.pickup_from)}</span> },
            { key: "status", sortKey: "status", label: "Trạng thái", render: (r) => <div className="space-y-1"><StatusBadge status={r.status} />{r.trip_code && <p className="text-xs text-ink3">{r.trip_code}</p>}</div> },
          ]} />
        {data && <Pager page={data.page} pages={data.pages} total={data.total} pageSize={size} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />}
      </Card>
      <ImportModal entity="orders" open={imp} onClose={() => setImp(false)} onDone={reload} />
    </>
  );
}
