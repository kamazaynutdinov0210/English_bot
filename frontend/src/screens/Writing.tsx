/* Writing Studio. */
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { haptic, webApp } from "../telegram/webapp";
import { useAsync } from "../components/ui";
import { RobotSays } from "../components/ma/art";
import { Icon } from "../components/ma/icons";
import { WritingFeedback } from "../components/ma/feedback";
import { useRewards } from "../components/ma/rewards";
import { Bar, EmptyState, Level, LevelFilter, Load, PageHead, Row, Segmented, Sheet } from "../components/ma/ui";
import { fill, formatDate, newKey, type Submission, type WritingEvaluation, type WritingTask } from "../lib/data";
import type { Nav } from "../App";

export function Writing({ id, nav }: { id?: number; nav: Nav }) {
  return id === undefined ? <WritingHome nav={nav} /> : <Editor key={id} id={id} nav={nav} />;
}

function typeName(t: (k: Key) => string, type: string) {
  const key = `wtype_${type}` as Key;
  const label = t(key);
  return label === undefined ? type.replace(/_/g, " ") : label;
}

function range(task: WritingTask) {
  const { recommended_word_count_min: min, recommended_word_count_max: max } = task;
  if (!min && !max) return null;
  return `${min ?? 0}–${max ?? "∞"}`;
}

function WritingHome({ nav }: { nav: Nav }) {
  const { t } = useLang();
  const tasks = useAsync<WritingTask[]>(() => api("/writing/tasks"), []);
  const history = useAsync<Submission[]>(() => api("/writing/history"), []);
  const [tab, setTab] = useState<"tasks" | "history">("tasks");
  const [level, setLevel] = useState<string | null>(null);

  return (
    <div className="m-stack">
      <PageHead title={t("writing_title")} onBack={nav.back} />
      <Segmented label={t("writing_title")} value={tab} onChange={setTab} options={[{ value: "tasks", label: t("tasks") }, { value: "history", label: t("writing_history") }]} />
      {tab === "tasks" ? (
        <Load state={tasks}>{(all) => {
          const levels = [...new Set(all.map((x) => x.cefr_level))];
          const shown = all.filter((x) => !level || x.cefr_level === level);
          const tried = new Set(history.data?.map((s) => s.task_id));
          return (
            <>
              <LevelFilter levels={levels} value={level} onChange={setLevel} />
              {shown.length === 0 ? <EmptyState icon="writing">{t("no_items")}</EmptyState> : (
                <ul className="m-rows">
                  {shown.map((task) => (
                    <Row key={task.id} icon="writing" color="var(--c-writing)" title={task.title} done={tried.has(task.id)}
                      meta={<><span>{task.cefr_level}</span><span>{typeName(t, task.task_type)}</span>{range(task) && <span>{range(task)} {t("word_count")}</span>}</>}
                      onClick={() => nav.go({ name: "writing", id: task.id })} />
                  ))}
                </ul>
              )}
            </>
          );
        }}</Load>
      ) : (
        <Load state={history}>{(subs) => subs.length === 0 ? <EmptyState icon="clock">{t("empty")}</EmptyState> : (
          <History subs={subs} tasks={tasks.data ?? []} />
        )}</Load>
      )}
    </div>
  );
}

function History({ subs, tasks }: { subs: Submission[]; tasks: WritingTask[] }) {
  const { t, lang } = useLang();
  const [open, setOpen] = useState<Submission | null>(null);
  const title = (s: Submission) => tasks.find((x) => x.id === s.task_id)?.title ?? `#${s.submission_id}`;
  return (
    <>
      <ul className="m-rows">
        {subs.map((s) => (
          <Row key={s.submission_id} title={title(s)}
            meta={<><span>{formatDate(s.created_at, lang)}</span><span>{s.word_count} {t("word_count")}</span><span>{fill(t("attempt_n"), { n: s.attempt_number })}</span></>}
            right={s.evaluation ? <strong className="m-num">{s.evaluation.overall_score}/{s.evaluation.scale_max}</strong> : <span className="m-muted">{t("no_feedback")}</span>}
            onClick={() => setOpen(s)} />
        ))}
      </ul>
      {open && <Detail sub={open} title={title(open)} onClose={() => setOpen(null)} />}
    </>
  );
}

function Detail({ sub, title, onClose }: { sub: Submission; title: string; onClose: () => void }) {
  const { t } = useLang();
  const { toast } = useRewards();
  const [comment, setComment] = useState("");
  const [asking, setAsking] = useState(false);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function appeal() {
    setBusy(true);
    try {
      await api(`/writing/submissions/${sub.submission_id}/appeal`, { method: "POST", body: { comment } });
      setSent(true); setAsking(false); haptic("success");
    } catch (e) { toast((e as Error).message, "error"); }
    finally { setBusy(false); }
  }

  return (
    <Sheet title={title} onClose={onClose}>
      <div className="m-stack">
        <p className="m-prose m-panel m-panel--flat" lang="en">{sub.original_text}</p>
        <WritingFeedback sub={sub} />
        {sub.evaluation && (sent ? <p className="m-ok">{t("appeal_sent")}</p> : asking ? (
          <div className="m-field">
            <label htmlFor="appeal">{t("appeal_prompt")}</label>
            <textarea id="appeal" className="m-input" maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} />
            <button className="m-btn m-btn--primary" disabled={busy} onClick={appeal}>{t("send")}</button>
          </div>
        ) : <button className="m-btn" onClick={() => setAsking(true)}>{t("appeal_send")}</button>)}
      </div>
    </Sheet>
  );
}

