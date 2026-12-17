// 가중치 3단계 버튼 ↔ API 숫자. 서버가 합을 1로 정규화하므로 합을 맞출 필요가 없다. [팀 확인]

export type Level = 0 | 1 | 2;
export type FactorKey = "tree" | "air" | "access";
export type Weights = Record<FactorKey, Level>;

export const LEVELS: { value: Level; label: string }[] = [
  { value: 0, label: "중요하지 않음" },
  { value: 1, label: "보통" },
  { value: 2, label: "매우 중요" },
];

/** 단계 → API 가중치 값 */
export const LEVEL_WEIGHT: Record<Level, number> = { 0: 0, 1: 1, 2: 2 };

/** 백엔드 기본값(0.4/0.3/0.3)에 가장 가까운 조합 */
export const DEFAULT_WEIGHTS: Weights = { tree: 2, air: 1, access: 1 };

export const PRESETS: { id: string; label: string; weights: Weights }[] = [
  { id: "balance", label: "균형", weights: { tree: 1, air: 1, access: 1 } },
  { id: "tree", label: "가로수 많은 곳", weights: { tree: 2, air: 0, access: 1 } },
  { id: "air", label: "공기 좋은 곳", weights: { tree: 0, air: 2, access: 1 } },
  { id: "access", label: "가기 편한 곳", weights: { tree: 1, air: 0, access: 2 } },
];

export function allZero(w: Weights): boolean {
  return w.tree === 0 && w.air === 0 && w.access === 0;
}

export function sameWeights(a: Weights, b: Weights): boolean {
  return a.tree === b.tree && a.air === b.air && a.access === b.access;
}

export function presetOf(w: Weights): string | null {
  const p = PRESETS.find((p) => sameWeights(p.weights, w));
  return p ? p.label : null;
}

export function toLevel(v: string | null, fallback: Level): Level {
  return v === "0" || v === "1" || v === "2" ? (Number(v) as Level) : fallback;
}
