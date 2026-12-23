"use client";
import { useState } from "react";
import { Plus, KeyRound, Lock, Unlock, ShieldOff, DatabaseBackup, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, PageHeader, Card, Tabs, Table, Badge, Button, Modal, Field, Input, Select, ErrorBox, useToast } from "@/components/ui";
import { dtFull } from "@/lib/format";

const ST = { active: ["ok", "Hoạt động"], locked: ["warn", "Đang khóa"], disabled: ["neutral", "Vô hiệu hóa"] };
function NewUser({ open, onClose, onDone }) {
  const lk = useApi("/lookups"); const free = useApi("/admin/drivers-free");
  const [f, setF] = useState({ username: "", full_name: "", role_code: "", password: "", driver_id: "" }); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const s = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(""); try { await api("/admin/users", { method: "POST", body: { ...f, driver_id: f.driver_id ? +f.driver_id : null } }); onDone(); onClose(); } catch (x) { setErr(x.message); } finally { setBusy(false); } };
  return (
    <Modal open={open} onClose={onClose} title="Thêm người dùng">
      <form onSubmit={save} className="space-y-4">
        <Field label="Tên đăng nhập" required hint="Chữ thường, số, dấu . _ -"><Input required value={f.username} onChange={s("username")} /></Field>
        <Field label="Họ tên" required><Input required value={f.full_name} onChange={s("full_name")} /></Field>
        <Field label="Vai trò" required><Select required value={f.role_code} onChange={s("role_code")}><option value="">Chọn…</option>{lk.data?.roles.map((r) => <option key={r.role_code} value={r.role_code}>{r.role_name}</option>)}</Select></Field>
        {f.role_code === "TX" && <Field label="Hồ sơ tài xế" hint="Để tài xế thấy được chuyến của mình"><Select value={f.driver_id} onChange={s("driver_id")}><option value="">Chưa gắn</option>{free.data?.map((d) => <option key={d.driver_id} value={d.driver_id}>{d.driver_code} · {d.full_name}</option>)}</Select></Field>}
        <Field label="Mật khẩu tạm" required hint="Tối thiểu 8 ký tự, có chữ và số. Người dùng phải đổi khi đăng nhập lần đầu."><Input required type="text" value={f.password} onChange={s("password")} /></Field>
        {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Đóng</Button><Button type="submit" variant="primary" loading={busy}>Tạo tài khoản</Button></div>
      </form>
    </Modal>
  );
}
const ACTIONS = ["login", "logout", "create", "update", "delete", "status_change", "export", "approve", "config", "backup", "restore", "mfa", "unlock"];
function Audit() {
  const [f, setF] = useState({ action: "", q: "", date_from: "", date_to: "" });
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
  const q = useApi("/admin/audit" + (qs ? "?" + qs : ""), [qs]);
  const cols = [{ key: "logged_at", label: "Thời điểm", render: (r) => <span className="tnum text-ink2">{dtFull(r.logged_at)}</span> }, { key: "full_name", label: "Người dùng", render: (r) => r.full_name || "Hệ thống" },
    { key: "action_type", label: "Thao tác", render: (r) => <Badge>{r.action_type}</Badge> }, { key: "entity_name", label: "Đối tượng", render: (r) => <span>{r.entity_name} <span className="text-ink3">#{r.entity_pk}</span></span> },
    { key: "new_values", label: "Giá trị mới", render: (r) => <span className="text-xs text-ink3 line-clamp-1 max-w-[320px]">{r.new_values}</span> }];
  return <>
    <div className="p-4 grid gap-3 sm:grid-cols-4 border-b border-line">
      <Select value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })}><option value="">Mọi thao tác</option>{ACTIONS.map((a) => <option key={a}>{a}</option>)}</Select>
      <Input placeholder="Tìm theo từ khóa / mã đối tượng" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
      <Input type="date" aria-label="Từ ngày" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} />
      <Input type="date" aria-label="Đến ngày" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} />
    </div>
    <ErrorBox error={q.error} onRetry={q.reload} /><Table loading={q.loading} rows={(q.data || []).map((r) => ({ ...r, id: r.log_id }))} cols={cols} dense />
  </>;
}
const kb = (n) => (n == null ? "—" : n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.ceil(n / 1024) + " KB");
function Backups() {
  const q = useApi("/admin/backups"); const toast = useToast(); const [busy, setBusy] = useState(null);
  const run = async () => { setBusy("run"); try { await api("/admin/backups", { method: "POST" }); toast("Đã sao lưu"); q.reload(); } catch (e) { toast(e.message, "bad"); } finally { setBusy(null); } };
  const verify = async (id) => { setBusy(id); try { const r = await api(`/admin/backups/${id}/verify`, { method: "POST" }); toast(`Khôi phục thử đạt: ${r.tables} bảng, ${r.users} người dùng`); } catch (e) { toast(e.message, "bad"); } finally { setBusy(null); } };
  const cols = [{ key: "started_at", label: "Thời điểm", render: (r) => <span className="tnum text-ink2">{dtFull(r.started_at)}</span> }, { key: "trigger_type", label: "Kích hoạt", render: (r) => <Badge>{r.trigger_type}</Badge> },
    { key: "result", label: "Kết quả", render: (r) => <Badge tone={r.result === "Thành công" ? "ok" : "bad"} dot>{r.result}</Badge> }, { key: "size_bytes", label: "Dung lượng", render: (r) => <span className="tnum">{kb(r.size_bytes)}</span> },
    { key: "retain_until", label: "Giữ đến", render: (r) => <span className="tnum text-ink2">{r.retain_until || "—"}</span> }, { key: "requested_by", label: "Người yêu cầu", render: (r) => r.requested_by || "Lịch tự động" },
    { key: "a", label: "", align: "right", render: (r) => r.result === "Thành công" ? <Button size="sm" icon={ShieldCheck} loading={busy === r.backup_id} onClick={() => verify(r.backup_id)}>Khôi phục thử</Button> : <span className="text-xs text-bad">{r.error_message}</span> }];
  return <>
    <div className="p-4 flex items-center justify-between gap-3 border-b border-line"><p className="text-sm text-ink2">Hệ thống tự sao lưu mỗi ngày. Khôi phục thật do người vận hành thực hiện bằng <code className="text-xs">main.py --restore</code>.</p><Button variant="primary" icon={DatabaseBackup} loading={busy === "run"} onClick={run}>Sao lưu ngay</Button></div>
    <ErrorBox error={q.error} onRetry={q.reload} /><Table loading={q.loading} rows={(q.data || []).map((r) => ({ ...r, id: r.backup_id }))} cols={cols} dense />
  </>;
}
function GpsAdmin() {
  const dev = useApi("/admin/gps/devices"), keys = useApi("/admin/gps/keys"), veh = useApi("/vehicles"); const toast = useToast();
  const [f, setF] = useState({ vehicle_id: "", device_uid: "" }); const [label, setLabel] = useState(""); const [shown, setShown] = useState(null);
  const addDev = async (e) => { e.preventDefault(); try { await api("/admin/gps/devices", { method: "POST", body: { vehicle_id: +f.vehicle_id, device_uid: f.device_uid } }); toast("Đã đăng ký thiết bị"); setF({ vehicle_id: "", device_uid: "" }); dev.reload(); } catch (x) { toast(x.message, "bad"); } };
  const addKey = async (e) => { e.preventDefault(); try { const r = await api("/admin/gps/keys", { method: "POST", body: { label } }); setShown(r.api_key); setLabel(""); keys.reload(); } catch (x) { toast(x.message, "bad"); } };
  const revoke = async (id) => { try { await api(`/admin/gps/keys/${id}`, { method: "DELETE" }); keys.reload(); } catch (x) { toast(x.message, "bad"); } };
  const base = typeof window !== "undefined" ? window.location.origin : "";
  return <div className="p-4 space-y-6">
    <div><h3 className="font-semibold mb-1">Thiết bị GPS</h3>
      <form onSubmit={addDev} className="grid sm:grid-cols-4 gap-3 items-end mb-3"><Field label="Xe"><Select required value={f.vehicle_id} onChange={(e) => setF({ ...f, vehicle_id: e.target.value })}><option value="">Chọn xe…</option>{(veh.data || []).map((v) => <option key={v.vehicle_id} value={v.vehicle_id}>{v.vehicle_code} · {v.plate_no}</option>)}</Select></Field>
        <Field label="Mã thiết bị (IMEI/ID)"><Input required minLength={3} value={f.device_uid} onChange={(e) => setF({ ...f, device_uid: e.target.value })} /></Field><Button type="submit" variant="primary">Đăng ký</Button></form>
      <Table dense loading={dev.loading} rows={(dev.data || []).map((r) => ({ ...r, id: r.device_id }))} empty="Chưa có thiết bị" cols={[{ key: "device_uid", label: "Thiết bị", render: (r) => <span className="tnum">{r.device_uid}</span> }, { key: "plate_no", label: "Xe", render: (r) => `${r.vehicle_code} · ${r.plate_no}` }, { key: "last_seen", label: "Tín hiệu gần nhất", render: (r) => r.last_seen ? dtFull(r.last_seen) : "—" }]} /></div>
    <div><h3 className="font-semibold mb-1">Khóa API cho nhà cung cấp GPS</h3>
      <p className="text-sm text-ink2 mb-3">Gửi vị trí tới <code className="text-xs">{base}/api/gps/ingest</code> (JSON, header <code className="text-xs">X-Api-Key</code>) hoặc <code className="text-xs">{base}/api/gps/osmand?id=&lat=&lon=&timestamp=&speed=&key=</code> (giao thức OsmAnd/Traccar).</p>
      <form onSubmit={addKey} className="grid sm:grid-cols-3 gap-3 items-end mb-3"><Field label="Tên khóa"><Input required value={label} onChange={(e) => setLabel(e.target.value)} placeholder="VD: Nhà cung cấp ABC" /></Field><Button type="submit" variant="primary">Cấp khóa mới</Button></form>
      <Table dense loading={keys.loading} rows={(keys.data || []).map((r) => ({ ...r, id: r.key_id }))} empty="Chưa có khóa" cols={[{ key: "label", label: "Tên" }, { key: "created_at", label: "Tạo lúc", render: (r) => dtFull(r.created_at) }, { key: "last_used_at", label: "Dùng gần nhất", render: (r) => r.last_used_at ? dtFull(r.last_used_at) : "—" }, { key: "is_active", label: "", render: (r) => r.is_active ? <Button size="sm" onClick={() => revoke(r.key_id)}>Thu hồi</Button> : <Badge>Đã thu hồi</Badge> }]} /></div>
    <Modal open={!!shown} onClose={() => setShown(null)} title="Khóa API mới" footer={<Button variant="primary" onClick={() => setShown(null)}>Tôi đã lưu khóa</Button>}><p className="text-sm text-ink2 mb-2">Khóa chỉ hiển thị một lần. Hãy sao chép và lưu an toàn.</p><p className="font-mono text-sm break-all bg-surface2 rounded-lg p-3 select-all">{shown}</p></Modal>
  </div>;
}
function Retention() {
  const q = useApi("/admin/retention");
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const labels = { audit: "Kiểm toán", integration: "Tích hợp", gps: "Vị trí GPS" };
  async function exportMetadata(source) {
    setBusy(true);
    try {
      const data = await api(`/admin/retention/${source}/export`, { method: "POST" });
      const url = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `retention-${source}.json`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast(data.truncated ? "Chỉ xuất 1.000 bản ghi cũ nhất" : `Đã xuất ${data.count} bản ghi`);
    } catch (e) { toast(e.message, "bad"); }
    finally { setBusy(false); }
  }
  const cols = [
    { key: "source", label: "Dữ liệu", render: (r) => labels[r.source] },
    { key: "days", label: "Số ngày giữ" },
    { key: "cutoff", label: "Quá hạn trước", render: (r) => dtFull(r.cutoff) },
    { key: "overdue", label: "Quá hạn", render: (r) => <Badge tone={r.alert ? "warn" : "ok"}>{r.overdue}</Badge> },
    { key: "oldest", label: "Cũ nhất", render: (r) => r.oldest ? dtFull(r.oldest) : "—" },
    { key: "export", label: "", render: (r) => <Button size="sm" disabled={!r.alert || busy || q.loading} onClick={() => exportMetadata(r.source)}>Xuất JSON</Button> },
  ];
  return <>
    <div className="p-4 flex flex-wrap items-center justify-between gap-2">
      <p className="text-sm">Chỉ cảnh báo, không xóa. Đổi thời hạn tại Cấu hình. JSON chỉ gồm mã và thời điểm của tối đa 1.000 bản ghi cũ nhất.</p>
      <Button size="sm" disabled={q.loading} onClick={q.reload}>Kiểm tra lại</Button>
    </div>
    <ErrorBox error={q.error} onRetry={q.reload} />
    {!q.error && <Table loading={q.loading} rows={(q.data?.items || []).map(r => ({ ...r, id: r.source }))} cols={cols} dense />}
  </>;
}

