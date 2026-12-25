/* Speaking Studio. A missing evaluation shows no score, and pronunciation is never scored. */
import { useEffect, useMemo, useState } from "react";
import { api, apiUpload } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { haptic } from "../telegram/webapp";
import { useAsync } from "../components/ui";
import { AudioPlayer } from "../components/ma/AudioPlayer";
import { Bullets, Criterion, Fixes } from "../components/ma/feedback";
import { Icon } from "../components/ma/icons";
import { Recorder } from "../components/ma/Recorder";
import { useRewards } from "../components/ma/rewards";
import { EmptyState, Level, LevelFilter, Load, PageHead, Row, Section, Segmented } from "../components/ma/ui";
import { fill, formatDate, newKey, type SpeakingEval, type SpeakingHistoryItem, type SpeakingTask } from "../lib/data";
import type { Nav } from "../App";

interface Caps { stt_available: boolean; eval_provider: string; audio_max_bytes: number; audio_retained: boolean; }
interface AttemptResult { evaluation_status: string; evaluation: SpeakingEval | null; feedback: string | null; }

const DIMS = ["task_completion", "fluency", "coherence", "grammar", "vocabulary", "pronunciation"] as const;

export function Speaking({ id, nav }: { id?: string; nav: Nav }) {
  const caps = useAsync<Caps>(() => api("/speaking/capabilities"), []);
  return id === undefined ? <SpeakingHome caps={caps.data} nav={nav} /> : <Runner key={id} id={id} caps={caps.data} nav={nav} />;
}

function CapsNote({ caps }: { caps: Caps | null }) {
  const { t } = useLang();
  if (!caps) return null;
  if (!caps.stt_available) {
    return <div className="m-note m-note--warn"><p><strong>{t("speaking_not_available")}</strong></p><p>{t("speaking_not_available_hint")}</p></div>;
  }
  return <p className="m-note">{caps.eval_provider === "llm" ? t("speaking_provider_llm") : t("speaking_provider_offline")}</p>;
}

function SpeakingHome({ caps, nav }: { caps: Caps | null; nav: Nav }) {
  const { t } = useLang();
  const tasks = useAsync<SpeakingTask[]>(() => api("/speaking/tasks"), []);
  const [tab, setTab] = useState<"topics" | "history">("topics");
  const [level, setLevel] = useState<string | null>(null);

  return (
    <div className="m-stack">
      <PageHead title={t("speaking_title")} onBack={nav.back} />
      <p className="m-sub">{t("speaking_subtitle")}</p>
      <CapsNote caps={caps} />
      <Segmented label={t("speaking_title")} value={tab} onChange={setTab} options={[{ value: "topics", label: t("topics") }, { value: "history", label: t("speaking_history") }]} />
      {tab === "topics" ? (
        <Load state={tasks}>{(all) => {
          const levels = [...new Set(all.map((x) => x.cefr_level))].sort();
          const shown = all.filter((x) => !level || x.cefr_level === level);
          return (
            <>
              <LevelFilter levels={levels} value={level} onChange={setLevel} />
              {shown.length === 0 ? <EmptyState icon="mic">{t("speaking_tasks_empty")}</EmptyState> : (
                <ul className="m-rows">
                  {shown.map((x) => (
                    <Row key={x.task_id} icon="mic" color="var(--c-speaking)" title={<span lang="en">{x.prompt}</span>}
                      meta={<><span>{x.cefr_level}</span><span>{fill(t("speaking_duration_hint"), { n: x.seconds_hint })}</span></>}
                      onClick={() => nav.go({ name: "speaking", id: x.task_id })} />
                  ))}
                </ul>
              )}
            </>
          );
        }}</Load>
      ) : <History />}
    </div>
  );
}

function History() {
  const { t, lang } = useLang();
  const history = useAsync<SpeakingHistoryItem[]>(() => api("/speaking/history"), []);
  const [open, setOpen] = useState<number | null>(null);
  return (
    <Load state={history}>{(items) => items.length === 0 ? <EmptyState icon="clock">{t("speaking_history_empty")}</EmptyState> : (
      <ul className="m-rows">
        {items.map((a) => (
          <li key={a.attempt_id}>
            <button type="button" className="m-row" aria-expanded={open === a.attempt_id} onClick={() => setOpen(open === a.attempt_id ? null : a.attempt_id)}>
              <span className="m-row-text">
                <span className="m-row-title">{formatDate(a.created_at, lang)}</span>
                <span className="m-meta">{a.transcript_text ? <span lang="en">{a.transcript_text.slice(0, 90)}</span> : <span>{t("speaking_no_transcript")}</span>}</span>
              </span>
              {a.evaluation ? <strong className="m-num">{a.evaluation.overall_score}/{a.evaluation.scale_max}</strong> : <span className="m-muted">{t("no_feedback")}</span>}
            </button>
            {open === a.attempt_id && (
              <div className="m-stack" style={{ padding: "0 14px 14px" }}>
                {a.transcript_text && <p className="m-prose" lang="en">{a.transcript_text}</p>}
                {a.evaluation && <Evaluation ev={a.evaluation} />}
              </div>
            )}
          </li>
        ))}
      </ul>
    )}</Load>
  );
}

