import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, authenticate } from "./api/client";
import { getInitData, haptic, initTelegram, isInsideTelegram, setChromeColor, webApp } from "./telegram/webapp";
import { normalizeLang, type Key, type Lang } from "./i18n";
import { LangProvider, useLang } from "./i18n/context";
import { Brand } from "./components/ma/art";
import { HelpSheet } from "./components/ma/help";
import { Icon, type IconName } from "./components/ma/icons";
import { RewardsProvider } from "./components/ma/rewards";
import { Skeleton } from "./components/ma/ui";
import { Onboarding } from "./screens/Onboarding";
import { Placement } from "./screens/Placement";
import { Today } from "./screens/Today";
import { Learn } from "./screens/Learn";
import { Grammar } from "./screens/Grammar";
import { Courses } from "./screens/Courses";
import { Lesson } from "./screens/Lesson";
import { Reading } from "./screens/Reading";
import { Writing } from "./screens/Writing";
import { Vocab } from "./screens/Vocab";
import { Review } from "./screens/Review";
import { Progress, type ProgressTab } from "./screens/Progress";
import { Settings } from "./screens/Settings";
import { Admin } from "./screens/Admin";
import { Profile } from "./screens/Profile";
import { Speaking } from "./screens/Speaking";
import { Assistant, type AssistantContext } from "./screens/Assistant";

export interface Me {
  id: number; interface_language: Lang; learning_goal: string | null; target_level: string | null;
  diagnosed_level: string | null; onboarding_completed: boolean; timezone: string;
  daily_new_words_goal: number; daily_goal_target: number; pause_new_words: boolean;
  streak: number; total_xp: number; consent_given: boolean; admin_role: string | null;
  first_name?: string | null; username?: string | null;
}

export type Route =
  | { name: "today" } | { name: "learn" } | { name: "grammar" } | { name: "courses" } | { name: "lesson"; id: number }
  | { name: "reading"; id?: number } | { name: "writing"; id?: number } | { name: "vocab" } | { name: "review" }
  | { name: "progress"; tab?: ProgressTab } | { name: "settings" } | { name: "admin" }
  | { name: "placement" } | { name: "profile" } | { name: "speaking"; id?: string }
  | { name: "assistant"; context?: AssistantContext };

export interface Nav { go: (r: Route) => void; back: (() => void) | undefined; }

type TabName = "today" | "learn" | "vocab" | "progress" | "profile";

// Phones show four tabs, as in the design; there Vocabulary opens from Home and Learn.
const TABS: { name: TabName; icon: IconName; key: Key; sideOnly?: boolean }[] = [
  { name: "today", icon: "home", key: "nav_home" },
  { name: "learn", icon: "learn", key: "nav_learn" },
  { name: "vocab", icon: "words", key: "vocab_title", sideOnly: true },
  { name: "progress", icon: "chart", key: "nav_progress" },
  { name: "profile", icon: "user", key: "profile_title" },
];

const TAB_OF: Record<Route["name"], TabName> = {
  today: "today", learn: "learn", grammar: "learn", courses: "learn", lesson: "learn", reading: "learn", writing: "learn",
  speaking: "learn", assistant: "learn", vocab: "vocab", review: "vocab", progress: "progress", placement: "progress",
  profile: "profile", settings: "profile", admin: "profile",
};

