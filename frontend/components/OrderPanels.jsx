"use client";
import { useState } from "react";
import { Paperclip, Trash2, Download, Pencil } from "lucide-react";
import { api, download } from "@/lib/api";
import { useApi, Card, CardHeader, Button, Modal, Field, Input, Select, Textarea, Empty, useToast } from "@/components/ui";
import { dtFull, num, toLocalInput, fromLocalInput } from "@/lib/format";

const KINDS = ["Hướng dẫn giao nhận", "Chứng từ yêu cầu", "Hợp đồng", "Khác"];
const toB64 = (file) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = no; r.readAsDataURL(file); });

/** Sửa đơn: gửi kèm số phiên bản; nếu người khác đã sửa trước, hệ thống báo xung đột (NFR-056). */
export function EditOrderModal({ o, open, onClose, onSaved }) {
  const { data: lk } = useApi(open ? "/lookups" : null); const toast = useToast();
  const core = o.status === "Chờ phân công";
  const init = () => ({ cargo_name: o.cargo_name, quantity: o.quantity, weight_kg: o.weight_kg, volume_m3: o.volume_m3, freight_price: o.freight_price, priority: o.priority,
    pickup_from: toLocalInput(o.pickup_from), pickup_to: toLocalInput(o.pickup_to), delivery_from: toLocalInput(o.delivery_from), delivery_to: toLocalInput(o.delivery_to),
    storage_condition: o.storage_condition || "Thường", preferred_vehicle_type_id: o.preferred_vehicle_type_id || "", is_fragile: !!o.is_fragile,
    handling_requirements: o.handling_requirements || "", special_requirements: o.special_requirements || "", note: o.note || "" });
  const [f, setF] = useState(init); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const save = async () => {
    setBusy(true); setErr("");
    try {
      const b = { version: o.version, note: f.note, special_requirements: f.special_requirements, handling_requirements: f.handling_requirements, is_fragile: f.is_fragile };
      if (core) Object.assign(b, { cargo_name: f.cargo_name, quantity: +f.quantity, weight_kg: +f.weight_kg, volume_m3: +f.volume_m3, freight_price: +f.freight_price, priority: +f.priority, storage_condition: f.storage_condition,
        pickup_from: fromLocalInput(f.pickup_from), pickup_to: fromLocalInput(f.pickup_to), delivery_from: fromLocalInput(f.delivery_from), delivery_to: fromLocalInput(f.delivery_to),
        ...(f.preferred_vehicle_type_id ? { preferred_vehicle_type_id: +f.preferred_vehicle_type_id } : { clear_preferred_vehicle_type: true }) });
      const r = await api("/orders/" + o.order_id, { method: "PUT", body: b }); toast(r.changed ? `Đã lưu ${r.changed} thay đổi` : "Không có thay đổi nào"); onSaved(); onClose();
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={"Sửa đơn " + o.order_code} width="max-w-2xl" footer={<><Button variant="ghost" onClick={onClose}>Đóng</Button><Button variant="primary" loading={busy} onClick={save}>Lưu thay đổi</Button></>}>
      <div className="space-y-4">
        {!core && <p className="text-sm text-ink2 bg-surface2 rounded-lg px-3 py-2">Đơn đã vào kế hoạch ({o.status}): chỉ sửa được ghi chú và yêu cầu đặc biệt. Muốn đổi hàng hóa, thời gian hoặc cước, hãy gỡ đơn khỏi chuyến trước.</p>}
        {core && <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Tên hàng" className="sm:col-span-2"><Input value={f.cargo_name} onChange={set("cargo_name")} /></Field>
          <Field label="Số lượng"><Input type="number" min="1" value={f.quantity} onChange={set("quantity")} /></Field>
          <Field label="Khối lượng (kg)"><Input type="number" step="any" value={f.weight_kg} onChange={set("weight_kg")} /></Field>
          <Field label="Thể tích (m³)"><Input type="number" step="any" value={f.volume_m3} onChange={set("volume_m3")} /></Field>
          <Field label="Cước (₫)"><Input type="number" value={f.freight_price} onChange={set("freight_price")} /></Field>
          <Field label="Lấy hàng từ"><Input type="datetime-local" value={f.pickup_from} onChange={set("pickup_from")} /></Field>
          <Field label="Lấy hàng đến"><Input type="datetime-local" value={f.pickup_to} onChange={set("pickup_to")} /></Field>
          <Field label="Giao hàng từ"><Input type="datetime-local" value={f.delivery_from} onChange={set("delivery_from")} /></Field>
          <Field label="Giao hàng đến"><Input type="datetime-local" value={f.delivery_to} onChange={set("delivery_to")} /></Field>
          <Field label="Điều kiện bảo quản"><Select value={f.storage_condition} onChange={set("storage_condition")}>{["Thường", "Mát", "Lạnh", "Đông lạnh"].map((x) => <option key={x}>{x}</option>)}</Select></Field>
          <Field label="Loại xe mong muốn"><Select value={f.preferred_vehicle_type_id} onChange={set("preferred_vehicle_type_id")}><option value="">Không yêu cầu</option>{lk?.vehicle_types.map((t) => <option key={t.vehicle_type_id} value={t.vehicle_type_id}>{t.name}</option>)}</Select></Field>
          <Field label="Mức ưu tiên"><Select value={f.priority} onChange={set("priority")}>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</Select></Field>
        </div>}
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={f.is_fragile} onChange={(e) => setF((x) => ({ ...x, is_fragile: e.target.checked }))} className="size-4" />Hàng dễ vỡ</label>
          <Field label="Yêu cầu xếp dỡ"><Input value={f.handling_requirements} onChange={set("handling_requirements")} maxLength={255} /></Field>
          <Field label="Yêu cầu xử lý riêng"><Input value={f.special_requirements} onChange={set("special_requirements")} maxLength={500} /></Field>
          <Field label="Ghi chú" className="sm:col-span-2"><Textarea value={f.note} onChange={set("note")} maxLength={500} /></Field>
        </div>
        {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
      </div>
    </Modal>
  );
}

export function OrderChanges({ id, refreshKey }) {
  const { data } = useApi("/orders/" + id + "/changes", [refreshKey]);
  return (
    <Card><CardHeader title="Lịch sử chỉnh sửa" sub="Mỗi thay đổi ghi giá trị cũ, giá trị mới, người sửa và thời điểm" />
      {!data?.length ? <p className="px-5 pb-5 text-sm text-ink3">Chưa có chỉnh sửa nào sau khi tạo đơn.</p> :
        <ul className="px-5 pb-5 divide-y divide-line text-sm">{data.map((c) => (
          <li key={c.change_id} className="py-2.5"><p className="font-medium">{c.field_label}</p>
            <p className="text-ink2"><span className="line-through text-ink3">{c.old_value || "(trống)"}</span> → <span>{c.new_value || "(trống)"}</span></p>
            <p className="text-xs text-ink3 tnum">{dtFull(c.changed_at)} · {c.changed_by || "—"} · phiên bản {c.version_after}</p></li>))}</ul>}
    </Card>
  );
}

export function OrderAttachments({ id, canEdit }) {
  const { data, reload } = useApi("/orders/" + id + "/attachments"); const toast = useToast(); const [kind, setKind] = useState(KINDS[0]); const [busy, setBusy] = useState(false);
  const up = async (e) => {
    const file = e.target.files[0]; e.target.value = ""; if (!file) return; setBusy(true);
    try { await api(`/orders/${id}/attachments`, { method: "POST", body: { kind, file_name: file.name, data_base64: await toB64(file) } }); toast("Đã đính kèm " + file.name); reload(); }
    catch (x) { toast(x.message, "bad"); } finally { setBusy(false); }
  };
  return (
    <Card><CardHeader title="Tài liệu đính kèm" sub="Ảnh, PDF, Word, Excel — tối đa 10 MB/tệp" />
      <div className="px-5 pb-5 space-y-3">
        {canEdit && <div className="flex gap-2 items-center flex-wrap"><Select className="h-9 w-52" value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map((k) => <option key={k}>{k}</option>)}</Select>
          <label className={"inline-flex items-center gap-2 h-9 px-3 rounded-lg border border-line text-sm cursor-pointer hover:bg-surface2 " + (busy ? "opacity-60 pointer-events-none" : "")}><Paperclip size={14} />{busy ? "Đang tải…" : "Chọn tệp"}<input type="file" className="sr-only" onChange={up} accept=".png,.jpg,.jpeg,.pdf,.docx,.xlsx" /></label></div>}
        {!data?.length ? <p className="text-sm text-ink3">Chưa có tài liệu.</p> :
          <ul className="divide-y divide-line text-sm">{data.map((a) => (
            <li key={a.attachment_id} className="py-2 flex items-center gap-3"><Paperclip size={14} className="text-ink3" /><div className="flex-1 min-w-0"><p className="truncate font-medium">{a.file_name}</p><p className="text-xs text-ink3">{a.kind} · {num(a.size_bytes / 1024, 0)} KB · {dtFull(a.uploaded_at)} · {a.uploaded_by || "—"}</p></div>
              <Button size="sm" variant="ghost" aria-label="Tải về" onClick={() => download(`/order-attachments/${a.attachment_id}/file`, a.file_name).catch((x) => toast(x.message, "bad"))}><Download size={14} /></Button>
              {canEdit && <Button size="sm" variant="ghost" aria-label="Xóa" onClick={async () => { try { await api("/order-attachments/" + a.attachment_id, { method: "DELETE" }); reload(); } catch (x) { toast(x.message, "bad"); } }}><Trash2 size={14} /></Button>}</li>))}</ul>}
      </div>
    </Card>
  );
}
