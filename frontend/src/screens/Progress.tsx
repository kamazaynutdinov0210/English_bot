/* Progress Center. Only metrics the backend records; empty states where there is no data yet. */
import { useState, type ReactNode } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { useAsync } from "../components/ui";
import { Art, Fire, Trophy, type ArtName } from "../components/ma/art";
import { Icon } from "../components/ma/icons";
import { Badges } from "../components/ma/badges";
import { Bar, BarChart, CEFR, CountUp, hue, Level, LevelPath, Load, PageHead, Ring, Section, Segmented, type BarPoint } from "../components/ma/ui";
import {
  fill, formatDate, formatDays, isGrammarLesson, lastDays, loadContent, loadCourses, percent, weekday, type Achievements, type DayHistory, type ReadingAttempt,
  type SpeakingHistoryItem, type SpeakingTask, type Submission, type Summary, type TodayData, type VocabStats,
} from "../lib/data";
import type { Me, Nav } from "../App";

interface NextWeek { reviews_due_next_7_days: number; focus_skills: string[]; recommendations: string[]; }
interface XpDay { local_date: string; xp: number; }

export type ProgressTab = "overview" | "skills" | "achievements";
const SKILLS = ["reading", "listening", "use_of_english", "writing", "speaking"] as const;

export function Progress({ tab: first = "overview", nav }: { tab?: ProgressTab; nav: Nav }) {
  const { t } = useLang();
  const [tab, setTab] = useState(first);
  const [allBadges, setAllBadges] = useState(false);
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const today = useAsync<TodayData>(() => api("/progress/today"), []);
  const days = useAsync<DayHistory[]>(() => api("/progress/daily-history?days=60"), []);
  const badges = tab === "achievements";

  return (
    <div className="m-stack m-stack--loose">
      <div>
        <PageHead title={badges ? t("achievements") : t("your_progress")} onBack={nav.back}
          right={badges && <button className="m-link" aria-expanded={allBadges} onClick={() => setAllBadges((v) => !v)}>{allBadges ? t("hide") : t("see_all")}{!allBadges && <Icon name="arrow" size={17} />}</button>} />
        <Segmented label={t("your_progress")} value={tab} onChange={setTab}
          options={[{ value: "overview", label: t("tab_overview") }, { value: "skills", label: t("tab_skills") }, { value: "achievements", label: t("achievements") }]} />
      </div>
      <div className="m-tabpanel" key={tab}>
        {tab === "overview" && <Overview summary={summary} today={today} days={days} />}
        {tab === "skills" && <Skills summary={summary} nav={nav} />}
        {badges && <AchievementsTab summary={summary} today={today} days={days} all={allBadges} />}
      </div>
    </div>
  );
}

type Async<T> = ReturnType<typeof useAsync<T>>;

function Overview({ summary, today, days }: { summary: Async<Summary>; today: Async<TodayData>; days: Async<DayHistory[]> }) {
  const { t, lang } = useLang();
  const content = useAsync(loadContent, []);
  const xp = useAsync<XpDay[]>(() => api("/progress/xp-history?days=30"), []);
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
    <>
      <div className="m-overview">
        <Load state={summary} rows={1} height={190}>{(s) => (
          <section className="m-levelring">
            <Ring value={CEFR.indexOf(s.overall_level as (typeof CEFR)[number]) + 1} max={CEFR.length} label={t("current_level")}>
              <b>{s.overall_level ?? "—"}</b><span>{s.overall_level ? t("current_level") : t("not_assessed")}</span>
            </Ring>
            <dl className="m-facts">
              <Fact art="bolt" label={t("overall_progress")}>{content.data ? <><CountUp value={percent(content.data.overall)} />%</> : "…"}</Fact>
              <Fact art="flame" label={t("current_streak")}>{formatDays(s.streak, lang)}</Fact>
              <Fact art="coin" label={t("xp")} hideLabel><CountUp value={s.total_xp} /> {t("xp")}</Fact>
            </dl>
          </section>
        )}</Load>
        <Section title={t("skills_progress")}><SkillsProgress content={content} /></Section>
      </div>

      {todayDate && days.data && (
        <Section title={t("this_week")}>
          <div className="m-pair">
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
              <p className="m-sub">{fill(t("goal_days_week"), { n: goalDays(todayDate, days.data) })}</p>
            </div>
            {summary.data && (
              <dl className="m-stats" style={{ margin: 0 }}>
                <Stat art="trophy" label={t("longest_streak")} value={summary.data.longest_streak} />
                <Stat art="clock" label={t("active_days_30")} value={summary.data.active_days_last_30} />
              </dl>
            )}
          </div>
        </Section>
      )}

      {todayDate && (
        <Section title={t("activity")} right={<div style={{ width: 176 }}><Segmented label={t("period")} value={range} onChange={setRange} options={[{ value: "7", label: t("days_7") }, { value: "30", label: t("days_30") }]} /></div>}>
          <div className="m-pair">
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
          </div>
        </Section>
      )}

      <Load state={nextWeek} rows={1} height={110}>{(n) => (
        <Section title={t("weekly_rec")}>
          <div className="m-panel m-stack m-stack--tight">
            <ul className="m-bullets">{n.recommendations.map((r, i) => <li key={i}>{r}</li>)}</ul>
            <p className="m-muted">{fill(t("reviews_next_week"), { n: n.reviews_due_next_7_days })}</p>
          </div>
        </Section>
      )}</Load>
      <p className="m-muted">{t("disclaimer_short")}</p>
    </>
  );
}

