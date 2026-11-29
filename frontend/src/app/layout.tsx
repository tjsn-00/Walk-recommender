import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Walk Recommender · 세종 산책로 추천",
  description: "가로수, 공기, 접근성으로 세종 조치원의 공원·산책로를 추천합니다 (가상 데이터 데모).",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#1E5B3A",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
