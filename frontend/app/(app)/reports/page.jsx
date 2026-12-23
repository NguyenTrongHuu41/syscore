"use client";
import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Play, FileSpreadsheet, FileText, Plus } from "lucide-react";
import { api, download } from "@/lib/api";
import { useApi, PageHeader, Card, CardHeader, Table, StatusBadge, Badge, ErrorBox, Tabs, Button, Field, Input, Select, Modal, Stat, useToast } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { money, dShort, num, businessDate as iso } from "@/lib/format";

const ago = (n) => iso(Date.now() - n * 864e5);
const fv = (c, v) => v == null ? "—" : c.unit === "VND" || c.unit === "VND/km" ? money(v) : c.unit === "%" ? num(v, 1) + "%" : num(v, Number.isInteger(+v) ? 0 : 1);
const GROUPS = [["none", "Không nhóm"], ["day", "Theo ngày"], ["week", "Theo tuần"], ["month", "Theo tháng"], ["vehicle", "Theo xe"], ["driver", "Theo tài xế"], ["direction", "Theo chiều"], ["vehicle_type", "Theo loại xe"]];
const qs = (o) => Object.entries(o).filter(([, v]) => v !== "" && v != null).map(([k, v]) => k + "=" + encodeURIComponent(v)).join("&");

function CustomerFilter({ f, setF }) {
  const q = useApi('/lookups');
  return <Field label="Khách hàng"><Select value={f.customer_id || ''} onChange={(e) => setF({ ...f, customer_id: e.target.value })}>
    <option value="">Tất cả khách hàng</option>{q.data?.customers?.map((c) => <option key={c.customer_id} value={c.customer_id}>{c.name}</option>)}
  </Select></Field>;
}

function AccountingNotes({ report }) {
  return <div className="px-5 py-3 text-sm text-ink2 space-y-1">{report.notes?.map((note) => <p key={note}>{note}</p>)}</div>;
}

