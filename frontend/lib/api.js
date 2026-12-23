export function getToken() { try { return localStorage.getItem("vt_token"); } catch { return null; } }
export function setSession(token, user) { localStorage.setItem("vt_token", token); localStorage.setItem("vt_user", JSON.stringify(user)); }
let stepUpPrompt = null;
export function setStepUpPrompt(fn) { stepUpPrompt = fn; }
export function clearSession() { localStorage.removeItem("vt_token"); localStorage.removeItem("vt_user"); }

export async function api(path, { method = "GET", body, stepUp } = {}) {
  const res = await fetch("/api" + path, {
    method, headers: { "Content-Type": "application/json", ...(getToken() ? { Authorization: "Bearer " + getToken() } : {}), ...(stepUp ? { "X-StepUp": String(stepUp) } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const rt = res.headers.get("X-Refresh-Token"); if (rt && getToken()) { try { localStorage.setItem("vt_token", rt); } catch {} }
  if (res.status === 401 && !path.startsWith("/auth/") && path !== "/stepup") { clearSession(); if (typeof window !== "undefined") window.location.href = "/login"; throw new Error("Phiên đăng nhập đã hết hạn"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    if (res.status === 403 && typeof d === "string" && d.startsWith("STEPUP_REQUIRED:") && stepUpPrompt && !stepUp) {
      const id = await stepUpPrompt(d.split(":")[1]);  // hỏi lại mật khẩu/OTP rồi thử lại một lần
      return api(path, { method, body, stepUp: id });
    }
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => (x.loc?.slice(-1)[0] ? x.loc.slice(-1)[0] + ": " : "") + x.msg).join("; ") : "Có lỗi xảy ra (" + res.status + ")";
    const err = new Error(msg); err.status = res.status; throw err;
  }
  return data;
}

/** Tải tệp (xuất báo cáo) kèm xác thực; ném lỗi có thông điệp tiếng Việt nếu bị từ chối. */
export async function download(path, fallbackName) {
  const res = await fetch("/api" + path, { headers: getToken() ? { Authorization: "Bearer " + getToken() } : {} });
  if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(typeof d.detail === "string" ? d.detail : "Không tải được tệp (" + res.status + ")"); }
  const cd = res.headers.get("Content-Disposition") || ""; const name = (cd.match(/filename="([^"]+)"/) || [])[1] || fallbackName;
  const url = URL.createObjectURL(await res.blob()); const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}
