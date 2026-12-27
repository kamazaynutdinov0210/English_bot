/* Thin wrapper around official window.Telegram.WebApp. Never trust initDataUnsafe. */

export interface TelegramWebApp {
  initData: string;
  initDataUnsafe?: unknown;
  version?: string;
  platform?: string;
  colorScheme?: "light" | "dark";
  themeParams?: Record<string, string>;
  isExpanded?: boolean;
  viewportHeight?: number;
  viewportStableHeight?: number;
  safeAreaInset?: { top: number; bottom: number; left: number; right: number };
  contentSafeAreaInset?: { top: number; bottom: number; left: number; right: number };
  ready: () => void;
  expand: () => void;
  close: () => void;
  setHeaderColor?: (c: string) => void;
  setBackgroundColor?: (c: string) => void;
  enableClosingConfirmation?: () => void;
  disableClosingConfirmation?: () => void;
  BackButton?: { show: () => void; hide: () => void; onClick: (cb: () => void) => void; offClick: (cb: () => void) => void };
  MainButton?: { setText: (t: string) => void; show: () => void; hide: () => void; onClick: (cb: () => void) => void; offClick: (cb: () => void) => void; enable: () => void; disable: () => void };
  HapticFeedback?: { impactOccurred: (s: string) => void; notificationOccurred: (t: string) => void; selectionChanged: () => void };
  onEvent?: (name: string, cb: () => void) => void;
  openLink?: (url: string, opts?: { try_instant_view?: boolean }) => void;
  openTelegramLink?: (url: string) => void;
  showAlert?: (msg: string) => void;
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export function webApp(): TelegramWebApp | null {
  return window.Telegram?.WebApp ?? null;
}

export function isInsideTelegram(): boolean {
  const wa = webApp();
  return !!wa && typeof wa.initData === "string" && wa.initData.length > 0;
}

/** initData for server verification. NEVER read user from initDataUnsafe. */
export function getInitData(): string {
  return webApp()?.initData ?? "";
}

/** Profile picture from the same signed string the server checks. Shown to the learner only. */
export function userPhoto(): string | null {
  try {
    const url = (JSON.parse(new URLSearchParams(getInitData()).get("user") ?? "{}") as { photo_url?: unknown }).photo_url;
    return typeof url === "string" && url.startsWith("https://") ? url : null;
  } catch { return null; }
}

export function applyTelegramTheme(): void {
  const wa = webApp();
  const root = document.documentElement;
  const tp = wa?.themeParams ?? {};
  const map: Record<string, string> = {
    bg_color: "--tg-theme-bg-color",
    text_color: "--tg-theme-text-color",
    hint_color: "--tg-theme-hint-color",
    link_color: "--tg-theme-link-color",
    button_color: "--tg-theme-button-color",
    button_text_color: "--tg-theme-button-text-color",
    secondary_bg_color: "--tg-theme-secondary-bg-color",
    header_bg_color: "--tg-theme-header-bg-color",
    accent_text_color: "--tg-theme-accent-text-color",
    section_bg_color: "--tg-theme-section-bg-color",
    section_header_text_color: "--tg-theme-section-header-text-color",
    subtitle_text_color: "--tg-theme-subtitle-text-color",
    destructive_text_color: "--tg-theme-destructive-text-color",
  };
  for (const [k, cssVar] of Object.entries(map)) {
    if (tp[k]) root.style.setProperty(cssVar, tp[k]);
  }
  root.setAttribute("data-theme", wa?.colorScheme ?? "light");
  // safe areas
  const sa = wa?.safeAreaInset ?? { top: 0, bottom: 0, left: 0, right: 0 };
  root.style.setProperty("--safe-top", `${sa.top}px`);
  root.style.setProperty("--safe-bottom", `${sa.bottom}px`);
  root.style.setProperty("--safe-left", `${sa.left}px`);
  root.style.setProperty("--safe-right", `${sa.right}px`);
  // fullscreen mode: Telegram's own header controls overlap the content area
  root.style.setProperty("--content-safe-top", `${wa?.contentSafeAreaInset?.top ?? 0}px`);
  if (wa?.viewportStableHeight) root.style.setProperty("--tg-viewport-height", `${wa.viewportStableHeight}px`);
}

export function initTelegram(): void {
  const wa = webApp();
  if (!wa) return;
  wa.ready();
  wa.expand();
  applyTelegramTheme();
  wa.onEvent?.("themeChanged", applyTelegramTheme);
  wa.onEvent?.("safeAreaChanged", applyTelegramTheme);
  wa.onEvent?.("contentSafeAreaChanged", applyTelegramTheme);
  wa.onEvent?.("viewportChanged", applyTelegramTheme);
}

export function haptic(kind: "success" | "error" | "warning" | "light" = "light"): void {
  const wa = webApp();
  try {
    if (kind === "success" || kind === "error" || kind === "warning") wa?.HapticFeedback?.notificationOccurred(kind);
    else wa?.HapticFeedback?.impactOccurred("light");
  } catch { /* ignore */ }
}

/** Match Telegram's header/background to the app, or (null) hand them back to the user's theme. */
export function setChromeColor(color: string | null): void {
  const wa = webApp();
  try {
    wa?.setHeaderColor?.(color ?? "bg_color");
    wa?.setBackgroundColor?.(color ?? "bg_color");
  } catch { /* older clients */ }
}
