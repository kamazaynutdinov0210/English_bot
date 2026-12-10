import { useEffect, useState, type ReactNode } from "react";
import { useLang } from "../i18n/context";

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setLoading(true); setError(null);
    fn().then((d) => { if (!cancelled) { setData(d); setLoading(false); } })
      .catch((e) => { if (!cancelled) { setError((e as Error).message); setLoading(false); } });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);
  return { data, error, loading, reload: () => setNonce((n) => n + 1), setData };
}

export function Spinner() { const { t } = useLang(); return <div className="spinner">{t("loading")}</div>; }
export function Empty({ msg }: { msg?: string }) { const { t } = useLang(); return <div className="empty">{msg ?? t("empty")}</div>; }
export function ErrorView({ msg, onRetry }: { msg: string; onRetry?: () => void }) {
  const { t } = useLang();
  return <div className="card error"><p>{t("error_generic")}</p><p className="hint">{msg}</p>{onRetry && <button className="secondary" onClick={onRetry}>{t("retry")}</button>}</div>;
}
export function Card({ children, className }: { children: ReactNode; className?: string }) { return <div className={"card" + (className ? ` ${className}` : "")}>{children}</div>; }

export function ProgressBar({ value, max }: { value: number; max: number }) {
  const pct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return <div className="progress" role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}><div style={{ width: `${pct}%` }} /></div>;
}

export function AsyncView<T>({ state, children, empty }: { state: ReturnType<typeof useAsync<T>>; children: (d: T) => ReactNode; empty?: ReactNode }) {
  if (state.loading) return <Spinner />;
  if (state.error) return <ErrorView msg={state.error} onRetry={state.reload} />;
  if (state.data == null) return empty ?? <Empty />;
  return <>{children(state.data)}</>;
}
