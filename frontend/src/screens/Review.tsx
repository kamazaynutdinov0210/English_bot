/* Vocabulary Lab: the spaced-repetition session. Scheduling is entirely server-side (FSRS-style or SM-2). */
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { Art, Skyline, Trophy, type ArtName } from "../components/ma/art";
import { Icon } from "../components/ma/icons";
import { useRewards } from "../components/ma/rewards";
import { CountUp, EmptyState, ErrorBox, hue, PageHead, Sheet, Skeleton } from "../components/ma/ui";
import { fill, newKey, playAudio, resolveMedia, type TodayData, type VocabCard } from "../lib/data";
import type { Nav } from "../App";

type Mode = "learn" | "recall" | "recognition" | "audio" | "context";
type Grade = "again" | "hard" | "good" | "easy";
const GRADES: { grade: Grade; color: string; art: ArtName }[] = [
  { grade: "again", color: "#f0365f", art: "again" }, { grade: "hard", color: "#ef8f2f", art: "star" }, { grade: "good", color: "#0fb98a", art: "good" }, { grade: "easy", color: "#1a83f5", art: "easy" },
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
  const [graded, setGraded] = useState<Record<number, Grade>>({}); // by card_id, so a card is never scheduled twice
  const [way, setWay] = useState<"next" | "prev">("next");
  const [choosingMode, setChoosingMode] = useState(false);
  const [xp, setXp] = useState(0); // earned in this session, read back from the server
  const xpBefore = useRef<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const key = useRef(newKey("rev"));

  async function readXp() {
    try {
      const { total_xp } = await api<TodayData>("/progress/today");
      xpBefore.current ??= total_xp;
      setXp(total_xp - xpBefore.current);
    } catch { /* the pill is a bonus, reviewing works without it */ }
  }

  async function load() {
    setLoadError(null);
    try {
      void readXp();
      const [due, cards] = await Promise.all([api<VocabCard[]>("/vocab/due?limit=100"), api<VocabCard[]>("/vocab/cards?limit=500")]);
      setAll(cards); setQueue(due);
    } catch (e) { setLoadError((e as Error).message); }
  }
  useEffect(() => { void load(); }, []);

  const card = queue?.[idx];
  const answer = card && graded[card.card_id];
  const shown = revealed || !!answer;
  const reviewed = Object.keys(graded).length;
  const finished = queue !== null && idx >= queue.length;
  useEffect(() => { if (finished && reviewed > 0) { haptic("success"); void checkRewards(); } }, [finished]);

  const options = useMemo(() => {
    if (!card) return [];
    const others = all.filter((o) => o.english !== card.english).sort(() => Math.random() - 0.5).slice(0, 3);
    return [card.english, ...others.map((o) => o.english)].sort(() => Math.random() - 0.5);
  }, [card?.card_id, all]);

  function show(i: number) {
    key.current = newKey("rev");
    setWay(i < idx ? "prev" : "next");
    setRevealed(false); setPicked(null); setFailed(false); setIdx(i);
  }
  /** The next card without an answer, coming back round to skipped ones; past the end when there is none. */
  function advance(done: Record<number, Grade>) {
    const n = queue!.length;
    const step = queue!.findIndex((_, k) => k < n - 1 && !done[queue![(idx + 1 + k) % n].card_id]);
    show(step < 0 ? n : (idx + 1 + step) % n);
  }

  async function grade(g: Grade) {
    if (!card || saving || answer) return;
    setSaving(true); setFailed(false);
    try {
      const r = await api<{ interval_days?: number }>(`/vocab/cards/${card.card_id}/review`, { method: "POST", body: { grade: g, mode, idempotency_key: key.current } });
      haptic(g === "again" ? "warning" : "success");
      const done = { ...graded, [card.card_id]: g };
      setGraded(done);
      void readXp();
      if (r.interval_days !== undefined) {
        const days = Math.round(r.interval_days);
        toast(days < 1 ? t("next_review_soon") : fill(t("next_review_days"), { n: days }));
      }
      advance(done);
    } catch { setFailed(true); haptic("error"); }
    finally { setSaving(false); }
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLButtonElement && (e.key === " " || e.key === "Enter")) return;
      if (choosingMode) return;
      if (e.key === " " && !shown) { e.preventDefault(); setRevealed(true); }
      const n = Number(e.key);
      if (shown && n >= 1 && n <= 4) void grade(GRADES[n - 1].grade);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const head = <PageHead title={t("vocab_lab")} onBack={nav.back} right={queue?.length ? <span className="m-pill m-pill--gold" key={xp}><Art name="coin" size={24} />+{xp} {t("xp")}</span> : undefined} />;
  if (loadError) return <div className="m-stack">{head}<ErrorBox msg={loadError} onRetry={load} /></div>;
  if (queue === null) return <div className="m-stack">{head}<Skeleton rows={1} height={320} /></div>;
  if (queue.length === 0) return <div className="m-stack">{head}<EmptyState icon="check">{t("no_reviews_due")}</EmptyState></div>;

  if (!card) {
    return (
      <div className="m-stack">
        {head}
        <section className="m-hero m-finish" role="status">
          <Trophy />
          <h2>{t("session_complete")}</h2>
          <p className="m-sub">{fill(t("reviewed_n"), { n: reviewed })}</p>
          <dl className="m-finish-grades">
            {GRADES.map((g) => (
              <div key={g.grade} style={hue(g.color)}><dt>{t(`grade_${g.grade}`)}</dt><dd><Art name={g.art} size={24} /><CountUp value={Object.values(graded).filter((x) => x === g.grade).length} /></dd></div>
            ))}
          </dl>
        </section>
        <button className="m-btn m-btn--primary" onClick={() => (nav.back ? nav.back() : nav.go({ name: "vocab" }))}>{t("done")}</button>
      </div>
    );
  }

  const prompt = card.translation ?? card.definition ?? "";
  // the pictures that ship with the app are only the emoji with the word written under it, which the card already shows
  const photo = card.image_url?.startsWith("/seed-assets/") && card.emoji ? null : card.image_url;
  const audioButton = card.audio_url ? (
    <button type="button" className="m-say" onClick={(e) => { e.stopPropagation(); playAudio(card.audio_url!); }} aria-label={t("play_audio")}><Icon name="volume" size={20} /></button>
  ) : null;

  return (
    <div className="m-stack">
      {head}
      <div className="m-lab">
        <Skyline />
        <div key={`${card.card_id}-${mode}`} className={`m-flip m-card-${way}` + (shown ? " is-flipped" : "")} onClick={() => mode !== "recognition" && setRevealed(true)}>
          <div className="m-flip-inner">
            <div className="m-face" aria-hidden={shown}>
              {mode === "learn" && (
                <>
                  {photo ? <img src={resolveMedia(photo)} alt="" /> : card.emoji && <span className="m-emoji" aria-hidden>{card.emoji}</span>}
                  <p className="m-headword" lang="en">{card.english}</p>
                  {card.part_of_speech && <span className="m-muted">{card.part_of_speech}</span>}
                  {audioButton ?? <span className="m-muted">{t("no_audio")}</span>}
                </>
              )}
              {(mode === "recall" || mode === "recognition") && <p className="m-headword m-headword--prompt">{prompt}</p>}
              {mode === "audio" && (
                <>
                  <button type="button" className="m-mic" onClick={(e) => { e.stopPropagation(); if (card.audio_url) playAudio(card.audio_url); }} disabled={!card.audio_url} aria-label={t("play_audio")}>
                    <Icon name="volume" size={34} />
                  </button>
                  {!card.audio_url && <p className="m-muted">{t("no_audio")}</p>}
                </>
              )}
              {mode === "context" && <p className="m-headword m-headword--prompt" lang="en">{blank(card.example_en, card.english)}</p>}
              {mode !== "recognition" && <p className="m-muted">{t("card_front_hint")}</p>}
            </div>
            <div className="m-face m-face--back" aria-hidden={!shown}>
              {shown && (
                <>
                  {picked !== null && <p className={"m-verdict " + (picked === card.english ? "is-right" : "is-wrong")} role="status">{picked === card.english ? t("correct") : t("not_correct")}</p>}
                  {photo && <img src={resolveMedia(photo)} alt={card.image_alt ?? card.english} />}
                  <p className="m-headword" lang="en">{card.english}</p>
                  {card.ipa && <p className="m-ipa">{card.ipa}</p>}
                  <div className="m-face-row">{!photo && card.emoji && <span className="m-emoji" aria-hidden>{card.emoji}</span>}{card.cefr_level && <span className="m-cardlevel">{card.cefr_level}</span>}{audioButton}</div>
                  <p>{prompt}</p>
                  {card.example_en && <p className="m-face-example"><q lang="en">{card.example_en}</q>{card.example_translation && <span className="m-muted">{card.example_translation}</span>}</p>}
                </>
              )}
            </div>
          </div>
        </div>
      </div>

      {!shown && mode === "recognition" && (
        <div className="m-choices">
          {options.map((o) => <button key={o} className="m-choice" lang="en" onClick={() => { setPicked(o); setRevealed(true); haptic(o === card.english ? "success" : "warning"); }}>{o}</button>)}
        </div>
      )}
      {!shown && mode !== "recognition" && <button className="m-btn m-btn--primary m-btn--block" onClick={() => setRevealed(true)}>{t("show_answer")}</button>}
      {shown && !answer && (
        <div className="m-grades" role="group" aria-label={t("how_well")}>
          {GRADES.map((g) => <button key={g.grade} style={hue(g.color)} disabled={saving} onClick={() => grade(g.grade)}><Art name={g.art} size={30} />{t(`grade_${g.grade}`)}</button>)}
        </div>
      )}
      {answer && <p className="m-note m-note--ok">{fill(t("you_answered"), { grade: t(`grade_${answer}`) })}</p>}
      {failed && (
        <div className="m-note m-note--bad" role="alert">
          <p>{t("review_not_saved")}</p>
          <button className="m-btn m-btn--sm" style={{ marginTop: 8 }} onClick={() => advance(graded)}>{t("skip_card")}</button>
        </div>
      )}

      <div className="m-pager">
        <button className="m-iconbtn" disabled={idx === 0 || saving} onClick={() => show(idx - 1)} aria-label={t("prev_card")}><Icon name="back" /></button>
        <div>
          <p aria-live="polite">{idx + 1} / {queue.length}</p>
          <button className="m-link" onClick={() => setChoosingMode(true)}>{fill(t("mode_now"), { mode: t(`mode_${mode}`) })}</button>
        </div>
        <button className="m-iconbtn" disabled={idx === queue.length - 1 || saving} onClick={() => show(idx + 1)} aria-label={t("next_card")}><Icon name="next" /></button>
      </div>

      {choosingMode && (
        <Sheet title={t("review_mode")} onClose={() => setChoosingMode(false)}>
          <div className="m-choices">
            {MODES.map((m) => <button key={m} className="m-choice" aria-pressed={m === mode} onClick={() => { setMode(m); setRevealed(false); setPicked(null); setChoosingMode(false); }}>{t(`mode_${m}`)}</button>)}
          </div>
        </Sheet>
      )}
    </div>
  );
}

function blank(example: string | null | undefined, word: string): string {
  if (!example) return "____";
  return example.replace(new RegExp(word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig"), "____");
}
