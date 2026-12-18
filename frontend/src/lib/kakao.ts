// 카카오맵 JS SDK 로더. 한 번만 불러오고 autoload=false 로 kakao.maps.load 안에서 초기화한다.
// 이 키는 도메인 제한이 걸린 JS 키만 쓴다 (REST 키 금지). 카카오 Local API 는 쓰지 않는다.

/* eslint-disable @typescript-eslint/no-explicit-any */
declare global {
  interface Window {
    kakao: any;
  }
}

export const KAKAO_JS_KEY = process.env.NEXT_PUBLIC_KAKAO_JS_KEY || "";

let loading: Promise<any> | null = null;

export function loadKakaoMaps(): Promise<any> {
  if (typeof window === "undefined") return Promise.reject(new Error("browser only"));
  if (!KAKAO_JS_KEY) return Promise.reject(new Error("NO_KEY"));
  if (window.kakao?.maps?.LatLng) return Promise.resolve(window.kakao);
  if (loading) return loading;
  loading = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${KAKAO_JS_KEY}&autoload=false`;
    script.async = true;
    script.onload = () => window.kakao.maps.load(() => resolve(window.kakao));
    script.onerror = () => {
      loading = null;
      reject(new Error("LOAD_FAILED"));
    };
    document.head.appendChild(script);
  });
  return loading;
}
