import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { AsyncView, Card, useAsync } from "../components/ui";
import { VideoPlayer, type VideoSource } from "../components/VideoPlayer";

interface Question { id: number; question_type: string; prompt: string; content: Record<string, unknown>; video_timestamp_sec?: number | null; }
interface LessonDetail {
  id: number; title: string; description?: string; learning_objective?: string; cefr_level: string; transcript?: string; topic?: string | null;
  video: VideoSource; subtitles: { tracks?: { lang?: string; label?: string; content?: string }[] }; vocabulary: string[];
  min_watch_ratio: number; require_quiz_pass: boolean; quiz_pass_ratio: number; questions: Question[]; video_progress?: { last_position_sec: number; watched_ratio: number; watch_condition_met: boolean };
  completed: boolean; source?: string; license?: string;
}

export function Lesson({ id, back }: { id: number; back: () => void }) {
  const { t } = useLang();
  const lesson = useAsync<LessonDetail>(() => api(`/lessons/${id}`), [id]);
  const progressTimer = useRef<number | null>(null);

  async function reportProgress(p: { position_sec: number; duration_sec: number; watched_ratio: number }) {
    // throttle
    if (progressTimer.current) return;
    progressTimer.current = window.setTimeout(() => { progressTimer.current = null; }, 4000);
    try { await api(`/lessons/${id}/progress`, { method: "POST", body: { position_sec: p.position_sec, duration_sec: p.duration_sec, watched_ratio_hint: p.watched_ratio } }); } catch { /* offline tolerated */ }
  }

  useEffect(() => { api(`/lessons/${id}/start`, { method: "POST", body: {} }).catch(() => {}); }, [id]);

  return (
    <div>
      <button className="ghost" onClick={back}>← {t("back")}</button>
      <AsyncView state={lesson}>{(l) => (
        <>
          <h1>{l.title}</h1>
          <p><span className="badge level">{l.cefr_level}</span> {l.topic ?? ""}</p>
          {l.learning_objective && <Card><strong>🎯</strong> {l.learning_objective}</Card>}

          <VideoPlayer source={l.video} startAt={l.video_progress?.last_position_sec ?? 0} onProgress={reportProgress} fallbackLabel={t("open_video_fallback")} />
          <p className="hint">{t("watch_hint")}</p>
          {(l.subtitles?.tracks?.length || l.transcript) && (
            <Card>
              {l.subtitles?.tracks?.length ? <p className="hint">{t("subtitles")} ✓</p> : null}
              {l.transcript && <details><summary>{t("transcript")}</summary><p>{l.transcript}</p></details>}
            </Card>
          )}
          {l.vocabulary?.length > 0 && (
            <Card><h3>{t("recommended_review")}</h3><div className="chips">{l.vocabulary.map((v) => <span className="chip" key={v}>{v}</span>)}</div></Card>
          )}
          <Quiz key={l.id} lessonId={l.id} questions={l.questions} vocab={l.vocabulary ?? []} />
        </>
      )}</AsyncView>
    </div>
  );
}

function Quiz({ lessonId, questions, vocab }: { lessonId: number; questions: Question[]; vocab: string[] }) {
  const { t } = useLang();
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [result, setResult] = useState<{ percent: number; passed: boolean; results: { question_id: number; correct: boolean | null; correct_answer: unknown; explanation?: string; video_timestamp_sec?: number | null }[]; lesson_completed: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [added, setAdded] = useState<Record<string, boolean>>({});

  async function submit() {
    setBusy(true);
    try {
      const r = await api<{ percent: number; passed: boolean; results: never[]; lesson_completed: boolean }>(`/lessons/${lessonId}/quiz`, { method: "POST", body: { answers, idempotency_key: `quiz-${lessonId}-${Object.keys(answers).length}` } });
      setResult({ percent: r.percent, passed: r.passed, results: r.results, lesson_completed: r.lesson_completed });
      haptic(r.passed ? "success" : "warning");
    } finally { setBusy(false); }
  }

  async function addWord(word: string) { try { await api("/vocab/cards", { method: "POST", body: { english: word, source: "lesson" } }); setAdded((a) => ({ ...a, [word]: true })); haptic("success"); } catch { /* ignore */ } }

  if (questions.length === 0) return null;

  return (
    <Card>
      <h2>{t("quiz_after_video")}</h2>
      {questions.map((q, i) => {
        const res = result?.results.find((r) => r.question_id === q.id);
        return (
          <div key={q.id} style={{ marginBottom: 12 }}>
            <p><strong>{i + 1}. {q.prompt}</strong></p>
            <QAnswer q={q} value={answers[String(q.id)]} onChange={(v) => setAnswers((a) => ({ ...a, [String(q.id)]: v }))} disabled={!!result} correct={res?.correct ?? null} expected={res?.correct_answer} />
            {res && <p className="hint">{res.correct ? `✓ ${t("correct")}` : `✗ ${t("not_correct")}`}{res.explanation ? ` — ${res.explanation}` : ""}</p>}
          </div>
        );
      })}
      {!result ? <button className="block" disabled={busy} onClick={submit}>{t("submit")}</button> : (
        <div>
          <h3>{t("quiz_result")}: {result.percent}% {result.passed ? "✓" : ""}</h3>
          {result.lesson_completed && <p className="success">{t("lesson_completed")}</p>}
          {vocab.length > 0 && (<><h4>{t("recommended_review")}</h4><div className="chips">{vocab.map((w) => <button key={w} className="chip" onClick={() => addWord(w)}>{added[w] ? `${t("added")} ✓ ` : "+ "}{w}</button>)}</div></>)}
        </div>
      )}
    </Card>
  );
}

function QAnswer({ q, value, onChange, disabled, correct, expected }: { q: Question; value: unknown; onChange: (v: unknown) => void; disabled: boolean; correct: boolean | null; expected: unknown }) {
  const { t } = useLang();
  const opts = q.content.options as string[] | undefined;
  if ((q.question_type === "multiple_choice" || q.question_type === "word_in_context" || q.question_type === "main_idea" || q.question_type === "detail" || q.question_type === "position") && opts) {
    return <div>{opts.map((o, i) => <button key={i} disabled={disabled} className={"quiz-opt" + (value === o ? " correct" : "") + (disabled && expected === o ? " correct" : "")} onClick={() => onChange(o)}>{o}</button>)}</div>;
  }
    if (q.question_type === "matching") {
      const left = (q.content.left as string[]) ?? [];
      const right = (q.content.right as string[]) ?? [];
      const pairs = (value as Record<string, string>) ?? {};
      return (
        <div>
          {left.map((l, i) => (
            <div key={i} className="row spread" style={{ marginBottom: 6 }}>
              <span style={{ flex: 1 }}>{l}</span>
              <select disabled={disabled} value={pairs[l] ?? ""} onChange={(e) => onChange({ ...pairs, [l]: e.target.value })} style={{ flex: 1 }}>
                <option value="">—</option>
                {right.map((r, j) => <option key={j} value={r}>{r}</option>)}
              </select>
            </div>
          ))}
        </div>
      );
    }
  if (q.question_type === "true_false" || q.question_type === "true_false_not_given") {
    const vals = q.question_type === "true_false" ? ["true", "false"] : ["true", "false", "not given"];
    return <div className="chips">{vals.map((v) => <button key={v} disabled={disabled} className={"chip" + (value === v ? " active" : "")} onClick={() => onChange(v)}>{v}</button>)}</div>;
  }
  return <input disabled={disabled} value={(value as string) ?? ""} onChange={(e) => onChange(e.target.value)} placeholder={t("your_answer")} />;
}