export default function App() {
  const [lang, setLang] = useState<Lang>("en");
  const [me, setMe] = useState<Me | null>(null);
  const [phase, setPhase] = useState<"loading" | "onboarding" | "placement" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [stack, setStack] = useState<Route[]>([{ name: "today" }]);
  const [move, setMove] = useState<"tab" | "push" | "pop">("tab"); // which way the next screen slides in
  const [offline, setOffline] = useState(!navigator.onLine);
  const route = stack[stack.length - 1];

  useEffect(() => {
    const on = () => setOffline(false); const off = () => setOffline(true);
    window.addEventListener("online", on); window.addEventListener("offline", off);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);

  const reloadMe = useCallback(async () => { const m = await api<Me>("/me"); setMe(m); return m; }, []);

  const go = useCallback((r: Route) => { setMove("push"); setStack((s) => [...s, r]); }, []);
  const reset = useCallback((r: Route) => { setMove("tab"); setStack([r]); }, []);
  const back = useCallback(() => { setMove("pop"); setStack((s) => (s.length > 1 ? s.slice(0, -1) : [{ name: "today" }])); }, []);

  useEffect(() => {
    initTelegram();
    (async () => {
      try {
        if (!isInsideTelegram()) {
          // dev outside Telegram: no valid initData → cannot auth (server verifies). Show clear state.
          setError("not_in_telegram");
          setPhase("error");
          return;
        }
        await authenticate(getInitData());
        const m = await reloadMe();
        setLang(normalizeLang(m.interface_language));
        setPhase(m.onboarding_completed ? "ready" : "onboarding");
      } catch (e) {
        setError((e as Error).message);
        setPhase("error");
      }
    })();
  }, [reloadMe]);

  // Student screens are Midnight Academy; the Admin CMS keeps the Telegram theme it had before.
  const isAdmin = route.name === "admin";
  useEffect(() => {
    document.documentElement.classList.toggle("ma-mode", !isAdmin);
    setChromeColor(isAdmin ? null : "#030820");
  }, [isAdmin]);

  // Telegram BackButton
  const canBack = phase === "ready" && stack.length > 1;
  useEffect(() => {
    const wa = webApp();
    if (!canBack) { wa?.BackButton?.hide(); return; }
    wa?.BackButton?.show(); wa?.BackButton?.onClick(back);
    return () => { wa?.BackButton?.offClick(back); };
  }, [canBack, back]);

  useEffect(() => { window.scrollTo(0, 0); }, [route]);

  return (
    <LangProvider initial={lang}>
      <AppShell
        me={me} phase={phase} error={error} route={route} move={move} go={go} reset={reset} back={canBack ? back : undefined} offline={offline}
        onLangChange={setLang} reloadMe={reloadMe} onPhase={setPhase}
      />
    </LangProvider>
  );
}

/** Hides the bottom bar while the on-screen keyboard is likely open. */
function useKeyboardOpen(route: Route): boolean {
  const [open, setOpen] = useState(false);
  // a focused field removed by navigation does not reliably fire focusout
  useEffect(() => { if (!document.activeElement?.matches("input, textarea")) setOpen(false); }, [route]);
  useEffect(() => {
    if (!window.matchMedia("(pointer: coarse)").matches) return;
    const typing = (el: EventTarget | null) =>
      el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && ["text", "search", "email", "number", ""].includes(el.type));
    const onIn = (e: FocusEvent) => setOpen(typing(e.target));
    const onOut = (e: FocusEvent) => { if (!typing(e.relatedTarget)) setOpen(false); };
    document.addEventListener("focusin", onIn);
    document.addEventListener("focusout", onOut);
    return () => { document.removeEventListener("focusin", onIn); document.removeEventListener("focusout", onOut); };
  }, []);
  return open;
}

