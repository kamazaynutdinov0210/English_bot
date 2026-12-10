import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Lang } from "../i18n";
import { haptic } from "../telegram/webapp";
import { Card } from "../components/ui";
import type { Me } from "../App";

const CEFR = ["A1", "A2", "B1", "B2", "C1", "C2"];

export function Onboarding({ me, onDone, onLangChange }: { me: Me; onDone: () => Promise<void>; onLangChange: (l: Lang) => void }) {
  const { t, lang, setLang } = useLang();
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [acceptPrivacy, setAcceptPrivacy] = useState(false);
  const [goal, setGoal] = useState("general");
  const [target, setTarget] = useState("B1");
  const [dailyWords, setDailyWords] = useState(me.daily_new_words_goal || 5);
  const [reminders, setReminders] = useState(false);
  const [reminderTime, setReminderTime] = useState("19:00");
  const [timezone, setTimezone] = useState(me.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function finish() {
    if (!acceptTerms || !acceptPrivacy) { setError(t("accept_terms")); return; }
    setBusy(true); setError(null);
    try {
      await api("/auth/consent", { method: "POST", body: { accept_terms: true, accept_privacy: true } });
      await api("/me", { method: "PATCH", body: { interface_language: lang, learning_goal: goal, target_level: target, timezone, daily_new_words_goal: dailyWords, onboarding_completed: true } });
      if (reminders) {
        await api("/me/reminders", { method: "PUT", body: { enabled: true, timezone, reminder_time_local: reminderTime } });
      }
      haptic("success");
      await onDone();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div>
      <h1>{t("onboarding_title")}</h1>
      <p className="muted">{t("onboarding_intro")}</p>

      <Card>
        <label htmlFor="lang">{t("choose_language")}</label>
        <select id="lang" value={lang} onChange={(e) => { const l = e.target.value as Lang; setLang(l); onLangChange(l); api("/me", { method: "PATCH", body: { interface_language: l } }).catch(() => {}); }}>
          <option value="en">English</option><option value="ru">Русский</option><option value="uz">O'zbek</option>
        </select>
      </Card>

      <Card>
        <label className="row"><input type="checkbox" style={{ width: "auto" }} checked={acceptTerms} onChange={(e) => setAcceptTerms(e.target.checked)} /> {t("accept_terms")}</label>
        <label className="row"><input type="checkbox" style={{ width: "auto" }} checked={acceptPrivacy} onChange={(e) => setAcceptPrivacy(e.target.checked)} /> {t("accept_privacy")}</label>
      </Card>

      <Card>
        <label htmlFor="goal">{t("learning_goal")}</label>
        <select id="goal" value={goal} onChange={(e) => setGoal(e.target.value)}>
          <option value="daily">{t("goal_daily")}</option><option value="work">{t("goal_work")}</option>
          <option value="study">{t("goal_study")}</option><option value="travel">{t("goal_travel")}</option><option value="general">{t("goal_general")}</option>
        </select>
        <label htmlFor="target">{t("target_level")}</label>
        <select id="target" value={target} onChange={(e) => setTarget(e.target.value)}>{CEFR.map((c) => <option key={c} value={c}>{c}</option>)}</select>
        <label htmlFor="words">{t("daily_words")}: {dailyWords}</label>
        <input id="words" type="range" min={0} max={50} step={1} value={dailyWords} onChange={(e) => setDailyWords(Number(e.target.value))} />
      </Card>

      <Card>
        <div className="switch"><span>{t("reminders_optin")}</span><input type="checkbox" style={{ width: "auto" }} checked={reminders} onChange={(e) => setReminders(e.target.checked)} /></div>
        <p className="hint">{t("reminders_optin_hint")}</p>
        {reminders && (<>
          <label htmlFor="rt">{t("reminder_time")}</label><input id="rt" type="time" value={reminderTime} onChange={(e) => setReminderTime(e.target.value)} />
          <label htmlFor="tz">{t("timezone")}</label><input id="tz" value={timezone} onChange={(e) => setTimezone(e.target.value)} />
        </>)}
      </Card>

      {error && <p className="error">{error}</p>}
      <button className="block" disabled={busy || !acceptTerms || !acceptPrivacy} onClick={finish}>{t("continue")}</button>
    </div>
  );
}
