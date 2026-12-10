import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { AsyncView, Card, useAsync } from "../components/ui";

interface Material { id: number; title: string; cefr_level: string; topic?: string; word_count: number; material_type: string; completed: boolean; }
interface ReadingDetail { id: number; title: string; text: string; cefr_level: string; questions: { id: number; question_type: string; prompt: string; content: Record<string, unknown>; subskill?: string }[]; }
interface ReadingAttempt { id: number; material_id: number; percent: number; score: number; max_score: number; created_at: string; }

export function Reading() {
  const { t } = useLang();
  const [open, setOpen] = useState<ReadingDetail | null>(null);
  const list = useAsync<Material[]>(() => api("/reading"), []);
  const history = useAsync<ReadingAttempt[]>(() => api("/reading/history/me"), []);
  const [showHistory, setShowHistory] = useState(false);

  if (open) return <ReadingArticle mat={open} back={() => setOpen(null)} />;

  return (
    <div>
      <h1>{t("reading_title")}</h1>
      <AsyncView state={list} empty={<p className="empty">{t("no_items")}</p>}>{(ms) => (
        <ul className="list">{ms.map((m) => (
          <li key={m.id}><button className="block secondary" onClick={async () => { const d = await api<ReadingDetail>(`/reading/${m.id}`); setOpen(d); }}>
            <span className="row spread"><span>{m.completed ? "✅ " : ""}{m.title}</span><span className="badge level">{m.cefr_level}</span></span>
            <span className="hint">{m.topic ?? ""} · {m.word_count} {t("word_count")}</span>
          </button></li>
        ))}</ul>
      )}</AsyncView>

      <Card>
        <div className="row spread">
          <h3>{t("reading_history")}</h3>
          <button className="ghost" onClick={() => setShowHistory((v) => !v)} aria-expanded={showHistory}>{showHistory ? "▲" : "▼"}</button>
        </div>
        {showHistory && (
          <>
            {history.loading && <p className="hint">{t("loading")}</p>}
            {history.error && <p className="error">{history.error}</p>}
            {!history.loading && !(history.data ?? []).length && <p className="hint">{t("empty")}</p>}
            <ul className="list">
              {(history.data ?? []).map((a) => {
                const mat = (list.data ?? []).find((m) => m.id === a.material_id);
                return (
                  <li key={a.id} className="row spread">
                    <span>{mat?.title ?? `#${a.material_id}`} <span className="hint">{a.created_at.slice(0, 10)}</span></span>
                    <span className="badge level">{Math.round(a.percent)}%</span>
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </Card>
    </div>
  );
}

function ReadingArticle({ mat, back }: { mat: ReadingDetail; back: () => void }) {
  const { t } = useLang();
  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [result, setResult] = useState<{ percent: number; results: { question_id: number; correct: boolean | null; correct_answer: unknown; explanation?: string }[]; suggested_vocab?: string[] } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    try { const r = await api<{ percent: number; results: never[]; suggested_vocab: string[] }>(`/reading/${mat.id}/submit`, { method: "POST", body: { answers, idempotency_key: `reading-${mat.id}-${Object.keys(answers).length}` } }); setResult(r as never); haptic("success"); }
    finally { setBusy(false); }
  }

  return (
    <div>
      <button className="ghost" onClick={back}>← {t("back")}</button>
      <h1>{mat.title}</h1><span className="badge level">{mat.cefr_level}</span>
      <Card><p style={{ whiteSpace: "pre-wrap" }}>{mat.text}</p></Card>
      <Card>
        {mat.questions.map((q, i) => {
          const res = result?.results.find((r) => r.question_id === q.id);
          const opts = q.content.options as string[] | undefined;
          return (
            <div key={q.id} style={{ marginBottom: 12 }}>
              <p><strong>{i + 1}. {q.prompt}</strong></p>
              {opts ? <div>{opts.map((o, j) => <button key={j} disabled={!!result} className={"quiz-opt" + (answers[String(q.id)] === o ? " correct" : "")} onClick={() => setAnswers((a) => ({ ...a, [String(q.id)]: o }))}>{o}</button>)}</div>
                : q.question_type === "true_false" || q.question_type === "true_false_not_given"
                  ? <div className="chips">{(q.question_type === "true_false" ? ["true", "false"] : ["true", "false", "not given"]).map((v) => <button key={v} disabled={!!result} className={"chip" + (answers[String(q.id)] === v ? " active" : "")} onClick={() => setAnswers((a) => ({ ...a, [String(q.id)]: v }))}>{v}</button>)}</div>
                  : <input disabled={!!result} value={(answers[String(q.id)] as string) ?? ""} onChange={(e) => setAnswers((a) => ({ ...a, [String(q.id)]: e.target.value }))} />}
              {res && <p className="hint">{res.correct ? `✓ ${t("correct")}` : `✗ ${t("not_correct")}`}{res.explanation ? ` — ${res.explanation}` : ""}</p>}
            </div>
          );
        })}
        {!result ? <button className="block" disabled={busy} onClick={submit}>{t("submit")}</button> : <><h3>{result.percent}%</h3>{(result.suggested_vocab?.length ?? 0) > 0 && <><h4>{t("recommended_review")}</h4><div className="chips">{result.suggested_vocab!.map((w) => <span className="chip" key={w}>{w}</span>)}</div></>}</>}
      </Card>
    </div>
  );
}
