import { useLang } from "../../i18n/context";
import type { Achievement } from "../../lib/data";

export function Badges({ items }: { items: Achievement[] }) {
  const { t } = useLang();
  // earned first
  const sorted = [...items].sort((a, b) => Number(b.earned) - Number(a.earned));
  return (
    <ul className="m-badges">
      {sorted.map((a) => (
        <li key={a.slug} className={"m-badge" + (a.earned ? " is-earned" : "")} title={a.description ?? a.title}>
          <span className="m-medal" aria-hidden="true"><em style={{ fontStyle: "normal" }}>{a.icon ?? "🏆"}</em></span>
          <span>{a.title}</span>
          <span className="sr-only">{a.earned ? t("earned") : t("locked")}. {a.description}</span>
        </li>
      ))}
    </ul>
  );
}
