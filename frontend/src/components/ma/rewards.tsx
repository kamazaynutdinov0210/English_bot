/* Toasts + rewards. XP, goal and badge messages come from comparing real server values before and after. */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api } from "../../api/client";
import { useLang } from "../../i18n/context";
import { haptic } from "../../telegram/webapp";
import { fill, type Achievements, type TodayData } from "../../lib/data";
import { Art, type ArtName } from "./art";
import { Icon } from "./icons";

type Kind = "info" | "xp" | "goal" | "badge" | "error";
interface Toast { id: number; kind: Kind; text: string; }
interface Ctx { toast: (text: string, kind?: Kind) => void; checkRewards: () => Promise<void>; }

const RewardsContext = createContext<Ctx>({ toast: () => {}, checkRewards: async () => {} });
export const useRewards = () => useContext(RewardsContext);

const ICONS: Record<Exclude<Kind, "error">, ArtName> = { info: "good", xp: "coin", goal: "target", badge: "trophy" };

interface Snapshot { date: string; xp: number; goalMet: boolean; earned: Set<string>; }

async function snapshot() {
  const [today, ach] = await Promise.all([api<TodayData>("/progress/today"), api<Achievements>("/progress/achievements")]);
  return { today, ach };
}

export function RewardsProvider({ children, onChange }: { children: ReactNode; onChange: () => Promise<unknown> }) {
  const { t } = useLang();
  const [toasts, setToasts] = useState<Toast[]>([]);
  const last = useRef<Snapshot | null>(null);
  const nextId = useRef(0);

  const toast = useCallback((text: string, kind: Kind = "info") => {
    const id = ++nextId.current;
    setToasts((list) => [...list.slice(-2), { id, kind, text }]);
    window.setTimeout(() => setToasts((list) => list.filter((x) => x.id !== id)), 3200);
  }, []);

  const store = (today: TodayData, ach: Achievements) => {
    last.current = { date: today.local_date, xp: today.total_xp, goalMet: today.goal_met, earned: new Set(ach.all.filter((a) => a.earned).map((a) => a.slug)) };
  };

  useEffect(() => { snapshot().then(({ today, ach }) => store(today, ach)).catch(() => {}); }, []);

  const checkRewards = useCallback(async () => {
    try {
      const prev = last.current;
      const { today, ach } = await snapshot();
      store(today, ach);
      if (prev) {
        const gained = today.total_xp - prev.xp;
        if (gained > 0) { toast(fill(t("xp_gained"), { n: gained }), "xp"); }
        if (today.goal_met && (!prev.goalMet || prev.date !== today.local_date)) { toast(t("goal_complete"), "goal"); haptic("success"); }
        for (const a of ach.all) if (a.earned && !prev.earned.has(a.slug)) toast(fill(t("badge_earned"), { title: a.title }), "badge");
      }
      await onChange();
    } catch { /* rewards are cosmetic: never block the lesson */ }
  }, [onChange, t, toast]);

  const value = useMemo(() => ({ toast, checkRewards }), [toast, checkRewards]);

  return (
    <RewardsContext.Provider value={value}>
      {children}
      <div className="m-toasts" role="status" aria-live="polite">
        {toasts.map((x) => <div key={x.id} className={`m-toast m-toast--${x.kind}`}>{x.kind === "error" ? <Icon name="x" /> : <Art name={ICONS[x.kind]} size={30} />}{x.text}</div>)}
      </div>
    </RewardsContext.Provider>
  );
}