const goalDays = (today: string, days: DayHistory[]) => {
  const week = new Set(lastDays(today, 7));
  return days.filter((d) => d.goal_met && week.has(d.local_date)).length;
};

function Fact({ art, label, hideLabel, children }: { art: ArtName; label: string; hideLabel?: boolean; children: ReactNode }) {
  return <div><dt className={hideLabel ? "sr-only" : undefined}>{label}</dt><dd><Art name={art} size={34} />{children}</dd></div>;
}

function Stat({ art, label, value }: { art: ArtName; label: string; value: number }) {
  return (
    <div className="m-stat">
      <dt className="m-stat-label">{label}</dt>
      <dd className="m-stat-value" style={{ margin: 0 }}><Art name={art} size={26} /><CountUp value={value} /></dd>
    </div>
  );
}

/** Finished out of everything available, per skill. Speaking counts the topics that have a recording. */
function SkillsProgress({ content }: { content: Async<Awaited<ReturnType<typeof loadContent>>> }) {
  const { t } = useLang();
  const vocab = useAsync<VocabStats>(() => api("/vocab/stats"), []);
  const speaking = useAsync(async () => {
    const [tasks, sessions, history] = await Promise.all([
      api<SpeakingTask[]>("/speaking/tasks"), api<{ session_id: number; question: string }[]>("/speaking/sessions?limit=100"), api<SpeakingHistoryItem[]>("/speaking/history"),
    ]);
    const recorded = new Set(history.map((h) => h.session_id));
    const topics = new Set(sessions.filter((x) => recorded.has(x.session_id)).map((x) => x.question));
    return { done: tasks.filter((x) => topics.has(x.prompt)).length, total: tasks.length };
  }, []);

  return (
    <Load state={content} rows={1} height={220}>{(c) => {
      const rows: [ArtName, Key, string, { done: number; total: number } | undefined][] = [
        ["grammar", "cat_grammar", "var(--c-grammar)", c.grammar],
        ["cards", "vocab_title", "var(--c-vocabulary)", vocab.data ? { done: vocab.data.learned, total: vocab.data.total_cards } : undefined],
        ["reading", "reading_title", "var(--c-reading)", c.reading],
        ["listening", "cat_listening", "var(--c-listening)", c.lessons],
        ["writing", "writing_title", "var(--c-writing)", c.writing],
        ["speaking", "speaking_title", "var(--c-speaking)", speaking.data ?? undefined],
      ];
      return (
        <>
          <ul className="m-skillbars">
            {rows.map(([art, name, color, share]) => (
              <li key={name} title={share && fill(t("n_of_m"), { n: share.done, m: share.total })}>
                <Art name={art} size={26} /><span>{t(name)}</span>
                <Bar value={share?.done ?? 0} max={share?.total ?? 0} color={color} label={t(name)} />
                <b>{share ? <><CountUp value={percent(share)} />%</> : "…"}</b>
              </li>
            ))}
          </ul>
          <p className="m-muted">{t("skills_progress_hint")}</p>
        </>
      );
    }}</Load>
  );
}

