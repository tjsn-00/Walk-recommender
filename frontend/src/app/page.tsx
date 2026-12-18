import Link from "next/link";
import Hero from "@/components/Hero";
import StartForm from "@/components/StartForm";
import { AirIcon, BusIcon, TreeIcon } from "@/components/icons";
import styles from "./start.module.css";

const FACTORS = [
  { Icon: TreeIcon, title: "가로수", sub: "주변 나무 그늘" },
  { Icon: AirIcon, title: "공기", sub: "측정소 기반 추정" },
  { Icon: BusIcon, title: "접근성", sub: "버스정류장 거리" },
];

export default function StartPage() {
  return (
    <main className={styles.page}>
      <header className={styles.top}>
        <span className={styles.logo}>
          <TreeIcon size={22} /> 오늘 걷기 좋은 곳
        </span>
        <Link href="#about" className={styles.about}>
          서비스 안내 ›
        </Link>
      </header>

      <section className={styles.hero}>
        <div className={styles.copy}>
          <h1>
            원하는 산책 장소를
            <br />
            쉽게 찾기
          </h1>
          <p>내 조건에 맞춘 산책 탐색 — 가로수·공기·접근성으로 골라 드려요</p>
        </div>
        <Hero />
      </section>

      <section className={styles.block} aria-labelledby="factors">
        <h2 id="factors">어떤 기준을 보나요?</h2>
        <ul className={styles.factors}>
          {FACTORS.map(({ Icon, title, sub }) => (
            <li key={title}>
              <Icon size={36} />
              <strong>{title}</strong>
              <span>{sub}</span>
            </li>
          ))}
        </ul>
      </section>

      <StartForm />

      <footer id="about" className={styles.footer}>
        <p>데이터는 공공데이터 기반 참고 지표예요.</p>
        <p>
          가로수·접근성 점수는 같은 지역 안에서 비교한 값이고, 미세먼지는 측정소 값으로 추정해 실제와 다를 수 있어요.
          가로수가 많다고 공기가 좋다는 뜻은 아니에요.{" "}
          <a href="https://github.com/tjsn-00/Walk-recommender/blob/main/analysis/ab/sources.md" target="_blank" rel="noopener noreferrer">
            출처 보기 ↗
          </a>
        </p>
      </footer>
    </main>
  );
}
