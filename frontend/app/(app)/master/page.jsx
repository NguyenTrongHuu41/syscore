"use client";
import { useState } from "react";
import { Plus, Upload, Search } from "lucide-react";
import { useEffect } from "react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, Tabs, Table, Badge, Button, Modal, Field, Input, Select, ErrorBox, useToast, Pager } from "@/components/ui";
import { ImportModal } from "@/components/ImportModal";
import { useAuth } from "@/lib/auth";
import { num, dShort } from "@/lib/format";
import { ScheduleModal, MaintModal } from "@/components/FleetOps";

const VST = ["Sẵn sàng", "Bảo dưỡng", "Hư hỏng", "Ngừng hoạt động"], DST = ["Sẵn sàng", "Nghỉ phép", "Tạm ngừng", "Không đủ điều kiện lái"];
const TONE = { "Sẵn sàng": "ok", "Đang chạy": "brand", "Bảo dưỡng": "warn", "Hư hỏng": "bad", "Ngừng hoạt động": "neutral", "Nghỉ phép": "warn", "Tạm ngừng": "neutral", "Không đủ điều kiện lái": "bad" };

function FormModal({ open, onClose, title, fields, init, onSave, width }) {
  const [f, setF] = useState(init); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(""); try { await onSave(f); setF(init); onClose(); } catch (x) { setErr(x.message); } finally { setBusy(false); } };
  return (
    <Modal open={open} onClose={onClose} title={title} width={width || "max-w-xl"}>
      <form onSubmit={save} className="space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">{fields(f, (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value })))}</div>
        {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
        <div className="flex justify-end gap-2 pt-1"><Button type="button" variant="ghost" onClick={onClose}>Đóng</Button><Button type="submit" variant="primary" loading={busy}>Lưu</Button></div>
      </form>
    </Modal>
  );
}

