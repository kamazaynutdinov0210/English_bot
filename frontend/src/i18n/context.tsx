import { createContext, useContext, useState, type ReactNode } from "react";
import { t, type Key, type Lang } from "./index";

interface Ctx { lang: Lang; setLang: (l: Lang) => void; t: (k: Key) => string; }

const LangContext = createContext<Ctx>({ lang: "en", setLang: () => {}, t: (k) => t("en", k) });

export function LangProvider({ initial, children }: { initial: Lang; children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(initial);
  return <LangContext.Provider value={{ lang, setLang, t: (k) => t(lang, k) }}>{children}</LangContext.Provider>;
}

export function useLang(): Ctx { return useContext(LangContext); }
