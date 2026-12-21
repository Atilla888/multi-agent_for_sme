"use client";

import { useRef, useState, type FormEvent } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Button, Card, CardContent, CardHeader, CardTitle, StateNotice } from "@/components/ui";
import type { AppLocale } from "@/i18n/locales";
import type { AnalystAnswerDto } from "@/services/api/reads";
import { formatLongDay } from "../format";

interface Turn {
  readonly id: number;
  readonly question: string;
  readonly answer?: AnalystAnswerDto;
  readonly failed?: boolean;
}

const exampleKeys = ["december", "forecast", "compare"] as const;

/** The owner's chat with the Analytics agent on Reports: one question, one answer, with the tools it used. */
export function AskAnalystPanel() {
  const t = useTranslations("askAnalyst");
  const locale = useLocale() as AppLocale;
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<readonly Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const next = useRef(0);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    const id = next.current++;
    setTurns((list) => [...list, { id, question: trimmed }]);
    setQuestion("");
    setBusy(true);
    try {
      const response = await fetch("/api/analytics/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: trimmed, fresh: id === 0 }), cache: "no-store" });
      const answer = response.ok ? await response.json() as AnalystAnswerDto : undefined;
      setTurns((list) => list.map((turn) => (turn.id === id ? { ...turn, answer, failed: !answer } : turn)));
    } catch {
      setTurns((list) => list.map((turn) => (turn.id === id ? { ...turn, failed: true } : turn)));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask(question);
  }

  return <Card className="ask-analyst">
    <CardHeader><CardTitle>{t("title")}</CardTitle></CardHeader>
    <CardContent>
      <p className="forecast-panel__subtitle">{t("subtitle")}</p>
      <div className="ask-analyst__examples" aria-label={t("examplesLabel")}>
        {exampleKeys.map((key) => <button key={key} type="button" className="filter-chip" disabled={busy} onClick={() => void ask(t(`examples.${key}`))}>{t(`examples.${key}`)}</button>)}
      </div>
      {turns.length ? <ol className="ask-analyst__turns" aria-live="polite">
        {turns.map((turn) => <li key={turn.id} className="ask-analyst__turn">
          <p className="ask-analyst__question">{turn.question}</p>
          {turn.answer ? <div className="ask-analyst__answer">
            <p>{turn.answer.answer}</p>
            <p className="ask-analyst__meta">
              {t("meta", {
                tools: turn.answer.tools.length ? turn.answer.tools.join(", ") : t("noTools"),
                seconds: String(Math.round(turn.answer.latency_ms / 1000)),
                day: formatLongDay(locale, turn.answer.data_through),
              })}
            </p>
          </div> : null}
          {turn.failed ? <StateNotice state="known-failure" title={t("failed")} /> : null}
          {!turn.answer && !turn.failed ? <p className="ask-analyst__thinking" role="status">{t("thinking")}</p> : null}
        </li>)}
      </ol> : null}
      <form className="ask-analyst__form" onSubmit={submit}>
        <label className="sr-only" htmlFor="ask-analyst-question">{t("label")}</label>
        <textarea id="ask-analyst-question" className="ask-analyst__input" rows={2} maxLength={1000} value={question} placeholder={t("placeholder")} disabled={busy}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void ask(question); } }} />
        <Button type="submit" disabled={busy || !question.trim()}>{busy ? t("sending") : t("send")}</Button>
      </form>
    </CardContent>
  </Card>;
}
