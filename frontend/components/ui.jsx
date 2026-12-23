"use client";
import { createContext, useContext, useState, useCallback, useEffect, useRef } from "react";
import { X, CheckCircle2, AlertCircle, Info, Loader2, Inbox, ArrowUp, ArrowDown, ChevronLeft, ChevronRight } from "lucide-react";
import { TONE } from "@/lib/format";

const cx = (...a) => a.filter(Boolean).join(" ");
export { cx };

/* ---------- Button ---------- */
const BTN = {
  primary: "bg-brand text-onbrand hover:bg-brandh shadow-s1 border border-transparent",
  secondary: "bg-surface text-ink border border-line2 hover:bg-surface2 shadow-s1",
  ghost: "bg-transparent text-ink2 hover:bg-surface2 border border-transparent",
  danger: "bg-bad text-white hover:opacity-90 border border-transparent shadow-s1",
  soft: "bg-brands text-brandi hover:opacity-90 border border-transparent",
};
export function Button({ variant = "secondary", size = "md", loading, icon: Icon, children, className, disabled, ...p }) {
  const sz = size === "sm" ? "h-8 px-3 text-[13px] gap-1.5" : size === "lg" ? "h-11 px-5 text-[15px] gap-2" : "h-9 px-3.5 text-sm gap-2";
  return (
    <button disabled={disabled || loading} className={cx("inline-flex items-center justify-center rounded-lg font-medium whitespace-nowrap transition active:scale-[.98] disabled:opacity-50 disabled:pointer-events-none cursor-pointer", sz, BTN[variant], className)} {...p}>
      {loading ? <Loader2 size={15} className="animate-spin" /> : Icon ? <Icon size={size === "sm" ? 14 : 16} /> : null}
      {children}
    </button>
  );
}

/* ---------- Card ---------- */
export function Card({ className, children, ...p }) {
  return <div className={cx("bg-surface border border-line rounded-xl shadow-s1", className)} {...p}>{children}</div>;
}
export function CardHeader({ title, sub, action, className }) {
  return (
    <div className={cx("flex items-start justify-between gap-4 px-5 pt-4 pb-3", className)}>
      <div><h3 className="text-[15px] font-semibold text-ink leading-tight">{title}</h3>{sub && <p className="text-[13px] text-ink3 mt-0.5">{sub}</p>}</div>
      {action}
    </div>
  );
}

/* ---------- Badge ---------- */
const BADGE = {
  neutral: "bg-surface3 text-ink2", muted: "bg-surface2 text-ink3 line-through decoration-ink3/40", info: "bg-infos text-info", brand: "bg-brands text-brandi",
  ok: "bg-oks text-ok", warn: "bg-warns text-warn", bad: "bg-bads text-bad",
};
export function Badge({ tone = "neutral", dot, children, className }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 h-[22px] px-2 rounded-full text-xs font-medium whitespace-nowrap", BADGE[tone], className)}>
      {dot && <span className="size-1.5 rounded-full bg-current" />}{children}
    </span>
  );
}
export function StatusBadge({ status }) { return <Badge tone={TONE[status] || "neutral"} dot>{status}</Badge>; }

/* ---------- Form ---------- */
const inputCls = "w-full h-9 rounded-lg border border-line2 bg-surface px-3 text-sm text-ink placeholder:text-ink3 transition hover:border-ink3/60 focus:border-brand focus:shadow-[var(--ring)] focus:outline-none disabled:bg-surface2 disabled:text-ink3";
export function Field({ label, hint, error, required, children, className }) {
  return (
    <label className={cx("block", className)}>
      {label && <span className="block text-[13px] font-medium text-ink2 mb-1.5">{label}{required && <span className="text-bad ml-0.5">*</span>}</span>}
      {children}
      {hint && !error && <span className="block text-xs text-ink3 mt-1">{hint}</span>}
      {error && <span className="block text-xs text-bad mt-1">{error}</span>}
    </label>
  );
}
export const Input = (p) => <input {...p} className={cx(inputCls, p.className)} />;
export const Select = ({ children, ...p }) => <select {...p} className={cx(inputCls, "pr-8 appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%23667085%22 stroke-width=%222.5%22><path d=%22m6 9 6 6 6-6%22/></svg>')] bg-no-repeat bg-[right_10px_center]", p.className)}>{children}</select>;
export const Textarea = (p) => <textarea {...p} className={cx(inputCls, "h-auto py-2 min-h-20", p.className)} />;

