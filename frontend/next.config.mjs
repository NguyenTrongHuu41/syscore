// Bản build là site tĩnh (thư mục out/), được FastAPI phục vụ cùng cổng với API.
// Khi chạy `npm run dev`, các lời gọi /api được chuyển tiếp tới API ở cổng 8000.
const dev = process.env.NODE_ENV === "development";
export default {
  reactStrictMode: true,
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  ...(dev ? { async rewrites() { return [{ source: "/api/:path*", destination: "http://localhost:8000/api/:path*" }]; } } : {}),
};
