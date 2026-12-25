/* Word details sheet, shared by the Vocabulary lab and the reader. Shows only fields the item actually has. */
import { useState } from "react";
import { api } from "../../api/client";
import { useLang } from "../../i18n/context";
import { haptic } from "../../telegram/webapp";
import { formatDate, playAudio, resolveMedia, type VocabCard, type VocabItem } from "../../lib/data";
import { Icon } from "./icons";
import { useRewards } from "./rewards";
import { Level, Sheet } from "./ui";

export function WordSheet({ item, card, onClose, onAdded, onAsk }: {
  item: VocabItem; card?: VocabCard; onClose: () => void; onAdded?: () => void; onAsk?: () => void;
}) {
  const { t, lang } = useLang();
  const { toast } = useRewards();
  const [added, setAdded] = useState(false);
  const [busy, setBusy] = useState(false);

  async function add() {
    setBusy(true);
    try {
      await api("/vocab/cards", { method: "POST", body: { english: item.english, source: "manual" } });
      setAdded(true); haptic("success"); onAdded?.();
    } catch (e) { toast((e as Error).message, "error"); }
    finally { setBusy(false); }
  }

  return (
    <Sheet title={t("word_details")} onClose={onClose}>
      <div className="m-stack">
        <div className="m-row-flex">
          {item.image_url ? <img src={resolveMedia(item.image_url)} alt={item.image_alt ?? item.english} width={64} height={64} style={{ borderRadius: 12 }} /> : item.emoji ? <span style={{ fontSize: 40 }} aria-hidden>{item.emoji}</span> : null}
          <div className="m-grow">
            <p className="m-headword">{item.english}</p>
            <div className="m-row-flex m-wrap" style={{ gap: 8 }}>
              {item.ipa && <span className="m-ipa">{item.ipa}</span>}
              {item.part_of_speech && <span className="m-muted">{item.part_of_speech}</span>}
              <Level level={item.cefr_level} />
            </div>
          </div>
          {item.audio_url && <button className="m-iconbtn" onClick={() => playAudio(item.audio_url!)} aria-label={t("play_audio")}><Icon name="volume" /></button>}
        </div>

        {item.translation && <p style={{ fontSize: 18 }}>{item.translation}</p>}
        {item.definition && item.definition !== item.translation && <Field label={t("definition")}>{item.definition}</Field>}
        {item.example_en && (
          <Field label={t("example")}>
            <span className="m-prose">{item.example_en}</span>
            {item.example_translation && <span className="m-muted" style={{ display: "block" }}>{item.example_translation}</span>}
          </Field>
        )}
        {!!item.collocations?.length && <Field label={t("collocations")}><span className="m-chips">{item.collocations.map((c) => <span className="m-chip" key={c}>{c}</span>)}</span></Field>}
        {!!item.topics?.length && <Field label={t("topic")}>{item.topics.join(", ")}</Field>}
        {card && <Field label={t("next_review")}>{formatDate(card.due_at, lang)} ({t(`state_${card.state}`)})</Field>}

        {!card && onAdded !== undefined && (
          <button className="m-btn m-btn--primary" disabled={busy || added} onClick={add}>
            <Icon name={added ? "check" : "plus"} size={18} />{added ? t("added") : t("add_to_vocab")}
          </button>
        )}
        {onAsk && <button className="m-btn" onClick={onAsk}><Icon name="spark" size={18} />{t("ask_assistant")}</button>}
      </div>
    </Sheet>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><p className="m-muted">{label}</p><div className="m-break">{children}</div></div>;
}
