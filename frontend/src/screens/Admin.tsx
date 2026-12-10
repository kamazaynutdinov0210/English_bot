/* Admin / CMS. Role-gated server-side; the UI only hides what the API forbids.
   Every mutating action hits an audited backend endpoint. */
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { Card, useAsync } from "../components/ui";
import type { Me } from "../App";

type Tab = "overview" | "courses" | "lessons" | "reading" | "writing" | "vocab" | "media" | "appeals" | "users" | "audit";

interface Course { id: number; slug: string; title: string; cefr_level: string; status: string; order_index: number; }
interface Lesson { id: number; course_id: number; slug: string; title: string; cefr_level: string; status: string; order_index: number; min_watch_ratio: number; require_quiz_pass: boolean; }
interface LessonDetail extends Lesson {
  description?: string | null; learning_objective?: string | null; topic?: string | null;
  duration_seconds?: number | null; quiz_pass_ratio?: number; transcript?: string | null;
  video: { provider: string; url?: string | null; external_id?: string | null; hls_url?: string | null; poster_url?: string | null; duration_seconds?: number | null; embed_allowed: boolean };
  questions: Question[];
}
interface Question { id: number; question_type: string; prompt: string; content_json: Record<string, unknown>; correct_answer: unknown; explanation?: string | null; order_index: number; video_timestamp_sec?: number | null; subskill?: string | null; times_answered: number; times_correct: number; }
interface Reading { id: number; slug: string; title: string; cefr_level: string; topic?: string | null; material_type: string; status: string; word_count: number; questions_count: number; }
interface Writing { id: number; slug: string; title: string; task_type: string; cefr_level: string; status: string; recommended_word_count_min?: number | null; recommended_word_count_max?: number | null; time_guidance_minutes?: number | null; }
interface VocabRow { id: number; key: string; english: string; ipa?: string | null; part_of_speech?: string | null; definition_en?: string | null; cefr_level: string; emoji?: string | null; image_url?: string | null; audio_url?: string | null; source: string; license: string; }
interface MediaRow { id: number; kind: string; url: string; mime_type: string; size_bytes: number; source: string; license: string; }
interface UserRow { id: number; telegram_id: number; username?: string | null; account_status: string; admin_role?: string | null; }
interface Appeal { id: number; user_id: number; evaluation_id: number; comment: string; status: string; }
interface AuditRow { id: number; actor_user_id: number; action: string; entity_type?: string | null; entity_id?: number | null; created_at: string; }

const ROLES = ["super_admin", "content_manager", "teacher_reviewer", "support", null] as const;

export function Admin({ me }: { me: Me }) {
  const { t } = useLang();
  const [tab, setTab] = useState<Tab>("overview");
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const role = me.admin_role;

  const isSuper = role === "super_admin";
  const canContent = role === "super_admin" || role === "content_manager" || role === "teacher_reviewer";
  const canReview = role === "super_admin" || role === "teacher_reviewer";

  async function run(fn: () => Promise<unknown>, ok?: string) {
    setErr(null); setMsg(null);
    try { await fn(); if (ok) setMsg(ok); }
    catch (e) { setErr((e as Error).message); }
  }

  if (!role) return <div className="card error">{t("not_authorized_admin")}</div>;

  const tabs: { id: Tab; label: string; show: boolean }[] = [
    { id: "overview", label: t("admin_overview"), show: true },
    { id: "courses", label: t("admin_courses"), show: canContent },
    { id: "lessons", label: t("admin_lessons"), show: canContent },
    { id: "reading", label: t("admin_reading"), show: canContent },
    { id: "writing", label: t("admin_writing"), show: canContent },
    { id: "vocab", label: t("admin_vocab"), show: canContent },
    { id: "media", label: t("admin_media"), show: canContent },
    { id: "appeals", label: t("admin_appeals"), show: canReview },
    { id: "users", label: t("admin_users"), show: isSuper },
    { id: "audit", label: t("admin_audit"), show: isSuper },
  ];

  return (
    <div>
      <h1>{t("admin_title")}</h1>
      <p className="hint">{t("admin_role")}: <strong>{role}</strong></p>
      {err && <div className="card error"><p>{t("error_generic")}</p><p className="hint">{err}</p></div>}
      {msg && <p className="success">{msg}</p>}

      <div className="chips" style={{ marginBottom: 12 }}>
        {tabs.filter((x) => x.show).map((x) => (
          <button key={x.id} className={"chip" + (tab === x.id ? " active" : "")} onClick={() => setTab(x.id)}>{x.label}</button>
        ))}
      </div>

      {tab === "overview" && <Overview />}
      {tab === "courses" && <Courses run={run} />}
      {tab === "lessons" && <Lessons run={run} />}
      {tab === "reading" && <ReadingAdmin run={run} />}
      {tab === "writing" && <WritingAdmin run={run} />}
      {tab === "vocab" && <VocabAdmin run={run} />}
      {tab === "media" && <MediaAdmin run={run} />}
      {tab === "appeals" && <Appeals run={run} />}
      {tab === "users" && <Users run={run} isSuper={isSuper} />}
      {tab === "audit" && <Audit />}
    </div>
  );
}

