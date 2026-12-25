/* Home dashboard. Every number on this screen comes from the API. */
import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { useAsync } from "../components/ui";
import { Icon, type IconName } from "../components/ma/icons";
import { Bar, hue, initials, Level, LevelPath, Load, Ring, Row, Section, Sheet, Skeleton } from "../components/ma/ui";
import {
  fill, isGrammarLesson, loadCourses, type ReadingMaterial, type Submission, type Summary, type TodayData, type VocabDaily, type WritingTask,
} from "../lib/data";
import type { Me, Nav, Route } from "../App";

interface Upcoming { id: number; type: string; scheduled_at_utc: string; }

export const PRACTICE: { route: Route; key: Key; icon: IconName; color: string }[] = [
  { route: { name: "grammar" }, key: "cat_grammar", icon: "grammar", color: "var(--c-grammar)" },
  { route: { name: "vocab" }, key: "vocab_title", icon: "cards", color: "var(--c-vocabulary)" },
  { route: { name: "reading" }, key: "reading_title", icon: "reading", color: "var(--c-reading)" },
  { route: { name: "courses" }, key: "cat_listening", icon: "listening", color: "var(--c-listening)" },
  { route: { name: "writing" }, key: "writing_title", icon: "writing", color: "var(--c-writing)" },
  { route: { name: "speaking" }, key: "speaking_title", icon: "mic", color: "var(--c-speaking)" },
];

interface Recommendation { key: string; title: string; why: string; icon: IconName; color: string; route: Route; }

function greetingKey(): Key {
  const h = new Date().getHours();
  return h < 5 ? "greet_evening" : h < 12 ? "greet_morning" : h < 18 ? "greet_day" : "greet_evening";
}

