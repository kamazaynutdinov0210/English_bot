/* Grammar: the grammar-tagged lessons (explanation + exercises), by CEFR level. */
import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { useAsync } from "../components/ui";
import { Bar, EmptyState, LevelFilter, Load, PageHead, Row } from "../components/ma/ui";
import { fill, isGrammarLesson, loadCourses, type Summary } from "../lib/data";
import type { Nav } from "../App";

export function Grammar({ nav }: { nav: Nav }) {
  const { t } = useLang();
  const courses = useAsync(loadCourses, []);
  const summary = useAsync<Summary>(() => api("/progress/summary"), []);
  const [level, setLevel] = useState<string | null>(null);
  const estimate = summary.data?.skills.use_of_english?.level;

  return (
    <div className="m-stack">
      <PageHead title={t("cat_grammar")} onBack={nav.back} />
      <p className="m-sub">{t("grammar_intro")}</p>
      {estimate && estimate !== "not_assessed" && <p className="m-note">{fill(t("grammar_estimate"), { level: estimate })}</p>}
      <Load state={courses}>{(list) => {
        const all = list.flatMap((c) => c.lessons).filter(isGrammarLesson);
        const levels = [...new Set(all.map((l) => l.cefr_level))].sort();
        const shown = all.filter((l) => !level || l.cefr_level === level);
        const done = all.filter((l) => l.completed).length;
        return (
          <>
            {all.length > 0 && (
              <div className="m-stack m-stack--tight">
                <div className="m-row-flex m-between m-small"><span className="m-sub">{t("completion")}</span><span className="m-num">{fill(t("n_of_m"), { n: done, m: all.length })}</span></div>
                <Bar value={done} max={all.length} color="var(--c-grammar)" label={t("completion")} />
              </div>
            )}
            <LevelFilter levels={levels} value={level} onChange={setLevel} />
            {shown.length === 0 ? <EmptyState icon="grammar">{t("no_items")}</EmptyState> : (
              <ul className="m-rows">
                {shown.map((l) => (
                  <Row key={l.id} icon="grammar" color="var(--c-grammar)" title={l.title} done={l.completed}
                    meta={<><span>{l.cefr_level}</span>{l.description && <span>{l.description}</span>}</>}
                    onClick={() => nav.go({ name: "lesson", id: l.id })} />
                ))}
              </ul>
            )}
          </>
        );
      }}</Load>
      <ul className="m-rows">
        <Row icon="spark" color="var(--purple)" title={t("ask_grammar")} meta={t("assistant_tagline")}
          onClick={() => nav.go({ name: "assistant", context: { kind: "grammar" } })} />
      </ul>
    </div>
  );
}
