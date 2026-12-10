import { codeError } from "./bffErrors";

export const maxRuleAnswer = 20_000;
const maxQuestion = 300;

/** Reads {"question","answer"} and checks it the same way the backend does, so the page gets the same codes. */
export async function readRuleBody(request: Request): Promise<{ readonly question: string; readonly answer: string } | ReturnType<typeof codeError>> {
  const value = (await request.json().catch(() => null)) as { question?: unknown; answer?: unknown } | null;
  const question = typeof value?.question === "string" ? value.question.trim() : "";
  const answer = typeof value?.answer === "string" ? value.answer.trim() : "";
  if (!question || question.length > maxQuestion) return codeError("EMPTY_QUESTION");
  if (!answer) return codeError("EMPTY_ANSWER");
  if (answer.length > maxRuleAnswer) return codeError("TOO_LONG");
  return { question, answer };
}
