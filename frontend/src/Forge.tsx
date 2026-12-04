import { type FormEvent, useRef, useState } from "react";
import { ApiError, api, isAbort } from "./api";
import { ErrorBanner, Spinner } from "./ui";

const sleep = (ms: number, signal: AbortSignal) => new Promise<void>((ok, no) => {
  const t = setTimeout(ok, ms);
  signal.addEventListener("abort", () => { clearTimeout(t); no(new DOMException("Aborted", "AbortError")); }, { once: true });
});

export const pollMs = { value: 1000 }; // exposed so tests can poll fast

export default function Forge() {
  const [theme, setTheme] = useState("");
  const [level, setLevel] = useState(10);
  const [tone, setTone] = useState("mysterious");
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const abort = useRef<AbortController | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setWorking(true);
    const ac = (abort.current = new AbortController());
    try {
      let job = await api.submitJob({ theme, level, tone }, ac.signal);
      while (job.status === "queued" || job.status === "running") {
        await sleep(pollMs.value, ac.signal);
        job = await api.getJob(job.id, ac.signal);
      }
      if (job.status === "failed" || !job.result) throw new ApiError(502, job.error?.code ?? "failed", job.error?.message ?? "Generation failed.");
      location.hash = `#/library/${job.result.id}`;
    } catch (err) {
      if (!isAbort(err)) setError(err);
    } finally {
      setWorking(false);
    }
  }

  return (
    <form onSubmit={submit} aria-labelledby="forge-h">
      <h2 id="forge-h">Forge a quest</h2>
      <p className="meta">Describe a theme. QuestForge drafts objectives, branches and rewards you can edit.</p>
      <label htmlFor="theme">Theme</label>
      <input id="theme" required minLength={2} maxLength={300} value={theme} onChange={(e) => setTheme(e.target.value)} placeholder="smugglers in a drowned city" />
      <div className="row">
        <div><label htmlFor="level">Player level (1-60)</label><input id="level" type="number" min={1} max={60} value={level} onChange={(e) => setLevel(Number(e.target.value))} /></div>
        <div><label htmlFor="tone">Tone</label><select id="tone" value={tone} onChange={(e) => setTone(e.target.value)}>{["mysterious", "grim", "comic", "heroic"].map((t) => <option key={t}>{t}</option>)}</select></div>
      </div>
      <ErrorBanner error={error} />
      <p className="row">
        <button className="btn" disabled={working || theme.trim().length < 2}>Forge quest</button>
        {working && <button type="button" className="btn ghost" onClick={() => abort.current?.abort()}>Stop waiting</button>}
      </p>
      {working && <Spinner label="Forging your quest. This can take a few seconds…" />}
    </form>
  );
}