function Analysis({ can }) {
  const toast = useToast(); const ind = useApi("/reports/indicators"); const tpls = useApi("/report-templates");
  const [f, setF] = useState({ tpl: "", from: ago(29), to: iso(new Date()), on: iso(new Date()), group: "day", direction: "", sel: ["TRIPS_DONE", "REVENUE", "COST", "PROFIT"] });
  const [rep, setRep] = useState(null); const [busy, setBusy] = useState(false); const [drill, setDrill] = useState(null);
  const t = (tpls.data || []).find((x) => String(x.template_id) === f.tpl);
  const params = (extra = {}) => qs({ ...(f.tpl ? { template_id: f.tpl, on: f.on, ...(t?.period_type === "Tùy chọn" ? { date_from: f.from, date_to: f.to } : {}) } : { indicators: f.sel.join(","), date_from: f.from, date_to: f.to }), group: f.group, direction: f.direction, ...extra });
  const run = async () => { setBusy(true); try { const query = params({ customer_id: f.customer_id }); setRep({ ...await api("/reports/run?" + query), query }); } catch (e) { toast(e.message, "bad"); } finally { setBusy(false); } };
  const exp = async (fmt) => { try { await download("/reports/export?" + rep.query + "&format=" + fmt, "bao-cao." + fmt); } catch (e) { toast(e.message, "bad"); } };
  const open = async (code, key) => { try { setDrill({ code, key, rows: await api("/reports/drill?" + qs({ ...rep.filters, indicator: code, group: rep.group, key: rep.group === "none" ? "" : key })) }); } catch (e) { toast(e.message, "bad"); } };
  const router = useRouter();
  return (
    <div className="space-y-5">
      <Card><div className="p-5 grid md:grid-cols-4 gap-4">
        <Field label="Mẫu báo cáo"><Select value={f.tpl} onChange={(e) => setF({ ...f, tpl: e.target.value })}><option value="">Tự chọn chỉ tiêu</option>{(tpls.data || []).filter((x) => x.is_active).map((x) => <option key={x.template_id} value={x.template_id}>{x.name} ({x.period_type})</option>)}</Select></Field>
        {f.tpl && t?.period_type !== "Tùy chọn" ? <Field label={`Kỳ (${t?.period_type}) chứa ngày`}><Input type="date" value={f.on} onChange={(e) => setF({ ...f, on: e.target.value })} /></Field> : <><Field label="Từ ngày"><Input type="date" value={f.from} onChange={(e) => setF({ ...f, from: e.target.value })} /></Field><Field label="Đến ngày"><Input type="date" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} /></Field></>}
        <Field label="Nhóm theo"><Select value={f.group} onChange={(e) => setF({ ...f, group: e.target.value })}>{GROUPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        <Field label="Chiều"><Select value={f.direction} onChange={(e) => setF({ ...f, direction: e.target.value })}><option value="">Tất cả</option><option value="đi">Chiều đi</option><option value="về">Chiều về</option></Select></Field>
        <CustomerFilter f={f} setF={setF} />
        {!f.tpl && <div className="md:col-span-4"><p className="text-sm font-medium mb-2">Chỉ tiêu</p><div className="flex flex-wrap gap-2">{(ind.data || []).map((i) => { const on = f.sel.includes(i.indicator_code); return <button key={i.indicator_code} title={i.description} onClick={() => setF({ ...f, sel: on ? f.sel.filter((x) => x !== i.indicator_code) : [...f.sel, i.indicator_code] })} className={"h-8 px-3 rounded-full text-[13px] border cursor-pointer transition " + (on ? "bg-brand text-white border-brand" : "border-line text-ink2 hover:bg-surface2")}>{i.name}</button>; })}</div></div>}
        <div className="md:col-span-4 flex flex-wrap gap-2"><Button variant="primary" icon={Play} loading={busy} onClick={run} disabled={!f.tpl && !f.sel.length}>Xem báo cáo</Button>
          {can("reports", "export") && rep && <><Button icon={FileSpreadsheet} onClick={() => exp("xlsx")}>Xuất Excel</Button><Button icon={FileText} onClick={() => exp("pdf")}>Xuất PDF</Button></>}</div>
      </div></Card>
      {rep && <Card><CardHeader title={rep.template?.name || "Kết quả"} sub={`${rep.filters.date_from} → ${rep.filters.date_to} · nhấp vào số để xem các chuyến cấu thành`} />
        <AccountingNotes report={rep} />
        <Table dense rows={[...rep.rows.map((r) => ({ ...r, id: r.key })), ...(rep.group !== "none" ? [{ id: "_t", key: "Tổng cộng", ...rep.totals, total: true }] : [])]} empty="Không có dữ liệu trong kỳ"
          cols={[{ key: "key", label: rep.group_label || "Chỉ tiêu", render: (r) => <b>{r.key}</b> }, ...rep.columns.map((c) => ({ key: c.code, label: c.unit ? `${c.name} (${c.unit})` : c.name, align: "right", render: (r) => <button className="tnum hover:underline cursor-pointer" onClick={() => open(c.code, r.total ? "" : r.key)}>{fv(c, r[c.code])}</button> }))]} /></Card>}
      <Modal open={!!drill} onClose={() => setDrill(null)} width="max-w-4xl" title={`Chuyến cấu thành — ${drill?.code} · ${drill?.key || "tất cả"}`}>
        {drill?.rows.length === 500 && <p>Chỉ hiển thị tối đa 500 chuyến gần nhất. Hãy thu hẹp khoảng ngày để xem chi tiết.</p>}
        <Table dense rows={(drill?.rows || []).map((r) => ({ ...r, id: r.trip_id }))} onRow={can('trips') ? (r) => router.push("/trips/view/?id=" + r.trip_id) : undefined} empty="Không có chuyến"
          cols={[{ key: "trip_code", label: "Chuyến", render: (r) => <b>{r.trip_code}</b> },
            ...(can('orders') ? [{ key: 'orders', label: 'Đơn liên quan', render: (r) => r.orders?.length ? r.orders.map((order) => (
              <a key={order.order_id} className="block text-brand underline" href={`/orders/view/?id=${order.order_id}`} onClick={(e) => e.stopPropagation()}>{order.order_code}</a>
            )) : '—' }] : []),
            { key: "ts", label: "Ngày", render: (r) => dShort(r.ts) }, { key: "status", label: "Trạng thái", render: (r) => <StatusBadge status={r.status} /> }, { key: "plate_no", label: "Xe" }, { key: "driver_name", label: "Tài xế" }, { key: "km", label: "Km", align: "right" }, { key: "distance_source", label: "Nguồn km" }, { key: "tonne_km", label: "Tấn-km", render: (r) => r.tonne_km == null ? "—" : num(r.tonne_km, 3) },
            ...[["revenue", "Doanh thu"], ["direct_cost", "Trực tiếp"], ["shared_cost", "Chung phân bổ"], ["unallocated_cost", "Chưa phân bổ (chuyến)"], ["cost", "Chi phí"], ["profit", "Lợi nhuận"]].map(([key, label]) => ({ key, label, align: "right", render: (r) => r[key] == null ? "—" : money(r[key]) }))]} />
      </Modal>
    </div>
  );
}

