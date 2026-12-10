import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { AsyncView, Card, ProgressBar, useAsync } from "../components/ui";
import { api } from "../api/client";
import type { Me, Route } from "../App";

interface TodayData { local_date: string; new_words_target: number; new_words_done: number; reviews_done: number; lessons_done: number; reading_done: number; writing_done: number; activities_done: number; goal_target: number; goal_met: boolean; streak: number; total_xp: number; }
interface DueInfo { due_reviews: number; new_words_target: number; }

export function Today({ me, go }: { me: Me; go: (r: Route) => void }) {
  const { t } = useLang();
  const today = useAsync<TodayData>(() => api("/progress/today"), []);
  const due = useAsync<DueInfo>(() => api("/vocab/daily-goal"), []);

  return (
    <div>
      <h1>{t("today_title")}</h1>
      <AsyncView state={today}>{(d) => (
        <>
          <Card>
            <div className="row spread"><strong>{t("daily_goal")}</strong><span className="badge">{d.activities_done}/{d.goal_target}</span></div>
            <ProgressBar value={d.activities_done} max={d.goal_target} />
            {d.goal_met && <p className="success">{t("lesson_completed")}</p>}
            <div className="row spread" style={{ marginTop: 10 }}>
              <span>🔥 {t("streak")}: {d.streak}</span><span>⭐ {t("xp")}: {d.total_xp}</span>
            </div>
          </Card>
          <Card>
            <h3>{t("new_words")}</h3>
            <div className="row spread"><span>{d.new_words_done}/{d.new_words_target}</span></div>
            <ProgressBar value={d.new_words_done} max={d.new_words_target || 1} />
          </Card>
        </>
      )}</AsyncView>

      <div className="grid">
        <button onClick={() => { haptic("light"); go({ name: "review" }); }}>🔁 {t("start_review")}{due.data ? ` (${due.data.due_reviews})` : ""}</button>
        <button onClick={() => go({ name: "courses" })}>🎬 {t("continue_lesson")}</button>
        <button className="secondary" onClick={() => go({ name: "reading" })}>📖 {t("reading_action")}</button>
        <button className="secondary" onClick={() => go({ name: "writing" })}>✍️ {t("writing_action")}</button>
        <button className="secondary" onClick={() => go({ name: "speaking" })}>🎙 {t("speaking_title")}</button>
      </div>

      <Card><p className="hint">🔎 {t("disclaimer_short")} {me.diagnosed_level ? `· ${t("level")}: ${me.diagnosed_level}` : ""}</p></Card>
    </div>
  );
}


