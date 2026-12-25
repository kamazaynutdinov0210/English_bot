/* Writing feedback, laid out from the evaluator's own fields. Nothing is derived or re-scored here. */
import { useLang } from "../../i18n/context";
import type { Key } from "../../i18n";
import type { Submission, WritingEvaluation } from "../../lib/data";
import { Bar, hue } from "./ui";

const CRIT: Key[] = ["task_achievement", "coherence_cohesion", "grammar_range_accuracy", "lexical_resource", "mechanics"];

export function Fixes({ items }: { items: { quote: string; issue: string; suggestion: string }[] }) {
  return (
    <ul className="m-stack m-stack--tight">
      {items.map((e, i) => (
        <li className="m-fix" key={i}>
          {e.quote && <q lang="en">{e.quote}</q>}
          <span>{e.issue}</span>
          <span className="m-ok" lang="en">{e.suggestion}</span>
        </li>
      ))}
    </ul>
  );
}

export function Bullets({ items, color }: { items: string[]; color?: string }) {
  return <ul className="m-bullets" style={color ? hue(color) : undefined}>{items.map((s, i) => <li key={i}>{s}</li>)}</ul>;
}

export function Criterion({ label, value, max, note, unmeasured }: { label: string; value?: number | null; max: number; note?: string; unmeasured?: string }) {
  const missing = value === null || value === undefined;
  return (
    <div className="m-crit">
      <span>{label}</span>
      {missing ? <span className="m-muted" style={{ textAlign: "right" }}>{unmeasured ?? "—"}</span> : <strong className="m-num">{value}/{max}</strong>}
      {!missing && <Bar thin value={value} max={max} label={label} />}
      {note && <span className="m-muted" style={{ gridColumn: "1 / -1" }}>{note}</span>}
    </div>
  );
}

export function WritingFeedback({ sub, previous }: { sub: Submission; previous?: WritingEvaluation | null }) {
  const { t } = useLang();
  const ev = sub.evaluation;
  if (!ev) return <div className="m-note m-note--warn" role="status">{t("eval_failed")}</div>;

  const errors = ev.errors ?? [];
  const grammar = errors.filter((e) => /gramm/i.test(e.criterion));
  const vocab = errors.filter((e) => /lexic|vocab/i.test(e.criterion));
  const structure = errors.filter((e) => /coheren|cohesion|structure/i.test(e.criterion));
  const other = errors.filter((e) => !grammar.includes(e) && !vocab.includes(e) && !structure.includes(e));
  const score = (k: string) => ev.criteria.scores?.[k];
  const note = (k: string) => ev.criteria.comments?.[k] || undefined;

  return (
    <div className="m-stack" role="region" aria-label={t("feedback_title")}>
      <p className={"m-note" + (ev.provider === "offline-basic" ? " m-note--warn" : "")}>
        {ev.provider === "offline-basic" ? t("offline_note") : t("ai_generated_note")} {t("official_note")}
      </p>

      <Block title={t("fb_overall")}>
        <p className="m-row-flex" style={{ gap: 6, alignItems: "baseline" }}>
          <span className="m-score m-num">{ev.overall_score}</span><span className="m-sub">/ {ev.scale_max} ({t("teaching_scale")})</span>
        </p>
        {previous && <p className="m-sub">{t("previous_score")}: <strong className="m-num">{previous.overall_score}/{previous.scale_max}</strong></p>}
        {ev.explanation && <p className="m-sub">{ev.explanation}</p>}
        <div>{CRIT.map((c) => <Criterion key={c} label={t(c)} value={score(c) ?? null} max={ev.scale_max} />)}</div>
      </Block>

      <Block title={t("fb_grammar")}>
        {note("grammar_range_accuracy") && <p className="m-sub">{note("grammar_range_accuracy")}</p>}
        {grammar.length ? <Fixes items={grammar} /> : <p className="m-muted">{t("no_issues_listed")}</p>}
      </Block>

      <Block title={t("fb_vocabulary")}>
        {note("lexical_resource") && <p className="m-sub">{note("lexical_resource")}</p>}
        {vocab.length ? <Fixes items={vocab} /> : <p className="m-muted">{t("no_issues_listed")}</p>}
      </Block>

      <Block title={t("fb_structure")}>
        {note("coherence_cohesion") && <p className="m-sub">{note("coherence_cohesion")}</p>}
        {structure.length ? <Fixes items={structure} /> : <p className="m-muted">{t("no_issues_listed")}</p>}
      </Block>

      {ev.strengths?.length > 0 && <Block title={t("strengths")}><Bullets items={ev.strengths} color="var(--success)" /></Block>}
      {ev.recommendations?.length > 0 && <Block title={t("fb_improve")}><Bullets items={ev.recommendations} color="var(--warning)" /></Block>}

      {(other.length > 0 || ev.corrected_text || ev.stronger_example) && (
        <Block title={t("fb_corrections")}>
          {other.length > 0 && <Fixes items={other} />}
          {ev.corrected_text && <><h3 className="m-h3">{t("corrected_text")}</h3><p className="m-prose" lang="en">{ev.corrected_text}</p></>}
          {ev.stronger_example && <><h3 className="m-h3">{t("stronger_example")}</h3><p className="m-prose" lang="en">{ev.stronger_example}</p></>}
        </Block>
      )}
      {ev.disclaimer && <p className="m-muted">{ev.disclaimer}</p>}
    </div>
  );
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="m-panel m-stack m-stack--tight"><h2 className="m-h2">{title}</h2>{children}</section>;
}