function Compare() {
  const toast = useToast(); const [f, setF] = useState({ a_from: ago(59), a_to: ago(30), b_from: ago(29), b_to: iso(new Date()) }); const [d, setD] = useState(null);
  const codes = "TRIPS_DONE,REVENUE,COST,PROFIT,MARGIN,LOAD_UTIL,ON_TIME,BACKHAUL_PROFIT,EMPTY_KM_SAVED";
  const go = async () => { try { setD(await api("/reports/compare?" + qs({ indicators: codes, ...f }))); } catch (e) { toast(e.message, "bad"); } };
  return <div className="space-y-5"><Card><div className="p-5 grid md:grid-cols-5 gap-4">{[["a_from", "Kỳ A từ"], ["a_to", "Kỳ A đến"], ["b_from", "Kỳ B từ"], ["b_to", "Kỳ B đến"]].map(([k, l]) => <Field key={k} label={l}><Input type="date" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>)}<CustomerFilter f={f} setF={setF} /><div className="flex items-end"><Button variant="primary" onClick={go}>So sánh</Button></div></div></Card>
    {d && <div className="grid md:grid-cols-2 gap-4">{['a', 'b'].map((k) => <Card key={k}><CardHeader title={`Kỳ ${k.toUpperCase()}`} /><AccountingNotes report={d[k]} /></Card>)}</div>}
    {d && <Card><Table dense rows={d.rows.map((r) => ({ ...r, id: r.code }))} cols={[{ key: "name", label: "Chỉ tiêu" }, { key: "a", label: "Kỳ A", align: "right", render: (r) => fv(r, r.a) }, { key: "b", label: "Kỳ B", align: "right", render: (r) => fv(r, r.b) }, { key: "delta", label: "Thay đổi", align: "right", render: (r) => r.delta == null ? "—" : <span className={r.delta < 0 ? "text-bad" : "text-ok"}>{r.delta > 0 ? "+" : ""}{fv(r, r.delta)}{r.delta_pct != null ? ` (${r.delta_pct}%)` : ""}</span> }]} /></Card>}</div>;
}

