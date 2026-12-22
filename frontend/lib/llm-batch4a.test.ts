import { afterEach, describe, expect, it, vi } from "vitest";
import { callInterviewLLM } from "./llm";

const originalFetch = global.fetch;

afterEach(() => {
  global.fetch = originalFetch;
  delete process.env.GROQ_API_KEY;
  delete process.env.GEMINI_API_KEY;
  delete process.env.OPENROUTER_API_KEY;
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("Batch 4A frontend LLM reliability R21-R23", () => {
  it("R21 respects total provider-chain deadline (no extra provider call after budget)", async () => {
    process.env.GROQ_API_KEY = "g1";
    process.env.GEMINI_API_KEY = "g2";
    process.env.OPENROUTER_API_KEY = "o1";
    const calls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      calls.push(String(url));
      throw new DOMException("Timeout", "TimeoutError");
    }) as any;
    // Exhaust deadline after the first provider check.
    let n = 0;
    const base = Date.now();
    vi.spyOn(Date, "now").mockImplementation(() => {
      n += 1;
      return n <= 2 ? base : base + 31_000;
    });
    await expect(callInterviewLLM("sys", "user")).rejects.toThrow(/No interview LLM provider/);
    expect(calls.length).toBeLessThanOrEqual(1); // budget exhausted before second provider
  });

  it("R22 recovers to next provider after 429 and returns usable response", async () => {
    process.env.GROQ_API_KEY = "g1";
    process.env.OPENROUTER_API_KEY = "o1";
    const calls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      calls.push(String(url));
      if (String(url).includes("groq")) {
        return new Response("rate limited", { status: 429, headers: { "retry-after": "0" } });
      }
      return new Response(JSON.stringify({ choices: [{ message: { content: "Recovered answer." } }] }), { status: 200 });
    }) as any;
    const res = await callInterviewLLM("sys", "user");
    expect(res.provider).toBe("openrouter");
    expect(res.text).toContain("Recovered");
    expect(calls.length).toBe(2);
  });

  it("R23 all providers unavailable terminates deterministically", async () => {
    process.env.GROQ_API_KEY = "g1";
    process.env.GEMINI_API_KEY = "g2";
    let n = 0;
    global.fetch = vi.fn(async () => { n++; return new Response("bad", { status: 503 }); }) as any;
    await expect(callInterviewLLM("sys", "user")).rejects.toThrow(/No interview LLM provider/);
    expect(n).toBe(2); // one attempt per provider, no retry nesting
  });
});
