import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Lang } from "../i18n";
import { haptic } from "../telegram/webapp";
import { Icon } from "../components/ma/icons";
import { useRewards } from "../components/ma/rewards";
import { CEFR, PageHead, Section, Sheet, Skeleton } from "../components/ma/ui";
import type { Me, Nav } from "../App";
import { GOALS } from "./Profile";

interface ReminderPref { enabled: boolean; timezone: string; reminder_time_local: string; days_of_week: number[]; quiet_start_local?: string | null; quiet_end_local?: string | null; daily_reminder: boolean; review_due: boolean; goal_reminder: boolean; inactivity: boolean; lesson_incomplete: boolean; new_content: boolean; milestone: boolean; max_per_day: number; pause_until?: string | null; }

const TOGGLES = ["daily_reminder", "review_due", "goal_reminder", "inactivity", "lesson_incomplete", "new_content", "milestone"] as const;

// backend weekdays: 0 = Monday
function dayName(i: number, lang: string) {
  return new Intl.DateTimeFormat(lang, { weekday: "short", timeZone: "UTC" }).format(Date.UTC(2024, 0, 1 + i));
}

export function Settings({ me, nav, onChange, onLangChange }: { me: Me; nav: Nav; onChange: () => Promise<Me>; onLangChange: (l: Lang) => void }) {
  const { t, lang, setLang } = useLang();
  const { toast } = useRewards();
  const [pref, setPref] = useState<ReminderPref | null>(null);
  const [form, setForm] = useState({
    interface_language: me.interface_language, learning_goal: me.learning_goal ?? "general", target_level: me.target_level ?? "B1",
    timezone: me.timezone, daily_new_words_goal: me.daily_new_words_goal, daily_goal_target: me.daily_goal_target, pause_new_words: me.pause_new_words,
  });
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const set = <K extends keyof typeof form>(k: K, v: (typeof form)[K]) => setForm((f) => ({ ...f, [k]: v }));

  useEffect(() => { api<ReminderPref>("/me/reminders").then(setPref).catch((e) => toast((e as Error).message, "error")); }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    try { await action(); haptic("success"); }
    catch (e) { toast((e as Error).message, "error"); haptic("error"); }
    finally { setBusy(false); }
  }

  const saveProfile = () => run(async () => {
    await api("/me", { method: "PATCH", body: form });
    setLang(form.interface_language); onLangChange(form.interface_language);
    await onChange();
    toast(t("saved"));
  });
  const saveReminders = () => run(async () => {
    const { pause_until: _unchanged, ...body } = pref!;
    setPref(await api<ReminderPref>("/me/reminders", { method: "PUT", body }));
    toast(t("saved"));
  });
  const pause = () => run(async () => { setPref(await api<ReminderPref>("/me/reminders/pause?hours=24", { method: "POST" })); toast(t("paused_24h")); });
  const resume = () => run(async () => { setPref(await api<ReminderPref>("/me/reminders/resume", { method: "POST" })); toast(t("resumed")); });
  const exportData = () => run(async () => { download("my-data.json", JSON.stringify(await api("/me/export"), null, 2)); });
  const deleteAccount = () => run(async () => {
    await api("/me", { method: "DELETE" });
    try { sessionStorage.clear(); localStorage.clear(); } catch { /* ignore */ }
    location.reload();
  });

  return (
    <div className="m-stack m-stack--loose">
      <PageHead title={t("settings_title")} onBack={nav.back} />

      <Section title={t("learning_prefs")}>
        <div className="m-panel m-stack">
          <div className="m-field">
            <label htmlFor="goal">{t("learning_goal")}</label>
            <select id="goal" className="m-input" value={form.learning_goal} onChange={(e) => set("learning_goal", e.target.value)}>
              {GOALS.map((g) => <option key={g} value={g}>{t(`goal_${g}`)}</option>)}
            </select>
          </div>
          <div className="m-field">
            <label htmlFor="target">{t("target_level")}</label>
            <select id="target" className="m-input" value={form.target_level} onChange={(e) => set("target_level", e.target.value)}>
              {CEFR.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="m-field">
            <label htmlFor="dw">{t("daily_new_words_goal")}: <strong className="m-num">{form.daily_new_words_goal}</strong></label>
            <input id="dw" type="range" className="m-range" min={0} max={50} value={form.daily_new_words_goal} onChange={(e) => set("daily_new_words_goal", Number(e.target.value))} />
          </div>
          <div className="m-field">
            <label htmlFor="dg">{t("daily_activity_goal")}: <strong className="m-num">{form.daily_goal_target}</strong></label>
            <input id="dg" type="range" className="m-range" min={1} max={50} value={form.daily_goal_target} onChange={(e) => set("daily_goal_target", Number(e.target.value))} />
          </div>
          <Toggle label={t("pause_new_words")} v={form.pause_new_words} set={(v) => set("pause_new_words", v)} />
          <div className="m-field">
            <label htmlFor="lang">{t("choose_language")}</label>
            <select id="lang" className="m-input" value={form.interface_language} onChange={(e) => set("interface_language", e.target.value as Lang)}>
              <option value="en">English</option><option value="ru">Русский</option><option value="uz">O'zbek</option>
            </select>
          </div>
          <div className="m-field">
            <label htmlFor="tz">{t("timezone")}</label>
            <input id="tz" className="m-input" autoCapitalize="none" value={form.timezone} onChange={(e) => set("timezone", e.target.value)} />
          </div>
          <button className="m-btn m-btn--primary" disabled={busy} onClick={saveProfile}>{t("save")}</button>
        </div>
      </Section>

      <Section title={t("reminders_title")}>
        <p className="m-sub m-small">{t("reminders_hint")}</p>
        {!pref ? <Skeleton rows={1} height={200} /> : (
          <div className="m-panel m-stack">
            <Toggle label={t("enable_reminders")} v={pref.enabled} set={(v) => setPref({ ...pref, enabled: v })} />
            <div className="m-field">
              <label htmlFor="rt">{t("reminder_time")}</label>
              <input id="rt" type="time" className="m-input" value={pref.reminder_time_local} onChange={(e) => setPref({ ...pref, reminder_time_local: e.target.value })} />
            </div>
            <div className="m-field">
              <label htmlFor="rtz">{t("timezone")}</label>
              <input id="rtz" className="m-input" autoCapitalize="none" value={pref.timezone} onChange={(e) => setPref({ ...pref, timezone: e.target.value })} />
            </div>
            <div className="m-field">
              <span className="m-label" id="days-label">{t("days_of_week")}</span>
              <div className="m-chips" role="group" aria-labelledby="days-label">
                {[0, 1, 2, 3, 4, 5, 6].map((i) => (
                  <button key={i} className="m-chip" aria-pressed={pref.days_of_week.includes(i)}
                    onClick={() => setPref({ ...pref, days_of_week: pref.days_of_week.includes(i) ? pref.days_of_week.filter((x) => x !== i) : [...pref.days_of_week, i] })}>
                    {dayName(i, lang)}
                  </button>
                ))}
              </div>
            </div>
            <div className="m-field">
              <span className="m-label">{t("quiet_hours")}</span>
              <div className="m-row-flex">
                <input type="time" className="m-input" aria-label={t("quiet_from")} value={pref.quiet_start_local ?? ""} onChange={(e) => setPref({ ...pref, quiet_start_local: e.target.value || null })} />
                <input type="time" className="m-input" aria-label={t("quiet_to")} value={pref.quiet_end_local ?? ""} onChange={(e) => setPref({ ...pref, quiet_end_local: e.target.value || null })} />
              </div>
            </div>
            <div className="m-field">
              <label htmlFor="mpd">{t("max_per_day")}: <strong className="m-num">{pref.max_per_day}</strong></label>
              <input id="mpd" type="range" className="m-range" min={0} max={5} value={pref.max_per_day} onChange={(e) => setPref({ ...pref, max_per_day: Number(e.target.value) })} />
            </div>
            <div>{TOGGLES.map((k) => <Toggle key={k} label={t(`notif_${k}`)} v={pref[k]} set={(v) => setPref({ ...pref, [k]: v })} />)}</div>
            <button className="m-btn m-btn--primary" disabled={busy} onClick={saveReminders}>{t("save")}</button>
            <div className="m-row-flex">
              <button className="m-btn m-grow" disabled={busy} onClick={pause}>{t("pause_reminders")}</button>
              <button className="m-btn m-grow" disabled={busy} onClick={resume}>{t("resume_reminders")}</button>
            </div>
          </div>
        )}
      </Section>

      <Section title={t("account")}>
        <div className="m-panel m-stack m-stack--tight">
          <p className="m-muted">{t("profile_privacy_hint_settings")}</p>
          <button className="m-btn" disabled={busy} onClick={exportData}><Icon name="download" size={18} />{t("export_data")}</button>
          <button className="m-btn m-btn--danger" onClick={() => setConfirming(true)}><Icon name="trash" size={18} />{t("delete_account")}</button>
        </div>
      </Section>

      {confirming && (
        <Sheet title={t("delete_account")} onClose={() => setConfirming(false)}>
          <div className="m-stack">
            <p>{t("delete_confirm")}</p>
            <button className="m-btn m-btn--danger" disabled={busy} onClick={deleteAccount}>{t("delete_account")}</button>
            <button className="m-btn" onClick={() => setConfirming(false)}>{t("cancel")}</button>
          </div>
        </Sheet>
      )}
    </div>
  );
}

function Toggle({ label, v, set }: { label: string; v: boolean; set: (v: boolean) => void }) {
  return <label className="m-switch"><span>{label}</span><input type="checkbox" role="switch" checked={v} onChange={(e) => set(e.target.checked)} /></label>;
}

function download(name: string, content: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type: "application/json" }));
  a.download = name; a.click();
  URL.revokeObjectURL(a.href);
}
