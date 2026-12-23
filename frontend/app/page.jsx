"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { landingPage, useAuth } from "@/lib/auth";
export default function Home() {
  const { me, ready } = useAuth(); const r = useRouter();
  useEffect(() => { if (ready) r.replace(landingPage(me)); }, [ready, me, r]);
  return null;
}
