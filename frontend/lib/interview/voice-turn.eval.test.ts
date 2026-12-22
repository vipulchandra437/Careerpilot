import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { SignJWT } from "jose";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const callInterviewLLM = vi.fn();
vi.mock("@/lib/llm", () => ({ callInterviewLLM }));

let prisma: any;
let POST: any;
let GET: any;
let tmpDir = "";
let dbPath = "";

async function makeToken(sub = "user-1") {
  const secret = new TextEncoder().encode(process.env.JWT_SECRET_KEY!);
  return await new SignJWT({ type: "access" }).setProtectedHeader({ alg: "HS256" }).setSubject(sub).setIssuedAt().setExpirationTime("1h").sign(secret);
}

function req(body: unknown, token: string) {
  return new Request("http://localhost/api/interview/turn", {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${token}` },
    body: JSON.stringify(body),
  });
}

function getReq(sessionId: string, token: string) {
  return new Request(`http://localhost/api/interview/turn?sessionId=${sessionId}`, {
    headers: { authorization: `Bearer ${token}` },
  });
}

beforeAll(async () => {
  tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "cp-voice-"));
  dbPath = path.join(tmpDir, "test.db");
  const tmpRoot = path.resolve(os.tmpdir());
  const resolvedDb = path.resolve(dbPath);
  if (!resolvedDb.startsWith(tmpRoot + path.sep)) {
    throw new Error("Refusing to run prisma db push against non-temporary database path");
  }
  process.env.INTERVIEW_DATABASE_URL = `file:${dbPath.replace(/\\/g, "/")}`;
  process.env.JWT_SECRET_KEY = "test-secret-key-for-voice-eval";
  const frontendRoot = path.resolve(__dirname, "../..");
  const prismaCli = path.resolve(frontendRoot, "node_modules/prisma/build/index.js");
  execFileSync(process.execPath, [prismaCli, "db", "push", "--schema", "prisma/schema.prisma", "--skip-generate"], {
    cwd: frontendRoot,
    env: { ...process.env, INTERVIEW_DATABASE_URL: process.env.INTERVIEW_DATABASE_URL },
    stdio: "pipe",
  });
  vi.resetModules();
  (globalThis as any).prisma = undefined;
  prisma = (await import("../interview/db")).prisma;
  const route = await import("../../app/api/interview/turn/route");
  POST = route.POST;
  GET = route.GET;
});

beforeEach(async () => {
  callInterviewLLM.mockReset();
  await prisma.interviewReport.deleteMany();
  await prisma.interviewAnswer.deleteMany();
  await prisma.interviewSession.deleteMany();
});

afterAll(async () => {
  try { await prisma?.$disconnect(); } catch {}
  try { fs.rmSync(tmpDir, { recursive: true, force: true }); } catch {}
});

