"use client";

import type { Place } from "@/lib/types";
import { KIND_LABEL, formatDistance } from "@/lib/format";
import { TIER_COLOR, TIER_LABEL, TIER_SHORT, pct, tierOf } from "@/lib/tier";
import { FACTOR_ICON } from "./icons";
import s from "./recommend.module.css";

export function isAirStale(p: Place): boolean {
  return p.pm10 == null && p.pm25 == null && !!p.air_method && p.air_method.includes("3시간");
}

function Dot({ factor, score, label }: { factor: "tree" | "air" | "access"; score: number | null; label: string }) {
  const Icon = FACTOR_ICON[factor];
  const t = tierOf(score);
  return (
    <span className={s.dotItem} title={`${label}: ${TIER_SHORT[t]}`}>
      <Icon size={16} />
      {t === "none" ? (
        <span className={s.dash} aria-hidden="true">
          –
        </span>
      ) : (
        <span className={s.dot} style={{ background: TIER_COLOR[t] }} aria-hidden="true" />
      )}
      <span className="sr-only">
        {label} {TIER_SHORT[t]}
      </span>
    </span>
  );
}

export default function PlaceCard({
  place,
  rank,
  selected,
  hovered,
  onSelect,
  onHover,
}: {
  place: Place;
  rank: number;
  selected: boolean;
  hovered: boolean;
  onSelect: () => void;
  onHover: (on: boolean) => void;
}) {
  const t = tierOf(place.score_total);
  const p = pct(place.score_total);
  return (
    <li>
      <button
        className={`${s.card} ${selected ? s.cardSelected : ""} ${hovered ? s.cardHovered : ""}`}
        onClick={onSelect}
        onMouseEnter={() => onHover(true)}
        onMouseLeave={() => onHover(false)}
        onFocus={() => onHover(true)}
        onBlur={() => onHover(false)}
        aria-pressed={selected}
      >
        <div className={s.cardScore} data-tier={t}>
          <span className={s.rank} aria-label={`${rank}위`}>
            {rank}
          </span>
          <strong>{p == null ? "–" : `${p}%`}</strong>
          <span className={s.tierLabel}>{TIER_LABEL[t]}</span>
        </div>
        <div className={s.cardBody}>
          <h3 className={s.cardName}>{place.name}</h3>
          <p className={s.cardMeta}>
            {KIND_LABEL[place.kind] ?? place.kind}
            {place.district ? ` · ${place.district}` : ""} · {formatDistance(place.distance_m)}
          </p>
          <div className={s.dots}>
            <Dot factor="tree" score={place.score_tree} label="가로수" />
            <Dot factor="air" score={place.score_air} label="공기" />
            <Dot factor="access" score={place.score_access} label="접근성" />
          </div>
          <span className={s.more}>추천 근거 보기 ›</span>
        </div>
      </button>
    </li>
  );
}
