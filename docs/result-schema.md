# [계약 1] 분석 결과 파일 스키마 (초안, 팀 합의 필요)

파일: `data/processed/places_scored.csv` (git 제외). 분석(A·B·C)이 만들고 백엔드가 읽는다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `place_id` | str | 고유 ID |
| `name` | str | 장소 이름 |
| `kind` | str | `park` 또는 `trail` |
| `district` | str | 행정구역 (세종은 자치구가 없어 읍·면·동 단위) |
| `lat`, `lon` | float | WGS84 좌표 |
| `area_m2` | float | 면적 (공원). 산책로는 비워도 됨 |
| `tree_density` | float | 주변 가로수 밀도 (정의·반경은 아래 "지표 정의"에 기록) |
| `pm10`, `pm25` | float | 추정 미세먼지 (단위 ㎍/㎥). 측정소 점 기반 추정이므로 불확실성 있음 |
| `score_tree`, `score_air`, `score_access` | float | 0~1 정규화 항목 점수 |
| `score_total` | float | 가중 합산 점수 (0~1) |

## 지표 정의 (C가 정하고 갱신)

| 항목 | 정의 | 상태 |
|---|---|---|
| `tree_density` 반경·단위 | TODO | 미정 |
| 정규화 방식 | TODO | 미정 |
| 가중치 기본값 | 백엔드 임시값 0.4 / 0.3 / 0.3 (tree / air / access) | 미정 |
| `score_access` 정의 | TODO | 미정 |

## 샘플 데이터

`backend/sample/places_scored.sample.csv` 는 이 스키마를 따르는 **가짜 데이터**다. 실제 분석 결과가 아니며 값에 의미가 없다.
