# 조치원 가로수와 시간별 대기질

VS Code에서 프로젝트 폴더를 연다. 아래 예시는 Windows PowerShell 기준이다.

## 실행

1. 산림청 가로수 원본을 `data/raw/forest_trees.csv`에 놓고 공간 지표를 한 번 계산한다.

   ```powershell
   .\.venv\Scripts\python.exe -m analysis.spatial
   ```

2. 공공데이터포털에서 한국환경공단 에어코리아 대기오염정보 활용신청을 한다. 인증키를 발급받은 뒤 아래 명령을 실행한다. 터미널의 입력란에 키를 붙여넣고 Enter를 누른다. 입력 중에는 글자가 표시되지 않는다. 운영 환경에서는 환경변수 `AIRKOREA_SERVICE_KEY`도 지원한다. [공식 API 안내](https://www.data.go.kr/data/15073861/openapi.do)

   > 지금은 이 명령을 쓰지 않는다(`--watch` 없이 한 번 조회도 마찬가지). `analysis.air`는 조치원 장소만으로 `data/processed/places_scored.csv`를 덮어써서 서울 장소가 빠진다. 결과 파일은 [result-schema.md](result-schema.md)의 "생성 방법"대로 만들고, 미세먼지 실시간 반영은 백엔드가 한다([api-spec.md](api-spec.md)의 "미세먼지 실시간").

   ```powershell
   .\.venv\Scripts\python.exe -m analysis.air --watch
   ```

   한 번만 조회하려면 `--watch`를 생략한다. 반복 실행은 터미널을 열어 둔 동안 작동하며 Ctrl+C로 종료한다. 한 시간마다 다시 조회하고 실패하면 5분 후 재시도한다. API에서 월간 자료를 받아 한국시간 현재 정시까지 168칸을 고른다. 측정기 점검, 결측, 음수는 빈칸으로 남긴다. 관측 시각이 현재보다 3시간 넘게 오래되면 추천의 대기질 점수를 비운다. 관측값은 확정 전 자료로 이후 정정될 수 있다.

3. 키를 기다리는 동안 격자 모델로 지난 7일의 변화를 확인할 수 있다. 이 명령은 `data/interim/air_week_model.csv`만 갱신한다. CAMS Global 원자료는 약 45km 격자에 3시간 간격이며 API가 시간별로 제공한다. 이 공간 해상도로는 공원 사이의 공기 차이를 판단할 수 없다. 모델 자료 제공은 Copernicus Atmosphere Monitoring Service(CAMS) 및 Open-Meteo이다. [자료 설명과 이용 조건](https://open-meteo.com/en/docs/air-quality-api)

   ```powershell
   .\.venv\Scripts\python.exe -m analysis.air --model
   ```

## 결과 읽기

| 파일 | 용도 |
|---|---|
| data/interim/places_spatial.csv | 장소 식별자, 집계 범위, 등록 가로수 개수와 밀도(그루/ha) |
| data/interim/air_week.csv | 조치원읍 측정소의 한국시간 정시 168칸. 결측 포함 |
| data/interim/air_hour_profile.csv | 0시부터 23시까지 물질별 평균 농도와 표본 수(시간대별 최대 7개) |
| data/interim/air_estimates.csv | 장소별 관측 시각, 사용한 측정소와 추정 방식 |
| data/interim/places_features.csv | 팀 점수 코드 입력. 기존 장소별 버스정류장 거리 보존 |
| data/processed/places_scored.csv | 최신 점수와 대기질 관측 시각. 실행 중인 백엔드는 다음 요청부터 갱신 파일을 읽는다 |

네 장소의 기본 대기질 추정값은 조치원읍 한 측정소를 공유한다. 측정소가 여러 곳인 시간별 CSV(`station,time,lat,lon,pm10,pm25`)는 `--input 파일경로`로 읽을 수 있다. 조치원읍의 최신 유효 관측 시각에 맞춰 같은 시각 자료에 거리 제곱의 역수 가중치를 적용한다. 농도는 ㎍/㎥, 좌표는 WGS84 십진도, 시간은 한국시간 기준이다. 관측 시각·측정소·유효 표본 수를 함께 확인한다. 두 분석 노트북은 공간 집계 결과와 시간대별 평균을 열어 보는 용도다.

## 가로수 집계 범위

산림청 세종 기록 66,908행에서 EPSG:5179 또는 EPSG:5186 좌표와 관리번호를 확인한 50,802행을 사용했다. 공원은 등면적 원의 경계 바깥 300m 띠, 조천변 벚꽃길은 조천연꽃공원 주차장 추정 좌표(36.58557, 127.29981) 반경 300m를 집계한다. 공원별 관리번호 수는 362, 434, 92개다. 벚꽃길 출발점의 등록 관리번호는 0개다. 노선 전체의 식생을 알 수 없어 해당 산책로의 추천용 밀도는 결측으로 전달한다. 최종 점수의 결측 처리는 팀의 기존 scoring.py 규칙을 따른다. [산림청 가로수 자료](https://www.data.go.kr/data/15120900/fileData.do) · [전국길관광정보표준데이터](https://www.data.go.kr/data/15017321/standard.do) · [출발지와 좌표 근거](https://ijeongpyo.co.kr/course/gil9bcfb32b27ee)
