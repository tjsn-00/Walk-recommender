"use client";

import { useEffect, useRef } from "react";
import type { Place } from "@/lib/types";
import {
  KIND_LABEL,
  airGrade,
  airMethodLabel,
  formatDistance,
  formatNumber,
  formatObserved,
  kakaoDirectionsUrl,
} from "@/lib/format";
import { TIER_COLOR, TIER_LABEL, pct, tierOf } from "@/lib/tier";
import { LEVELS, type Weights } from "@/lib/weights";
import { AirIcon, BusIcon, CloseIcon, TreeIcon } from "./icons";
import s from "./recommend.module.css";

function Bar({ score }: { score: number | null }) {
  const p = pct(score);
  const t = tierOf(score);
  return (
    <span className={s.bar}>
      <span className={s.barTrack}>
        <span className={s.barFill} style={{ width: `${p ?? 0}%`, background: TIER_COLOR[t] }} />
      </span>
      <span className={s.barValue}>{p == null ? "정보 없음" : `${p}%`}</span>
    </span>
  );
}

export default function PlaceDetail({
  place,
  weights,
  onClose,
}: {
  place: Place;
  weights: Weights;
  onClose: () => void;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [place.place_id, onClose]);

  const t = tierOf(place.score_total);
  const p = pct(place.score_total);
  const grade = airGrade(place.pm10, place.pm25);
  const observed = formatObserved(place.air_observed_at_kst);
  const levelLabel = (v: number) => LEVELS.find((l) => l.value === v)?.label ?? "";

  return (
    <aside className={s.detail} role="dialog" aria-modal="false" aria-labelledby="detail-title">
      <div className={s.detailHead}>
        <div>
          <h2 id="detail-title" className={s.detailName}>
            {place.name}
          </h2>
          <p className={s.cardMeta}>
            {KIND_LABEL[place.kind] ?? place.kind}
            {place.district ? ` · ${place.district}` : ""} · 기준 위치에서 {formatDistance(place.distance_m)}
          </p>
        </div>
        <button ref={closeRef} className={s.iconBtn} onClick={onClose} aria-label="상세 닫기">
          <CloseIcon />
        </button>
      </div>

      <div className={s.detailScroll}>
        <div className={s.totalBox} data-tier={t}>
          <strong>{p == null ? "–" : `${p}%`}</strong>
          <div>
            <p className={s.totalLabel}>{TIER_LABEL[t]}</p>
            <p className={s.totalSub}>
              지금 기준: 가로수 {levelLabel(weights.tree)} · 공기 {levelLabel(weights.air)} · 접근성{" "}
              {levelLabel(weights.access)}
            </p>
          </div>
        </div>

        <section className={s.reason}>
          <div className={s.reasonHead}>
            <TreeIcon size={22} />
            <h3>가로수</h3>
            <Bar score={place.score_tree} />
          </div>
          <p className={s.reasonValue}>
            {place.tree_density == null ? "가로수 정보가 없어요" : `주변 가로수 밀도 ${formatNumber(place.tree_density)} 그루/ha`}
          </p>
          <p className={s.reasonNote}>장소 경계 바깥 300 m 안의 가로수 수를 면적으로 나눈 값이에요. 같은 지역 장소끼리 비교해 점수를 매겨요.</p>
        </section>

        <section className={s.reason}>
          <div className={s.reasonHead}>
            <AirIcon size={22} />
            <h3>공기</h3>
            <Bar score={place.score_air} />
          </div>
          <p className={s.reasonValue}>
            {place.pm10 == null && place.pm25 == null
              ? "최근 미세먼지 값이 없어요"
              : `PM10 ${formatNumber(place.pm10, 0)} · PM2.5 ${formatNumber(place.pm25, 0)} ㎍/㎥${grade ? ` (${grade})` : ""}`}
          </p>
          <p className={s.reasonNote}>
            {observed ? `${observed} 관측` : "관측 시각 정보 없음"}
            {place.air_method ? ` · ${airMethodLabel(place.air_method)}` : ""}. 측정소 값으로 추정해 실제와 다를 수 있어요. 환경부 예보 등급 기준으로 점수를 매겨요.
          </p>
        </section>

        <section className={s.reason}>
          <div className={s.reasonHead}>
            <BusIcon size={22} />
            <h3>접근성</h3>
            <Bar score={place.score_access} />
          </div>
          <p className={s.reasonValue}>
            {place.bus_stop_m == null
              ? "가까운 버스정류장 정보가 없어요"
              : `가장 가까운 버스정류장까지 ${formatDistance(place.bus_stop_m)}`}
          </p>
          <p className={s.reasonNote}>직선거리 기준이에요. 같은 지역 장소끼리 비교해 점수를 매겨요.</p>
        </section>

        <div className={s.caution}>
          <p className={s.cautionTitle}>참고해 주세요</p>
          <p>
            가로수가 많다고 공기가 좋다는 뜻은 아니에요. 가로수·접근성 점수는 같은 지역 안에서 비교한 값이라 다른 지역 장소와
            비교하지 않아요.
          </p>
        </div>
      </div>

      <a
        className={`btn-primary ${s.directions}`}
        href={kakaoDirectionsUrl(place.name, place.lat, place.lon)}
        target="_blank"
        rel="noopener noreferrer"
      >
        카카오맵에서 길찾기 ↗
      </a>
    </aside>
  );
}
