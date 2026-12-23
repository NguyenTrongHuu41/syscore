"use client";
import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { Cpu, Play, Square, CheckCircle2, Truck } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Badge, Button, Field, Input, Select, Stat, Table, ErrorBox, Empty, useToast } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { money, num, dtShort, toLocalInput, fromLocalInput } from "@/lib/format";

const OBJ = ["Lợi nhuận", "Chi phí", "Quãng đường", "Thời gian"];

export default function Planning() {
  const { can } = useAuth(); const toast = useToast();
  const lk = useApi("/lookups"); const hist = useApi("/planning/auto");
  const [f, setF] = useState({ start: "", when: toLocalInput(Date.now() + 2 * 3600e3), limit: 30, objective: "Lợi nhuận", maxo: 8 });
  const [rid, setRid] = useState(null); const [run, setRun] = useState(null); const [sel, setSel] = useState(0); const [busy, setBusy] = useState(false);
  const load = useCallback(async (id) => { try { const r = await api(`/planning/auto/${id}`); setRun(r); return r; } catch (e) { toast(e.message, "bad"); } }, []); // eslint-disable-line
  useEffect(() => { if (!rid) return; let stop = false; const tick = async () => { const r = await load(rid); if (!stop && r?.status === "Đang chạy") setTimeout(tick, 1500); else hist.reload(); }; tick(); return () => { stop = true; }; }, [rid]); // eslint-disable-line
  const locs = lk.data?.locations || [];
  useEffect(() => { if (!f.start && locs.length) setF((x) => ({ ...x, start: locs.find((l) => /kho|depot/i.test(l.location_type || l.address))?.location_id || locs[0].location_id })); }, [locs.length]); // eslint-disable-line
  const start = async () => {
    setBusy(true); setSel(0);
    try { const r = await api("/planning/auto", { method: "POST", body: { start_location_id: +f.start, planned_start: fromLocalInput(f.when), time_limit_sec: +f.limit, objective: f.objective, max_orders: +f.maxo } }); setRid(r.run_id); }
    catch (e) { toast(e.message, "bad"); } finally { setBusy(false); }
  };
  const cancel = async () => { try { await api(`/planning/auto/${rid}`, { method: "DELETE" }); toast("Đang hủy…"); } catch (e) { toast(e.message, "bad"); } };
  const confirm = async (r) => { try { const x = await api(`/results/${r.result_id}/confirm`, { method: "POST" }); toast("Đã tạo chuyến: " + x.trip_code); load(rid); } catch (e) { toast(e.message, "bad"); } };
  const running = run?.status === "Đang chạy"; const res = run?.results || []; const cur = res[sel];
  return (
    <>
      <PageHeader title="Gán tự động" sub="ALNS lập kế hoạch nhiều đơn, nhiều xe theo khung giờ, tải trọng, năng lực xe và giờ lái/nghỉ. Quản lý cần xác nhận. Đây không phải điều phối GPS thời gian thực. Dữ liệu giả lập chỉ minh họa kịch bản đã thử." />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card><CardHeader title="Thiết lập" />
          <div className="p-5 space-y-4">
            <Field label="Điểm xuất phát (kho)"><Select value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })}>{locs.map((l) => <option key={l.location_id} value={l.location_id}>{l.address} — {l.province}</option>)}</Select></Field>
            <Field label="Giờ xuất phát sớm nhất"><Input type="datetime-local" value={f.when} onChange={(e) => setF({ ...f, when: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Mục tiêu"><Select value={f.objective} onChange={(e) => setF({ ...f, objective: e.target.value })}>{OBJ.map((o) => <option key={o}>{o}</option>)}</Select></Field>
              <Field label="Tối đa đơn/xe"><Input type="number" min="1" max="20" value={f.maxo} onChange={(e) => setF({ ...f, maxo: e.target.value })} /></Field>
            </div>
            <Field label="Thời gian tối ưu (giây)" hint="Càng dài càng tốt với đội xe lớn; 30–120 giây là hợp lý."><Input type="number" min="2" max="600" value={f.limit} onChange={(e) => setF({ ...f, limit: e.target.value })} /></Field>
            {can("planning", "add") && (running ? <Button variant="danger" icon={Square} onClick={cancel} className="w-full">Hủy lần chạy</Button> : <Button variant="primary" icon={Play} loading={busy} onClick={start} className="w-full">Chạy tối ưu</Button>)}
          </div>
        </Card>
        <div className="lg:col-span-2 space-y-5">
          {!run && <Card><Empty icon={Cpu} title="Chưa có kết quả" sub="Thiết lập và bấm Chạy tối ưu. Các đơn ở trạng thái Chờ phân công sẽ được xếp vào các xe sẵn sàng." /></Card>}
          {run && <>
            <div className="grid sm:grid-cols-4 gap-3">
              <Stat label="Trạng thái" value={running ? `Đang chạy ${run.progress?.percent ?? 0}%` : run.status} tone={run.status === "Lỗi" ? "bad" : undefined} />
              <Stat label="Đơn / xe khả dụng" value={`${run.n_orders ?? "—"} / ${run.n_vehicles ?? "—"}`} />
              <Stat label="Chưa gán được" value={run.n_unserved ?? "—"} tone={run.n_unserved ? "warn" : undefined} />
              <Stat label="Cải thiện so với nghiệm đầu" value={run.improvement_pct != null ? run.improvement_pct + "%" : "—"} sub={run.iterations ? `${num(run.iterations)} vòng · ${run.elapsed_sec}s` : undefined} />
            </div>
            {run.error && <ErrorBox error={{ message: run.error }} />}
            {res.length > 0 && <Card><CardHeader title="Phương án đề xuất" sub="Xếp theo hiệu quả; chỉ xác nhận một phương án." />
              <div className="px-5 pb-3 flex gap-2 flex-wrap">{res.map((r, i) => <Button key={r.result_id} size="sm" variant={i === sel ? "primary" : "secondary"} onClick={() => setSel(i)}>Phương án {r.rank_no}{r.status === "Đã xác nhận" ? " ✓" : ""}</Button>)}</div>
              {cur && <div className="p-5 pt-2 space-y-4">
                <div className="grid sm:grid-cols-4 gap-3"><Stat label="Doanh thu" value={money(cur.total_revenue)} /><Stat label="Chi phí" value={money(cur.total_cost)} /><Stat label="Lợi nhuận" value={money(cur.incremental_profit)} tone={cur.incremental_profit > 0 ? "ok" : "bad"} /><Stat label="Quãng đường" value={num(cur.total_distance_km, 0) + " km"} sub={`${cur.order_count} đơn · ${cur.vehicles.length} xe`} /></div>
                {cur.vehicles.map((v) => <div key={v.vehicle_id} className="border border-line rounded-lg">
                  <div className="p-3 flex items-center justify-between gap-2 flex-wrap bg-surface2 rounded-t-lg"><div className="flex items-center gap-2 font-medium"><Truck className="size-4" />{v.plate_no} · {v.vehicle_code}<span className="text-ink3 font-normal">— {v.driver_name}</span></div>
                    <div className="text-sm text-ink2">{num(v.total_distance_km, 0)} km · {v.total_duration_min} phút làm · tải {num(v.load_kg)} / {num(v.max_payload_kg)} kg {v.trip_code && <Link className="text-brand ml-2" href={`/trips/view/?id=${v.trip_id}`}>{v.trip_code}</Link>}</div></div>
                  <ol className="p-3 text-sm space-y-1">{v.stops.map((s) => <li key={s.sequence_no} className="flex gap-2"><span className="w-12 text-ink3 shrink-0">{dtShort(s.planned_arrival)}</span><Badge tone={s.stop_type === "Lấy hàng" ? "info" : s.stop_type === "Giao hàng" ? "ok" : "neutral"}>{s.stop_type || "Chạy về"}</Badge><span className="truncate">{s.order_code} · {s.address}</span></li>)}</ol>
                </div>)}
                {can("planning", "approve") && cur.status === "Đề xuất" && <Button variant="primary" icon={CheckCircle2} onClick={() => confirm(cur)}>Xác nhận phương án và tạo {cur.vehicles.length} chuyến</Button>}
                {cur.status !== "Đề xuất" && <Badge tone={cur.status === "Đã xác nhận" ? "ok" : "neutral"} dot>{cur.status}</Badge>}
              </div>}
            </Card>}
            {run.unserved?.length > 0 && <Card><CardHeader title={`Đơn chưa gán được (${run.unserved.length})`} /><Table dense cols={[{ key: "order_code", label: "Đơn" }, { key: "cargo_name", label: "Hàng" }, { key: "weight_kg", label: "Khối lượng (kg)" }, { key: "reject_reason", label: "Lý do", render: (r) => r.reject_reason || "Không đủ xe/khung giờ" }]} rows={run.unserved} /></Card>}
          </>}
          <Card><CardHeader title="Các lần chạy gần đây" /><Table dense loading={hist.loading} onRow={(r) => { setRid(r.run_id); setSel(0); }} empty="Chưa có lần chạy"
            cols={[{ key: "run_id", label: "#" }, { key: "created_at", label: "Lúc", render: (r) => dtShort(r.created_at) }, { key: "objective", label: "Mục tiêu" }, { key: "status", label: "Trạng thái" }, { key: "n_orders", label: "Đơn" }, { key: "n_unserved", label: "Chưa gán" }, { key: "confirmed", label: "Đã xác nhận" }]} rows={hist.data || []} /></Card>
        </div>
      </div>
    </>
  );
}
