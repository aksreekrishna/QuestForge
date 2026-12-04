import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, ENGINES, OBJECTIVE_TYPES, api, isAbort, type ObjectiveType, type Quest, type QuestOut, type VersionOut } from "./api";
import Markdown from "./Markdown";
import { Empty, ErrorBanner, Spinner } from "./ui";

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export default function QuestEditor({ id }: { id: number }) {
  const [saved, setSaved] = useState<QuestOut | null>(null);
  const [draft, setDraft] = useState<Quest | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [versions, setVersions] = useState<VersionOut[] | null>(null);
  const [engine, setEngine] = useState<string>(ENGINES[0]);
  const [code, setCode] = useState("");
  const [coding, setCoding] = useState(false);
  const codeAbort = useRef<AbortController | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    setError(null);
    try { const q = await api.getQuest(id, signal); setSaved(q); setDraft(q.quest); } catch (e) { if (!isAbort(e)) setError(e); }
  }, [id]);
  useEffect(() => { const ac = new AbortController(); void load(ac.signal); return () => { ac.abort(); codeAbort.current?.abort(); }; }, [load]);

  if (!draft || !saved) return error ? <><ErrorBanner error={error} /><a href="#/library">Back to library</a></> : <Spinner label="Loading quest…" />;
  const dirty = !same(draft, saved.quest);
  const set = (patch: Partial<Quest>) => { setNotice(""); setDraft({ ...draft, ...patch }); };

  async function act(fn: () => Promise<void>) {
    setBusy(true); setError(null); setNotice("");
    try { await fn(); } catch (e) { setError(e); } finally { setBusy(false); }
  }
  const save = () => act(async () => { await api.updateQuest(id, draft!, saved.version); await load(); setNotice("Saved as a new version."); });
  const remove = () => act(async () => { await api.deleteQuest(id); location.hash = "#/library"; });
  const restore = () => act(async () => { await api.restoreQuest(id); await load(); setNotice("Restored from trash."); });
  const showVersions = () => act(async () => setVersions(await api.versions(id)));
  const revert = (v: number) => act(async () => { await api.revert(id, v); setVersions(null); await load(); setNotice(`Reverted to version ${v}.`); });
  async function generate() {
    setCode(""); setError(null); setCoding(true);
    const ac = (codeAbort.current = new AbortController());
    try {
      await api.streamCode(id, engine, (e) => {
        if (e.event === "token") setCode((c) => c + String(e.data));
        if (e.event === "error") setError(new ApiError(0, "stream_error", String(e.data)));
      }, ac.signal);
    } catch (e) { if (!isAbort(e)) setError(e); } finally { setCoding(false); }
  }
  const nextId = () => `o${Math.max(0, ...draft.objectives.map((o) => Number(o.id.slice(1)) || 0)) + 1}`;
  const conflict = error instanceof Error && "code" in error && (error as { code: string }).code === "version_conflict";

  return (
    <article aria-labelledby="q-h">
      <p><a href="#/library">← Library</a></p>
      <h2 id="q-h">{saved.quest.title}</h2>
      <p className="meta">Version {saved.version}{saved.deleted && " · in trash"}</p>
      <ErrorBanner error={error} />
      {conflict && <button className="btn ghost" onClick={() => void load()}>Reload latest (discards your edits)</button>}
      <p role="status">{notice}</p>
      <fieldset className="card" disabled={busy || saved.deleted} style={{ border: "2px solid var(--ink)" }}>
        <legend>Edit quest</legend>
        <label htmlFor="title">Title</label><input id="title" maxLength={120} value={draft.title} onChange={(e) => set({ title: e.target.value })} />
        <label htmlFor="hook">Hook</label><textarea id="hook" rows={2} maxLength={400} value={draft.hook} onChange={(e) => set({ hook: e.target.value })} />
        <label htmlFor="diff">Difficulty</label>
        <select id="diff" value={draft.difficulty} onChange={(e) => set({ difficulty: Number(e.target.value) })}>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select>
        <h3 style={{ marginTop: "1rem" }}>Objectives</h3>
        {draft.objectives.map((o, i) => (
          <div className="row" key={o.id}>
            <div><label htmlFor={`ot${i}`}>Objective {i + 1}</label><input id={`ot${i}`} maxLength={300} value={o.text} onChange={(e) => set({ objectives: draft.objectives.map((x, j) => j === i ? { ...x, text: e.target.value } : x) })} /></div>
            <div className="fit"><label htmlFor={`oy${i}`}>Type</label><select id={`oy${i}`} value={o.type} onChange={(e) => set({ objectives: draft.objectives.map((x, j) => j === i ? { ...x, type: e.target.value as ObjectiveType } : x) })}>{OBJECTIVE_TYPES.map((t) => <option key={t}>{t}</option>)}</select></div>
            <button type="button" className="btn ghost sm" disabled={draft.objectives.length < 2} aria-label={`Remove objective ${i + 1}`} onClick={() => set({ objectives: draft.objectives.filter((_, j) => j !== i) })}>Remove</button>
          </div>
        ))}
        <button type="button" className="btn ghost sm" disabled={draft.objectives.length >= 12} onClick={() => set({ objectives: [...draft.objectives, { id: nextId(), text: "", type: "explore" }] })}>Add objective</button>
        <h3 style={{ marginTop: "1rem" }}>Branches</h3>
        {draft.branches.map((b, i) => (
          <div className="row" key={i}>
            <div><label htmlFor={`bi${i}`}>If</label><input id={`bi${i}`} maxLength={200} value={b.if} onChange={(e) => set({ branches: draft.branches.map((x, j) => j === i ? { ...x, if: e.target.value } : x) })} /></div>
            <div><label htmlFor={`bt${i}`}>Then</label><input id={`bt${i}`} maxLength={200} value={b.then} onChange={(e) => set({ branches: draft.branches.map((x, j) => j === i ? { ...x, then: e.target.value } : x) })} /></div>
            <button type="button" className="btn ghost sm" aria-label={`Remove branch ${i + 1}`} onClick={() => set({ branches: draft.branches.filter((_, j) => j !== i) })}>Remove</button>
          </div>
        ))}
        <button type="button" className="btn ghost sm" disabled={draft.branches.length >= 8} onClick={() => set({ branches: [...draft.branches, { if: "", then: "" }] })}>Add branch</button>
        <label htmlFor="rw">Rewards (comma separated, up to 6)</label>
        <input id="rw" value={draft.rewards.join(", ")} onChange={(e) => set({ rewards: e.target.value.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 6) })} />
      </fieldset>
      <p className="row">
        {saved.deleted ? <button className="btn" disabled={busy} onClick={() => void restore()}>Restore</button> : <>
          <button className="btn" disabled={!dirty || busy} onClick={() => void save()}>Save changes</button>
          <button className="btn ghost" disabled={!dirty || busy} onClick={() => setDraft(saved.quest)}>Discard</button>
          <button className="btn ghost" disabled={busy} onClick={() => void showVersions()}>History</button>
          <button className="btn ghost" disabled={busy} onClick={() => void remove()}>Move to trash</button></>}
      </p>
      {versions && (
        <section className="card" aria-label="Version history">
          <h3>History</h3>
          {versions.length === 0 ? <Empty>No versions.</Empty> : <ul className="list">{[...versions].reverse().map((v) => (
            <li key={v.version} className="row"><span>v{v.version} · {new Date(v.created_at).toLocaleString()} · {v.quest.title}</span>
              {v.version !== saved.version && <button className="btn ghost sm" onClick={() => void revert(v.version)}>Revert to v{v.version}</button>}</li>))}</ul>}
        </section>
      )}
      {!saved.deleted && (
        <section className="card" aria-label="Generate code">
          <h3>Generate engine code</h3>
          <p className="meta">Uses the last saved version{dirty ? " (you have unsaved edits)" : ""}.</p>
          <div className="row">
            <div><label htmlFor="eng">Engine</label><select id="eng" value={engine} onChange={(e) => setEngine(e.target.value)}>{ENGINES.map((x) => <option key={x}>{x}</option>)}</select></div>
            <button className="btn" disabled={coding} onClick={() => void generate()}>Generate</button>
            {coding && <button className="btn ghost" onClick={() => codeAbort.current?.abort()}>Stop</button>}
          </div>
          <div aria-live="polite">{code ? <Markdown text={code} /> : coding && <Spinner label="Writing code…" />}</div>
        </section>
      )}
    </article>
  );
}
