// 백엔드 응답 타입. 필드 정의는 docs/result-schema.md, docs/api-spec.md 를 따른다.

export type Region = "jochiwon" | "seoul";
export type Kind = "park" | "trail";

export interface Place {
  place_id: string;
  name: string;
  kind: Kind;
  district: string | null;
  region: Region;
  lat: number;
  lon: number;
  area_m2: number | null;
  tree_density: number | null; // 그루/ha
  pm10: number | null; // ㎍/㎥
  pm25: number | null; // ㎍/㎥
  bus_stop_m: number | null;
  score_tree: number | null; // 0~1
  score_air: number | null;
  score_access: number | null;
  score_total: number | null;
  air_observed_at_kst?: string | null;
  air_method?: string | null;
  distance_m: number;
}

export interface RecommendParams {
  region: Region;
  kind?: Kind;
  radius_m: number;
  lat?: number;
  lon?: number;
  limit?: number;
  w_tree: number;
  w_air: number;
  w_access: number;
}
