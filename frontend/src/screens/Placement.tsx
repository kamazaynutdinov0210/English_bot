import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { haptic } from "../telegram/webapp";
import { AudioPlayer } from "../components/ma/AudioPlayer";
import { QuestionBlock } from "../components/ma/questions";
import { Bar, ErrorBox, Level, LevelPath, Skeleton } from "../components/ma/ui";
import { fill, resolveMedia } from "../lib/data";

interface PItem { id: number; external_id: string; skill: string; cefr_level: string; subskill?: string; item_type: string; prompt: string; content: Record<string, unknown>; }

export function Placement({ onDone, onSkip }: { onDone: () => Promise<void>; onSkip: () => Promise<void> }) {
  const { t } = useLang();
  const [items, setItems] = useState<PItem[] | null>(null);
  const [attemptId, setAttemptId] = useState<number | null>(null);
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState<Record<number, unknown>>({});
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const cur = await api<{ items: PItem[] }>("/assessment/current");
        setItems(cur.items);
        const att = await api<{ attempt_id: number }>("/assessment/attempts", { method: "POST", body: {} });
        setAttemptId(att.attempt_id);
      } catch (e) { setError((e as Error).message); }
    })();
  }, []);

  if (error) return <div className="m-stack"><ErrorBox msg={error} /><button className="m-btn" onClick={onSkip}>{t("skip_placement")}</button></div>;
  if (!items || attemptId == null) return <Skeleton rows={3} height={120} />;
  if (result) return <PlacementResult result={result} onDone={onDone} />;

  const item = items[idx];
  const answer = answers[item.id];
  const last = idx === items.length - 1;
  const skill = (s: string) => t(`skill_${s}` as Key) ?? s;

  async function next() {
    // save progressively
    if (answer !== undefined) { try { await api(`/assessment/attempts/${attemptId}/answers`, { method: "POST", body: { answers: [{ item_id: item.id, answer }] } }); } catch { /* keep local */ } }
    if (!last) { setIdx(idx + 1); return; }
    setBusy(true);
    try {
      const res = await api<Record<string, unknown>>(`/assessment/attempts/${attemptId}/finish`, { method: "POST", body: {} });
      haptic("success");
      setResult(res);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  const question = { id: item.id, question_type: item.item_type, prompt: item.prompt, content: item.content };

  return (
    <div className="m-stack m-screen">
      <h1 className="m-title">{t("start_placement")}</h1>
      <p className="m-muted">{t("placement_intro")}</p>
      <Bar value={idx} max={items.length} label={t("start_placement")} />
      <p className="m-row-flex m-between m-small"><span className="m-sub">{skill(item.skill)}</span><span className="m-num">{fill(t("n_of_m"), { n: idx + 1, m: items.length })}</span></p>

      <div key={item.id} className="m-panel m-stack m-card-enter">
        {item.skill === "listening" && typeof item.content.audio_url === "string" && <AudioPlayer src={resolveMedia(item.content.audio_url)} label={t("listen")} />}
        {typeof item.content.text === "string" && <p className="m-prose" lang="en">{item.content.text}</p>}
        {item.item_type === "writing" ? (
          <>
            <p className="m-h3">{item.prompt}</p>
            <textarea className="m-input" lang="en" value={(answer as string) ?? ""} onChange={(e) => setAnswers((a) => ({ ...a, [item.id]: e.target.value }))} placeholder={t("write_placeholder")} aria-label={item.prompt} />
          </>
        ) : (
          <QuestionBlock q={question} value={answer} onChange={(v) => setAnswers((a) => ({ ...a, [item.id]: v }))} />
        )}
      </div>

      <div className="m-row-flex">
        <button className="m-btn" disabled={idx === 0} onClick={() => setIdx(idx - 1)}>{t("back")}</button>
        <button className="m-btn m-btn--primary m-grow" disabled={answer === undefined || (item.item_type === "writing" && !String(answer).trim()) || busy} onClick={next}>{last ? t("finish") : t("next")}</button>
      </div>
      <button className="m-btn m-btn--ghost" onClick={onSkip}>{t("skip_placement")}</button>
    </div>
  );
}

function PlacementResult({ result, onDone }: { result: Record<string, unknown>; onDone: () => Promise<void> }) {
  const { t } = useLang();
  const skills = (result.skills as { skill: string; level: string; confidence: number }[]) ?? [];
  const names = (list: unknown) => ((list as string[]) ?? []).map((s) => t(`skill_${s}` as Key) ?? s).join(", ") || "—";
  return (
    <div className="m-stack m-screen">
      <h1 className="m-title">{t("placement_result_title")}</h1>
      <p className="m-muted">{t("placement_disclaimer")}</p>
      <section className="m-hero">
        <div className="m-row-flex m-between m-wrap">
          <h2>{t("overall_level")}</h2>
          <span className="m-score">{String(result.overall_level)}{result.overall_level_high ? ` / ${result.overall_level_high}` : ""}</span>
        </div>
        <LevelPath current={String(result.overall_level)} />
        <p className="m-muted">{t("confidence")}: {Math.round((result.overall_confidence as number) * 100)}%</p>
      </section>
      <ul className="m-rows">
        {skills.map((s) => (
          <li key={s.skill} className="m-row">
            <span className="m-row-text">{t(`skill_${s.skill}` as Key) ?? s.skill}</span>
            {s.level === "not_assessed" ? <span className="m-muted">{t("not_assessed")}</span> : <Level level={s.level} />}
          </li>
        ))}
      </ul>
      <section className="m-panel m-stack m-stack--tight">
        <p><span className="m-muted">{t("strong_skills")}: </span>{names(result.strong_skills)}</p>
        <p><span className="m-muted">{t("weak_skills")}: </span>{names(result.weak_skills)}</p>
        <ul className="m-bullets">{((result.recommendations as string[]) ?? []).map((r, i) => <li key={i}>{r}</li>)}</ul>
      </section>
      <p className="m-muted">{String(result.note || t("speaking_note"))}</p>
      <button className="m-btn m-btn--primary" onClick={onDone}>{t("continue")}</button>
    </div>
  );
}
