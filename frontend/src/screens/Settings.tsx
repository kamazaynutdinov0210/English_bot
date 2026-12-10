import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Lang } from "../i18n";
import { haptic } from "../telegram/webapp";
import { Card } from "../components/ui";
import type { Me } from "../App";

interface ReminderPref { enabled: boolean; timezone: string; reminder_time_local: string; days_of_week: number[]; quiet_start_local?: string | null; quiet_end_local?: string | null; daily_reminder: boolean; review_due: boolean; goal_reminder: boolean; inactivity: boolean; lesson_incomplete: boolean; new_content: boolean; milestone: boolean; max_per_day: number; }

const DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];

export function Settings({ me, onChange }: { me: Me; onChange: () => Promise<Me> }) {
  const { t, lang, setLang } = useLang();
  const [pref, setPref] = useState<ReminderPref | null>(null);
  const [saved, setSaved] = useState(false);
  const [lang_, setLang_] = useState<Lang>(me.interface_language);
  const [dailyWords, setDailyWords] = useState(me.daily_new_words_goal);
  const [pauseNew, setPauseNew] = useState(me.pause_new_words);
  const [tz, setTz] = useState(me.timezone);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => { api<ReminderPref>("/me/reminders").then(setPref).catch(() => {}); }, []);

  async function saveProfile() {
    await api("/me", { method: "PATCH", body: { interface_language: lang_, timezone: tz, daily_new_words_goal: dailyWords, pause_new_words: pauseNew } });
    setLang(lang_); haptic("success"); await onChange();
    setMsg(t("saved"));
  }

  async function saveReminders() {
    if (!pref) return;
    const r = await api<ReminderPref>("/me/reminders", { method: "PUT", body: pref }); setPref(r); haptic("success"); setSaved(true); setTimeout(() => setSaved(false), 1500);
  }

  async function doPause() { const r = await api<ReminderPref>(`/me/reminders/pause?hours=24`, { method: "POST", body: null }); setPref(r); }
  async function doResume() { const r = await api<ReminderPref>("/me/reminders/resume", { method: "POST", body: null }); setPref(r); }

  async function exportData() { const data = await api("/me/export"); download("my-data.json", JSON.stringify(data, null, 2)); }
  async function deleteAccount() { if (!confirm(t("delete_confirm"))) return; await api("/me", { method: "DELETE" }); try { sessionStorage.clear(); } catch { /* ignore */ } location.reload(); }

  return (
    <div>
      <h1>{t("settings_title")}</h1>

      <Card>
        <label htmlFor="lang">{t("choose_language")}</label>
        <select id="lang" value={lang_} onChange={(e) => setLang_(e.target.value as Lang)}><option value="en">English</option><option value="ru">Русский</option><option value="uz">O'zbek</option></select>
        <label htmlFor="tz">{t("timezone")}</label><input id="tz" value={tz} onChange={(e) => setTz(e.target.value)} />
        <label htmlFor="dw">{t("daily_new_words_goal")}: {dailyWords}</label><input id="dw" type="range" min={0} max={50} value={dailyWords} onChange={(e) => setDailyWords(Number(e.target.value))} />
        <div className="switch"><span>{t("pause_new_words")}</span><input type="checkbox" style={{ width: "auto" }} checked={pauseNew} onChange={(e) => setPauseNew(e.target.checked)} /></div>
        <button className="block" onClick={saveProfile}>{t("save")}</button>
        {msg && <p className="success">{msg}</p>}
      </Card>

      <Card>
        <h2>{t("reminders_title")}</h2>
        <p className="hint">{t("reminders_hint")}</p>
        {pref && (<>
          <div className="switch"><span>{t("enable_reminders")}</span><input type="checkbox" style={{ width: "auto" }} checked={pref.enabled} onChange={(e) => setPref({ ...pref, enabled: e.target.checked })} /></div>
          <label htmlFor="rt">{t("reminder_time")}</label><input id="rt" type="time" value={pref.reminder_time_local} onChange={(e) => setPref({ ...pref, reminder_time_local: e.target.value })} />
          <label htmlFor="rtz">{t("timezone")}</label><input id="rtz" value={pref.timezone} onChange={(e) => setPref({ ...pref, timezone: e.target.value })} />
          <label>{t("days_of_week")}</label>
          <div className="chips">{DAYS.map((d, i) => <button key={d} className={"chip" + (pref.days_of_week.includes(i) ? " active" : "")} onClick={() => { const days = pref.days_of_week.includes(i) ? pref.days_of_week.filter((x) => x !== i) : [...pref.days_of_week, i]; setPref({ ...pref, days_of_week: days }); }}>{d}</button>)}</div>
          <label>{t("quiet_hours")}</label>
          <div className="row"><input type="time" value={pref.quiet_start_local ?? ""} onChange={(e) => setPref({ ...pref, quiet_start_local: e.target.value || null })} /><span>→</span><input type="time" value={pref.quiet_end_local ?? ""} onChange={(e) => setPref({ ...pref, quiet_end_local: e.target.value || null })} /></div>
          <label htmlFor="mpd">{t("max_per_day")}: {pref.max_per_day}</label><input id="mpd" type="range" min={0} max={5} value={pref.max_per_day} onChange={(e) => setPref({ ...pref, max_per_day: Number(e.target.value) })} />
          <Toggle label={t("notif_daily_reminder")} v={pref.daily_reminder} set={(v) => setPref({ ...pref, daily_reminder: v })} />
          <Toggle label={t("notif_review_due")} v={pref.review_due} set={(v) => setPref({ ...pref, review_due: v })} />
          <Toggle label={t("notif_goal_reminder")} v={pref.goal_reminder} set={(v) => setPref({ ...pref, goal_reminder: v })} />
          <Toggle label={t("notif_inactivity")} v={pref.inactivity} set={(v) => setPref({ ...pref, inactivity: v })} />
          <Toggle label={t("notif_lesson_incomplete")} v={pref.lesson_incomplete} set={(v) => setPref({ ...pref, lesson_incomplete: v })} />
          <Toggle label={t("notif_new_content")} v={pref.new_content} set={(v) => setPref({ ...pref, new_content: v })} />
          <Toggle label={t("notif_milestone")} v={pref.milestone} set={(v) => setPref({ ...pref, milestone: v })} />
          <div className="row"><button className="block" onClick={saveReminders}>{t("save")}</button></div>
          {saved && <p className="success">{t("saved")}</p>}
          <div className="row"><button className="secondary" onClick={doPause}>{t("pause_reminders")}</button><button className="secondary" onClick={doResume}>{t("resume_reminders")}</button></div>
        </>)}
      </Card>

      <Card>
        <h2>{t("account")}</h2>
        <p className="hint">{t("disclaimer_short")}</p>
        <button className="secondary block" onClick={exportData}>{t("export_data")}</button>
        <button className="danger block" style={{ marginTop: 8 }} onClick={deleteAccount}>{t("delete_account")}</button>
      </Card>
    </div>
  );
}

function Toggle({ label, v, set }: { label: string; v: boolean; set: (v: boolean) => void }) {
  return <div className="switch"><span>{label}</span><input type="checkbox" style={{ width: "auto" }} checked={v} onChange={(e) => set(e.target.checked)} /></div>;
}

function download(name: string, content: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type: "application/json" }));
  a.download = name; a.click();
}
