import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { Card, Empty, Spinner } from "../components/ui";

interface CardItem {
  card_id: number; english: string; ipa?: string | null; ipa_verified?: boolean; part_of_speech?: string | null; audio_url?: string | null; image_url?: string | null; image_alt?: string | null;
  emoji?: string | null; definition?: string | null; translation?: string | null; example_en?: string | null; example_translation?: string | null;
  state: string; repetitions: number;
}
interface DueItem extends CardItem {}

type Mode = "learn" | "recall" | "recognition" | "audio" | "context";

export function Review({ back }: { back: () => void }) {
  const { t } = useLang();
  const [queue, setQueue] = useState<DueItem[] | null>(null);
  const [idx, setIdx] = useState(0);
  const [mode, setMode] = useState<Mode>("recall");
  const [revealed, setRevealed] = useState(false);
  const [done, setDone] = useState(0);
  const [allCards, setAllCards] = useState<DueItem[]>([]);

  async function load() {
    const due = await api<DueItem[]>("/vocab/due?limit=100");
    const cards = await api<DueItem[]>("/vocab/cards?limit=500");
    setAllCards(cards);
    // new words first in learn mode ordering then due
    setQueue(due);
  }
  useEffect(() => { load(); }, []);

  if (queue === null) return <Spinner />;
  if (queue.length === 0 && done === 0) { return <div><button className="ghost" onClick={back}>← {t("back")}</button><Empty msg={t("no_items")} /></div>; }
  if (idx >= queue.length) { return <div><button className="ghost" onClick={back}>← {t("back")}</button><Card className="center"><h2>🎉 {t("lesson_completed")}</h2><p>{done}</p></Card></div>; }

  const card = queue[idx];

  async function grade(g: "again" | "hard" | "good" | "easy") {
    try { await api(`/vocab/cards/${card.card_id}/review`, { method: "POST", body: { grade: g, mode, idempotency_key: `rev-${card.card_id}-${Date.now()}` } }); } catch { /* offline tolerated; still advance */ }
    haptic(g === "again" ? "warning" : "success");
    setDone((d) => d + 1); setRevealed(false); setIdx((i) => i + 1);
  }

  function play() { if (card.audio_url) { try { new Audio(resolveMedia(card.audio_url)).play(); } catch { /* ignore */ } } }

  return (
    <div>
      <button className="ghost" onClick={back}>← {t("back")}</button>
      <div className="row spread"><span className="muted">{idx + 1} / {queue.length}</span><span className="muted">{done}</span></div>
      <div className="chips" style={{ margin: "8px 0" }}>
        {(["learn", "recall", "recognition", "audio", "context"] as Mode[]).map((m) => <button key={m} className={"chip" + (mode === m ? " active" : "")} onClick={() => { setMode(m); setRevealed(false); }}>{t(`mode_${m}` as never)}</button>)}
      </div>

      <div className="flashcard" onClick={() => setRevealed(true)} role="button" aria-label={t("card_front_hint")} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setRevealed(true)}>
        <div className="flashcard-inner">
          {mode !== "recall" && card.emoji && !revealed && <div className="emoji">{card.emoji}</div>}
          {card.image_url && <img src={resolveMedia(card.image_url)} alt={card.image_alt ?? card.english} style={{ maxWidth: 140, borderRadius: 8 }} />}
          {/* FRONT */}
          {mode === "recall" ? (
            <p className="muted">{card.translation ?? card.definition ?? ""}</p>
          ) : mode === "audio" ? (
            <button className="secondary" onClick={(e) => { e.stopPropagation(); play(); }}>🔊 {t("play_audio")}</button>
          ) : mode === "context" ? (
            <p>{blank(card.example_en, card.english)}</p>
          ) : (
            <><div style={{ fontSize: 28, fontWeight: 700 }}>{card.english}</div>{card.part_of_speech && <span className="tag">{card.part_of_speech}</span>}</>
          )}
          {mode === "audio" && <button className="secondary" onClick={(e) => { e.stopPropagation(); play(); }}>🔊</button>}

          {/* RECOGNITION multiple choice */}
          {mode === "recognition" && !revealed && (
            <Recognition card={card} others={allCards} onPick={(correct) => { setRevealed(true); if (!correct) haptic("warning"); }} />
          )}

          {/* BACK */}
          {revealed && (
            <div style={{ marginTop: 10 }}>
              <div style={{ fontSize: 24, fontWeight: 700 }}>{card.english}</div>
              {card.ipa && <span className="tag">{card.ipa}</span>}              <p className="muted">{card.translation ?? card.definition ?? ""}</p>
              {card.example_en && <p className="hint">{card.example_en}{card.example_translation ? ` — ${card.example_translation}` : ""}</p>}
              {card.audio_url && <button className="secondary" onClick={(e) => { e.stopPropagation(); play(); }}>🔊 {t("play_audio")}</button>}
            </div>
          )}
        </div>
      </div>
      {!revealed && mode !== "recognition" && <button className="block secondary" style={{ marginTop: 8 }} onClick={() => setRevealed(true)}>{t("card_front_hint")}</button>}

      {revealed && (
        <div className="grid" style={{ marginTop: 10 }}>
          <button className="danger" onClick={() => grade("again")}>{t("grade_again")}</button>
          <button className="secondary" onClick={() => grade("hard")}>{t("grade_hard")}</button>
          <button onClick={() => grade("good")}>{t("grade_good")}</button>
          <button onClick={() => grade("easy")}>{t("grade_easy")}</button>
        </div>
      )}
    </div>
  );
}

function Recognition({ card, others, onPick }: { card: DueItem; others: DueItem[]; onPick: (correct: boolean) => void }) {
  const options = [card.english, ...others.filter((o) => o.english !== card.english).slice(0, 3).map((o) => o.english)].sort(() => Math.random() - 0.5);
  return <div style={{ width: "100%" }}>{options.map((o, i) => <button key={i} className="quiz-opt" onClick={(e) => { e.stopPropagation(); onPick(o === card.english); }}>{o}</button>)}</div>;
}

function blank(example: string | null | undefined, word: string): string {
  if (!example) return `___ (${word})`;
  const re = new RegExp(word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i");
  return example.replace(re, "____");
}

function resolveMedia(url: string): string {
  if (url.startsWith("http")) return url;
  const base = (import.meta.env.VITE_API_BASE as string) || "/api";
  return base.replace(/\/api\/?$/, "") + url;
}
