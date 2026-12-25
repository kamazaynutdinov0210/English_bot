import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { useAsync } from "../components/ui";
import { VideoPlayer, type VideoSource } from "../components/VideoPlayer";
import { Icon } from "../components/ma/icons";
import { QuestionBlock, type Question, type Result } from "../components/ma/questions";
import { useRewards } from "../components/ma/rewards";
import { Level, Load, PageHead, Section } from "../components/ma/ui";
import { fill, newKey } from "../lib/data";
import type { Nav } from "../App";

interface LessonQuestion extends Question { video_timestamp_sec?: number | null; }
interface LessonDetail {
  id: number; title: string; description?: string; learning_objective?: string; cefr_level: string; transcript?: string; topic?: string | null;
  video: VideoSource; subtitles: { tracks?: { lang?: string; label?: string; content?: string }[] }; vocabulary: string[];
  questions: LessonQuestion[]; video_progress?: { last_position_sec: number } | null; completed: boolean;
}
interface QuizResult { percent: number; passed: boolean; results: (Result & { question_id: number; video_timestamp_sec?: number | null })[]; lesson_completed: boolean; }
type Progress = { position_sec: number; duration_sec: number; watched_ratio: number };

export function Lesson({ id, nav }: { id: number; nav: Nav }) {
  const { t } = useLang();
  const lesson = useAsync<LessonDetail>(() => api(`/lessons/${id}`), [id]);
  const seekRef = useRef<((s: number) => void) | null>(null);
  const [showTranscript, setShowTranscript] = useState(false);

  // Throttle with a trailing send, so the final position is not lost.
  const timer = useRef<number | null>(null);
  const pending = useRef<Progress | null>(null);
  const send = () => {
    const p = pending.current;
    pending.current = null;
    if (!p) return;
    api(`/lessons/${id}/progress`, { method: "POST", body: { position_sec: p.position_sec, duration_sec: p.duration_sec, watched_ratio_hint: p.watched_ratio } }).catch(() => { /* offline tolerated */ });
  };
  function reportProgress(p: Progress) {
    pending.current = p;
    if (timer.current) return;
    send();
    timer.current = window.setTimeout(() => { timer.current = null; send(); }, 4000);
  }

  useEffect(() => {
    api(`/lessons/${id}/start`, { method: "POST", body: {} }).catch(() => {});
    return () => { if (timer.current) window.clearTimeout(timer.current); send(); };
  }, [id]);

  return (
    <div className="m-stack">
      <Load state={lesson} rows={3} height={140}>{(l) => (
        <>
          <PageHead title={l.title} onBack={nav.back} />
          <div className="m-row-flex m-wrap"><Level level={l.cefr_level} />{l.topic && <span className="m-muted">{l.topic}</span>}{l.completed && <span className="m-ok m-small">{t("lesson_completed")}</span>}</div>
          {l.learning_objective && (
            <p className="m-row-flex"><Icon name="target" className="m-warn" /><span className="m-sub">{l.learning_objective}</span></p>
          )}

          <VideoPlayer source={l.video} startAt={l.video_progress?.last_position_sec ?? 0} onProgress={reportProgress} fallbackLabel={t("open_video_fallback")} seekRef={seekRef} />
          <p className="m-muted">{t("watch_hint")}</p>

          {l.transcript && (
            <section className="m-panel m-stack m-stack--tight">
              <div className="m-row-flex m-between">
                <h2 className="m-h2">{t("transcript")}</h2>
                <button className="m-btn m-btn--sm" aria-expanded={showTranscript} onClick={() => setShowTranscript((v) => !v)}>{showTranscript ? t("hide") : t("show")}</button>
              </div>
              {showTranscript ? <p className="m-prose">{l.transcript}</p> : <p className="m-muted">{t("transcript_hint")}</p>}
            </section>
          )}

          {l.vocabulary?.length > 0 && (
            <Section title={t("lesson_words")}><WordChips words={l.vocabulary} source="lesson" /></Section>
          )}

          <Quiz key={l.id} lessonId={l.id} questions={l.questions} onSeek={l.video.provider === "none" ? undefined : (s) => seekRef.current?.(s)} />

          <ul className="m-rows">
            <li><button className="m-row" onClick={() => nav.go({ name: "assistant", context: { kind: "lesson", title: l.title, text: l.transcript ?? "" } })}>
              <Icon name="spark" className="m-warn" /><span className="m-row-text">{t("ask_about_lesson")}</span><Icon name="next" size={18} className="m-chev" />
            </button></li>
          </ul>
        </>
      )}</Load>
      {!lesson.data && <PageHead title={t("lessons")} onBack={nav.back} />}
    </div>
  );
}

