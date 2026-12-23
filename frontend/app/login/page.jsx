"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Boxes, Route, Gauge, ShieldCheck } from "lucide-react";
import { api, setSession } from "@/lib/api";
import { landingPage, useAuth } from "@/lib/auth";
import { Button, Field, Input } from "@/components/ui";

const showDemo = process.env.NEXT_PUBLIC_APP_ENV !== "production";
const DEMO = showDemo ? [["dieuphoi", "Điều phối"], ["quanly", "Quản lý vận tải"], ["kinhdoanh", "Kinh doanh"], ["ketoan", "Kế toán"], ["giamdoc", "Giám đốc"], ["taixe1", "Tài xế"], ["admin", "Quản trị"]] : [];
export default function Login() {
  const [u, setU] = useState(showDemo ? "dieuphoi" : ""); const [p, setP] = useState(showDemo ? "Demo@123" : ""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false); const [otp, setOtp] = useState(""); const [needOtp, setNeedOtp] = useState(false);
  const router = useRouter(); const { setMe } = useAuth();
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const r = await api("/auth/login", { method: "POST", body: { username: u, password: p, otp: needOtp ? otp : undefined } });
      setSession(r.token, r.user); const me = await api("/me"); setMe(me);
      router.replace(landingPage(me));
    } catch (e) { if (e.message === "MFA_REQUIRED") { setNeedOtp(true); setErr(""); } else setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen grid lg:grid-cols-[1.1fr_1fr]">
      <section className="hidden lg:flex flex-col justify-between p-12 text-white relative overflow-hidden" style={{ background: "radial-gradient(1200px 600px at 10% -10%, #5B7CFF 0%, transparent 55%), radial-gradient(900px 500px at 100% 100%, #1C2A7A 0%, transparent 60%), #0E1640" }}>
        <div className="flex items-center gap-2.5"><div className="size-9 rounded-xl bg-white/15 backdrop-blur grid place-items-center"><Boxes size={20} /></div><span className="font-semibold text-lg tracking-tight">Vận Tải Pro</span></div>
        <div className="max-w-md">
          <h1 className="text-[40px] leading-[1.1] font-semibold tracking-tight">Mỗi chuyến về đều có hàng.</h1>
          <p className="mt-4 text-white/75 text-[17px] leading-relaxed">Lập chuyến, ghép đơn chiều về và theo dõi giao hàng trên một nền tảng. Hệ thống đề xuất phương án có lợi nhuận tăng thêm cao nhất, người điều phối chỉ cần xác nhận.</p>
          <ul className="mt-8 space-y-3 text-[15px] text-white/85">
            <li className="flex gap-3 items-center"><Route size={18} className="text-white/60" />Tự động tìm đơn phù hợp tuyến về</li>
            <li className="flex gap-3 items-center"><Gauge size={18} className="text-white/60" />So sánh doanh thu, chi phí, lợi nhuận tăng thêm</li>
            <li className="flex gap-3 items-center"><ShieldCheck size={18} className="text-white/60" />Phân quyền theo vai trò, nhật ký thao tác đầy đủ</li>
          </ul>
        </div>
        {showDemo && <p className="text-xs text-white/50">Bản trình diễn đồ án Hệ thống thông tin</p>}
      </section>
      <section className="flex items-center justify-center p-6 sm:p-12 bg-bg">
        <div className="w-full max-w-sm anim-up">
          <div className="lg:hidden flex items-center gap-2 mb-8"><div className="size-8 rounded-lg bg-brand text-onbrand grid place-items-center"><Boxes size={18} /></div><span className="font-semibold text-lg">Vận Tải Pro</span></div>
          <h2 className="text-2xl font-semibold tracking-tight">Đăng nhập</h2>
          <p className="text-sm text-ink3 mt-1.5">Dùng tài khoản được cấp để vào hệ thống.</p>
          <form onSubmit={submit} className="mt-7 space-y-4">
            <Field label="Tên đăng nhập"><Input value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" autoFocus required /></Field>
            <Field label="Mật khẩu"><Input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required /></Field>
            {needOtp && <Field label="Mã xác thực (OTP)" hint="Mã 6 số từ ứng dụng xác thực"><Input value={otp} onChange={(e) => setOtp(e.target.value)} inputMode="numeric" maxLength={6} autoComplete="one-time-code" autoFocus required /></Field>}
            {err && <p role="alert" className="text-sm text-bad bg-bads rounded-lg px-3 py-2">{err}</p>}
            <Button variant="primary" size="lg" loading={busy} className="w-full" type="submit">Đăng nhập</Button>
          </form>
          {showDemo && <div className="mt-8 pt-6 border-t border-line">
            <p className="text-xs font-medium text-ink3 mb-2.5">Tài khoản demo — mật khẩu <span className="tnum text-ink2">Demo@123</span></p>
            <div className="flex flex-wrap gap-1.5">{DEMO.map(([k, l]) => <button key={k} type="button" onClick={() => { setU(k); setP("Demo@123"); }} className={"h-7 px-2.5 rounded-full text-xs font-medium border cursor-pointer transition " + (u === k ? "bg-brands text-brandi border-transparent" : "bg-surface text-ink2 border-line hover:bg-surface2")}>{l}</button>)}</div>
          </div>}
        </div>
      </section>
    </div>
  );
}
