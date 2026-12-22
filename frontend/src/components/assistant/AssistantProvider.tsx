"use client";

import { usePathname } from "next/navigation";
import { useLocale } from "next-intl";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ask, type Turn } from "./model";

export const launcherId = "assistant-launcher";
/** Below this width the panel covers the whole screen instead of standing beside it (assistant.css). */
const coversScreen = "(max-width: 900px)";

interface AssistantState {
  /** False for people who are not the owner: no button, no panel. */
  readonly available: boolean;
  readonly open: boolean;
  readonly turns: readonly Turn[];
  readonly busy: boolean;
  /** The open screen's address without its filters. */
  readonly path: string;
  readonly setOpen: (open: boolean) => void;
  readonly send: (question: string) => void;
  readonly retry: (turn: Turn) => void;
  readonly startOver: () => void;
  readonly setShownRecord: (path: string | null) => void;
}

const nothing = () => {};
const closed: AssistantState = { available: false, open: false, turns: [], busy: false, path: "/", setOpen: nothing, send: nothing, retry: nothing, startOver: nothing, setShownRecord: nothing };
const AssistantContext = createContext<AssistantState>(closed);

export function useAssistant(): AssistantState { return useContext(AssistantContext); }

export function isFullScreen(): boolean { return typeof window !== "undefined" && window.matchMedia(coversScreen).matches; }

/** Keeps the owner's chat while they move between screens; it lives in the shell, not on a screen. */
export function AssistantProvider({ available, children }: { readonly available: boolean; readonly children: ReactNode }) {
  const pathname = usePathname();
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<readonly Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [shownRecord, setShownRecord] = useState<string | null>(null);
  const [shownPathname, setShownPathname] = useState(pathname);
  const nextId = useRef(0);
  const threadId = useRef<string | null>(null);
  const request = useRef<AbortController | null>(null);

  // On a phone the panel hides the screen, so opening another one shows that screen; the chat stays.
  if (shownPathname !== pathname) {
    setShownPathname(pathname);
    if (open && isFullScreen()) setOpen(false);
  }

  useEffect(() => () => request.current?.abort(), []);

  const run = useCallback(async (turn: Turn) => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setTurns((list) => [...list.filter((item) => item.id !== turn.id), { id: turn.id, question: turn.question, path: turn.path }]);
    const result = await ask({ question: turn.question, path: turn.path, locale, threadId: threadId.current }, controller.signal);
    if (request.current !== controller) return; // The chat was started over meanwhile.
    request.current = null;
    setBusy(false);
    if (typeof result !== "string") threadId.current = result.thread_id;
    setTurns((list) => list.map((item) => item.id === turn.id ? { ...item, ...(typeof result === "string" ? { failure: result } : { answer: result }) } : item));
  }, [locale]);

  const send = useCallback((question: string) => {
    const text = question.trim();
    // Filters are read from the address bar at the moment of asking.
    if (text) void run({ id: nextId.current++, question: text, path: shownRecord ?? `${window.location.pathname}${window.location.search}` });
  }, [run, shownRecord]);

  const startOver = useCallback(() => {
    request.current?.abort();
    request.current = null;
    threadId.current = null;
    setBusy(false);
    setTurns([]);
  }, []);

  const state = useMemo<AssistantState>(() => ({
    available, open: available && open, turns, busy, path: shownRecord ?? pathname,
    setOpen, send, retry: (turn) => void run(turn), startOver, setShownRecord,
  }), [available, open, turns, busy, shownRecord, pathname, send, run, startOver]);

  return <AssistantContext value={state}>{children}</AssistantContext>;
}

/** For tests and previews: a fixed state without the network. */
export function StaticAssistant({ state, children }: { readonly state: Partial<AssistantState>; readonly children: ReactNode }) {
  return <AssistantContext value={{ ...closed, available: true, open: true, ...state }}>{children}</AssistantContext>;
}

/** Placed by a screen that shows a record its address does not name, e.g. the first chat of the Inbox. */
export function AssistantRecord({ path }: { readonly path: string }) {
  const { setShownRecord } = useAssistant();
  useEffect(() => {
    setShownRecord(path);
    return () => setShownRecord(null);
  }, [path, setShownRecord]);
  return null;
}
