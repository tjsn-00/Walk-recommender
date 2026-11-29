import type { Place, RecommendQuery } from "./types";

/** 백엔드 주소. frontend/.env.local 의 NEXT_PUBLIC_API_BASE_URL (빌드할 때 들어간다) */
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

/** 기준 좌표: 세종 조치원읍 중심 (백엔드 DEFAULT_CENTER 와 같음) */
export const DEFAULT_CENTER = { lat: 36.601, lon: 127.296 } as const;

/** 백엔드 기본 가중치와 같음 (analysis/scoring.py DEFAULT_WEIGHTS) */
export const DEFAULT_WEIGHTS = { tree: 40, air: 30, access: 30 } as const;

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
  }
}

/** GET /recommend — 가중치로 다시 계산한 점수 높은 순 장소 목록 (docs/api-spec.md) */
export async function fetchRecommend(q: RecommendQuery, signal?: AbortSignal): Promise<Place[]> {
  const params = new URLSearchParams({
    lat: String(q.lat),
    lon: String(q.lon),
    radius_m: String(q.radiusM),
    w_tree: String(q.weights.tree),
    w_air: String(q.weights.air),
    w_access: String(q.weights.access),
    limit: String(q.limit ?? 50),
  });
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/recommend?${params}`, { signal });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(`백엔드(${API_BASE_URL})에 연결할 수 없어요.`);
  }
  if (!res.ok) {
    let detail = `요청 실패 (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      // 본문이 JSON 이 아니면 상태 코드만 보여준다
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as Place[];
}
