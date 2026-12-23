"use client";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { use, useState, useEffect } from "react";
import Link from "next/link";
import { ChevronLeft, Sparkles, Check, X, ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Field, Input, Select, Button, Badge, Skeleton, ErrorBox, Empty, ReasonModal, useToast, Meter, cx } from "@/components/ui";
import MapView from "@/components/MapView";
import { useAuth } from "@/lib/auth";
import { money, num, dtShort } from "@/lib/format";
import { useRouter } from "next/navigation";

const CHK = [["ok_location", "Vị trí"], ["ok_direction", "Hướng"], ["ok_weight", "Tải trọng"], ["ok_volume", "Thể tích"], ["ok_cargo", "Loại hàng"], ["ok_time", "Thời gian"]];
function Inner() {
  const id = useSearchParams().get("id"); const router = useRouter(); const toast = useToast(); const { can } = useAuth();
  const { data: trip, loading: lt } = useApi("/trips/" + id);
  const { data: runs, reload: reloadRuns } = useApi("/trips/" + id + "/runs");
  const [run, setRun] = useState(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const [radius, setRadius] = useState(150); const [maxO, setMaxO] = useState(2); const [pick, setPick] = useState(0); const [rej, setRej] = useState(null);
  useEffect(() => { if (runs?.length && !run) api("/planning/runs/" + runs[0].run_id).then(setRun).catch(() => {}); }, [runs]); // eslint-disable-line
  const go = async () => { setBusy(true); setErr(""); try { const r = await api(`/trips/${id}/backhaul`, { method: "POST", body: { radius_km: +radius, max_orders: +maxO } }); setRun(r); setPick(0); reloadRuns(); } catch (e) { setErr(e.message); } finally { setBusy(false); } };
  if (lt) return <Skeleton className="h-96" />;
  const res = run?.results || []; const cur = res[pick];
  const markers = cur ? [...cur.route.map((r, i) => ({ lat: +r.from_lat, lng: +r.from_lng, kind: i === 0 ? "here" : r.stop_type === "Giao hàng" ? "delivery" : "pickup", label: r.from_address, n: i === 0 ? "" : i })), (() => { const l = cur.route[cur.route.length - 1]; return { lat: +l.to_lat, lng: +l.to_lng, kind: "end", label: l.to_address, n: "" }; })()] : [];
  const lines = cur ? [{ coords: [...cur.route.map((r) => [+r.from_lng, +r.from_lat]), [+cur.route[cur.route.length - 1].to_lng, +cur.route[cur.route.length - 1].to_lat]], color: "#A8530B" }] : [];
  const confirm = async (r) => { try { const x = await api(`/results/${r.result_id}/confirm`, { method: "POST" }); toast(`Đã chốt, tạo chuyến ${x.trip_code}`); router.push("/trips/view/?id=" + x.trip_id); } catch (e) { toast(e.message, "bad"); } };
  return (
    <>
      <PageHeader back={<Link href={"/trips/view/?id=" + id} className="inline-flex items-center gap-1 text-sm text-ink3 hover:text-ink mb-2"><ChevronLeft size={16} />Chuyến {trip.trip_code}</Link>} title="Tối ưu chiều về" sub={`Xe ${trip.vehicle_code} sẽ rỗng sau khi giao tại ${trip.end_province}. Tìm đơn để lấp chuyến về ${trip.start_province}.`} />
      <div className="grid xl:grid-cols-4 gap-4">
        <div className="space-y-4 self-start">
          <Card><CardHeader title="Tham số" sub="Kết quả lập kế hoạch, không phải điều phối GPS thời gian thực. Dữ liệu giả lập chỉ minh họa kịch bản đã thử." />
            <div className="px-5 pb-5 space-y-4">
              <Field label="Bán kính tìm kiếm (km)" hint="Khoảng cách tối đa từ tuyến về kho"><Input type="number" min="10" max="600" value={radius} onChange={(e) => setRadius(e.target.value)} /></Field>
              <Field label="Số đơn ghép tối đa"><Select value={maxO} onChange={(e) => setMaxO(e.target.value)}>{[1, 2, 3, 4, 5, 6].map((n) => <option key={n}>{n}</option>)}</Select></Field>
              {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
              {can("planning", "add") && <Button variant="primary" icon={Sparkles} loading={busy} onClick={go} className="w-full">Chạy tối ưu</Button>}
            </div></Card>
          {runs?.length > 0 && <Card><CardHeader title="Lần chạy trước" /><ul className="px-3 pb-3">{runs.map((r) => <li key={r.run_id}><button onClick={() => api("/planning/runs/" + r.run_id).then((x) => { setRun(x); setPick(0); })} className={cx("w-full text-left px-3 py-2 rounded-lg text-sm cursor-pointer hover:bg-surface2", run?.run_id === r.run_id && "bg-brands")}><span className="font-medium tnum">#{r.run_id}</span> <span className="text-ink3 text-xs">{dtShort(r.created_at)} · {r.result_count} phương án{r.confirmed > 0 ? " · đã chốt" : ""}</span></button></li>)}</ul></Card>}
        </div>
        <div className="xl:col-span-3 space-y-4">
          {!run ? <Card><Empty icon={Sparkles} title="Chưa có kết quả" sub="Đặt tham số rồi chạy tối ưu. Hệ thống sẽ lọc đơn, ghép tổ hợp và xếp hạng theo lợi nhuận tăng thêm." /></Card> : <>
            <Card><CardHeader title="Phương án đề xuất" sub={`Chạy #${run.run_id} · baseline ${num(run.baseline_distance_km, 0)} km, chi phí ${money(run.baseline_cost)}`} />
              {res.length === 0 ? <Empty title="Không có phương án sinh lời" sub="Không có tổ hợp đơn nào đạt điều kiện và có lợi nhuận dương. Xem lý do loại bên dưới." /> :
                <div className="px-5 pb-5 grid md:grid-cols-3 gap-3">{res.map((r, i) => (
                  <button key={r.result_id} onClick={() => setPick(i)} className={cx("text-left rounded-xl border p-4 transition cursor-pointer", pick === i ? "border-brand ring-2 ring-brands bg-surface" : "border-line hover:border-line2")}>
                    <div className="flex items-center justify-between"><Badge tone={i === 0 ? "brand" : "neutral"}>Hạng {r.rank_no}</Badge>{r.status !== "Đề xuất" && <Badge tone={r.status === "Đã xác nhận" ? "ok" : "neutral"}>{r.status}</Badge>}</div>
                    <p className="mt-3 text-xl font-semibold tnum text-ok">+{money(r.incremental_profit)}</p><p className="text-xs text-ink3">lợi nhuận tăng thêm</p>
                    <p className="mt-3 text-sm text-ink2">{r.orders.map((o) => o.order_code).join(" + ")}</p><p className="text-xs text-ink3 tnum mt-1">{r.empty_km_saved < 0 ? "Tăng" : "Giảm"} {num(Math.abs(r.empty_km_saved))} km rỗng · tải đỉnh {num(r.load_pct)}%</p></button>))}</div>}
            </Card>
            {cur && <div className="grid lg:grid-cols-2 gap-4">
              <Card><div className="p-3"><MapView markers={markers} lines={lines} height={320} /></div></Card>
              <Card><CardHeader title={`Chi tiết hạng ${cur.rank_no}`} />
                <div className="px-5 pb-5 space-y-4">
                  <ul className="space-y-2">{cur.orders.map((o) => <li key={o.order_id} className="text-sm rounded-lg bg-surface2 p-3"><div className="flex justify-between"><b className="tnum">{o.order_code}</b><span className="tnum text-ok">+{money(o.profit)}</span></div><p className="text-ink2 flex items-center gap-1.5 mt-0.5">{o.pickup_province}<ArrowRight size={12} className="text-ink3" />{o.delivery_province}</p><p className="text-xs text-ink3">{o.cargo_name} · {num(o.weight_kg)} kg · doanh thu {money(o.extra_revenue)}</p></li>)}</ul>
                  <div className="text-sm tnum space-y-1">{cur.costs.map((c) => <div key={c.code} className="flex justify-between text-ink2"><span>{c.name}</span><span>{money(c.amount)}</span></div>)}
                    <div className="flex justify-between font-semibold border-t border-line pt-1.5 mt-1.5"><span>Lợi nhuận tăng thêm</span><span className="text-ok">{money(cur.incremental_profit)}</span></div></div>
                  {cur.status === "Đề xuất" && can("planning", "approve") ? <div className="flex gap-2"><Button variant="primary" icon={Check} className="flex-1" onClick={() => confirm(cur)}>Chốt phương án</Button><Button icon={X} onClick={() => setRej(cur)}>Loại</Button></div>
                    : cur.status === "Đề xuất" ? <p className="text-xs text-ink3">Bạn không có quyền phê duyệt. Chuyển phương án cho Quản lý vận hành.</p>
                    : cur.backhaul_trip ? <Link href={"/trips/view/?id=" + cur.backhaul_trip.trip_id}><Button className="w-full">Xem chuyến {cur.backhaul_trip.trip_code}</Button></Link> : null}
                </div></Card></div>}
            <Card><CardHeader title="Đơn đã xét" sub="Lý do loại được ghi theo từng điều kiện" />
              <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-xs text-ink3 uppercase tracking-wide border-y border-line"><th className="px-4 py-2 text-left font-medium">Đơn</th>{CHK.map(([, l]) => <th key={l} className="px-2 py-2 font-medium">{l}</th>)}<th className="px-4 py-2 text-left font-medium">Kết luận</th></tr></thead>
                <tbody>{run.candidates.map((c) => <tr key={c.order_id} className="border-b border-line last:border-0"><td className="px-4 py-2.5"><b className="tnum">{c.order_code}</b><p className="text-xs text-ink3">{c.pickup_province} → {c.delivery_province}</p></td>
                  {CHK.map(([k, l]) => <td key={k} className="px-2 text-center">{c[k] ? <Check size={15} className="inline text-ok" /> : <X size={15} className="inline text-bad" />}</td>)}
                  <td className="px-4 py-2">{c.is_eligible ? (c.selection_note || "Đủ điều kiện; lượt cũ không lưu xếp hạng") : <Badge tone="neutral">Loại: {c.reject_reason}</Badge>}</td></tr>)}</tbody></table></div></Card>
          </>}
        </div>
      </div>
      <ReasonModal open={!!rej} onClose={() => setRej(null)} title="Loại phương án" danger confirmText="Loại phương án" onSubmit={async (reason) => { await api(`/results/${rej.result_id}/reject`, { method: "POST", body: { reason } }); toast("Đã loại phương án"); const x = await api("/planning/runs/" + run.run_id); setRun(x); }} />
    </>
  );
}

export default function Page() { return <Suspense fallback={<div className="skeleton h-96" />}><Inner /></Suspense>; }