function Backhaul() {
  const [r, setR] = useState({ from: ago(89), to: iso(new Date()) }); const q = useApi(`/reports/backhaul?date_from=${r.from}&date_to=${r.to}`); const tt = q.data?.totals;
  return <div className="space-y-5"><Card><div className="p-5 grid grid-cols-2 md:grid-cols-4 gap-4"><Field label="Từ ngày"><Input type="date" value={r.from} onChange={(e) => setR({ ...r, from: e.target.value })} /></Field><Field label="Đến ngày"><Input type="date" value={r.to} onChange={(e) => setR({ ...r, to: e.target.value })} /></Field></div></Card>
    <ErrorBox error={q.error} onRetry={q.reload} />
    {tt && <div className="grid sm:grid-cols-4 gap-3"><Stat label="Phương án A — về rỗng" value={money(tt.profit_a)} sub={`Chi phí ${money(tt.cost_a)}`} tone="bad" /><Stat label="Phương án B — ghép đơn" value={money(tt.profit_b)} sub={`Doanh thu ${money(tt.revenue)} · chi phí ${money(tt.cost_b)}`} tone={tt.profit_b >= 0 ? "ok" : "bad"} /><Stat label="Lợi nhuận tăng thêm" value={money(tt.incremental_profit)} sub={`${tt.results} phương án · ${tt.orders} đơn`} /><Stat label="Km rỗng tiết kiệm" value={num(tt.empty_km_saved, 0) + " km"} /></div>}
    {q.data && <Card><Table dense loading={q.loading} rows={q.data.rows.map((x) => ({ ...x, id: x.result_id }))} empty="Chưa có phương án chiều về được xác nhận trong kỳ" cols={[{ key: "base_trip", label: "Chuyến đi" }, { key: "backhaul_trip", label: "Chuyến về" }, { key: "orders", label: "Đơn", align: "right" }, { key: "profit_a", label: "LN A (rỗng)", align: "right", render: (x) => money(x.profit_a) }, { key: "profit_b", label: "LN B (ghép)", align: "right", render: (x) => money(x.profit_b) }, { key: "incremental_profit", label: "Tăng thêm", align: "right", render: (x) => <b>{money(x.incremental_profit)}</b> }, { key: "empty_km_saved", label: "Km rỗng giảm", align: "right", render: (x) => num(x.empty_km_saved, 0) }]} /></Card>}</div>;
}

function Prices({ can }) {
  const q = useApi("/finance/cost-params"); const cat = useApi("/finance/categories"); const vt = useApi("/lookups"); const toast = useToast();
  const [m, setM] = useState(false); const [f, setF] = useState({ category_code: "FUEL", vehicle_type_id: "", unit_price: "", unit: "lít", valid_from: iso(new Date()) });
  const save = async () => { try { await api("/finance/cost-params", { method: "POST", body: { ...f, unit_price: +f.unit_price, vehicle_type_id: f.vehicle_type_id ? +f.vehicle_type_id : null } }); setM(false); q.reload(); toast("Đã lưu đơn giá"); } catch (e) { toast(e.message, "bad"); } };
  return <Card><CardHeader title="Đơn giá chi phí" sub="Mỗi đơn giá có thời gian hiệu lực; đơn giá mới tự kết thúc đơn giá cũ" action={can("finance", "add") && <Button size="sm" icon={Plus} onClick={() => setM(true)}>Đơn giá mới</Button>} />
    <ErrorBox error={q.error} onRetry={q.reload} /><Table dense loading={q.loading} rows={(q.data || []).map((x) => ({ ...x, id: x.param_id }))} cols={[{ key: "category_name", label: "Khoản mục" }, { key: "vehicle_type_name", label: "Áp dụng cho", render: (x) => x.vehicle_type_name || "Mọi loại xe" }, { key: "unit_price", label: "Đơn giá", align: "right", render: (x) => `${money(x.unit_price).replace(" ₫", "")} ₫/${x.unit}` }, { key: "valid_from", label: "Từ ngày", render: (x) => dShort(x.valid_from) }, { key: "valid_to", label: "Đến ngày", render: (x) => x.valid_to ? dShort(x.valid_to) : "Không giới hạn" }, { key: "is_current", label: "", render: (x) => x.is_current && <Badge tone="ok" dot>Đang áp dụng</Badge> }]} />
    <Modal open={m} onClose={() => setM(false)} title="Đơn giá mới" footer={<><Button onClick={() => setM(false)}>Hủy</Button><Button variant="primary" onClick={save} disabled={!f.unit_price}>Lưu</Button></>}>
      <div className="space-y-3"><Field label="Khoản mục"><Select value={f.category_code} onChange={(e) => setF({ ...f, category_code: e.target.value })}>{(cat.data || []).map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}</Select></Field>
        <Field label="Áp dụng cho"><Select value={f.vehicle_type_id} onChange={(e) => setF({ ...f, vehicle_type_id: e.target.value })}><option value="">Mọi loại xe</option>{(vt.data?.vehicle_types || []).map((v) => <option key={v.vehicle_type_id} value={v.vehicle_type_id}>{v.name}</option>)}</Select></Field>
        <div className="grid grid-cols-3 gap-3"><Field label="Đơn giá (₫)"><Input type="number" min="0" value={f.unit_price} onChange={(e) => setF({ ...f, unit_price: e.target.value })} /></Field><Field label="Đơn vị"><Input value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })} /></Field><Field label="Hiệu lực từ"><Input type="date" value={f.valid_from} onChange={(e) => setF({ ...f, valid_from: e.target.value })} /></Field></div></div></Modal></Card>;
}

