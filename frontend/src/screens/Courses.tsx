/* Listening: video lessons grouped by course (transcripts + comprehension questions). */
import { useState } from "react";
import { useLang } from "../i18n/context";
import { useAsync } from "../components/ui";
import { EmptyState, Level, LevelFilter, Load, PageHead, Row } from "../components/ma/ui";
import { fill, loadCourses } from "../lib/data";
import type { Nav } from "../App";

export function Courses({ nav }: { nav: Nav }) {
  const { t } = useLang();
  const courses = useAsync(loadCourses, []);
  const [level, setLevel] = useState<string | null>(null);

  return (
    <div className="m-stack">
      <PageHead title={t("cat_listening")} onBack={nav.back} />
      <p className="m-sub">{t("listening_intro")}</p>
      <Load state={courses}>{(list) => {
        const levels = [...new Set(list.map((c) => c.cefr_level))].sort();
        const shown = list.filter((c) => !level || c.cefr_level === level);
        return (
          <div className="m-stack m-stack--loose">
            <LevelFilter levels={levels} value={level} onChange={setLevel} />
            {shown.length === 0 && <EmptyState icon="listening">{t("no_items")}</EmptyState>}
            {shown.map((c) => (
              <section className="m-section" key={c.id}>
                <div className="m-section-head"><h2 className="m-h2">{c.title}</h2><Level level={c.cefr_level} /></div>
                {c.description && <p className="m-sub m-small">{c.description}</p>}
                <ul className="m-rows">
                  {c.lessons.map((l) => (
                    <Row key={l.id} icon="play" color="var(--c-listening)" title={l.title} done={l.completed}
                      meta={<>
                        {l.duration_seconds ? <span>{l.duration_seconds < 60 ? fill(t("seconds_n"), { n: l.duration_seconds }) : fill(t("minutes_n"), { n: Math.round(l.duration_seconds / 60) })}</span> : null}
                        {l.quiz_passed && <span className="m-ok">{t("quiz_passed")}</span>}
                      </>}
                      onClick={() => nav.go({ name: "lesson", id: l.id })} />
                  ))}
                </ul>
              </section>
            ))}
          </div>
        );
      }}</Load>
    </div>
  );
}