/* ---------- Skeleton / Empty / Stat ---------- */
export const Skeleton = ({ className }) => <div className={cx("skeleton", className)} />;
export function Empty({ title, sub, action, icon: Icon = Inbox }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6">
      <div className="size-12 rounded-full bg-surface2 grid place-items-center text-ink3 mb-3"><Icon size={22} /></div>
      <p className="font-medium text-ink">{title}</p>
      {sub && <p className="text-[13px] text-ink3 mt-1 max-w-sm">{sub}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
export function Stat({ label, value, sub, tone, icon: Icon }) {
  const t = { ok: "text-ok", bad: "text-bad", warn: "text-warn", brand: "text-brandi" }[tone] || "text-ink";
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between"><p className="text-[13px] font-medium text-ink3">{label}</p>{Icon && <Icon size={16} className="text-ink3" />}</div>
      <p className={cx("mt-2 text-[28px] leading-none font-semibold tracking-tight tnum", t)}>{value}</p>
      {sub && <p className="text-xs text-ink3 mt-2">{sub}</p>}
    </Card>
  );
}
export function Meter({ value, max, label, unit }) {
  const raw = max > 0 ? Math.round((value / max) * 100) : null;
  const pct = Math.min(100, raw ?? 0);
  const tone = raw > 100 ? "bg-bad" : pct > 90 ? "bg-warn" : "bg-brand";
  return (
    <div>
      <div className="flex flex-wrap justify-between text-xs mb-1"><span className="text-ink3">{label}</span><span className="tnum text-ink2">{value.toLocaleString("vi-VN")}{raw !== null && ` / ${max.toLocaleString("vi-VN")}`} {unit}{raw !== null && ` · ${raw}%`}</span></div>
      <div className="h-1.5 rounded-full bg-surface3 overflow-hidden"><div className={cx("h-full rounded-full transition-all", tone)} style={{ width: pct + "%" }} /></div>
    </div>
  );
}

/* ---------- Page header / Tabs ---------- */
export function PageHeader({ title, sub, actions, back }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-6">
      <div>{back}<h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>{sub && <p className="text-sm text-ink3 mt-1">{sub}</p>}</div>
      <div className="flex items-center gap-2">{actions}</div>
    </div>
  );
}
export function Tabs({ tabs, value, onChange }) {
  return (
    <div role="tablist" className="inline-flex p-1 rounded-lg bg-surface3 gap-0.5 overflow-x-auto max-w-full">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}
          className={cx("h-7 px-3 rounded-md text-[13px] font-medium whitespace-nowrap transition cursor-pointer", value === t.value ? "bg-surface text-ink shadow-s1" : "text-ink3 hover:text-ink")}>
          {t.label}{t.count != null && <span className="ml-1.5 text-ink3 tnum">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

/* ---------- Table ---------- */
export function Table({ cols, rows, onRow, empty, loading, dense, sort, onSort }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-left">
            {cols.map((c) => { const sk = c.sortKey && onSort ? c.sortKey : null, on = sk && sort?.by === sk; return (
              <th key={c.key} aria-sort={on ? (sort.dir === "asc" ? "ascending" : "descending") : undefined} className={cx("px-4 py-2.5 text-xs font-medium text-ink3 uppercase tracking-wide whitespace-nowrap sticky top-0 bg-surface", c.align === "right" && "text-right", c.cls)}>
                {sk ? <button type="button" onClick={() => onSort(sk)} className={cx("inline-flex items-center gap-1 uppercase tracking-wide hover:text-ink", on && "text-ink")}>{c.label}{on && (sort.dir === "asc" ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}</button> : c.label}
              </th>); })}
          </tr>
        </thead>
        <tbody>
          {loading && [0, 1, 2, 3].map((i) => <tr key={i} className="border-b border-line last:border-0"><td colSpan={cols.length} className="px-4 py-3"><Skeleton className="h-5 w-full" /></td></tr>)}
          {!loading && rows.map((r, i) => (
            <tr key={r.id ?? i} onClick={onRow ? () => onRow(r) : undefined}
              tabIndex={onRow ? 0 : undefined}
              onKeyDown={onRow ? (e) => {
                if (e.target !== e.currentTarget || e.repeat || !["Enter", " "].includes(e.key)) return;
                e.preventDefault();
                onRow(r);
              } : undefined}
              className={cx("border-b border-line last:border-0 transition", onRow && "cursor-pointer hover:bg-surface2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-current")}>
              {cols.map((c) => <td key={c.key} className={cx("px-4 align-middle", dense ? "py-2" : "py-3", c.align === "right" && "text-right tnum", c.cls)}>{c.render ? c.render(r) : r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {!loading && rows.length === 0 && (empty || <Empty title="Chưa có dữ liệu" />)}
    </div>
  );
}

/* ---------- Phân trang ---------- */
export function Pager({ page, pages, total, pageSize, onPage, onSize }) {
  if (total == null) return null;
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1, to = Math.min(total, page * pageSize);
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-t border-line text-sm text-ink2">
      <span className="tnum">{from}–{to} / {total}</span>
      <div className="flex items-center gap-2">
        {onSize && <select aria-label="Số dòng mỗi trang" value={pageSize} onChange={(e) => onSize(+e.target.value)} className="h-8 rounded-lg border border-line bg-surface px-2 text-sm">{[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n} dòng</option>)}</select>}
        <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Trang trước"><ChevronLeft size={16} /></Button>
        <span className="tnum">Trang {page}/{pages}</span>
        <Button size="sm" variant="ghost" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Trang sau"><ChevronRight size={16} /></Button>
      </div>
    </div>
  );
}

/* ---------- Modal & Drawer ---------- */
export function Modal({ open, onClose, title, children, footer, width = "max-w-lg" }) {
  useEffect(() => { if (!open) return; const h = (e) => e.key === "Escape" && onClose(); document.addEventListener("keydown", h); return () => document.removeEventListener("keydown", h); }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-[#0b1020]/50 backdrop-blur-[2px]" onClick={onClose} />
      <div className={cx("relative w-full bg-surface rounded-2xl shadow-s3 border border-line", width)} style={{ animation: "pop .18s ease-out" }}>
        <div className="flex items-center justify-between px-6 pt-5 pb-3"><h2 className="text-lg font-semibold">{title}</h2><button onClick={onClose} aria-label="Đóng" className="p-1.5 -mr-1.5 rounded-md text-ink3 hover:bg-surface2 cursor-pointer"><X size={18} /></button></div>
        <div className="px-6 pb-5">{children}</div>
        {footer && <div className="px-6 py-4 border-t border-line flex justify-end gap-2 bg-surface2/60 rounded-b-2xl">{footer}</div>}
      </div>
    </div>
  );
}
export function ReasonModal({ open, onClose, title, label = "Lý do", confirmText = "Xác nhận", danger, onSubmit, description, maxLength }) {
  const [reason, setReason] = useState(""); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  useEffect(() => { if (open) { setReason(""); setErr(""); } }, [open]);
  const go = async () => { if (reason.trim().length < 3) return setErr("Vui lòng nhập lý do (tối thiểu 3 ký tự)"); setBusy(true); try { await onSubmit(reason.trim()); onClose(); } catch (e) { setErr(e.message); } finally { setBusy(false); } };
  return (
    <Modal open={open} onClose={onClose} title={title}
      footer={<><Button variant="ghost" onClick={onClose}>Đóng</Button><Button variant={danger ? "danger" : "primary"} loading={busy} onClick={go}>{confirmText}</Button></>}>
      {description && <p className="text-sm text-ink2 mb-3">{description}</p>}
      <Field label={label} required error={err}><Textarea autoFocus maxLength={maxLength} value={reason} onChange={(e) => { setReason(e.target.value); setErr(""); }} placeholder="Nhập nội dung…" /></Field>
    </Modal>
  );
}

/* ---------- Toast ---------- */
const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((msg, tone = "ok") => {
    const id = Math.random().toString(36).slice(2);
    setItems((x) => [...x, { id, msg, tone }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), tone === "bad" ? 7000 : 3800);
  }, []);
  const I = { ok: CheckCircle2, bad: AlertCircle, info: Info };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 w-[min(92vw,380px)]" aria-live="polite">
        {items.map((t) => { const Ic = I[t.tone] || Info; return (
          <div key={t.id} className="flex gap-3 items-start bg-surface border border-line rounded-xl shadow-s3 p-3.5" style={{ animation: "slideIn .22s ease-out" }}>
            <Ic size={18} className={cx("mt-0.5 shrink-0", t.tone === "ok" ? "text-ok" : t.tone === "bad" ? "text-bad" : "text-info")} />
            <p className="text-sm text-ink flex-1">{t.msg}</p>
            <button onClick={() => setItems((x) => x.filter((i) => i.id !== t.id))} aria-label="Đóng" className="text-ink3 hover:text-ink cursor-pointer"><X size={14} /></button>
          </div>); })}
      </div>
    </ToastCtx.Provider>
  );
}

/* ---------- hook tải dữ liệu ---------- */
import { api } from "@/lib/api";
export function useApi(path, deps = []) {
  const [data, setData] = useState(null); const [loading, setLoading] = useState(true); const [error, setError] = useState(null);
  const seq = useRef(0); // chỉ nhận phản hồi của lần gọi mới nhất (FE-10)
  const load = useCallback(async () => { const my = ++seq.current; setLoading(true); setError(null); try { const d = await api(path); if (my === seq.current) setData(d); } catch (e) { if (my === seq.current) setError(e); } finally { if (my === seq.current) setLoading(false); } }, [path]); // eslint-disable-line
  useEffect(() => { if (path) load(); }, [path, ...deps]); // eslint-disable-line
  return { data, loading, error, reload: load, setData };
}
export function ErrorBox({ error, onRetry }) {
  if (!error) return null;
  return <div className="flex items-center gap-3 rounded-xl border border-bad/30 bg-bads text-bad px-4 py-3 text-sm"><AlertCircle size={18} /><span className="flex-1">{error.message}</span>{onRetry && <Button size="sm" onClick={onRetry}>Thử lại</Button>}</div>;
}
export function Definition({ items, cols = 2 }) {
  return (
    <dl className={cx("grid gap-x-6 gap-y-3 text-sm", cols === 3 ? "sm:grid-cols-3" : cols === 1 ? "" : "sm:grid-cols-2")}>
      {items.filter(Boolean).map(([k, v]) => <div key={k}><dt className="text-xs text-ink3">{k}</dt><dd className="text-ink mt-0.5 tnum">{v ?? "—"}</dd></div>)}
    </dl>
  );
}