function Templates() {
  const q = useApi("/report-templates"); const ind = useApi("/reports/indicators"); const toast = useToast(); const [m, setM] = useState(null);
  const blank = { code: "", name: "", description: "", period_type: "Tháng", indicators: [], is_active: true };
  const save = async () => { try { await api(m.template_id ? `/report-templates/${m.template_id}` : "/report-templates", { method: m.template_id ? "PUT" : "POST", body: { code: m.code, name: m.name, description: m.description || null, period_type: m.period_type, indicators: m.indicators, is_active: m.is_active } }); setM(null); q.reload(); toast("Đã lưu mẫu"); } catch (e) { toast(e.message, "bad"); } };
  return <Card><CardHeader title="Mẫu báo cáo" sub="Quy định chỉ tiêu và kiểu kỳ thống nhất cho mọi người dùng" action={<Button size="sm" icon={Plus} onClick={() => setM(blank)}>Mẫu mới</Button>} />
    <Table dense loading={q.loading} onRow={(r) => setM({ ...r })} rows={(q.data || []).map((x) => ({ ...x, id: x.template_id }))} cols={[{ key: "code", label: "Mã" }, { key: "name", label: "Tên mẫu" }, { key: "period_type", label: "Kỳ" }, { key: "indicators", label: "Chỉ tiêu", render: (x) => x.indicators.length }, { key: "is_active", label: "", render: (x) => x.is_active ? <Badge tone="ok" dot>Đang dùng</Badge> : <Badge>Ngừng</Badge> }]} />
    <Modal open={!!m} onClose={() => setM(null)} width="max-w-2xl" title={m?.template_id ? "Sửa mẫu báo cáo" : "Mẫu báo cáo mới"} footer={<><Button onClick={() => setM(null)}>Hủy</Button><Button variant="primary" onClick={save} disabled={!m?.code || !m?.name || !m?.indicators?.length}>Lưu</Button></>}>
      {m && <div className="space-y-3"><div className="grid grid-cols-3 gap-3"><Field label="Mã"><Input value={m.code} onChange={(e) => setM({ ...m, code: e.target.value })} /></Field><Field label="Tên mẫu" className="col-span-2"><Input value={m.name} onChange={(e) => setM({ ...m, name: e.target.value })} /></Field></div>
        <div className="grid grid-cols-2 gap-3"><Field label="Kiểu kỳ"><Select value={m.period_type} onChange={(e) => setM({ ...m, period_type: e.target.value })}>{["Ngày", "Tuần", "Tháng", "Quý", "Năm", "Tùy chọn"].map((p) => <option key={p}>{p}</option>)}</Select></Field><Field label="Trạng thái"><Select value={m.is_active ? "1" : "0"} onChange={(e) => setM({ ...m, is_active: e.target.value === "1" })}><option value="1">Đang dùng</option><option value="0">Ngừng</option></Select></Field></div>
        <Field label="Mô tả"><Input value={m.description || ""} onChange={(e) => setM({ ...m, description: e.target.value })} /></Field>
        <div><p className="text-sm font-medium mb-2">Chỉ tiêu (theo thứ tự chọn)</p><div className="flex flex-wrap gap-2">{(ind.data || []).map((i) => { const on = m.indicators.includes(i.indicator_code); return <button key={i.indicator_code} onClick={() => setM({ ...m, indicators: on ? m.indicators.filter((x) => x !== i.indicator_code) : [...m.indicators, i.indicator_code] })} className={"h-8 px-3 rounded-full text-[13px] border cursor-pointer " + (on ? "bg-brand text-white border-brand" : "border-line text-ink2 hover:bg-surface2")}>{on ? m.indicators.indexOf(i.indicator_code) + 1 + ". " : ""}{i.name}</button>; })}</div></div></div>}
    </Modal></Card>;
}

