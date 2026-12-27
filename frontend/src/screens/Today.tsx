/* Home dashboard. Every number on this screen comes from the API. */
import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { useAsync } from "../components/ui";
import { Art, Brand, London, MagicBook, type ArtName } from "../components/ma/art";
import { Icon, type IconName } from "../components/ma/icons";
import { Avatar, Bar, CountUp, hue, Load, Ring, Row, Section, Sheet, Tile } from "../components/ma/ui";
import {
  fill, formatDuration, isGrammarLesson, lastDays, loadContent, percent, weekday, type DayHistory, type Summary, type TodayData, type VocabDaily,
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

interface Recommendation { key: string; title: string; why: string; about?: string | null; time?: string | null; icon: IconName; color: string; route: Route; }

export function Today({ me, nav }: { me: Me; nav: Nav }) {
  const { t } = useLang();
  const today = useAsync<TodayData>(() => api("/progress/today"), []);
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const days = useAsync<DayHistory[]>(() => api("/progress/daily-history?days=7"), []);
  const due = useAsync<VocabDaily>(() => api("/vocab/daily-goal"), []);
  const content = useAsync(loadContent, []);
  const [bell, setBell] = useState(false);

  const dueCount = due.data?.due_reviews ?? 0;
  const { nextLesson, nextReading, nextTask, overall } = content.data ?? {};

  const recs: Recommendation[] = [];
  if (dueCount > 0) recs.push({ key: "review", title: t("start_review"), why: fill(t("rec_due"), { n: dueCount }), icon: "cards", color: "var(--c-vocabulary)", route: { name: "review" } });
  if (nextLesson) {
    const grammar = isGrammarLesson(nextLesson);
    recs.push({
      key: "lesson", title: nextLesson.title, why: t("rec_lesson"), about: nextLesson.learning_objective || nextLesson.description, time: nextLesson.duration_seconds ? formatDuration(nextLesson.duration_seconds, t) : null,
      icon: grammar ? "grammar" : "listening", color: grammar ? "var(--c-grammar)" : "var(--c-listening)", route: { name: "lesson", id: nextLesson.id },
    });
  }
  if (nextReading) recs.push({ key: "reading", title: nextReading.title, why: t("rec_reading"), about: `${nextReading.word_count} ${t("word_count")}`, icon: "reading", color: "var(--c-reading)", route: { name: "reading", id: nextReading.id } });
  if (nextTask) recs.push({ key: "writing", title: nextTask.title, why: t("rec_writing"), about: nextTask.instruction, time: nextTask.time_guidance_minutes ? fill(t("minutes_n"), { n: nextTask.time_guidance_minutes }) : null, icon: "writing", color: "var(--c-writing)", route: { name: "writing", id: nextTask.id } });
  recs.push({ key: "speaking", title: t("speaking_title"), why: t("rec_speaking"), about: t("about_speaking"), icon: "mic", color: "var(--c-speaking)", route: { name: "speaking" } });

  // the card shows the next new thing; words to review are the main button and the list below
  const next = recs.find((r) => r.key !== "review")!;
  const name = me.first_name || me.username || t("profile_learner");
  const [heroStart, heroWord, heroEnd] = t("hero_title").split("*");

  return (
    <div className="m-home">
      <header className="m-homehead">
        <div className="m-phone"><Brand /></div>
        <button className="m-me" onClick={() => nav.go({ name: "profile" })} aria-label={t("profile_title")}><Avatar name={name} /></button>
        <div className="m-hello">
          <h1 className="m-break">{fill(t("hello"), { name })}</h1>
          <p>{me.streak > 0 ? t("keep_going") : t("start_today")}</p>
        </div>
        <p className="m-headstat m-wide"><Art name="flame" size={34} /><span><b><CountUp value={me.streak} /></b><small>{t("day_streak")}</small></span></p>
        <p className="m-headstat m-headstat--xp m-wide"><Art name="xp" size={34} /><span><b><CountUp value={me.total_xp} /></b><small>{t("xp")}</small></span></p>
        <button className="m-iconbtn" onClick={() => setBell(true)} aria-label={dueCount ? `${t("notifications")}: ${fill(t("rec_due"), { n: dueCount })}` : t("notifications")}>
          <Icon name="bell" className={dueCount ? "m-ringing" : ""} />
          {dueCount > 0 && <span className="m-badge-dot">{dueCount > 99 ? "99+" : dueCount}</span>}
        </button>
      </header>

      <section className="m-london-hero" aria-labelledby="hero-title">
        <London />
        <h2 id="hero-title"><i>{heroStart}</i><em>{heroWord}</em>{heroEnd}</h2>
        <p>{t("hero_sub")} <span className="m-wide">{t("hero_sub_more")}</span></p>
        <button className="m-cta" onClick={() => nav.go(content.data ? recs[0].route : { name: "learn" })}>{t("continue_learning")}<Icon name="arrow" size={20} /></button>
        <div className="m-overall m-wide">
          <span>{t("overall_progress")}</span>
          <Bar value={overall?.done ?? 0} max={overall?.total ?? 1} label={t("overall_progress")} />
          <b><CountUp value={overall ? percent(overall) : 0} />%</b>
        </div>
      </section>

      <section className="m-panel m-goal" aria-labelledby="goal-title">
        <h2 className="m-h2" id="goal-title">{t("daily_goal")}</h2>
        <Load state={today} rows={1} height={104}>{(d) => {
          const left = d.goal_met ? t("goal_complete") : fill(t("n_left"), { n: Math.max(0, d.goal_target - d.activities_done) });
          return (
            <>
              <p className="m-goal-count m-phone"><CountUp value={d.activities_done} /> / {d.goal_target} <small>{t("unit_activities")}</small></p>
              <p className="m-sub m-phone">{left}</p>
              <Ring value={d.activities_done} max={d.goal_target} label={`${t("daily_goal")}: ${t("unit_activities")}`}>
                <span className="m-goal-count m-wide"><CountUp value={d.activities_done} /> <small>/ {d.goal_target}</small></span>
                <span className="m-goal-left m-wide">{left}<Art name={d.goal_met ? "good" : "bolt"} size={16} /></span>
                <Art name={d.goal_met ? "good" : "bolt"} size={46} className="m-phone m-floating" />
              </Ring>
              <WeekBars today={d.local_date} days={days.data ?? []} />
            </>
          );
        }}</Load>
        <Load state={summary} rows={1} height={64}>{(s) => (
          <dl className="m-goal-stats m-wide">
            <GoalStat art="flame" label={t("streak")} value={s.streak} />
            <GoalStat art="star" label={t("xp")} value={s.total_xp} />
            <GoalStat art="reading" label={t("nav_vocab")} value={s.words_learned} />
            <GoalStat art="trophy" label={t("lessons")} value={s.lessons_completed} />
          </dl>
        )}</Load>
      </section>

      <section className="m-quick" aria-labelledby="quick-title">
        <span className="m-notch" aria-hidden="true" />
        <div className="m-section-head">
          <h2 className="m-h2" id="quick-title"><span className="m-wide">{t("quick_practice")}</span><span className="m-phone">{t("quick_actions")}</span></h2>
          <button className="m-link m-phone" onClick={() => nav.go({ name: "learn" })}>{t("see_all")}<Icon name="arrow" size={17} /></button>
        </div>
        <p className="m-wide">{t("choose_skill")}</p>
        <div className="m-practice">
          {PRACTICE.filter((p) => p.key !== "writing_title").map((p) => (
            <button key={p.key} style={hue(p.color)} onClick={() => nav.go(p.route)}><Tile icon={p.icon} size={36} />{t(p.key)}</button>
          ))}
        </div>
      </section>

      {content.loading ? <div className="m-skel m-next" /> : (
        <section className="m-panel m-next" aria-labelledby="next-title">
          <MagicBook />
          <div className="m-section-head"><h2 className="m-h2" id="next-title">{next.why}</h2>{next.time && <span className="m-pill"><Icon name="clock" size={15} />{next.time}</span>}</div>
          <span className="m-tile" aria-hidden="true"><Art name="reading" size={40} /></span>
          <div className="m-next-text">
            <h3 className="m-break">{next.title}</h3>
            {next.about && <p>{next.about}</p>}
            <button className="m-cta m-cta--blue" onClick={() => nav.go(next.route)}>{next.key === "lesson" ? t("start_lesson") : t("start")}<Icon name="arrow" size={18} /></button>
          </div>
        </section>
      )}

      <div className="m-home-more">
        {!me.diagnosed_level && <ul className="m-rows"><Row icon="target" color="var(--cyan)" title={t("start_placement")} meta={t("level_unknown")} onClick={() => nav.go({ name: "placement" })} /></ul>}
        {content.data && recs.length > 1 && (
          <Section title={t("recommended_today")}>
            <ul className="m-rows">
              {recs.filter((r) => r !== next).slice(0, 3).map((r) => <Row key={r.key} icon={r.icon} color={r.color} title={r.title} meta={r.why} onClick={() => nav.go(r.route)} />)}
            </ul>
          </Section>
        )}
        <ul className="m-rows"><Row icon="spark" color="var(--purple)" title={t("assistant_title")} meta={t("assistant_tagline")} onClick={() => nav.go({ name: "assistant" })} /></ul>
        <p className="m-muted">{t("disclaimer_short")}</p>
      </div>

      {bell && <Notifications dueCount={dueCount} nav={nav} onClose={() => setBell(false)} />}
    </div>
  );
}

/** Activities on each of the last seven days, today last. */
function WeekBars({ today, days }: { today: string; days: DayHistory[] }) {
  const { t, lang } = useLang();
  const done = new Map(days.map((d) => [d.local_date, d.activities_done]));
  const week = lastDays(today, 7).map((day) => ({ day, n: done.get(day) ?? 0 }));
  const top = Math.max(1, ...week.map((d) => d.n));
  return (
    <ol className="m-weekbars m-wide" aria-label={t("activities_per_day")}>
      {week.map(({ day, n }) => (
        <li key={day} title={fill(t("activities_n"), { n })} className={day === today ? "is-today" : undefined}>
          <span><i style={{ height: `${(n / top) * 100}%` }} /></span>
          {weekday(day, lang, "short")}<span className="sr-only">: {fill(t("activities_n"), { n })}</span>
        </li>
      ))}
    </ol>
  );
}

function GoalStat({ art, label, value }: { art: ArtName; label: string; value: number }) {
  return <div><dt>{label}</dt><dd><Art name={art} size={21} /><CountUp value={value} /></dd></div>;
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
