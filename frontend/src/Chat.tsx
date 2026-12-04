import { type FormEvent, useEffect, useRef, useState } from "react";
import { ApiError, ENGINES, api, isAbort, type ChatMessage } from "./api";
import Markdown from "./Markdown";
import { Empty, ErrorBanner } from "./ui";

const KEY = "qf.session";
const stored = () => { try { return Number(localStorage.getItem(KEY)) || null; } catch { return null; } };
const remember = (id: number | null) => { try { id ? localStorage.setItem(KEY, String(id)) : localStorage.removeItem(KEY); } catch { /* storage unavailable */ } };

export default function Chat() {
  const [sid, setSid] = useState<number | null>(stored);
  const [msgs, setMsgs] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [engine, setEngine] = useState<string>(ENGINES[0]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (sid) api.sessionMessages(sid).then(setMsgs, () => { remember(null); setSid(null); });
    return () => abort.current?.abort();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => end.current?.scrollIntoView?.({ block: "end" }), [msgs]);

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setInput(""); setError(null); setBusy(true);
    const ac = (abort.current = new AbortController());
    try {
      let id = sid;
      if (!id) { id = (await api.createSession(engine)).id; setSid(id); remember(id); }
      setMsgs((m) => [...m, { role: "user", content: text }, { role: "assistant", content: "" }]);
      await api.streamMessage(id, text, (ev) => {
        if (ev.event === "token") setMsgs((m) => m.map((x, i) => i === m.length - 1 ? { ...x, content: x.content + String(ev.data) } : x));
        if (ev.event === "error") setError(new ApiError(0, "stream_error", String(ev.data)));
      }, ac.signal);
    } catch (err) { if (!isAbort(err)) setError(err); } finally { setBusy(false); }
  }
  const fresh = () => { abort.current?.abort(); remember(null); setSid(null); setMsgs([]); setError(null); };

  return (
    <section aria-labelledby="chat-h">
      <h2 id="chat-h">Code assistant</h2>
      <div className="row">
        <div><label htmlFor="ceng">Engine{sid ? " (fixed for this chat)" : ""}</label>
          <select id="ceng" value={engine} disabled={!!sid} onChange={(e) => setEngine(e.target.value)}>{ENGINES.map((x) => <option key={x}>{x}</option>)}</select></div>
        <button type="button" className="btn ghost" onClick={fresh}>New chat</button>
      </div>
      <div role="log" aria-live="polite" aria-label="Conversation" style={{ margin: "1rem 0" }}>
        {msgs.length === 0 && <Empty>Ask for gameplay code, e.g. “coyote-time jump with a 0.1s grace window”.</Empty>}
        {msgs.map((m, i) => <div key={i} className={`msg ${m.role}`}>{m.role === "user" ? m.content : m.content ? <Markdown text={m.content} /> : "…"}</div>)}
        <div ref={end} />
      </div>
      <ErrorBanner error={error} />
      <form onSubmit={send}>
        <label htmlFor="msg">Your question (Ctrl+Enter to send)</label>
        <textarea id="msg" rows={3} maxLength={8000} value={input} onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) e.currentTarget.form?.requestSubmit(); }} />
        <p className="row"><button className="btn" disabled={busy || !input.trim()}>Send</button>
          {busy && <button type="button" className="btn ghost" onClick={() => abort.current?.abort()}>Stop</button>}</p>
      </form>
    </section>
  );
}
