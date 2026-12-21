import { useRef, useState, type CSSProperties, type MouseEvent, type PointerEvent } from "react";

// 모바일 목록 시트: 손잡이 줄을 끌거나 눌러서 높이를 바꾼다.
// 높이는 --sheet 하나로 정하고, 지도 높이도 CSS 에서 같은 값을 쓴다 (recommend.module.css 모바일).

export type Snap = "peek" | "half" | "full";

const PEEK_PX = 88; // 손잡이 + 제목 줄
const TOP_GAP_PX = 8;
const HEIGHT: Record<Snap, string> = {
  peek: `${PEEK_PX}px`,
  half: "50%",
  full: `calc(100% - ${TOP_GAP_PX}px)`,
};
const DRAG_START_PX = 6; // 이보다 적게 움직이면 누른 것으로 본다
const FLICK_PX_PER_MS = 0.5;

/** 손을 뗀 높이와 속도(위로 +)로 멈출 자리를 고른다. 빠르게 튕기면 그 방향의 다음 자리로 간다. */
export function nearestSnap(height: number, velocity: number, total: number): Snap {
  const stops: [Snap, number][] = [["peek", PEEK_PX], ["half", total / 2], ["full", total - TOP_GAP_PX]];
  if (velocity > FLICK_PX_PER_MS) return (stops.find(([, h]) => h > height) ?? stops[2])[0];
  if (velocity < -FLICK_PX_PER_MS) return (stops.findLast(([, h]) => h < height) ?? stops[0])[0];
  return stops.reduce((a, b) => (Math.abs(b[1] - height) < Math.abs(a[1] - height) ? b : a))[0];
}

export function useSheet() {
  const [snap, setSnap] = useState<Snap>("half");
  const bodyRef = useRef<HTMLDivElement>(null);
  const sheetRef = useRef<HTMLElement>(null);
  const drag = useRef<{ startY: number; startH: number; y: number; t: number; v: number; moved: boolean } | null>(null);
  const justDragged = useRef(false);

  const onPointerDown = (e: PointerEvent<HTMLElement>) => {
    if (!e.isPrimary || e.button !== 0 || !sheetRef.current) return;
    // 눌린 요소가 포인터를 잡게 한다. 마우스가 빨리 움직여도 놓치지 않고, 안쪽 버튼의 click 도 그대로 간다 (터치는 원래 이렇게 동작)
    (e.target as Element).setPointerCapture(e.pointerId);
    drag.current = { startY: e.clientY, startH: sheetRef.current.offsetHeight, y: e.clientY, t: e.timeStamp, v: 0, moved: false };
  };

  const onPointerMove = (e: PointerEvent<HTMLElement>) => {
    const d = drag.current;
    const body = bodyRef.current;
    if (!d || !body || !e.isPrimary) return;
    if (!d.moved) {
      if (Math.abs(e.clientY - d.startY) < DRAG_START_PX) return;
      d.moved = true;
      body.dataset.dragging = "";
    }
    const dt = e.timeStamp - d.t;
    if (dt > 0) d.v = (d.y - e.clientY) / dt;
    d.y = e.clientY;
    d.t = e.timeStamp;
    const h = Math.min(Math.max(d.startH + d.startY - e.clientY, PEEK_PX), body.clientHeight - TOP_GAP_PX);
    body.style.setProperty("--sheet", `${h}px`);
  };

  const onPointerEnd = (e: PointerEvent<HTMLElement>) => {
    const d = drag.current;
    const body = bodyRef.current;
    if (!e.isPrimary) return;
    drag.current = null;
    if (!d?.moved || !body) return;
    justDragged.current = true;
    setTimeout(() => (justDragged.current = false)); // click 이 안 따라오는 터치에서 다음 누르기를 막지 않게
    const v = e.timeStamp - d.t > 100 ? 0 : d.v; // 멈췄다가 뗐으면 튕긴 게 아니다
    const next = nearestSnap(d.startH + d.startY - d.y, v, body.clientHeight);
    delete body.dataset.dragging;
    body.style.setProperty("--sheet", HEIGHT[next]); // snap 이 그대로면 React 가 다시 쓰지 않으므로 직접 되돌린다
    setSnap(next);
  };

  // 끌고 나서 따라오는 click 이 손잡이·조건 버튼을 누르지 않게 막는다
  const onClickCapture = (e: MouseEvent) => {
    if (justDragged.current) e.stopPropagation();
  };

  return {
    snap,
    bodyRef,
    sheetRef,
    bodyStyle: { "--sheet": HEIGHT[snap] } as CSSProperties,
    toggle: () => setSnap(snap === "half" ? "peek" : "half"),
    dragProps: { onPointerDown, onPointerMove, onPointerUp: onPointerEnd, onPointerCancel: onPointerEnd, onClickCapture },
  };
}