function Runner({ id, caps, nav }: { id: string; caps: Caps | null; nav: Nav }) {
  const { t } = useLang();
  const { checkRewards } = useRewards();
  const tasks = useAsync<SpeakingTask[]>(() => api("/speaking/tasks"), []);
  const task = tasks.data?.find((x) => x.task_id === id);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [take, setTake] = useState<{ blob: Blob; key: string; url: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => () => { if (take) URL.revokeObjectURL(take.url); }, [take]);

  const fileName = useMemo(() => (take?.blob as (Blob & { name?: string }) | undefined)?.name || `voice.${({ "audio/mp4": "m4a", "audio/ogg": "ogg" } as Record<string, string>)[take?.blob.type.split(";")[0] ?? ""] ?? "webm"}`, [take]);

  function choose(blob: Blob) {
    setErr(null); setResult(null);
    if (caps && blob.size > caps.audio_max_bytes) { setErr(t("file_too_large")); return; }
    setTake({ blob, key: newKey("speak"), url: URL.createObjectURL(blob) });
  }

  async function submit() {
    if (!task || !take) return;
    setBusy(true); setErr(null);
    try {
      let sid = sessionId;
      if (sid === null) {
        const s = await api<{ session_id: number }>("/speaking/sessions", { method: "POST", body: { task_id: task.task_id, context_type: task.context_type, source_id: null } });
        sid = s.session_id;
        setSessionId(sid);
      }
      const form = new FormData();
      form.append("audio", take.blob, fileName);
      form.append("idempotency_key", take.key);
      const r = await apiUpload<AttemptResult>(`/speaking/sessions/${sid}/attempts`, form);
      setResult(r);
      haptic(r.evaluation_status === "succeeded" ? "success" : "warning");
      void checkRewards();
    } catch (e) {
      setErr((e as Error).message);
      haptic("error");
    } finally { setBusy(false); }
  }

  const again = () => { setResult(null); setTake(null); setErr(null); };

  return (
    <div className="m-stack">
      <PageHead title={t("speaking_title")} onBack={nav.back} />
      <Load state={tasks} rows={2} height={140}>{() => !task ? <EmptyState icon="mic">{t("speaking_tasks_empty")}</EmptyState> : (
        <>
          <section className="m-panel m-stack m-stack--tight">
            <div className="m-row-flex m-wrap"><Level level={task.cefr_level} /><span className="m-muted">{fill(t("speaking_duration_hint"), { n: task.seconds_hint })}</span></div>
            <p className="m-h2 m-break" lang="en">{task.prompt}</p>
          </section>
          <CapsNote caps={caps} />

          {!result && !take && (
            <>
              <Recorder hintSeconds={task.seconds_hint} onRecorded={choose} onError={setErr} />
              <label className="m-btn m-btn--ghost" style={{ cursor: "pointer" }}>
                <Icon name="upload" size={18} />{t("speaking_upload_file")}
                <input type="file" accept="audio/*" onChange={(e) => { const f = e.target.files?.[0]; if (f) choose(f); e.target.value = ""; }} className="sr-only" />
              </label>
            </>
          )}
          {!result && take && (
            <>
              <AudioPlayer src={take.url} label={t("your_recording")} />
              <button className="m-btn m-btn--primary m-btn--block" disabled={busy} onClick={submit}>
                <Icon name="send" size={18} />{busy ? t("speaking_submitting") : t("speaking_submit")}
              </button>
              <button className="m-btn m-btn--block" disabled={busy} onClick={again}>{t("record_again")}</button>
            </>
          )}
          {caps && !result && (
            <p className="m-muted m-row-flex"><Icon name="shield" size={16} />{caps.audio_retained ? t("audio_kept") : t("audio_not_kept")}</p>
          )}
          {err && <div className="m-note m-note--bad" role="alert">{err}</div>}

          {result && (
            <>
              {take && <AudioPlayer src={take.url} label={t("your_recording")} />}
              {result.evaluation ? (
                <Section title={t("speaking_result_title")}><Evaluation ev={result.evaluation} /></Section>
              ) : (
                <div className="m-note m-note--warn" role="status">
                  <p>{t("speaking_evaluation_failed")}</p>
                </div>
              )}
              <button className="m-btn" onClick={again}>{t("speaking_retry")}</button>
            </>
          )}
        </>
      )}</Load>
    </div>
  );
}

function Evaluation({ ev }: { ev: SpeakingEval }) {
  const { t } = useLang();
  return (
    <div className="m-stack">
      <p className="m-note">{ev.provider === "llm" ? t("speaking_provider_llm") : t("speaking_provider_offline")}. {t("official_note")}</p>
      <section className="m-panel m-stack m-stack--tight">
        <p className="m-row-flex" style={{ gap: 6, alignItems: "baseline" }}><span className="m-score m-num">{ev.overall_score}</span><span className="m-sub">/ {ev.scale_max} ({t("teaching_scale")})</span></p>
        <div>
          {DIMS.map((d) => (
            <Criterion key={d} label={t(`speaking_dimension_${d}` as Key)} value={ev.criteria?.scores?.[d]} max={ev.scale_max}
              unmeasured={t("not_measured")} note={d === "pronunciation" && ev.criteria?.scores?.[d] == null ? t("speaking_pronunciation_not_measured") : undefined} />
          ))}
        </div>
      </section>
      {ev.strengths?.length > 0 && <section className="m-panel m-stack m-stack--tight"><h3 className="m-h3">{t("speaking_strengths")}</h3><Bullets items={ev.strengths} color="var(--success)" /></section>}
      {ev.errors?.length > 0 && <section className="m-panel m-stack m-stack--tight"><h3 className="m-h3">{t("speaking_errors")}</h3><Fixes items={ev.errors} /></section>}
      {ev.recommendations?.length > 0 && <section className="m-panel m-stack m-stack--tight"><h3 className="m-h3">{t("speaking_recommendations")}</h3><Bullets items={ev.recommendations} color="var(--warning)" /></section>}
      {ev.follow_ups?.length > 0 && <section className="m-panel m-stack m-stack--tight"><h3 className="m-h3">{t("speaking_follow_ups")}</h3><Bullets items={ev.follow_ups} color="var(--c-speaking)" /></section>}
      {ev.disclaimer && <p className="m-muted">{ev.disclaimer}</p>}
    </div>
  );
}
