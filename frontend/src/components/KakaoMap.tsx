"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useRef, useState } from "react";
import type { Place } from "@/lib/types";
import { KAKAO_JS_KEY, loadKakaoMaps } from "@/lib/kakao";
import { pct, tierOf } from "@/lib/tier";
import s from "./recommend.module.css";

interface Props {
  center: { lat: number; lon: number };
  radius: number;
  places: Place[];
  selectedId: string | null;
  hoveredId: string | null;
  onSelect: (id: string) => void;
  onHover: (id: string | null) => void;
}

export default function KakaoMap({ center, radius, places, selectedId, hoveredId, onSelect, onHover }: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<any>(null);
  const layerRef = useRef<{ circle?: any; centerDot?: any; markers: Map<string, { overlay: any; el: HTMLElement }> }>({
    markers: new Map(),
  });
  const handlers = useRef({ onSelect, onHover });
  const [error, setError] = useState<string | null>(KAKAO_JS_KEY ? null : "NO_KEY");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    handlers.current = { onSelect, onHover };
  }, [onSelect, onHover]);

  // 지도 생성 (한 번)
  useEffect(() => {
    if (!KAKAO_JS_KEY) return;
    let cancelled = false;
    loadKakaoMaps()
      .then((kakao) => {
        if (cancelled || !boxRef.current) return;
        mapRef.current = new kakao.maps.Map(boxRef.current, {
          center: new kakao.maps.LatLng(center.lat, center.lon),
          level: 6,
        });
        setReady(true);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 컨테이너 크기가 바뀌면 relayout
  useEffect(() => {
    if (!ready || !boxRef.current) return;
    const ro = new ResizeObserver(() => {
      const map = mapRef.current;
      const c = map.getCenter();
      map.relayout();
      map.setCenter(c); // 모바일 목록을 올리고 내려도 보던 곳이 가운데에 남게
    });
    ro.observe(boxRef.current);
    return () => ro.disconnect();
  }, [ready]);

  // 반경 원·기준점·마커 다시 그리기
  useEffect(() => {
    if (!ready) return;
    const kakao = window.kakao;
    const map = mapRef.current;
    const layer = layerRef.current;
    const pos = new kakao.maps.LatLng(center.lat, center.lon);

    layer.circle?.setMap(null);
    layer.centerDot?.setMap(null);
    layer.markers.forEach(({ overlay }) => overlay.setMap(null));
    layer.markers.clear();

    layer.circle = new kakao.maps.Circle({
      center: pos,
      radius,
      strokeWeight: 2,
      strokeColor: "#e0a800",
      strokeOpacity: 0.9,
      strokeStyle: "dash",
      fillColor: "#ffd45c",
      fillOpacity: 0.08,
    });
    layer.circle.setMap(map);

    const dot = document.createElement("div");
    dot.className = s.centerDot;
    layer.centerDot = new kakao.maps.CustomOverlay({ position: pos, content: dot, zIndex: 1 });
    layer.centerDot.setMap(map);

    places.forEach((p, i) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = s.marker;
      el.dataset.tier = tierOf(p.score_total);
      const v = pct(p.score_total);
      el.textContent = `${i + 1} · ${v == null ? "–" : `${v}%`}`;
      el.setAttribute("aria-label", `${i + 1}위 ${p.name}`);
      el.addEventListener("click", () => handlers.current.onSelect(p.place_id));
      el.addEventListener("mouseenter", () => handlers.current.onHover(p.place_id));
      el.addEventListener("mouseleave", () => handlers.current.onHover(null));
      const overlay = new kakao.maps.CustomOverlay({
        position: new kakao.maps.LatLng(p.lat, p.lon),
        content: el,
        yAnchor: 1.2,
        zIndex: 10 + places.length - i,
      });
      overlay.setMap(map);
      layer.markers.set(p.place_id, { overlay, el });
    });

    map.setBounds(layer.circle.getBounds(), 20, 20, 20, 20);
  }, [ready, center.lat, center.lon, radius, places]);

  // 선택·hover 강조
  useEffect(() => {
    if (!ready) return;
    layerRef.current.markers.forEach(({ overlay, el }, id) => {
      const on = id === selectedId || id === hoveredId;
      el.classList.toggle(s.markerActive, on);
      if (on) overlay.setZIndex(1000);
    });
    if (selectedId) {
      const m = layerRef.current.markers.get(selectedId);
      if (m) mapRef.current.panTo(m.overlay.getPosition());
    }
  }, [ready, selectedId, hoveredId]);

  if (error) {
    return (
      <div className={s.mapFallback}>
        <p className={s.statusTitle}>{error === "NO_KEY" ? "지도를 표시할 수 없어요" : "지도를 불러오지 못했어요"}</p>
        <p className={s.statusText}>
          {error === "NO_KEY"
            ? "카카오 지도 키가 없어요. frontend/.env.local 에 NEXT_PUBLIC_KAKAO_JS_KEY 를 넣어 주세요. 목록은 그대로 쓸 수 있어요."
            : "카카오 개발자 콘솔에 이 주소(도메인)가 등록되어 있는지 확인해 주세요."}
        </p>
      </div>
    );
  }

  return (
    <div className={s.mapBox}>
      <div ref={boxRef} className={s.mapCanvas} />
      <div className={s.zoom}>
        <button aria-label="확대" onClick={() => mapRef.current?.setLevel(mapRef.current.getLevel() - 1, { animate: true })}>
          +
        </button>
        <button aria-label="축소" onClick={() => mapRef.current?.setLevel(mapRef.current.getLevel() + 1, { animate: true })}>
          −
        </button>
      </div>
    </div>
  );
}
