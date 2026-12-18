// URL 쿼리 ↔ 화면 상태. 새로고침·공유해도 같은 화면이 나오게 한다.
import type { Kind, Region } from "./types";
import { DEFAULT_WEIGHTS, toLevel, type Weights } from "./weights";

export const RADIUS_OPTIONS = [1000, 3000, 5000, 10000];
export const DEFAULT_RADIUS = 5000;

export interface ViewState {
  region: Region;
  kind: Kind | null;
  radius: number;
  weights: Weights;
  lat: number | null;
  lon: number | null;
}

export function parseState(sp: URLSearchParams): ViewState {
  const region: Region = sp.get("region") === "seoul" ? "seoul" : "jochiwon";
  const k = sp.get("kind");
  const kind: Kind | null = k === "park" || k === "trail" ? k : null;
  const r = Number(sp.get("radius"));
  const radius = RADIUS_OPTIONS.includes(r) ? r : DEFAULT_RADIUS;
  const lat = Number(sp.get("lat"));
  const lon = Number(sp.get("lon"));
  const hasCoords = sp.has("lat") && sp.has("lon") && Number.isFinite(lat) && Number.isFinite(lon);
  return {
    region,
    kind,
    radius,
    weights: {
      tree: toLevel(sp.get("tree"), DEFAULT_WEIGHTS.tree),
      air: toLevel(sp.get("air"), DEFAULT_WEIGHTS.air),
      access: toLevel(sp.get("access"), DEFAULT_WEIGHTS.access),
    },
    lat: hasCoords ? lat : null,
    lon: hasCoords ? lon : null,
  };
}

export function toQuery(s: ViewState): string {
  const qs = new URLSearchParams();
  qs.set("region", s.region);
  if (s.kind) qs.set("kind", s.kind);
  qs.set("radius", String(s.radius));
  qs.set("tree", String(s.weights.tree));
  qs.set("air", String(s.weights.air));
  qs.set("access", String(s.weights.access));
  if (s.lat != null && s.lon != null) {
    qs.set("lat", s.lat.toFixed(5));
    qs.set("lon", s.lon.toFixed(5));
  }
  return qs.toString();
}
