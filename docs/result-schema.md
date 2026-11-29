# [계약 1] 분석 결과 파일 스키마 (초안, 팀 합의 필요)

파일: `data/processed/places_scored.csv` (git 제외). 분석(A·B·C)이 만들고 백엔드가 읽는다.

| 컬럼 | 타입 | 만드는 사람 | 설명 |
|---|---|---|---|
| `place_id` | str | A | 고유 ID |
| `name` | str | A | 장소 이름 |
| `kind` | str | A | `park` 또는 `trail` |
| `district` | str | A | 행정구역 (세종은 자치구가 없어 읍·면·동 단위) |
| `lat`, `lon` | float | A | WGS84 좌표 (공원은 중심점, 산책로는 대표점) |
| `area_m2` | float | A | 면적 (공원). 산책로는 비워도 됨 |
| `tree_density` | float | A | 주변 가로수 밀도, 그루/ha (정의는 아래 "지표 정의") |
| `pm10`, `pm25` | float | B | 추정 미세먼지 (단위 ㎍/㎥). 측정소 점 기반 추정이므로 불확실성 있음. 집계 기간은 B가 기록 |
| `bus_stop_m` | float | C | 가장 가까운 버스정류장까지 직선거리 (m) |
| `score_tree`, `score_air`, `score_access` | float | C | 0~1 항목 점수 (높을수록 좋음) |
| `score_total` | float | C | 가중 합산 점수 (0~1) |

## 지표 정의 (C가 정하고 갱신)

구현: `analysis/scoring.py`. 숫자를 바꾸면 이 표와 코드 상단 상수를 함께 고친다.

| 항목 | 정의 | 상태 |
|---|---|---|
| `tree_density` | 장소 **경계 바깥 300 m 띠** 안의 가로수 그루 수 ÷ 띠 면적(ha). 경계는 면적을 같은 넓이의 원으로 근사한다: `r_p = √(area_m2 / π)`, 띠 = 반경 `r_p` ~ `r_p + 300` m 고리. 면적이 없는 곳(산책로 등)은 `r_p = 0`, 즉 대표점 반경 300 m 원 | 제안 |
| `score_tree` | `tree_density`를 **견고한 min-max**로 정규화. 상자그림 수염(Q1 − 1.5·IQR ~ Q3 + 1.5·IQR) 밖의 극단값은 수염 끝 값으로 맞춘 뒤 0~1. 클수록 1 | 제안 |
| `score_air` | **절대 기준** 사용 (환경부 미세먼지 예보 등급). PM2.5는 15(좋음 상한)→1, 75(나쁨 상한)→0 선형. PM10은 30→1, 150→0 선형. 두 값 중 **낮은 쪽**을 쓴다 (한쪽만 있으면 그 값) | 제안 |
| `score_access` | `bus_stop_m`을 견고한 min-max로 정규화. 가까울수록 1 | 제안 |
| `score_total` | 가중 평균 `(w_tree·tree + w_air·air + w_access·access) / (w_tree + w_air + w_access)`. 기본 가중치 0.4 / 0.3 / 0.3 | 제안 |
| 결측 처리 | 항목 점수가 비면 그 항목의 **전체 장소 중앙값**으로 채워 계산한다(출력 CSV의 항목 점수는 비운 채로 둔다). 한 항목이 전부 비어 있으면 그 항목을 빼고 남은 가중치로 다시 정규화한다 | 제안 |

### 이렇게 정한 이유

- **띠(고리) 방식**: 가로수는 도로변 나무라 큰 공원 안쪽에는 거의 없다. 중심점 기준 원으로 세면 원이 공원 안에 갇혀 큰 공원일수록 밀도가 낮게 나온다. 경계 바깥을 세야 "찾아가는 길이 얼마나 푸른가"를 공정하게 비교할 수 있다. 300 m는 도보 약 4~5분.
- **견고한 min-max**: 가로수·거리에는 절대 기준이 없어 상대 비교를 쓴다. 보통 min-max는 극단값 하나(아주 외딴 산책로 등)가 나머지 점수를 0 근처로 몰아버린다. 분위수(예: 5%·95%)로 자르는 방법은 장소가 수십 곳뿐이면 극단값이 분위수 자체를 끌고 가서 효과가 없다. 상자그림 수염 기준은 극단값이 없으면 보통 min-max와 같고, 있을 때만 그 값을 수염 끝에 맞춘다. 값이 모두 같으면 0.5.
- **미세먼지만 절대 기준**: 측정소 몇 곳을 보간한 값은 장소 간 차이가 작고 불확실성은 크다. 상대 정규화를 쓰면 1 ㎍/㎥ 차이도 0~1 전체로 부풀려진다. 절대 기준이면 차이가 작을 때 점수 차이도 작게 남는다. 낮은 쪽을 쓰는 건 예보에서 두 물질 등급이 다르면 높은(나쁜) 등급을 따르는 것과 같은 원칙이다.
- **버스정류장 거리**: 전국 공개 데이터로 구할 수 있고 설명이 쉽다. 사용자 위치에서의 거리는 API의 `radius_m`·`distance_m`이 따로 다룬다.

## 생성 방법

원본 폴더 하나로 A → B → C를 한 번에 돌린다 (`analysis/pipeline.py`):

```powershell
.\.venv\Scripts\python.exe -m analysis.pipeline --raw data/raw/<폴더>   # 실제 데이터
.\.venv\Scripts\python.exe -m analysis.pipeline --demo                 # 가상 데이터를 만들어서
```

- 출력: `data/processed/places_scored.csv`. 중간 결과 `data/interim/places_features.csv`에는 `nearest_station_km`(가장 가까운 측정소 거리, 미세먼지 불확실성 참고용)도 들어 있다.
- 입력 검증(필수 컬럼, `place_id` 중복, `kind` 값, 좌표 결측)에 걸리면 에러를 낸다.
- 단계별 함수:
  - `tree_density`(A): `analysis.spatial.tree_density(places, trees)`. 띠 반경·면적은 `analysis.scoring.tree_band`
  - `pm10`, `pm25`(B): `analysis.air.estimate_pm(places, stations, start, end)`
  - `bus_stop_m`(C): `analysis.scoring.bus_stop_distance_m(places, stops)`
- 점수만 다시 계산: `python -m analysis.scoring --input data/interim/places_features.csv`

## 미세먼지 추정 방법 (B가 정하고 갱신)

| 항목 | 정의 | 상태 |
|---|---|---|
| 집계 기간 | `--start`·`--end`로 지정한 기간(끝 제외)의 시간별 값 평균. 지정하지 않으면 받은 데이터 전체 | 제안 (기간 확정 필요) |
| 유효 측정 기준 | 측정소별로 기간 내 유효 측정이 75% 이상일 때만 평균을 쓴다 (일평균 24시간 중 18시간 관행) | 제안 |
| 보간 | 역거리가중(IDW), 가중치 `1 / 거리²`. 측정소와 1 m 안이면 그 측정소 값 | 제안 |
| 불확실성 | `analysis/notebooks/b_01_air_patterns.ipynb`의 "한 측정소 빼고 맞히기" 평균 절대 오차로 확인 | 제안 |

## 샘플 데이터

`backend/sample/places_scored.sample.csv` 는 `python -m analysis.pipeline --demo --write-sample`로 만든 **가상 데모 데이터**다. 장소·가로수·측정값이 모두 지어낸 것이라 값에 의미가 없다. 점수 정의를 바꾸면 이 명령으로 다시 만든다 (테스트가 확인한다).
