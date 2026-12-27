import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { useAsync } from "../components/ui";
import { Icon } from "../components/ma/icons";
import { QuestionBlock, type Question, type Result } from "../components/ma/questions";
import { useRewards } from "../components/ma/rewards";
import { CountUp, EmptyState, Level, LevelFilter, Load, PageHead, Row, Section, Segmented } from "../components/ma/ui";
import { WordSheet } from "../components/ma/word";
import { fill, formatDate, newKey, type ReadingAttempt, type ReadingMaterial, type VocabItem } from "../lib/data";
import { WordChips } from "./Lesson";
import type { Nav } from "../App";

interface ReadingDetail { id: number; title: string; text: string; cefr_level: string; topic?: string | null; word_count: number; questions: Question[]; }
interface SubmitResult { percent: number; score: number; max_score: number; results: (Result & { question_id: number })[]; suggested_vocab?: string[]; skills_to_improve?: string[]; }

export function Reading({ id, nav }: { id?: number; nav: Nav }) {
  return id === undefined ? <ReadingList nav={nav} /> : <Article key={id} id={id} nav={nav} />;
}

function ReadingList({ nav }: { nav: Nav }) {
  const { t, lang } = useLang();
  const list = useAsync<ReadingMaterial[]>(() => api("/reading"), []);
  const history = useAsync<ReadingAttempt[]>(() => api("/reading/history/me"), []);
  const [tab, setTab] = useState<"library" | "history">("library");
  const [level, setLevel] = useState<string | null>(null);

  return (
    <div className="m-stack">
      <PageHead title={t("reading_title")} onBack={nav.back} />
      <Segmented label={t("reading_title")} value={tab} onChange={setTab} options={[{ value: "library", label: t("library") }, { value: "history", label: t("history") }]} />
      {tab === "library" ? (
        <Load state={list}>{(items) => {
          const levels = [...new Set(items.map((m) => m.cefr_level))].sort();
          const shown = items.filter((m) => !level || m.cefr_level === level);
          return (
            <>
              <LevelFilter levels={levels} value={level} onChange={setLevel} />
              {shown.length === 0 ? <EmptyState icon="reading">{t("no_items")}</EmptyState> : (
                <ul className="m-rows">
                  {shown.map((m) => (
                    <Row key={m.id} icon="reading" color="var(--c-reading)" title={m.title} done={m.completed}
                      meta={<><span>{m.cefr_level}</span>{m.topic && <span>{m.topic}</span>}<span>{m.word_count} {t("word_count")}</span></>}
                      onClick={() => nav.go({ name: "reading", id: m.id })} />
                  ))}
                </ul>
              )}
            </>
          );
        }}</Load>
      ) : (
        <Load state={history}>{(attempts) => attempts.length === 0 ? <EmptyState icon="clock">{t("empty")}</EmptyState> : (
          <ul className="m-rows">
            {attempts.map((a) => (
              <Row key={a.id} title={list.data?.find((m) => m.id === a.material_id)?.title ?? `#${a.material_id}`}
                meta={<><span>{formatDate(a.created_at, lang)}</span><span>{fill(t("n_of_m"), { n: a.score, m: a.max_score })}</span></>}
                right={<strong className="m-num">{Math.round(a.percent)}%</strong>}
                onClick={() => nav.go({ name: "reading", id: a.material_id })} />
            ))}
          </ul>
        )}</Load>
      )}
    </div>
  );
}

/** Split a paragraph so that words present in the vocabulary catalogue become tappable. */
function annotate(text: string, words: Map<string, VocabItem>, pattern: RegExp | null, onPick: (w: VocabItem) => void) {
  if (!pattern) return text;
  return text.split(pattern).map((part, i) => {
    const lower = part.toLowerCase();
    // the pattern also matches regular plurals of catalogue words
    const item = i % 2 ? words.get(lower) ?? words.get(lower.replace(/s$/, "")) ?? words.get(lower.replace(/es$/, "")) : undefined;
    return item ? <button key={i} type="button" className="m-word" onClick={() => onPick(item)}>{part}</button> : part;
  });
}

const SIZES = [16, 18, 21];

