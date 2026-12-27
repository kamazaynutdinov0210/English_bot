/* Help: how the daily goal, XP and reviews work, and where to ask. */
import { useLang } from "../../i18n/context";
import type { Nav } from "../../App";
import { Icon } from "./icons";
import { Sheet } from "./ui";

export function HelpSheet({ nav, onClose }: { nav: Nav; onClose: () => void }) {
  const { t } = useLang();
  return (
    <Sheet title={t("help")} onClose={onClose}>
      <div className="m-stack">
        {(["goal", "xp", "words", "person"] as const).map((k) => (
          <section key={k}><h3 className="m-h3">{t(`help_${k}_q`)}</h3><p className="m-sub">{t(`help_${k}_a`)}</p></section>
        ))}
        <button className="m-btn m-btn--primary" onClick={() => { onClose(); nav.go({ name: "assistant" }); }}><Icon name="spark" size={18} />{t("ask_assistant")}</button>
      </div>
    </Sheet>
  );
}
