/* AI tutor chat. Every reply comes from the server's configured model; when none is configured it says so.
 * The conversation lives in memory only: it survives moving between screens, not closing the app. */
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, ApiError } from "../api/client";
import { useLang } from "../i18n/context";
import type { Key } from "../i18n";
import { useAsync } from "../components/ui";
import { RobotSays } from "../components/ma/art";
import { Icon } from "../components/ma/icons";
import { useRewards } from "../components/ma/rewards";
import { ErrorBox, PageHead, Skeleton } from "../components/ma/ui";
import { fill } from "../lib/data";
import type { Nav } from "../App";

export interface AssistantContext { kind: "grammar" | "lesson" | "reading" | "word" | "writing"; title?: string; text?: string; }
interface Message { role: "user" | "assistant"; content: string; }

const SUGGESTIONS: Record<AssistantContext["kind"] | "general", Key[]> = {
  general: ["ask_s_grammar", "ask_s_correct", "ask_s_phrase", "ask_s_talk"],
  grammar: ["ask_s_grammar", "ask_s_articles", "ask_s_correct"],
  lesson: ["ask_s_main_point", "ask_s_examples", "ask_s_quiz_me"],
  reading: ["ask_s_summary", "ask_s_hard_words", "ask_s_quiz_me"],
  word: ["ask_s_word_use", "ask_s_word_partners", "ask_s_word_similar"],
  writing: ["ask_s_why_wrong", "ask_s_phrase"],
};

let thread: Message[] = [];

export function Assistant({ context, nav }: { context?: AssistantContext; nav: Nav }) {
  const { t } = useLang();
  const { toast } = useRewards();
  const caps = useAsync<{ available: boolean }>(() => api("/assistant/capabilities"), []);
  const [messages, setMessages] = useState<Message[]>(thread);
  const [ctx, setCtx] = useState(context);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const available = caps.data?.available === true;

  useEffect(() => { thread = messages; }, [messages]);
  useEffect(() => { if (messages.length) end.current?.scrollIntoView({ block: "end" }); }, [messages, busy, error]);

  async function ask(history: Message[]) {
    setMessages(history); setBusy(true); setError(null);
    try {
      const { reply } = await api<{ reply: string }>("/assistant/chat", {
        method: "POST",
        body: {
          messages: history.slice(-12).map((m) => ({ ...m, content: m.content.slice(0, 4000) })),
          context: ctx ? { kind: ctx.kind, title: (ctx.title ?? "").slice(0, 200), text: (ctx.text ?? "").slice(0, 6000) } : undefined,
        },
      });
      const next: Message[] = [...history, { role: "assistant", content: reply }];
      thread = next; // keep the answer even if the learner has already left the screen
      setMessages(next);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 429 ? t("assistant_limit") : t("assistant_failed"));
    } finally { setBusy(false); }
  }

  function send(value = text) {
    const content = value.trim();
    if (!content || busy || !available) return;
    setText("");
    void ask([...messages, { role: "user", content }]);
  }

  async function copy(content: string) {
    try { await navigator.clipboard.writeText(content); toast(t("copied")); }
    catch { toast(t("copy_failed"), "error"); }
  }

  return (
    <div className="m-stack">
      <PageHead title={t("assistant_title")} onBack={nav.back}
        right={messages.length > 0 && <button className="m-btn m-btn--ghost m-btn--sm" disabled={busy} onClick={() => { setMessages([]); setError(null); }}>{t("clear_chat")}</button>} />

      {caps.loading && <Skeleton rows={2} />}
      {caps.error && <ErrorBox msg={caps.error} onRetry={caps.reload} />}

      {caps.data && !available && (
        <div className="m-panel m-stack m-stack--tight">
          <h2 className="m-h2">{t("assistant_off_title")}</h2>
          <p className="m-sub">{t("assistant_off_body")}</p>
          <button className="m-btn" onClick={() => nav.go({ name: "grammar" })}>{t("cat_grammar")}</button>
          <button className="m-btn" onClick={() => nav.go({ name: "writing" })}>{t("writing_title")}</button>
        </div>
      )}

      {available && (
        <>
          <p className="m-muted">{t("assistant_disclaimer")}</p>
          {ctx && (
            <div className="m-row-flex m-note">
              <span className="m-grow m-break">{ctx.title ? fill(t("asking_about"), { title: ctx.title }) : t("cat_grammar")}</span>
              <button className="m-iconbtn" aria-label={t("remove_context")} onClick={() => setCtx(undefined)}><Icon name="x" size={16} /></button>
            </div>
          )}
        </>
      )}

      <div className="m-chat" role="log" aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={`m-msg m-msg--${m.role === "user" ? "user" : "bot"}`}>
            <span className="sr-only">{m.role === "user" ? t("you") : t("assistant_title")}: </span>
            {m.content}
            {m.role === "assistant" && (
              <button className="m-msg-copy" onClick={() => copy(m.content)}><Icon name="copy" size={14} />{t("copy")}</button>
            )}
          </div>
        ))}
        {busy && <div className="m-msg m-msg--bot"><span className="m-typing" aria-label={t("assistant_typing")}><i /><i /><i /></span></div>}
        {error && (
          <div className="m-note m-note--bad m-row-flex">
            <span className="m-grow">{error}</span>
            <button className="m-btn m-btn--sm" onClick={() => ask(messages)}><Icon name="replay" size={16} />{t("retry")}</button>
          </div>
        )}
        {available && !busy && messages.length === 0 && <RobotSays>{t("assistant_tagline")}</RobotSays>}
        {available && !busy && messages.length === 0 && (
          <div className="m-chips" style={{ flexWrap: "wrap" }}>
            {SUGGESTIONS[ctx?.kind ?? "general"].map((k) => {
              const q = fill(t(k), { word: ctx?.title ?? "" });
              return <button key={k} className="m-chip m-chip--wrap" onClick={() => send(q)}>{q}</button>;
            })}
          </div>
        )}
        <div ref={end} />
      </div>

      {/* portalled: position: fixed breaks inside the animated (transformed) screen */}
      {caps.data && createPortal(
        <div className="m-composer">
          <form onSubmit={(e) => { e.preventDefault(); send(); }}>
            <textarea className="m-input" rows={1} maxLength={4000} value={text} disabled={!available}
              aria-label={t("assistant_placeholder")} placeholder={available ? t("assistant_placeholder") : t("assistant_off_title")}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
            <button className="m-btn m-btn--primary" type="submit" disabled={!available || busy || !text.trim()} aria-label={t("send")}><Icon name="send" size={18} /></button>
          </form>
        </div>,
        document.querySelector(".ma") ?? document.body, // fixed: keep it outside the animated screen
      )}
    </div>
  );
}
