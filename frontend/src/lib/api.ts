import type { Place, RecommendParams } from "./types";

// 기본은 같은 주소의 /api (next.config.ts 의 rewrites 가 백엔드로 넘김). 백엔드를 직접 부르려면 NEXT_PUBLIC_API_BASE_URL 에 주소를 넣는다.
export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "/api").replace(/\/$/, "");

/** 사용자에게 보여 줄 수 있는 API 오류. status 0 은 네트워크 오류. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function buildQuery(params: object): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  return qs.toString();
}

async function getJson<T>(path: string, params: object, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}?${buildQuery(params)}`, { signal, cache: "no-store" });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("서버에 연결하지 못했어요.", 0);
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      // FastAPI: 400 은 문자열, 422 는 검증 오류 배열
      detail = typeof body.detail === "string" ? body.detail : "";
    } catch {
      /* 본문 없음 */
    }
    throw new ApiError(detail || `요청이 실패했어요 (${res.status}).`, res.status);
  }
  return (await res.json()) as T;
}

/** GET /recommend — 응답은 서버가 정렬한 순서 그대로 쓴다 (프론트에서 다시 정렬하지 않음). */
export function fetchRecommend(params: RecommendParams, signal?: AbortSignal): Promise<Place[]> {
  const { lat, lon, ...rest } = params;
  // lat·lon 은 둘 다 있을 때만 보낸다 (하나만 보내면 400)
  const coords = lat != null && lon != null ? { lat, lon } : {};
  return getJson<Place[]>("/recommend", { ...rest, ...coords }, signal);
}
