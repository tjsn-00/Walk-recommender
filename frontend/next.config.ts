import type { NextConfig } from "next";

// 브라우저는 같은 주소의 /api/* 로 부르고, Next 서버가 백엔드로 넘긴다.
// 그래서 외부에 열 주소는 프론트 하나뿐이고 CORS 설정도 필요 없다.
const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/:path*` }];
  },
};

export default nextConfig;
