import { useEffect, useRef, useState } from "react";
import { api, apiUpload } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { AsyncView, Card, useAsync } from "../components/ui";

interface Task { task_id: string; prompt: string; cefr_level: string; context_type: string; seconds_hint: number; keywords: string[]; }
interface Caps {
  stt_available: boolean; stt_provider: string; eval_provider: string;
  pronunciation_measurable: boolean; audio_max_bytes: number; allowed_mimes: string[];
  audio_retained: boolean; is_official_certification: boolean; note: string;
}
interface Session { session_id: number; question: string | null; status: string; }
interface Eval {
  provider: string; rubric_version: string; overall_score: number; scale_max: number;
  criteria: { scores: Record<string, number | null>; comments: Record<string, string> };
  strengths: string[]; errors: { quote: string; issue: string; suggestion: string; dim: string }[];
  recommendations: string[]; follow_ups: string[]; explanation?: string;
  disclaimer?: string; confidence: number; is_official_certification: boolean;
}
interface AttemptResult {
  attempt_id: number; session_id: number; idempotent_replay: boolean;
  evaluation_status: string; evaluation: Eval | null; feedback: string | null; message: string;
}
interface HistoryItem {
  attempt_id: number; session_id: number; evaluation_status: string;
  transcript_text: string | null; created_at: string | null; evaluation: Eval | null;
}

const DIMS: { key: string; label: string }[] = [
  { key: "task_completion", label: "speaking_dimension_task_completion" },
  { key: "fluency", label: "speaking_dimension_fluency" },
  { key: "coherence", label: "speaking_dimension_coherence" },
  { key: "grammar", label: "speaking_dimension_grammar" },
  { key: "vocabulary", label: "speaking_dimension_vocabulary" },
  { key: "pronunciation", label: "speaking_dimension_pronunciation" },
];

export function Speaking() {
  const { t } = useLang();
  const caps = useAsync<Caps>(() => api("/speaking/capabilities"), []);
  const tasks = useAsync<Task[]>(() => api("/speaking/tasks"), []);
  const [task, setTask] = useState<Task | null>(null);
  const [showHistory, setShowHistory] = useState(false);

  if (task) return <SpeakingRunner task={task} caps={caps.data} back={() => setTask(null)} />;

  return (
    <div>
      <h1>{t("speaking_title")}</h1>
      <p className="hint">{t("speaking_subtitle")}</p>

      {caps.data && !caps.data.stt_available && (
        <Card>
          <p>{t("speaking_not_available")}</p>
          <p className="hint">{t("speaking_not_available_hint")}</p>
        </Card>
      )}
      {caps.data?.stt_available && (
        <p className="hint">
          {caps.data.eval_provider === "llm" ? t("speaking_provider_llm") : t("speaking_provider_offline")}
        </p>
      )}

      <h3>{t("speaking_pick_task")}</h3>
      <AsyncView state={tasks} empty={<p className="empty">{t("speaking_tasks_empty")}</p>}>
        {(ts) => (
          <ul className="list">
            {ts.map((x) => (
              <li key={x.task_id}>
                <button className="block secondary" onClick={() => setTask(x)}>
                  <span className="row spread">
                    <span>{x.prompt}</span>
                    <span className="badge level">{x.cefr_level}</span>
                  </span>
                  <span className="hint">{t("speaking_duration_hint").replace("{n}", String(x.seconds_hint))}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </AsyncView>

      <Card>
        <div className="row spread">
          <h3>{t("speaking_history")}</h3>
          <button className="ghost" onClick={() => setShowHistory((v) => !v)} aria-expanded={showHistory}>{showHistory ? "▲" : "▼"}</button>
        </div>
        {showHistory && <SpeakingHistory />}
      </Card>
    </div>
  );
}

function SpeakingHistory() {
  const { t } = useLang();
  const history = useAsync<HistoryItem[]>(() => api("/speaking/history"), []);
  if (history.loading) return <p className="hint">{t("loading")}</p>;
  if (history.error) return <p className="error">{history.error}</p>;
  const items = history.data ?? [];
  if (!items.length) return <p className="hint">{t("speaking_history_empty")}</p>;
  return (
    <ul className="list">
      {items.map((a) => (
        <li key={a.attempt_id}>
          <div className="row spread">
            <span>{a.created_at ? a.created_at.slice(0, 10) : `#${a.attempt_id}`}</span>
            {a.evaluation
              ? <span className="badge level">{a.evaluation.overall_score}/{a.evaluation.scale_max}</span>
              : <span className="tag">{a.evaluation_status}</span>}
          </div>
          {a.transcript_text && <p className="hint">{a.transcript_text.slice(0, 160)}</p>}
        </li>
      ))}
    </ul>
  );
}

function SpeakingRunner({ task, caps, back }: { task: Task; caps: Caps | null; back: () => void }) {
  const { t } = useLang();
  const [session, setSession] = useState<Session | null>(null);
  const [blob, setBlob] = useState<Blob | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<BlobPart[]>([]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const s = await api<Session>("/speaking/sessions", {
          method: "POST",
          body: { task_id: task.task_id, context_type: task.context_type, source_id: null },
        });
        if (!cancelled) setSession(s);
      } catch (e) { if (!cancelled) setErr((e as Error).message); }
    })();
    return () => { cancelled = true; };
  }, [task]);

  async function startRecording() {
    setErr(null);
    try {
      if (!navigator.mediaDevices?.getUserMedia) { setErr(t("speaking_unsupported")); return; }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      chunks.current = [];
      mr.ondataavailable = (e) => { if (e.data.size) chunks.current.push(e.data); };
      mr.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        setBlob(new Blob(chunks.current, { type: mr.mimeType || "audio/webm" }));
      };
      recorder.current = mr;
      mr.start();
      setRecording(true);
    } catch {
      setErr(t("speaking_microphone_denied"));
    }
  }

  function stopRecording() {
    recorder.current?.stop();
    recorder.current = null;
    setRecording(false);
  }

  function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) setBlob(f);
  }

  const fileName = (blob as (Blob & { name?: string }) | null)?.name || "voice.webm";

  async function submit() {
    if (!session || !blob) return;
    setBusy(true); setErr(null);
    try {
      const form = new FormData();
      form.append("audio", blob, fileName);
      form.append("idempotency_key", `speak-${session.session_id}-${Date.now()}`);
      const r = await apiUpload<AttemptResult>(`/speaking/sessions/${session.session_id}/attempts`, form);
      setResult(r);
      haptic(r.evaluation_status === "succeeded" ? "success" : "warning");
    } catch (e) {
      setErr((e as Error).message);
      haptic("error");
    } finally { setBusy(false); }
  }

  return (
    <div>
      <button className="ghost" onClick={back}>← {t("back")}</button>
      <h1>{t("speaking_title")}</h1>
      <Card>
        <p>{task.prompt}</p>
        <p className="hint">
          <span className="badge level">{task.cefr_level}</span>{" "}
          {t("speaking_duration_hint").replace("{n}", String(task.seconds_hint))}
        </p>
        {caps && !caps.stt_available && <p className="hint">{t("speaking_not_available")}</p>}
      </Card>

      {!result && (
        <>
          <div className="row wrap">
            {recording ? (
              <button className="block" onClick={stopRecording}>⏹ {t("speaking_stop")}</button>
            ) : (
              <button className="block" onClick={startRecording}>🎙 {t("speaking_record")}</button>
            )}
            <label className="button secondary">
              {t("speaking_upload_file")}
              <input type="file" accept="audio/*" onChange={onFile} style={{ display: "none" }} />
            </label>
          </div>
          {recording && <p className="hint">🔴 {t("speaking_recording")}</p>}
          {blob && <p className="hint">{blob.size} bytes</p>}
          <button className="block" disabled={busy || !blob || !session} onClick={submit}>
            {busy ? t("speaking_submitting") : t("speaking_submit")}
          </button>
        </>
      )}

      {err && <div className="card error"><p>{t("error_generic")}</p><p className="hint">{err}</p></div>}

      {result && <ResultView r={result} onRetry={() => { setResult(null); setBlob(null); }} />}
    </div>
  );
}