function Skills({ summary, nav }: { summary: Async<Summary>; nav: Nav }) {
  const { t } = useLang();
  const me = useAsync<Me>(() => api("/me"), []);
  return (
    <Load state={summary} rows={3} height={150}>{(s) => (
      <>
        <div className="m-pair m-pair--loose">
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
        </div>
        <Performance summary={s} />
      </>
    )}</Load>
  );
}

function AchievementsTab({ summary, today, days, all }: { summary: Async<Summary>; today: Async<TodayData>; days: Async<DayHistory[]>; all: boolean }) {
  const { t } = useLang();
  const ach = useAsync<Achievements>(() => api("/progress/achievements"), []);
  const met = today.data && days.data ? goalDays(today.data.local_date, days.data) : 0;
  const streak = summary.data?.streak ?? 0;
  return (
    <>
      <section className="m-perfect">
        <Trophy />
        <div>
          <h2 className="m-h2">{t("perfect_week")}</h2>
          <p>{t("perfect_week_hint")}</p>
          <span className="m-pill m-pill--violet">{fill(t("n_of_7_days"), { n: met })}</span>
        </div>
      </section>
      <Load state={ach} rows={1} height={160}>{(a) => (
        <Section title={t("your_badges")} right={<span className="m-muted m-num">{fill(t("n_of_m"), { n: a.earned_count, m: a.all.length })}</span>}>
          <Badges key={String(all)} items={a.all} limit={all ? undefined : 5} />
        </Section>
      )}</Load>
      {summary.data && (
        <section className={"m-fire" + (streak ? "" : " is-out")}>
          <div>
            <h2 className="m-h2">{t(streak ? "on_fire" : "light_fire")}{streak > 0 && <Art name="flame" size={26} />}</h2>
            <p>{t(streak ? "keep_streak" : "light_fire_hint")}</p>
          </div>
          <Fire />
        </section>
      )}
    </>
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
      <div className="m-trio">
        <Module icon="grammar" color="var(--c-grammar)" title={t("cat_grammar")} done={grammar.filter((l) => l.completed).length} total={grammar.length} unit={t("unit_lessons")} explain={t("explain_grammar")} />
        <Module icon="listening" color="var(--c-listening)" title={t("cat_listening")} done={lessons.filter((l) => l.completed).length} total={lessons.length} unit={t("unit_lessons")} explain={t("explain_listening")} />
        <Module icon="cards" color="var(--c-vocabulary)" title={t("vocab_title")} done={vocab.data?.learned ?? 0} total={summary?.words_total ?? vocab.data?.total_cards ?? 0} unit={t("unit_words")} explain={t("explain_vocab")} />
        <Trend title={t("reading_title")} color="var(--c-reading)" points={readingPts} max={100}
          summaryText={avg === null ? t("no_attempts") : fill(t("avg_reading"), { n: avg, m: reading.data!.length })} />
        <Trend title={t("writing_title")} color="var(--c-writing)" points={writingPts} max={writing.data?.find((s) => s.evaluation)?.evaluation?.scale_max ?? 4}
          summaryText={writingPts.length ? t("explain_writing") : t("no_attempts")} />
        <Trend title={t("speaking_title")} color="var(--c-speaking)" points={speakingPts} max={speaking.data?.find((s) => s.evaluation)?.evaluation?.scale_max ?? 4}
          summaryText={speakingPts.length ? t("explain_speaking") : speaking.data?.length ? t("attempts_unscored") : t("no_attempts")} />
      </div>
    </Section>
  );
}

function Module({ icon, color, title, done, total, unit, explain }: { icon: "grammar" | "listening" | "cards"; color: string; title: string; done: number; total: number; unit: string; explain: string }) {
  const { t } = useLang();
  return (
    <div className="m-panel m-row-flex" style={hue(color)}>
      <Ring value={done} max={total} size={68} stroke={8} label={title}><Art name={icon} size={30} /></Ring>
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
