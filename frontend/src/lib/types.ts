/** 백엔드 응답의 장소 한 건. 계약: docs/result-schema.md + distance_m */
export type Place = {
  place_id: string;
  name: string;
  kind: "park" | "trail";
  district: string | null;
  lat: number;
  lon: number;
  area_m2: number | null;
  tree_density: number | null;
  pm10: number | null;
  pm25: number | null;
  bus_stop_m: number | null;
  score_tree: number | null;
  score_air: number | null;
  score_access: number | null;
  score_total: number | null;
  distance_m: number;
};

export type Weights = { tree: number; air: number; access: number };

export type RecommendQuery = {
  lat: number;
  lon: number;
  radiusM: number;
  weights: Weights;
  limit?: number;
};
