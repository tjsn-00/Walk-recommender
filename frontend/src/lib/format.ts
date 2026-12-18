import type { Kind, Region } from "./types";

export const REGION_LABEL: Record<Region, string> = { seoul: "서울", jochiwon: "세종 조치원" };
export const REGION_CENTER_LABEL: Record<Region, string> = { seoul: "서울시청 부근", jochiwon: "조치원역 부근" };
/** analysis/scoring.py 의 REGION_CENTERS 와 같은 값 */
export const REGION_CENTER: Record<Region, { lat: number; lon: number }> = {
  jochiwon: { lat: 36.601, lon: 127.296 },
  seoul: { lat: 37.5665, lon: 126.978 },
};
export const KIND_LABEL: Record<Kind, string> = { park: "공원", trail: "산책로" };

export function formatDistance(m: number | null | undefined): string {
  if (m == null) return "–";
  if (m < 1000) return `${Math.round(m)} m`;
  return `${(m / 1000).toFixed(1)} km`;
}

export function formatRadius(m: number): string {
  return m >= 1000 ? `${m / 1000} km` : `${m} m`;
}

export function formatNumber(v: number | null | undefined, digits = 1): string {
  if (v == null || Number.isNaN(v)) return "–";
  return Number.isInteger(v) ? String(v) : v.toFixed(digits);
}

/** 환경부 예보 등급 (PM10: 30/80/150, PM2.5: 15/35/75) — 둘 중 나쁜 쪽 */
export function airGrade(pm10: number | null, pm25: number | null): string | null {
  const g10 = pm10 == null ? -1 : pm10 <= 30 ? 0 : pm10 <= 80 ? 1 : pm10 <= 150 ? 2 : 3;
  const g25 = pm25 == null ? -1 : pm25 <= 15 ? 0 : pm25 <= 35 ? 1 : pm25 <= 75 ? 2 : 3;
  const g = Math.max(g10, g25);
  return g < 0 ? null : ["좋음", "보통", "나쁨", "매우 나쁨"][g];
}

/** "2026-12-11 14:00:00" → "12월 11일 14시" */
export function formatObserved(s: string | null | undefined): string | null {
  if (!s) return null;
  const m = /(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(s);
  if (!m) return s;
  const [, , mo, d, h, mi] = m;
  return `${Number(mo)}월 ${Number(d)}일 ${Number(h)}시${mi !== "00" ? ` ${Number(mi)}분` : ""}`;
}

/** air_method → 화면 문구 (analysis/ab/metrics.py 의 추정 방식). 모르는 값은 그대로 보여 준다 */
const AIR_METHOD_LABEL: Record<string, string> = {
  idw_power2: "주변 측정소 2~3곳으로 추정",
  station_common: "조치원읍 측정소 값",
};

export function airMethodLabel(m: string | null | undefined): string | null {
  return m ? (AIR_METHOD_LABEL[m] ?? m) : null;
}

export function haversineKm(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const R = 6371;
  const toRad = (x: number) => (x * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLon = toRad(b.lon - a.lon);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

export function kakaoDirectionsUrl(name: string, lat: number, lon: number): string {
  return `https://map.kakao.com/link/to/${encodeURIComponent(name)},${lat},${lon}`;
}
