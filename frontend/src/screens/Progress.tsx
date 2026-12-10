import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { AsyncView, Card, useAsync } from "../components/ui";
import type { Me, Route } from "../App";

interface Summary { overall_level?: string | null; skills: Record<string, { level: string; confidence: number }>; lessons_completed: number; reading_completed: number; writing_submitted: number; words_learned: number; words_total: number; streak: number; total_xp: number; active_days_last_30: number; note: string; }
interface NextWeek { reviews_due_next_7_days: number; focus_skills: string[]; recommendations: string[]; }
interface Achievements { earned_count: number; all: { slug: string; title: string; icon?: string; earned: boolean }[]; }

export function Progress({ me, go }: { me: Me; go: (r: Route) => void }) {
  const { t } = useLang();
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const nextWeek = useAsync<NextWeek>(() => api("/progress/next-week"), []);
  const ach = useAsync<Achievements>(() => api("/progress/achievements"), []);

  return (
    <div>
      <h1>{t("progress_title")}</h1>
      <AsyncView state={summary}>{(s) => (
        <>
          <Card>
            <div className="row spread"><span>{t("overall_level")}</span><span className="badge level">{s.overall_level ?? "—"}</span></div>
            <p className="hint">{s.note}</p>
          </Card>
          <Card>
            <h3>{t("level")}</h3>
            <table className="table"><tbody>{Object.entries(s.skills).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v.level}</td><td className="muted">{Math.round((v.confidence ?? 0) * 100)}%</td></tr>)}</tbody></table>
          </Card>
          <div className="grid">
            <Card><strong>{s.lessons_completed}</strong><p className="hint">{t("lessons")}</p></Card>
            <Card><strong>{s.reading_completed}</strong><p className="hint">{t("reading_title")}</p></Card>
            <Card><strong>{s.writing_submitted}</strong><p className="hint">{t("writing_title")}</p></Card>
            <Card><strong>{s.words_learned}/{s.words_total}</strong><p className="hint">{t("learned")}</p></Card>
            <Card><strong>{s.streak}</strong><p className="hint">{t("streak")}</p></Card>
            <Card><strong>{s.total_xp}</strong><p className="hint">{t("xp")}</p></Card>
          </div>
        </>
      )}</AsyncView>

      <AsyncView state={nextWeek}>{(n) => (
        <Card><h3>{t("weekly_rec")}</h3><ul>{n.recommendations.map((r, i) => <li key={i}>{r}</li>)}</ul><p className="hint">{t("due")}: {n.reviews_due_next_7_days}</p></Card>
      )}</AsyncView>

      <AsyncView state={ach}>{(a) => (
        <Card><h3>{t("achievements")} ({a.earned_count})</h3><div className="chips">{a.all.map((x) => <span key={x.slug} className="chip" style={{ opacity: x.earned ? 1 : 0.4 }}>{x.icon ?? "🏆"} {x.title}</span>)}</div></Card>
      )}</AsyncView>

      <Card>
        <h3>{t("level")}</h3>
        <p className="hint">{t("profile_retake_hint")}</p>
        <button className="block" onClick={() => go({ name: "placement" })}>{t("profile_retake_placement")}</button>
      </Card>

      <p className="hint center">{t("disclaimer_short")}</p>
    </div>
  );
}
