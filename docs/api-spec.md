# [계약 2] 백엔드 API (초안, 팀 합의 필요)

- 프레임워크: FastAPI. 자동 문서: `/docs`.
- CORS: `http://localhost:3000`만 허용.
- 데이터 로딩 순서: `PLACES_PATH` 환경변수 → `data/processed/places_scored.csv` → `backend/sample/places_scored.sample.csv`(폴백, 로그 출력).
- 거리는 haversine(m). 응답 항목 = [result-schema.md](result-schema.md)의 컬럼 + `distance_m`.
- 값이 없는 필드(예: 산책로의 `area_m2`)는 `null`.

## GET /health

`{"status": "ok"}`

## GET /places

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `lat`, `lon` | 36.6010, 127.2960 | 기준 좌표 (세종 조치원읍 중심, 조치원역 부근 근사값). 서울은 서울 좌표를 넘긴다 |
| `radius_m` | 5000 | 반경 필터 (m) |
| `kind` | (전체) | `park` / `trail` |
| `limit` | 50 | 최대 개수 (1~500) |

응답: 장소 배열, `distance_m` 오름차순.

## GET /recommend

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `lat`, `lon`, `radius_m`, `limit` | `/places`와 동일 | |
| `w_tree`, `w_air`, `w_access` | 0.4, 0.3, 0.3 | 0 이상. 서버에서 합이 1이 되도록 정규화. 모두 0이면 400. 기본값은 `analysis/scoring.py`의 `DEFAULT_WEIGHTS` |

응답: `score_total`을 `(w_tree*score_tree + w_air*score_air + w_access*score_access) / 가중치 합`으로 **재계산**하고 내림차순(같으면 `distance_m` 오름차순) 정렬한 장소 배열.

- 계산은 분석과 같은 함수(`analysis.scoring.total_score`)를 쓴다. 결측 항목 점수는 **같은 지역(`region`) 장소**의 중앙값으로 채우므로, 반경 필터 전에 전체 데이터로 계산한다 ([result-schema.md](result-schema.md) "결측 처리").
- 응답의 `region`(`jochiwon`/`seoul`)은 장소의 지역이다. 점수는 지역 안에서 비교하는 값이라, 다른 지역 장소끼리 점수를 비교하지 않는다.
- 데이터 파일에 `region`이 없으면 서버가 좌표로 채운다.
- 가중치를 준 항목에 데이터가 하나도 없으면 400.

## 해석 주의

`tree_density`, `pm10`, `pm25`는 참고 지표다. 가로수와 공기질의 인과를 암시하지 않는다.
