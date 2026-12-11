# [계약 1] 분석 결과 파일 스키마

> 아래 "지표 정의"는 2026-12-11 팀 합의로 확정했다. 바꾸려면 팀과 다시 정한다.

파일: `data/processed/places_scored.csv` (git 제외). 분석(A·C)이 만들고 백엔드가 읽는다.

| 컬럼 | 타입 | 만드는 사람 | 설명 |
|---|---|---|---|
| `place_id` | str | A | 고유 ID |
| `name` | str | A | 장소 이름 |
| `kind` | str | A | `park` 또는 `trail` |
| `district` | str | A | 행정구역 (세종은 자치구가 없어 읍·면·동 단위, 서울은 자치구) |
| `region` | str | A | 지역 구분 ID: `jochiwon`(세종 조치원), `seoul`(서울). 점수를 이 값별로 따로 계산한다. 비어 있으면 C가 좌표로 채운다 (가장 가까운 지역 중심에서 60 km 안) |
| `lat`, `lon` | float | A | WGS84 좌표 (공원은 중심점, 산책로는 대표점) |
| `area_m2` | float | A | 면적 (공원). 산책로는 비워도 됨 |
| `tree_density` | float | A | 주변 가로수 밀도, 그루/ha (정의는 아래 "지표 정의") |
| `pm10`, `pm25` | float | A | 추정 미세먼지 (단위 ㎍/㎥). 측정소 점 기반 추정이므로 불확실성 있음. 집계 기간은 A가 기록 |
| `bus_stop_m` | float | C | 가장 가까운 버스정류장까지 직선거리 (m) |
| `score_tree`, `score_air`, `score_access` | float | C | 0~1 항목 점수 (높을수록 좋음) |
| `score_total` | float | C | 가중 합산 점수 (0~1) |
| `air_observed_at_kst`, `air_method` | str | A | (선택) 대기질 관측 시각(한국시간)과 추정 방식. 입력에 있으면 C가 결과 끝에 그대로 붙인다. 백엔드는 관측 후 3시간이 지나면 미세먼지 값과 `score_air`를 비운다 |

## 지표 정의 (C가 정하고 갱신)

구현: `analysis/scoring.py`. 숫자를 바꾸면 이 표와 코드 상단 상수를 함께 고친다.

| 항목 | 정의 | 상태 |
|---|---|---|
| `tree_density` | 장소 **경계 바깥 300 m 띠** 안의 가로수 그루 수 ÷ 띠 면적(ha). 경계는 면적을 같은 넓이의 원으로 근사한다: `r_p = √(area_m2 / π)`, 띠 = 반경 `r_p` ~ `r_p + 300` m 고리. 면적이 없는 곳(산책로 등)은 `r_p = 0`, 즉 대표점 반경 300 m 원 | 확정 |
| `score_tree` | `tree_density`를 **지역(`region`)별로** 견고한 min-max 정규화. 상자그림 수염(Q1 − 1.5·IQR ~ Q3 + 1.5·IQR) 밖의 극단값은 수염 끝 값으로 맞춘 뒤 0~1. 클수록 1 | 확정 |
| `score_air` | **절대 기준** 사용 (환경부 미세먼지 예보 등급). PM2.5는 15(좋음 상한)→1, 75(나쁨 상한)→0 선형. PM10은 30→1, 150→0 선형. 두 값 중 **낮은 쪽**을 쓴다 (한쪽만 있으면 그 값) | 확정 |
| `score_access` | `bus_stop_m`을 **지역별로** 견고한 min-max 정규화. 가까울수록 1 | 확정 |
| `score_total` | 가중 평균 `(w_tree·tree + w_air·air + w_access·access) / (w_tree + w_air + w_access)`. 기본 가중치 0.4 / 0.3 / 0.3 | 확정 |
| 결측 처리 | 항목 점수가 비면 **같은 지역 장소들의 그 항목 중앙값**으로 채워 계산한다(출력 CSV의 항목 점수는 비운 채로 둔다). 어떤 지역에서 한 항목이 전부 비어 있으면, 그 지역 장소들은 그 항목을 빼고 남은 가중치로 다시 정규화한다. 가중치를 준 항목이 모두 빈 장소는 총점도 비운다 | 확정 |
| 지역 구분 | 가로수·접근성 정규화와 결측 채우기는 지역 안에서만 한다. 미세먼지는 절대 기준이라 지역과 상관없이 같은 식 | 확정 |

### 이렇게 정한 이유

