import { useLang } from "../i18n/context";
import { AsyncView, Card, useAsync } from "../components/ui";
import { api } from "../api/client";
import type { Route } from "../App";

interface Course { id: number; slug: string; title: string; description?: string; cefr_level: string; topic?: string; }
interface LessonBrief { id: number; title: string; description?: string; cefr_level: string; duration_seconds?: number; completed: boolean; quiz_passed: boolean; }

export function Courses({ go }: { go: (r: Route) => void }) {
  const { t } = useLang();
  const courses = useAsync<Course[]>(() => api("/courses"), []);
  return (
    <div>
      <h1>{t("courses")}</h1>
      <AsyncView state={courses} empty={<p className="empty">{t("no_items")}</p>}>{(list) => (
        <div>{list.map((c) => <CourseCard key={c.id} course={c} go={go} />)}</div>
      )}</AsyncView>
    </div>
  );
}

function CourseCard({ course, go }: { course: Course; go: (r: Route) => void }) {
  const lessons = useAsync<LessonBrief[]>(() => api(`/courses/${course.id}/lessons`), [course.id]);
  const { t } = useLang();
  return (
    <Card>
      <div className="row spread"><strong>{course.title}</strong><span className="badge level">{course.cefr_level}</span></div>
      {course.description && <p className="muted">{course.description}</p>}
      <h3>{t("lessons")}</h3>
      <AsyncView state={lessons}>{(ls) => (
        <ul className="list">{ls.map((l) => (
          <li key={l.id}>
            <button className="block secondary" onClick={() => go({ name: "lesson", id: l.id })}>
              <span className="row spread"><span>{l.completed ? "✅ " : ""}{l.title}</span><span className="tag">{l.duration_seconds ? `${Math.round(l.duration_seconds / 60)}m` : ""}</span></span>
            </button>
          </li>
        ))}</ul>
      )}</AsyncView>
    </Card>
  );
}


