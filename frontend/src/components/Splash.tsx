import Hero from "./Hero";
import s from "./recommend.module.css";

export default function Splash() {
  return (
    <div className={s.splash} aria-busy="true">
      <Hero compact />
      <p className={s.splashText}>오늘 걷기 좋은 곳을 찾고 있어요…</p>
    </div>
  );
}
