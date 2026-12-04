import { useEffect, useState } from "react";
import { api, isAbort, type QuestSummary } from "./api";
import { Empty, ErrorBanner, Spinner } from "./ui";

export default function Library() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [trash, setTrash] = useState(false);
  const [items, setItems] = useState<QuestSummary[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => { const t = setTimeout(() => setTerm(q), 300); return () => clearTimeout(t); }, [q]);

  async function load(offset: number, signal?: AbortSignal) {
    setLoading(true);
    setError(null);
    try {
      const page = await api.listQuests({ q: term, offset, deleted: trash }, signal);
      setItems((prev) => (offset ? [...prev, ...page.items] : page.items));
      setNext(page.next_offset);
      setTotal(page.total);
    } catch (e) { if (!isAbort(e)) setError(e); } finally { setLoading(false); }
  }
  useEffect(() => { const ac = new AbortController(); void load(0, ac.signal); return () => ac.abort(); }, [term, trash]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section aria-labelledby="lib-h">
      <h2 id="lib-h">{trash ? "Trash" : "Quest library"}</h2>
      <div className="row">
        <div><label htmlFor="search">Search title or theme</label><input id="search" type="search" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <button type="button" className="btn ghost" aria-pressed={trash} onClick={() => setTrash(!trash)}>{trash ? "Back to library" : "Show trash"}</button>
      </div>
      <ErrorBanner error={error} />
      {error != null && <button type="button" className="btn ghost" onClick={() => void load(0)}>Try again</button>}
      <p className="meta" aria-live="polite">{loading ? "" : `${total} ${total === 1 ? "quest" : "quests"}`}</p>
      {!loading && !error && items.length === 0 && (
        <Empty>{term ? "No quests match your search." : trash ? "The trash is empty." : <>No quests yet. <a href="#/forge">Forge your first quest</a>.</>}</Empty>
      )}
      <ul className="list">
        {items.map((x) => (
          <li key={x.id}><a href={`#/library/${x.id}`}><strong>{x.title}</strong><div className="meta">Level {x.level} · {x.theme} · v{x.version}</div></a></li>
        ))}
      </ul>
      {loading && <Spinner label="Loading quests…" />}
      {next !== null && !loading && <button type="button" className="btn ghost" onClick={() => void load(next)}>Load more</button>}
    </section>
  );
}
