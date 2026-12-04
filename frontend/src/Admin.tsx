import { useCallback, useEffect, useState } from "react";
import { api, isAbort, type AdminStats, type WindowSummary } from "./api";
import { ErrorBanner, Spinner } from "./ui";

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;
const Stat = ({ label, value }: { label: string; value: string | number }) => <div className="stat"><b>{value}</b>{label}</div>;
const Window = ({ title, w }: { title: string; w: WindowSummary }) => (
  <section aria-label={title}>
    <h3>{title} (last {Math.round(w.window_s / 60)} min)</h3>
    <div className="grid"><Stat label="Requests" value={w.count} /><Stat label="Error rate" value={pct(w.error_rate)} /><Stat label="Median time" value={`${w.p50_ms} ms`} /><Stat label="Slowest 5%" value={`${w.p95_ms} ms`} /></div>
  </section>
);

export default function Admin() {
  const [s, setS] = useState<AdminStats | null>(null);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(async (signal?: AbortSignal) => {
    setError(null);
    try { setS(await api.adminStats(signal)); } catch (e) { if (!isAbort(e)) setError(e); }
  }, []);
  useEffect(() => { const ac = new AbortController(); void load(ac.signal); return () => ac.abort(); }, [load]);

  return (
    <section aria-labelledby="admin-h">
      <h2 id="admin-h">Operations</h2>
      <p className="row"><button className="btn ghost" onClick={() => void load()}>Refresh</button>
        {s && <span className="meta fit" role="status">Updated {new Date(s.generated_at).toLocaleTimeString()} · {s.mode} mode · up {Math.round(s.uptime_s / 60)} min</span>}</p>
      <ErrorBanner error={error} />
      {!s && !error && <Spinner label="Loading statistics…" />}
      {s && <>
        <h3>Data</h3>
        <div className="grid">{Object.entries(s.counts).map(([k, v]) => <Stat key={k} label={k.replace(/_/g, " ")} value={v} />)}</div>
        <h3>Background jobs</h3>
        <div className="grid">{Object.entries(s.jobs).map(([k, v]) => <Stat key={k} label={k} value={v} />)}</div>
        <Window title="Web requests" w={s.http} />
        <Window title="AI calls" w={s.llm} />
        <h3>AI usage since start</h3>
        {Object.keys(s.llm_usage).length === 0 ? <p className="meta">No AI calls yet.</p> : (
          <div className="table-wrap"><table>
            <caption className="meta">Totals per task. Cost shows only when prices are configured.</caption>
            <thead><tr>{["Task", "Calls", "Input tokens", "Output tokens", "Cache reads", "Cost (USD)"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>{Object.entries(s.llm_usage).map(([task, u]) => (
              <tr key={task}><th scope="row">{task}</th><td>{u.requests}</td><td>{u.input_tokens}</td><td>{u.output_tokens}</td><td>{u.cache_read_tokens}</td><td>{u.cost_usd ? u.cost_usd.toFixed(4) : "n/a"}</td></tr>))}</tbody>
          </table></div>)}
      </>}
    </section>
  );
}
