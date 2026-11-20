# data/

이 폴더의 내용은 **git에 올리지 않는다** (이 README와 `.gitkeep`만 커밋).
공공데이터는 출처마다 라이선스(예: 공공누리 유형)가 달라 원본 재배포가 불가할 수 있으므로 원본은 올리지 않는다.

| 폴더 | 용도 |
|---|---|
| `raw/` | 내려받은 원본 (수정 금지) |
| `interim/` | 중간 산출물 |
| `processed/` | 최종 결과. `places_scored.csv` 가 여기에 생성될 예정 (컬럼: `docs/result-schema.md`) |

## 데이터 받는 방법

출처와 링크, 확인 상태는 [`docs/data-sources.md`](../docs/data-sources.md) 참고.
각 담당자가 직접 내려받아 `raw/` 아래에 두고, 파일명·기준일·라이선스를 `docs/data-sources.md`에 갱신한다.
