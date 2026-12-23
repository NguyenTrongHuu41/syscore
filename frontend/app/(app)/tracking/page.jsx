"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { Radar, ScanSearch, AlertTriangle, SatelliteDish } from "lucide-react";
import dynamic from "next/dynamic";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Badge, Button, Tabs, Table, ErrorBox, Empty, Modal, Field, Select, Textarea, useToast } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { dtShort, tShort } from "@/lib/format";

const MapView = dynamic(() => import("@/components/MapView"), { ssr: false, loading: () => <div className="skeleton h-[440px]" /> });
const ATONE = { "Đã chậm": "bad", "Nguy cơ chậm": "warn", "Mất GPS": "neutral" };
const ago = (d) => { const m = Math.round((Date.now() - new Date(d)) / 60000); return m < 1 ? "vừa xong" : m < 60 ? m + " phút trước" : Math.round(m / 60) + " giờ trước"; };

function useInterval(fn, ms) { useEffect(() => { const t = setInterval(fn, ms); return () => clearInterval(t); }, [fn, ms]); }

export default function Tracking() {
  const { can } = useAuth(); const toast = useToast(); const [tab, setTab] = useState("live"); const [busy, setBusy] = useState(false);
  const live = useApi("/fleet/live"), al = useApi("/alerts"), inc = useApi("/incidents");
  useInterval(() => { live.reload(); al.reload(); }, 20000);
  const [act, setAct] = useState(null); const [txt, setTxt] = useState(""); const [out, setOut] = useState("");
  const markers = (live.data || []).filter((x) => x.has_position).map((x) => ({ lat: +x.latitude, lng: +x.longitude, label: `${x.plate_no} · ${x.trip_code} · ${x.driver_name} · ${x.speed_kmh ?? 0} km/h · ${ago(x.recorded_at)}`, kind: x.stale ? "end" : "here" }));
  const run = async () => { setBusy(true); try { const r = await api("/monitor/run", { method: "POST" }); toast(`Quét xong: ${r.delay} chậm, ${r.gps} mất GPS`); al.reload(); } catch (e) { toast(e.message, "bad"); } finally { setBusy(false); } };
  const ack = async (a, status) => { try { await api(`/alerts/${a.alert_id}`, { method: "PUT", body: { status } }); al.reload(); } catch (e) { toast(e.message, "bad"); } };
  const addAction = async () => { try { await api(`/incidents/${act.incident_id}/actions`, { method: "POST", body: { action_text: txt, outcome: out || null } }); toast("Đã ghi hành động"); setAct(null); setTxt(""); setOut(""); inc.reload(); } catch (e) { toast(e.message, "bad"); } };
  const open = (al.data || []).filter((a) => a.status !== "Đã xử lý").length;
  return (
    <>
      <PageHeader title="Theo dõi vận chuyển" sub="Vị trí xe báo về từ GPS và cảnh báo chậm trễ. Đây là kết quả lập kế hoạch kèm vị trí báo về, không phải hệ thống điều phối thời gian thực."
        actions={can("trips", "edit") && <Button icon={ScanSearch} loading={busy} onClick={run}>Quét cảnh báo ngay</Button>} />
      <Card className="mb-5"><div className="p-4"><Tabs tabs={[{ value: "live", label: "Bản đồ xe" }, { value: "alerts", label: `Cảnh báo${open ? " (" + open + ")" : ""}` }, { value: "inc", label: "Sự cố" }]} value={tab} onChange={setTab} /></div></Card>
      {tab === "live" && <div className="grid lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2"><MapView markers={markers} height={460} />{!markers.length && !live.loading && <p className="text-sm text-ink3 mt-2">Chưa có xe nào gửi vị trí.</p>}</div>
        <Card><CardHeader title={`Xe đang chạy (${live.data?.length ?? 0})`} /><ErrorBox error={live.error} onRetry={live.reload} />
          {live.data?.length === 0 ? <Empty icon={Radar} title="Không có chuyến đang chạy" /> : <ul className="divide-y divide-line">{(live.data || []).map((x) => (
            <li key={x.trip_id} className="p-4"><div className="flex items-center justify-between gap-2"><Link href={`/trips/view/?id=${x.trip_id}`} className="font-medium text-brand">{x.plate_no} · {x.trip_code}</Link>
              <Badge tone={!x.has_position || x.stale ? "warn" : "ok"} dot>{!x.has_position ? "Chưa có GPS" : x.stale ? "Mất tín hiệu" : "Trực tuyến"}</Badge></div>
              <p className="text-sm text-ink2 mt-1">{x.driver_name}{x.has_position && ` · ${x.speed_kmh ?? 0} km/h · ${ago(x.recorded_at)}`}</p>
              {x.next_planned_arrival && <p className="text-xs text-ink3 mt-0.5">Điểm kế tiếp dự kiến {dtShort(x.next_planned_arrival)}{x.data_source === "Giả lập" && " · dữ liệu giả lập"}</p>}</li>))}</ul>}
        </Card></div>}
      {tab === "alerts" && <Card><ErrorBox error={al.error} onRetry={al.reload} /><Table loading={al.loading} rows={(al.data || []).map((r) => ({ ...r, id: r.alert_id }))} empty="Không có cảnh báo"
        cols={[{ key: "created_at", label: "Thời điểm", render: (r) => <span className="tnum text-ink2">{dtShort(r.created_at)}</span> }, { key: "alert_type", label: "Loại", render: (r) => <Badge tone={ATONE[r.alert_type]} dot>{r.alert_type}</Badge> },
          { key: "trip_code", label: "Chuyến", render: (r) => <Link href={`/trips/view/?id=${r.trip_id}`} className="text-brand">{r.trip_code}</Link> }, { key: "plate_no", label: "Xe", render: (r) => <span className="tnum">{r.plate_no}</span> },
          { key: "order_code", label: "Đơn", render: (r) => r.order_code || "—" }, { key: "delay_minutes", label: "Chậm", align: "right", render: (r) => <span className="tnum">{r.alert_type === "Mất GPS" ? r.delay_minutes + " phút không có tín hiệu" : r.delay_minutes + " phút"}</span> },
          { key: "status", label: "Trạng thái", render: (r) => <Badge tone={r.status === "Mới" ? "bad" : r.status === "Đã xem" ? "warn" : "ok"}>{r.status}</Badge> },
          { key: "a", label: "", align: "right", render: (r) => can("trips", "edit") && r.status !== "Đã xử lý" && <div className="flex gap-1 justify-end">{r.status === "Mới" && <Button size="sm" onClick={() => ack(r, "Đã xem")}>Đã xem</Button>}<Button size="sm" variant="primary" onClick={() => ack(r, "Đã xử lý")}>Đã xử lý</Button></div> }]} /></Card>}
      {tab === "inc" && <Card><ErrorBox error={inc.error} onRetry={inc.reload} /><Table loading={inc.loading} rows={(inc.data || []).map((r) => ({ ...r, id: r.incident_id }))} empty="Chưa có sự cố"
        cols={[{ key: "occurred_at", label: "Thời điểm", render: (r) => <span className="tnum text-ink2">{dtShort(r.occurred_at)}</span> }, { key: "incident_type", label: "Loại", render: (r) => <Badge tone="warn" dot>{r.incident_type}</Badge> },
          { key: "trip_code", label: "Chuyến", render: (r) => <Link href={`/trips/view/?id=${r.trip_id}`} className="text-brand">{r.trip_code}</Link> }, { key: "description", label: "Mô tả", render: (r) => <span className="line-clamp-1 max-w-[320px]">{r.description}</span> },
          { key: "reported_by", label: "Báo bởi" }, { key: "status", label: "Trạng thái", render: (r) => <Badge tone={r.status === "Đã xử lý" ? "ok" : r.status === "Mới" ? "bad" : "warn"}>{r.status}</Badge> },
          { key: "a", label: "", align: "right", render: (r) => can("trips", "edit") && r.status !== "Đã xử lý" && <Button size="sm" onClick={() => setAct(r)}>Ghi xử lý</Button> }]} /></Card>}
      <Modal open={!!act} onClose={() => setAct(null)} title="Ghi hành động xử lý sự cố" footer={<><Button variant="ghost" onClick={() => setAct(null)}>Đóng</Button><Button variant="primary" disabled={txt.trim().length < 3} onClick={addAction}>Lưu</Button></>}>
        <div className="space-y-4"><Field label="Hành động" required><Textarea value={txt} onChange={(e) => setTxt(e.target.value)} /></Field><Field label="Kết quả"><Select value={out} onChange={(e) => setOut(e.target.value)}><option value="">—</option><option>Đang theo dõi</option><option>Đã khắc phục</option><option>Cần hỗ trợ thêm</option></Select></Field></div>
      </Modal>
    </>
  );
}
