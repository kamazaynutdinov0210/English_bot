/* Shared API response types + tiny helpers for the student app. Mirrors the existing backend. */
import { api } from "../api/client";
import type { Key } from "../i18n";

export interface Course { id: number; slug: string; title: string; description?: string | null; cefr_level: string; topic?: string | null; }
export interface LessonBrief {
  id: number; title: string; description?: string | null; learning_objective?: string | null; cefr_level: string; topic?: string | null;
  duration_seconds?: number | null; completed: boolean; quiz_passed: boolean;
}
export interface CourseWithLessons extends Course { lessons: LessonBrief[]; }

export interface ReadingMaterial { id: number; title: string; cefr_level: string; topic?: string | null; word_count: number; material_type: string; completed: boolean; }
export interface ReadingAttempt { id: number; material_id: number; percent: number; score: number; max_score: number; created_at: string; }

export interface WritingTask {
  id: number; title: string; instruction: string; task_type: string; cefr_level: string;
  recommended_word_count_min?: number | null; recommended_word_count_max?: number | null; time_guidance_minutes?: number | null;
}
export interface WritingEvaluation {
  provider: string; overall_score: number; scale_max: number;
  criteria: { scores: Record<string, number>; comments: Record<string, string> };
  strengths: string[]; errors: { quote: string; issue: string; suggestion: string; criterion: string }[];
  corrected_text?: string | null; explanation?: string | null; recommendations: string[]; stronger_example?: string | null;
  is_official_certification: boolean; disclaimer?: string | null;
}
export interface Submission {
  submission_id: number; task_id?: number | null; evaluation_status: string; evaluation: WritingEvaluation | null;
  original_text: string; attempt_number: number; word_count: number; created_at?: string;
}

export interface SpeakingTask { task_id: string; prompt: string; cefr_level: string; context_type: string; seconds_hint: number; keywords: string[]; }
export interface SpeakingEval {
  provider: string; overall_score: number; scale_max: number;
  criteria: { scores: Record<string, number | null>; comments: Record<string, string> };
  strengths: string[]; errors: { quote: string; issue: string; suggestion: string; dim: string }[];
  recommendations: string[]; follow_ups: string[]; disclaimer?: string | null; confidence: number;
}
export interface SpeakingHistoryItem { attempt_id: number; session_id: number; evaluation_status: string; transcript_text: string | null; created_at: string | null; evaluation: SpeakingEval | null; }

export interface VocabItem {
  id: number; english: string; ipa?: string | null; part_of_speech?: string | null; audio_url?: string | null; image_url?: string | null; image_alt?: string | null;
  emoji?: string | null; definition?: string | null; translation?: string | null; example_en?: string | null; example_translation?: string | null;
  collocations?: string[] | null; cefr_level?: string | null; topics?: string[] | null;
}
export interface VocabCard extends VocabItem { card_id: number; state: "new" | "learning" | "review" | "learned"; repetitions: number; due_at: string; total_reviews: number; lapses: number; }
export interface VocabStats {
  total_cards: number; learned: number; due: number; new: number; learning: number; review: number;
  retention_rate: number | null; most_forgotten: { english: string; lapses: number }[];
}
export interface VocabDaily { new_words_target: number; new_words_done: number; due_reviews: number; pause_new_words: boolean; recommendation?: string | null; }

export interface TodayData {
  local_date: string; new_words_target: number; new_words_done: number; reviews_done: number; lessons_done: number;
  reading_done: number; writing_done: number; activities_done: number; goal_target: number; goal_met: boolean; streak: number; total_xp: number;
}
export interface Summary {
  overall_level?: string | null; level_confidence?: number | null;
  skills: Record<string, { level: string; confidence: number; level_high?: string | null }>;
  lessons_completed: number; reading_completed: number; writing_submitted: number; words_learned: number; words_total: number;
  streak: number; longest_streak: number; total_xp: number; active_days_last_30: number; note: string;
}
export interface Achievement { slug: string; title: string; description?: string | null; icon?: string | null; earned: boolean; }
export interface Achievements { earned_count: number; all: Achievement[]; }
export interface DayHistory { local_date: string; activities_done: number; goal_met: boolean; new_words_done: number; reviews_done: number; lessons_done: number; }

export async function loadCourses(): Promise<CourseWithLessons[]> {
  const courses = await api<Course[]>("/courses");
  return Promise.all(courses.map(async (c) => ({ ...c, lessons: await api<LessonBrief[]>(`/courses/${c.id}/lessons`) })));
}

