import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "오늘 걷기 좋은 곳 · walk-recommender",
  description: "가로수·공기·접근성으로 고른 서울·세종 조치원 공원과 산책로 추천",
};

export const viewport: Viewport = {
  themeColor: "#fff9ec",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
