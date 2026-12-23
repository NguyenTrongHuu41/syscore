"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { getToken } from "@/lib/api";
import Shell from "@/components/Shell";
import { Skeleton } from "@/components/ui";

export default function AppLayout({ children }) {
  const { me, ready } = useAuth(); const router = useRouter();
  useEffect(() => { if (ready && (!getToken() || !me)) router.replace("/login"); }, [ready, me, router]);
  if (!ready || !me) return <div className="p-10 space-y-4 max-w-3xl mx-auto"><Skeleton className="h-8 w-64" /><Skeleton className="h-40 w-full" /><Skeleton className="h-40 w-full" /></div>;
  return <Shell>
    {me.scenario && <aside role="status" className="sticky top-14 lg:top-0 z-20 mb-5 rounded-lg border border-amber-600 bg-amber-100 px-4 py-3 text-sm text-amber-950">
      <strong>Kịch bản GIẢ LẬP: {me.scenario}</strong>
      <p>Nguồn đơn hàng, chi phí và kết quả đánh giá: Giả lập. Không phải số liệu kinh doanh. Chỉ nhập dữ liệu mẫu.</p>
    </aside>}
    {children}
  </Shell>;
}