function AppShell(props: {
  me: Me | null; phase: string; error: string | null; route: Route; move: string; go: (r: Route) => void; reset: (r: Route) => void;
  back: (() => void) | undefined; offline: boolean;
  onLangChange: (l: Lang) => void; reloadMe: () => Promise<Me>; onPhase: (p: "onboarding" | "placement" | "ready") => void;
}) {
  const { t } = useLang();
  const { me, phase, error, route, move, go, reset, back, offline } = props;
  const kbOpen = useKeyboardOpen(route);
  const [help, setHelp] = useState(false);

  const bare = (children: ReactNode) => <div className={"ma" + (kbOpen ? " kb-open" : "")} style={{ paddingLeft: 0 }}><main className="m-main m-main--narrow">{children}</main></div>;

  if (phase === "loading") return bare(<Skeleton rows={4} height={96} />);
  if (phase === "error") {
    return bare(
      <div className="m-note m-note--bad" role="alert">
        <p>{t("auth_failed")}</p>
        <p className="m-muted">{error === "not_in_telegram" ? t("not_in_telegram") : error}</p>
      </div>,
    );
  }
  if (phase === "onboarding") return bare(<Onboarding me={me!} onDone={async () => { await props.reloadMe(); props.onPhase("placement"); }} onLangChange={props.onLangChange} />);

  const finishPlacement = async (next: "today" | "progress") => { await props.reloadMe(); props.onPhase("ready"); reset({ name: next }); };
  if (phase === "placement") return bare(<Placement onDone={() => finishPlacement("today")} onSkip={() => finishPlacement("today")} />);

  // Admin CMS: intentionally the previous chrome and styles.
  if (route.name === "admin") return <AdminShell me={me!} go={reset} offline={offline} />;

  const nav: Nav = { go, back };
  let screen: ReactNode = null;
  switch (route.name) {
    case "today": screen = <Today me={me!} nav={nav} />; break;
    case "learn": screen = <Learn nav={nav} />; break;
    case "grammar": screen = <Grammar nav={nav} />; break;
    case "courses": screen = <Courses nav={nav} />; break;
    case "lesson": screen = <Lesson key={route.id} id={route.id} nav={nav} />; break;
    case "reading": screen = <Reading id={route.id} nav={nav} />; break;
    case "writing": screen = <Writing id={route.id} nav={nav} />; break;
    case "speaking": screen = <Speaking id={route.id} nav={nav} />; break;
    case "assistant": screen = <Assistant context={route.context} nav={nav} />; break;
    case "vocab": screen = <Vocab nav={nav} />; break;
    case "review": screen = <Review nav={nav} />; break;
    case "progress": screen = <Progress tab={route.tab} nav={nav} />; break;
    case "settings": screen = <Settings me={me!} nav={nav} onChange={props.reloadMe} onLangChange={props.onLangChange} />; break;
    case "placement": screen = <Placement onDone={() => finishPlacement("progress")} onSkip={() => finishPlacement("progress")} />; break;
    case "profile": screen = <Profile me={me!} nav={nav} />; break;
  }

  const activeTab = TAB_OF[route.name];
  const openTab = (name: TabName | "settings") => { haptic("light"); reset({ name }); };
  const screenKey = route.name + ("id" in route ? String(route.id ?? "") : "");
  const current = (name: string) => (route.name === name ? "page" : route.name !== "settings" && activeTab === name ? "true" : undefined);

  return (
    <RewardsProvider onChange={props.reloadMe}>
      <div className={"ma" + (kbOpen ? " kb-open" : "")}>
        <nav className="m-side" aria-label={t("main_navigation")}>
          <Brand />
          {TABS.map((tab) => (
            <button key={tab.name} className="m-navitem" aria-current={current(tab.name)} onClick={() => openTab(tab.name)}><Icon name={tab.icon} />{t(tab.key)}</button>
          ))}
          <hr />
          <button className="m-navitem" aria-current={current("settings")} onClick={() => openTab("settings")}><Icon name="settings" />{t("settings_title")}</button>
          <button className="m-navitem" onClick={() => setHelp(true)}><Icon name="help" />{t("help")}</button>
          <LevelCard level={me!.diagnosed_level} onClick={() => (me!.diagnosed_level ? openTab("progress") : go({ name: "placement" }))} />
        </nav>
        <main className={"m-main" + (["today", "learn", "progress"].includes(route.name) ? "" : " m-main--narrow")}>
          {offline && <div className="m-note m-note--warn" role="alert" style={{ marginBottom: 12 }}>{t("offline")}</div>}
          <div className={`m-screen m-screen--${move}`} key={screenKey}>{screen}</div>
        </main>
        <nav className="m-tabs" aria-label={t("main_navigation")}>
          {TABS.filter((tab) => !tab.sideOnly).map((tab) => (
            <button key={tab.name} aria-current={(activeTab === "vocab" ? "learn" : activeTab) === tab.name ? "page" : undefined} onClick={() => openTab(tab.name)}>
              <Icon name={tab.icon} size={26} /><span>{t(tab.key)}</span>
            </button>
          ))}
        </nav>
        {help && <HelpSheet nav={nav} onClose={() => setHelp(false)} />}
      </div>
    </RewardsProvider>
  );
}

function LevelCard({ level, onClick }: { level: string | null; onClick: () => void }) {
  const { t } = useLang();
  return (
    <button className="m-levelcard" onClick={onClick}>
      <span>{t("cefr_level")}</span>
      <b>{level ?? "—"}</b>
      <span>{level ? t(`cefr_${level}` as Key) : t("start_placement")}</span>
      <svg viewBox="0 0 24 24" width="30" height="30" aria-hidden="true"><rect x="3" y="14" width="4.5" height="7" rx="1.2" /><rect x="9.8" y="9" width="4.5" height="12" rx="1.2" /><rect x="16.5" y="3" width="4.5" height="18" rx="1.2" /></svg>
    </button>
  );
}

const ADMIN_TABS: { name: Route["name"]; icon: string; key: Key }[] = [
  { name: "today", icon: "🏠", key: "today_title" },
  { name: "courses", icon: "🎬", key: "courses" },
  { name: "reading", icon: "📖", key: "reading_title" },
  { name: "writing", icon: "✍️", key: "writing_title" },
  { name: "vocab", icon: "📚", key: "vocab_title" },
  { name: "progress", icon: "📈", key: "progress_title" },
  { name: "settings", icon: "⚙️", key: "settings_title" },
];

function AdminShell({ me, go, offline }: { me: Me; go: (r: Route) => void; offline: boolean }) {
  const { t } = useLang();
  return (
    <div className="app">
      {offline && <div className="card" role="alert">{t("offline")}</div>}
      <header className="row spread">
        <h1>{t("app_title")}</h1>
        <button className="ghost" onClick={() => go({ name: "profile" })} aria-label={t("profile_title")}>👤</button>
      </header>
      <main><Admin me={me} /></main>
      <nav className="nav" aria-label="Main">
        {ADMIN_TABS.map((tab) => (
          <button key={tab.name} onClick={() => { haptic("light"); go({ name: tab.name } as Route); }} aria-label={t(tab.key)}>
            <span aria-hidden>{tab.icon}</span><br />{t(tab.key)}
          </button>
        ))}
      </nav>
    </div>
  );
}
