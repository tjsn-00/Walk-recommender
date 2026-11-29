"use client";

import { useEffect, useState, type CSSProperties } from "react";

import { DEFAULT_CENTER, DEFAULT_WEIGHTS, fetchRecommend } from "@/lib/api";
import type { Place, Weights } from "@/lib/types";

import KakaoMap from "./KakaoMap";
import styles from "./WalkApp.module.css";

const RADII = [1000, 3000, 5000];

const ITEMS: { key: keyof Weights; label: string; short: string; color: string; icon: string }[] = [
  { key: "tree", label: "가로수가 많은 곳", short: "가로수", color: "#2F855A", icon: "M5 21c0-9 5-15 15-16-1 10-7 15-16 15M5 21l8-8" },
  { key: "air", label: "공기가 좋은 곳", short: "공기", color: "#3E7CB1", icon: "M3 8h11a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7" },
  { key: "access", label: "가기 편한 곳", short: "접근성", color: "#C47A1E", icon: "M6 17V6a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v11M6 12h12M8 17v2M16 17v2M5 17h14" },
];

const pct = (v: number | null) => (v == null ? "–" : String(Math.round(v * 100)));
const dist = (m: number) => (m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`);
const kindLabel = (k: Place["kind"]) => (k === "park" ? "공원" : "산책로");

function ScoreRing({ value, size, stroke }: { value: number | null; size: number; stroke: number }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(1, value ?? 0));
  return (
    <span className={styles.ring} style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#EAF0E7" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="#2F855A"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${(v * c).toFixed(1)} ${c.toFixed(1)}`}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <span className={styles.ringValue} style={{ fontSize: Math.round(size * 0.3) }}>
        {pct(value)}
      </span>
    </span>
  );
}

