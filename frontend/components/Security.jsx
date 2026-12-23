"use client";
import { useEffect, useRef, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { api, setStepUpPrompt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Modal, Field, Input, Button, useToast } from "@/components/ui";

const ERR = "text-sm text-bad bg-bads rounded-lg px-3 py-2";

/** Hộp xác thực lại (step-up): mật khẩu, hoặc OTP nếu đã bật MFA. Đăng ký vào api() một lần. */
export function StepUpHost() {
  const { me } = useAuth(); const [req, setReq] = useState(null); const [v, setV] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const meRef = useRef(me); meRef.current = me;
  useEffect(() => { setStepUpPrompt((action) => new Promise((resolve, reject) => { setV(""); setErr(""); setReq({ action, resolve, reject }); })); return () => setStepUpPrompt(null); }, []);
  const mfa = !!me?.mfa_enabled;
  const close = () => { req?.reject(new Error("Đã hủy xác thực lại")); setReq(null); };
  const go = async (e) => { e.preventDefault(); setBusy(true); setErr("");
    try { const r = await api("/stepup", { method: "POST", body: { action_code: req.action, ...(mfa ? { otp: v } : { password: v }) } }); req.resolve(r.verification_id); setReq(null); }
    catch (x) { setErr(x.message); } finally { setBusy(false); } };
  return (
    <Modal open={!!req} onClose={close} title="Xác thực lại để tiếp tục">
      <form onSubmit={go} className="space-y-4">
        <p className="text-sm text-ink2">Thao tác này quan trọng. {mfa ? "Nhập mã 6 số từ ứng dụng xác thực." : "Nhập lại mật khẩu của bạn."}</p>
        <Field label={mfa ? "Mã OTP" : "Mật khẩu"} required><Input autoFocus required type={mfa ? "text" : "password"} inputMode={mfa ? "numeric" : undefined} maxLength={mfa ? 6 : 100} value={v} onChange={(e) => setV(e.target.value)} /></Field>
        {err && <p role="alert" className={ERR}>{err}</p>}
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={close}>Hủy</Button><Button type="submit" variant="primary" loading={busy}>Xác nhận</Button></div>
      </form>
    </Modal>
  );
}

/** Đăng ký / thu hồi MFA TOTP. forced: vai trò bắt buộc MFA, không đóng được. */
export function MfaModal({ open, forced, onClose }) {
  const { me, setMe } = useAuth(); const toast = useToast();
  const [d, setD] = useState(null); const [otp, setOtp] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { if (open && !me?.mfa_enabled && !d) api("/me/mfa/setup", { method: "POST" }).then(setD).catch((x) => setErr(x.message)); }, [open, me?.mfa_enabled]);
  const confirm = async (e) => { e.preventDefault(); setBusy(true); setErr("");
    try { await api("/me/mfa/confirm", { method: "POST", body: { otp } }); setMe((m) => ({ ...m, mfa_enabled: true, mfa_pending: false })); toast("Đã bật xác thực hai yếu tố"); setD(null); setOtp(""); onClose(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); } };
  const disable = async (e) => { e.preventDefault(); setBusy(true); setErr("");
    try { await api("/me/mfa/disable", { method: "POST", body: { otp } }); setMe((m) => ({ ...m, mfa_enabled: false })); toast("Đã tắt MFA"); setOtp(""); onClose(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); } };
  return (
    <Modal open={open} onClose={forced ? () => {} : onClose} title={me?.mfa_enabled ? "Xác thực hai yếu tố" : "Bật xác thực hai yếu tố"}>
      {me?.mfa_enabled ? (
        <form onSubmit={disable} className="space-y-4">
          <p className="flex items-center gap-2 text-sm text-ok"><ShieldCheck size={16} />MFA đang bật cho tài khoản của bạn.</p>
          <Field label="Nhập mã OTP để tắt" required><Input required inputMode="numeric" maxLength={6} value={otp} onChange={(e) => setOtp(e.target.value)} /></Field>
          {err && <p role="alert" className={ERR}>{err}</p>}
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Đóng</Button><Button type="submit" variant="secondary" loading={busy}>Tắt MFA</Button></div>
        </form>
      ) : (
        <form onSubmit={confirm} className="space-y-4">
          {forced && <p className="text-sm text-ink2">Vai trò của bạn bắt buộc dùng xác thực hai yếu tố trước khi tiếp tục.</p>}
          <p className="text-sm text-ink2">Quét mã bằng Google Authenticator, Microsoft Authenticator hoặc ứng dụng TOTP tương tự, rồi nhập mã 6 số.</p>
          {d ? <div className="flex flex-col items-center gap-2"><div className="bg-white p-2 rounded-lg [&>svg]:w-44 [&>svg]:h-auto [&>svg]:block" dangerouslySetInnerHTML={{ __html: d.qr_svg }} /><p className="text-xs text-ink3">Hoặc nhập khóa: <span className="tnum select-all text-ink2">{d.secret}</span></p></div> : <p className="text-sm text-ink3">Đang tạo mã…</p>}
          <Field label="Mã OTP 6 số" required><Input required inputMode="numeric" maxLength={6} value={otp} onChange={(e) => setOtp(e.target.value)} /></Field>
          {err && <p role="alert" className={ERR}>{err}</p>}
          <div className="flex justify-end gap-2">{!forced && <Button type="button" variant="ghost" onClick={onClose}>Đóng</Button>}<Button type="submit" variant="primary" loading={busy}>Bật MFA</Button></div>
        </form>
      )}
    </Modal>
  );
}
