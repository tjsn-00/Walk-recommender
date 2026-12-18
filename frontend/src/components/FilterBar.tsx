"use client";

import type { Kind } from "@/lib/types";
import { formatRadius } from "@/lib/format";
import { RADIUS_OPTIONS } from "@/lib/query";
import s from "./recommend.module.css";

const KINDS: { value: Kind | null; label: string }[] = [
  { value: null, label: "전체" },
  { value: "park", label: "공원" },
  { value: "trail", label: "산책로" },
];

export default function FilterBar({
  kind,
  radius,
  onKind,
  onRadius,
}: {
  kind: Kind | null;
  radius: number;
  onKind: (k: Kind | null) => void;
  onRadius: (r: number) => void;
}) {
  return (
    <section className={`${s.section} ${s.filters}`}>
      <div>
        <h3 className={s.subTitle} id="kind-title">
          종류
        </h3>
        <div className={s.chips} role="group" aria-labelledby="kind-title">
          {KINDS.map((k) => (
            <button key={k.label} className="chip" aria-pressed={kind === k.value} onClick={() => onKind(k.value)}>
              {k.label}
            </button>
          ))}
        </div>
      </div>
      <div>
        <h3 className={s.subTitle} id="radius-title">
          반경
        </h3>
        <div className={s.chips} role="group" aria-labelledby="radius-title">
          {RADIUS_OPTIONS.map((r) => (
            <button key={r} className="chip" aria-pressed={radius === r} onClick={() => onRadius(r)}>
              {formatRadius(r)}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
