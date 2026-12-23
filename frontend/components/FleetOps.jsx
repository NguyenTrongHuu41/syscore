"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi, Modal, Field, Input, Select, Button, Badge, Table, ErrorBox, useToast } from "@/components/ui";
import { dShort, dtFull, businessDate as today, fromLocalInput } from "@/lib/format";

/** Lịch nghỉ / làm việc của tài xế (FR-017/023). */
export function ScheduleModal({ driver, onClose }) {
  const q = useApi(driver ? `/drivers/${driver.driver_id}/schedule` : null); const toast = useToast();
  const [f, setF] = useState({ date_from: today(), date_to: today(), schedule_type: "Nghỉ" }); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(""); try { await api(`/drivers/${driver.driver_id}/schedule`, { method: "POST", body: { ...f, shift: "FULL" } }); toast("Đã lưu lịch"); q.reload(); } catch (x) { setErr(x.message); } finally { setBusy(false); } };
  const del = async (id) => { try { await api(`/drivers/${driver.driver_id}/schedule/${id}`, { method: "DELETE" }); q.reload(); } catch (x) { toast(x.message, "bad"); } };
  return (
    <Modal open={!!driver} onClose={onClose} title={driver ? `Lịch làm việc · ${driver.full_name}` : ""} width="max-w-xl">
      <form onSubmit={save} className="grid sm:grid-cols-4 gap-3 items-end">
        <Field label="Từ ngày"><Input type="date" required value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} /></Field>
        <Field label="Đến ngày"><Input type="date" required value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} /></Field>
        <Field label="Loại"><Select value={f.schedule_type} onChange={(e) => setF({ ...f, schedule_type: e.target.value })}><option>Nghỉ</option><option>Làm việc</option></Select></Field>
        <Button type="submit" variant="primary" loading={busy}>Lưu</Button>
      </form>
      {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2 mt-3">{err}</p>}
      <div className="mt-4"><ErrorBox error={q.error} onRetry={q.reload} />
        <Table dense loading={q.loading} rows={(q.data || []).map((r) => ({ ...r, id: r.schedule_id }))} empty="Chưa có lịch nghỉ/làm việc"
          cols={[{ key: "work_date", label: "Ngày", render: (r) => <span className="tnum">{dShort(r.work_date)}</span> }, { key: "schedule_type", label: "Loại", render: (r) => <Badge tone={r.schedule_type === "Nghỉ" ? "warn" : "ok"} dot>{r.schedule_type}</Badge> },
            { key: "a", label: "", align: "right", render: (r) => <Button size="sm" variant="ghost" onClick={() => del(r.schedule_id)}>Xóa</Button> }]} /></div>
    </Modal>
  );
}

