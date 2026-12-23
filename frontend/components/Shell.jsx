"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LayoutDashboard, Radar, PackageSearch, Route, Truck, BarChart3, ShieldCheck, LogOut, Moon, Sun, Menu, X, Smartphone, Boxes, Database, KeyRound, Cpu } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { clearSession } from "@/lib/api";
import { cx, Modal, Field, Input, Button, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { StepUpHost, MfaModal } from "@/components/Security";

const NAV = [
  { href: "/dashboard", label: "Tổng quan", icon: LayoutDashboard, fn: "reports" },
  { href: "/orders", label: "Đơn hàng", icon: PackageSearch, fn: "orders" },
  { href: "/trips", label: "Chuyến xe", icon: Route, fn: "trips" },
  { href: "/planning", label: "Gán tự động", icon: Cpu, fn: "planning" },
  { href: "/tracking", label: "Theo dõi", icon: Radar, fn: "trips" },
  { href: "/fleet", label: "Đội xe", icon: Truck, fn: "fleet" },
  { href: "/master", label: "Danh mục", icon: Database, show: (can) => can("fleet") || can("orders", "add") },
  { href: "/reports", label: "Kết quả kinh tế", icon: BarChart3, fn: "reports" },
  { href: "/admin", label: "Quản trị", icon: ShieldCheck, fn: "admin" },
  { href: "/driver", label: "Chuyến của tôi", icon: Smartphone, fn: "driver_ops" },
];

function ChangePw({ open, forced, onClose }) {
  const { setMe } = useAuth(); const toast = useToast();
  const [f, setF] = useState({ old_password: "", new_password: "" }); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const save = async (e) => { e.preventDefault(); setBusy(true); setErr(""); try { await api("/me/password", { method: "POST", body: f }); setMe((m) => ({ ...m, must_change_password: false })); toast("Đã đổi mật khẩu"); setF({ old_password: "", new_password: "" }); onClose(); } catch (x) { setErr(x.message); } finally { setBusy(false); } };
  return (
    <Modal open={open} onClose={forced ? () => {} : onClose} title={forced ? "Đổi mật khẩu để tiếp tục" : "Đổi mật khẩu"}>
      <form onSubmit={save} className="space-y-4">
        {forced && <p className="text-sm text-ink2">Tài khoản của bạn đang dùng mật khẩu tạm. Hãy đặt mật khẩu mới.</p>}
        <Field label="Mật khẩu hiện tại" required><Input type="password" required value={f.old_password} onChange={(e) => setF({ ...f, old_password: e.target.value })} /></Field>
        <Field label="Mật khẩu mới" required hint="Tối thiểu 8 ký tự, gồm cả chữ và số"><Input type="password" required value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field>
        {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
        <div className="flex justify-end gap-2">{!forced && <Button type="button" variant="ghost" onClick={onClose}>Đóng</Button>}<Button type="submit" variant="primary" loading={busy}>Đổi mật khẩu</Button></div>
      </form>
    </Modal>
  );
}

export default function Shell({ children }) {
  const { me, can } = useAuth(); const path = usePathname(); const router = useRouter();
  const [open, setOpen] = useState(false); const [pw, setPw] = useState(false); const [mfa, setMfa] = useState(false); const [dark, setDark] = useState(false);
  useEffect(() => { try { const t = localStorage.getItem("vt_theme"); if (t === "dark") { setDark(true); document.documentElement.dataset.theme = "dark"; } } catch {} }, []);
  useEffect(() => setOpen(false), [path]);
  const toggle = () => { const d = !dark; setDark(d); document.documentElement.dataset.theme = d ? "dark" : "light"; try { localStorage.setItem("vt_theme", d ? "dark" : "light"); } catch {} };
  const items = NAV.filter((n) => (n.show ? n.show(can) : can(n.fn)));
  const logout = () => { clearSession(); router.replace("/login"); };

  const Side = (
    <div className="h-full flex flex-col bg-surface border-r border-line">
      <div className="h-16 px-5 flex items-center gap-2.5">
        <div className="size-8 rounded-lg bg-brand text-onbrand grid place-items-center shadow-s1"><Boxes size={18} /></div>
        <div className="leading-tight"><p className="font-semibold text-[15px] tracking-tight">Vận Tải Pro</p><p className="text-[11px] text-ink3">Tối ưu khai thác chiều về</p></div>
      </div>
      <nav className="px-3 py-2 flex-1 space-y-0.5" aria-label="Điều hướng chính">
        {items.map((n) => { const on = path === n.href || path.startsWith(n.href + "/"); return (
          <Link key={n.href} href={n.href} aria-current={on ? "page" : undefined}
            className={cx("flex items-center gap-3 h-9 px-3 rounded-lg text-sm font-medium transition", on ? "bg-brands text-brandi" : "text-ink2 hover:bg-surface2 hover:text-ink")}>
            <n.icon size={17} />{n.label}
          </Link>); })}
      </nav>
      <div className="p-3 border-t border-line">
        <div className="flex items-center gap-3 p-2 rounded-lg">
          <div className="size-9 rounded-full bg-brands text-brandi grid place-items-center text-sm font-semibold">{me?.full_name?.split(" ").slice(-1)[0]?.[0]}</div>
          <div className="min-w-0 flex-1"><p className="text-sm font-medium truncate">{me?.full_name}</p><p className="text-xs text-ink3 truncate">{me?.role_name}</p></div>
          <button onClick={() => setMfa(true)} aria-label="Xác thực hai yếu tố" className="p-1.5 rounded-md text-ink3 hover:bg-surface2 cursor-pointer"><ShieldCheck size={16} /></button>
          <button onClick={() => setPw(true)} aria-label="Đổi mật khẩu" className="p-1.5 rounded-md text-ink3 hover:bg-surface2 cursor-pointer"><KeyRound size={16} /></button>
          <button onClick={toggle} aria-label="Đổi giao diện sáng/tối" className="p-1.5 rounded-md text-ink3 hover:bg-surface2 cursor-pointer">{dark ? <Sun size={16} /> : <Moon size={16} />}</button>
          <button onClick={logout} aria-label="Đăng xuất" className="p-1.5 rounded-md text-ink3 hover:bg-surface2 hover:text-bad cursor-pointer"><LogOut size={16} /></button>
        </div>
      </div>
    </div>
  );
  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="hidden lg:block fixed inset-y-0 left-0 w-64 z-30">{Side}</aside>
      <header className="lg:hidden sticky top-0 z-30 h-14 bg-surface/90 backdrop-blur border-b border-line flex items-center justify-between px-4">
        <div className="flex items-center gap-2"><div className="size-7 rounded-md bg-brand text-onbrand grid place-items-center"><Boxes size={16} /></div><span className="font-semibold">Vận Tải Pro</span></div>
        <button onClick={() => setOpen(true)} aria-label="Mở menu" className="p-2 -mr-2 text-ink2 cursor-pointer"><Menu size={22} /></button>
      </header>
      {open && <div className="lg:hidden fixed inset-0 z-40"><div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} /><div className="absolute inset-y-0 left-0 w-72 shadow-s3 anim-up">{Side}<button onClick={() => setOpen(false)} aria-label="Đóng menu" className="absolute top-4 right-3 p-1.5 text-ink3 cursor-pointer"><X size={18} /></button></div></div>}
      <StepUpHost />
      <MfaModal open={mfa || (!!me?.mfa_pending && !me?.must_change_password)} forced={!!me?.mfa_pending} onClose={() => setMfa(false)} />
      <ChangePw open={pw || !!me?.must_change_password} forced={!!me?.must_change_password} onClose={() => setPw(false)} />
      <main className="px-4 sm:px-8 py-6 sm:py-8 max-w-[1320px] mx-auto anim-up">{children}</main>
    </div>
  );
}
