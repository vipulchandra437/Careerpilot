// Single LLM entry point for the voice interview (RULES.md §1, P8-14).
// Keys stay on the server; no transcript is ever logged.

export interface LLMResult {
  text: string;
  provider: string;
  model: string;
  /** Batch 4C accounting metadata (present when a cross-runtime admission happened). */
  operationId?: string;
  tokensIn?: number;
  tokensOut?: number;
  usageStatus?: "known" | "unknown";
}

export class QuotaExceededError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "QuotaExceededError";
  }
}

interface ProviderSpec {
  name: string;
  url: string;
  model: string;
  key: string;
}

function providers(): ProviderSpec[] {
  const chain: ProviderSpec[] = [];
  const groq = process.env.GROQ_API_KEY;
  if (groq) {
    chain.push({
      name: "groq",
      url: "https://api.groq.com/openai/v1/chat/completions",
      model: "llama-3.1-8b-instant",
      key: groq,
    });
  }
  const gemini = process.env.GEMINI_API_KEY;
  if (gemini) {
    chain.push({
      name: "gemini",
      url: "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
      model: "gemini-2.5-flash-lite",
      key: gemini,
    });
  }
  const openrouter = process.env.OPENROUTER_API_KEY;
  if (openrouter) {
    chain.push({
      name: "openrouter",
      url: "https://openrouter.ai/api/v1/chat/completions",
      model: "meta-llama/llama-3.3-70b-instruct:free",
      key: openrouter,
    });
  }
  return chain;
}

export function plainSpokenText(text: string, maxSentences = 3): string {
  const cleaned = text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/[*_#`>]/g, "")
    .replace(/^\s*[-+]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
  const sentences = cleaned.split(/(?<=[.!?])\s+/).filter(Boolean);
  return sentences.slice(0, maxSentences).join(" ").trim();
}

/** Try each configured provider in order; throw only when all of them fail. */
const PROVIDER_TIMEOUT_MS = 12_000;
const TOTAL_BUDGET_MS = 30_000;

function parseRetryAfterMs(value: string | null, nowMs: number): number | null {
  if (!value) return null;
  const seconds = Number(value.trim());
  if (Number.isFinite(seconds)) {
    if (seconds < 0 || seconds > 30) return null;
    return seconds * 1000;
  }
  const dateMs = Date.parse(value);
  if (Number.isNaN(dateMs)) return null;
  const delay = dateMs - nowMs;
  if (delay < 0 || delay > 30_000) return null;
  return delay;
}

/** Reserve one daily AI slot in the FastAPI backend (shared limit). Fails closed. */
async function admitVoiceQuota(authHeader?: string): Promise<string | null> {
  if (!authHeader) return null; // unauthenticated unit use: no cross-runtime admission
  const base = process.env.BACKEND_API_URL;
  if (!base) throw new Error("quota check unavailable: BACKEND_API_URL is not configured");
  const res = await fetch(`${base}/api/ai/quota/admit`, { method: "POST", headers: { Authorization: authHeader } });
  if (res.status === 429) {
    let detail = "Daily AI limit reached. Please try again tomorrow.";
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) detail = String(body.detail);
    } catch {
      // keep the default message
    }
    throw new QuotaExceededError(detail);
  }
  if (!res.ok) throw new Error(`quota check unavailable (${res.status})`);
  const data = (await res.json()) as { operation_id?: string };
  if (typeof data.operation_id !== "string" || data.operation_id.length === 0) {
    throw new Error("quota admission response malformed");
  }
  return data.operation_id;
}