function Article({ id, nav }: { id: number; nav: Nav }) {
  const { t } = useLang();
  const { checkRewards, toast } = useRewards();
  const detail = useAsync<ReadingDetail>(() => api(`/reading/${id}`), [id]);
  const catalog = useAsync<VocabItem[]>(() => api("/vocab/catalog?limit=500"), []);
  const [word, setWord] = useState<VocabItem | null>(null);
  const [size, setSize] = useState(() => { try { return Number(localStorage.getItem("reader_size")) || 18; } catch { return 18; } });
  const [read, setRead] = useState(0);
  const articleRef = useRef<HTMLElement>(null);
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState(() => newKey(`reading-${id}`));

  const { words, pattern } = useMemo(() => {
    const map = new Map((catalog.data ?? []).map((v) => [v.english.toLowerCase(), v]));
    const alts = [...map.keys()].filter((w) => w.length > 2).sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    return { words: map, pattern: alts.length ? new RegExp(`(?<![\\p{L}'])((?:${alts.join("|")})(?:es|s)?)(?![\\p{L}'])`, "giu") : null };
  }, [catalog.data]);

  useEffect(() => {
    const onScroll = () => {
      const el = articleRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const seen = (window.innerHeight - r.top) / Math.max(1, r.height);
      setRead((prev) => Math.max(prev, Math.min(1, Math.max(0, seen))));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [detail.data, size]);

  function changeSize(dir: 1 | -1) {
    const next = SIZES[Math.min(SIZES.length - 1, Math.max(0, SIZES.indexOf(size) + dir))] ?? 18;
    setSize(next);
    try { localStorage.setItem("reader_size", String(next)); } catch { /* ignore */ }
  }

  async function submit() {
    setBusy(true);
    try {
      const r = await api<SubmitResult>(`/reading/${id}/submit`, { method: "POST", body: { answers, idempotency_key: key } });
      setResult(r); haptic("success"); void checkRewards();
    } catch (e) { toast((e as Error).message, "error"); }
    finally { setBusy(false); }
  }

  return (
    <div className="m-stack">
      <Load state={detail} rows={3} height={140}>{(m) => (
        <>
          <PageHead title={m.title} onBack={nav.back} />
          <div className="m-row-flex m-between">
            <div className="m-row-flex m-wrap"><Level level={m.cefr_level} /><span className="m-muted">{m.word_count} {t("word_count")}</span></div>
            <div className="m-row-flex" style={{ gap: 6 }}>
              <button className="m-iconbtn" onClick={() => changeSize(-1)} disabled={size === SIZES[0]} aria-label={t("text_smaller")}><span style={{ fontSize: 13 }}>A</span></button>
              <button className="m-iconbtn" onClick={() => changeSize(1)} disabled={size === SIZES[SIZES.length - 1]} aria-label={t("text_larger")}><span style={{ fontSize: 20 }}>A</span></button>
            </div>
          </div>
          <div className="m-readbar" role="progressbar" aria-label={t("reading_progress")} aria-valuenow={Math.round(read * 100)} aria-valuemin={0} aria-valuemax={100}>
            <span style={{ transform: `scaleX(${read})` }} />
          </div>
          <article className="m-reader" ref={articleRef} lang="en" style={{ "--reader-size": `${size}px` } as React.CSSProperties}>
            {m.text.split(/\n+/).filter(Boolean).map((p, i) => <p key={i}>{annotate(p, words, pattern, setWord)}</p>)}
          </article>
          {pattern && m.text.search(pattern) >= 0 && <p className="m-muted">{t("tap_words_hint")}</p>}
          <button className="m-btn" onClick={() => nav.go({ name: "assistant", context: { kind: "reading", title: m.title, text: m.text } })}>
            <Icon name="spark" size={18} />{t("ask_about_text")}
          </button>

          {m.questions.length > 0 && (
            <Section title={t("comprehension")}>
              <div className="m-panel">
                {m.questions.map((q, i) => (
                  <div key={q.id} className="m-question">
                    <QuestionBlock q={q} number={i + 1} value={answers[String(q.id)]} result={result?.results.find((r) => r.question_id === q.id)}
                      onChange={(v) => setAnswers((a) => ({ ...a, [String(q.id)]: v }))} />
                  </div>
                ))}
              </div>
              {!result ? (
                <button className="m-btn m-btn--primary m-btn--block" disabled={busy || Object.keys(answers).length === 0} onClick={submit}>{t("submit")}</button>
              ) : (
                <div className="m-panel m-stack m-stack--tight" role="status">
                  <p className="m-row-flex m-between"><span className="m-h2">{t("quiz_result")}</span><span className="m-score"><CountUp value={Math.round(result.percent)} />%</span></p>
                  {!!result.skills_to_improve?.length && <p className="m-sub">{t("weak_skills")}: {result.skills_to_improve.map((s) => s.replace(/_/g, " ")).join(", ")}</p>}
                  <button className="m-btn" onClick={() => { setResult(null); setAnswers({}); setKey(newKey(`reading-${id}`)); }}>{t("try_again")}</button>
                </div>
              )}
              {!!result?.suggested_vocab?.length && <Section title={t("recommended_review")}><WordChips words={result.suggested_vocab} source="reading" /></Section>}
            </Section>
          )}
        </>
      )}</Load>
      {!detail.data && <PageHead title={t("reading_title")} onBack={nav.back} />}

      {word && (
        <WordSheet item={word} onClose={() => setWord(null)} onAdded={() => {}}
          onAsk={() => nav.go({ name: "assistant", context: { kind: "word", title: word.english, text: detail.data?.text ?? "" } })} />
      )}
    </div>
  );
}
