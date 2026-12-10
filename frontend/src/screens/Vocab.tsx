import { useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { AsyncView, Card, useAsync } from "../components/ui";
import type { Route } from "../App";

interface DailyGoal { new_words_target: number; new_words_done: number; due_reviews: number; pause_new_words: boolean; recommendation?: string; }
interface VocabStats { total_cards: number; learned: number; due: number; new: number; learning: number; review: number; retention_rate: number | null; }

export function Vocab({ go }: { go: (r: Route) => void }) {
  const { t } = useLang();
  const daily = useAsync<DailyGoal>(() => api("/vocab/daily-goal"), []);
  const stats = useAsync<VocabStats>(() => api("/vocab/stats"), []);
  const [q, setQ] = useState("");
  const [add, setAdd] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  async function addWord() {
    if (!add.trim()) return;
    try { const r = await api<{ duplicate: boolean }>("/vocab/cards", { method: "POST", body: { english: add.trim(), source: "manual" } }); setMsg(r.duplicate ? t("added") : t("added")); setAdd(""); stats.reload(); daily.reload(); }
    catch (e) { setMsg((e as Error).message); }
  }

  return (
    <div>
      <h1>{t("vocab_title")}</h1>
      <AsyncView state={daily}>{(d) => (
        <Card>
          <div className="row spread"><strong>{t("new_words")}</strong><span className="badge">{d.new_words_done}/{d.new_words_target}</span></div>
          <p className="hint">{t("due")}: {d.due_reviews}{d.pause_new_words ? " · ⏸" : ""}</p>
          {d.recommendation && <p className="hint">{d.recommendation}</p>}
        </Card>
      )}</AsyncView>

      <div className="row" style={{ gap: 8 }}>
        <input value={add} onChange={(e) => setAdd(e.target.value)} placeholder={t("add_word")} onKeyDown={(e) => e.key === "Enter" && addWord()} />
        <button onClick={addWord}>+</button>
      </div>
      {msg && <p className="hint">{msg}</p>}

      <button className="block" style={{ marginTop: 10 }} onClick={() => go({ name: "review" })}>🔁 {t("start_review")}</button>

      <Card>
        <h3>{t("stats")}</h3>
        <AsyncView state={stats}>{(s) => (
          <div className="kv">
            <span>{t("learned")}</span><strong>{s.learned}</strong>
            <span>{t("new")}</span><strong>{s.new}</strong>
            <span>{t("due")}</span><strong>{s.due}</strong>
            <span>{t("retention")}</span><strong>{s.retention_rate != null ? `${Math.round(s.retention_rate * 100)}%` : "—"}</strong>
          </div>
        )}</AsyncView>
      </Card>

      <Card>
        <label htmlFor="vq">{t("search")}</label>
        <input id="vq" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} />
        <p className="hint">{t("no_items")}</p>
      </Card>
    </div>
  );
}

// Route type re-exported from App
