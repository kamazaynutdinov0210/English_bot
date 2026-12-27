/* Vocabulary lab: today's review, stages, personal words, topic collections and the catalogue. */
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { useAsync } from "../components/ui";
import { Icon } from "../components/ma/icons";
import { useRewards } from "../components/ma/rewards";
import { Bar, CountUp, EmptyState, hue, LevelFilter, Load, PageHead, Row, Section, Segmented } from "../components/ma/ui";
import { WordSheet } from "../components/ma/word";
import { fill, playAudio, type VocabCard, type VocabDaily, type VocabItem, type VocabStats } from "../lib/data";
import type { Nav } from "../App";

type Tab = "mine" | "collections" | "discover";
// ordinal ramp (dim → bright), validated against the card surface
const STAGES = [
  { key: "new", color: "#43589a" }, { key: "learning", color: "#4e74cf" }, { key: "review", color: "#6d98ff" }, { key: "learned", color: "#b4ccff" },
] as const;

export function Vocab({ nav }: { nav: Nav }) {
  const { t } = useLang();
  const daily = useAsync<VocabDaily>(() => api("/vocab/daily-goal"), []);
  const stats = useAsync<VocabStats>(() => api("/vocab/stats"), []);
  const cards = useAsync<VocabCard[]>(() => api("/vocab/cards?limit=500"), []);
  const catalog = useAsync<VocabItem[]>(() => api("/vocab/catalog?limit=500"), []);
  const [tab, setTab] = useState<Tab>("mine");
  const [open, setOpen] = useState<VocabItem | null>(null);

  const mine = new Map((cards.data ?? []).map((c) => [c.id, c]));
  const changed = () => { cards.reload(); stats.reload(); daily.reload(); };

  return (
    <div className="m-stack m-stack--loose">
      <PageHead title={t("vocab_title")} onBack={nav.back} />

      <Load state={daily} rows={1} height={150}>{(d) => (
        <section className="m-hero">
          <div className="m-row-flex m-between" style={{ alignItems: "flex-end" }}>
            <div>
              <p className="m-score"><CountUp value={d.due_reviews} /></p>
              <p className="m-sub">{t("words_due_today")}</p>
            </div>
            <div style={{ textAlign: "right" }}>
              <p className="m-h2">{fill(t("n_of_m"), { n: d.new_words_done, m: d.new_words_target })}</p>
              <p className="m-muted">{t("new_words")}{d.pause_new_words ? ` (${t("paused")})` : ""}</p>
            </div>
          </div>
          <Bar thin value={d.new_words_done} max={d.new_words_target} color="var(--c-vocabulary)" label={t("new_words")} />
          {d.recommendation && <p className="m-note m-note--warn">{d.recommendation}</p>}
          <button className="m-btn m-btn--primary m-btn--block" disabled={d.due_reviews === 0} onClick={() => { haptic("light"); nav.go({ name: "review" }); }}>
            <Icon name="cards" size={18} />{d.due_reviews ? t("start_review") : t("no_reviews_due")}
          </button>
        </section>
      )}</Load>

      <Load state={stats} rows={1} height={130}>{(s) => (
        <Section title={t("review_progress")} right={<span className="m-muted m-num">{fill(t("words_n"), { n: s.total_cards })}</span>}>
          <div className="m-panel m-stack">
            <div className="m-stack-bar" aria-hidden="true">
              {STAGES.map((st) => s[st.key] > 0 && <span key={st.key} style={{ flexGrow: s[st.key], background: st.color }} />)}
            </div>
            <ul className="m-legend">
              {STAGES.map((st) => <li key={st.key}><i style={{ background: st.color }} />{t(`state_${st.key}`)}<b>{s[st.key]}</b></li>)}
            </ul>
            <p className="m-row-flex m-between">
              <span className="m-sub">{t("retention")}</span>
              <strong className="m-num">{s.retention_rate != null ? `${Math.round(s.retention_rate * 100)}%` : "—"}</strong>
            </p>
            <p className="m-muted">{s.retention_rate != null ? t("retention_hint") : t("retention_none")}</p>
            {s.most_forgotten.length > 0 && (
              <div>
                <p className="m-muted" style={{ marginBottom: 6 }}>{t("most_forgotten")}</p>
                <div className="m-chips">{s.most_forgotten.map((w) => <span className="m-chip" key={w.english} lang="en">{w.english}</span>)}</div>
              </div>
            )}
          </div>
        </Section>
      )}</Load>

      <div className="m-stack">
        <Segmented<Tab> label={t("vocab_title")} value={tab} onChange={setTab}
          options={[{ value: "mine", label: t("my_words") }, { value: "collections", label: t("collections") }, { value: "discover", label: t("discover") }]} />
        {tab === "mine" && <Load state={cards}>{(list) => <MyWords cards={list} onOpen={setOpen} onDiscover={() => setTab("discover")} />}</Load>}
        {tab === "collections" && <Load state={catalog}>{(list) => <Collections items={list} mine={mine} onOpen={setOpen} />}</Load>}
        {tab === "discover" && <Discover mine={mine} onOpen={setOpen} onAdded={changed} />}
      </div>

      {open && (
        <WordSheet item={open} card={mine.get(open.id)} onClose={() => setOpen(null)} onAdded={changed}
          onAsk={() => nav.go({ name: "assistant", context: { kind: "word", title: open.english, text: open.example_en ?? "" } })} />
      )}
    </div>
  );
}

