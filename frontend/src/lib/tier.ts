// 점수(0~1) → 등급·색·라벨. 기준값은 여기서만 바꾼다. [팀 확인]
// 점수는 지역 안의 상대 비교라 '위험'처럼 보이는 빨강은 쓰지 않는다.

export type Tier = "good" | "mid" | "low" | "none";

export const TIER_GOOD = 0.7;
export const TIER_MID = 0.4;

export function tierOf(score: number | null | undefined): Tier {
  if (score == null || Number.isNaN(score)) return "none";
  if (score >= TIER_GOOD) return "good";
  if (score >= TIER_MID) return "mid";
  return "low";
}

export const TIER_LABEL: Record<Tier, string> = {
  good: "걷기 좋아요",
  mid: "괜찮아요",
  low: "조금 아쉬워요",
  none: "정보 없음",
};

/** 항목(가로수·공기·접근성) 점수용 짧은 라벨 */
export const TIER_SHORT: Record<Tier, string> = {
  good: "좋음",
  mid: "보통",
  low: "낮음",
  none: "정보 없음",
};

export const TIER_COLOR: Record<Tier, string> = {
  good: "var(--tier-good)",
  mid: "var(--tier-mid)",
  low: "var(--tier-low)",
  none: "transparent",
};

export function pct(score: number | null | undefined): number | null {
  return score == null || Number.isNaN(score) ? null : Math.round(score * 100);
}
