import { afterEach, describe, expect, it, vi } from "vitest";

import { callInterviewLLM, QuotaExceededError } from "./llm";

const originalFetch = global.fetch;

afterEach(() => {
  global.fetch = originalFetch;
  vi.unstubAllEnvs();
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stubProviderEnv() {
  vi.stubEnv("GROQ_API_KEY", "test-key");
  vi.stubEnv("GEMINI_API_KEY", "");
  vi.stubEnv("OPENROUTER_API_KEY", "");
  vi.stubEnv("BACKEND_API_URL", "http://backend.test");
}

describe("voice cross-runtime quota", () => {
  it("admits before dispatch and records usage after success", async () => {
    stubProviderEnv();
    const calls: { url: string; init?: RequestInit }[] = [];
    global.fetch = vi.fn(async (url: any, init?: RequestInit) => {
      calls.push({ url: String(url), init });
      if (String(url).endsWith("/api/ai/quota/admit")) return json({ admitted: true, remaining: 3, operation_id: "11111111-1111-4111-8111-111111111111" });
      if (String(url).endsWith("/api/ai/usage/record")) return json({ recorded: true, cost_usd: 0.0001, cost_status: "estimated" });
      return json({ choices: [{ message: { content: "A follow-up question?" } }], usage: { prompt_tokens: 12, completion_tokens: 8 } });
    }) as any;

    const result = await callInterviewLLM("sys", "user", { authHeader: "Bearer token" });
    expect(result.text).toBe("A follow-up question?");
    expect(result.tokensIn).toBe(12);
    expect(result.tokensOut).toBe(8);
    expect(result.usageStatus).toBe("known");
    const urls = calls.map((c) => c.url);
    expect(urls.findIndex((u) => u.endsWith("/api/ai/quota/admit"))).toBeLessThan(urls.findIndex((u) => u.includes("groq.com")));
    const record = calls.find((c) => c.url.endsWith("/api/ai/usage/record"));
    const body = JSON.parse(String(record?.init?.body));
    expect(body.operation_id).toBe("11111111-1111-4111-8111-111111111111");
    expect(body.tokens_in).toBe(12);
    expect("cost_usd" in body).toBe(false); // cost is server-computed only
  });

  it("does not dispatch any provider when the quota is exhausted", async () => {
    stubProviderEnv();
    const providerCalls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      if (String(url).endsWith("/api/ai/quota/admit")) return json({ detail: "Daily LLM limit reached. Please try again tomorrow." }, 429);
      providerCalls.push(String(url));
      return json({ choices: [{ message: { content: "should not happen" } }] });
    }) as any;

    await expect(callInterviewLLM("sys", "user", { authHeader: "Bearer token" })).rejects.toBeInstanceOf(QuotaExceededError);
    expect(providerCalls).toEqual([]);
  });

  it("fails closed when the admission check errors", async () => {
    stubProviderEnv();
    const providerCalls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      if (String(url).endsWith("/api/ai/quota/admit")) return json({ detail: "boom" }, 500);
      providerCalls.push(String(url));
      return json({ choices: [{ message: { content: "should not happen" } }] });
    }) as any;

    await expect(callInterviewLLM("sys", "user", { authHeader: "Bearer token" })).rejects.toThrow(/quota check unavailable/);
    expect(providerCalls).toEqual([]);
  });

  it("fails closed when the backend URL is missing for an authenticated call", async () => {
    vi.stubEnv("GROQ_API_KEY", "test-key");
    vi.stubEnv("GEMINI_API_KEY", "");
    vi.stubEnv("OPENROUTER_API_KEY", "");
    vi.stubEnv("BACKEND_API_URL", "");
    const providerCalls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      providerCalls.push(String(url));
      return json({ choices: [{ message: { content: "should not happen" } }] });
    }) as any;

    await expect(callInterviewLLM("sys", "user", { authHeader: "Bearer token" })).rejects.toThrow(/BACKEND_API_URL/);
    expect(providerCalls).toEqual([]);
  });

  it("keeps unauthenticated unit use working without an admission call", async () => {
    vi.stubEnv("GROQ_API_KEY", "test-key");
    vi.stubEnv("GEMINI_API_KEY", "");
    vi.stubEnv("OPENROUTER_API_KEY", "");
    vi.stubEnv("BACKEND_API_URL", "http://backend.test");
    const urls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      urls.push(String(url));
      return json({ choices: [{ message: { content: "Plain question?" } }] });
    }) as any;

    const result = await callInterviewLLM("sys", "user");
    expect(result.text).toBe("Plain question?");
    expect(urls.some((u) => u.includes("/api/ai/quota/admit"))).toBe(false);
  });

  it("records unknown usage when the provider returns no usage metadata", async () => {
    stubProviderEnv();
    const bodies: any[] = [];
    global.fetch = vi.fn(async (url: any, init?: RequestInit) => {
      if (String(url).endsWith("/api/ai/quota/admit")) return json({ admitted: true, remaining: 3, operation_id: "22222222-2222-4222-8222-222222222222" });
      if (String(url).endsWith("/api/ai/usage/record")) {
        bodies.push(JSON.parse(String(init?.body)));
        return json({ recorded: true, cost_usd: 0, cost_status: "unknown" });
      }
      return json({ choices: [{ message: { content: "No usage here?" } }] });
    }) as any;

    const result = await callInterviewLLM("sys", "user", { authHeader: "Bearer token" });
    expect(result.usageStatus).toBe("unknown");
    expect(bodies[0].usage_status).toBe("unknown");
    expect(bodies[0].tokens_in).toBe(0);
  });
});

  it("fails closed when the admission response is malformed", async () => {
    stubProviderEnv();
    const providerCalls: string[] = [];
    global.fetch = vi.fn(async (url: any) => {
      if (String(url).endsWith("/api/ai/quota/admit")) return json({ admitted: true, remaining: 3 });
      providerCalls.push(String(url));
      return json({ choices: [{ message: { content: "should not happen" } }] });
    }) as any;

    await expect(callInterviewLLM("sys", "user", { authHeader: "Bearer token" })).rejects.toThrow(/malformed/);
    expect(providerCalls).toEqual([]);
  });

  it("retries usage recording once after a failed record response", async () => {
    stubProviderEnv();
    vi.stubEnv("INTERNAL_API_SECRET", "internal-test");
    let recordCalls = 0;
    global.fetch = vi.fn(async (url: any) => {
      if (String(url).endsWith("/api/ai/quota/admit")) return json({ admitted: true, remaining: 3, operation_id: "33333333-3333-4333-8333-333333333333" });
      if (String(url).endsWith("/api/ai/usage/record")) {
        recordCalls++;
        return recordCalls === 1 ? json({ error: "temporary" }, 500) : json({ recorded: true });
      }
      return json({ choices: [{ message: { content: "Retry question?" } }], usage: { prompt_tokens: 1, completion_tokens: 1 } });
    }) as any;

    const result = await callInterviewLLM("sys", "user", { authHeader: "Bearer token" });
    expect(result.text).toBe("Retry question?");
    expect(recordCalls).toBe(2);
  });
