import { useEffect, useState } from "react";
import { api, authenticate } from "./api/client";
import { getInitData, haptic, initTelegram, isInsideTelegram, webApp } from "./telegram/webapp";
import { normalizeLang, type Lang } from "./i18n";
import { LangProvider, useLang } from "./i18n/context";
import { Onboarding } from "./screens/Onboarding";
import { Placement } from "./screens/Placement";
import { Today } from "./screens/Today";
import { Courses } from "./screens/Courses";
import { Lesson } from "./screens/Lesson";
import { Reading } from "./screens/Reading";
import { Writing } from "./screens/Writing";
import { Vocab } from "./screens/Vocab";
import { Review } from "./screens/Review";
import { Progress } from "./screens/Progress";
import { Settings } from "./screens/Settings";
import { Admin } from "./screens/Admin";
import { Profile } from "./screens/Profile";
import { Speaking } from "./screens/Speaking";

export interface Me {
  id: number; interface_language: Lang; learning_goal: string | null; target_level: string | null;
  diagnosed_level: string | null; onboarding_completed: boolean; timezone: string;
  daily_new_words_goal: number; daily_goal_target: number; pause_new_words: boolean;
  streak: number; total_xp: number; consent_given: boolean; admin_role: string | null;
}

export type Route =
  | { name: "today" } | { name: "courses" } | { name: "lesson"; id: number }
  | { name: "reading" } | { name: "writing" } | { name: "vocab" } | { name: "review" }
  | { name: "progress" } | { name: "settings" } | { name: "admin" }
  | { name: "placement" } | { name: "profile" } | { name: "speaking" };

const TABS: { name: Route["name"]; icon: string; key: string }[] = [
  { name: "today", icon: "🏠", key: "today_title" },
  { name: "courses", icon: "🎬", key: "courses" },
  { name: "reading", icon: "📖", key: "reading_title" },
  { name: "writing", icon: "✍️", key: "writing_title" },
  { name: "vocab", icon: "📚", key: "vocab_title" },
  { name: "progress", icon: "📈", key: "progress_title" },
  { name: "settings", icon: "⚙️", key: "settings_title" },
];

export default function App() {
  const [lang, setLang] = useState<Lang>("en");
  const [me, setMe] = useState<Me | null>(null);
  const [phase, setPhase] = useState<"loading" | "onboarding" | "placement" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState<Route>({ name: "today" });
  const [offline, setOffline] = useState(!navigator.onLine);

  useEffect(() => {
    const on = () => setOffline(false); const off = () => setOffline(true);
    window.addEventListener("online", on); window.addEventListener("offline", off);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);

  async function reloadMe() { const m = await api<Me>("/me"); setMe(m); return m; }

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
  }, []);

  // Telegram BackButton
  useEffect(() => {
    const wa = webApp();
    const handler = () => { if (route.name === "lesson" || route.name === "review" || route.name === "admin" || route.name === "placement" || route.name === "profile" || route.name === "speaking") { setRoute({ name: "today" }); } else { wa?.BackButton?.hide(); } };
    if (route.name === "today" || route.name === "courses" || route.name === "reading" || route.name === "writing" || route.name === "vocab" || route.name === "progress" || route.name === "settings") wa?.BackButton?.hide();
    else { wa?.BackButton?.show(); wa?.BackButton?.onClick(handler); }
    return () => { wa?.BackButton?.offClick(handler); };
  }, [route]);

  return (
    <LangProvider initial={lang}>
      <AppShell
        me={me} phase={phase} error={error} route={route} setRoute={setRoute} offline={offline}
        onLangChange={setLang} reloadMe={reloadMe} onPhase={setPhase}
      />
    </LangProvider>
  );
}

function AppShell(props: {
  me: Me | null; phase: string; error: string | null; route: Route; setRoute: (r: Route) => void; offline: boolean;
  onLangChange: (l: Lang) => void; reloadMe: () => Promise<Me>; onPhase: (p: "onboarding" | "placement" | "ready") => void;
}) {
  const { t } = useLang();
  const { me, phase, error, route, setRoute, offline } = props;

  if (phase === "loading") return <div className="app spinner">{t("loading")}</div>;
  if (phase === "error") return <div className="app"><div className="card error"><p>{t("auth_failed")}</p><p className="hint">{error}</p></div></div>;

  if (phase === "onboarding") return <div className="app"><Onboarding me={me!} onDone={async () => { await props.reloadMe(); props.onPhase("placement"); }} onLangChange={props.onLangChange} /></div>;
  if (phase === "placement") return <div className="app"><Placement onDone={async () => { await props.reloadMe(); props.onPhase("ready"); setRoute({ name: "today" }); }} onSkip={async () => { await props.reloadMe(); props.onPhase("ready"); setRoute({ name: "today" }); }} /></div>;

  // ready
  let screen: React.ReactNode = null;
  switch (route.name) {
    case "today": screen = <Today me={me!} go={setRoute} />; break;
    case "courses": screen = <Courses go={setRoute} />; break;
    case "lesson": screen = <Lesson id={route.id} back={() => setRoute({ name: "courses" })} />; break;
    case "reading": screen = <Reading />; break;
    case "writing": screen = <Writing />; break;
    case "vocab": screen = <Vocab go={setRoute} />; break;
    case "review": screen = <Review back={() => setRoute({ name: "vocab" })} />; break;
    case "progress": screen = <Progress me={me!} go={setRoute} />; break;
    case "settings": screen = <Settings me={me!} onChange={props.reloadMe} />; break;
    case "admin": screen = <Admin me={me!} />; break;
    case "placement": screen = <Placement onDone={async () => { await props.reloadMe(); setRoute({ name: "progress" }); }} onSkip={async () => { await props.reloadMe(); setRoute({ name: "progress" }); }} />; break;
    case "profile": screen = <Profile me={me!} go={setRoute} />; break;
    case "speaking": screen = <Speaking />; break;
  }

  return (
    <div className="app">
      {offline && <div className="card" role="alert">{t("offline")}</div>}
      <header className="row spread">
        <h1>{t("app_title")}</h1>
        <span className="row" style={{ gap: 6 }}>
          {me?.admin_role && route.name !== "admin" && <button className="ghost" onClick={() => setRoute({ name: "admin" })}>{t("admin_title")}</button>}
          {route.name !== "profile" && <button className="ghost" onClick={() => setRoute({ name: "profile" })} aria-label={t("profile_title")}>👤</button>}
        </span>
      </header>
      <main>{screen}</main>
      <nav className="nav" aria-label="Main">
        {TABS.map((tab) => (
          <button key={tab.name} className={route.name === tab.name ? "active" : ""} onClick={() => { haptic("light"); setRoute({ name: tab.name } as Route); }} aria-label={t(tab.key as never)}>
            <span aria-hidden>{tab.icon}</span><br />{t(tab.key as never)}
          </button>
        ))}
      </nav>
    </div>
  );
}


