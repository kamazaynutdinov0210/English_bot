import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { Card, Spinner } from "../components/ui";

interface PItem { id: number; external_id: string; skill: string; cefr_level: string; subskill?: string; item_type: string; prompt: string; content: Record<string, unknown>; }

const LISTENING_REPLAY_HINT = true;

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
        const cur = await api<{ items: PItem[]; honesty: { note: string } }>("/assessment/current");
        setItems(cur.items);
        const att = await api<{ attempt_id: number }>("/assessment/attempts", { method: "POST", body: {} });
        setAttemptId(att.attempt_id);
      } catch (e) { setError((e as Error).message); }
    })();
  }, []);

  if (error) return <div className="card error">{error}</div>;
  if (!items || attemptId == null) return <Spinner />;
  if (result) return <PlacementResult result={result} onDone={onDone} />;

  const item = items[idx];
  const answer = answers[item.id];
  const last = idx === items.length - 1;

  function setAns(v: unknown) { setAnswers((a) => ({ ...a, [item.id]: v })); }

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

  return (
    <div>
      <h1>{t("start_placement")}</h1>
      <p className="hint">{t("placement_intro")}</p>
      <p className="hint">{t("placement_disclaimer")}</p>
      <div className="progress" style={{ margin: "8px 0" }}><div style={{ width: `${(idx / items.length) * 100}%` }} /></div>
      <p className="muted">{idx + 1} / {items.length} · {item.skill}</p>

      <Card>
        {item.skill === "listening" && typeof item.content.audio_url === "string" && (
          <audio controls src={resolveMedia(item.content.audio_url)} style={{ width: "100%", marginBottom: 10 }} aria-label="listening audio" />
        )}
        {(item.content.text as string | undefined) && <p>{item.content.text as string}</p>}
        <p><strong>{item.prompt}</strong></p>

        <AnswerInput item={item} value={answer} onChange={setAns} />

        {item.skill === "listening" && LISTENING_REPLAY_HINT && <p className="hint">{t("listen")}</p>}
      </Card>

      <div className="row spread">
        <button className="secondary" disabled={idx === 0} onClick={() => setIdx(idx - 1)}>{t("back")}</button>
        <button disabled={answer === undefined || (typeof answer === "string" && answer.trim() === "") || busy} onClick={next}>{last ? t("finish") : t("next")}</button>
      </div>
      <button className="ghost block" style={{ marginTop: 10 }} onClick={onSkip}>{t("skip_placement")}</button>
    </div>
  );
}

function resolveMedia(url: string): string {
  if (url.startsWith("http")) return url;
  const base = (import.meta.env.VITE_API_BASE as string) || "/api";
  const origin = base.replace(/\/api\/?$/, "");
  return origin + url;
}

function AnswerInput({ item, value, onChange }: { item: PItem; value: unknown; onChange: (v: unknown) => void }) {
  const { t } = useLang();
  const opts = item.content.options as string[] | undefined;
  if (item.item_type === "multiple_choice" && opts) {
    return <div>{opts.map((o, i) => <button key={i} className={"quiz-opt" + (value === o ? " correct" : "")} onClick={() => onChange(o)}>{o}</button>)}</div>;
  }
  if (item.item_type === "true_false") {
    return <div className="row"><button className={"quiz-opt" + (value === "true" ? " correct" : "")} onClick={() => onChange("true")}>{t("true_false")} ✓</button><button className={"quiz-opt" + (value === "false" ? " correct" : "")} onClick={() => onChange("false")}>{t("not_correct")} ✗</button></div>;
  }
  // gap_fill / short_answer / writing
  const multiline = item.item_type === "writing";
  return multiline
    ? <textarea value={(value as string) ?? ""} onChange={(e) => onChange(e.target.value)} placeholder={t("write_placeholder")} />
    : <input value={(value as string) ?? ""} onChange={(e) => onChange(e.target.value)} placeholder={t("your_answer")} />;
}

function PlacementResult({ result, onDone }: { result: Record<string, unknown>; onDone: () => Promise<void> }) {
  const { t } = useLang();
  const skills = (result.skills as { skill: string; level: string; confidence: number }[]) ?? [];
  return (
    <div>
      <h1>{t("placement_result_title")}</h1>
      <p className="hint">{t("placement_disclaimer")}</p>
      <Card>
        <div className="row spread"><span>{t("overall_level")}</span><span className="badge level">{String(result.overall_level)}{result.overall_level_high ? ` / ${result.overall_level_high}` : ""}</span></div>
        <div className="row spread"><span>{t("confidence")}</span><span>{Math.round((result.overall_confidence as number) * 100)}%</span></div>
      </Card>
      <Card>
        <h3>{t("level")}</h3>
        <table className="table"><tbody>{skills.map((s) => <tr key={s.skill}><td>{s.skill}</td><td>{s.level === "not_assessed" ? t("not_assessed") : s.level}</td></tr>)}</tbody></table>
      </Card>
      <Card>
        <h3>{t("strong_skills")}</h3><p>{((result.strong_skills as string[]) ?? []).join(", ") || "—"}</p>
        <h3>{t("weak_skills")}</h3><p>{((result.weak_skills as string[]) ?? []).join(", ") || "—"}</p>
        <ul>{((result.recommendations as string[]) ?? []).map((r, i) => <li key={i}>{r}</li>)}</ul>
      </Card>
      <p className="hint">{t("speaking_note")}</p>
      <p className="hint">{String(result.note ?? "")}</p>
      <button className="block" onClick={onDone}>{t("continue")}</button>
    </div>
  );
}
