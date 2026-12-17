// 시작 페이지·로딩 화면에서 같이 쓰는 일러스트: 가로수·공기·버스
import { AirIcon, BusIcon, TreeIcon } from "./icons";
import styles from "./Hero.module.css";

export default function Hero({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`${styles.scene} ${compact ? styles.compact : ""}`} aria-hidden="true">
      <div className={styles.sun} />
      <div className={styles.ground} />
      <div className={styles.path} />
      <AirIcon className={`${styles.item} ${styles.air}`} size={compact ? 64 : 84} />
      <TreeIcon className={`${styles.item} ${styles.tree}`} size={compact ? 84 : 112} />
      <TreeIcon className={`${styles.item} ${styles.tree2}`} size={compact ? 56 : 72} />
      <BusIcon className={`${styles.item} ${styles.bus}`} size={compact ? 60 : 78} />
    </div>
  );
}