export default function Master() {
  const { can } = useAuth(); const toast = useToast();
  const tabs = [can("orders", "add") && { value: "cus", label: "Khách hàng" }, can("orders", "add") && { value: "loc", label: "Địa điểm" }, can("fleet") && { value: "veh", label: "Xe" }, can("fleet") && { value: "drv", label: "Tài xế" }].filter(Boolean);
  const [tab, setTab] = useState(tabs[0]?.value); const [modal, setModal] = useState(false); const [schedD, setSchedD] = useState(null); const [maintV, setMaintV] = useState(null);
  const lk = useApi("/lookups");
  const [page, setPage] = useState(1); const [size, setSize] = useState(25); const [sort, setSort] = useState({ by: "", dir: "asc" }); const [q, setQ] = useState(""); const [dq, setDq] = useState(""); const [imp, setImp] = useState(false);
  useEffect(() => { setPage(1); setSort({ by: "", dir: "asc" }); setQ(""); setDq(""); }, [tab]);
  useEffect(() => { const t = setTimeout(() => { setDq(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const pq = new URLSearchParams({ page, page_size: size, ...(sort.by && { sort_by: sort.by, sort_dir: sort.dir }), ...(dq && { q: dq }) });
  const onSort = (k) => { setSort((s) => ({ by: k, dir: s.by === k && s.dir === "asc" ? "desc" : "asc" })); setPage(1); };
  const cus = useApi(tab === "cus" ? "/master/customers?" + pq : null), loc = useApi(tab === "loc" ? "/master/locations?" + pq : null), veh = useApi(tab === "veh" ? "/vehicles" : null), drv = useApi(tab === "drv" ? "/drivers" : null);
  const cur = { cus, loc, veh, drv }[tab] || {};
  const done = (m) => { toast(m); cur.reload(); lk.reload(); };
  const act = (fn, m) => async () => { try { await fn(); done(m); } catch (e) { toast(e.message, "bad"); } };
  const num_ = (o, ks) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, ks.includes(k) ? +v : v]));
  const add = { cus: can("orders", "add"), loc: can("orders", "add"), veh: can("fleet", "add"), drv: can("fleet", "add") }[tab];
  const L = lk.data;

  const cols = {
    cus: [{ key: "name", sortKey: "name", label: "Khách hàng", render: (r) => <div><p className="font-medium">{r.name}</p><p className="text-xs text-ink3">{r.address}</p></div> }, { key: "customer_type", sortKey: "customer_type", label: "Loại" }, { key: "phone", label: "Điện thoại", render: (r) => <span className="tnum">{r.phone}</span> }, { key: "tax_code", label: "Mã số thuế", render: (r) => <span className="tnum">{r.tax_code || "—"}</span> },
      { key: "is_active", label: "Trạng thái", render: (r) => <Badge tone={r.is_active ? "ok" : "neutral"} dot>{r.is_active ? "Đang dùng" : "Ngừng"}</Badge> },
      { key: "a", label: "", align: "right", render: (r) => can("orders", "edit") && <Button size="sm" onClick={act(() => api(`/customers/${r.customer_id}/active`, { method: "PUT", body: { is_active: !r.is_active } }), "Đã cập nhật")}>{r.is_active ? "Ngừng" : "Bật lại"}</Button> }],
    loc: [{ key: "address", sortKey: "address", label: "Địa chỉ", render: (r) => <div><p className="font-medium">{r.address}</p><p className="text-xs text-ink3">{r.customer_name || "—"}</p></div> }, { key: "province", sortKey: "province", label: "Tỉnh/TP" }, { key: "location_type", sortKey: "location_type", label: "Loại" }, { key: "latitude", label: "Tọa độ", render: (r) => <span className="tnum text-ink2">{num(r.latitude, 4)}, {num(r.longitude, 4)}</span> },
      { key: "is_active", label: "Trạng thái", render: (r) => <Badge tone={r.is_active ? "ok" : "neutral"} dot>{r.is_active ? "Đang dùng" : "Ngừng"}</Badge> },
      { key: "a", label: "", align: "right", render: (r) => can("orders", "edit") && <Button size="sm" onClick={act(() => api(`/locations/${r.location_id}/active`, { method: "PUT", body: { is_active: !r.is_active } }), "Đã cập nhật")}>{r.is_active ? "Ngừng" : "Bật lại"}</Button> }],
    veh: [{ key: "vehicle_code", label: "Xe", render: (r) => <div><p className="font-medium tnum">{r.vehicle_code}</p><p className="text-xs text-ink3 tnum">{r.plate_no}</p></div> }, { key: "vehicle_type", label: "Loại xe" }, { key: "max_payload_kg", label: "Tải trọng", align: "right", render: (r) => num(r.max_payload_kg) + " kg" }, { key: "cargo_volume_m3", label: "Thể tích", align: "right", render: (r) => num(r.cargo_volume_m3, 1) + " m³" }, { key: "capabilities", label: "Thiết bị", render: (r) => r.capabilities || "—" },
      { key: "status", label: "Trạng thái", render: (r) => r.status === "Đang chạy" || !can("fleet", "edit") ? <Badge tone={TONE[r.status]} dot>{r.status}</Badge> : <Select className="h-8 w-40" value={r.status} onChange={(e) => act(() => api(`/vehicles/${r.vehicle_id}/status`, { method: "PUT", body: { status: e.target.value, version: r.version } }), "Đã đổi trạng thái xe")()}>{VST.map((s) => <option key={s}>{s}</option>)}</Select> },
      { key: "a", label: "", align: "right", render: (r) => can("fleet", "edit") && <Button size="sm" onClick={() => setMaintV(r)}>Bảo dưỡng</Button> }],
    drv: [{ key: "driver_code", label: "Tài xế", render: (r) => <div><p className="font-medium">{r.full_name}</p><p className="text-xs text-ink3 tnum">{r.driver_code} · {r.phone}</p></div> }, { key: "license_class", label: "Hạng bằng", render: (r) => <Badge>{r.license_class}</Badge> }, { key: "license_expiry", label: "Hạn bằng", render: (r) => <span className="tnum">{dShort(r.license_expiry)}</span> },
      { key: "status", label: "Trạng thái", render: (r) => r.status === "Đang chạy" || !can("fleet", "edit") ? <Badge tone={TONE[r.status]} dot>{r.status}</Badge> : <Select className="h-8 w-52" value={r.status} onChange={(e) => act(() => api(`/drivers/${r.driver_id}/status`, { method: "PUT", body: { status: e.target.value, version: r.version } }), "Đã đổi trạng thái tài xế")()}>{DST.map((s) => <option key={s}>{s}</option>)}</Select> },
      { key: "a", label: "", align: "right", render: (r) => can("fleet", "edit") && <Button size="sm" onClick={() => setSchedD(r)}>Lịch nghỉ</Button> }],
  }[tab];
  const paged = tab === "cus" || tab === "loc"; const rows = ((paged ? cur.data?.items : cur.data) || []).map((r, i) => ({ ...r, id: r.customer_id ?? r.location_id ?? r.vehicle_id ?? r.driver_id ?? i }));
  const S = (k, label, props = {}) => (f, s) => (<Field label={label} required={!props.opt} className={props.span && "sm:col-span-2"}>{props.sel ? <Select required={!props.opt} value={f[k]} onChange={s(k)}><option value="">Chọn…</option>{props.sel}</Select> : <Input required={!props.opt} type={props.type || "text"} step={props.type === "number" ? "any" : undefined} value={f[k]} onChange={s(k)} />}</Field>);
  const forms = L && {
    cus: { title: "Thêm khách hàng", init: { name: "", customer_type: "Doanh nghiệp", phone: "", address: "", email: "", tax_code: "" }, save: (f) => api("/customers", { method: "POST", body: { ...f, email: f.email || null, tax_code: f.tax_code || null } }),
      fields: (f, s) => [S("name", "Tên khách hàng", { span: 1 }), S("customer_type", "Loại", { sel: [<option key="1">Doanh nghiệp</option>, <option key="2">Cá nhân</option>] }), S("phone", "Điện thoại"), S("email", "Email", { opt: 1 }), S("address", "Địa chỉ", { span: 1 }), S("tax_code", "Mã số thuế", { opt: 1 })].map((x, i) => <div key={i} className={i === 0 || i === 4 ? "sm:col-span-2" : ""}>{x(f, s)}</div>) },
    loc: { title: "Thêm địa điểm", init: { address: "", province: "", location_type: "Kho", latitude: "", longitude: "", customer_id: "" }, save: async (f) => { const r = await api("/locations", { method: "POST", body: { ...f, province: f.province || null, latitude: f.latitude === "" ? null : +f.latitude, longitude: f.longitude === "" ? null : +f.longitude, customer_id: f.customer_id ? +f.customer_id : null } }); if (r.warnings?.length) toast(r.warnings[0], "warn"); return r; },
      fields: (f, s) => [S("address", "Địa chỉ"), S("province", "Tỉnh/Thành phố (để trống: tự nhận từ địa chỉ)", { opt: 1 }), S("location_type", "Loại", { sel: ["Kho", "Khách hàng", "Bãi nghỉ", "Khác"].map((x) => <option key={x}>{x}</option>) }), S("customer_id", "Khách hàng (nếu có)", { opt: 1, sel: L.customers.map((c) => <option key={c.customer_id} value={c.customer_id}>{c.name}</option>) }), S("latitude", "Vĩ độ (để trống: tự xác định)", { type: "number", opt: 1 }), S("longitude", "Kinh độ (để trống: tự xác định)", { type: "number", opt: 1 })].map((x, i) => <div key={i}>{x(f, s)}</div>) },
    veh: { title: "Thêm xe", init: { vehicle_code: "", plate_no: "", vehicle_type_id: "", max_payload_kg: "", cargo_volume_m3: "", box_length_m: "", box_width_m: "", box_height_m: "", fuel_norm_l_per_100km: "", cost_per_km: "", capabilities: [] }, save: (f) => api("/vehicles", { method: "POST", body: { ...num_(f, ["vehicle_type_id", "max_payload_kg", "cargo_volume_m3", "box_length_m", "box_width_m", "box_height_m", "fuel_norm_l_per_100km", "cost_per_km"]) } }),
      fields: (f, s) => [S("vehicle_code", "Mã xe"), S("plate_no", "Biển số"), S("vehicle_type_id", "Loại xe", { sel: L.vehicle_types.map((t) => <option key={t.vehicle_type_id} value={t.vehicle_type_id}>{t.name}</option>) }), S("max_payload_kg", "Tải trọng (kg)", { type: "number" }), S("cargo_volume_m3", "Thể tích (m³)", { type: "number" }), S("fuel_norm_l_per_100km", "Định mức nhiên liệu (L/100km)", { type: "number" }), S("box_length_m", "Dài thùng (m)", { type: "number" }), S("box_width_m", "Rộng thùng (m)", { type: "number" }), S("box_height_m", "Cao thùng (m)", { type: "number" }), S("cost_per_km", "Hao mòn bảo dưỡng (₫/km)", { type: "number" })].map((x, i) => <div key={i}>{x(f, s)}</div>) },
    drv: { title: "Thêm tài xế", init: { driver_code: "", full_name: "", phone: "", license_no: "", license_class: "", license_expiry: "", id_card_no: "" }, save: (f) => api("/drivers", { method: "POST", body: { ...f, id_card_no: f.id_card_no || null } }),
      fields: (f, s) => [S("driver_code", "Mã tài xế"), S("full_name", "Họ tên"), S("phone", "Điện thoại"), S("id_card_no", "CCCD", { opt: 1 }), S("license_no", "Số bằng lái"), S("license_class", "Hạng bằng", { sel: L.license_classes.map((c) => <option key={c.license_class} value={c.license_class}>{c.description}</option>) }), S("license_expiry", "Hạn bằng", { type: "date" })].map((x, i) => <div key={i}>{x(f, s)}</div>) },
  }[tab];
  if (!tabs.length) return <p className="text-ink3">Vai trò của bạn không có quyền quản lý danh mục.</p>;
  return (
    <>
      <PageHeader title="Danh mục" sub="Khách hàng, địa điểm, xe và tài xế" actions={<>{paged && can("orders", "add") && <Button icon={Upload} onClick={() => setImp(true)}>Nhập Excel</Button>}{add && forms && <Button variant="primary" icon={Plus} onClick={() => setModal(true)}>Thêm mới</Button>}</>} />
      <Card>
        <div className="p-4 border-b border-line flex flex-wrap items-center justify-between gap-3"><Tabs tabs={tabs} value={tab} onChange={setTab} />{paged && <div className="relative w-full sm:w-64"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink3" /><Input className="pl-9" placeholder="Tìm kiếm…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm kiếm danh mục" /></div>}</div>
        <ErrorBox error={cur.error} onRetry={cur.reload} />
        <Table loading={cur.loading} rows={rows} cols={cols} sort={paged ? sort : undefined} onSort={paged ? onSort : undefined} />
        {paged && cur.data && <Pager page={cur.data.page} pages={cur.data.pages} total={cur.data.total} pageSize={size} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />}
      </Card>
      {paged && <ImportModal entity={tab === "cus" ? "customers" : "locations"} open={imp} onClose={() => setImp(false)} onDone={() => done("Đã nhập dữ liệu")} />}
      <ScheduleModal driver={schedD} onClose={() => setSchedD(null)} /><MaintModal vehicle={maintV} onClose={() => setMaintV(null)} />
      {forms && <FormModal key={tab + modal} open={modal} onClose={() => setModal(false)} title={forms.title} init={forms.init} fields={forms.fields} onSave={async (f) => { await forms.save(f); done("Đã thêm"); }} />}
    </>
  );
}