function Settings() {
  const q = useApi("/admin/settings"); const toast = useToast(); const [ed, setEd] = useState({});
  const save = async (r) => { try { await api(`/admin/settings/${r.setting_key}`, { method: "PUT", body: ed[r.setting_key] }); toast("Đã lưu tham số"); setEd((x) => { const n = { ...x }; delete n[r.setting_key]; return n; }); q.reload(); } catch (e) { toast(e.message, "bad"); } };
  const cols = [{ key: "description", label: "Tham số", render: (r) => <div><p className="font-medium">{r.description}</p><p className="text-xs text-ink3 tnum">{r.setting_key}</p></div> },
    { key: "setting_value", label: "Giá trị", render: (r) => <div className="flex items-center gap-2"><Input className="w-28" value={ed[r.setting_key]?.value ?? r.setting_value} onChange={(e) => setEd({ ...ed, [r.setting_key]: { value: e.target.value, version: ed[r.setting_key]?.version ?? r.version } })} /><span className="text-xs text-ink3">{r.unit}</span></div> },
    { key: "rng", label: "Giới hạn", render: (r) => <span className="tnum text-ink3">{r.min_value ?? "—"} – {r.max_value ?? "—"}</span> },
    { key: "a", label: "", align: "right", render: (r) => ed[r.setting_key] && ed[r.setting_key].value !== r.setting_value ? <Button size="sm" variant="primary" onClick={() => save(r)}>Lưu</Button> : null }];
  return <><ErrorBox error={q.error} onRetry={q.reload} /><Table loading={q.loading} rows={(q.data || []).map((r) => ({ ...r, id: r.setting_key }))} cols={cols} dense /></>;
}
function Reset({ user, onClose, onDone }) {
  const [pw, setPw] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const save = async (e) => { e.preventDefault(); setBusy(true); try { await api(`/admin/users/${user.user_id}/reset-password`, { method: "POST", body: { password: pw } }); onDone(); onClose(); } catch (x) { setErr(x.message); } finally { setBusy(false); } };
  return <Modal open={!!user} onClose={onClose} title={`Đặt lại mật khẩu: ${user?.username}`}><form onSubmit={save} className="space-y-4"><Field label="Mật khẩu tạm mới" required error={err}><Input required value={pw} onChange={(e) => setPw(e.target.value)} /></Field><div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Đóng</Button><Button type="submit" variant="primary" loading={busy}>Đặt lại</Button></div></form></Modal>;
}

