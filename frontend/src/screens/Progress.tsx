/* Progress Center. Only metrics the backend records; empty states where there is no data yet. */
import { useState, type ReactNode } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { useAsync } from "../components/ui";
import { Icon, type IconName } from "../components/ma/icons";
import { Badges } from "../components/ma/badges";
import { BarChart, hue, Level, LevelPath, Load, PageHead, Ring, Section, Segmented, type BarPoint } from "../components/ma/ui";
import {
  fill, formatDate, isGrammarLesson, lastDays, loadCourses, weekday,
  type Achievements, type DayHistory, type ReadingAttempt, type SpeakingHistoryItem, type Submission, type Summary, type TodayData, type VocabStats,
} from "../lib/data";
import type { Me, Nav } from "../App";

interface NextWeek { reviews_due_next_7_days: number; focus_skills: string[]; recommendations: string[]; }
interface XpDay { local_date: string; xp: number; }

const SKILLS = ["reading", "listening", "use_of_english", "writing", "speaking"] as const;

export function Progress({ nav }: { nav: Nav }) {
  const { t, lang } = useLang();
  const me = useAsync<Me>(() => api("/me"), []);
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const today = useAsync<TodayData>(() => api("/progress/today"), []);
  const days = useAsync<DayHistory[]>(() => api("/progress/daily-history?days=60"), []);
  const xp = useAsync<XpDay[]>(() => api("/progress/xp-history?days=30"), []);
  const ach = useAsync<Achievements>(() => api("/progress/achievements"), []);
  const nextWeek = useAsync<NextWeek>(() => api("/progress/next-week"), []);
  const [range, setRange] = useState<"7" | "30">("7");

  const byDay = new Map(days.data?.map((d) => [d.local_date, d]));
  const xpByDay = new Map(xp.data?.map((d) => [d.local_date, d.xp]));
  const todayDate = today.data?.local_date;

  const series = (get: (day: string) => number, detail: Key): BarPoint[] =>
    lastDays(todayDate!, Number(range)).map((day) => ({
      key: day,
      axis: range === "7" ? weekday(day, lang) : String(Number(day.slice(8))),
      value: get(day),
      detail: `${formatDate(day, lang)}: ${fill(t(detail), { n: get(day) })}`,
    }));

  return (
    <div className="m-stack m-stack--loose">
      <PageHead title={t("progress_title")} />

      <Load state={summary} rows={1} height={220}>{(s) => (
        <section className="m-hero">
          <div className="m-row-flex m-between">
            <h2>{t("level")}</h2>
            {s.overall_level ? <span className="m-score">{s.overall_level}</span> : <span className="m-muted">{t("not_assessed")}</span>}
          </div>
          <LevelPath current={s.overall_level} target={me.data?.target_level} />
          <p className="m-muted">
            {s.level_confidence != null && `${t("confidence")}: ${Math.round(s.level_confidence * 100)}%. `}{t("profile_level_note")}
          </p>
          <button className="m-btn m-btn--block" onClick={() => nav.go({ name: "placement" })}>{s.overall_level ? t("profile_retake_placement") : t("start_placement")}</button>
        </section>
      )}</Load>

      <Load state={summary} rows={1} height={150}>{(s) => (
        <dl className="m-stats m-stats--4" style={{ margin: 0 }}>
          <Stat icon="flame" label={t("streak")} value={s.streak} />
          <Stat icon="trophy" label={t("longest_streak")} value={s.longest_streak} />
          <Stat icon="clock" label={t("active_days_30")} value={s.active_days_last_30} />
          <Stat icon="bolt" label={t("xp")} value={s.total_xp} />
        </dl>
      )}</Load>

      {todayDate && days.data && (
        <Section title={t("this_week")}>
          <div className="m-panel m-stack">
            <ol className="m-week">
              {lastDays(todayDate, 7).map((day) => {
                const d = byDay.get(day);
                const state = d?.goal_met ? "is-met" : d && d.activities_done > 0 ? "is-active" : "";
                return (
                  <li key={day}>
                    <span className={`m-day ${state} ${day === todayDate ? "is-today" : ""}`}>{d?.goal_met ? <Icon name="check" size={16} /> : d?.activities_done || ""}</span>
                    {weekday(day, lang)}
                    <span className="sr-only">{formatDate(day, lang)}: {d?.goal_met ? t("goal_complete") : fill(t("activities_n"), { n: d?.activities_done ?? 0 })}</span>
                  </li>
                );
              })}
            </ol>
            <p className="m-sub">{fill(t("goal_days_week"), { n: lastDays(todayDate, 7).filter((d) => byDay.get(d)?.goal_met).length })}</p>
          </div>
        </Section>
      )}

      {todayDate && (
        <Section title={t("activity")} right={<div style={{ width: 160 }}><Segmented label={t("period")} value={range} onChange={setRange} options={[{ value: "7", label: t("days_7") }, { value: "30", label: t("days_30") }]} /></div>}>
          <Load state={days} rows={1} height={170}>{() => (
            <div className="m-panel">
              <h3 className="m-h3">{t("activities_per_day")}</h3>
              <BarChart key={`a${range}`} label={t("activities_per_day")} color="var(--electric)" points={series((d) => byDay.get(d)?.activities_done ?? 0, "activities_n")} />
            </div>
          )}</Load>
          <Load state={xp} rows={1} height={170}>{() => (
            <div className="m-panel">
              <h3 className="m-h3">{t("xp_per_day")}</h3>
              <BarChart key={`x${range}`} label={t("xp_per_day")} color="var(--purple)" points={series((d) => xpByDay.get(d) ?? 0, "xp_n")} />
            </div>
          )}</Load>
        </Section>
      )}

      <Load state={summary} rows={2}>{(s) => (
        <Section title={t("skill_levels")}>
          <p className="m-sub m-small">{t("skill_levels_hint")}</p>
          <ul className="m-rows">
            {SKILLS.map((k) => {
              const v = s.skills[k];
              const assessed = v && v.level !== "not_assessed";
              return (
                <li key={k} className="m-row">
                  <span className="m-row-text">
                    <span className="m-row-title">{t(`skill_${k}`)}</span>
                    <span className="m-meta">{assessed ? <span>{fill(t("confidence_n"), { n: Math.round(v.confidence * 100) })}</span> : <span>{t("not_assessed")}</span>}</span>
                  </span>
                  {assessed && <Level level={v.level} />}
                </li>
              );
            })}
          </ul>
        </Section>
      )}</Load>

      <Performance summary={summary.data} />

      <Load state={ach} rows={1} height={160}>{(a) => (
        <Section title={t("achievements")} right={<span className="m-muted m-num">{fill(t("n_of_m"), { n: a.earned_count, m: a.all.length })}</span>}>
          <div className="m-panel"><Badges items={a.all} /></div>
        </Section>
      )}</Load>

      <Load state={nextWeek} rows={1} height={110}>{(n) => (
        <Section title={t("weekly_rec")}>
          <div className="m-panel m-stack m-stack--tight">
            <ul className="m-bullets">{n.recommendations.map((r, i) => <li key={i}>{r}</li>)}</ul>
            <p className="m-muted">{fill(t("reviews_next_week"), { n: n.reviews_due_next_7_days })}</p>
          </div>
        </Section>
      )}</Load>
      <p className="m-muted">{t("disclaimer_short")}</p>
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

function Performance({ summary }: { summary: Summary | null }) {
  const { t, lang } = useLang();
  const reading = useAsync<ReadingAttempt[]>(() => api("/reading/history/me"), []);
  const writing = useAsync<Submission[]>(() => api("/writing/history"), []);
  const speaking = useAsync<SpeakingHistoryItem[]>(() => api("/speaking/history"), []);
  const vocab = useAsync<VocabStats>(() => api("/vocab/stats"), []);
  const courses = useAsync(loadCourses, []);

  // oldest → newest, last 10 scored attempts
  const trend = (items: { key: number; date?: string | null; value: number; text: string }[]): BarPoint[] =>
    items.slice(0, 10).reverse().map((x) => ({ key: String(x.key), axis: x.date ? String(Number(x.date.slice(8, 10))) : "", value: x.value, detail: `${formatDate(x.date, lang)}: ${x.text}` }));

  const readingPts = trend((reading.data ?? []).map((a) => ({ key: a.id, date: a.created_at, value: a.percent, text: `${Math.round(a.percent)}%` })));
  const writingPts = trend((writing.data ?? []).filter((s) => s.evaluation).map((s) => ({ key: s.submission_id, date: s.created_at, value: s.evaluation!.overall_score, text: `${s.evaluation!.overall_score}/${s.evaluation!.scale_max}` })));
  const speakingPts = trend((speaking.data ?? []).filter((a) => a.evaluation).map((a) => ({ key: a.attempt_id, date: a.created_at, value: a.evaluation!.overall_score, text: `${a.evaluation!.overall_score}/${a.evaluation!.scale_max}` })));
  const lessons = courses.data?.flatMap((c) => c.lessons) ?? [];
  const grammar = lessons.filter(isGrammarLesson);
  const avg = reading.data?.length ? Math.round(reading.data.reduce((n, a) => n + a.percent, 0) / reading.data.length) : null;

  return (
    <Section title={t("performance")}>
      <Module icon="grammar" color="var(--c-grammar)" title={t("cat_grammar")} done={grammar.filter((l) => l.completed).length} total={grammar.length} unit={t("unit_lessons")} explain={t("explain_grammar")} />
      <Module icon="listening" color="var(--c-listening)" title={t("cat_listening")} done={lessons.filter((l) => l.completed).length} total={lessons.length} unit={t("unit_lessons")} explain={t("explain_listening")} />
      <Module icon="cards" color="var(--c-vocabulary)" title={t("vocab_title")} done={vocab.data?.learned ?? 0} total={summary?.words_total ?? vocab.data?.total_cards ?? 0} unit={t("unit_words")} explain={t("explain_vocab")} />
      <Trend title={t("reading_title")} color="var(--c-reading)" points={readingPts} max={100}
        summaryText={avg === null ? t("no_attempts") : fill(t("avg_reading"), { n: avg, m: reading.data!.length })} />
      <Trend title={t("writing_title")} color="var(--c-writing)" points={writingPts} max={writing.data?.find((s) => s.evaluation)?.evaluation?.scale_max ?? 4}
        summaryText={writingPts.length ? t("explain_writing") : t("no_attempts")} />
      <Trend title={t("speaking_title")} color="var(--c-speaking)" points={speakingPts} max={speaking.data?.find((s) => s.evaluation)?.evaluation?.scale_max ?? 4}
        summaryText={speakingPts.length ? t("explain_speaking") : speaking.data?.length ? t("attempts_unscored") : t("no_attempts")} />
    </Section>
  );
}

function Module({ icon, color, title, done, total, unit, explain }: { icon: IconName; color: string; title: string; done: number; total: number; unit: string; explain: string }) {
  const { t } = useLang();
  return (
    <div className="m-panel m-row-flex" style={hue(color)}>
      <Ring value={done} max={total} size={60} stroke={6} label={title}><span style={{ color }}><Icon name={icon} size={20} /></span></Ring>
      <div className="m-grow">
        <h3 className="m-h3">{title}</h3>
        <p className="m-num">{fill(t("progress_of"), { n: done, m: total, unit })}</p>
        <p className="m-muted">{explain}</p>
      </div>
    </div>
  );
}

function Trend({ title, color, points, max, summaryText }: { title: string; color: string; points: BarPoint[]; max: number; summaryText: ReactNode }) {
  return (
    <div className="m-panel m-stack m-stack--tight">
      <h3 className="m-h3">{title}</h3>
      <p className="m-muted">{summaryText}</p>
      {points.length > 0 && <BarChart label={title} color={color} points={points} max={max} />}
    </div>
  );
}