function ResultView({ r, onRetry }: { r: AttemptResult; onRetry: () => void }) {
  const { t } = useLang();
  const ev = r.evaluation;

  // HONESTY: no evaluation -> no score is shown at all.
  if (!ev) {
    return (
      <Card>
        <h3>{t("speaking_result_title")}</h3>
        <p>{t("speaking_evaluation_failed")}</p>
        {r.feedback && <p className="hint">{r.feedback}</p>}
        <button className="secondary block" onClick={onRetry}>{t("speaking_retry")}</button>
      </Card>
    );
  }

  return (
    <Card>
      <h3>{t("speaking_result_title")}</h3>
      <p className="hint">{t("official_note")}</p>
      {ev.provider === "offline-heuristic" && <p className="hint">{t("speaking_provider_offline")}</p>}
      {ev.provider === "llm" && <p className="hint">{t("speaking_provider_llm")}</p>}

      <div className="row spread">
        <strong>{t("speaking_overall")}</strong>
        <span className="badge level">{ev.overall_score} / {ev.scale_max}</span>
      </div>

      <div style={{ marginTop: 8 }}>
        {DIMS.map((d) => {
          const v = ev.criteria?.scores?.[d.key];
          const unmeasured = v === null || v === undefined;
          return (
            <div className="crit-row" key={d.key}>
              <span>{t(d.label as never)}</span>
              <strong>{unmeasured ? t("speaking_pronunciation_not_measured") : `${v}/${ev.scale_max}`}</strong>
            </div>
          );
        })}
      </div>

      {ev.strengths?.length > 0 && <><h3>{t("speaking_strengths")}</h3><ul>{ev.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul></>}
      {ev.errors?.length > 0 && <><h3>{t("speaking_errors")}</h3>{ev.errors.map((e, i) => (
        <div className="err-item" key={i}>
          <div className="err-quote">“{e.quote}”</div>
          <div>{e.issue}</div>
          <div className="success">→ {e.suggestion}</div>
        </div>
      ))}</>}
      {ev.recommendations?.length > 0 && <><h3>{t("speaking_recommendations")}</h3><ul>{ev.recommendations.map((s, i) => <li key={i}>{s}</li>)}</ul></>}
      {ev.follow_ups?.length > 0 && <><h3>{t("speaking_follow_ups")}</h3><ul>{ev.follow_ups.map((s, i) => <li key={i}>{s}</li>)}</ul></>}
      {ev.disclaimer && <p className="hint">{ev.disclaimer}</p>}

      <button className="secondary block" onClick={onRetry}>{t("speaking_retry")}</button>
    </Card>
  );
}
