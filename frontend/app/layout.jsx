import "./globals.css";
import { AuthProvider } from "@/lib/auth";
import { ToastProvider } from "@/components/ui";

export const metadata = { title: "Vận Tải Pro — Quản lý vận tải và tối ưu khai thác chiều về", description: "Hệ thống quản lý vận tải, lập chuyến và tối ưu khai thác chiều về" };
export const viewport = { width: "device-width", initialScale: 1 };
export default function RootLayout({ children }) {
  return (<html lang="vi"><body><AuthProvider><ToastProvider>{children}</ToastProvider></AuthProvider></body></html>);
}