- **띠(고리) 방식**: 가로수는 도로변 나무라 큰 공원 안쪽에는 거의 없다. 중심점 기준 원으로 세면 원이 공원 안에 갇혀 큰 공원일수록 밀도가 낮게 나온다. 경계 바깥을 세야 "찾아가는 길이 얼마나 푸른가"를 공정하게 비교할 수 있다. 300 m는 도보 약 4~5분.
- **견고한 min-max**: 가로수·거리에는 절대 기준이 없어 상대 비교를 쓴다. 보통 min-max는 극단값 하나(아주 외딴 산책로 등)가 나머지 점수를 0 근처로 몰아버린다. 분위수(예: 5%·95%)로 자르는 방법은 장소가 수십 곳뿐이면 극단값이 분위수 자체를 끌고 가서 효과가 없다. 상자그림 수염 기준은 극단값이 없으면 보통 min-max와 같고, 있을 때만 그 값을 수염 끝에 맞춘다. 값이 모두 같으면 0.5.
- **미세먼지만 절대 기준**: 측정소 몇 곳을 보간한 값은 장소 간 차이가 작고 불확실성은 크다. 상대 정규화를 쓰면 1 ㎍/㎥ 차이도 0~1 전체로 부풀려진다. 절대 기준이면 차이가 작을 때 점수 차이도 작게 남는다. 낮은 쪽을 쓰는 건 예보에서 두 물질 등급이 다르면 높은(나쁜) 등급을 따르는 것과 같은 원칙이다.
- **지역별 정규화**: 가로수·접근성은 상대 점수다. 서울과 조치원을 한 번에 정규화하면 서울 도심의 촘촘한 가로수·정류장이 기준이 되어 조치원 장소가 전부 하위로 몰린다. 추천은 반경 안, 즉 같은 지역 안에서 하므로 지역 안에서 비교한다. 다른 지역 사이의 점수는 서로 비교하는 값이 아니다.
- **버스정류장 거리**: 전국 공개 데이터로 구할 수 있고 설명이 쉽다. 사용자 위치에서의 거리는 API의 `radius_m`·`distance_m`이 따로 다룬다.

## 생성 방법

A의 장소 결과(`data/interim/places_spatial_air.csv`, `analysis/ab` export)에 C가 버스정류장 거리를 붙여 점수를 매긴다 (`analysis/merge.py`).

```powershell
# 준비 (한 번): 서울 xlsx 를 읽는 openpyxl, EPSG:5179 변환용 pyproj
.\.venv\Scripts\python.exe -m pip install -r analysis/ab/requirements.txt
# 처음, 정류장 파일이 바뀌었을 때, A가 장소를 추가·삭제했을 때: 정류장 거리를 새로 계산
.\.venv\Scripts\python.exe -m analysis.merge --stops data/raw/bus/서울시버스정류소위치정보20261102.xlsx data/raw/bus/국토교통부_전국_버스정류장_위치정보_20261109.csv
# A가 같은 장소들의 결과(미세먼지 등)를 갱신한 뒤: 저장된 정류장 거리를 그대로 쓰고 점수만 다시 계산
.\.venv\Scripts\python.exe -m analysis.merge
# 실시간: A의 수집(analysis.ab.collect --watch)과 같이 켜 둔다. 장소 결과가 바뀔 때마다 점수를 다시 만든다 (종료 Ctrl+C)
.\.venv\Scripts\python.exe -m analysis.merge --watch --stops data/raw/bus/서울시버스정류소위치정보20261102.xlsx data/raw/bus/국토교통부_전국_버스정류장_위치정보_20261109.csv
```

- openpyxl·pyproj는 `analysis/ab/requirements.txt`에 이미 있는 패키지라 새 의존성은 아니다. `analysis/requirements.txt`에도 넣을지는 팀이 정한다.
- 저장된 정류장 거리에 없는 장소(A가 새로 추가한 장소)는 "정류장 없음"과 따로 "`--stops`로 다시 계산하세요"라고 알려 준다.
- 실시간 운영: 한 PC에서 ① A의 `python -m analysis.ab.collect --watch`(매시 10분 수집, 에어코리아 인증키 필요) ② 위 `--watch` ③ 백엔드를 같이 켜 둔다. `--watch`는 1분마다 `places_spatial_air.csv`가 바뀌었는지 보고 다시 만들며, 백엔드는 바뀐 `places_scored.csv`를 알아서 다시 읽는다. 결과 파일은 임시 파일에 다 쓴 뒤 한 번에 바꿔서 백엔드가 쓰다 만 파일을 읽지 않는다.
- 조치원 전용 `python -m analysis.air --watch`는 조치원 4곳만으로 `places_scored.csv`를 덮어쓰므로 위 실시간 운영과 같이 켜지 않는다.

- 출력은 `data/processed/places_scored.csv`(백엔드가 읽음). 중간 결과로 `data/interim/bus_stop_distance.csv`(장소별 가장 가까운 정류장과 거리), `data/interim/places_features.csv`(점수 계산 입력)를 남긴다.
- 정류장 파일은 csv(UTF-8/CP949)·xlsx 모두 되고, `위도`·`경도` / `X좌표`·`Y좌표` 같은 컬럼명과 EPSG:5179(미터) 좌표를 알아서 맞춘다. 버스를 탈 수 없는 점(이름에 `미정차`·`(가상)`·`가상정류장`, 유형에 `선착장`)은 뺀다. 장소에서 약 4~5 km 안에 정류장이 없으면 `bus_stop_m`을 비우고 알려 준다.
- 입력 검증(필수 컬럼, `place_id` 중복, `kind` 값, 좌표 결측)에 걸리면 에러를 낸다.
- 점수만 다시 계산: `python -m analysis.scoring --input data/interim/places_features.csv`
- `tree_density`(A): `analysis.scoring.tree_band(places["area_m2"])`가 장소별 띠의 안쪽·바깥 반경과 면적(ha)을 준다. 대표점에서 거리 `inner_m < d <= outer_m`인 가로수 수 ÷ `area_ha`

## 샘플 데이터

`backend/sample/places_scored.sample.csv` 는 이 스키마를 따르는 **가짜 데이터**다. 원시 값은 지어낸 것이고, 점수 컬럼은 위 정의로 계산했다. 실제 분석 결과가 아니며 값에 의미가 없다.
