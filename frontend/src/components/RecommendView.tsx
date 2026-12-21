"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import type { Place, Region } from "@/lib/types";
import { ApiError, fetchRecommend } from "@/lib/api";
import { REGION_CENTER, REGION_CENTER_LABEL, REGION_LABEL, KIND_LABEL, airMethodLabel, formatObserved, formatRadius, haversineKm } from "@/lib/format";
import { parseState, toQuery, type ViewState } from "@/lib/query";
import { DEFAULT_WEIGHTS, LEVEL_WEIGHT, allZero, presetOf, sameWeights, type Weights } from "@/lib/weights";
import FilterBar from "./FilterBar";
import KakaoMap from "./KakaoMap";
import PlaceCard, { isAirStale } from "./PlaceCard";
import PlaceDetail from "./PlaceDetail";
import { LoadingList, StatusBox } from "./StatusView";
import WeightPicker from "./WeightPicker";
import { LocateIcon, PinIcon, TreeIcon } from "./icons";
import { useSheet } from "./useSheet";
import s from "./recommend.module.css";

const MOBILE_QUERY = "(max-width: 767px)";
const REGION_MAX_KM = 60; // analysis/scoring.py REGION_MAX_KM 과 같음
const DEBOUNCE_MS = 300;

function useIsMobile(): boolean {
  return useSyncExternalStore(
    (cb) => {
      const mq = window.matchMedia(MOBILE_QUERY);
      mq.addEventListener("change", cb);
      return () => mq.removeEventListener("change", cb);
    },
    () => window.matchMedia(MOBILE_QUERY).matches,
    () => false,
  );
}

interface Result {
  key: string;
  places: Place[];
  error: ApiError | null;
}