export async function loadContent() {
  const [courses, reading, tasks, history] = await Promise.all([
    loadCourses(), api<ReadingMaterial[]>("/reading"), api<WritingTask[]>("/writing/tasks"), api<Submission[]>("/writing/history"),
  ]);
  const lessons = courses.flatMap((c) => c.lessons);
  const tried = new Set(history.map((s) => s.task_id));
  const share = (done: number, total: number) => ({ done, total });
  const lessonShare = share(lessons.filter((l) => l.completed).length, lessons.length);
  const readingShare = share(reading.filter((r) => r.completed).length, reading.length);
  const writingShare = share(tasks.filter((x) => tried.has(x.id)).length, tasks.length);
  return {
    nextLesson: lessons.find((l) => !l.completed), nextReading: reading.find((r) => !r.completed), nextTask: tasks.find((x) => !tried.has(x.id)),
    grammar: share(lessons.filter((l) => l.completed && isGrammarLesson(l)).length, lessons.filter(isGrammarLesson).length),
    lessons: lessonShare, reading: readingShare, writing: writingShare,
    overall: share(lessonShare.done + readingShare.done + writingShare.done, lessonShare.total + readingShare.total + writingShare.total),
  };
}

export const percent = ({ done, total }: { done: number; total: number }) => (total ? Math.round((done / total) * 100) : 0);

/* Lessons the Grammar area shows. The content model has no "grammar" flag, so this follows lesson topic tags. */
const GRAMMAR_TOPIC = /grammar|demonstrative|tense|article|preposition|modal|conditional|pronoun|verb|adjective|adverb|clause/i;
export const isGrammarLesson = (l: LessonBrief) => GRAMMAR_TOPIC.test(l.topic ?? "");

export function resolveMedia(url: string): string {
  if (url.startsWith("http") || url.startsWith("blob:") || url.startsWith("data:")) return url;
  const base = (import.meta.env.VITE_API_BASE as string) || "/api";
  return base.replace(/\/api\/?$/, "") + url;
}

export function playAudio(url: string): void {
  try { void new Audio(resolveMedia(url)).play().catch(() => {}); } catch { /* ignore */ }
}

/** Unique per user action, so retries are safe but two attempts are never merged. */
export function newKey(prefix: string): string {
  const rand = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  return `${prefix}-${rand}`;
}

/* Chromium (Telegram on Android) has no Uzbek day or month names: it would print "M12 27". */
const UZ_MONTHS = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];
const UZ_DAYS = ["Yak", "Dush", "Sesh", "Chor", "Pay", "Jum", "Shan"];

export function formatDate(iso: string | null | undefined, lang: string): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  if (!y) return iso;
  if (lang === "uz") return `${d}-${UZ_MONTHS[m - 1]}`;
  return new Intl.DateTimeFormat(lang, { day: "numeric", month: "short", timeZone: "UTC" }).format(Date.UTC(y, m - 1, d));
}

/** The `n` calendar days ending at `today` (YYYY-MM-DD), oldest first. */
export function lastDays(today: string, n: number): string[] {
  const [y, m, d] = today.split("-").map(Number);
  const end = Date.UTC(y, m - 1, d);
  return Array.from({ length: n }, (_, i) => new Date(end - (n - 1 - i) * 86_400_000).toISOString().slice(0, 10));
}

export function weekday(day: string, lang: string, width: "narrow" | "short" = "narrow"): string {
  const [y, m, d] = day.split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  if (lang === "uz") return UZ_DAYS[date.getUTCDay()].slice(0, width === "narrow" ? 1 : undefined);
  return new Intl.DateTimeFormat(lang, { weekday: width, timeZone: "UTC" }).format(date);
}

/** 2,450 in full, 12.5K once it gets long. */
export function formatNumber(n: number, lang: string): string {
  return new Intl.NumberFormat(lang, n >= 10_000 ? { notation: "compact", maximumFractionDigits: 1 } : undefined).format(n);
}

/** A real picture of a word. The ones that ship with the app are just its emoji with the word written underneath: there the emoji itself is shown. */
export const wordPhoto = (w: VocabItem) => (w.image_url?.startsWith("/seed-assets/") && w.emoji ? null : w.image_url);

/** Lesson length: "24 sec" or "8 min". */
export function formatDuration(seconds: number, t: (k: Key) => string): string {
  return seconds < 60 ? fill(t("seconds_n"), { n: seconds }) : fill(t("minutes_n"), { n: Math.round(seconds / 60) });
}

/** "12 days" with the right plural in each language. */
export function formatDays(n: number, lang: string): string {
  return lang === "uz" ? `${n} kun` : new Intl.NumberFormat(lang, { style: "unit", unit: "day", unitDisplay: "long" }).format(n);
}

export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, k: string) => String(values[k] ?? ""));
}
