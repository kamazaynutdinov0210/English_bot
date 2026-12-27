/* Midnight Academy artwork: rendered 3D pieces (assets/art) plus the SVG/CSS parts that make them move.
   Pure decoration, so all of it is hidden from assistive tech. Motion lives in theme/art.css. */
import { useId, useState, type CSSProperties, type ReactNode } from "react";
import bookImg from "../../assets/art/book.webp";
import londonImg from "../../assets/art/london.webp";
import robotArm from "../../assets/art/robot-arm.webp";
import robotBody from "../../assets/art/robot-body.webp";
import robotHead from "../../assets/art/robot-head.webp";
import trophyImg from "../../assets/art/trophy.webp";

/* order of the cells in assets/art/icons.webp */
const SPRITE = [
  "flame_outer", "flame_inner", "star", "bolt", "reading", "cards", "grammar", "listening", "speaking", "writing", "crown",
  "seal", "good", "again", "easy", "xp", "coin", "trophy", "robo", "clock", "target",
] as const;
type Cell = (typeof SPRITE)[number];
export type ArtName = Exclude<Cell, "flame_outer" | "flame_inner"> | "flame";

const cell = (name: Cell): CSSProperties => ({ backgroundPositionX: `${(SPRITE.indexOf(name) / (SPRITE.length - 1)) * 100}%` });

/** One 3D icon. The flame is two layers, so it can flicker. */
export function Art({ name, size = 28, className = "" }: { name: ArtName; size?: number; className?: string }) {
  const box = { width: size, height: size };
  if (name !== "flame") return <span className={`m-art ${className}`} style={{ ...box, ...cell(name) }} aria-hidden="true" />;
  return (
    <span className={`m-flame ${className}`} style={box} aria-hidden="true">
      <span className="m-art" style={cell("flame_outer")} />
      <span className="m-art" style={cell("flame_inner")} />
    </span>
  );
}

/** Graduation cap and name, as on the bot's design board. */
export function Brand() {
  const id = useId();
  return (
    <div className="m-brand">
      <svg viewBox="0 0 48 44" width="38" height="35" aria-hidden="true">
        <defs>
          <linearGradient id={`${id}a`} x1="0" y1="0" x2="1" y2="1"><stop stopColor="#8cc4ff" /><stop offset="1" stopColor="#4b6bff" /></linearGradient>
          <linearGradient id={`${id}b`} x1="0" y1="0" x2="1" y2="1"><stop stopColor="#6d86ff" /><stop offset="1" stopColor="#7b4df5" /></linearGradient>
        </defs>
        <path d="M11.5 24 24 30l12.5-6v9L24 40.5 11.5 33Z" fill={`url(#${id}b)`} stroke={`url(#${id}b)`} strokeWidth="2.5" strokeLinejoin="round" />
        <path d="M24 3.5 45 13.7 24 24 3 13.7Z" fill={`url(#${id}a)`} stroke={`url(#${id}a)`} strokeWidth="2.5" strokeLinejoin="round" />
        <path className="m-tassel" d="M5.5 16v11.5" stroke="#6d86ff" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
      <p><b><span>English</span>Bot</b><small>Midnight Academy</small></p>
    </div>
  );
}

/* ---------- London ---------- */

const STARS = [[8, 7], [23, 4], [38, 8], [53, 5], [64, 13], [67, 29], [73, 8], [90, 19], [95, 41], [63, 43]]; // % of the card, clear of the headline
const LAMPS = [[42.6, 75.9], [51.1, 78.2], [57, 76.1], [64.2, 78.4], [76.6, 75], [89.9, 74.6], [97.1, 75.1]]; // % of the picture

/** The clock on the tower shows the learner's own time; CSS keeps the hands turning. */
function Clock({ style }: { style: CSSProperties }) {
  const [now] = useState(() => new Date());
  const hand = (deg: number, seconds: number) => ({ "--a": `${deg}deg`, animationDuration: `${seconds}s` }) as CSSProperties;
  return (
    <svg className="m-clock" viewBox="-10 -10 20 20" preserveAspectRatio="none" style={style}>
      <path d="M0 1.5V-5" strokeWidth="2" style={hand((now.getHours() % 12) * 30 + now.getMinutes() / 2, 43200)} />
      <path d="M0 1.5V-7.8" strokeWidth="1.3" style={hand(now.getMinutes() * 6 + now.getSeconds() / 10, 3600)} />
    </svg>
  );
}

/** Night sky, lit tower, waving flag and moving water behind the Home headline. The spire may rise above the card. */
export function London() {
  return (
    <div className="m-scene" aria-hidden="true">
      <div className="m-sky">
        {STARS.map(([x, y], i) => <i key={i} style={{ left: `${x}%`, top: `${y}%`, animationDelay: `${i * -0.7}s` }} />)}
        <svg className="m-swirl" viewBox="0 0 1500 709" preserveAspectRatio="xMaxYMid slice">
          <path d="M1424 40C1384 104 1372 158 1338 205 1310 245 1270 276 1226 300" />
          <path d="M1338 205C1362 190 1384 202 1408 188" />
          <path className="is-lit" pathLength={1} d="M1424 40C1384 104 1372 158 1338 205 1310 245 1270 276 1226 300" />
        </svg>
      </div>
      <div className="m-london-clip">
        <div className="m-london">
          <img src={londonImg} alt="" />
          <img className="m-water" src={londonImg} alt="" />
          {LAMPS.map(([x, y], i) => <i key={i} className="m-lamp" style={{ left: `${x}%`, top: `${y}%`, animationDelay: `${i * -0.9}s` }} />)}
          <Clock style={{ left: "76.1%", top: "38.51%", width: "2.9%", height: "5.54%" }} />
          <Clock style={{ left: "80.63%", top: "38.69%", width: "1.5%", height: "5.6%" }} />
          <span className="m-pole" /><span className="m-flag"><i /></span>
        </div>
      </div>
    </div>
  );
}

