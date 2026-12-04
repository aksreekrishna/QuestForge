import { useState } from "react";
import { highlight, inlineParts, parseMarkdown } from "./markdown";

function Code({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard.writeText(text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }, () => undefined);
  return (
    <div className="code">
      <button type="button" className="btn ghost sm" onClick={copy}>{copied ? "Copied" : "Copy"}</button>
      <pre tabIndex={0}><code>{highlight(text).map((t, i) => <span key={i} className={t.kind === "txt" ? undefined : t.kind}>{t.text}</span>)}</code></pre>
    </div>
  );
}

export default function Markdown({ text }: { text: string }) {
  return <>{parseMarkdown(text).map((b, i) => b.type === "code" ? <Code key={i} text={b.text} /> : (
    <p key={i}>{inlineParts(b.text).map((p, j) => p.kind === "code" ? <code key={j} className="inline">{p.text}</code> : p.kind === "bold" ? <strong key={j}>{p.text}</strong> : p.text)}</p>
  ))}</>;
}