function WordRow({ item, card, onOpen }: { item: VocabItem; card?: VocabCard; onOpen: (w: VocabItem) => void }) {
  const { t } = useLang();
  return (
    <li className="m-row-flex">
      <button type="button" className="m-row m-grow" onClick={() => onOpen(item)}>
        <span className="m-tile" style={hue("var(--c-vocabulary)")} aria-hidden="true">{item.emoji ?? <Icon name="cards" />}</span>
        <span className="m-row-text">
          <span className="m-row-title" lang="en">{item.english}</span>
          <span className="m-meta">
            {item.cefr_level && <span>{item.cefr_level}</span>}
            {item.translation && <span>{item.translation}</span>}
          </span>
        </span>
        {card && <span className="m-muted">{t(`state_${card.state}`)}</span>}
      </button>
      {item.audio_url && <button className="m-iconbtn" style={{ marginRight: 10 }} onClick={() => playAudio(item.audio_url!)} aria-label={`${t("play_audio")}: ${item.english}`}><Icon name="volume" size={19} /></button>}
    </li>
  );
}

function MyWords({ cards, onOpen, onDiscover }: { cards: VocabCard[]; onOpen: (w: VocabItem) => void; onDiscover: () => void }) {
  const { t } = useLang();
  const [stage, setStage] = useState<string | null>(null);
  if (cards.length === 0) {
    return <EmptyState icon="cards" action={<button className="m-btn m-btn--primary" onClick={onDiscover}>{t("discover")}</button>}>{t("no_words_yet")}</EmptyState>;
  }
  const shown = cards.filter((c) => !stage || c.state === stage);
  return (
    <div className="m-stack m-stack--tight">
      <div className="m-scroller" role="group" aria-label={t("review_progress")}>
        <button className="m-chip" aria-pressed={stage === null} onClick={() => setStage(null)}>{t("all")}</button>
        {STAGES.map((s) => <button key={s.key} className="m-chip" aria-pressed={stage === s.key} onClick={() => setStage(s.key)}>{t(`state_${s.key}`)}</button>)}
      </div>
      {shown.length === 0 ? <EmptyState icon="cards">{t("no_items")}</EmptyState>
        : <ul className="m-rows">{shown.map((c) => <WordRow key={c.card_id} item={c} card={c} onOpen={onOpen} />)}</ul>}
    </div>
  );
}

