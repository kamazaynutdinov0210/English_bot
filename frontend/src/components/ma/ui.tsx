/* Midnight Academy building blocks for the student app. The Admin CMS keeps using ../ui. */
import { useEffect, useId, useRef, useState, type CSSProperties, type InputHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useLang } from "../../i18n/context";
import { formatNumber } from "../../lib/data";
import { userPhoto } from "../../telegram/webapp";
import type { useAsync } from "../ui";
import { Art, type ArtName } from "./art";
import { Icon, type IconName } from "./icons";

export const CEFR = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;

export function hue(color: string): CSSProperties {
  return { "--hue": color } as CSSProperties;
}

export function PageHead({ title, onBack, right }: { title: string; onBack?: () => void; right?: ReactNode }) {
  const { t } = useLang();
  return (
    <header className="m-pagehead">
      {onBack && <button className="m-back" onClick={onBack} aria-label={t("back")}><Icon name="back" size={26} /></button>}
      <h1 className="m-title">{title}</h1>
      {right}
    </header>
  );
}

export function Section({ title, right, children }: { title: string; right?: ReactNode; children: ReactNode }) {
  return (
    <section className="m-section">
      <div className="m-section-head"><h2 className="m-h2">{title}</h2>{right}</div>
      {children}
    </section>
  );
}

/* icons that also exist as 3D artwork */
const ART: Partial<Record<IconName, ArtName>> = {
  grammar: "grammar", reading: "reading", listening: "listening", writing: "writing", mic: "speaking", cards: "cards", trophy: "trophy",
  flame: "flame", bolt: "bolt", spark: "robo", target: "target", clock: "clock", check: "good",
};

/** Coloured tile with the 3D version of an icon where there is one. */
export function Tile({ icon, color, size = 28 }: { icon: IconName; color?: string; size?: number }) {
  const art = ART[icon];
  return <span className="m-tile" style={color ? hue(color) : undefined} aria-hidden="true">{art ? <Art name={art} size={size} /> : <Icon name={icon} />}</span>;
}

/** The learner's own Telegram picture when Telegram shares it, otherwise initials. */
export function Avatar({ name, large }: { name: string; large?: boolean }) {
  const [photo, setPhoto] = useState(userPhoto);
  return (
    <span className={"m-avatar" + (large ? " m-avatar--lg" : "")} aria-hidden="true">
      {photo ? <img src={photo} alt="" onError={() => setPhoto(null)} /> : initials(name)}
    </span>
  );
}

