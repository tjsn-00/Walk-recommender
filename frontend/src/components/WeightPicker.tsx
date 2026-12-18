"use client";

import { FACTOR_ICON } from "./icons";
import { LEVELS, PRESETS, presetOf, type FactorKey, type Level, type Weights } from "@/lib/weights";
import s from "./recommend.module.css";

const FACTORS: { key: FactorKey; label: string; hint: string }[] = [
  { key: "tree", label: "가로수", hint: "장소 주변 300 m 안 가로수가 얼마나 많은지" },
  { key: "air", label: "공기", hint: "측정소 값으로 추정한 미세먼지" },
  { key: "access", label: "접근성", hint: "가장 가까운 버스정류장까지 거리" },
];

export default function WeightPicker({
  value,
  onChange,
  invalid,
}: {
  value: Weights;
  onChange: (w: Weights) => void;
  invalid?: boolean;
}) {
  const current = presetOf(value);
  return (
    <section className={`${s.section} ${invalid ? s.invalid : ""}`} aria-labelledby="weights-title">
      <h2 id="weights-title" className={s.sectionTitle}>
        무엇을 중요하게 볼까요?
      </h2>
      <div className={s.presets} role="group" aria-label="바로가기">
        {PRESETS.map((p) => (
          <button key={p.id} className="chip" aria-pressed={current === p.label} onClick={() => onChange(p.weights)}>
            {p.label}
          </button>
        ))}
      </div>
      {FACTORS.map(({ key, label, hint }) => {
        const Icon = FACTOR_ICON[key];
        return (
          <div key={key} className={s.factor}>
            <div className={s.factorHead}>
              <Icon size={22} />
              <span className={s.factorLabel}>{label}</span>
              <span className={s.factorHint}>{hint}</span>
            </div>
            <div className={s.segment} role="group" aria-label={`${label} 중요도`}>
              {LEVELS.map((l) => (
                <button
                  key={l.value}
                  aria-pressed={value[key] === l.value}
                  onClick={() => onChange({ ...value, [key]: l.value as Level })}
                >
                  {l.label}
                </button>
              ))}
            </div>
          </div>
        );
      })}
    </section>
  );
}