export function Today({ me, nav }: { me: Me; nav: Nav }) {
  const { t } = useLang();
  const today = useAsync<TodayData>(() => api("/progress/today"), []);
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const due = useAsync<VocabDaily>(() => api("/vocab/daily-goal"), []);
  const content = useAsync(async () => {
    const [courses, reading, tasks, history] = await Promise.all([
      loadCourses(), api<ReadingMaterial[]>("/reading"), api<WritingTask[]>("/writing/tasks"), api<Submission[]>("/writing/history"),
    ]);
    return { courses, reading, tasks, history };
  }, []);
  const [bell, setBell] = useState(false);

  const dueCount = due.data?.due_reviews ?? 0;
  const lessons = content.data?.courses.flatMap((c) => c.lessons) ?? [];
  const nextLesson = lessons.find((l) => !l.completed);
  const nextReading = content.data?.reading.find((r) => !r.completed);
  const tried = new Set(content.data?.history.map((s) => s.task_id));
  const nextTask = content.data?.tasks.find((x) => !tried.has(x.id));
  const total = lessons.length + (content.data?.reading.length ?? 0) + (content.data?.tasks.length ?? 0);
  const finished = lessons.filter((l) => l.completed).length
    + (content.data?.reading.filter((r) => r.completed).length ?? 0)
    + (content.data?.tasks.filter((x) => tried.has(x.id)).length ?? 0);

  const recs: Recommendation[] = [];
  if (dueCount > 0) recs.push({ key: "review", title: t("start_review"), why: fill(t("rec_due"), { n: dueCount }), icon: "cards", color: "var(--c-vocabulary)", route: { name: "review" } });
  if (nextLesson) {
    const grammar = isGrammarLesson(nextLesson);
    recs.push({ key: "lesson", title: nextLesson.title, why: t("rec_lesson"), icon: grammar ? "grammar" : "listening", color: grammar ? "var(--c-grammar)" : "var(--c-listening)", route: { name: "lesson", id: nextLesson.id } });
  }
  if (nextReading) recs.push({ key: "reading", title: nextReading.title, why: t("rec_reading"), icon: "reading", color: "var(--c-reading)", route: { name: "reading", id: nextReading.id } });
  if (nextTask) recs.push({ key: "writing", title: nextTask.title, why: t("rec_writing"), icon: "writing", color: "var(--c-writing)", route: { name: "writing", id: nextTask.id } });
  recs.push({ key: "speaking", title: t("speaking_title"), why: t("rec_speaking"), icon: "mic", color: "var(--c-speaking)", route: { name: "speaking" } });

  const next = recs[0];
  const name = me.first_name || me.username || t("profile_learner");

  return (
    <div className="m-stack m-stack--loose">
      <header className="m-row-flex">
        <button className="m-avatar" onClick={() => nav.go({ name: "profile" })} aria-label={t("profile_title")}>{initials(name)}</button>
        <div className="m-grow">
          <h1 className="m-title m-break" style={{ fontSize: 22 }}>{fill(t(greetingKey()), { name })}</h1>
          <div className="m-row-flex m-wrap" style={{ gap: 8, marginTop: 4 }}>
            {me.diagnosed_level ? <Level level={me.diagnosed_level} /> : <span className="m-muted">{t("level_unknown")}</span>}
            <span className="m-row-flex m-muted" style={{ gap: 4 }}>
              <Icon name="flame" size={16} className="m-warn" />{fill(t("streak_days"), { n: me.streak })}
            </span>
          </div>
        </div>
        <button className="m-iconbtn" onClick={() => setBell(true)} aria-label={dueCount ? `${t("notifications")}: ${fill(t("rec_due"), { n: dueCount })}` : t("notifications")}>
          <Icon name="bell" />
          {dueCount > 0 && <span className="m-badge-dot">{dueCount > 99 ? "99+" : dueCount}</span>}
        </button>
      </header>

      <div className="m-home">
        <div className="m-home-col">
          <section className="m-hero" aria-labelledby="hero-title">
            <h2 id="hero-title">{t("hero_title")}</h2>
            <LevelPath current={me.diagnosed_level} target={me.target_level} />
            {!me.diagnosed_level && <button className="m-btn m-btn--sm" style={{ alignSelf: "flex-start" }} onClick={() => nav.go({ name: "placement" })}>{t("start_placement")}</button>}
            {content.data && (
              <div className="m-stack m-stack--tight">
                <div className="m-row-flex m-between m-small"><span className="m-sub">{t("content_done")}</span><span className="m-num" style={{ whiteSpace: "nowrap" }}>{fill(t("n_of_m"), { n: finished, m: total })}</span></div>
                <Bar value={finished} max={total} label={t("content_done")} />
              </div>
            )}
            {content.loading ? <div className="m-skel" style={{ height: 50 }} /> : (
              <button className="m-btn m-btn--primary m-btn--block" onClick={() => nav.go(next.route)}>
                <Icon name="play" size={18} />{t("continue_learning")}
              </button>
            )}
          </section>

          {content.loading ? <Skeleton rows={3} /> : (
            <Section title={t("recommended_today")}>
              <ul className="m-rows">
                {recs.slice(0, 3).map((r) => <Row key={r.key} icon={r.icon} color={r.color} title={r.title} meta={r.why} onClick={() => nav.go(r.route)} />)}
              </ul>
            </Section>
          )}
        </div>

        <div className="m-home-col">
          <Load state={today} rows={2} height={120}>{(d) => (
            <section className="m-panel m-stack" aria-label={t("daily_goal")}>
              <div className="m-goal">
                <Ring value={d.activities_done} max={d.goal_target} label={t("daily_goal")}>
                  <strong className="m-num" style={{ fontSize: 20 }}>{d.activities_done}</strong>
                  <span className="m-muted m-num">/ {d.goal_target}</span>
                </Ring>
                <div className="m-grow">
                  <h2 className="m-h2">{t("daily_goal")}</h2>
                  <p className="m-sub">{d.goal_met ? t("goal_complete") : fill(t("activities_left"), { n: Math.max(0, d.goal_target - d.activities_done) })}</p>
                </div>
              </div>
              <div className="m-stack m-stack--tight">
                <div className="m-row-flex m-between m-small"><span className="m-sub">{t("new_words")}</span><span className="m-num">{fill(t("n_of_m"), { n: d.new_words_done, m: d.new_words_target })}</span></div>
                <Bar thin value={d.new_words_done} max={d.new_words_target} color="var(--c-vocabulary)" label={t("new_words")} />
              </div>
            </section>
          )}</Load>

          <Load state={summary} rows={1} height={150}>{(s) => (
            <dl className="m-stats" style={{ margin: 0 }}>
              <Stat icon="flame" label={t("streak")} value={s.streak} />
              <Stat icon="bolt" label={t("xp")} value={s.total_xp} />
              <Stat icon="cards" label={t("words_learned")} value={s.words_learned} />
              <Stat icon="check" label={t("lessons_done")} value={s.lessons_completed} />
            </dl>
          )}</Load>

          <Section title={t("practise")}>
            <div className="m-practice">
              {PRACTICE.map((p) => (
                <button key={p.key} style={hue(p.color)} onClick={() => nav.go(p.route)}>
                  <span className="m-tile"><Icon name={p.icon} /></span>{t(p.key)}
                </button>
              ))}
            </div>
          </Section>

          <ul className="m-rows">
            <Row icon="spark" color="var(--purple)" title={t("assistant_title")} meta={t("assistant_tagline")} onClick={() => nav.go({ name: "assistant" })} />
          </ul>
          <p className="m-muted">{t("disclaimer_short")}</p>
        </div>
      </div>

      {bell && <Notifications dueCount={dueCount} nav={nav} onClose={() => setBell(false)} />}
    </div>
  );
}

function Stat({ icon, label, value }: { icon: IconName; label: string; value: number }) {
  return (
    <div className="m-stat">
      <dt className="m-stat-label"><Icon name={icon} size={16} />{label}</dt>
      <dd className="m-stat-value" style={{ margin: 0 }}>{value}</dd>
    </div>
  );
}

function Notifications({ dueCount, nav, onClose }: { dueCount: number; nav: Nav; onClose: () => void }) {
  const { t, lang } = useLang();
  const upcoming = useAsync<Upcoming[]>(() => api("/me/reminders/upcoming?limit=3"), []);
  const when = (iso: string) => new Intl.DateTimeFormat(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso + "Z"));
  return (
    <Sheet title={t("notifications")} onClose={onClose}>
      <div className="m-stack">
        <ul className="m-rows">
          {dueCount > 0
            ? <Row icon="cards" color="var(--c-vocabulary)" title={fill(t("rec_due"), { n: dueCount })} onClick={() => nav.go({ name: "review" })} />
            : <Row icon="check" color="var(--success)" title={t("no_reviews_due")} />}
          {(upcoming.data ?? []).map((u) => <Row key={u.id} icon="clock" title={t(`notif_${u.type}` as Key)} meta={when(u.scheduled_at_utc)} />)}
        </ul>
        {upcoming.data?.length === 0 && <p className="m-muted">{t("no_reminders")}</p>}
        <button className="m-btn" onClick={() => nav.go({ name: "settings" })}><Icon name="settings" size={18} />{t("reminders_title")}</button>
      </div>
    </Sheet>
  );
}
