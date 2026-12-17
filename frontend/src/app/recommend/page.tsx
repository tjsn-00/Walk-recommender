import { Suspense } from "react";
import type { Metadata } from "next";
import RecommendView from "@/components/RecommendView";
import Splash from "@/components/Splash";

export const metadata: Metadata = { title: "추천 · 오늘 걷기 좋은 곳" };

export default function RecommendPage() {
  // 조건은 URL 쿼리에 있고 클라이언트(useSearchParams)에서 읽는다
  return (
    <Suspense fallback={<Splash />}>
      <RecommendView />
    </Suspense>
  );
}
