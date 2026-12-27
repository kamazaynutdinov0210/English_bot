import { useLang } from "../../i18n/context";
import type { Achievement } from "../../lib/data";
import { Art, Hex, type ArtName } from "./art";
import { hue } from "./ui";

/* in display order */
const LOOK: Record<string, [ArtName, string]> = {
  first_steps: ["star", "#f2a53c"], streak_3: ["flame", "#d13a6b"], reader: ["reading", "#3b8bff"], streak_30: ["crown", "#f2a53c"], first_word: ["seal", "#1f9fdc"],
  streak_7: ["bolt", "#f2a53c"], words_10: ["cards", "#1fb98a"], words_100: ["trophy", "#a06dfe"], writer: ["writing", "#ee5ba3"],
};
const place = (slug: string) => (Object.keys(LOOK).indexOf(slug) + 1) || 99;

/** Earned badges first. With `limit` it is one row of medals; without it every badge says what it is for. */
export function Badges({ items, limit }: { items: Achievement[]; limit?: number }) {
  const { t } = useLang();
  const sorted = [...items].sort((a, b) => Number(b.earned) - Number(a.earned) || place(a.slug) - place(b.slug)).slice(0, limit);
  return (
    <ul className={"m-badges" + (limit ? " m-badges--row" : "")}>
      {sorted.map((a, i) => {
        const [art, color] = LOOK[a.slug] ?? [null, "#8b6bff"];
        return (
          <li key={a.slug} className={"m-badge" + (a.earned ? " is-earned" : "")} style={{ ...hue(color), animationDelay: `${i * 70}ms` }} title={a.title}>
            <Hex>{art ? <Art name={art} size={limit ? 34 : 42} /> : <em aria-hidden="true">{a.icon ?? "🏆"}</em>}</Hex>
            <strong className={limit ? "sr-only" : undefined}>{a.title}</strong>
            {!limit && a.description && <span className="m-muted">{a.description}</span>}
            <span className="sr-only">{a.earned ? t("earned") : t("locked")}</span>
          </li>
        );
      })}
    </ul>
  );
}