export default function Admin() {
  const [tab, setTab] = useState("users"); const [nu, setNu] = useState(false); const [rs, setRs] = useState(null); const toast = useToast();
  const u = useApi("/admin/users"), a = useApi("/admin/audit"), i = useApi("/admin/integration-logs");
  const cur = { users: u, audit: a, int: i }[tab] || u;
  const setStatus = async (r, status) => { try { await api(`/admin/users/${r.user_id}/status`, { method: "PUT", body: { status } }); toast("Đã cập nhật"); u.reload(); } catch (e) { toast(e.message, "bad"); } };
  const resetMfa = async (r) => { try { await api(`/admin/users/${r.user_id}/mfa-reset`, { method: "POST" }); toast("Đã thu hồi MFA"); u.reload(); } catch (e) { toast(e.message, "bad"); } };
  const rows = (cur.data || []).map((r, k) => ({ ...r, id: r.user_id ?? r.log_id ?? k }));
  const cols = {
    users: [{ key: "username", label: "Tài khoản", render: (r) => <div><b>{r.username}</b><p className="text-xs text-ink3">{r.full_name}</p></div> }, { key: "role_name", label: "Vai trò", render: (r) => <Badge>{r.role_name}</Badge> },
      { key: "status", label: "Trạng thái", render: (r) => <div className="flex items-center gap-1.5"><Badge tone={ST[r.status][0]} dot>{ST[r.status][1]}</Badge>{r.must_change_password && <Badge tone="warn">Chờ đổi mật khẩu</Badge>}</div> },
      { key: "last_login_at", label: "Đăng nhập gần nhất", render: (r) => <span className="tnum text-ink2">{r.last_login_at ? dtFull(r.last_login_at) : "—"}</span> },
      { key: "a", label: "", align: "right", render: (r) => <div className="flex justify-end gap-1.5"><Button size="sm" icon={KeyRound} onClick={() => setRs(r)}>Đặt lại MK</Button>{r.mfa_enabled && <Button size="sm" icon={ShieldOff} onClick={() => resetMfa(r)}>Thu hồi MFA</Button>}{r.status === "active" ? <Button size="sm" icon={Lock} onClick={() => setStatus(r, "locked")}>Khóa</Button> : <Button size="sm" icon={Unlock} onClick={() => setStatus(r, "active")}>Mở khóa</Button>}</div> }],
    audit: [{ key: "logged_at", label: "Thời điểm", render: (r) => <span className="tnum text-ink2">{dtFull(r.logged_at)}</span> }, { key: "full_name", label: "Người dùng", render: (r) => r.full_name || "Hệ thống" }, { key: "action_type", label: "Hành động", render: (r) => <Badge>{r.action_type}</Badge> }, { key: "entity_name", label: "Đối tượng", render: (r) => <span>{r.entity_name} <span className="text-ink3 tnum">#{r.entity_pk}</span></span> }, { key: "new_values", label: "Nội dung", render: (r) => <code className="text-xs text-ink3 line-clamp-1 max-w-[340px] block">{r.new_values ? JSON.stringify(r.new_values) : ""}</code> }],
    int: [{ key: "requested_at", label: "Thời điểm", render: (r) => <span className="tnum text-ink2">{dtFull(r.requested_at)}</span> }, { key: "service_name", label: "Dịch vụ", render: (r) => <Badge>{r.service_name}</Badge> }, { key: "operation", label: "Thao tác" }, { key: "duration_ms", label: "Thời gian", align: "right", render: (r) => r.duration_ms + " ms" }, { key: "result", label: "Kết quả", render: (r) => <Badge tone={/thành công|ok/i.test(r.result) ? "ok" : "bad"} dot>{r.result}</Badge> }, { key: "error_message", label: "Lỗi", render: (r) => <span className="text-xs text-ink3">{r.error_message}</span> }],
  }[tab];
  return (
    <>
      <PageHeader title="Quản trị" sub="Người dùng, nhật ký thao tác và tích hợp bản đồ" actions={tab === "users" && <Button variant="primary" icon={Plus} onClick={() => setNu(true)}>Thêm người dùng</Button>} />
      <Card>
        <div className="p-4 border-b border-line"><Tabs value={tab} onChange={setTab} tabs={[{ value: "users", label: "Người dùng" }, { value: "audit", label: "Nhật ký thao tác" }, { value: "int", label: "Nhật ký tích hợp" }, { value: "gps", label: "GPS" }, { value: "backup", label: "Sao lưu" }, { value: "retention", label: "Lưu giữ" }, { value: "settings", label: "Cấu hình" }]} /></div>
        {tab === "retention" ? <Retention /> : tab === "settings" ? <Settings /> : tab === "backup" ? <Backups /> : tab === "gps" ? <GpsAdmin /> : tab === "audit" ? <Audit /> : <><ErrorBox error={cur.error} onRetry={cur.reload} /><Table loading={cur.loading} rows={rows} cols={cols} dense /></>}
      </Card>
      {nu && <NewUser open onClose={() => setNu(false)} onDone={() => { toast("Đã tạo tài khoản"); u.reload(); }} />}
      <Reset user={rs} onClose={() => setRs(null)} onDone={() => { toast("Đã đặt lại mật khẩu"); u.reload(); }} />
    </>
  );
}