export default function RecommendView() {
  const router = useRouter();
  const sp = useSearchParams();
  const query = sp.toString();
  const state = useMemo(() => parseState(new URLSearchParams(query)), [query]);
  const isMobile = useIsMobile();
  const { snap, bodyRef, sheetRef, bodyStyle, toggle: toggleSheet, dragProps } = useSheet();

  const update = useCallback(
    (patch: Partial<ViewState>) => {
      router.replace(`/recommend?${toQuery({ ...state, ...patch })}`, { scroll: false });
    },
    [router, state],
  );

  // ── 데이터 불러오기 ────────────────────────────────
  const zero = allZero(state.weights);
  const requestKey = toQuery(state);
  const [result, setResult] = useState<Result | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (zero) return; // 상태 B: 요청하지 않는다
    const ac = new AbortController();
    const timer = setTimeout(() => {
      fetchRecommend(
        {
          region: state.region,
          kind: state.kind ?? undefined,
          radius_m: state.radius,
          lat: state.lat ?? undefined,
          lon: state.lon ?? undefined,
          w_tree: LEVEL_WEIGHT[state.weights.tree],
          w_air: LEVEL_WEIGHT[state.weights.air],
          w_access: LEVEL_WEIGHT[state.weights.access],
        },
        ac.signal,
      )
        .then((places) => setResult({ key: requestKey, places, error: null }))
        .catch((e: Error) => {
          if (e.name === "AbortError") return;
          const err = e instanceof ApiError ? e : new ApiError("추천을 불러오지 못했어요.", 0);
          setResult((prev) => ({ key: requestKey, places: prev?.places ?? [], error: err }));
        });
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      ac.abort();
    };
    // requestKey 가 state 전체를 담고 있다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey, zero, retry]);

  const loading = !zero && result?.key !== requestKey;
  const places = result?.places ?? [];
  const error = !loading && !zero ? result?.error ?? null : null;
  const ok = !loading && !zero && !error;

  // ── 선택·hover ────────────────────────────────────
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const selected = places.find((p) => p.place_id === selectedId) ?? null;
  const closeDetail = useCallback(() => setSelectedId(null), []);

  // ── 기준 위치 ─────────────────────────────────────
  const usingMyLocation = state.lat != null && state.lon != null;
  const center = usingMyLocation ? { lat: state.lat!, lon: state.lon! } : REGION_CENTER[state.region];
  const [toast, setToast] = useState<string | null>(null);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3500);
    return () => clearTimeout(t);
  }, [toast]);

  const useMyLocation = () => {
    if (!("geolocation" in navigator)) {
      setToast("이 브라우저에서는 위치를 쓸 수 없어요.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const here = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        if (haversineKm(here, REGION_CENTER[state.region]) > REGION_MAX_KM) {
          setToast(`지금 위치가 ${REGION_LABEL[state.region]} 지역 밖이에요. ${REGION_CENTER_LABEL[state.region]}을 기준으로 보여 드려요.`);
          return;
        }
        update({ lat: here.lat, lon: here.lon });
      },
      () => setToast("위치를 가져오지 못했어요. 지역 중심을 기준으로 보여 드려요."),
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60000 },
    );
  };

  const changeRegion = (region: Region) => {
    setSelectedId(null);
    update({ region, lat: null, lon: null });
  };

  // ── 모바일 필터 시트 (적용하기를 눌러야 반영) ───────
  const [draft, setDraft] = useState<ViewState | null>(null);
  const openFilter = () => setDraft(state);
  const applyDraft = () => {
    if (draft) update(draft);
    setDraft(null);
  };

  // ── 대기질 안내 ───────────────────────────────────
  const anyStale = places.some(isAirStale);
  const observedPlace = places.find((p) => p.air_observed_at_kst && !isAirStale(p));
  const observed = formatObserved(observedPlace?.air_observed_at_kst);

  const summary = [presetOf(state.weights) ?? (sameWeights(state.weights, DEFAULT_WEIGHTS) ? "기본" : "직접 설정"), state.kind ? KIND_LABEL[state.kind] : "전체", formatRadius(state.radius)].join(" · ");

  // ── 목록 영역 ─────────────────────────────────────
  let list: React.ReactNode;
  if (zero) {
    list = <StatusBox title="적어도 한 가지는 중요하게 골라 주세요." body="세 조건이 모두 '중요하지 않음'이면 추천할 수 없어요." />;
  } else if (loading && !result) {
    list = <LoadingList />;
  } else if (error) {
    list =
      error.status === 400 || error.status === 422 ? (
        <StatusBox title={error.message} />
      ) : (
        <StatusBox
          title="추천을 불러오지 못했어요."
          body="잠시 뒤 다시 시도해 주세요."
          action="다시 시도"
          onAction={() => setRetry((n) => n + 1)}
        />
      );
  } else if (ok && places.length === 0) {
    list = (
      <StatusBox
        title="이 반경에는 장소가 없어요."
        body="반경을 넓히거나 다른 지역을 골라 보세요."
        action={state.radius < 10000 ? "반경 10 km로 넓히기" : undefined}
        onAction={() => update({ radius: 10000 })}
      />
    );
  } else {
    list = (
      <>
        {anyStale && (
          <p className={s.notice}>최근 3시간 안의 유효 미세먼지 관측이 없는 곳이 있어요 · 그런 곳의 공기 점수는 같은 지역 장소들의 중간값으로 채웠고, 지역 전체에 값이 없으면 공기를 빼고 계산했어요.</p>
        )}
        <ol className={`${s.list} ${loading ? s.dim : ""}`} aria-busy={loading}>
          {places.map((p, i) => (
            <PlaceCard
              key={p.place_id}
              place={p}
              rank={i + 1}
              selected={p.place_id === selectedId}
              hovered={p.place_id === hoveredId}
              onSelect={() => setSelectedId(p.place_id)}
              onHover={(on) => setHoveredId(on ? p.place_id : null)}
            />
          ))}
        </ol>
        <p className={s.footnote}>점수는 같은 지역 안의 상대 비교예요. 공기 값은 최근 관측 여부에 따라 없을 수 있어요.</p>
      </>
    );
  }

  return (
    <div className={s.app}>
      <header className={s.header}>
        <Link href="/" className={s.brand}>
          <TreeIcon size={22} />
          <span>
            <strong>오늘 걷기 좋은 곳</strong>
            <small>가로수·공기·접근성으로 고른 공원·산책로</small>
          </span>
        </Link>
        <div className={s.headerRight}>
          <div className={s.regionToggle} role="group" aria-label="지역">
            {(["seoul", "jochiwon"] as Region[]).map((r) => (
              <button key={r} className="chip" aria-pressed={state.region === r} onClick={() => changeRegion(r)}>
                {REGION_LABEL[r]}
              </button>
            ))}
          </div>
          <div className={s.locChip}>
            <PinIcon size={14} />
            <span className={s.locText}>기준: {usingMyLocation ? "내 위치" : REGION_CENTER_LABEL[state.region]}</span>
            {usingMyLocation ? (
              <button onClick={() => update({ lat: null, lon: null })}>지역 중심으로</button>
            ) : (
              <button onClick={useMyLocation}>
                <LocateIcon size={14} /> 내 위치로
              </button>
            )}
          </div>
        </div>
      </header>

      <div className={s.body} ref={bodyRef} style={bodyStyle}>
        <aside className={s.panel} ref={sheetRef}>
          {!isMobile && (
            <>
              <WeightPicker value={state.weights} onChange={(w: Weights) => update({ weights: w })} invalid={zero} />
              <FilterBar
                kind={state.kind}
                radius={state.radius}
                onKind={(kind) => update({ kind })}
                onRadius={(radius) => update({ radius })}
              />
            </>
          )}
          <div className={s.listHead} {...(isMobile ? dragProps : {})}>
            {isMobile && (
              <button
                className={s.sheetHandle}
                aria-label={snap === "half" ? "목록 내리기" : snap === "peek" ? "목록 올리기" : "목록 반으로 줄이기"}
                aria-expanded={snap !== "peek"}
                aria-controls="place-list"
                onClick={toggleSheet}
              />
            )}
            <h2 className={s.sectionTitle}>
              산책 적합도 높은 순{ok ? ` · ${places.length}곳` : ""}
              {loading && result && <span className={s.spinner} aria-label="불러오는 중" />}
            </h2>
            {isMobile && (
              <button className={`chip ${s.summaryChip}`} onClick={openFilter}>
                ⚙ {summary}
              </button>
            )}
          </div>
          <div className={s.listBody} id="place-list" inert={isMobile && snap === "peek"}>
            {list}
          </div>
        </aside>

        <div className={s.mapArea}>
          <KakaoMap
            center={center}
            radius={state.radius}
            places={zero ? [] : places}
            selectedId={selectedId}
            hoveredId={hoveredId}
            onSelect={setSelectedId}
            onHover={setHoveredId}
          />
          <p className={s.airNotice}>
            <strong>미세먼지</strong>
            {observed ? ` · ${observed} 관측` : ""}
            {observedPlace?.air_method ? ` (${airMethodLabel(observedPlace.air_method)})` : ""} — 측정소 값으로 추정해 실제와 다를 수 있어요.
          </p>
          {selected && <PlaceDetail place={selected} weights={state.weights} onClose={closeDetail} />}
        </div>
      </div>

      {draft && (
        <div className={s.sheetBackdrop} onClick={() => setDraft(null)}>
          <div className={s.sheet} role="dialog" aria-modal="true" aria-label="조건 변경" onClick={(e) => e.stopPropagation()}>
            <div className={s.grabber} />
            <WeightPicker value={draft.weights} onChange={(w) => setDraft({ ...draft, weights: w })} invalid={allZero(draft.weights)} />
            <FilterBar
              kind={draft.kind}
              radius={draft.radius}
              onKind={(kind) => setDraft({ ...draft, kind })}
              onRadius={(radius) => setDraft({ ...draft, radius })}
            />
            <div className={s.sheetActions}>
              <button
                className="btn-secondary"
                onClick={() => setDraft({ ...draft, weights: DEFAULT_WEIGHTS, kind: null, radius: 5000 })}
              >
                초기화
              </button>
              <button className="btn-primary" onClick={applyDraft}>
                적용하기
              </button>
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div className={s.toast} role="status">
          {toast}
        </div>
      )}
    </div>
  );
}
