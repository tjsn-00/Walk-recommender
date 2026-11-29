# walk-recommender

세종특별자치시(조치원읍 중심)의 기존 **산책로·공원**을 가로수 밀도, 미세먼지 추정치, 접근성으로 점수화해 추천하는 웹앱.

> 현재 상태: **가상 데이터 데모**로 A·B·C·D가 끝까지 이어진다 (원본 → 가로수·미세먼지 → 점수 → API → 지도 화면).
> 실제 공공데이터는 아직 없다. 화면과 샘플의 장소·수치는 모두 `analysis/demo_data.py`가 만든 **가짜**다.
> 가로수·미세먼지는 상관/참고 지표이며, 미세먼지는 측정소 점 기반 추정치다. 인과를 뜻하지 않는다.

## 구조

```
docs/       plan, data-sources, result-schema(계약 1), api-spec(계약 2)
data/       git 제외 (README·.gitkeep만 커밋)
analysis/   spatial.py(A) air.py(B) scoring.py(C) pipeline.py(전체 실행) demo_data.py(가상 데이터) common.py / notebooks/
backend/    FastAPI (main.py, sample/ 가상 데모 결과 CSV)
tests/      unittest (A·B·C, 파이프라인, 백엔드)
frontend/   Next.js 16 (App Router) — 추천 화면, 카카오 키가 없으면 그림 지도
```

## 팀 역할

| 역할 | 담당 |
|---|---|
| A. 공간 데이터 | `analysis/spatial.py`, `analysis/notebooks/a_*` |
| B. 대기질 분석 | `analysis/air.py`, `analysis/notebooks/b_*` |
| C. 적합도 지수·추천 (백엔드 리드) | `analysis/scoring.py`, `analysis/notebooks/c_*`, `backend/`, `docs/result-schema.md`, `docs/api-spec.md` |
| D. 프론트·통합 | `frontend/`, 루트 설정 파일 |

## 가상 데모 한 번에 돌리기

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m analysis.pipeline --demo      # 가상 원본 생성 -> A -> B -> C -> data/processed/places_scored.csv
cd backend; ..\.venv\Scripts\python.exe -m uvicorn main:app --reload   # 터미널 1
cd frontend; npm install; npm run dev                               # 터미널 2 -> http://localhost:3000
```

- 파이프라인 없이 서버만 켜도 `backend/sample/`의 가상 데모 결과로 화면이 뜬다.
- 실제 데이터: `data/raw/<폴더>/`에 `parks.csv`, `trails.csv`(선택), `trees.csv`, `air_measurements.csv`, `bus_stops.csv`를 두고 `python -m analysis.pipeline --raw data/raw/<폴더>`. 공공데이터 한글 컬럼명(위도·경도·공원명 등)도 읽는다 (`docs/data-sources.md`).

## 실행

Python 가상환경은 **루트의 `.venv` 하나를 공유**한다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

- `GET http://localhost:8000/health`, `/places`, `/recommend` (자세한 건 `docs/api-spec.md`, 자동 문서 `/docs`)
- 분석 결과 파일이 없으면 `backend/sample/places_scored.sample.csv`(**가상 데모 데이터**)로 폴백하고 로그에 출력한다.
- 분석용: `.\.venv\Scripts\python.exe -m pip install -r analysis/requirements.txt`
- 전체 실행: `.\.venv\Scripts\python.exe -m analysis.pipeline --raw <원본 폴더>` (점수만: `-m analysis.scoring --input <장소 특성 CSV>`, 자세한 건 `docs/result-schema.md`)
- 테스트 (루트에서, 백엔드 패키지 필요): `.\.venv\Scripts\python.exe -m unittest discover -s tests`

프론트: `cd frontend; npm install; npm run dev`. 카카오 JS 키를 `frontend/.env.local`의 `NEXT_PUBLIC_KAKAO_JS_KEY`에 넣으면 실제 지도, 비우면 그림 지도로 보인다 (`frontend/.env.local.example` 참고). 백엔드가 꺼져 있으면 화면에 켜는 방법을 안내한다.

## 설치된 버전 (2026-11-20 기준)

Python 3.14.7 · fastapi 0.165.0 · uvicorn 0.54.0 · pandas 3.1.1 · python-dotenv 1.2.4 · Node 24.19.0 · npm 11.17.0 · Next.js (`frontend/package.json` 참고)

## 규칙

- 키: 카카오 REST·공공 API 키는 `backend/.env`에만. 프론트에는 `NEXT_PUBLIC_KAKAO_JS_KEY`(도메인 제한 키)만. 커밋 금지.
- 카카오 Local API 응답은 저장하지 않는다.
- `data/` 원본은 커밋하지 않는다. 가로수 데이터는 공공누리 4유형.
- 포매터: Python은 `ruff format` (아직 미설치, 설치 전 팀 확인).
- 커밋 메시지: `feat:` `docs:` `chore:` prefix.

## 출처 표기

공공데이터포털, 에어코리아 등 (상세: `docs/data-sources.md`). 세종시 데이터 출처와 라이선스는 조사 후 확정하며, 결과물 공개 시 정확한 출처 문구를 여기에 채운다.

## 이후 확장 메모 (지금은 구현하지 않음)

| 신호 | 추가할 것 |
|---|---|
| `main.py`가 300줄 초과 | `routers/`로 분리 |
| 같은 분석 코드를 노트북 여러 곳에 복붙 | `analysis/`를 패키지화 |
| CSV가 느리거나 공간 검색이 필요 | PostgreSQL + PostGIS |
| 환경 세팅 때문에 팀원이 막힘 | `docker-compose.yml` |
| PR이 서로 꼬임 | CODEOWNERS, CI |
| 메인 안정화 후 (약 4~5주차) | `extensions/rain-routing/` (비 피하기) |
