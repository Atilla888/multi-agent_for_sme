"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { IconButton } from "@/components/ui/IconButton";
import { StateNotice } from "@/components/ui/StateNotice";
import type { AssistantLinkDto } from "@/services/api/reads";
import { isFullScreen, launcherId, useAssistant } from "./AssistantProvider";
import { keepNumbersWhole, linkHref, screenOf, type Turn } from "./model";
import "@/styles/assistant.css";

const examples = ["first", "second", "third"] as const;

/** The owner's chat about the open screen and the whole shop. It only reads. */
export function AssistantPanel() {
  const { open } = useAssistant();
  return open ? <OpenPanel /> : null;
}

function OpenPanel() {
  const t = useTranslations("assistant");
  const { turns, busy, path, setOpen, send, startOver } = useAssistant();
  const [question, setQuestion] = useState("");
  const panel = useRef<HTMLElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const screen = screenOf(path);
  const last = turns.at(-1);
  const lastState = last ? `${last.id}:${last.answer ? "answer" : last.failure ?? "wait"}` : "";

  // On a phone the field is not focused, so the keyboard does not hide the example questions.
  useEffect(() => { (isFullScreen() ? panel.current : field.current)?.focus(); }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      // Escape pressed in another control (editing a message, a menu) belongs to that control.
      const active = document.activeElement;
      if (active && active !== document.body && active.id !== launcherId && !panel.current?.contains(active)) return;
      setOpen(false);
      document.getElementById(launcherId)?.focus();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [setOpen]);

  // Shows the newest question at the top, so a long answer is read from its beginning.
  useEffect(() => {
    const box = thread.current;
    const newest = box?.querySelector<HTMLElement>("li:last-of-type.assistant-turn");
    if (box && newest) box.scrollTop = newest.offsetTop - 12;
  }, [lastState]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (busy || !question.trim()) return;
    send(question);
    setQuestion("");
  }

  function close() {
    setOpen(false);
    document.getElementById(launcherId)?.focus();
  }

  const offerExamples = !busy && (!last || screenOf(last.path) !== screen);
  return (
    <aside ref={panel} id="assistant-panel" className="assistant-panel" aria-labelledby="assistant-title" tabIndex={-1}>
      <header className="assistant-panel__header">
        <div>
          <h2 id="assistant-title">{t("title")}</h2>
          <p>{t("lookingAt", { screen: t(`screens.${screen}`) })}</p>
        </div>
        {turns.length ? <Button variant="ghost" onClick={startOver}>{t("startOver")}</Button> : null}
        <IconButton className="icon-button--ghost" aria-label={t("close")} title={t("close")} icon={<Icon name="x" size={16} />} onClick={close} />
      </header>
      <div ref={thread} className="assistant-panel__thread">
        {turns.length ? <ol aria-live="polite" aria-label={t("thread")}>
          {turns.map((turn, index) => <TurnView key={turn.id} turn={turn} moved={index > 0 && screenOf(turns[index - 1].path) !== screenOf(turn.path)} />)}
        </ol> : <p className="assistant-panel__intro">{t("intro")}</p>}
        {offerExamples ? <ul className="assistant-panel__examples" aria-label={t("examplesLabel")}>
          {examples.map((key) => <li key={key}><button type="button" onClick={() => send(t(`examples.${screen}.${key}`))}>{t(`examples.${screen}.${key}`)}</button></li>)}
        </ul> : null}
      </div>
      <form className="assistant-panel__form" onSubmit={submit}>
        <label className="sr-only" htmlFor="assistant-question">{t("label")}</label>
        <textarea ref={field} id="assistant-question" rows={2} maxLength={1000} value={question} placeholder={t("placeholder")}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); submit(); } }} />
        <Button type="submit" disabled={busy || !question.trim()}>{t("send")}</Button>
        <p>{t("note")}</p>
      </form>
    </aside>
  );
}

function TurnView({ turn, moved }: { readonly turn: Turn; readonly moved: boolean }) {
  const t = useTranslations("assistant");
  const { busy, retry } = useAssistant();
  return (
    <li className="assistant-turn">
      {moved ? <p className="assistant-turn__screen">{t("askedOn", { screen: t(`screens.${screenOf(turn.path)}`) })}</p> : null}
      <p className="assistant-turn__question">{turn.question}</p>
      {turn.answer ? <div className="assistant-turn__answer">
        <p>{keepNumbersWhole(turn.answer.answer)}</p>
        {turn.answer.links.length ? <ul className="assistant-turn__links" aria-label={t("linksLabel")}>
          {turn.answer.links.map((link) => <li key={linkHref(link)}><AnswerLink link={link} /></li>)}
        </ul> : null}
      </div> : turn.failure ? <div className="assistant-turn__failure">
        <StateNotice state={turn.failure === "forbidden" ? "permission-denied" : "dependency-unavailable"} title={t(`failures.${turn.failure}.title`)} description={t(`failures.${turn.failure}.description`)} />
        {turn.failure === "unavailable" ? <Button variant="secondary" disabled={busy} onClick={() => retry(turn)}>{t("retry")}</Button> : null}
        {turn.failure === "signedOut" ? <Link className="context-link" href="/login">{t("signIn")}</Link> : null}
      </div> : <p className="assistant-turn__thinking" role="status">{t("thinking")}</p>}
    </li>
  );
}

function AnswerLink({ link }: { readonly link: AssistantLinkDto }) {
  const t = useTranslations("assistant");
  return <Link className="context-link" href={linkHref(link)}>{t(`links.${link.target}`)}{link.label ? ` ${link.label}` : ""}</Link>;
}
