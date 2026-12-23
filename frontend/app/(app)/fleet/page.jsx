"use client";
import { useState } from "react";
import { useApi, PageHeader, Card, Tabs, Table, Badge, ErrorBox } from "@/components/ui";
import { num, dShort } from "@/lib/format";

const T = { "Sẵn sàng": "ok", "Đang chạy": "brand", "Bảo trì": "warn", "Ngừng hoạt động": "neutral" };
export default function Fleet() {
  const [tab, setTab] = useState("veh");
  const v = useApi("/vehicles"), d = useApi("/drivers");
  return (
    <>
      <PageHeader title="Đội xe" sub="Phương tiện, tài xế và năng lực vận chuyển" />
      <Card>
        <div className="p-4 border-b border-line"><Tabs value={tab} onChange={setTab} tabs={[{ value: "veh", label: "Xe", count: v.data?.length }, { value: "drv", label: "Tài xế", count: d.data?.length }]} /></div>
        <ErrorBox error={v.error || d.error} />
        {tab === "veh" ? <Table loading={v.loading} rows={(v.data || []).map((x) => ({ ...x, id: x.vehicle_id }))} cols={[
          { key: "vehicle_code", label: "Mã xe", render: (r) => <span className="font-medium tnum">{r.vehicle_code}</span> },
          { key: "plate_no", label: "Biển số", render: (r) => <span className="tnum">{r.plate_no}</span> },
          { key: "vehicle_type", label: "Loại xe" },
          { key: "max_payload_kg", label: "Tải trọng", align: "right", render: (r) => num(r.max_payload_kg) + " kg" },
          { key: "cargo_volume_m3", label: "Thể tích", align: "right", render: (r) => num(r.cargo_volume_m3, 1) + " m³" },
          { key: "capabilities", label: "Thiết bị", render: (r) => r.capabilities || <span className="text-ink3">—</span> },
          { key: "status", label: "Trạng thái", render: (r) => <Badge tone={T[r.status] || "neutral"} dot>{r.status}</Badge> }]} />
        : <Table loading={d.loading} rows={(d.data || []).map((x) => ({ ...x, id: x.driver_id }))} cols={[
          { key: "driver_code", label: "Mã", render: (r) => <span className="font-medium tnum">{r.driver_code}</span> },
          { key: "full_name", label: "Họ tên" }, { key: "phone", label: "Điện thoại", render: (r) => <span className="tnum">{r.phone}</span> },
          { key: "license_class", label: "Hạng bằng", render: (r) => <Badge>{r.license_class}</Badge> },
          { key: "license_expiry", label: "Hạn bằng", render: (r) => <span className="tnum">{dShort(r.license_expiry)}</span> },
          { key: "status", label: "Trạng thái", render: (r) => <Badge tone={T[r.status] || "neutral"} dot>{r.status}</Badge> }]} />}
      </Card>
    </>
  );
}
