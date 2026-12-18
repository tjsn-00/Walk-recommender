<div align="center">

# 🌳 walk-recommender

### 오늘 걷기 좋은 곳, 데이터로 골라 드립니다

**서울·세종 조치원 공원·산책로 추천 웹 서비스**

[![T-SUM](https://img.shields.io/badge/T--SUM-컴소레인저-8B0029.svg)]()
[![Status](https://img.shields.io/badge/status-MVP%20개발중-yellow.svg)]()
[![Region](https://img.shields.io/badge/지역-서울·세종%20조치원읍-2E7D32.svg)]()

[API 명세](docs/api-spec.md) · [결과 스키마](docs/result-schema.md) · [데이터 출처](docs/data-sources.md) · [프로젝트 계획](docs/plan.md)

</div>

---

## 💭 "어디로 걸으러 갈까?"

동네 공원과 산책로는 많지만, 어디가 걷기 좋은지는 직접 가 보기 전엔 알기 어렵습니다.
나무 그늘이 많은지, 오늘 공기는 어떤지, 버스로 가기 편한지 한눈에 비교할 방법이 없습니다.

> **walk-recommender**는 공공데이터로 공원·산책로마다 점수를 매기고,
> 내가 중요하게 여기는 조건에 맞춰 추천 순위를 보여 주는 서비스입니다.

---

## 💡 무엇으로 점수를 매기나요?

<div align="center">

| 🌳 | 🌫️ | 🚌 |
|:--:|:--:|:--:|
| **가로수 밀도** | **미세먼지 추정치** | **접근성** |
| 장소 경계 바깥 300 m 안의<br>가로수 그루/ha | 측정소 기반 보간 추정치를<br>환경부 예보 등급으로 환산 | 가장 가까운<br>버스정류장까지 거리 |

</div>

세 항목을 0~1로 맞춘 뒤 **사용자가 정한 가중치**로 합산합니다. 정의와 근거는 [결과 스키마](docs/result-schema.md)에 있습니다.

---

## ✨ 주요 기능

- 🗺️ **지도에서 한눈에** — 카카오맵 위에 추천 장소를 마커로 표시
- 🎚️ **내 기준대로 추천** — 가로수·공기·접근성 가중치를 바꾸면 순위가 바로 다시 정렬
- 📍 **반경 검색** — 기준 위치에서 원하는 거리 안의 장소만
- 🔍 **추천 근거 보기** _(예정)_ — 장소별 항목 점수와 원래 값
- 🧩 **조건 필터** _(예정)_ — 공원/산책로 등 원하는 조건으로 거르기

---

## 🎯 진행 상황 & 로드맵

| 영역 | 상태 |
|---|---|
| 저장소 구조·API 명세·결과 스키마 | ✅ 초안 완료 (팀 합의 중) |
| 백엔드 API (`/health`, `/places`, `/recommend`) | ✅ 샘플 데이터로 동작 |
| 적합도 지수 산출 (`analysis/scoring.py`) | ✅ 구현 |
| 프론트 추천 목록·카카오맵 | ⏳ 진행 예정 (카카오 JS 키 필요) |
| 공간·대기질 분석 (`spatial.py`, `air.py`) | ⏳ 진행 예정 |
| 실제 서울·세종 데이터 확보 | ⏳ 출처 조사 중 |

```
[MVP] 서울·조치원 공원·산책로 추천  →  추천 근거·조건 필터  →  비 피하기 길찾기 (선택 확장)
```

---

## 🛠️ 기술 스택

<div align="center">

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Kakao Map](https://img.shields.io/badge/Kakao_Map-FFCD00?style=for-the-badge&logo=kakao&logoColor=black)

</div>

---

## 👥 팀 — 컴소레인저

**고려대학교 T-SUM 프로그램** · 멘토 백선우

<div align="center">

| 김준우 | 노현정 | 최현우 | 김서준 |
|:--:|:--:|:--:|:--:|
| A · 공간·대기질 분석 | B · 자료 조사·발표 | C · 적합도 지수·백엔드 | D · 프론트엔드·통합 |
| `spatial.py` `air.py` | `docs/data-sources.md` | `scoring.py` `backend/` | `frontend/` |

</div>

---

## 📚 데이터 출처

공공데이터포털, 에어코리아 등 공공데이터를 사용합니다. 서울시·세종시 데이터의 출처와 이용 조건은 조사 후 확정하며, 상세 목록은 [데이터 출처](docs/data-sources.md)에 있습니다.
원본 데이터는 라이선스에 따라 저장소에 올리지 않습니다.

---

## ⚠️ 해석 주의

- 가로수 밀도와 미세먼지는 **참고 지표**입니다. 가로수가 많아서 공기가 좋다는 식의 인과를 뜻하지 않습니다.
- 미세먼지는 장소에서 직접 잰 값이 아니라 **측정소 기반 추정치**라서 불확실성이 있습니다.
- 지금 화면과 API의 장소 데이터는 **가짜 샘플**입니다.

---

## 🧑‍💻 개발 가이드

<details>
<summary><b>🚀 실행 방법</b></summary>

<br>

Python 가상환경은 **루트의 `.venv` 하나를 공유**합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

- API: `http://localhost:8000/health`, `/places`, `/recommend` (자동 문서 `/docs`)
- 분석 결과 파일이 없으면 `backend/sample/places_scored.sample.csv`(**가짜 데이터**)로 폴백합니다.
- 분석용 패키지: `.\.venv\Scripts\python.exe -m pip install -r analysis/requirements.txt`
- 점수 계산: `.\.venv\Scripts\python.exe -m analysis.scoring --input <장소 특성 CSV>`
- 테스트 (루트에서): `.\.venv\Scripts\python.exe -m unittest discover -s tests`

프론트엔드 (백엔드를 먼저 켜 둘 것):

```powershell
cd frontend
npm install
npm run dev
```

카카오 지도는 `frontend/.env.local`에 `NEXT_PUBLIC_KAKAO_JS_KEY`를 넣고, 카카오 개발자 콘솔 Web 플랫폼에 `http://localhost:3000`을 등록하면 표시됩니다. 키가 없으면 안내 문구만 보입니다 (`frontend/.env.local.example` 참고).

프론트는 백엔드를 같은 주소의 `/api/*`로 부르고, Next 서버가 `BACKEND_URL`(기본 `http://127.0.0.1:8000`)로 넘깁니다. 그래서 백엔드 CORS 설정 없이 동작하고, 외부에 열 때도 프론트 주소 하나만 열면 됩니다. `BACKEND_URL`은 `npm run build` 때 정해지므로 배포할 때는 build 전에 설정합니다(`npm run dev`는 실행할 때마다 읽음).

</details>

<details>
<summary><b>📁 폴더 구조</b></summary>

<br>

```
docs/       plan, data-sources, result-schema(계약 1), api-spec(계약 2)
data/       git 제외 (README·.gitkeep만 커밋)
analysis/   spatial.py·air.py(A) — 함수 스텁 / scoring.py(C) — 구현됨 / notebooks/
backend/    FastAPI (main.py, sample/ 가짜 샘플 CSV)
tests/      unittest (scoring, backend)
frontend/   Next.js (TypeScript, App Router) — 추천 목록 + 카카오맵
```

</details>

<details>
<summary><b>🤝 역할별 담당 파일 · 협업 규칙</b></summary>

<br>

| 역할 | 하는 일 | 담당 파일 |
|---|---|---|
| A. 공간·대기질 분석 (김준우) | 공원·산책로 수집·정제, 장소 기본 테이블, 가로수 밀도(`tree_density`), 서울·세종 측정소 기반 `pm10`·`pm25` 보간과 불확실성 표기 | `analysis/spatial.py`, `analysis/air.py`, `analysis/notebooks/a_*`, `analysis/notebooks/b_*` |
| B. 자료 조사·발표 (노현정) | 공공데이터 출처·제공 범위·이용 조건(라이선스) 조사와 기록, README 출처 표기, 경진대회 발표 자료 | `docs/data-sources.md`, `docs/plan.md` |
| C. 적합도 지수·백엔드 (최현우) | 접근성(`bus_stop_m`), 정규화·가중치, 민감도 분석, 산출물 병합(`places_scored.csv`), 결측·범위 검증, **백엔드 API** | `analysis/scoring.py`, `analysis/notebooks/c_*`, `backend/`, `tests/`, `docs/result-schema.md`, `docs/api-spec.md` |
| D. 프론트·통합 (김서준) | 화면, 카카오맵 연동, 백엔드 API 호출, 전체 기능 통합, 루트 설정 | `frontend/`, 루트 설정 파일 |

- A의 산출물은 `place_id`를 기준 키로 `data/interim/`에 두고, C가 이 키로 합쳐 `data/interim/places_features.csv`를 만듭니다. 컬럼별 담당은 [결과 스키마](docs/result-schema.md)의 "만드는 사람" 칸을 따릅니다.
- `main` 브랜치는 보호되어 있습니다. 브랜치를 만들어 PR로 올리고, 팀원 1명 승인 후 **squash merge** 합니다.
- 커밋 메시지는 `feat:` `docs:` `chore:` prefix를 씁니다.
- 키: 카카오 REST·공공 API 키는 `backend/.env`에만, 프론트에는 `NEXT_PUBLIC_KAKAO_JS_KEY`(도메인 제한 키)만 둡니다. 키 값은 커밋하지 않습니다.
- 카카오 Local API 응답은 저장하지 않습니다.
- `data/` 원본은 커밋하지 않습니다.
- 포매터: Python은 `ruff format` (아직 미설치, 설치 전 팀 확인).

</details>

<details>
<summary><b>🔧 설치된 버전 · 이후 확장 메모</b></summary>

<br>

**설치된 버전 (2026-11-20 기준)**
Python 3.14.7 · fastapi 0.165.0 · uvicorn 0.54.0 · pandas 3.1.1 · python-dotenv 1.2.4 · Node 24.19.0 · npm 11.17.0 · Next.js (`frontend/package.json` 참고)

**이후 확장 메모** (지금은 구현하지 않음)

| 신호 | 추가할 것 |
|---|---|
| `main.py`가 300줄 초과 | `routers/`로 분리 |
| 같은 분석 코드를 노트북 여러 곳에 복붙 | `analysis/`를 패키지화 |
| CSV가 느리거나 공간 검색이 필요 | PostgreSQL + PostGIS |
| 환경 세팅 때문에 팀원이 막힘 | `docker-compose.yml` |
| PR이 서로 꼬임 | CODEOWNERS, CI |
| 메인 안정화 후 | `extensions/rain-routing/` (비 피하기) |

</details>

---

<div align="center">

### 오늘의 산책, 데이터로 조금 더 가볍게.

**🌳 컴소레인저 · 고려대학교 T-SUM**

</div>

공간·대기질 분석의 실행 방법과 최근 7일 결과 파일은 [조치원 가로수와 시간별 대기질](docs/jochiwon-air.md)에 정리했다.
