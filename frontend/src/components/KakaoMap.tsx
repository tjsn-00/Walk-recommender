"use client";

import { useEffect, useRef, useState } from "react";

import { KAKAO_JS_KEY, levelForRadius, loadKakaoMaps, type KakaoMapInstance, type KakaoMaps } from "@/lib/kakao";
import type { Place } from "@/lib/types";

import IllustratedMap from "./IllustratedMap";
import styles from "./WalkApp.module.css";

type Props = {
  center: { lat: number; lon: number };
  radiusM: number;
  places: Place[];
  selectedId: string | null;
  onSelect: (id: string) => void;
};

/** 카카오맵. 키가 없거나 SDK 를 못 불러오면 그림 지도(IllustratedMap)로 대신한다. */
export default function KakaoMap(props: Props) {
  const [failed, setFailed] = useState(!KAKAO_JS_KEY);
  if (failed) return <IllustratedMap {...props} note={KAKAO_JS_KEY ? "카카오맵을 불러오지 못해 그림 지도로 보여줘요" : undefined} />;
  return <RealKakaoMap {...props} onFail={() => setFailed(true)} />;
}

function RealKakaoMap({ center, radiusM, places, selectedId, onSelect, onFail }: Props & { onFail: () => void }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const [api, setApi] = useState<{ maps: KakaoMaps; map: KakaoMapInstance } | null>(null);
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  // 지도 만들기 (한 번)
  useEffect(() => {
    let cancelled = false;
    loadKakaoMaps()
      .then((maps) => {
        if (cancelled || !boxRef.current) return;
        const map = new maps.Map(boxRef.current, {
          center: new maps.LatLng(center.lat, center.lon),
          level: levelForRadius(radiusM),
        });
        setApi({ maps, map });
      })
      .catch(onFail);
    return () => {
      cancelled = true;
    };
    // 처음 한 번만 만든다. 중심·반경 변화는 아래 effect 가 반영한다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 중심·반경 원
  useEffect(() => {
    if (!api) return;
    const { maps, map } = api;
    const c = new maps.LatLng(center.lat, center.lon);
    map.setCenter(c);
    map.setLevel(levelForRadius(radiusM));
    const circle = new maps.Circle({
      center: c,
      radius: radiusM,
      strokeWeight: 2,
      strokeColor: "#2F855A",
      strokeOpacity: 0.7,
      fillColor: "#2F855A",
      fillOpacity: 0.06,
    });
    circle.setMap(map);
    const here = document.createElement("div");
    here.className = styles.hereDot;
    const hereOverlay = new maps.CustomOverlay({ position: c, content: here, zIndex: 1 });
    hereOverlay.setMap(map);
    return () => {
      circle.setMap(null);
      hereOverlay.setMap(null);
    };
  }, [api, center.lat, center.lon, radiusM]);

  // 순위 핀
  useEffect(() => {
    if (!api) return;
    const { maps, map } = api;
    const overlays = places.map((p, i) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = `${styles.pin} ${i < 3 ? styles.pinTop : ""} ${p.place_id === selectedId ? styles.pinSelected : ""}`;
      el.textContent = String(i + 1);
      el.setAttribute("aria-label", `${i + 1}위 ${p.name}`);
      el.addEventListener("click", () => onSelectRef.current(p.place_id));
      const o = new maps.CustomOverlay({
        position: new maps.LatLng(p.lat, p.lon),
        content: el,
        zIndex: p.place_id === selectedId ? 3 : 2,
      });
      o.setMap(map);
      return o;
    });
    return () => overlays.forEach((o) => o.setMap(null));
  }, [api, places, selectedId]);

  return <div ref={boxRef} className={styles.mapCanvas} role="region" aria-label="지도" />;
}
