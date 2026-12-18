"use client";

import s from "./recommend.module.css";

export function LoadingList() {
  return (
    <div className={s.status} aria-busy="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className={s.skeleton}>
          <div />
          <div />
          <div />
        </div>
      ))}
      <p className={s.statusText}>불러오는 중…</p>
    </div>
  );
}

export function StatusBox({
  title,
  body,
  action,
  onAction,
}: {
  title: string;
  body?: string;
  action?: string;
  onAction?: () => void;
}) {
  return (
    <div className={s.statusBox} role="status">
      <p className={s.statusTitle}>{title}</p>
      {body && <p className={s.statusText}>{body}</p>}
      {action && onAction && (
        <button className="btn-secondary" onClick={onAction}>
          {action}
        </button>
      )}
    </div>
  );
}