/** Best-effort usage record; accounting must never break the interview turn. */
async function recordVoiceUsage(
  operationId: string,
  authHeader: string,
  provider: string,
  model: string,
  tokensIn: number,
  tokensOut: number,
  usageStatus: "known" | "unknown"
): Promise<void> {
  try {
    const base = process.env.BACKEND_API_URL;
    if (!base) return;
    // Bounded reconciliation: one retry, then give up (the turn already succeeded).
    for (let i = 0; i < 2; i++) {
      try {
        const res = await fetch(`${base}/api/ai/usage/record`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: authHeader,
            // Server-to-server trust header; never rendered into browser code.
            ...(process.env.INTERNAL_API_SECRET ? { "X-Internal-Auth": process.env.INTERNAL_API_SECRET } : {}),
          },
          body: JSON.stringify({
            operation_id: operationId,
            provider,
            model,
            tokens_in: tokensIn,
            tokens_out: tokensOut,
            usage_status: usageStatus,
          }),
        });
        if (res.ok) return;
      } catch {
        // retry once below
      }
      if (i === 0) await new Promise((resolve) => setTimeout(resolve, 250));
    }
  } catch {
    // ignore: the turn already succeeded and the admission was consumed
  }
}

export async function callInterviewLLM(
  system: string,
  user: string,
  options: { json?: boolean; maxTokens?: number; signal?: AbortSignal; authHeader?: string } = {}
): Promise<LLMResult> {
  // Cross-runtime admission BEFORE any provider dispatch (RB-08/RB-09).
  const operationId = await admitVoiceQuota(options.authHeader);
  const deadline = Date.now() + TOTAL_BUDGET_MS;
  for (const provider of providers()) {
    if (options.signal?.aborted) throw new DOMException("Aborted", "AbortError");
    const remaining = deadline - Date.now();
    if (remaining <= 0) break;
    const timeoutMs = Math.min(PROVIDER_TIMEOUT_MS, remaining);
    const controller = new AbortController();
    const onAbort = () => controller.abort(options.signal?.reason);
    if (options.signal) options.signal.addEventListener("abort", onAbort, { once: true });
    const timer = setTimeout(() => controller.abort(new DOMException("Timeout", "TimeoutError")), timeoutMs);
    try {
      const response = await fetch(provider.url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${provider.key}`,
        },
        body: JSON.stringify({
          model: provider.model,
          messages: [
            { role: "system", content: system },
            { role: "user", content: user },
          ],
          temperature: 0.7,
          max_tokens: options.maxTokens ?? (options.json ? 800 : 200),
          ...(options.json ? { response_format: { type: "json_object" } } : {}),
        }),
        signal: controller.signal,
      });
      if (!response.ok) {
        if (response.status === 429) {
          const delay = parseRetryAfterMs(response.headers.get("retry-after"), Date.now());
          const rem = deadline - Date.now();
          if (delay !== null && delay <= rem) {
            await new Promise<void>((resolve, reject) => {
              const t = setTimeout(resolve, delay);
              if (options.signal) {
                options.signal.addEventListener("abort", () => { clearTimeout(t); reject(new DOMException("Aborted", "AbortError")); }, { once: true });
              }
            });
          }
        }
        continue; // no same-provider retry; next provider only
      }
      const data = (await response.json()) as {
        choices?: { message?: { content?: string } }[];
        usage?: { prompt_tokens?: number; completion_tokens?: number };
      };
      const content = data.choices?.[0]?.message?.content?.trim();
      if (!content) continue;
      const usage = data.usage;
      const tokensIn = typeof usage?.prompt_tokens === "number" ? usage.prompt_tokens : 0;
      const tokensOut = typeof usage?.completion_tokens === "number" ? usage.completion_tokens : 0;
      const usageStatus: "known" | "unknown" = usage ? "known" : "unknown";
      if (operationId && options.authHeader) {
        await recordVoiceUsage(operationId, options.authHeader, provider.name, provider.model, tokensIn, tokensOut, usageStatus);
      }
      return {
        text: options.json ? content : plainSpokenText(content),
        provider: provider.name,
        model: provider.model,
        operationId: operationId ?? undefined,
        tokensIn,
        tokensOut,
        usageStatus,
      };
    } catch (err) {
      if (options.signal?.aborted) throw err;
      // Provider unavailable / timeout / malformed — next provider (or bank) handles it.
    } finally {
      clearTimeout(timer);
      if (options.signal) options.signal.removeEventListener("abort", onAbort);
    }
  }
  throw new Error("No interview LLM provider is available");
}
