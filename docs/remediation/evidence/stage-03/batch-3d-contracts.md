# Batch 3D Contract Discovery (E15/E16)

## Route
- POST /api/interview/turn (rontend/app/api/interview/turn/route.ts)
- Auth: 
equireUser(request) reads Bearer token or cp_access cookie, verifies HS256 JWT with JWT_SECRET_KEY, requires payload.type==='access' and string sub.

## Payloads
- start: {action:"start", type:"hr"|"technical"|"mixed", difficulty:"easy"|"standard"|"tough"} -> {sessionId, question, index, source}
- turn: {action:"turn", sessionId:uuid, turnIndex:int>=0, question:string(1-500), answer:string(1-10000), type, difficulty} -> {text, index, source, degraded?, message?, done:false} or {question:"", done:true, index} at bank end
- finish: {action:"finish", sessionId:uuid, answers:[{index:int>=0, question:string(1-500), text:string(1-10000)}]} (client scores/metrics stripped by finishAnswerSchema) -> {report, degraded, message?}; persists InterviewAnswer rows, InterviewReport, updates InterviewSession.

## Provider boundary
- callInterviewLLM(system,user,{json,maxTokens}) from @/lib/llm (mocked in tests). nextQuestion catches errors and returns bank fallback with degraded+message. Empty LLM text now treated as failure (fixed).

## Persistence
- Prisma SQLite (INTERVIEW_DATABASE_URL) via @/lib/interview/db. Real disposable temp DB used in eval tests.

## Previous 400 root causes
- Harness used wrong turn response field (question instead of actual 	ext), causing undefined question in next turn payload -> 400 Invalid turn.
- Finish payload schema is correct when using {index,question,text} but session/question field assumptions were wrong in previous attempt.
- Vitest lacked @ alias config; db push command used wrong prisma binary path.

## Vitest
- Added rontend/vitest.config.ts (node env, alias @ -> frontend root, exclude node_modules/.next). Existing tests remain green.
