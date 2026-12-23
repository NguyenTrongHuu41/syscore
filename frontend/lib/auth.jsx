"use client";
import { createContext, useContext, useEffect, useState } from "react";
import { api, getToken, clearSession } from "@/lib/api";
const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);
export function landingPage(me) {
  if (!me) return '/login';
  if (me.role_code === 'TX') return '/driver';
  if (me.permissions?.admin?.can_view) return '/admin';
  if (me.permissions?.reports?.can_view) return '/dashboard';
  return '/orders';
}
export function AuthProvider({ children }) {
  const [me, setMe] = useState(null); const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!getToken()) { setReady(true); return; }
    api("/me").then(setMe).catch(() => clearSession()).finally(() => setReady(true));
  }, []);
  const can = (fn, act = "view") => !!me?.permissions?.[fn]?.["can_" + act];
  return <Ctx.Provider value={{ me, setMe, ready, can }}>{children}</Ctx.Provider>;
}