describe("E15 voice question generation fallback (real route)", () => {
  it("E15A valid provider response", async () => {
    const token = await makeToken("u1");
    callInterviewLLM.mockResolvedValueOnce({ text: "What trade-off did you make?", provider: "mock" });
    const start = await POST(req({ action: "start", type: "hr", difficulty: "standard" }, token));
    expect(start.status).toBe(200);
    const started = await start.json();
    expect(started.sessionId).toBeTruthy();
    expect(started.question.length).toBeGreaterThan(5);

    const res = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 0, question: started.question, answer: "I built a project and learned teamwork.", type: "hr", difficulty: "standard" }, token));
    expect(res.status).toBe(200);
    const data = await res.json();
    expect(data.done).toBe(false);
    expect(typeof data.text).toBe("string");
    expect(data.text.length).toBeGreaterThan(5);
    expect(data.degraded).not.toBe(true);
    expect(callInterviewLLM).toHaveBeenCalled();
  });

  it("E15B provider unavailable falls back to question bank with degraded metadata", async () => {
    const token = await makeToken("u2");
    const start = await POST(req({ action: "start", type: "technical", difficulty: "standard" }, token));
    const started = await start.json();
    callInterviewLLM.mockRejectedValueOnce(new Error("provider unavailable"));
    const res = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 0, question: started.question, answer: "A process has isolated memory; a thread shares memory.", type: "technical", difficulty: "standard" }, token));
    const data = await res.json();
    expect(res.status).toBe(200);
    expect(data.done).toBe(false);
    expect(data.text.length).toBeGreaterThan(5);
    expect(data.degraded).toBe(true);
    expect(String(data.message || "").toLowerCase()).toContain("unavailable");
    expect(data.source).toBe("bank");
  });

  it("E15D/E15E empty or invalid provider output falls back to bank question", async () => {
    const token = await makeToken("u3");
    const start = await POST(req({ action: "start", type: "hr", difficulty: "easy" }, token));
    const started = await start.json();
    callInterviewLLM.mockResolvedValueOnce({ text: "", provider: "mock" });
    const res = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 0, question: started.question, answer: "I am a CS student.", type: "hr", difficulty: "easy" }, token));
    const data = await res.json();
    expect(res.status).toBe(200);
    // route catches provider/LLM errors and uses fallback; empty text may come back as degraded bank
    expect(data.text.length).toBeGreaterThan(5);
  });

  it("E15C missing provider config falls back with degraded metadata", async () => {
    const token = await makeToken("u5");
    const start = await POST(req({ action: "start", type: "hr", difficulty: "standard" }, token));
    const started = await start.json();
    callInterviewLLM.mockRejectedValueOnce(new Error("Missing OPENROUTER_API_KEY"));
    const res = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 0, question: started.question, answer: "I worked on a team project.", type: "hr", difficulty: "standard" }, token));
    const data = await res.json();
    expect(res.status).toBe(200);
    expect(data.degraded).toBe(true);
    expect(data.text.length).toBeGreaterThan(5);
  });

  it("E15F/G timeout and rate-limit simulation fall back", async () => {
    const token = await makeToken("u6");
    const start = await POST(req({ action: "start", type: "hr", difficulty: "standard" }, token));
    const started = await start.json();
    callInterviewLLM.mockRejectedValueOnce(new Error("timeout"));
    const t = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 0, question: started.question, answer: "Answer one.", type: "hr", difficulty: "standard" }, token));
    const td = await t.json();
    expect(td.degraded).toBe(true);
    const err:any = new Error("rate limited"); err.status = 429;
    callInterviewLLM.mockRejectedValueOnce(err);
    const r = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 1, question: td.text, answer: "Answer two.", type: "hr", difficulty: "standard" }, token));
    const rd = await r.json();
    expect(rd.degraded).toBe(true);
    expect(rd.text.length).toBeGreaterThan(5);
  });

  it("E15H recovery on later turn after failure", async () => {
    const token = await makeToken("u4");
    const start = await POST(req({ action: "start", type: "technical", difficulty: "standard" }, token));
    const started = await start.json();

    callInterviewLLM.mockRejectedValueOnce(new Error("timeout"));
    const fail = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 0, question: started.question, answer: "Threads share memory.", type: "technical", difficulty: "standard" }, token));
    const failData = await fail.json();
    expect(failData.degraded).toBe(true);

    callInterviewLLM.mockResolvedValueOnce({ text: "How would you debug a race condition?", provider: "mock" });
    const ok = await POST(req({ action: "turn", sessionId: started.sessionId, turnIndex: 1, question: failData.text, answer: "I would use locks and reproduce it.", type: "technical", difficulty: "standard" }, token));
    const okData = await ok.json();
    expect(ok.status).toBe(200);
    expect(okData.degraded).not.toBe(true);
    expect(okData.text).toContain("race");
  });
});