const D = ({ a, b }) => { if (a == null || b == null) return <span className="text-ink3">—</span>; const d = b - a; return <span className={d < 0 ? "text-bad" : "text-ok"}>{d > 0 ? "+" : ""}{money(d)}</span>; };
function Trips() {
  const { data, loading, error, reload } = useApi("/reports/trips"); const router = useRouter();
  return <Card><ErrorBox error={error} onRetry={reload} /><Table loading={loading} rows={(data || []).map((r) => ({ ...r, id: r.trip_id }))} onRow={(r) => router.push("/trips/view/?id=" + r.trip_id)} cols={[
    { key: "trip_code", label: "Chuyến", render: (r) => <div className="flex items-center gap-2"><b className="tnum">{r.trip_code}</b>{r.direction === "về" && <Badge tone="brand">Về</Badge>}</div> },
    { key: "planned_start", label: "Ngày", render: (r) => <span className="tnum text-ink2">{dShort(r.planned_start)}</span> }, { key: "status", label: "Trạng thái", render: (r) => <StatusBadge status={r.status} /> },
    { key: "plan_revenue", label: "Doanh thu KH", align: "right", render: (r) => money(r.plan_revenue) }, { key: "plan_cost", label: "Chi phí KH", align: "right", render: (r) => money(r.plan_cost) }, { key: "plan_profit", label: "Lợi nhuận KH", align: "right", render: (r) => <b>{money(r.plan_profit)}</b> },
    { key: "actual_profit", label: "Lợi nhuận TT", align: "right", render: (r) => r.actual_profit == null ? <span className="text-ink3">—</span> : <b className={+r.actual_profit < 0 ? "text-bad" : ""}>{money(r.actual_profit)}</b> },
    { key: "diff", label: "Chênh lệch", align: "right", render: (r) => <D a={r.plan_profit == null ? null : +r.plan_profit} b={r.actual_profit == null ? null : +r.actual_profit} /> }]} /></Card>;
}

export default function Reports() {
  const { can } = useAuth(); const [tab, setTab] = useState("rep");
  const tabs = [{ value: "rep", label: "Báo cáo" }, { value: "cmp", label: "So sánh kỳ" }, { value: "bh", label: "Chiều về" }, { value: "trips", label: "Kinh tế chuyến" }, ...(can("finance") ? [{ value: "price", label: "Đơn giá" }] : []), ...(can("admin") ? [{ value: "tpl", label: "Mẫu báo cáo" }] : [])];
  return (<><PageHeader title="Báo cáo" sub="Chỉ tiêu thống nhất, lọc theo nhiều tiêu chí, so sánh kỳ, xem dữ liệu nguồn và xuất Excel/PDF" />
    <div className="mb-5"><Tabs tabs={tabs} value={tab} onChange={setTab} /></div>
    {tab === "rep" && <Analysis can={can} />}{tab === "cmp" && <Compare />}{tab === "bh" && <Backhaul />}{tab === "trips" && <Trips />}{tab === "price" && <Prices can={can} />}{tab === "tpl" && <Templates />}</>);
}
