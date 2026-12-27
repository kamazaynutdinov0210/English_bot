import type { ReactNode } from "react";

/* One 24px icon set in currentColor: solid glyphs for navigation, lines for controls. No icon dependency. */
const solid = { fill: "currentColor", stroke: "none" } as const;
const PATHS = {
  home: <path {...solid} d="M11 3.4a1.6 1.6 0 0 1 2 0l8 6.5a1 1 0 0 1-.6 1.8H19V19a1.7 1.7 0 0 1-1.7 1.7h-2.6V16a2.7 2.7 0 0 0-5.4 0v4.7H6.7A1.7 1.7 0 0 1 5 19v-7.3H3.6A1 1 0 0 1 3 9.9Z" />,
  learn: <path {...solid} fillRule="evenodd" d="M6.5 3h11A3.5 3.5 0 0 1 21 6.5v11a3.5 3.5 0 0 1-3.5 3.5h-11A3.5 3.5 0 0 1 3 17.5v-11A3.5 3.5 0 0 1 6.5 3Zm4.7 5.7C9.9 7.9 8.5 7.7 6.8 7.8v7.7c1.7-.1 3.1.1 4.4.9Zm1.6 0v7.7c1.3-.8 2.7-1 4.4-.9V7.8c-1.7-.1-3.1.1-4.4.9Z" />,
  cards: <><rect x="7" y="7" width="13" height="13" rx="2.500" /><path d="M4 16V6a2 2 0 0 1 2-2h10" /></>,
  words: <path {...solid} fillRule="evenodd" d="M6.5 3h11A3.5 3.5 0 0 1 21 6.5V14a3.5 3.5 0 0 1-3.5 3.5h-2.2l-2.4 2.9a1.2 1.2 0 0 1-1.8 0l-2.4-2.9H6.5A3.5 3.5 0 0 1 3 14V6.5A3.5 3.5 0 0 1 6.5 3Zm5.5 3.7-3.3 7.6h1.9l.6-1.5h1.7l.6 1.5h1.8L12 6.7Zm0 3 .5 1.5h-1Z" />,
  chart: <><rect {...solid} x="3.5" y="12" width="4.4" height="8.5" rx="1.5" /><rect {...solid} x="9.8" y="4" width="4.4" height="16.5" rx="1.5" /><rect {...solid} x="16.1" y="8.5" width="4.4" height="12" rx="1.5" /></>,
  user: <path {...solid} fillRule="evenodd" d="M12 2.5a9.5 9.5 0 1 1 0 19 9.5 9.5 0 0 1 0-19Zm0 4a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8Zm0 8.3c-2.9 0-5 1.3-5.9 3.2a8.4 8.4 0 0 0 11.8 0c-.9-1.9-3-3.2-5.9-3.2Z" />,
  grammar: <><path d="M8 4c-2 0-2.500 1.500-2.500 3s.3 3.500-1.500 5c1.800 1.500 1.500 3.500 1.500 5S6 20 8 20" /><path d="M16 4c2 0 2.500 1.500 2.500 3s-.3 3.500 1.500 5c-1.800 1.500-1.500 3.500-1.500 5s-.5 3-2.500 3" /><path d="M9.500 12h5" /></>,
  reading: <><path d="M6 3.500h11a1 1 0 0 1 1 1V20H8a2 2 0 0 1-2-2V3.500Z" /><path d="M6 17.500a2 2 0 0 1 2-2h10" /><path d="M9.500 7.500h5" /><path d="M9.500 11h5" /></>,
  listening: <><path d="M4 14v-2a8 8 0 0 1 16 0v2" /><rect x="3.500" y="13.500" width="4" height="6.500" rx="2" /><rect x="16.500" y="13.500" width="4" height="6.500" rx="2" /></>,
  writing: <><path d="M4 20l1-4.500L16 4.500a2.100 2.100 0 0 1 3 3L8.500 18.500 4 20Z" /><path d="m14 6.500 3 3" /></>,
  mic: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.500 11.500a6.500 6.500 0 0 0 13 0" /><path d="M12 18v3" /></>,
  spark: <><path d="M12 3.500c.7 4.6 2.4 6.3 7 7-4.600.7-6.300 2.400-7 7-.7-4.600-2.400-6.300-7-7 4.600-.7 6.300-2.400 7-7Z" /><path d="M18.500 16.500v4" /><path d="M16.500 18.500h4" /></>,
  bell: <><path d="M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15L6 16Z" /><path d="M10 20.500a2.200 2.200 0 0 0 4 0" /></>,
  flame: <path d="M12 3c.5 3.500 6 5.500 6 11a6 6 0 0 1-12 0c0-2.500 1-4 2.500-5.500.2 2 1 3 2 3.500C10 9 10.500 5.500 12 3Z" />,
  bolt: <path d="M13 3 5.500 13.500H11L10 21l8-11h-5.500L13 3Z" />,
  check: <path d="m5 12.500 4.500 4.500L19 7.500" />,
  x: <><path d="M6 6l12 12" /><path d="M18 6 6 18" /></>,
  back: <path d="M14.500 5.500 8 12l6.500 6.500" />,
  next: <path d="M9.500 5.500 16 12l-6.500 6.500" />,
  play: <path d="M8 5.500v13l10.500-6.500L8 5.500Z" fill="currentColor" />,
  pause: <><path d="M8.500 6v12" strokeWidth="3" /><path d="M15.500 6v12" strokeWidth="3" /></>,
  stop: <rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor" />,
  volume: <><path d="M4 9.500v5h3.500L13 19V5L7.500 9.500H4Z" /><path d="M16.500 9a4.500 4.500 0 0 1 0 6" /><path d="M19 6.500a8 8 0 0 1 0 11" /></>,
  replay: <><path d="M5 12a7 7 0 1 0 2.200-5.100" /><path d="M5 4v4h4" /></>,
  copy: <><rect x="9" y="9" width="11" height="11" rx="2.500" /><path d="M5 15V6a2 2 0 0 1 2-2h9" /></>,
  send: <><path d="M4 12 20 4l-4 16-4.500-6.500L4 12Z" /><path d="M11.500 13.500 20 4" /></>,
  help: <><circle cx="12" cy="12" r="8.5" /><path d="M9.6 9.5a2.5 2.5 0 1 1 3.6 2.3c-.8.4-1.2.9-1.2 1.7" /><path d="M12 16.6v.1" strokeWidth="2.4" /></>,
  arrow: <><path d="M4.5 12h15" /><path d="m13.5 6 6 6-6 6" /></>,
  search: <><circle cx="11" cy="11" r="6.500" /><path d="m16 16 4.500 4.500" /></>,
  plus: <><path d="M12 5v14" /><path d="M5 12h14" /></>,
  settings: <><path d="M10.3 3.5h3.4l.6 2.5 1.7 1 2.5-.7 1.7 2.9-1.8 1.8v2l1.8 1.8-1.7 2.9-2.5-.7-1.7 1-.6 2.5h-3.4L9.7 18 8 17l-2.5.7-1.7-2.9L5.6 13v-2L3.8 9.2l1.7-2.9L8 7l1.7-1Z" /><circle cx="12" cy="12" r="2.8" /></>,
  trophy: <><path d="M8 4h8v5a4 4 0 0 1-8 0V4Z" /><path d="M8 6H5c0 3 1.500 4.500 3.500 4.500M16 6h3c0 3-1.500 4.500-3.500 4.500" /><path d="M12 13v4M8.500 20h7M10 17h4" /></>,
  target: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="4" /><circle cx="12" cy="12" r="0.8" fill="currentColor" /></>,
  clock: <><circle cx="12" cy="12" r="8" /><path d="M12 8v4.500l3 2" /></>,
  upload: <><path d="M12 15V4.500" /><path d="m7.500 9 4.500-4.500L16.500 9" /><path d="M5 15v4h14v-4" /></>,
  download: <><path d="M12 4.500V15" /><path d="m7.500 10.500 4.500 4.500 4.500-4.500" /><path d="M5 17v2.500h14V17" /></>,
  trash: <><path d="M5 7h14" /><path d="M10 4h4" /><path d="M7 7l1 13h8l1-13" /></>,
  shield: <><path d="M12 3.500 19 6v5.500c0 4.500-2.800 7.500-7 9-4.200-1.500-7-4.500-7-9V6l7-2.500Z" /><path d="m9 12 2.200 2.200L15.500 10" /></>,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 22, className }: { name: IconName; size?: number; className?: string }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" style={{ flex: "none" }}>
      {PATHS[name]}
    </svg>
  );
}