/** Counts up to the real value; shows it at once when motion is reduced. */
export function CountUp({ value }: { value: number }) {
  const { lang } = useLang();
  const [shown, setShown] = useState(0);
  const current = useRef(0);
  useEffect(() => {
    const from = current.current, start = performance.now();
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let id = 0;
    const step = (now: number) => {
      const p = still ? 1 : Math.min(1, Math.max(0, (now - start) / 1000));
      current.current = Math.round(from + (value - from) * (1 - (1 - p) ** 3));
      setShown(current.current);
      if (p < 1) id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [value]);
  return <span>{formatNumber(shown, lang)}</span>;
}

export function Level({ level }: { level?: string | null }) {
  return level ? <span className="m-level">{level}</span> : null;
}

export function Bar({ value, max, color, thin, label }: { value: number; max: number; color?: string; thin?: boolean; label?: string }) {
  const pct = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  return (
    <div className={"m-bar" + (thin ? " m-bar--thin" : "") + (color ? " m-bar--hue" : "")} style={color ? hue(color) : undefined}
      role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

/** Progress ring, cyan at the top fading to blue. Sizes are CSS: set --ring on a parent or pass `size`. */
export function Ring({ value, max, size, stroke = 7.5, label, children }: { value: number; max: number; size?: number; stroke?: number; label: string; children?: ReactNode }) {
  const id = useId();
  const r = 50 - stroke / 2;
  const c = 2 * Math.PI * r;
  const pct = max > 0 ? Math.min(1, value / max) : 0;
  // start empty, then ease to the real value
  const [shown, setShown] = useState(0);
  useEffect(() => { const f = requestAnimationFrame(() => setShown(pct)); return () => cancelAnimationFrame(f); }, [pct]);
  return (
    <div className="m-ring" style={size ? { width: size } : undefined} role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset=".08" stopColor="#1c55d6" /><stop offset=".5" stopColor="#2c9cf0" /><stop offset=".85" stopColor="#23d6f6" /></linearGradient></defs>
        <circle className="m-ring-track" cx="50" cy="50" r={r} strokeWidth={stroke} />
        <circle className="m-ring-value" cx="50" cy="50" r={r} strokeWidth={stroke} stroke={`url(#${id})`}
          strokeDasharray={c} strokeDashoffset={c * (1 - shown)} opacity={shown > 0 ? 1 : 0} />
      </svg>
      <div className="m-ring-center">{children}</div>
    </div>
  );
}

/** The six CEFR levels as a constellation. Only real values are marked. */
export function LevelPath({ current, target }: { current?: string | null; target?: string | null }) {
  const { t } = useLang();
  const pts: [number, number][] = [[18, 62], [76, 42], [134, 54], [192, 26], [250, 36], [308, 12]];
  const now = current === "Pre-A1" ? -1 : CEFR.indexOf(current as (typeof CEFR)[number]);
  const goal = CEFR.indexOf(target as (typeof CEFR)[number]);
  const line = (n: number) => pts.slice(0, n).map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ");
  const desc = `${t("level")}: ${current ?? t("not_assessed")}. ${t("profile_target")}: ${target ?? "—"}.`;
  return (
    <figure className="m-path">
      <svg viewBox="0 0 326 90" role="img" aria-label={desc}>
        <path className="m-path-line" d={line(6)} />
        {now > 0 && <path className="m-path-lit" d={line(now + 1)} pathLength={1} />}
        {CEFR.map((lvl, i) => {
          const [x, y] = pts[i];
          const isNow = i === now;
          const passed = now >= 0 && i < now;
          return (
            <g key={lvl}>
              {isNow && <circle className="m-star-glow" cx={x} cy={y} r={13} />}
              {i === goal && !isNow && <circle className="m-star-target" cx={x} cy={y} r={11} />}
              <circle className={"m-star" + (isNow ? " m-star--now" : passed ? " m-star--passed" : "")} cx={x} cy={y} r={isNow ? 7 : 4.5} />
              <text x={x} y={84} textAnchor="middle" className={isNow ? "is-now" : i === goal ? "is-target" : undefined}>{lvl}</text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

export interface BarPoint { key: string; axis: string; value: number; detail: string; }

/** Single-series bar chart with tap/hover readout and a screen-reader table. */
export function BarChart({ points, color, label, max }: { points: BarPoint[]; color?: string; label: string; max?: number }) {
  const [pick, setPick] = useState<number | null>(null);
  const top = max ?? Math.max(1, ...points.map((p) => p.value));
  const shown = pick ?? points.length - 1;
  const every = points.length > 8 ? Math.ceil(points.length / 5) : 1;
  return (
    <figure className="m-chart" style={color ? hue(color) : undefined}>
      <div className="m-chart-readout" aria-live="polite">
        <span>{points[shown]?.detail}</span>
      </div>
      <div className="m-chart-plot" onMouseLeave={() => setPick(null)}>
        {points.map((p, i) => (
          <button key={p.key} type="button" className="m-chart-col" aria-label={p.detail} aria-pressed={pick === i}
            onMouseEnter={() => setPick(i)} onFocus={() => setPick(i)} onClick={() => setPick(i)}>
            <span style={{ height: `${(p.value / top) * 100}%`, minHeight: p.value > 0 ? 3 : 0 }} />
          </button>
        ))}
      </div>
      <div className="m-chart-axis" aria-hidden="true">
        {points.map((p, i) => <span key={p.key}>{(points.length - 1 - i) % every === 0 ? p.axis : ""}</span>)}
      </div>
      <div className="sr-only">
        <table>
          <caption>{label}</caption>
          <tbody>{points.map((p) => <tr key={p.key}><th scope="row">{p.axis}</th><td>{p.detail}</td></tr>)}</tbody>
        </table>
      </div>
    </figure>
  );
}

/** A slider whose track is coloured up to the handle. */
export function Range({ min, max, value, onChange, ...rest }: { min: number; max: number; value: number; onChange: (v: number) => void } & Omit<InputHTMLAttributes<HTMLInputElement>, "onChange">) {
  return <input {...rest} type="range" className="m-range" min={min} max={max} value={value} style={{ "--fill": (value - min) / (max - min) } as CSSProperties} onChange={(e) => onChange(Number(e.target.value))} />;
}

export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="m-seg" role="tablist" aria-label={label} style={{ "--n": options.length, "--i": options.findIndex((o) => o.value === value) } as CSSProperties}>
      {options.map((o) => <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>)}
    </div>
  );
}

export function LevelFilter({ levels, value, onChange }: { levels: string[]; value: string | null; onChange: (v: string | null) => void }) {
  const { t } = useLang();
  if (levels.length < 2) return null;
  const order: string[] = ["Pre-A1", ...CEFR];
  const sorted = [...levels].sort((a, b) => order.indexOf(a) - order.indexOf(b));
  return (
    <div className="m-scroller" role="group" aria-label={t("level")}>
      <button className="m-chip" aria-pressed={value === null} onClick={() => onChange(null)}>{t("all")}</button>
      {sorted.map((l) => <button key={l} className="m-chip" aria-pressed={value === l} onClick={() => onChange(l)}>{l}</button>)}
    </div>
  );
}

export function Row({ onClick, icon, color, title, meta, right, done }: {
  onClick?: () => void; icon?: IconName; color?: string; title: ReactNode; meta?: ReactNode; right?: ReactNode; done?: boolean;
}) {
  const { t } = useLang();
  const body = (
    <>
      {icon && <Tile icon={icon} color={color} />}
      <span className="m-row-text">
        <span className="m-row-title">{title}</span>
        {meta && <span className="m-meta">{meta}</span>}
      </span>
      {done && <span className="m-done"><Icon name="check" /><span className="sr-only">{t("completed")}</span></span>}
      {right}
      {onClick && <Icon name="next" size={18} className="m-chev" />}
    </>
  );
  return <li>{onClick ? <button type="button" className="m-row" onClick={onClick}>{body}</button> : <div className="m-row">{body}</div>}</li>;
}

export function Skeleton({ rows = 3, height = 72 }: { rows?: number; height?: number }) {
  const { t } = useLang();
  return (
    <div className="m-stack" role="status">
      <span className="sr-only">{t("loading")}</span>
      {Array.from({ length: rows }, (_, i) => <div key={i} className="m-skel" style={{ height }} />)}
    </div>
  );
}

export function ErrorBox({ msg, onRetry }: { msg: string; onRetry?: () => void }) {
  const { t } = useLang();
  return (
    <div className="m-note m-note--bad" role="alert">
      <p>{t("error_generic")}</p>
      <p className="m-muted m-break">{msg}</p>
      {onRetry && <button className="m-btn m-btn--sm" style={{ marginTop: 8 }} onClick={onRetry}>{t("retry")}</button>}
    </div>
  );
}

export function EmptyState({ icon = "spark", children, action }: { icon?: IconName; children: ReactNode; action?: ReactNode }) {
  const art = ART[icon];
  return <div className="m-empty">{art ? <Art name={art} size={64} className="m-floating" /> : <Icon name={icon} size={30} />}{children}{action}</div>;
}

export function Load<T>({ state, children, rows, height }: { state: ReturnType<typeof useAsync<T>>; children: (d: T) => ReactNode; rows?: number; height?: number }) {
  if (state.error) return <ErrorBox msg={state.error} onRetry={state.reload} />;
  if (state.data == null) return <Skeleton rows={rows} height={height} />;
  return <>{children(state.data)}</>;
}

/** Bottom sheet on phones, centred dialog on wide screens. Esc / backdrop closes; focus is restored. */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const { t } = useLang();
  const ref = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab" || !ref.current) return;
      const f = Array.from(ref.current.querySelectorAll<HTMLElement>("button:not(:disabled), input, textarea, select, a[href]"));
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = overflow; before?.focus?.(); };
  }, []);
  const host = document.querySelector(".ma") ?? document.body;
  return createPortal(
    <div className="m-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="m-sheet" role="dialog" aria-modal="true" aria-label={title} ref={ref} tabIndex={-1}>
        <div className="m-sheet-grip" />
        <div className="m-row-flex m-between" style={{ marginBottom: 12 }}>
          <h2 className="m-h2">{title}</h2>
          <button className="m-iconbtn" onClick={onClose} aria-label={t("close")}><Icon name="x" /></button>
        </div>
        {children}
      </div>
    </div>,
    host,
  );
}

function initials(name?: string | null): string {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  return parts.slice(0, 2).map((p) => Array.from(p)[0]?.toUpperCase() ?? "").join("") || "?";
}
