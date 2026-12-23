"use client";
import { useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { api, download } from "@/lib/api";
import { Modal, Button, Badge, useToast } from "@/components/ui";

const NAMES = { customers: "khách hàng", locations: "địa điểm", orders: "đơn hàng" };
const toB64 = (file) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = no; r.readAsDataURL(file); });

/** Nhập Excel hàng loạt: tải mẫu -> chọn tệp -> kiểm tra thử (không ghi) -> nhập thật. */
export function ImportModal({ entity, open, onClose, onDone }) {
  const [file, setFile] = useState(null); const [res, setRes] = useState(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const toast = useToast();
  const run = async (dry) => {
    if (!file) return setErr("Chọn tệp Excel (.xlsx) trước"); setBusy(true); setErr("");
    try { const r = await api("/import/" + entity, { method: "POST", body: { file_name: file.name, data_base64: await toB64(file), dry_run: dry } }); setRes(r); if (!dry) { toast(`Đã nhập ${r.ok}/${r.total} dòng`); onDone?.(); } }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const close = () => { setFile(null); setRes(null); setErr(""); onClose(); };
  return (
    <Modal open={open} onClose={close} title={"Nhập " + NAMES[entity] + " từ Excel"} width="max-w-2xl"
      footer={<><Button variant="ghost" onClick={close}>Đóng</Button><Button loading={busy} onClick={() => run(true)}>Kiểm tra thử</Button><Button variant="primary" loading={busy} disabled={!res || res.dry_run === false || res.ok === 0} onClick={() => run(false)}>Nhập {res?.dry_run ? res.ok + " dòng hợp lệ" : ""}</Button></>}>
      <div className="space-y-4 text-sm">
        <Button size="sm" icon={Download} onClick={() => download(`/import/${entity}/template`, `mau_nhap_${entity}.xlsx`).catch((e) => setErr(e.message))}>Tải tệp mẫu</Button>
        <label className="flex items-center gap-3 rounded-xl border border-dashed border-line2 p-4 cursor-pointer hover:bg-surface2">
          <FileSpreadsheet className="text-ink3" /><span className="flex-1">{file ? file.name : "Chọn tệp .xlsx (tối đa 5 MB, 2000 dòng)"}</span>
          <input type="file" accept=".xlsx" className="sr-only" onChange={(e) => { setFile(e.target.files[0] || null); setRes(null); setErr(""); }} />
        </label>
        {err && <p role="alert" className="text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
        {res && <div className="space-y-2">
          <div className="flex gap-2 flex-wrap"><Badge tone="ok" dot>{res.ok} dòng đạt</Badge><Badge tone={res.failed ? "bad" : "neutral"} dot>{res.failed} dòng lỗi</Badge>{res.dry_run ? <Badge tone="brand">Mới kiểm tra thử — chưa ghi dữ liệu</Badge> : <Badge tone="ok">Đã ghi dữ liệu</Badge>}</div>
          {[...res.errors.map((e) => ({ ...e, bad: true })), ...res.warnings].length > 0 && <ul className="max-h-56 overflow-auto rounded-lg border border-line divide-y divide-line">
            {res.errors.map((e, i) => <li key={"e" + i} className="px-3 py-2"><span className="tnum text-ink3">Dòng {e.row}:</span> <span className="text-bad">{e.message}</span></li>)}
            {res.warnings.map((e, i) => <li key={"w" + i} className="px-3 py-2"><span className="tnum text-ink3">Dòng {e.row}:</span> <span className="text-warn">{e.message}</span></li>)}</ul>}
        </div>}
      </div>
    </Modal>
  );
}
