import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic, webApp } from "../telegram/webapp";
import { AsyncView, Card, useAsync } from "../components/ui";

interface Task { id: number; title: string; instruction: string; task_type: string; cefr_level: string; recommended_word_count_min?: number; recommended_word_count_max?: number; time_guidance_minutes?: number; }
interface Evaluation { provider: string; overall_score: number; scale_max: number; criteria: { scores: Record<string, number>; comments: Record<string, string> }; strengths: string[]; errors: { quote: string; issue: string; suggestion: string; criterion: string }[]; corrected_text?: string | null; explanation?: string; recommendations: string[]; stronger_example?: string | null; is_official_certification: boolean; disclaimer?: string; }
interface Submission { submission_id: number; evaluation_status: string; evaluation: Evaluation | null; original_text: string; attempt_number: number; word_count: number; created_at?: string; task_id?: number; }

const CRIT: { key: string; label: string }[] = [
  { key: "task_achievement", label: "task_achievement" },
  { key: "coherence_cohesion", label: "coherence_cohesion" },
  { key: "grammar_range_accuracy", label: "grammar_range_accuracy" },
  { key: "lexical_resource", label: "lexical_resource" },
  { key: "mechanics", label: "mechanics" },
];

export function Writing() {
  const { t } = useLang();
  const tasks = useAsync<Task[]>(() => api("/writing/tasks"), []);
  const history = useAsync<Submission[]>(() => api("/writing/history"), []);
  const [selected, setSelected] = useState<Task | null>(null);
  const [showHistory, setShowHistory] = useState(false);

  if (selected) return <WritingEditor task={selected} back={() => setSelected(null)} />;

  return (
    <div>
      <h1>{t("writing_title")}</h1>
      <AsyncView state={tasks} empty={<p className="empty">{t("no_items")}</p>}>{(ts) => (
        <ul className="list">{ts.map((task) => (
          <li key={task.id}><button className="block secondary" onClick={() => setSelected(task)}>
            <span className="row spread"><span>{task.title}</span><span className="badge level">{task.cefr_level}</span></span>
            <span className="hint">{task.task_type}</span>
          </button></li>
        ))}</ul>
      )}</AsyncView>

      <Card>
        <div className="row spread">
          <h3>{t("writing_history")}</h3>
          <button className="ghost" onClick={() => setShowHistory((v) => !v)} aria-expanded={showHistory}>{showHistory ? "▲" : "▼"}</button>
        </div>
        {showHistory && (
          <>
            {history.loading && <p className="hint">{t("loading")}</p>}
            {history.error && <p className="error">{history.error}</p>}
            {!history.loading && !(history.data ?? []).length && <p className="hint">{t("empty")}</p>}
            <ul className="list">
              {(history.data ?? []).map((s) => <HistoryItem key={s.submission_id} sub={s} />)}
            </ul>
          </>
        )}
      </Card>
    </div>
  );
}

function HistoryItem({ sub }: { sub: Submission }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const [appealed, setAppealed] = useState(false);
  const [busy, setBusy] = useState(false);

  async function appeal() {
    const comment = prompt(t("appeal_prompt"));
    if (comment === null) return;
    setBusy(true);
    try {
      await api(`/writing/submissions/${sub.submission_id}/appeal`, { method: "POST", body: { comment } });
      setAppealed(true);
    } catch { /* keep silent; user can retry */ } finally { setBusy(false); }
  }

  const ev = sub.evaluation;
  return (
    <li>
      <div className="row spread">
        <button className="ghost" style={{ flex: 1, textAlign: "left" }} onClick={() => setOpen((v) => !v)}>
          {sub.created_at ? sub.created_at.slice(0, 10) : `#${sub.submission_id}`} · {sub.word_count} {t("word_count")}
        </button>
        {ev && <span className="badge level">{ev.overall_score}/{ev.scale_max}</span>}
        {!ev && <span className="tag">{sub.evaluation_status}</span>}
      </div>
      {open && (
        <div>
          <Card><p style={{ whiteSpace: "pre-wrap" }}>{sub.original_text}</p></Card>
          {ev && <Feedback sub={sub} />}
          <button className="secondary block" disabled={busy || appealed} onClick={appeal}>
            {appealed ? t("appeal_sent") : t("appeal_send")}
          </button>
        </div>
      )}
    </li>
  );
}

