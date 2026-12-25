/* Spaced-repetition session. Scheduling is entirely server-side (FSRS-style or SM-2). */
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { Icon } from "../components/ma/icons";
import { useRewards } from "../components/ma/rewards";
import { Bar, EmptyState, ErrorBox, hue, PageHead, Segmented, Skeleton } from "../components/ma/ui";
import { fill, newKey, playAudio, resolveMedia, type VocabCard } from "../lib/data";
import type { Nav } from "../App";

type Mode = "learn" | "recall" | "recognition" | "audio" | "context";
type Grade = "again" | "hard" | "good" | "easy";
const GRADES: { grade: Grade; color: string }[] = [
  { grade: "again", color: "var(--danger)" }, { grade: "hard", color: "var(--warning)" }, { grade: "good", color: "var(--blue)" }, { grade: "easy", color: "var(--success)" },
];
const MODES: Mode[] = ["learn", "recall", "recognition", "audio", "context"];

export function Review({ nav }: { nav: Nav }) {
  const { t } = useLang();
  const { toast, checkRewards } = useRewards();
  const [queue, setQueue] = useState<VocabCard[] | null>(null);
  const [all, setAll] = useState<VocabCard[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [idx, setIdx] = useState(0);
  const [mode, setMode] = useState<Mode>("recall");
  const [revealed, setRevealed] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const [tally, setTally] = useState<Record<Grade, number>>({ again: 0, hard: 0, good: 0, easy: 0 });
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const key = useRef(newKey("rev"));

  async function load() {
    setLoadError(null);
    try {
      const [due, cards] = await Promise.all([api<VocabCard[]>("/vocab/due?limit=100"), api<VocabCard[]>("/vocab/cards?limit=500")]);
      setAll(cards); setQueue(due);
    } catch (e) { setLoadError((e as Error).message); }
  }
  useEffect(() => { void load(); }, []);

  const card = queue?.[idx];
  const reviewed = tally.again + tally.hard + tally.good + tally.easy;
  const finished = queue !== null && idx >= queue.length;
  useEffect(() => { if (finished && reviewed > 0) { haptic("success"); void checkRewards(); } }, [finished]);

  const options = useMemo(() => {
    if (!card) return [];
    const others = all.filter((o) => o.english !== card.english).sort(() => Math.random() - 0.5).slice(0, 3);
    return [card.english, ...others.map((o) => o.english)].sort(() => Math.random() - 0.5);
  }, [card?.card_id, all]);

  function next() {
    key.current = newKey("rev");
    setRevealed(false); setPicked(null); setFailed(false); setIdx((i) => i + 1);
  }

  async function grade(g: Grade) {
    if (!card || saving) return;
    setSaving(true); setFailed(false);
    try {
      const r = await api<{ interval_days?: number }>(`/vocab/cards/${card.card_id}/review`, { method: "POST", body: { grade: g, mode, idempotency_key: key.current } });
      haptic(g === "again" ? "warning" : "success");
      setTally((x) => ({ ...x, [g]: x[g] + 1 }));
      if (r.interval_days !== undefined) {
        const days = Math.round(r.interval_days);
        toast(days < 1 ? t("next_review_soon") : fill(t("next_review_days"), { n: days }));
      }
      next();
    } catch { setFailed(true); haptic("error"); }
    finally { setSaving(false); }
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLButtonElement && (e.key === " " || e.key === "Enter")) return;
      if (e.key === " " && !revealed) { e.preventDefault(); setRevealed(true); }
      const n = Number(e.key);
      if (revealed && n >= 1 && n <= 4) void grade(GRADES[n - 1].grade);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const head = <PageHead title={t("review_session")} onBack={nav.back} />;
  if (loadError) return <div className="m-stack">{head}<ErrorBox msg={loadError} onRetry={load} /></div>;
  if (queue === null) return <div className="m-stack">{head}<Skeleton rows={1} height={320} /></div>;
  if (queue.length === 0) return <div className="m-stack">{head}<EmptyState icon="check">{t("no_reviews_due")}</EmptyState></div>;

  if (!card) {
    return (
      <div className="m-stack">
        {head}
        <section className="m-hero" style={{ textAlign: "center", alignItems: "center" }} role="status">
          <Icon name="trophy" size={48} className="m-warn" />
          <h2>{t("session_complete")}</h2>
          <p className="m-sub">{fill(t("reviewed_n"), { n: reviewed })}</p>
          <dl className="m-stats m-stats--4" style={{ width: "100%", margin: 0 }}>
            {GRADES.map((g) => (
              <div className="m-stat" key={g.grade}>
                <dt className="m-stat-label" style={{ justifyContent: "center" }}>{t(`grade_${g.grade}`)}</dt>
                <dd className="m-stat-value" style={{ margin: 0, justifyContent: "center" }}>{tally[g.grade]}</dd>
              </div>
            ))}
          </dl>
        </section>
        <button className="m-btn m-btn--primary" onClick={() => (nav.back ? nav.back() : nav.go({ name: "vocab" }))}>{t("done")}</button>
      </div>
    );
  }

  const prompt = card.translation ?? card.definition ?? "";
  const audioButton = card.audio_url ? (
    <button type="button" className="m-iconbtn" onClick={(e) => { e.stopPropagation(); playAudio(card.audio_url!); }} aria-label={t("play_audio")}><Icon name="volume" /></button>
  ) : <span className="m-muted">{t("no_audio")}</span>;

  return (
    <div className="m-stack">
      {head}
      <div className="m-row-flex">
        <div className="m-grow"><Bar value={idx} max={queue.length} color="var(--c-vocabulary)" label={t("review_progress")} /></div>
        <span className="m-muted m-num">{fill(t("n_of_m"), { n: idx + 1, m: queue.length })}</span>
      </div>
      <Segmented<Mode> label={t("review_mode")} value={mode} onChange={(m) => { setMode(m); setRevealed(false); setPicked(null); }}
        options={MODES.map((m) => ({ value: m, label: t(`mode_${m}`) }))} />

      <div key={`${card.card_id}-${mode}`} className={"m-flip m-card-enter" + (revealed ? " is-flipped" : "")} onClick={() => mode !== "recognition" && setRevealed(true)}>
        <div className="m-flip-inner">
          <div className="m-face" aria-hidden={revealed}>
            {mode === "learn" && (
              <>
                {card.image_url ? <img src={resolveMedia(card.image_url)} alt="" /> : card.emoji && <span className="m-emoji" aria-hidden>{card.emoji}</span>}
                <p className="m-headword" lang="en">{card.english}</p>
                {card.part_of_speech && <span className="m-muted">{card.part_of_speech}</span>}
                {audioButton}
              </>
            )}
            {(mode === "recall" || mode === "recognition") && <p className="m-headword">{prompt}</p>}
            {mode === "audio" && (
              <>
                <button type="button" className="m-mic" onClick={(e) => { e.stopPropagation(); if (card.audio_url) playAudio(card.audio_url); }} disabled={!card.audio_url} aria-label={t("play_audio")}>
                  <Icon name="volume" size={34} />
                </button>
                {!card.audio_url && <p className="m-muted">{t("no_audio")}</p>}
              </>
            )}
            {mode === "context" && <p className="m-prose" lang="en" style={{ fontSize: 22 }}>{blank(card.example_en, card.english)}</p>}
            {mode !== "recognition" && <p className="m-muted">{t("card_front_hint")}</p>}
          </div>
          <div className="m-face m-face--back" aria-hidden={!revealed}>
            {revealed && (
              <>
                {picked !== null && <p className={picked === card.english ? "m-ok" : "m-bad"} role="status">{picked === card.english ? t("correct") : t("not_correct")}</p>}
                {card.image_url && <img src={resolveMedia(card.image_url)} alt={card.image_alt ?? card.english} />}
                <p className="m-headword" lang="en">{card.english}</p>
                {card.ipa && <p className="m-ipa">{card.ipa}</p>}
                <p style={{ fontSize: 18 }}>{prompt}</p>
                {card.example_en && <p className="m-sub"><span lang="en" className="m-prose">{card.example_en}</span>{card.example_translation && <span className="m-muted" style={{ display: "block" }}>{card.example_translation}</span>}</p>}
                {audioButton}
              </>
            )}
          </div>
        </div>
      </div>

      {!revealed && mode === "recognition" && (
        <div className="m-choices">
          {options.map((o) => <button key={o} className="m-choice" lang="en" onClick={() => { setPicked(o); setRevealed(true); haptic(o === card.english ? "success" : "warning"); }}>{o}</button>)}
        </div>
      )}
      {!revealed && mode !== "recognition" && <button className="m-btn m-btn--primary m-btn--block" onClick={() => setRevealed(true)}>{t("show_answer")}</button>}

      {revealed && (
        <div className="m-grades" role="group" aria-label={t("how_well")}>
          {GRADES.map((g) => <button key={g.grade} style={hue(g.color)} disabled={saving} onClick={() => grade(g.grade)}>{t(`grade_${g.grade}`)}</button>)}
        </div>
      )}
      {failed && (
        <div className="m-note m-note--bad" role="alert">
          <p>{t("review_not_saved")}</p>
          <button className="m-btn m-btn--sm" style={{ marginTop: 8 }} onClick={next}>{t("skip_card")}</button>
        </div>
      )}
    </div>
  );
}

function blank(example: string | null | undefined, word: string): string {
  if (!example) return "____";
  return example.replace(new RegExp(word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig"), "____");
}
