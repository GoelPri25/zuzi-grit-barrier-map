import styles from "./MapLegend.module.css";

export function MapLegend() {
  return (
    <div className={styles.legend}>
      <h3 className={styles.title}>Failure level per facility</h3>
      <ul className={styles.items}>
        <li><span className={styles.swatch} data-level="low" aria-hidden="true" />Low: fewer reports than similar facilities</li>
        <li><span className={styles.swatch} data-level="medium" aria-hidden="true" />Medium: up to twice as many</li>
        <li><span className={styles.swatch} data-level="high" aria-hidden="true" />High: twice as many or more</li>
        <li><span className={styles.swatch} data-level="unrated" aria-hidden="true" />Too few reports to rate</li>
      </ul>
      <p className={styles.note}>
        Circle size shows the number of reports. Counts under 5 show as &lt;5. Circles mark the town, not the exact
        building. Base map © OpenStreetMap contributors, tiles by OpenFreeMap.
      </p>
    </div>
  );
}
