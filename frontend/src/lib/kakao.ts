/** 카카오맵 JS SDK 로더. 키는 도메인 제한이 걸린 JS 키만 쓴다 (NEXT_PUBLIC_KAKAO_JS_KEY). */

export const KAKAO_JS_KEY = process.env.NEXT_PUBLIC_KAKAO_JS_KEY || "";

/* 이 프로젝트에서 쓰는 만큼만 정의한 최소 타입 */
export interface KakaoLatLng {
  getLat(): number;
  getLng(): number;
}
export interface KakaoMapInstance {
  setCenter(latlng: KakaoLatLng): void;
  setLevel(level: number): void;
  relayout(): void;
}
export interface KakaoOverlay {
  setMap(map: KakaoMapInstance | null): void;
}
export interface KakaoCircle extends KakaoOverlay {
  setRadius(radius: number): void;
}
export interface KakaoMaps {
  load(callback: () => void): void;
  LatLng: new (lat: number, lng: number) => KakaoLatLng;
  Map: new (el: HTMLElement, options: { center: KakaoLatLng; level: number }) => KakaoMapInstance;
  CustomOverlay: new (options: {
    position: KakaoLatLng;
    content: HTMLElement | string;
    yAnchor?: number;
    xAnchor?: number;
    zIndex?: number;
  }) => KakaoOverlay;
  Circle: new (options: {
    center: KakaoLatLng;
    radius: number;
    strokeWeight?: number;
    strokeColor?: string;
    strokeOpacity?: number;
    fillColor?: string;
    fillOpacity?: number;
  }) => KakaoCircle;
}

declare global {
  interface Window {
    kakao?: { maps: KakaoMaps };
  }
}

let loading: Promise<KakaoMaps> | null = null;

/** SDK 를 한 번만 불러온다. 키가 없거나 불러오지 못하면 reject. */
export function loadKakaoMaps(key: string = KAKAO_JS_KEY): Promise<KakaoMaps> {
  if (!key) return Promise.reject(new Error("카카오 JS 키가 없습니다."));
  if (typeof window === "undefined") return Promise.reject(new Error("브라우저에서만 쓸 수 있습니다."));
  if (loading) return loading;

  loading = new Promise<KakaoMaps>((resolve, reject) => {
    const done = () => window.kakao!.maps.load(() => resolve(window.kakao!.maps));
    if (window.kakao?.maps) return done();
    const script = document.createElement("script");
    script.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${encodeURIComponent(key)}&autoload=false`;
    script.async = true;
    script.onload = () => (window.kakao?.maps ? done() : reject(new Error("카카오맵 SDK 초기화 실패")));
    script.onerror = () => {
      loading = null;
      reject(new Error("카카오맵 SDK 를 불러오지 못했습니다 (키·도메인 등록 확인)."));
    };
    document.head.appendChild(script);
  });
  return loading;
}

/** 반경(m)에 맞는 카카오맵 확대 단계 (숫자가 클수록 넓게 보임) */
export function levelForRadius(radiusM: number): number {
  if (radiusM <= 1000) return 5;
  if (radiusM <= 3000) return 7;
  return 8;
}
