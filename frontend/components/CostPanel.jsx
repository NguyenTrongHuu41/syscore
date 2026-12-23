"use client";
import { useState } from "react";
import { Plus, Trash2, MessageSquareText } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, Modal, Field, Input, Select, Button, Badge, ErrorBox, CardHeader, useToast } from "@/components/ui";
import { money, dShort, businessDate as today } from "@/lib/format";
const CATS = [["TOLL", "Phí cầu đường"], ["LOAD", "Bốc dỡ"], ["WAIT", "Phí chờ"], ["FUEL", "Nhiên liệu"], ["WEAR", "Hao mòn"], ["DRV", "Lương tài xế"], ["OTHER", "Chi phí khác"]];

/** Chi phí thực tế, đối chiếu dự kiến – thực tế và nguyên nhân chênh lệch của một chuyến (FR-101/112/116). */
export function TripCosts({ tripId, status, can, onChange }) {
  const v = useApi(`/trips/${tripId}/variance`); const cs = useApi(`/trips/${tripId}/costs`); const toast = useToast();
  const [m, setM] = useState(null); const [f, setF] = useState({}); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const customers = useApi(`/trips/${tripId}/cost-customers`);
  const reload = () => { v.reload(); cs.reload(); onChange && onChange(); };
  const submit = async () => {
    setBusy(true); setErr("");
    try {
      if (m === "cost") await api(`/trips/${tripId}/costs`, { method: "POST", body: { category_code: f.cat || "TOLL", customer_id: f.customer ? +f.customer : null, amount: +f.amount, incurred_at: f.date || today(), document_ref: f.doc, note: f.note || null } });
      else await api(`/trips/${tripId}/variance-notes`, { method: "POST", body: { category_code: m.code, cause: f.cause } });
      toast_ok(); setM(null); setF({}); reload();
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const toast_ok = () => toast("Đã lưu");
  const del = async (id) => { try { await api(`/costs/${id}`, { method: "DELETE" }); reload(); } catch (e) { toast(e.message, "bad"); } };
  const canAdd = can("finance", "add") && ["Đang vận chuyển", "Tạm dừng", "Hoàn thành"].includes(status);
  const items = v.data?.items || [];
  return (
    <>
      <CardHeader title="Chi phí dự kiến – thực tế" sub={v.data ? `Chênh lệch từ ${v.data.threshold_pct}% phải ghi nguyên nhân` : undefined} action={canAdd && <Button size="sm" icon={Plus} onClick={() => { setF({}); setErr(""); setM("cost"); }}>Ghi chi phí</Button>} />
      <div className="px-5 pb-5"><ErrorBox error={v.error} onRetry={v.reload} />
        <div className="overflow-x-auto"><table className="w-full text-sm tnum"><thead><tr className="text-xs text-ink3"><th className="text-left font-medium pb-2">Khoản mục</th><th className="text-right font-medium pb-2">Dự kiến</th><th className="text-right font-medium pb-2">Thực tế</th><th className="text-right font-medium pb-2">Chênh lệch</th><th className="pb-2" /></tr></thead>
          <tbody>{items.map((x) => (
            <tr key={x.code} className="border-t border-line align-top"><td className="py-1.5">{x.name}{x.cause && <p className="text-xs text-ink3 mt-0.5">Nguyên nhân: {x.cause}</p>}</td><td className="text-right">{money(x.planned)}</td><td className="text-right">{money(x.actual)}</td>
              <td className={"text-right " + (x.diff > 0 ? "text-bad" : x.diff < 0 ? "text-ok" : "")}>{x.diff ? (x.diff > 0 ? "+" : "") + money(x.diff) : "—"}{x.pct != null && x.diff ? <span className="text-xs ml-1">({x.pct}%)</span> : null}</td>
              <td className="text-right pl-2">{x.needs_note ? (can("finance", "edit") ? <Button size="sm" variant="secondary" icon={MessageSquareText} onClick={() => { setF({}); setErr(""); setM(x); }}>Giải trình</Button> : <Badge tone="warn">Cần giải trình</Badge>) : null}</td></tr>))}
            {v.data && <tr className="border-t border-line font-semibold"><td className="py-1.5">Tổng</td><td className="text-right">{money(v.data.total.planned)}</td><td className="text-right">{money(v.data.total.actual)}</td><td className="text-right">{money(v.data.total.diff)}</td><td /></tr>}</tbody></table></div>
        <ErrorBox error={cs.error} onRetry={cs.reload} />
        {(cs.data || []).filter((c) => c.nature === 'Thực tế').map((c) => <div key={c.cost_id} className="flex items-center justify-between text-sm py-1 border-t border-line">
          <span>{c.name} · {c.data_source === 'Giả lập' ? 'Ước tính' : c.data_source} · {c.customer_name || 'Chi phí chung'}
            <span className="block text-xs text-ink3">{[c.document_ref, c.note, dShort(c.incurred_at), c.recorded_by, +c.calculated_amount > 0 && +c.amount === 0 && 'Đã thay bằng chứng từ'].filter(Boolean).join(' · ')}</span></span>
          <span className="flex items-center gap-2 tnum">{money(c.amount)}{c.data_source === 'Nhập tay' && can('finance', 'edit') && <button aria-label="Xóa" className="text-ink3 hover:text-bad cursor-pointer" onClick={() => del(c.cost_id)}><Trash2 size={14} /></button>}</span></div>)}
      </div>
      <Modal open={m === "cost"} onClose={() => setM(null)} title="Ghi chi phí thực tế" footer={<><Button onClick={() => setM(null)}>Hủy</Button><Button variant="primary" loading={busy} onClick={submit} disabled={!f.amount || !f.doc}>Lưu</Button></>}>
        <div className="space-y-3"><Field label="Khoản mục"><Select value={f.cat || "TOLL"} onChange={(e) => setF({ ...f, cat: e.target.value })}>{CATS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</Select></Field>
          <div className="grid grid-cols-2 gap-3"><Field label="Số tiền (₫)" required><Input type="number" min="0" value={f.amount || ""} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field><Field label="Ngày phát sinh"><Input type="date" value={f.date || today()} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field></div>
          <ErrorBox error={customers.error} onRetry={customers.reload} />
          <Field label="Phân bổ"><Select value={f.customer || ''} onChange={(e) => setF({ ...f, customer: e.target.value })}><option value="">Chi phí chung theo tấn-km thực chở</option>{customers.data?.map((c) => <option key={c.customer_id} value={c.customer_id}>Trực tiếp · {c.name}</option>)}</Select></Field>
          {['DRV', 'WEAR', 'FUEL'].includes(f.cat) && <p className="text-sm text-ink2">Tổng chứng từ thay thế toàn bộ định mức cùng khoản mục trên chuyến.</p>}
          <Field label="Số chứng từ" required><Input value={f.doc || ""} onChange={(e) => setF({ ...f, doc: e.target.value })} placeholder="VD: HD-0001" /></Field><Field label="Ghi chú"><Input value={f.note || ""} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
          {err && <p className="text-sm text-bad">{err}</p>}</div>
      </Modal>
      <Modal open={m && m !== "cost"} onClose={() => setM(null)} title={`Nguyên nhân chênh lệch — ${m?.name || ""}`} footer={<><Button onClick={() => setM(null)}>Hủy</Button><Button variant="primary" loading={busy} onClick={submit} disabled={(f.cause || "").length < 5}>Lưu</Button></>}>
        <Field label="Nguyên nhân" required hint="VD: phát sinh quãng đường, giá nhiên liệu thay đổi, thời gian chờ, bốc dỡ tăng"><Input value={f.cause || ""} onChange={(e) => setF({ ...f, cause: e.target.value })} /></Field>{err && <p className="text-sm text-bad mt-2">{err}</p>}
      </Modal>
    </>
  );
}