function WritingEditor({ task, back }: { task: Task; back: () => void }) {
  const { t } = useLang();
  const draftKey = `writing_draft_${task.id}`;
  const [text, setText] = useState(() => { try { return localStorage.getItem(draftKey) ?? ""; } catch { return ""; } });
  const [sub, setSub] = useState<Submission | null>(null);
  const [busy, setBusy] = useState(false);
  const [evalFailed, setEvalFailed] = useState(false);
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  useEffect(() => { try { localStorage.setItem(draftKey, text); } catch { /* ignore */ } }, [text, draftKey]);
  // ask Telegram to confirm closing with unsaved draft
  useEffect(() => { const wa = webApp(); if (text.trim() && !sub) wa?.enableClosingConfirmation?.(); else wa?.disableClosingConfirmation?.(); }, [text, sub]);

  async function submit() {
    setBusy(true); setEvalFailed(false);
    const key = `writing-${task.id}-${Date.now()}`;
    try {
      const r = await api<Submission>("/writing/submissions", { method: "POST", body: { task_id: task.id, text, idempotency_key: key } });
      setSub(r); haptic(r.evaluation_status === "succeeded" ? "success" : "warning");
      if (r.evaluation_status === "failed") setEvalFailed(true);
    } catch (e) {
      // work not lost; keep draft; clearly tell user
      setEvalFailed(true); haptic("error");
    } finally { setBusy(false); }
  }

  return (
    <div>
      <button className="ghost" onClick={back}>← {t("back")}</button>
      <h1>{task.title}</h1>
      <Card><p>{task.instruction}</p><p className="hint"><span className="badge level">{task.cefr_level}</span> {task.task_type}{task.time_guidance_minutes ? ` · ${task.time_guidance_minutes}m` : ""}</p>
        {(task.recommended_word_count_min || task.recommended_word_count_max) && <p className="hint">{t("recommended_length")}: {task.recommended_word_count_min ?? 0}–{task.recommended_word_count_max ?? "—"} {t("word_count")}</p>}
      </Card>
      <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder={t("write_placeholder")} style={{ minHeight: 180 }} disabled={busy} aria-label={t("write_placeholder")} />
      <p className="hint">{words} {t("word_count")} · {t("work_saved")}</p>
      <button className="block" disabled={busy || text.trim().length < 1} onClick={submit}>{t("submit")}</button>

      {evalFailed && <div className="card"><p>{t("eval_failed")}</p></div>}
      {sub && <Feedback sub={sub} />}
      {sub && <button className="secondary block" style={{ marginTop: 8 }} onClick={() => { setSub(null); }}>{t("rewrite_compare")}</button>}
    </div>
  );
}

function Feedback({ sub }: { sub: Submission }) {
  const { t } = useLang();
  const ev = sub.evaluation;
  return (
    <Card>
      <h2>{t("feedback_title")}</h2>
      <p className="hint">{t("official_note")}</p>
      {!ev ? <p>{t("eval_failed")}</p> : (
        <>
          {ev.provider === "offline-basic" && <p className="hint">{t("offline_note")}</p>}
          <div className="row spread"><strong>{t("mechanics")} {t("scale_0_4")}</strong><span className="badge level">{ev.overall_score} / {ev.scale_max}</span></div>
          <div style={{ marginTop: 8 }}>
            {CRIT.map((c) => <div className="crit-row" key={c.key}><span>{t(c.label as never)}</span><strong>{ev.criteria.scores?.[c.key] ?? 0}/{ev.scale_max}</strong></div>)}
          </div>
          {ev.strengths.length > 0 && <><h3>{t("strengths")}</h3><ul>{ev.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul></>}
          {ev.errors.length > 0 && <><h3>{t("errors")}</h3>{ev.errors.map((e, i) => <div className="err-item" key={i}><div className="err-quote">“{e.quote}”</div><div>{e.issue}</div><div className="success">→ {e.suggestion}</div></div>)}</>}
          {ev.corrected_text && <><h3>{t("corrected_text")}</h3><Card><p style={{ whiteSpace: "pre-wrap" }}>{ev.corrected_text}</p></Card></>}
          {ev.recommendations.length > 0 && <><h3>{t("recommendations")}</h3><ul>{ev.recommendations.map((r, i) => <li key={i}>{r}</li>)}</ul></>}
          {ev.stronger_example && <><h3>{t("stronger_example")}</h3><Card><p>{ev.stronger_example}</p></Card></>}
        </>
      )}
    </Card>
  );
}