export function WordChips({ words, source }: { words: string[]; source: "lesson" | "reading" }) {
  const { t } = useLang();
  const { toast } = useRewards();
  const [added, setAdded] = useState<Record<string, boolean>>({});

  async function addWord(word: string) {
    try {
      await api("/vocab/cards", { method: "POST", body: { english: word, source } });
      setAdded((a) => ({ ...a, [word]: true }));
      haptic("success");
    } catch (e) { toast((e as Error).message, "error"); }
  }

  return (
    <div className="m-chips">
      {words.map((w) => (
        <button key={w} className="m-chip" aria-pressed={!!added[w]} disabled={added[w]} onClick={() => addWord(w)} aria-label={fill(t(added[w] ? "word_added" : "add_word_named"), { word: w })}>
          <Icon name={added[w] ? "check" : "plus"} size={15} />{w}
        </button>
      ))}
    </div>
  );
}

function Quiz({ lessonId, questions, onSeek }: { lessonId: number; questions: LessonQuestion[]; onSeek?: (s: number) => void }) {
  const { t } = useLang();
  const { checkRewards, toast } = useRewards();
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState(() => newKey(`quiz-${lessonId}`));

  async function submit() {
    setBusy(true);
    try {
      const r = await api<QuizResult>(`/lessons/${lessonId}/quiz`, { method: "POST", body: { answers, idempotency_key: key } });
      setResult(r);
      haptic(r.passed ? "success" : "warning");
      void checkRewards();
    } catch (e) { toast((e as Error).message, "error"); }
    finally { setBusy(false); }
  }

  function retry() { setResult(null); setAnswers({}); setKey(newKey(`quiz-${lessonId}`)); }

  if (questions.length === 0) return null;
  const answered = questions.filter((q) => {
    const a = answers[String(q.id)];
    return a !== undefined && (a !== "" || Array.isArray(q.content.options)); // "" can be a real option
  }).length;

  return (
    <Section title={t("quiz_after_video")} right={<span className="m-muted m-num">{fill(t("answered_n"), { n: answered, m: questions.length })}</span>}>
      <div className="m-panel">
        {questions.map((q, i) => {
          const res = result?.results.find((r) => r.question_id === q.id);
          return (
            <div key={q.id} className="m-question">
              <QuestionBlock q={q} number={i + 1} value={answers[String(q.id)]} result={res} onChange={(v) => setAnswers((a) => ({ ...a, [String(q.id)]: v }))} />
              {res && onSeek && q.video_timestamp_sec != null && (
                <button className="m-chip" style={{ alignSelf: "flex-start" }} onClick={() => onSeek(q.video_timestamp_sec!)}>
                  <Icon name="replay" size={16} />{t("replay_part")}
                </button>
              )}
            </div>
          );
        })}
      </div>
      {!result ? <button className="m-btn m-btn--primary m-btn--block" disabled={busy || answered === 0} onClick={submit}>{t("submit")}</button> : (
        <div className="m-panel m-stack m-stack--tight" role="status">
          <p className="m-row-flex m-between"><span className="m-h2">{t("quiz_result")}</span><span className="m-score m-num">{result.percent}%</span></p>
          {result.lesson_completed && <p className="m-ok">{t("lesson_completed")}</p>}
          <button className="m-btn" onClick={retry}>{t("try_again")}</button>
        </div>
      )}
    </Section>
  );
}
