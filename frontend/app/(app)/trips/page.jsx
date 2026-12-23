"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus, Route, ArrowRight } from "lucide-react";
import { useApi, PageHeader, Card, Button, Tabs, Table, StatusBadge, Badge, ErrorBox, Empty } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { dtShort } from "@/lib/format";

const TABS = [["", "Tất cả"], ["Chờ khởi hành", "Chờ khởi hành"], ["Đang vận chuyển", "Đang chạy"], ["Có sự cố", "Sự cố"], ["Hoàn thành", "Hoàn thành"], ["Đã hủy", "Đã hủy"]];
export default function Trips() {
  const [tab, setTab] = useState(""); const router = useRouter(); const { can } = useAuth();
  const { data, loading, error, reload } = useApi("/trips" + (tab ? "?status=" + encodeURIComponent(tab) : ""));
  const rows = (data || []).map((t) => ({ ...t, id: t.trip_id }));
  return (
    <>
      <PageHeader title="Chuyến xe" sub="Chuyến đi, chuyến chiều về và tiến độ thực hiện" actions={can("trips", "add") && <Link href="/trips/new"><Button variant="primary" icon={Plus}>Lập chuyến</Button></Link>} />
      <Card>
        <div className="p-4 border-b border-line"><Tabs tabs={TABS.map(([value, label]) => ({ value, label }))} value={tab} onChange={setTab} /></div>
        <ErrorBox error={error} onRetry={reload} />
        <Table loading={loading} rows={rows} onRow={(r) => router.push("/trips/view/?id=" + r.trip_id)} empty={<Empty icon={Route} title="Chưa có chuyến nào" sub="Lập chuyến từ các đơn đang chờ phân công." />}
          cols={[
            { key: "trip_code", label: "Mã chuyến", render: (r) => <div className="flex items-center gap-2"><span className="font-medium tnum">{r.trip_code}</span>{r.direction === "về" && <Badge tone="brand">Chiều về</Badge>}</div> },
            { key: "route", label: "Hành trình", render: (r) => <span className="inline-flex items-center gap-1.5 text-ink2">{r.start_province}<ArrowRight size={13} className="text-ink3" />{r.end_province}</span> },
            { key: "veh", label: "Xe / Tài xế", render: (r) => <div><p className="font-medium">{r.vehicle_code} <span className="text-ink3 font-normal tnum">{r.plate_no}</span></p><p className="text-xs text-ink3">{r.driver_name}</p></div> },
            { key: "order_count", label: "Đơn", align: "right" },
            { key: "planned_start", label: "Khởi hành", render: (r) => <span className="tnum text-ink2">{dtShort(r.planned_start)}</span> },
            { key: "status", label: "Trạng thái", render: (r) => <StatusBadge status={r.status} /> },
          ]} />
      </Card>
    </>
  );
}
