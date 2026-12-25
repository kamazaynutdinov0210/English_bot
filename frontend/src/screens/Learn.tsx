/* Learning hub: six categories, each with real progress where the backend tracks it. */
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { useAsync } from "../components/ui";
import { Icon } from "../components/ma/icons";
import { hue, PageHead, Row } from "../components/ma/ui";
import {
  fill, isGrammarLesson, loadCourses, type ReadingMaterial, type SpeakingHistoryItem, type Submission, type VocabStats, type WritingTask,
} from "../lib/data";
import { PRACTICE } from "./Today";
import type { Nav } from "../App";

export function Learn({ nav }: { nav: Nav }) {
  const { t } = useLang();
  const courses = useAsync(loadCourses, []);
  const reading = useAsync<ReadingMaterial[]>(() => api("/reading"), []);
  const tasks = useAsync<WritingTask[]>(() => api("/writing/tasks"), []);
  const writing = useAsync<Submission[]>(() => api("/writing/history"), []);
  const vocab = useAsync<VocabStats>(() => api("/vocab/stats"), []);
  const speaking = useAsync<SpeakingHistoryItem[]>(() => api("/speaking/history"), []);

  const lessons = courses.data?.flatMap((c) => c.lessons);
  const grammar = lessons?.filter(isGrammarLesson);
  const of = (n: number, m: number, unit: string) => fill(t("progress_of"), { n, m, unit });
  const tried = new Set(writing.data?.map((s) => s.task_id));

  const status: Record<string, string | null | undefined> = {
    cat_grammar: grammar && of(grammar.filter((l) => l.completed).length, grammar.length, t("unit_lessons")),
    vocab_title: vocab.data && fill(t("cards_due"), { n: vocab.data.total_cards, d: vocab.data.due }),
    reading_title: reading.data && of(reading.data.filter((r) => r.completed).length, reading.data.length, t("unit_texts")),
    cat_listening: lessons && of(lessons.filter((l) => l.completed).length, lessons.length, t("unit_lessons")),
    writing_title: tasks.data && writing.data && of(tasks.data.filter((x) => tried.has(x.id)).length, tasks.data.length, t("unit_tasks")),
    speaking_title: speaking.data && fill(t("attempts_n"), { n: speaking.data.length }),
  };

  const about: Record<string, string> = {
    cat_grammar: t("about_grammar"), vocab_title: t("about_vocab"), reading_title: t("about_reading"),
    cat_listening: t("about_listening"), writing_title: t("about_writing"), speaking_title: t("about_speaking"),
  };

  return (
    <div className="m-stack m-stack--loose">
      <PageHead title={t("nav_learn")} />
      <ul className="m-cats">
        {PRACTICE.map((p) => (
          <li key={p.key}>
            <button className="m-cat" style={hue(p.color)} onClick={() => nav.go(p.route)}>
              <span className="m-tile"><Icon name={p.icon} /></span>
              <span className="m-row-text">
                <span className="m-h2">{t(p.key)}</span>
                <span className="m-sub m-small">{about[p.key]}</span>
                <span className="m-muted m-num">{status[p.key] ?? "\u00a0"}</span>
              </span>
              <Icon name="next" size={18} className="m-chev" />
            </button>
          </li>
        ))}
      </ul>
      <ul className="m-rows">
        <Row icon="spark" color="var(--purple)" title={t("assistant_title")} meta={t("assistant_tagline")} onClick={() => nav.go({ name: "assistant" })} />
      </ul>
    </div>
  );
}
