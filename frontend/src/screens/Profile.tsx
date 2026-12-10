/* Learner profile: identity, goal, level, streak, consents, and privacy actions. */
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { Card, useAsync } from "../components/ui";
import type { Me, Route } from "../App";

interface ProfileExtra {
  id: number;
  telegram_id: number;
  username?: string | null;
  first_name?: string | null;
  interface_language: string;
  learning_goal?: string | null;
  target_level?: string | null;
  diagnosed_level?: string | null;
  level_confidence?: number | null;
  onboarding_completed: boolean;
  consent_given: boolean;
  daily_new_words_goal: number;
  daily_goal_target: number;
  pause_new_words: boolean;
  timezone: string;
  streak: number;
  total_xp: number;
  account_status?: string;
  created_at?: string;
  last_active_at?: string | null;
  daily_activities?: number;
  total_activities?: number;
}

const GOAL_LABELS: Record<string, string> = {
  daily: "goal_daily", work: "goal_work", study: "goal_study", travel: "goal_travel", general: "goal_general",
};

export function Profile({ me, go }: { me: Me; go: (r: Route) => void }) {
  const { t } = useLang();
  const extra = useAsync<ProfileExtra>(() => api("/me"), []);
  const achievements = useAsync<{ earned_count: number; all: { slug: string; title: string; icon?: string; earned: boolean }[] }>(() => api("/progress/achievements"), []);

  const p = extra.data;

  return (
    <div>
      <h1>{t("profile_title")}</h1>

      <Card>
        <div className="row spread">
          <div>
            <strong>{p?.first_name || p?.username || t("profile_learner")}</strong>
            <div className="hint">@{p?.username ?? "—"}</div>
          </div>
          <span className="badge level">{me.diagnosed_level ?? "—"}</span>
        </div>
        <div className="row spread"><span>{t("profile_confidence")}</span><span>{p?.level_confidence != null ? `${Math.round(p.level_confidence * 100)}%` : "—"}</span></div>
        <div className="row spread"><span>{t("profile_target")}</span><span>{p?.target_level ?? "—"}</span></div>
        <div className="row spread"><span>{t("learning_goal")}</span><span>{p?.learning_goal ? t(GOAL_LABELS[p.learning_goal] as never) ?? p.learning_goal : "—"}</span></div>
        <div className="row spread"><span>{t("profile_streak")}</span><span>🔥 {me.streak}</span></div>
        <div className="row spread"><span>{t("xp")}</span><span>⭐ {me.total_xp}</span></div>
        <div className="row spread"><span>{t("daily_words")}</span><span>{me.daily_new_words_goal}</span></div>
        <div className="row spread"><span>{t("timezone")}</span><span>{me.timezone}</span></div>
        {p?.created_at && <div className="row spread"><span>{t("profile_member_since")}</span><span>{p.created_at.slice(0, 10)}</span></div>}
        <p className="hint">{t("profile_level_note")}</p>
      </Card>

      <Card>
        <h3>{t("profile_actions")}</h3>
        <button className="block" onClick={() => go({ name: "placement" })}>{t("profile_retake_placement")}</button>
        <button className="secondary block" style={{ marginTop: 8 }} onClick={() => go({ name: "settings" })}>{t("settings_title")}</button>
      </Card>

      <Card>
        <h3>{t("achievements")} ({achievements.data?.earned_count ?? 0})</h3>
        {achievements.loading && <p className="hint">{t("loading")}</p>}
        {achievements.error && <p className="error">{achievements.error}</p>}
        <div className="chips">
          {(achievements.data?.all ?? []).map((a) => (
            <span key={a.slug} className="chip" style={{ opacity: a.earned ? 1 : 0.45 }}>{a.icon ?? "🏆"} {a.title}</span>
          ))}
        </div>
      </Card>

      <Card>
        <h3>{t("profile_privacy")}</h3>
        <div className="row spread"><span>{t("profile_consent")}</span><span>{me.consent_given ? "✅" : "—"}</span></div>
        <div className="row spread"><span>{t("profile_onboarding")}</span><span>{me.onboarding_completed ? "✅" : "—"}</span></div>
        <p className="hint">{t("profile_privacy_hint")}</p>
        <button className="secondary block" onClick={() => go({ name: "settings" })}>{t("export_data")}</button>
      </Card>
    </div>
  );
}
