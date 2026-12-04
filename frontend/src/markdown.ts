/** Tiny, XSS-safe markdown subset: fenced code, paragraphs, inline code and bold. Tolerates a half-streamed fence. */
export type Block = { type: "code"; lang: string; text: string } | { type: "p"; text: string };
export type TokKind = "kw" | "str" | "com" | "num" | "txt";
export interface Tok { kind: TokKind; text: string }

export function parseMarkdown(src: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  let code: { lang: string; lines: string[] } | null = null;
  const flush = () => { if (para.length) blocks.push({ type: "p", text: para.join("\n") }); para = []; };
  for (const line of src.split("\n")) {
    const fence = /^```(\w*)\s*$/.exec(line);
    if (code) {
      if (fence) { blocks.push({ type: "code", lang: code.lang, text: code.lines.join("\n") }); code = null; } else code.lines.push(line);
    } else if (fence) { flush(); code = { lang: fence[1], lines: [] }; }
    else if (line.trim() === "") flush();
    else para.push(line);
  }
  if (code) blocks.push({ type: "code", lang: code.lang, text: code.lines.join("\n") }); // still streaming
  flush();
  return blocks;
}

const KEYWORDS = "if else elif for foreach while return func function def class extends var let const new null true false void int float bool string public private static override using namespace import from match await async switch case break continue this self signal enum struct auto";
const TOKEN = new RegExp(`(\\/\\/.*|#.*)|("(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*')|\\b(\\d+\\.?\\d*f?)\\b|\\b(${KEYWORDS.split(" ").join("|")})\\b`, "g");

/** Split code into coloured tokens (one pass; good enough for C#, GDScript, C++ and JS). */
export function highlight(code: string): Tok[] {
  const out: Tok[] = [];
  let last = 0;
  for (const m of code.matchAll(TOKEN)) {
    if (m.index > last) out.push({ kind: "txt", text: code.slice(last, m.index) });
    out.push({ kind: m[1] ? "com" : m[2] ? "str" : m[3] ? "num" : "kw", text: m[0] });
    last = m.index + m[0].length;
  }
  if (last < code.length) out.push({ kind: "txt", text: code.slice(last) });
  return out;
}

export function inlineParts(text: string): { kind: "text" | "code" | "bold"; text: string }[] {
  return text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/).filter(Boolean).map((p) =>
    p.startsWith("`") ? { kind: "code" as const, text: p.slice(1, -1) }
    : p.startsWith("**") ? { kind: "bold" as const, text: p.slice(2, -2) } : { kind: "text" as const, text: p });
}