/** Lịch bảo dưỡng / sửa chữa xe (FR-018/024). */
export function MaintModal({ vehicle, onClose }) {
  const q = useApi(vehicle ? `/vehicles/${vehicle.vehicle_id}/maintenance` : null); const toast = useToast();
  const [f, setF] = useState({ maint_type: "Bảo dưỡng định kỳ", description: "", start_at: today() + "T08:00", expected_return_at: "", next_maint_date: "" }); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr("");
    try { await api(`/vehicles/${vehicle.vehicle_id}/maintenance`, { method: "POST", body: { ...f, start_at: fromLocalInput(f.start_at), expected_return_at: f.expected_return_at ? fromLocalInput(f.expected_return_at) : null, next_maint_date: f.next_maint_date || null } }); toast("Đã đăng ký"); q.reload(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); } };
  const done = async (id) => { try { await api(`/maintenance/${id}/complete`, { method: "POST", body: {} }); toast("Đã hoàn tất"); q.reload(); } catch (x) { toast(x.message, "bad"); } };
  return (
    <Modal open={!!vehicle} onClose={onClose} title={vehicle ? `Bảo dưỡng · ${vehicle.vehicle_code}` : ""} width="max-w-2xl">
      <form onSubmit={save} className="grid sm:grid-cols-2 gap-3">
        <Field label="Loại"><Select value={f.maint_type} onChange={(e) => setF({ ...f, maint_type: e.target.value })}><option>Bảo dưỡng định kỳ</option><option>Sửa chữa</option></Select></Field>
        <Field label="Bắt đầu" required><Input type="datetime-local" required value={f.start_at} onChange={(e) => setF({ ...f, start_at: e.target.value })} /></Field>
        <Field label="Dự kiến trả xe"><Input type="datetime-local" value={f.expected_return_at} onChange={(e) => setF({ ...f, expected_return_at: e.target.value })} /></Field>
        <Field label="Hạn bảo dưỡng kế tiếp"><Input type="date" value={f.next_maint_date} onChange={(e) => setF({ ...f, next_maint_date: e.target.value })} /></Field>
        <Field label="Nội dung" required className="sm:col-span-2"><Input required minLength={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        {err && <p role="alert" className="sm:col-span-2 text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
        <div className="sm:col-span-2 flex justify-end"><Button type="submit" variant="primary" loading={busy}>Đăng ký</Button></div>
      </form>
      <div className="mt-4"><Table dense loading={q.loading} rows={(q.data || []).map((r) => ({ ...r, id: r.maintenance_id }))} empty="Chưa có lịch bảo dưỡng"
        cols={[{ key: "start_at", label: "Bắt đầu", render: (r) => <span className="tnum">{dtFull(r.start_at)}</span> }, { key: "maint_type", label: "Loại" }, { key: "description", label: "Nội dung" },
          { key: "end_at", label: "Kết thúc", render: (r) => r.end_at ? <span className="tnum">{dtFull(r.end_at)}</span> : <Button size="sm" onClick={() => done(r.maintenance_id)}>Hoàn tất</Button> }]} /></div>
    </Modal>
  );
}

/** Điều chỉnh kế hoạch khi chuyến đang chạy: đề xuất, lập lại theo sự kiện, duyệt (FR-042/088/089/125). */
export function PlanChanges({ tripId, status, can }) {
  const q = useApi(`/trips/${tripId}/changes`); const toast = useToast(); const [busy, setBusy] = useState(false);
  const live = ["Chờ khởi hành", "Đang vận chuyển", "Tạm dừng", "Có sự cố"].includes(status);
  const go = async (fn, msg) => { setBusy(true); try { const r = await fn(); toast(msg || r?.message || "Xong"); q.reload(); } catch (x) { toast(x.message, "bad"); } finally { setBusy(false); } };
  const TONE = { "Chờ duyệt": "warn", "Đã duyệt": "ok", "Từ chối": "neutral" };
  return (
    <div>
      <div className="flex items-center justify-between p-4 border-b border-line"><h3 className="font-semibold">Điều chỉnh kế hoạch</h3>
        {live && can("trips", "edit") && <Button size="sm" loading={busy} onClick={() => go(() => api(`/trips/${tripId}/replan`, { method: "POST" }))}>Lập lại kế hoạch</Button>}</div>
      <ErrorBox error={q.error} onRetry={q.reload} />
      <Table dense loading={q.loading} rows={(q.data || []).map((r) => ({ ...r, id: r.change_id }))} empty="Chưa có điều chỉnh"
        cols={[{ key: "changed_at", label: "Lúc", render: (r) => <span className="tnum">{dtFull(r.changed_at)}</span> }, { key: "change_type", label: "Loại" },
          { key: "reason", label: "Lý do", render: (r) => <span className="text-sm">{r.reason}</span> }, { key: "status", label: "Trạng thái", render: (r) => <Badge tone={TONE[r.status]} dot>{r.status}</Badge> },
          { key: "a", label: "", align: "right", render: (r) => r.status === "Chờ duyệt" && can("trips", "approve") && <div className="flex gap-1 justify-end"><Button size="sm" variant="primary" disabled={busy} onClick={() => go(() => api(`/changes/${r.change_id}/approve`, { method: "POST" }), "Đã duyệt")}>Duyệt</Button><Button size="sm" disabled={busy} onClick={() => go(() => api(`/changes/${r.change_id}/reject`, { method: "POST" }), "Đã từ chối")}>Từ chối</Button></div> }]} />
    </div>
  );
}
