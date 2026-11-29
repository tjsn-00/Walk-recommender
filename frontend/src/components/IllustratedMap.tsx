"use client";

import type { Place } from "@/lib/types";

import styles from "./WalkApp.module.css";

type Props = {
  center: { lat: number; lon: number };
  radiusM: number;
  places: Place[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  note?: string;
};

const M_PER_DEG_LAT = 110_540;

/**
 * 카카오 키가 없을 때 쓰는 그림 지도. 배경은 장식이고, 핀 위치는 기준점에서의 실제 거리 비율을 따른다.
 * 정사각형 무대(반경 x 1.15 가 반 폭)에 놓아 가로·세로 축척이 같다.
 */
export default function IllustratedMap({ center, radiusM, places, selectedId, onSelect, note }: Props) {
  const half = radiusM * 1.15;
  const mPerDegLon = 111_320 * Math.cos((center.lat * Math.PI) / 180);
  const pos = (p: Place) => ({
    left: `${50 + (((p.lon - center.lon) * mPerDegLon) / half) * 50}%`,
    top: `${50 - (((p.lat - center.lat) * M_PER_DEG_LAT) / half) * 50}%`,
  });
  const ring = `${(radiusM / half) * 100}%`;

  return (
    <div className={styles.mapCanvas} role="region" aria-label="지도">
      <svg className={styles.mapArt} viewBox="0 0 1000 860" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <rect width="1000" height="860" fill="#E9EFE3" />
        <g fill="#E0E8D9">
          <rect x="80" y="90" width="170" height="120" rx="10" />
          <rect x="560" y="120" width="190" height="130" rx="10" />
          <rect x="300" y="560" width="160" height="110" rx="10" />
          <rect x="700" y="560" width="200" height="140" rx="10" />
          <rect x="120" y="610" width="130" height="150" rx="10" />
        </g>
        <g fill="#CBE3C0">
          <path d="M330 150c60-30 150-10 170 50s-40 110-110 100-120-60-60-150z" />
          <path d="M180 520c50-40 140-30 160 30s-30 100-100 95-110-70-60-125z" />
          <path d="M620 330c40-25 110-15 125 30s-30 80-85 75-80-70-40-105z" />
          <path d="M760 60c50-20 120 0 125 45s-50 70-100 60-70-80-25-105z" />
        </g>
        <path d="M-40 360C140 300 260 420 420 390S700 250 1040 300" fill="none" stroke="#C3DCE8" strokeWidth="38" strokeLinecap="round" />
        <path d="M-40 360C140 300 260 420 420 390S700 250 1040 300" fill="none" stroke="#D3E6EF" strokeWidth="18" strokeLinecap="round" />
        <g fill="none" strokeLinecap="round">
          <path d="M0 470H1000M500 0V860M0 140L1000 230" stroke="#D5DCCF" strokeWidth="16" />
          <path d="M0 470H1000M500 0V860M0 140L1000 230" stroke="#FFFFFF" strokeWidth="11" />
          <path d="M210 0L300 860M720 0L660 860M0 700L1000 640M520 470L900 860" stroke="#FFFFFF" strokeWidth="5" />
          <path d="M530 0L485 860" stroke="#9AA79E" strokeWidth="3" strokeDasharray="14 10" />
        </g>
      </svg>

      <div className={styles.mapStage}>
        <div className={styles.radiusRing} style={{ width: ring, height: ring }} aria-hidden="true" />
        <div className={styles.here} style={{ left: "50%", top: "50%" }}>
          <span className={styles.hereDot} />
          <span className={styles.hereLabel}>조치원역</span>
        </div>
        {places.map((p, i) => {
          const selected = p.place_id === selectedId;
          return (
            <button
              key={p.place_id}
              type="button"
              className={`${styles.pinWrap}`}
              style={{ ...pos(p), zIndex: selected ? 3 : 2 }}
              onClick={() => onSelect(p.place_id)}
              aria-label={`${i + 1}위 ${p.name}`}
              aria-pressed={selected}
            >
              <span className={`${styles.pin} ${i < 3 ? styles.pinTop : ""} ${selected ? styles.pinSelected : ""}`}>{i + 1}</span>
              {selected && <span className={styles.pinLabel}>{p.name}</span>}
            </button>
          );
        })}
      </div>
      <span className={styles.mapNote}>{note ?? "그림 지도 · 카카오 키를 넣으면 실제 지도로 바뀌어요"}</span>
    </div>
  );
}
