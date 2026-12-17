"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import type { Region } from "@/lib/types";
import { REGION_LABEL } from "@/lib/format";
import styles from "@/app/start.module.css";

export default function StartForm() {
  const router = useRouter();
  const [region, setRegion] = useState<Region>("jochiwon");
  return (
    <section className={styles.block} aria-labelledby="where">
      <h2 id="where">어디에서 걸을까요?</h2>
      <div className={styles.regions} role="group" aria-labelledby="where">
        {(["seoul", "jochiwon"] as Region[]).map((r) => (
          <button key={r} className={styles.region} aria-pressed={region === r} onClick={() => setRegion(r)}>
            {REGION_LABEL[r]}
          </button>
        ))}
      </div>
      <button className={`btn-primary ${styles.cta}`} onClick={() => router.push(`/recommend?region=${region}`)}>
        산책로 찾으러 가기 →
      </button>
    </section>
  );
}