/** The same skyline as a dim violet backdrop, mirrored so that a tower stands on each side of the card. */
export function Skyline() {
  return <div className="m-skyline" aria-hidden="true"><img src={londonImg} alt="" /><img src={londonImg} alt="" /></div>;
}

/* ---------- robot tutor ---------- */

/** Body, waving arm and head are separate layers; the face is drawn on top so it can blink. */
export function Robot({ className = "" }: { className?: string }) {
  return (
    <span className={`m-robot ${className}`} aria-hidden="true">
      <span className="m-robot-float">
        <img src={robotBody} alt="" />
        <img className="m-robot-arm" src={robotArm} alt="" />
        <span className="m-robot-head">
          <img src={robotHead} alt="" />
          <svg viewBox="0 0 640 760">
            {[293, 392].map((x) => (
              <g key={x} className="m-robot-eye">
                <ellipse cx={x} cy="267" rx="18" ry="22" fill="#38dcff" />
                <ellipse cx={x + 4} cy="273" rx="9" ry="12" fill="#0b1c63" />
                <circle cx={x - 4} cy="258" r="5" fill="#effdff" />
              </g>
            ))}
            <path d="M326 304q16 13 32 0" fill="none" stroke="#38dcff" strokeWidth="5" strokeLinecap="round" />
          </svg>
        </span>
      </span>
    </span>
  );
}

/** The robot with a speech bubble. The bubble pops again whenever the text changes. */
export function RobotSays({ children }: { children: string }) {
  return (
    <div className="m-robosays">
      <Robot />
      <p className="m-bubble" key={children} role="status">{children}</p>
    </div>
  );
}

/* ---------- trophy, book, badges ---------- */

export function Trophy({ className = "" }: { className?: string }) {
  return (
    <span className={`m-trophy ${className}`} aria-hidden="true">
      {[0, 1, 2, 3, 4, 5].map((i) => <i key={i} />)}
      <img src={trophyImg} alt="" />
      <b style={{ WebkitMaskImage: `url(${trophyImg})`, maskImage: `url(${trophyImg})` }} />
    </span>
  );
}

export function MagicBook() {
  const id = useId();
  return (
    <span className="m-book" aria-hidden="true">
      <svg viewBox="0 0 200 180">
        <defs><linearGradient id={id} x1="0" y1="1" x2="1" y2="0"><stop stopColor="#4c7dff" stopOpacity="0" /><stop offset=".45" stopColor="#5b7cff" /><stop offset="1" stopColor="#c08bff" /></linearGradient></defs>
        <path className="m-ribbon" fill={`url(#${id})`} d="M96 132C88 96 108 84 134 72 158 61 160 44 152 22c26 22 22 52-2 70-20 15-36 18-40 42Z" />
      </svg>
      {[0, 1, 2, 3, 4].map((i) => <i key={i} />)}
      <img src={bookImg} alt="" />
    </span>
  );
}

/** The streak flame on a ribbon of embers. */
export function Fire() {
  const id = useId();
  return (
    <span className="m-fire-art" aria-hidden="true">
      <svg viewBox="0 0 260 120" preserveAspectRatio="xMaxYMax slice">
        <defs>
          <linearGradient id={`${id}a`} x1="0" y1="1" x2="1" y2="0"><stop stopColor="#ff7a4d" /><stop offset=".55" stopColor="#d23a6c" /><stop offset="1" stopColor="#7b2fd0" stopOpacity=".5" /></linearGradient>
          <linearGradient id={`${id}b`} x1="0" y1="1" x2="1" y2="0"><stop stopColor="#a63ae0" stopOpacity=".2" /><stop offset="1" stopColor="#7a37f0" /></linearGradient>
        </defs>
        <path className="m-sway" fill={`url(#${id}b)`} d="M196 72C214 58 226 50 233 22c9 30 5 50-9 63-12 11-26 11-28-13Z" />
        <path className="m-sway" fill={`url(#${id}a)`} d="M40 124C54 92 82 88 112 84c34-5 66-6 92-26 12 14 4 30-6 42-8 9-10 16-12 24Z" />
      </svg>
      <Art name="flame" size={74} />
      {[0, 1, 2, 3, 4].map((i) => <i key={i} />)}
    </span>
  );
}

/** Rounded hexagon frame in the colour set by --hue. */
export function Hex({ children }: { children: ReactNode }) {
  return (
    <span className="m-hex">
      <svg viewBox="0 0 100 112" aria-hidden="true"><path d="M44.5 5.2a11 11 0 0 1 11 0l33 19a11 11 0 0 1 5.5 9.5v44.6a11 11 0 0 1-5.5 9.5l-33 19a11 11 0 0 1-11 0l-33-19a11 11 0 0 1-5.5-9.5V33.7a11 11 0 0 1 5.5-9.5Z" /></svg>
      {children}
    </span>
  );
}