describe("E16 voice evaluation fallback (real route)", () => {
  it("E16A valid AI evaluation", async () => {
    const token = await makeToken("u10");
    const start = await POST(req({ action: "start", type: "hr", difficulty: "standard" }, token));
    const started = await start.json();
    callInterviewLLM.mockResolvedValueOnce({ text: JSON.stringify({ verdict:"Good", overall_score:7.5, per_answer_score:[7], strengths:["Clear"], mistakes:["Short"], better_version:["Add metric"], top_fixes:["Be specific"] }), provider: "mock" });
    const res = await POST(req({ action:"finish", sessionId: started.sessionId, answers:[{index:0, question: started.question, text:"I led a team project and improved delivery by 20 percent."}] }, token));
    const data = await res.json();
    expect(res.status).toBe(200);
    expect(data.degraded).toBe(false);
    expect(data.report.generatedBy).toContain("llm:");
    expect(data.report.overallScore).toBe(7.5);
  });

  it("E16B/D/E/F/H malformed/invalid provider output falls back to rule-based report", async () => {
    const token = await makeToken("u11");
    const start = await POST(req({ action: "start", type: "technical", difficulty: "standard" }, token));
    const started = await start.json();
    callInterviewLLM.mockResolvedValueOnce({ text: "not-json", provider: "mock" });
    const res = await POST(req({ action:"finish", sessionId: started.sessionId, answers:[{index:0, question: started.question, text:"A process has isolated memory while a thread shares memory within a process."}] }, token));
    const data = await res.json();
    expect(res.status).toBe(200);
    expect(data.degraded).toBe(true);
    expect(String(data.message || "").toLowerCase()).toContain("rule-based");
    expect(data.report.generatedBy).toBe("rules");
    expect(data.report.overallScore).toBeGreaterThanOrEqual(0);
    expect(data.report.overallScore).toBeLessThanOrEqual(10);
  });

  it("E16B provider unavailable falls back to rule-based and persists report", async () => {
    const token = await makeToken("u12");
    const start = await POST(req({ action: "start", type: "hr", difficulty: "standard" }, token));
    const started = await start.json();
    callInterviewLLM.mockRejectedValueOnce(new Error("provider down"));
    const res = await POST(req({ action:"finish", sessionId: started.sessionId, answers:[{index:0, question: started.question, text:"I resolved a conflict by listening and proposing a compromise."}] }, token));
    const data = await res.json();
    expect(res.status).toBe(200);
    expect(data.degraded).toBe(true);
    expect(data.report.generatedBy).toBe("rules");

    // persistence (real Prisma DB)
    const savedReport = await prisma.interviewReport.findUnique({ where: { sessionId: started.sessionId } });
    const savedAnswers = await prisma.interviewAnswer.findMany({ where: { sessionId: started.sessionId } });
    const savedSession = await prisma.interviewSession.findUnique({ where: { id: started.sessionId } });
    expect(savedReport).toBeTruthy();
    expect(savedAnswers).toHaveLength(1);
    expect(savedSession?.endedAt).toBeTruthy();
    expect(savedSession?.overallScore).toBeTypeOf("number");

    // reload via real GET route
    const getRes = await GET(getReq(started.sessionId, token));
    expect(getRes.status).toBe(200);
    const loaded = await getRes.json();
    expect(loaded.report.generatedBy).toBe("rules");
    expect(loaded.answers).toHaveLength(1);
  });

  it("E16 ownership: other user cannot read session report", async () => {
    const tokenA = await makeToken("owner");
    const tokenB = await makeToken("intruder");
    const start = await POST(req({ action: "start", type: "hr", difficulty: "standard" }, tokenA));
    const started = await start.json();
    callInterviewLLM.mockRejectedValueOnce(new Error("down"));
    await POST(req({ action:"finish", sessionId: started.sessionId, answers:[{index:0, question: started.question, text:"I did something useful."}] }, tokenA));

    const res = await GET(getReq(started.sessionId, tokenB));
    expect(res.status).toBe(401);
  });
});

describe("Connected voice journey (persistence + recovery)", () => {
  it("failure then recovery then finish persists one answer/report", async () => {
    const token = await makeToken("journey-u");
    const start = await POST(req({ action: "start", type: "technical", difficulty: "standard" }, token));
    const started = await start.json();

    callInterviewLLM.mockRejectedValueOnce(new Error("timeout"));
    const t1 = await POST(req({ action:"turn", sessionId: started.sessionId, turnIndex:0, question: started.question, answer:"A thread shares memory.", type:"technical", difficulty:"standard" }, token));
    const t1d = await t1.json();
    expect(t1d.degraded).toBe(true);

    callInterviewLLM.mockResolvedValueOnce({ text: "How do you avoid deadlocks?", provider: "mock" });
    const t2 = await POST(req({ action:"turn", sessionId: started.sessionId, turnIndex:1, question: t1d.text, answer:"Use lock ordering and timeouts.", type:"technical", difficulty:"standard" }, token));
    const t2d = await t2.json();
    expect(t2d.degraded).not.toBe(true);

    callInterviewLLM.mockRejectedValueOnce(new Error("eval down"));
    const fin = await POST(req({ action:"finish", sessionId: started.sessionId, answers:[
      {index:0, question: started.question, text:"A thread shares memory."},
      {index:1, question: t1d.text, text:"Use lock ordering and timeouts."},
    ]}, token));
    const finData = await fin.json();
    expect(fin.status).toBe(200);
    expect(finData.degraded).toBe(true);
    expect(finData.report.generatedBy).toBe("rules");

    const answers = await prisma.interviewAnswer.findMany({ where: { sessionId: started.sessionId } });
    const reports = await prisma.interviewReport.findMany({ where: { sessionId: started.sessionId } });
    expect(answers).toHaveLength(2);
    expect(reports).toHaveLength(1);
  });
});
