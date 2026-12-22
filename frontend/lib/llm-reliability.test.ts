import { afterEach, describe, expect, it, vi } from "vitest";
import { callInterviewLLM } from "./llm";

const originalFetch = global.fetch;

afterEach(() => {
  global.fetch = originalFetch;
  delete process.env.GROQ_API_KEY;
  delete process.env.GEMINI_API_KEY;
  delete process.env.OPENROUTER_API_KEY;
  vi.restoreAllMocks();
});

describe("frontend llm reliability (E17/E18 cross-runtime)", () => {
  it("tries next provider on non-ok/empty and returns first usable response", async () => {
    process.env.GROQ_API_KEY = "g1";
    process.env.OPENROUTER_API_KEY = "o1";
    const calls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      calls.push(String(url));
      if (String(url).includes("groq")) return new Response("bad", { status: 429 });
      return new Response(JSON.stringify({ choices: [{ message: { content: "Hello there." } }] }), { status: 200 });
    }) as any;

    const res = await callInterviewLLM("sys", "user");
    expect(res.provider).toBe("openrouter");
    expect(res.text).toContain("Hello");
    expect(calls.length).toBe(2); // one attempt per provider, no app-level retry loop
  });

  it("throws when no provider is available / all fail (no infinite retry)", async () => {
    process.env.GROQ_API_KEY = "g1";
    global.fetch = vi.fn(async () => { throw new Error("timeout"); }) as any;
    await expect(callInterviewLLM("sys", "user")).rejects.toThrow(/No interview LLM provider/);
    expect((global.fetch as any).mock.calls.length).toBe(1);
  });
});
