import { BrandLogo } from "../../components/brand-logo";
import styles from "./preview.module.css";

const colors = [
  ["Void", "#11131A"],
  ["Surface", "#1B1D28"],
  ["Orbit", "#8070B5"],
  ["Mist", "#D0C4FF"],
  ["Paper", "#F4F0E9"],
];

export default function BrandPreview() {
  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <BrandLogo />
        <span>BRAND PREVIEW</span>
      </header>

      <section className={styles.intro}>
        <p>AN OPEN WORLD OF IDEAS</p>
        <h1>
          Your knowledge.
          <br />
          <em>Connected.</em>
        </h1>
      </section>

      <section className={styles.panel}>
        <h2>Logo variations</h2>

        <div className={styles.logos}>
          <div>
            <BrandLogo />
          </div>

          <div className={styles.dark}>
            <BrandLogo inverse />
          </div>

          <div>
            <BrandLogo iconOnly />
          </div>
        </div>
      </section>

      <section className={styles.panel}>
        <h2>Color palette</h2>

        <div className={styles.colors}>
          {colors.map(([name, color]) => (
            <div key={name}>
              <div
                className={styles.swatch}
                style={{ backgroundColor: color }}
              />
              <strong>{name}</strong>
              <small>{color}</small>
            </div>
          ))}
        </div>
      </section>

      <section className={styles.panel}>
        <h2>Typography</h2>

        <p className={styles.display}>Instrument Serif</p>
        <p className={styles.body}>Geist — interface and body text</p>
        <p className={styles.mono}>GEIST MONO — DATA & METADATA</p>
      </section>
    </main>
  );
}