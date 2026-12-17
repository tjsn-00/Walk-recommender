// 가로수·공기·접근성 아이콘 (의존성 없는 인라인 SVG, 둥글고 두꺼운 선)
import type { SVGProps } from "react";

type P = SVGProps<SVGSVGElement> & { size?: number };

export function TreeIcon({ size = 24, ...rest }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" {...rest}>
      <rect x="21" y="28" width="6" height="14" rx="3" fill="#9a6b3f" />
      <circle cx="24" cy="18" r="12" fill="#7bc67e" />
      <circle cx="15" cy="24" r="8" fill="#6bb86e" />
      <circle cx="33" cy="24" r="8" fill="#6bb86e" />
      <circle cx="20" cy="15" r="3" fill="#a5dba6" />
    </svg>
  );
}

export function AirIcon({ size = 24, ...rest }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" {...rest}>
      <path
        d="M14 34h21a8 8 0 0 0 0-16 11 11 0 0 0-21-2 9 9 0 0 0 0 18z"
        fill="#ffffff"
        stroke="#c9bfae"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
      <path d="M8 40h18M30 40h8" stroke="#ffc94a" strokeWidth="3" strokeLinecap="round" />
      <circle cx="20" cy="26" r="1.8" fill="#7a6a55" />
      <circle cx="29" cy="26" r="1.8" fill="#7a6a55" />
      <path d="M22 30q2.5 2 5 0" stroke="#7a6a55" strokeWidth="1.8" fill="none" strokeLinecap="round" />
    </svg>
  );
}

export function BusIcon({ size = 24, ...rest }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" {...rest}>
      <rect x="9" y="8" width="30" height="28" rx="7" fill="#ffc94a" />
      <rect x="13" y="13" width="22" height="10" rx="3" fill="#fff7dc" />
      <circle cx="16" cy="29" r="2.5" fill="#fff7dc" />
      <circle cx="32" cy="29" r="2.5" fill="#fff7dc" />
      <rect x="13" y="35" width="5" height="6" rx="2" fill="#5a4a33" />
      <rect x="30" y="35" width="5" height="6" rx="2" fill="#5a4a33" />
    </svg>
  );
}

export function PinIcon({ size = 16, ...rest }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" {...rest}>
      <path d="M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z" fill="currentColor" />
      <circle cx="12" cy="10" r="2.6" fill="#fff" />
    </svg>
  );
}

export function LocateIcon({ size = 16, ...rest }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" {...rest}>
      <circle cx="12" cy="12" r="6" stroke="currentColor" strokeWidth="2" />
      <circle cx="12" cy="12" r="2" fill="currentColor" />
      <path d="M12 2v4M12 18v4M2 12h4M18 12h4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function CloseIcon({ size = 20, ...rest }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" {...rest}>
      <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

export const FACTOR_ICON = { tree: TreeIcon, air: AirIcon, access: BusIcon } as const;
