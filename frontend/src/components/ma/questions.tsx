/* One renderer for lesson, reading and placement questions. Answers/scoring stay server-side. */
import { useLang } from "../../i18n/context";
import { Icon } from "./icons";

export interface Question { id: number; question_type: string; prompt: string; content: Record<string, unknown>; }
export interface Result { correct: boolean | null; correct_answer: unknown; explanation?: string | null; }

const norm = (v: unknown) => String(v ?? "").trim().toLowerCase().replace(/\s+/g, " ");

export function QuestionBlock({ q, number, value, onChange, result, disabled }: {
  q: Question; number?: number; value: unknown; onChange: (v: unknown) => void; result?: Result; disabled?: boolean;
}) {
  const { t } = useLang();
  const locked = disabled || !!result;
  const labelId = `q-${q.id}`;
  return (
    <div className="m-question" role="group" aria-labelledby={labelId}>
      <p className="m-h3 m-break" id={labelId}>{number ? `${number}. ` : ""}{q.prompt}</p>
      <Answer q={q} value={value} onChange={onChange} result={result} locked={locked} labelId={labelId} />
      {result && (
        <div className={"m-note " + (result.correct ? "m-note--ok" : "m-note--bad")} role="status">
          <p className={result.correct ? "m-ok" : "m-bad"}><strong>{result.correct ? t("correct") : t("not_correct")}</strong></p>
          {result.explanation && <p>{result.explanation}</p>}
          {!result.correct && typeof result.correct_answer === "string" && !q.content.options && <p>{t("answer_is")} <strong>{result.correct_answer}</strong></p>}
        </div>
      )}
    </div>
  );
}

function Answer({ q, value, onChange, result, locked, labelId }: { q: Question; value: unknown; onChange: (v: unknown) => void; result?: Result; locked: boolean; labelId: string }) {
  const { t } = useLang();
  const options = q.content.options as string[] | undefined;
  const truthy = q.question_type === "true_false" || q.question_type === "true_false_not_given";

  if (options || truthy) {
    const list: { value: string; label: string }[] = options
      ? options.map((o) => ({ value: o, label: o.trim() === "" ? t("no_word") : o }))
      : [{ value: "true", label: t("true") }, { value: "false", label: t("false") },
        ...(q.question_type === "true_false_not_given" ? [{ value: "not given", label: t("not_given") }] : [])];
    const expected = result ? (Array.isArray(result.correct_answer) ? result.correct_answer : [result.correct_answer]).map(norm) : [];
    return (
      <div className="m-choices">
        {list.map((o) => {
          const picked = value === o.value;
          const right = result != null && expected.includes(norm(o.value));
          const wrong = result != null && picked && !right;
          return (
            <button key={o.value} type="button" disabled={locked} aria-pressed={picked}
              className={"m-choice" + (right ? " is-correct" : wrong ? " is-wrong" : "")} onClick={() => onChange(o.value)}>
              <span>{o.label}</span>
              {right && <Icon name="check" size={18} className="m-ok" />}
              {wrong && <Icon name="x" size={18} className="m-bad" />}
            </button>
          );
        })}
      </div>
    );
  }

  if (q.question_type === "matching") {
    const left = (q.content.left as string[]) ?? [];
    const right = (q.content.right as string[]) ?? [];
    const pairs = (value as Record<string, string>) ?? {};
    return (
      <div className="m-stack m-stack--tight">
        {left.map((l) => (
          <label key={l} className="m-field">
            <span className="m-label">{l}</span>
            <select className="m-input" disabled={locked} value={pairs[l] ?? ""} onChange={(e) => onChange({ ...pairs, [l]: e.target.value })}>
              <option value="">—</option>
              {right.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>
        ))}
      </div>
    );
  }

  return (
    <input className="m-input" aria-labelledby={labelId} disabled={locked} autoCapitalize="none" autoComplete="off"
      value={(value as string) ?? ""} onChange={(e) => onChange(e.target.value)} placeholder={t("your_answer")} />
  );
}