function Editor({ id, nav }: { id: number; nav: Nav }) {
  const { t } = useLang();
  const { checkRewards } = useRewards();
  const task = useAsync<WritingTask>(() => api(`/writing/tasks/${id}`), [id]);
  const draftKey = `writing_draft_${id}`;
  const [text, setText] = useState(() => { try { return localStorage.getItem(draftKey) ?? ""; } catch { return ""; } });
  const [sub, setSub] = useState<Submission | null>(null);
  const [previous, setPrevious] = useState<{ id: number; evaluation: WritingEvaluation | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  // same rule as the server's counter (Latin words)
  const words = text.match(/[A-Za-z']+/g)?.length ?? 0;

  useEffect(() => { try { localStorage.setItem(draftKey, text); } catch { /* ignore */ } }, [text, draftKey]);
  // ask Telegram to confirm closing while there is an unsent draft
  useEffect(() => {
    const wa = webApp();
    if (text.trim() && !sub) wa?.enableClosingConfirmation?.(); else wa?.disableClosingConfirmation?.();
    return () => wa?.disableClosingConfirmation?.();
  }, [text, sub]);

  async function submit() {
    setBusy(true); setFailed(false);
    try {
      const r = await api<Submission>("/writing/submissions", {
        method: "POST", body: { task_id: id, text, idempotency_key: newKey(`writing-${id}`), parent_submission_id: previous?.id ?? null },
      });
      setSub(r); haptic(r.evaluation_status === "succeeded" ? "success" : "warning");
      void checkRewards();
    } catch {
      // work is not lost: the draft stays on this device
      setFailed(true); haptic("error");
    } finally { setBusy(false); }
  }

  return (
    <div className="m-stack">
      <Load state={task} rows={2} height={160}>{(tk) => {
        const min = tk.recommended_word_count_min ?? 0;
        const max = tk.recommended_word_count_max ?? 0;
        const inRange = words >= min && (!max || words <= max);
        const goal = range(tk);
        const robot: Key = busy ? "robot_checking" : words === 0 ? "robot_start" : max && words > max ? "robot_long" : goal && inRange ? "robot_ready" : "robot_going";
        return (
          <div className="m-write">
            <PageHead title={t("writing_practice")} onBack={nav.back} right={<Level level={tk.cefr_level} />} />
            <section className="m-write-task">
              <p className="m-meta">
                <span>{tk.title}</span><span>{typeName(t, tk.task_type)}</span>
                {tk.time_guidance_minutes ? <span className="m-row-flex" style={{ gap: 4 }}><Icon name="clock" size={14} />{fill(t("minutes_n"), { n: tk.time_guidance_minutes })}</span> : null}
              </p>
              <h2 className="m-break">{tk.instruction}</h2>
            </section>

            {!sub && <RobotSays>{t(robot)}</RobotSays>}
            {!sub && (
              <div className="m-write-form">
                <textarea className="m-input m-editor" lang="en" value={text} onChange={(e) => setText(e.target.value)} placeholder={t("write_placeholder")} disabled={busy} aria-label={t("write_placeholder")} />
                <div className="m-meter">
                  <div className="m-grow">
                    {(min || max) ? <Bar thin value={words} max={min || max} color={inRange && words > 0 ? "var(--success)" : "var(--c-writing)"} label={t("word_count")} /> : null}
                  </div>
                </div>
                <p className="m-row-flex m-between m-wrap m-small">
                  <span className={words > 0 && inRange && goal ? "m-ok" : max && words > max ? "m-warn" : "m-sub"} aria-live="polite">{fill(t("word_count_n"), { n: words })}{goal && ` / ${goal}`}</span>
                  <span className="m-muted">{t("draft_saved")}</span>
                </p>
                <button className="m-btn m-btn--block m-btn--spark" disabled={busy || !text.trim()} onClick={submit}>
                  <Icon name="spark" />{busy ? t("checking") : t("get_feedback")}
                </button>
              </div>
            )}
            {failed && <div className="m-note m-note--bad" role="alert">{t("submit_failed")}</div>}
            {sub && (
              <div className="m-stack">
                <p className="m-note m-note--ok">{t("work_saved")}</p>
                <WritingFeedback sub={sub} previous={previous?.evaluation} />
                <button className="m-btn" onClick={() => { setPrevious({ id: sub.submission_id, evaluation: sub.evaluation }); setSub(null); }}>{t("rewrite_compare")}</button>
              </div>
            )}
          </div>
        );
      }}</Load>
      {!task.data && <PageHead title={t("writing_title")} onBack={nav.back} />}
    </div>
  );
}