function Collections({ items, mine, onOpen }: { items: VocabItem[]; mine: Map<number, VocabCard>; onOpen: (w: VocabItem) => void }) {
  const { t } = useLang();
  const [topic, setTopic] = useState<string | null>(null);
  const groups = new Map<string, VocabItem[]>();
  for (const item of items) for (const name of item.topics ?? []) groups.set(name, [...(groups.get(name) ?? []), item]);

  if (topic) {
    return (
      <div className="m-stack m-stack--tight">
        <button className="m-btn m-btn--ghost m-btn--sm" style={{ alignSelf: "flex-start" }} onClick={() => setTopic(null)}><Icon name="back" size={16} />{t("collections")}</button>
        <h3 className="m-h2" style={{ textTransform: "capitalize" }}>{topic.replace(/[-_]/g, " ")}</h3>
        <ul className="m-rows">{(groups.get(topic) ?? []).map((w) => <WordRow key={w.id} item={w} card={mine.get(w.id)} onOpen={onOpen} />)}</ul>
      </div>
    );
  }
  if (groups.size === 0) return <EmptyState icon="cards">{t("no_items")}</EmptyState>;
  return (
    <ul className="m-rows">
      {[...groups].sort(([a], [b]) => a.localeCompare(b)).map(([name, words]) => {
        const added = words.filter((w) => mine.has(w.id)).length;
        return (
          <Row key={name} icon="cards" color="var(--c-vocabulary)" onClick={() => setTopic(name)}
            title={<span style={{ textTransform: "capitalize" }}>{name.replace(/[-_]/g, " ")}</span>}
            meta={<><span>{fill(t("words_n"), { n: words.length })}</span><span>{fill(t("in_my_words"), { n: added })}</span></>} />
        );
      })}
    </ul>
  );
}

function Discover({ mine, onOpen, onAdded }: { mine: Map<number, VocabCard>; onOpen: (w: VocabItem) => void; onAdded: () => void }) {
  const { t } = useLang();
  const { toast } = useRewards();
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState("");
  const [level, setLevel] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { const id = window.setTimeout(() => setTerm(query.trim()), 250); return () => window.clearTimeout(id); }, [query]);
  const results = useAsync<VocabItem[]>(() => api(`/vocab/catalog?limit=500${term ? `&q=${encodeURIComponent(term)}` : ""}`), [term]);
  const exact = results.data?.some((w) => w.english.toLowerCase() === query.trim().toLowerCase());

  async function addOwn() {
    setBusy(true);
    try {
      const r = await api<{ duplicate: boolean }>("/vocab/cards", { method: "POST", body: { english: query.trim(), source: "manual" } });
      toast(r.duplicate ? t("already_added") : t("added"));
      haptic("success"); onAdded();
    } catch (e) { toast((e as Error).message, "error"); }
    finally { setBusy(false); }
  }

  return (
    <div className="m-stack m-stack--tight">
      <div className="m-field">
        <label htmlFor="vocab-search">{t("search_or_add")}</label>
        <input id="vocab-search" type="search" className="m-input" lang="en" autoCapitalize="none" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      {query.trim() && !exact && !results.loading && (
        <button className="m-btn" disabled={busy} onClick={addOwn}><Icon name="plus" size={18} />{fill(t("add_word_named"), { word: query.trim() })}</button>
      )}
      <Load state={results}>{(all) => {
        const levels = [...new Set(all.map((w) => w.cefr_level ?? "").filter(Boolean))];
        const shown = all.filter((w) => !level || w.cefr_level === level);
        return (
          <>
            <LevelFilter levels={levels} value={level} onChange={setLevel} />
            {shown.length === 0 ? <EmptyState icon="search">{t("no_items")}</EmptyState>
              : <ul className="m-rows">{shown.map((w) => <WordRow key={w.id} item={w} card={mine.get(w.id)} onOpen={onOpen} />)}</ul>}
          </>
        );
      }}</Load>
    </div>
  );
}
