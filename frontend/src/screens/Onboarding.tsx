import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Lang } from "../i18n";
import { haptic } from "../telegram/webapp";
import { Robot } from "../components/ma/art";
import { CEFR, LevelPath, Range, Segmented } from "../components/ma/ui";
import type { Me } from "../App";
import { GOALS } from "./Profile";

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

  function changeLang(l: Lang) {
    setLang(l); onLangChange(l);
    api("/me", { method: "PATCH", body: { interface_language: l } }).catch(() => {});
  }

  return (
    <div className="m-stack m-stack--loose m-screen">
      <section className="m-hero m-welcome">
        <Robot />
        <h1 className="m-title">{t("onboarding_title")}</h1>
        <p className="m-sub">{t("onboarding_intro")}</p>
        <LevelPath target={target} />
      </section>

      <Segmented<Lang> label={t("choose_language")} value={lang} onChange={changeLang} options={[{ value: "en", label: "English" }, { value: "ru", label: "Русский" }, { value: "uz", label: "O'zbek" }]} />

      <div className="m-panel m-stack">
        <div className="m-field">
          <label htmlFor="goal">{t("learning_goal")}</label>
          <select id="goal" className="m-input" value={goal} onChange={(e) => setGoal(e.target.value)}>
            {GOALS.map((g) => <option key={g} value={g}>{t(`goal_${g}`)}</option>)}
          </select>
        </div>
        <div className="m-field">
          <span className="m-label">{t("target_level")}</span>
          <div className="m-chips" role="group" aria-label={t("target_level")}>
            {CEFR.map((c) => <button key={c} className="m-chip" aria-pressed={target === c} onClick={() => setTarget(c)}>{c}</button>)}
          </div>
        </div>
        <div className="m-field">
          <label htmlFor="words">{t("daily_words")}: <strong className="m-num">{dailyWords}</strong></label>
          <Range id="words" min={0} max={50} value={dailyWords} onChange={setDailyWords} />
        </div>
      </div>

      <div className="m-panel m-stack m-stack--tight">
        <label className="m-switch"><span>{t("reminders_optin")}</span><input type="checkbox" role="switch" checked={reminders} onChange={(e) => setReminders(e.target.checked)} /></label>
        <p className="m-muted">{t("reminders_optin_hint")}</p>
        {reminders && (
          <>
            <div className="m-field"><label htmlFor="rt">{t("reminder_time")}</label><input id="rt" type="time" className="m-input" value={reminderTime} onChange={(e) => setReminderTime(e.target.value)} /></div>
            <div className="m-field"><label htmlFor="tz">{t("timezone")}</label><input id="tz" className="m-input" value={timezone} onChange={(e) => setTimezone(e.target.value)} /></div>
          </>
        )}
      </div>

      <div className="m-panel">
        <label className="m-check"><input type="checkbox" checked={acceptTerms} onChange={(e) => setAcceptTerms(e.target.checked)} />{t("accept_terms")}</label>
        <label className="m-check"><input type="checkbox" checked={acceptPrivacy} onChange={(e) => setAcceptPrivacy(e.target.checked)} />{t("accept_privacy")}</label>
      </div>

      {error && <p className="m-note m-note--bad" role="alert">{error}</p>}
      <button className="m-btn m-btn--primary m-btn--block" disabled={busy || !acceptTerms || !acceptPrivacy} onClick={finish}>{t("continue")}</button>
    </div>
  );
}
