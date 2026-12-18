# [계약 2] 백엔드 API (초안, 팀 합의 필요)

- 프레임워크: FastAPI. 자동 문서: `/docs`.
- CORS: `CORS_ORIGINS` 환경변수(쉼표로 구분)에 적은 주소만 허용한다. 비우면 `http://localhost:3000`. 브라우저가 백엔드를 직접 부를 때만 필요하다 (예: `CORS_ORIGINS=https://walk.example.com,http://localhost:3000`). 주소 끝의 `/`는 무시한다. 지금 프론트는 `/api/*`를 Next 서버(배포 시 Vercel)가 백엔드로 넘기므로 설정하지 않아도 된다.
- 데이터 로딩 순서: `PLACES_PATH` 환경변수 → `data/processed/places_scored.csv` → `backend/sample/places_scored.sample.csv`(폴백, 로그 출력).
- 거리는 haversine(m). 응답 항목 = [result-schema.md](result-schema.md)의 컬럼 + `distance_m`.
- 값이 없는 필드(예: 산책로의 `area_m2`)는 `null`.

## GET /health

`{"status": "ok", "air": {"live": true, "latest_observed_kst": "2026-12-11T22:00+09:00", "last_error": null}}`

- `air.live`: 인증키가 있어 미세먼지를 실시간으로 받는지. `latest_observed_kst`: 받아 둔 가장 최근 관측 정시. `last_error`: 마지막 조회 실패 이유 (아래 "미세먼지 실시간")

## GET /places

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `lat`, `lon` | (없음) | 기준 좌표. 둘 다 비우면 `region`의 중심, `region`도 없으면 조치원읍 중심(36.6010, 127.2960, 조치원역 부근 근사값). 하나만 주면 400 |
| `radius_m` | 5000 | 반경 필터 (m) |
| `kind` | (전체) | `park` / `trail` |
| `region` | (전체) | `jochiwon` / `seoul`. 다른 값이면 422. 지역 중심은 `analysis/scoring.py`의 `REGION_CENTERS` (조치원역 부근, 서울시청 부근) |
| `limit` | 50 | 최대 개수 (1~500) |

응답: 장소 배열, `distance_m` 오름차순.

## GET /recommend

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `lat`, `lon`, `radius_m`, `kind`, `region`, `limit` | `/places`와 동일 | |
| `w_tree`, `w_air`, `w_access` | 0.4, 0.3, 0.3 | 0 이상. 서버에서 합이 1이 되도록 정규화. 모두 0이면 400. 기본값은 `analysis/scoring.py`의 `DEFAULT_WEIGHTS` |

응답: `score_total`을 `(w_tree*score_tree + w_air*score_air + w_access*score_access) / 가중치 합`으로 **재계산**하고 내림차순(같으면 `distance_m` 오름차순) 정렬한 장소 배열.

- 계산은 분석과 같은 함수(`analysis.scoring.total_score`)를 쓴다. 결측 항목 점수는 **같은 지역(`region`) 장소**의 중앙값으로 채우므로, 반경·종류·지역 필터 전에 전체 데이터로 계산한다 ([result-schema.md](result-schema.md) "결측 처리"). 그래서 필터를 바꿔도 각 장소의 점수는 같다.
- 예: 서울시청 반경 10 km 안의 공원만 추천 → `/recommend?region=seoul&kind=park&radius_m=10000`
- 응답의 `region`(`jochiwon`/`seoul`)은 장소의 지역이다. 점수는 지역 안에서 비교하는 값이라, 다른 지역 장소끼리 점수를 비교하지 않는다.
- 데이터 파일에 `region`이 없으면 서버가 좌표로 채운다.
- 가중치를 준 항목에 데이터가 하나도 없으면 400.

## 미세먼지 실시간

- `backend/.env`에 에어코리아 인증키(`AIRKOREA_SERVICE_KEY`)를 넣으면, `/places`·`/recommend`를 부를 때(웹앱을 열 때) 최신 정시 관측으로 장소별 `pm10`·`pm25`를 다시 추정하고 `score_air`·`score_total`을 다시 계산한다. 키는 공공데이터포털에서 '에어코리아 대기오염정보'와 '에어코리아 측정소정보'를 활용신청해 받는다.
- `air_observed_at_kst`는 쓴 관측 시각, `air_method`는 추정 방식(서울 `idw_power2`, 조치원 `station_common`)이다.
- 추정은 A와 같은 함수(`analysis.ab.metrics.estimate_air`)를 쓴다. 서울은 가까운 유효 측정소 2~3곳을 거리 제곱의 역수로 가중하고, 조치원은 조치원읍 측정소 값을 쓴다. 최근 3개 정시 안에서 가장 최근 값을 쓴다.
- 공공데이터포털 하루 호출 한도 때문에 받은 값은 10분 동안 다시 쓴다(조회 한 번에 서울·세종 2번 호출, 실패하면 1분 뒤 다시 시도). 측정소 좌표는 하루 1번 받는다.
- 측정소 좌표를 못 받으면(예: '측정소정보' 활용신청을 빠뜨림) `/health`의 `last_error`에 남기고 좌표만 1분 뒤 다시 받는다. 그동안 서울은 결과 파일 값을 쓰고, 조치원은 측정소 1곳 값이라 실시간으로 반영된다.
- 인증키가 없거나 조회에 실패하면(응답이 중간에 끊기거나 예상 못 한 오류 포함) 결과 파일 값을 쓴다. 관측 후 3시간이 지난 값은 비운다(`air_method`: "최근 3시간 내 유효 관측 없음").
- 받으러 간 요청 하나는 에어코리아가 느리면 최대 20초쯤 기다릴 수 있다(호출당 5초 × 최대 4번). 다른 요청은 기다리지 않고 받아 둔 값을 쓴다. 프론트는 로딩 표시를 둔다.

## 해석 주의

`tree_density`, `pm10`, `pm25`는 참고 지표다. 가로수와 공기질의 인과를 암시하지 않는다.
