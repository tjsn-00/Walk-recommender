# 서울·조치원 공간 및 대기질 분석

팀 저장소 루트에서 실행합니다. 기존 조치원 분석과 구분하기 위해 이 모듈은 `analysis/ab`에 둡니다. 추천 점수는 장소별 분석 결과에 `place_id`를 기준으로 버스정류장 거리를 결합한 뒤 계산합니다. 기존 웹 서버와 점수 계산 코드는 변경하지 않습니다.

## 데이터 없이 테스트

Python 3.11 이상에서 아래 명령을 실행합니다. 테스트는 임시 SQLite DB를 사용합니다.

```sh
python -m pip install -r analysis/ab/requirements.txt
python -m unittest analysis.ab.test_analysis_service
```

## 장소별 입력 생성

`walk-analysis/data/ab/analysis.sqlite3`의 사본을 팀 프로젝트의 `data/ab/analysis.sqlite3`에 둡니다. 기존 파일이 있으면 덮어쓰기 전에 백업하세요. 분석 DB에는 후보지, 등록 가로수와 측정소 자료가 들어 있습니다. 실제 데이터 파일과 인증키는 커밋하지 않습니다.

백업 시점 자료만 재현할 때는 아래 명령을 실행합니다.

```sh
python -m analysis.ab.export --at 2026-12-06T00:00:00+09:00
```

결과는 `data/interim/places_spatial_air_20261206_0000+0900.csv`입니다. 시점을 지정하지 않으면 현재 시각 기준으로 최근 3개 정시의 관측만 사용합니다. 유효한 측정이 부족한 장소가 있으면 이전 CSV를 유지합니다.

에어코리아 대기오염정보와 측정소정보 권한이 있는 사용자는 아래 명령으로 관측을 새로 수집할 수 있습니다. 실행 후 숨김 입력창에서 본인 인증키를 입력합니다. 계속 수집하려면 명령 끝에 `--watch`를 추가하세요.

```sh
python -m analysis.ab.collect
```

정상 수집 후에는 `data/interim/places_spatial_air.csv`에 13개 열을 저장합니다. 이 파일은 점수 계산 전 입력이므로 API가 요구하는 `places_scored.csv`와 구분합니다. 장소 ID로 `bus_stop_m`을 결합한 후 팀의 `analysis.scoring`을 사용합니다.

## 데이터 해석

- 면적은 ㎡, 밀도는 등록점/ha, PM10과 PM2.5는 µg/m³입니다. 공간 정보의 좌표계는 경위도 EPSG:4326과 평면 EPSG:5186입니다.
- 공원은 같은 면적 원의 바깥 300m 띠를 집계합니다. 면적이 불확실하거나 반경이 2km보다 크면 빈칸을 유지합니다. 산책로 출발점 수치를 전 구간에 대입하지 않습니다.
- 서울은 항목별 가까운 유효 측정소 최대 3곳, 최소 2곳을 거리 제곱의 역수로 가중합니다. 조치원은 조치원읍 측정소의 공통값입니다. 공원 내부의 직접 측정값과는 차이가 날 수 있습니다.
- `air_observed_at_kst`는 한국시간, `air_method`는 공간 추정 방식입니다. 1시간 및 3시간 예측의 기준 모델은 최근 관측값 유지입니다.

## 12월 6일 백업 검증

기준일의 분석 자료와 [서울시 주요 공원현황 2026 하반기](https://data.seoul.go.kr/dataList/OA-394/S/1/datasetView.do) 파일을 사용합니다. 분석 폴더가 저장소와 나란히 있고 엑셀 파일을 `data/raw/parks2026.xlsx`로 둔 경우 다음 명령을 실행합니다.

```sh
python -m analysis.ab.audit_snapshot ../walk-analysis data/raw/parks2026.xlsx
```

지정한 판본과 저장된 결과가 일치하는지 검사한 뒤 `data/interim/audit_20261206`에 검증표 6개를 저장합니다. 측정소별 유효 시간, 시간대별 농도, 측정소를 차례로 제외한 공간 보간 오차, 예측 오차, 가로수 결측 사유와 순위 변화를 다룹니다. 이 검증에는 저장소의 `analysis/scoring.py`가 필요합니다. 최적화 옵션으로 파이썬 검증문을 비활성화하지 마세요.

## 구성 및 범위

`parks.py`와 `seoul_tree_check.py`는 서울 공원과 가로수 엑셀을 읽습니다. `manage.py`는 서울 가로수 적재 및 SQLite에서 빈 PostGIS 테이블로의 이전을 지원합니다. 원자료를 다시 적재하는 명령은 기존 행을 교체할 수 있으므로 별도 DB에서 진행합니다. PostGIS는 선택 사항이며 별도 서버, PostGIS 확장과 psycopg 3이 필요합니다. 기본 검증은 로컬 SQLite에서 수행했습니다. 자료별 판본과 출처는 [sources.md](sources.md)를 참고하세요.
