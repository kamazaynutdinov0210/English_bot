/* Learner profile: identity (from the verified Telegram account), level, goals, achievements and privacy. */
import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { useAsync } from "../components/ui";
import { Badges } from "../components/ma/badges";
import { HelpSheet } from "../components/ma/help";
import { Icon } from "../components/ma/icons";
import { Avatar, CountUp, Level, LevelPath, Load, PageHead, Row, Section } from "../components/ma/ui";
import { fill, formatDate, type Achievements, type Summary } from "../lib/data";
import type { Me, Nav } from "../App";

interface ProfileExtra {
  username?: string | null; first_name?: string | null; learning_goal?: string | null; target_level?: string | null;
  level_confidence?: number | null; created_at?: string;
}

export const GOALS = ["daily", "work", "study", "travel", "general"] as const;

export function Profile({ me, nav }: { me: Me; nav: Nav }) {
  const { t, lang } = useLang();
  const extra = useAsync<ProfileExtra>(() => api("/me"), []);
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const ach = useAsync<Achievements>(() => api("/progress/achievements"), []);
  const [help, setHelp] = useState(false);
  const p = extra.data;
  const name = p?.first_name || p?.username || me.first_name || t("profile_learner");
  const goal = p?.learning_goal ? ((GOALS as readonly string[]).includes(p.learning_goal) ? t(`goal_${p.learning_goal}` as Key) : p.learning_goal) : "—";

  return (
    <div className="m-stack m-stack--loose">
      <PageHead title={t("profile_title")} onBack={nav.back} />

      <section className="m-hero">
        <div className="m-row-flex" style={{ gap: 16 }}>
          <Avatar name={name} large />
          <div className="m-grow">
            <h2 className="m-break">{name}</h2>
            {p?.username && <p className="m-sub m-break">@{p.username}</p>}
            {p?.created_at && <p className="m-muted">{t("profile_member_since")} {formatDate(p.created_at, lang)} {p.created_at.slice(0, 4)}</p>}
          </div>
          <Level level={me.diagnosed_level} />
        </div>
        <LevelPath current={me.diagnosed_level} target={p?.target_level ?? me.target_level} />
      </section>

      <Section title={t("learning_goals")}>
        <ul className="m-rows">
          <Row icon="target" color="var(--purple)" title={goal} meta={t("learning_goal")} onClick={() => nav.go({ name: "settings" })} />
          <Row icon="trophy" color="var(--warning)" title={p?.target_level ?? "—"} meta={t("profile_target")} onClick={() => nav.go({ name: "settings" })} />
          <Row icon="cards" color="var(--c-vocabulary)" title={fill(t("per_day_n"), { n: me.daily_new_words_goal })} meta={t("daily_words")} onClick={() => nav.go({ name: "settings" })} />
          <Row icon="check" color="var(--success)" title={fill(t("activities_n"), { n: me.daily_goal_target })} meta={t("daily_goal")} onClick={() => nav.go({ name: "settings" })} />
        </ul>
      </Section>

      <Load state={summary} rows={1} height={150}>{(s) => (
        <Section title={t("learning_stats")}>
          <dl className="m-stats m-stats--4" style={{ margin: 0 }}>
            {([[t("xp"), s.total_xp], [t("streak"), s.streak], [t("words_learned"), s.words_learned], [t("lessons_done"), s.lessons_completed],
              [t("readings_done"), s.reading_completed], [t("writings_done"), s.writing_submitted], [t("longest_streak"), s.longest_streak], [t("active_days_30"), s.active_days_last_30]] as const).map(([label, value]) => (
              <div className="m-stat" key={label}><dt className="m-stat-label">{label}</dt><dd className="m-stat-value" style={{ margin: 0 }}><CountUp value={value} /></dd></div>
            ))}
          </dl>
        </Section>
      )}</Load>

      <Load state={ach} rows={1} height={160}>{(a) => (
        <Section title={t("achievements")} right={<button className="m-link m-num" onClick={() => nav.go({ name: "progress", tab: "achievements" })}>{fill(t("n_of_m"), { n: a.earned_count, m: a.all.length })}<Icon name="arrow" size={17} /></button>}>
          <Badges items={a.all} limit={5} />
        </Section>
      )}</Load>

      <Section title={t("account")}>
        <ul className="m-rows">
          <Row icon="settings" title={t("settings_title")} meta={t("settings_hint")} onClick={() => nav.go({ name: "settings" })} />
          <Row icon="chart" title={t("progress_title")} onClick={() => nav.go({ name: "progress" })} />
          <Row icon="target" title={t("profile_retake_placement")} onClick={() => nav.go({ name: "placement" })} />
          <Row icon="help" title={t("help")} onClick={() => setHelp(true)} />
          {me.admin_role && <Row icon="shield" title={t("admin_title")} meta={me.admin_role.replace(/_/g, " ")} onClick={() => nav.go({ name: "admin" })} />}
        </ul>
      </Section>

      <section className="m-panel m-stack m-stack--tight">
        <h2 className="m-h2">{t("profile_privacy")}</h2>
        <p className={me.consent_given ? "m-ok" : "m-muted"}>{me.consent_given ? t("profile_consent") : "—"}</p>
        <p className="m-muted">{t("profile_privacy_hint")}</p>
      </section>
      {help && <HelpSheet nav={nav} onClose={() => setHelp(false)} />}
    </div>
  );
}
