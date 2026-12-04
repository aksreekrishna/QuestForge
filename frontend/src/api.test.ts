import { describe, expect, it } from "vitest";
import { parseSSE } from "./api";
import { highlight, inlineParts, parseMarkdown } from "./markdown";

describe("parseSSE", () => {
  it("parses complete events and keeps the partial rest", () => {
    const { events, rest } = parseSSE('event: token\ndata: "Hel"\n\nevent: token\ndata: "lo"\n\nevent: do');
    expect(events).toEqual([{ event: "token", data: "Hel" }, { event: "token", data: "lo" }]);
    expect(rest).toBe("event: do");
  });
  it("survives bad JSON and unknown frames", () => {
    expect(parseSSE("event: x\ndata: {oops\n\n: comment\n\n").events).toEqual([{ event: "x", data: "" }]);
  });
  it("parses usage objects", () => {
    expect(parseSSE('event: usage\ndata: {"input_tokens":5}\n\n').events[0].data).toEqual({ input_tokens: 5 });
  });
});

describe("markdown", () => {
  it("splits paragraphs and fenced code", () => {
    expect(parseMarkdown("Hi\nthere\n\n```gdscript\nvar x = 1\n```\nBye")).toEqual([
      { type: "p", text: "Hi\nthere" }, { type: "code", lang: "gdscript", text: "var x = 1" }, { type: "p", text: "Bye" }]);
  });
  it("renders an unterminated fence while streaming", () => {
    expect(parseMarkdown("```cs\nint a;")).toEqual([{ type: "code", lang: "cs", text: "int a;" }]);
  });
  it("never produces HTML, only data", () => {
    expect(parseMarkdown("<script>alert(1)</script>")).toEqual([{ type: "p", text: "<script>alert(1)</script>" }]);
  });
  it("highlights keywords, strings, comments, numbers", () => {
    const kinds = highlight('if x == 10: # hi\n  print("a")').map((t) => t.kind);
    expect(kinds).toEqual(expect.arrayContaining(["kw", "num", "com", "str"]));
    expect(highlight("a b").map((t) => t.text).join("")).toBe("a b"); // lossless
  });
  it("parses inline code and bold", () => {
    expect(inlineParts("use `x` and **y**").map((p) => p.kind)).toEqual(["text", "code", "text", "bold"]);
  });
});