function Icon({ d, color, size = 18 }: { d: string; color: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

export default function WalkApp() {
  const [radiusM, setRadiusM] = useState(5000);
  const [weights, setWeights] = useState<Weights>({ ...DEFAULT_WEIGHTS });
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  const sum = weights.tree + weights.air + weights.access;
  const allZero = sum === 0;

  useEffect(() => {
    if (allZero) return;
    const ctrl = new AbortController();
    // 슬라이더를 움직이는 동안 요청이 몰리지 않게 잠깐 기다렸다가 보낸다
    const timer = setTimeout(() => {
      fetchRecommend({ ...DEFAULT_CENTER, radiusM, weights }, ctrl.signal)
        .then((list) => {
          setPlaces(list);
          setError(null);
        })
        .catch((e: Error) => {
          if (e.name !== "AbortError") setError(e.message);
        });
    }, 180);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [radiusM, weights, allZero, retry]);

  const list = places ?? [];
  const selected = list.find((p) => p.place_id === selectedId) ?? list[0] ?? null;
  const selectedRank = selected ? list.indexOf(selected) + 1 : 0;

  return (
    <div className={styles.app}>
      <section className={styles.hero}>
        <div className={styles.heroTop}>
          <div className={styles.brand}>
            <span className={styles.brandMark}>
              <Icon d={ITEMS[0].icon} color="#1E5B3A" size={20} />
            </span>
            <span className={styles.brandName}>Walk Recommender</span>
          </div>
          <span className={styles.demoBadge}>가상 데이터 데모</span>
        </div>
        <div>
          <h1 className={styles.title}>오늘 걷기 좋은 곳</h1>
          <p className={styles.lead}>가로수, 공기, 접근성을 함께 따져 세종 조치원의 공원과 산책로를 추천해요.</p>
        </div>
        <div className={styles.locationBar}>
          <Icon d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21zM12 7a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z" color="#FFFFFF" />
          <span className={styles.locationText}>조치원역 기준</span>
          <div className={styles.segment} role="group" aria-label="반경">
            {RADII.map((r) => (
              <button key={r} type="button" aria-pressed={r === radiusM} className={r === radiusM ? styles.segmentOn : undefined} onClick={() => setRadiusM(r)}>
                {r / 1000}km
              </button>
            ))}
          </div>
        </div>
      </section>

      <div className={styles.mapArea}>
        <div className={styles.mapFrame}>
          <KakaoMap center={DEFAULT_CENTER} radiusM={radiusM} places={list} selectedId={selected?.place_id ?? null} onSelect={setSelectedId} />
          <div className={styles.mapChip}>
            <span className={styles.mapChipDot} />
            반경 {radiusM / 1000}km 안 {list.length}곳
          </div>
        </div>
        {selected && (
          <article className={styles.detail} aria-live="polite">
            <div className={styles.detailHead}>
              <ScoreRing value={selected.score_total} size={72} stroke={7} />
              <div className={styles.detailTitle}>
                <span className={styles.meta}>
                  {selectedRank}위 · {kindLabel(selected.kind)} · {selected.district ?? "–"} · {dist(selected.distance_m)}
                </span>
                <h2>{selected.name}</h2>
              </div>
            </div>
            <div className={styles.tiles}>
              <div className={styles.tileTree}>
                <span>가로수</span>
                <strong>{selected.tree_density ?? "–"}</strong>
                <small>그루/ha</small>
              </div>
              <div className={styles.tileAir}>
                <span>PM2.5 추정</span>
                <strong>{selected.pm25 ?? "–"}</strong>
                <small>㎍/㎥</small>
              </div>
              <div className={styles.tileAccess}>
                <span>버스정류장</span>
                <strong>{selected.bus_stop_m ?? "–"}</strong>
                <small>m</small>
              </div>
            </div>
            <p className={styles.note}>미세먼지는 측정소 값으로 추정한 값이라 실제와 차이가 날 수 있어요. 가로수와 공기질의 인과관계를 뜻하지 않아요.</p>
          </article>
        )}
      </div>

      <section className={styles.controls}>
        <div className={styles.controlsHead}>
          <h2>무엇을 중요하게 볼까요?</h2>
          <button type="button" className={styles.resetBtn} onClick={() => setWeights({ ...DEFAULT_WEIGHTS })}>
            기본값
          </button>
        </div>
        {ITEMS.map((it) => (
          <label key={it.key} className={styles.weightRow}>
            <span className={styles.weightIcon} style={{ background: `${it.color}1F` }}>
              <Icon d={it.icon} color={it.color} />
            </span>
            <span className={styles.weightBody}>
              <span className={styles.weightLabel}>
                <span>{it.label}</span>
                <strong style={{ color: it.color }}>{allZero ? "0%" : `${Math.round((weights[it.key] / sum) * 100)}%`}</strong>
              </span>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={weights[it.key]}
                onChange={(e) => setWeights((w) => ({ ...w, [it.key]: Number(e.target.value) }))}
                className={styles.range}
                style={{ "--c": it.color, "--fill": `${weights[it.key]}%` } as CSSProperties}
              />
            </span>
          </label>
        ))}
        {allZero && <p className={styles.warn}>적어도 한 항목은 0보다 크게 해 주세요.</p>}
      </section>

      <section className={styles.listArea}>
        <div className={styles.listHead}>
          <h2>추천 {list.length}곳</h2>
          <span>산책 적합도 높은 순</span>
        </div>
        {error && (
          <div className={styles.errorCard} role="alert">
            <strong>{error}</strong>
            <span>
              백엔드 서버를 켜 주세요: <code>cd backend</code> 후 <code>uvicorn main:app --reload</code>
            </span>
            <button type="button" onClick={() => setRetry((n) => n + 1)}>
              다시 시도
            </button>
          </div>
        )}
        {!error && places === null && <p className={styles.muted}>불러오는 중…</p>}
        {!error && places !== null && list.length === 0 && <p className={styles.muted}>이 반경에는 장소가 없어요. 반경을 넓혀 보세요.</p>}
        <ol className={styles.list}>
          {list.map((p, i) => (
            <li key={p.place_id}>
              <button
                type="button"
                className={`${styles.card} ${p.place_id === selected?.place_id ? styles.cardOn : ""}`}
                onClick={() => setSelectedId(p.place_id)}
                aria-pressed={p.place_id === selected?.place_id}
              >
                <ScoreRing value={p.score_total} size={56} stroke={5} />
                <span className={styles.cardBody}>
                  <span className={styles.cardTitle}>
                    <span className={i < 3 ? styles.rankTop : styles.rank}>{i + 1}위</span>
                    <span className={styles.cardName}>{p.name}</span>
                  </span>
                  <span className={styles.meta}>
                    {kindLabel(p.kind)} · {p.district ?? "–"} · {dist(p.distance_m)}
                  </span>
                  <span className={styles.chips}>
                    <span className={styles.chipTree}>가로수 {pct(p.score_tree)}</span>
                    <span className={styles.chipAir}>공기 {pct(p.score_air)}</span>
                    <span className={styles.chipAccess}>접근성 {pct(p.score_access)}</span>
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