// ---------------------------------------------------------------- overview

function Overview() {
  const { t } = useLang();
  const stats = useAsync<Record<string, number>>(() => api("/admin/stats/overview"), []);
  return (
    <Card>
      <h3>{t("admin_overview")}</h3>
      {stats.loading && <p className="hint">{t("loading")}</p>}
      {stats.error && <p className="error">{stats.error}</p>}
      {stats.data && Object.entries(stats.data).map(([k, v]) => (
        <div className="row spread" key={k}><span>{k.replace(/_/g, " ")}</span><strong>{v}</strong></div>
      ))}
    </Card>
  );
}

// ----------------------------------------------------------------- courses

function Courses({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const list = useAsync<Course[]>(() => api("/admin/courses"), []);
  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [cefr, setCefr] = useState("A1");

  async function create() {
    const s = slug || `course-${Date.now()}`;
    await run(async () => {
      await api("/admin/courses", { method: "POST", body: { slug: s, title: title || s, cefr_level: cefr, status: "draft" } });
      setTitle(""); setSlug("");
      list.reload();
    });
  }
  async function toggle(c: Course) {
    await run(async () => {
      await api(`/admin/courses/${c.id}/publish?publish=${c.status !== "published"}`, { method: "POST", body: null });
      list.reload();
    });
  }
  async function rename(c: Course) {
    const nt = prompt("Title", c.title);
    if (!nt) return;
    await run(async () => {
      await api(`/admin/courses/${c.id}`, { method: "PATCH", body: { slug: c.slug, title: nt, cefr_level: c.cefr_level, status: c.status, order_index: c.order_index } });
      list.reload();
    });
  }

  return (
    <>
      <Card>
        <h3>{t("admin_create")}</h3>
        <label htmlFor="ct">{t("title")}</label><input id="ct" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Everyday English" />
        <label htmlFor="cs">{t("slug")}</label><input id="cs" value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="everyday-english" />
        <label htmlFor="cc">CEFR</label>
        <select id="cc" value={cefr} onChange={(e) => setCefr(e.target.value)}>{["Pre-A1", "A1", "A2", "B1", "B2", "C1", "C2"].map((x) => <option key={x}>{x}</option>)}</select>
        <button className="block" onClick={create}>{t("admin_create")}</button>
      </Card>
      <Card>
        <h3>{t("admin_courses")}</h3>
        {list.loading && <p className="hint">{t("loading")}</p>}
        {list.error && <p className="error">{list.error}</p>}
        <ul className="list">
          {(list.data ?? []).map((c) => (
            <li key={c.id} className="row spread">
              <span>{c.title} <span className="muted">({c.cefr_level})</span></span>
              <span className="row" style={{ gap: 6 }}>
                <button className="secondary" onClick={() => rename(c)}>{t("edit")}</button>
                <button className={"secondary" + (c.status === "published" ? " active" : "")} onClick={() => toggle(c)}>{c.status}</button>
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

// ----------------------------------------------------------------- lessons

function Lessons({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const courses = useAsync<Course[]>(() => api("/admin/courses"), []);
  const lessons = useAsync<Lesson[]>(() => api("/admin/lessons"), []);
  const [selected, setSelected] = useState<LessonDetail | null>(null);
  const [title, setTitle] = useState("");
  const [courseId, setCourseId] = useState<string>("");

  async function create() {
    const cid = Number(courseId || courses.data?.[0]?.id);
    if (!cid) return;
    await run(async () => {
      await api("/admin/lessons", { method: "POST", body: { course_id: cid, slug: `lesson-${Date.now()}`, title: title || "New lesson", cefr_level: "A1", status: "draft" } });
      setTitle(""); lessons.reload();
    });
  }
  async function open(l: Lesson) {
    await run(async () => { const d = await api<LessonDetail>(`/admin/lessons/${l.id}`); setSelected(d); });
  }
  async function toggle(l: Lesson) {
    await run(async () => {
      await api(`/admin/lessons/${l.id}/publish?publish=${l.status !== "published"}`, { method: "POST", body: null });
      lessons.reload();
    });
  }
  async function saveVideo(d: LessonDetail, form: FormData) {
    await run(async () => {
      await api(`/admin/lessons/${d.id}/video`, { method: "PUT", body: { provider: String(form.get("provider") ?? "none"), url: String(form.get("url") ?? "") || null, external_id: String(form.get("external_id") ?? "") || null, hls_url: String(form.get("hls_url") ?? "") || null, duration_seconds: Number(form.get("duration_seconds") ?? 0) || null, embed_allowed: form.get("embed_allowed") === "on" } });
      const fresh = await api<LessonDetail>(`/admin/lessons/${d.id}`); setSelected(fresh);
    });
  }
  async function addQuestion(d: LessonDetail, form: FormData) {
    await run(async () => {
      const raw = String(form.get("correct_answer") ?? "");
      let correct: unknown = raw;
      try { correct = JSON.parse(raw); } catch { /* keep as plain string */ }
      await api(`/admin/lessons/${d.id}/questions`, { method: "POST", body: { question_type: String(form.get("question_type") ?? "multiple_choice"), prompt: String(form.get("prompt") ?? ""), content_json: parseJson(String(form.get("content_json") ?? "{}")) ?? {}, correct_answer: correct, explanation: String(form.get("explanation") ?? "") || null, order_index: Number(form.get("order_index") ?? 0), video_timestamp_sec: Number(form.get("video_timestamp_sec") ?? 0) || null, subskill: String(form.get("subskill") ?? "") || null } });
      const fresh = await api<LessonDetail>(`/admin/lessons/${d.id}`); setSelected(fresh);
    });
  }

  return (
    <>
      <Card>
        <h3>{t("admin_create_lesson")}</h3>
        <label htmlFor="lc">{t("admin_courses")}</label>
        <select id="lc" value={courseId} onChange={(e) => setCourseId(e.target.value)}>
          <option value="">—</option>
          {(courses.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
        </select>
        <label htmlFor="lt">{t("title")}</label><input id="lt" value={title} onChange={(e) => setTitle(e.target.value)} />
        <button className="block" onClick={create}>{t("admin_create")}</button>
      </Card>

      <Card>
        <h3>{t("admin_lessons")}</h3>
        {lessons.loading && <p className="hint">{t("loading")}</p>}
        {lessons.error && <p className="error">{lessons.error}</p>}
        <ul className="list">
          {(lessons.data ?? []).map((l) => (
            <li key={l.id} className="row spread">
              <span>{l.title} <span className="muted">({l.cefr_level})</span></span>
              <span className="row" style={{ gap: 6 }}>
                <button className="secondary" onClick={() => open(l)}>{t("edit")}</button>
                <button className="secondary" onClick={() => toggle(l)}>{l.status}</button>
              </span>
            </li>
          ))}
        </ul>
      </Card>

      {selected && (
        <>
          <Card>
            <h3>{t("admin_video")}</h3>
            <p className="hint">{selected.title}</p>
            <form onSubmit={(e) => { e.preventDefault(); const fd = new FormData(e.currentTarget); void saveVideo(selected, fd); }}>
              <label htmlFor="vp">Provider</label>
              <select id="vp" name="provider" defaultValue={selected.video.provider}>
                {["none", "direct", "youtube", "hls"].map((x) => <option key={x}>{x}</option>)}
              </select>
              <label htmlFor="vu">URL / mp4</label><input id="vu" name="url" defaultValue={selected.video.url ?? ""} placeholder="/media/video/file.mp4 or https://…" />
              <label htmlFor="vx">External ID (YouTube)</label><input id="vx" name="external_id" defaultValue={selected.video.external_id ?? ""} />
              <label htmlFor="vh">HLS URL</label><input id="vh" name="hls_url" defaultValue={selected.video.hls_url ?? ""} />
              <label htmlFor="vd">{t("duration")} (s)</label><input id="vd" name="duration_seconds" type="number" defaultValue={selected.video.duration_seconds ?? ""} />
              <div className="switch"><span>{t("admin_embed_allowed")}</span><input type="checkbox" name="embed_allowed" style={{ width: "auto" }} defaultChecked={selected.video.embed_allowed} /></div>
              <button className="block" type="submit">{t("save")}</button>
            </form>
          </Card>

          <Card>
            <h3>{t("admin_questions")} ({selected.questions.length})</h3>
            {selected.questions.length === 0 && <p className="hint">{t("empty")}</p>}
            <ul className="list">
              {selected.questions.map((q) => (
                <li key={q.id}>
                  <strong>{q.prompt}</strong>
                  <div className="hint">{q.question_type}{q.video_timestamp_sec != null ? ` · ${t("admin_timestamp")} ${q.video_timestamp_sec}s` : ""} · ✓ {q.times_correct}/{q.times_answered}</div>
                  {q.explanation && <div className="hint">{q.explanation}</div>}
                </li>
              ))}
            </ul>
            <form onSubmit={(e) => { e.preventDefault(); const fd = new FormData(e.currentTarget); void addQuestion(selected, fd); }}>
              <label htmlFor="qt">Type</label>
              <select id="qt" name="question_type">
                {["multiple_choice", "true_false", "true_false_not_given", "matching", "gap_fill", "word_in_context", "main_idea", "detail", "short_answer"].map((x) => <option key={x}>{x}</option>)}
              </select>
              <label htmlFor="qp">Prompt</label><input id="qp" name="prompt" required />
              <label htmlFor="qc">Content JSON</label><input id="qc" name="content_json" defaultValue="{}" placeholder='{"options":["a","b"]}' />
              <label htmlFor="qa">Correct answer (JSON or text)</label><input id="qa" name="correct_answer" required />
              <label htmlFor="qe">{t("explanation")}</label><input id="qe" name="explanation" />
              <label htmlFor="qo">Order</label><input id="qo" name="order_index" type="number" defaultValue={0} />
              <label htmlFor="qts">{t("admin_timestamp")} (s)</label><input id="qts" name="video_timestamp_sec" type="number" defaultValue={0} />
              <button className="block" type="submit">{t("admin_add_question")}</button>
            </form>
          </Card>
        </>
      )}
    </>
  );
}

// ----------------------------------------------------------------- reading

function ReadingAdmin({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const list = useAsync<Reading[]>(() => api("/admin/reading"), []);
  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [cefr, setCefr] = useState("A1");
  const [text, setText] = useState("");

  async function create() {
    const s = slug || `reading-${Date.now()}`;
    await run(async () => {
      await api("/admin/reading", { method: "POST", body: { slug: s, title: title || s, cefr_level: cefr, text: text || "Write the text here.", status: "draft" } });
      setTitle(""); setSlug(""); setText(""); list.reload();
    });
  }
  async function toggle(r: Reading) {
    await run(async () => {
      await api(`/admin/reading/${r.id}/publish?publish=${r.status !== "published"}`, { method: "POST", body: null });
      list.reload();
    });
  }
  async function addQuestion(r: Reading, form: FormData) {
    await run(async () => {
      const raw = String(form.get("correct_answer") ?? "");
      let correct: unknown = raw;
      try { correct = JSON.parse(raw); } catch { /* plain string */ }
      await api(`/admin/reading/${r.id}/questions`, { method: "POST", body: { question_type: String(form.get("question_type") ?? "multiple_choice"), prompt: String(form.get("prompt") ?? ""), content_json: parseJson(String(form.get("content_json") ?? "{}")) ?? {}, correct_answer: correct, explanation: String(form.get("explanation") ?? "") || null } });
      list.reload();
    });
  }

  return (
    <>
      <Card>
        <h3>{t("admin_create")}</h3>
        <label htmlFor="rt">{t("title")}</label><input id="rt" value={title} onChange={(e) => setTitle(e.target.value)} />
        <label htmlFor="rs">{t("slug")}</label><input id="rs" value={slug} onChange={(e) => setSlug(e.target.value)} />
        <label htmlFor="rc">CEFR</label>
        <select id="rc" value={cefr} onChange={(e) => setCefr(e.target.value)}>{["A1", "A2", "B1", "B2", "C1"].map((x) => <option key={x}>{x}</option>)}</select>
        <label htmlFor="rx">Text</label><textarea id="rx" rows={5} value={text} onChange={(e) => setText(e.target.value)} />
        <button className="block" onClick={create}>{t("admin_create")}</button>
      </Card>
      <Card>
        <h3>{t("admin_reading")}</h3>
        {list.loading && <p className="hint">{t("loading")}</p>}
        {list.error && <p className="error">{list.error}</p>}
        <ul className="list">
          {(list.data ?? []).map((r) => (
            <li key={r.id} className="row spread">
              <span>{r.title} <span className="muted">({r.cefr_level} · {r.questions_count} q)</span></span>
              <button className="secondary" onClick={() => toggle(r)}>{r.status}</button>
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <h3>{t("admin_add_question")}</h3>
        <form onSubmit={(e) => {
          e.preventDefault();
          const fd = new FormData(e.currentTarget);
          const id = Number(fd.get("material_id"));
          const target = (list.data ?? []).find((x) => x.id === id);
          if (target) void addQuestion(target, fd);
        }}>
          <label htmlFor="rid">{t("admin_reading")}</label>
          <select id="rid" name="material_id">{(list.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}</select>
          <label htmlFor="rqt">Type</label>
          <select id="rqt" name="question_type">{["multiple_choice", "true_false", "true_false_not_given", "matching", "gap_fill", "main_idea", "detail", "short_answer"].map((x) => <option key={x}>{x}</option>)}</select>
          <label htmlFor="rqp">Prompt</label><input id="rqp" name="prompt" required />
          <label htmlFor="rqc">Content JSON</label><input id="rqc" name="content_json" defaultValue="{}" />
          <label htmlFor="rqa">Correct answer</label><input id="rqa" name="correct_answer" required />
          <label htmlFor="rqe">{t("explanation")}</label><input id="rqe" name="explanation" />
          <button className="block" type="submit">{t("admin_add_question")}</button>
        </form>
      </Card>
    </>
  );
}

// ----------------------------------------------------------------- writing

function WritingAdmin({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const list = useAsync<Writing[]>(() => api("/admin/writing-tasks"), []);
  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [instruction, setInstruction] = useState("");
  const [taskType, setTaskType] = useState("paragraph");
  const [cefr, setCefr] = useState("A2");

  async function create() {
    const s = slug || `writing-${Date.now()}`;
    await run(async () => {
      await api("/admin/writing-tasks", { method: "POST", body: { slug: s, title: title || s, instruction: instruction || "Write your answer.", task_type: taskType, cefr_level: cefr, status: "draft" } });
      setTitle(""); setSlug(""); setInstruction(""); list.reload();
    });
  }
  async function toggle(w: Writing) {
    await run(async () => {
      await api(`/admin/writing-tasks/${w.id}/publish?publish=${w.status !== "published"}`, { method: "POST", body: null });
      list.reload();
    });
  }

  return (
    <>
      <Card>
        <h3>{t("admin_create")}</h3>
        <label htmlFor="wt">{t("title")}</label><input id="wt" value={title} onChange={(e) => setTitle(e.target.value)} />
        <label htmlFor="ws">{t("slug")}</label><input id="ws" value={slug} onChange={(e) => setSlug(e.target.value)} />
        <label htmlFor="wi">Instruction</label><textarea id="wi" rows={4} value={instruction} onChange={(e) => setInstruction(e.target.value)} />
        <label htmlFor="wtt">Task type</label>
        <select id="wtt" value={taskType} onChange={(e) => setTaskType(e.target.value)}>{["sentences", "short_message", "describe_image", "paragraph", "opinion", "email", "retell", "topic"].map((x) => <option key={x}>{x}</option>)}</select>
        <label htmlFor="wc">CEFR</label>
        <select id="wc" value={cefr} onChange={(e) => setCefr(e.target.value)}>{["A1", "A2", "B1", "B2", "C1"].map((x) => <option key={x}>{x}</option>)}</select>
        <button className="block" onClick={create}>{t("admin_create")}</button>
      </Card>
      <Card>
        <h3>{t("admin_writing")}</h3>
        {list.loading && <p className="hint">{t("loading")}</p>}
        {list.error && <p className="error">{list.error}</p>}
        <ul className="list">
          {(list.data ?? []).map((w) => (
            <li key={w.id} className="row spread">
              <span>{w.title} <span className="muted">({w.cefr_level} · {w.task_type})</span></span>
              <button className="secondary" onClick={() => toggle(w)}>{w.status}</button>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

// ----------------------------------------------------------------- vocab

function VocabAdmin({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const list = useAsync<{ items: VocabRow[]; total: number }>(() => api("/admin/vocabulary?limit=100"), []);
  const [english, setEnglish] = useState("");
  const [ipa, setIpa] = useState("");
  const [pos, setPos] = useState("noun");
  const [def, setDef] = useState("");
  const [cefr, setCefr] = useState("A1");
  const [emoji, setEmoji] = useState("");
  const [q, setQ] = useState("");

  async function create() {
    await run(async () => {
      await api("/admin/vocabulary", { method: "POST", body: { english, ipa: ipa || null, part_of_speech: pos || null, definition_en: def || null, cefr_level: cefr, emoji: emoji || null, translations_json: {}, example_en: null, example_translations_json: {}, collocations_json: [], topics_json: [] } });
      setEnglish(""); setIpa(""); setDef(""); setEmoji(""); list.reload();
    });
  }
  async function importJson(file: File) {
    await run(async () => {
      const text = await file.text();
      const items = JSON.parse(text);
      if (!Array.isArray(items)) throw new Error("JSON must be an array of items");
      await api("/admin/import/vocabulary", { method: "POST", body: items });
      list.reload();
    }, "imported");
  }
  async function importCsv(file: File) {
    await run(async () => {
      const form = new FormData();
      form.append("file", file);
      const base = (import.meta.env.VITE_API_BASE as string) || "/api";
      const token = sessionStorage.getItem("eng_token");
      const resp = await fetch(`${base}/admin/import/vocabulary.csv`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      list.reload();
    }, "imported");
  }
  async function exportJson() {
    const data = await api<VocabRow[]>("/admin/export/vocabulary");
    download("vocabulary.json", JSON.stringify(data, null, 2));
  }
  async function exportCsv() {
    const base = (import.meta.env.VITE_API_BASE as string) || "/api";
    const token = sessionStorage.getItem("eng_token");
    const resp = await fetch(`${base}/admin/export/vocabulary.csv`, { headers: { Authorization: `Bearer ${token}` } });
    const text = await resp.text();
    download("vocabulary.csv", text);
  }

  const filtered = (list.data?.items ?? []).filter((v) => !q || v.english.toLowerCase().includes(q.toLowerCase()));

  return (
    <>
      <Card>
        <h3>{t("admin_create")}</h3>
        <label htmlFor="ve">English</label><input id="ve" value={english} onChange={(e) => setEnglish(e.target.value)} />
        <label htmlFor="vi">IPA</label><input id="vi" value={ipa} onChange={(e) => setIpa(e.target.value)} placeholder="ˈhɛloʊ" />
        <label htmlFor="vp">Part of speech</label><input id="vp" value={pos} onChange={(e) => setPos(e.target.value)} />
        <label htmlFor="vd">Definition (EN)</label><input id="vd" value={def} onChange={(e) => setDef(e.target.value)} />
        <label htmlFor="vc">CEFR</label>
        <select id="vc" value={cefr} onChange={(e) => setCefr(e.target.value)}>{["A1", "A2", "B1", "B2", "C1"].map((x) => <option key={x}>{x}</option>)}</select>
        <label htmlFor="vem">Emoji</label><input id="vem" value={emoji} onChange={(e) => setEmoji(e.target.value)} />
        <button className="block" onClick={create}>{t("admin_create")}</button>
      </Card>

      <Card>
        <h3>{t("admin_import_export")}</h3>
        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <button className="secondary" onClick={exportJson}>JSON ↓</button>
          <button className="secondary" onClick={exportCsv}>CSV ↓</button>
        </div>
        <label htmlFor="vjson">{t("admin_import_json")}</label>
        <input id="vjson" type="file" accept="application/json" onChange={(e) => { const f = e.target.files?.[0]; if (f) void importJson(f); e.target.value = ""; }} />
        <label htmlFor="vcsv">{t("admin_import_csv")}</label>
        <input id="vcsv" type="file" accept="text/csv" onChange={(e) => { const f = e.target.files?.[0]; if (f) void importCsv(f); e.target.value = ""; }} />
      </Card>

      <Card>
        <h3>{t("admin_vocab")} ({list.data?.total ?? 0})</h3>
        <label htmlFor="vq">{t("admin_search")}</label>
        <input id="vq" value={q} onChange={(e) => setQ(e.target.value)} />
        {list.loading && <p className="hint">{t("loading")}</p>}
        {list.error && <p className="error">{list.error}</p>}
        <ul className="list">
          {filtered.map((v) => (
            <li key={v.id} className="row spread">
              <span>{v.emoji ? `${v.emoji} ` : ""}{v.english} {v.ipa && <span className="muted">{v.ipa}</span>} <span className="muted">({v.cefr_level})</span></span>
              <span className="muted">{v.source}</span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

// ----------------------------------------------------------------- media

function MediaAdmin({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const list = useAsync<MediaRow[]>(() => api("/admin/media/list"), []);
  const [kind, setKind] = useState("image");

  async function upload(file: File) {
    await run(async () => {
      const form = new FormData();
      form.append("file", file);
      const base = (import.meta.env.VITE_API_BASE as string) || "/api";
      const token = sessionStorage.getItem("eng_token");
      const resp = await fetch(`${base}/admin/media/upload?kind=${kind}`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form });
      if (!resp.ok) {
        const j = await resp.json().catch(() => ({}));
        throw new Error(String((j as { detail?: string }).detail ?? `HTTP ${resp.status}`));
      }
      list.reload();
    }, "uploaded");
  }

  return (
    <>
      <Card>
        <h3>{t("admin_upload")}</h3>
        <label htmlFor="mk">Kind</label>
        <select id="mk" value={kind} onChange={(e) => setKind(e.target.value)}>{["image", "video", "audio", "subtitle"].map((x) => <option key={x}>{x}</option>)}</select>
        <label htmlFor="mf">File</label>
        <input id="mf" type="file" onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); e.target.value = ""; }} />
        <p className="hint">{t("admin_upload_hint")}</p>
      </Card>
      <Card>
        <h3>{t("admin_media")}</h3>
        {list.loading && <p className="hint">{t("loading")}</p>}
        {list.error && <p className="error">{list.error}</p>}
        <ul className="list">
          {(list.data ?? []).map((m) => (
            <li key={m.id} className="row spread">
              <span>{m.kind} · {m.mime_type}</span>
              <span className="muted">{Math.round(m.size_bytes / 1024)} KB · {m.source}</span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

// ---------------------------------------------------------------- appeals

function Appeals({ run }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void> }) {
  const { t } = useLang();
  const list = useAsync<Appeal[]>(() => api("/admin/writing-appeals"), []);
  async function resolve(a: Appeal) {
    await run(async () => { await api(`/admin/writing-appeals/${a.id}/resolve`, { method: "POST", body: null }); list.reload(); });
  }
  return (
    <Card>
      <h3>{t("admin_appeals")}</h3>
      {list.loading && <p className="hint">{t("loading")}</p>}
      {list.error && <p className="error">{list.error}</p>}
      {!(list.data ?? []).length && <p className="hint">{t("empty")}</p>}
      <ul className="list">
        {(list.data ?? []).map((a) => (
          <li key={a.id}>
            <div className="row spread"><span>#{a.id} · user {a.user_id}</span><span className="tag">{a.status}</span></div>
            <p className="hint">{a.comment}</p>
            {a.status !== "reviewed" && <button className="secondary" onClick={() => resolve(a)}>{t("admin_resolve")}</button>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

// ----------------------------------------------------------------- users

function Users({ run, isSuper }: { run: (fn: () => Promise<unknown>, ok?: string) => Promise<void>; isSuper: boolean }) {
  const { t } = useLang();
  const list = useAsync<UserRow[]>(() => api("/admin/users"), []);
  async function setRole(u: UserRow, role: string | null) {
    await run(async () => {
      await api(`/admin/users/${u.id}/role`, { method: "POST", body: { admin_role: role } });
      list.reload();
    });
  }
  return (
    <Card>
      <h3>{t("admin_users")}</h3>
      {list.loading && <p className="hint">{t("loading")}</p>}
      {list.error && <p className="error">{list.error}</p>}
      <ul className="list">
        {(list.data ?? []).map((u) => (
          <li key={u.id} className="row spread">
            <span>@{u.username ?? u.telegram_id} <span className="muted">({u.account_status})</span></span>
            {isSuper && (
              <select value={u.admin_role ?? ""} onChange={(e) => setRole(u, e.target.value || null)}>
                <option value="">—</option>
                {ROLES.filter((r): r is Exclude<typeof r, null> => r !== null).map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

// ----------------------------------------------------------------- audit

function Audit() {
  const { t } = useLang();
  const list = useAsync<AuditRow[]>(() => api("/admin/audit"), []);
  return (
    <Card>
      <h3>{t("admin_audit")}</h3>
      {list.loading && <p className="hint">{t("loading")}</p>}
      {list.error && <p className="error">{list.error}</p>}
      <ul className="list">
        {(list.data ?? []).map((a) => (
          <li key={a.id} className="row spread">
            <span>{a.action} {a.entity_type ?? ""}{a.entity_id != null ? `#${a.entity_id}` : ""}</span>
            <span className="hint">{a.created_at.slice(0, 19).replace("T", " ")}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

// ----------------------------------------------------------------- utils

function parseJson(s: string): Record<string, unknown> | null {
  if (!s.trim()) return null;
  try { const v = JSON.parse(s); return v && typeof v === "object" ? v as Record<string, unknown> : null; }
  catch { return null; }
}

function download(name: string, content: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type: name.endsWith(".csv") ? "text/csv" : "application/json" }));
  a.download = name; a.click();
}
