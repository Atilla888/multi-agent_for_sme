"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useLocale, useTranslations } from "next-intl";
import { AssistantRecord } from "@/components/assistant/AssistantProvider";
import { PageHeader } from "@/components/layout/PageHeader";
import { initials } from "@/components/layout/sessionDisplay";
import { Avatar, Button, ChannelBadge, ChannelIcon, EmptyState, StateNotice, StatusBadge, Textarea, channelNames } from "@/components/ui";
import { avatarHue } from "@/components/ui/Avatar";
import { intlLocale, type AppLocale } from "@/i18n/locales";
import type { ConversationMessageDto, ConversationRunDto, ConversationSummaryDto } from "@/services/api/reads";
import type { ProductState } from "@/types/states";
import { channels, type ConversationsRead } from "./adapters";
import { ChannelNotConnected } from "./ChannelNotConnected";
import { conversationState } from "./conversationState";
import { orderDraft } from "./orderDraft";
import "@/styles/orders.css";

export { conversationState };

const filters = ["all", "OPEN", "ESCALATED", "CLOSED"] as const;
const messageStatuses = ["PENDING_DELIVERY", "DELIVERED", "FAILED", "RECEIVED", "PROCESSING", "PROCESSED", "DELIVERY_UNKNOWN"] as const;

/** Inbox link that keeps the other filter: status and channel combine. */
function inboxHref(status: string, channel: string): string {
  const params = new URLSearchParams();
  if (status !== "all") params.set("status", status);
  if (channel !== "all") params.set("channel", channel);
  const query = params.toString();
  return query ? `/conversations?${query}` : "/conversations";
}

/** Time today, otherwise day and month, in the business time zone and the chosen language. */
function when(value: string | null, locale: string): string {
  if (!value) return "";
  const date = new Date(value);
  const today = new Date();
  const sameDay = date.toDateString() === today.toDateString();
  return sameDay ? date.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Almaty" }) : date.toLocaleDateString(locale, { day: "numeric", month: "short", timeZone: "Asia/Almaty" });
}

type InboxTranslator = ReturnType<typeof useTranslations<"integration">>;

/** Who answered a run: the agent role(s) the router chose, a person on handoff, else "Assistant". */
function agentName(t: InboxTranslator, run?: Pick<ConversationRunDto, "agents" | "status">): string {
  // Which agent answered: two names when the router split the message, a person on handoff.
  if (run?.agents.length) return run.agents.map((role) => t(`inbox.agentRole.${role}`)).join(" + ");
  if (run?.status === "WAITING_HUMAN") return t("inbox.humanOperator");
  return t("inbox.assistant");
}

function handler(t: InboxTranslator, item: Pick<ConversationSummaryDto, "active_agent" | "status">): string {
  if (item.status === "ESCALATED") return t("inbox.humanOperator");
  return item.active_agent ? t("inbox.assistant") : t("inbox.waiting");
}

function deliveryState(t: InboxTranslator, status: string): string {
  const known = messageStatuses.find((candidate) => candidate === status);
  return known ? t(`inbox.messageStatus.${known}`) : status;
}

/** Inline editing of a sent reply; owned by the screen so only one message edits at a time. */
interface EditControls {
  readonly editing: boolean;
  readonly draft: string;
  readonly saving: boolean;
  readonly notifyWhatsApp: boolean;
  readonly isWhatsApp: boolean;
  readonly onStart: () => void;
  readonly onChange: (value: string) => void;
  readonly onToggleNotify: (checked: boolean) => void;
  readonly onCancel: () => void;
  readonly onSave: () => void;
}

/** One timeline entry: the customer's message, or a reply with its delivery state; replies can be edited. */
function TimelineEntry({ message, customer, agent, edit }: { readonly message: ConversationMessageDto; readonly customer: string; readonly agent: string; readonly edit: EditControls }) {
  const t = useTranslations("integration");
  const locale = intlLocale(useLocale());
  const inbound = message.direction === "INBOUND";
  const name = inbound ? customer : agent;
  return <article className={`timeline-entry ${inbound ? "message--customer" : "message--agent"}`} aria-label={inbound ? t("inbox.customerMessage", { name: customer }) : t("inbox.assistantMessage")}>
    <Avatar variant={inbound ? "person" : "agent"} accessibleName={name} initials={initials(customer)} />
    <div className="timeline-entry__body">
      <header className="timeline-entry__who">
        <strong>{name}</strong>
        {inbound ? <span>{t("inbox.customer")}</span> : null}
        {message.edited ? <span className="message__edited">{t("inbox.edit.edited")}</span> : null}
        <time>{when(message.created_at, locale)}</time>
        {!inbound && !edit.editing ? <button type="button" className="message__edit-btn" onClick={edit.onStart} title={t("inbox.edit.label")} aria-label={t("inbox.edit.label")}>{t("inbox.edit.button")}</button> : null}
      </header>
      {edit.editing ? <div className="message__editor">
        <textarea
          className="message__edit-input"
          aria-label={t("inbox.edit.label")}
          value={edit.draft}
          onChange={(event) => edit.onChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") { event.preventDefault(); edit.onCancel(); }
            else if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); edit.onSave(); }
          }}
          rows={2}
          maxLength={2000}
          disabled={edit.saving}
          autoFocus
        />
        {edit.isWhatsApp ? <label className="message__edit-check">
          <input type="checkbox" checked={edit.notifyWhatsApp} onChange={(event) => edit.onToggleNotify(event.target.checked)} disabled={edit.saving} />
          <span>{t("inbox.edit.notifyWhatsApp")}</span>
        </label> : null}
        <div className="message__edit-actions">
          <Button type="button" variant="primary" loading={edit.saving} loadingLabel={t("inbox.edit.saving")} disabled={edit.saving || !edit.draft.trim()} onClick={edit.onSave}>{t("inbox.edit.save")}</Button>
          <Button type="button" variant="secondary" disabled={edit.saving} onClick={edit.onCancel}>{t("inbox.edit.cancel")}</Button>
        </div>
      </div> : <p className="message-bubble">{message.body}</p>}
      {!inbound ? <span className={`message__delivery-state${message.status === "FAILED" ? " message__delivery" : ""}`}>{deliveryState(t, message.status)}</span> : null}
    </div>
  </article>;
}

/** Inbox backed by the live conversation API: WhatsApp and other connected channels, kept in sync over SSE. */
export function RealConversationsScreen({ model }: { readonly model: ConversationsRead }) {
  const t = useTranslations("integration");
  const states = useTranslations("states");
  const language = useLocale() as AppLocale;
  const locale = intlLocale(language);
  const draft = model.draftOrder ? orderDraft(t, language, model.draftOrder) : "";

  const [prevModel, setPrevModel] = useState(model);
  const [liveModel, setLiveModel] = useState<ConversationsRead>(model);
  const [replyBody, setReplyBody] = useState(draft);
  const [sending, setSending] = useState(false);
  const [liveLost, setLiveLost] = useState(false);
  const [sendNotice, setSendNotice] = useState<{ state: ProductState; title: string; description: string } | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [editSaving, setEditSaving] = useState(false);
  const [editNotifyWhatsApp, setEditNotifyWhatsApp] = useState(true);
  const [confirmClear, setConfirmClear] = useState(false);
  const [clearing, setClearing] = useState(false);
  const threadRef = useRef<HTMLDivElement | null>(null);
  const refreshInFlightRef = useRef(false);
  const refreshPendingRef = useRef(false);

  // A new server render (navigation, filter change) replaces the live copy.
  if (prevModel !== model) {
    setPrevModel(model);
    setLiveModel(model);
    // Text written for one customer must never stay in the field of another.
    if (draft || prevModel.selected?.conversation.id !== model.selected?.conversation.id) setReplyBody(draft);
    setSendNotice(null);
    setEditingMessageId(null);
    setConfirmClear(false);
  }

  const selectedId = liveModel.selected?.conversation.id ?? "";
  const statusParam = liveModel.status === "all" ? "" : liveModel.status;
  const channel = liveModel.channel ?? "all";
  const channelParam = channel === "all" ? "" : channel;

  const refreshConversations = useCallback(async () => {
    if (refreshInFlightRef.current) {
      refreshPendingRef.current = true;
      return;
    }
    refreshInFlightRef.current = true;
    try {
      do {
        refreshPendingRef.current = false;
        const params = new URLSearchParams();
        if (statusParam) params.set("status", statusParam);
        if (channelParam) params.set("channel", channelParam);
        if (selectedId) params.set("selected", selectedId);
        const response = await fetch(`/api/conversations?${params.toString()}`, { cache: "no-store" });
        if (response.ok) setLiveModel((await response.json()) as ConversationsRead);
      } while (refreshPendingRef.current);
    } finally {
      refreshInFlightRef.current = false;
    }
  }, [selectedId, statusParam, channelParam]);

  const refreshRef = useRef(refreshConversations);
  useEffect(() => {
    refreshRef.current = refreshConversations;
  }, [refreshConversations]);

  useEffect(() => {
    const triggerRefresh = () => {
      void refreshRef.current().catch(() => {
        // Ignore transient network errors during live sync.
      });
    };

    let source: EventSource | null = null;
    if (typeof EventSource !== "undefined") {
      source = new EventSource("/api/conversations/stream");
      source.addEventListener("connected", () => setLiveLost(false));
      source.addEventListener("conversation_updated", () => triggerRefresh());
      source.onopen = () => {
        setLiveLost(false);
        triggerRefresh();
      };
      source.onerror = () => setLiveLost(true);
    }

    const onVisibility = () => {
      if (document.visibilityState === "visible") triggerRefresh();
    };
    document.addEventListener("visibilitychange", onVisibility);

    // Lightweight safety fallback in case the SSE stream drops temporarily.
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "visible") return;
      triggerRefresh();
    }, 30000);

    return () => {
      source?.close();
      document.removeEventListener("visibilitychange", onVisibility);
      window.clearInterval(timer);
    };
  }, []);

  const selected = liveModel.selected;
  const lastMessage = selected?.messages[selected.messages.length - 1];
  const lastMessageId = lastMessage?.id ?? "";

  useEffect(() => {
    const el = threadRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [selectedId, lastMessageId]);

  const customerName = (item: ConversationSummaryDto) => item.customer_name ?? t("inbox.customer");
  const filterLabel = (filter: (typeof filters)[number]) => filter === "ESCALATED" ? states("waiting-human.label") : t(`inbox.filters.${filter}`);

  async function failureNotice(response: Response, title: string, fallback: string) {
    const errorData = (await response.json().catch(() => null)) as { message?: string } | null;
    setSendNotice({ state: response.status === 403 ? "permission-denied" : "known-failure", title, description: errorData?.message ?? fallback });
  }

  async function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const text = replyBody.trim();
    if (!text || sending) return;
    setSending(true);
    setSendNotice(null);
    try {
      const response = await fetch(`/api/conversations/${encodeURIComponent(selected.conversation.id)}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body: text }),
      });
      if (!response.ok) {
        await failureNotice(response, t("inbox.notice.sendFailed"), t("inbox.notice.checkConnection"));
        return;
      }
      const created = (await response.json()) as ConversationMessageDto;
      setReplyBody("");
      if (created.status === "FAILED") {
        const channelName = selected.conversation.channel ? channelNames[selected.conversation.channel] : t("inbox.connectedChannel");
        setSendNotice({ state: "message-delivery-failed", title: t("inbox.notice.deliveryFailed", { channel: channelName }), description: t("inbox.notice.deliveryFailedDescription") });
      }
      await refreshConversations();
    } catch {
      setSendNotice({ state: "dependency-unavailable", title: t("inbox.notice.unreachable"), description: t("inbox.notice.draftKept") });
    } finally {
      setSending(false);
    }
  }

  async function handleSaveEdit() {
    if (!selected || !editingMessageId || editSaving) return;
    const text = editDraft.trim();
    if (!text) return;
    setEditSaving(true);
    setSendNotice(null);
    try {
      const response = await fetch(
        `/api/conversations/${encodeURIComponent(selected.conversation.id)}/messages/${encodeURIComponent(editingMessageId)}`,
        { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ body: text, notify_whatsapp: editNotifyWhatsApp }) },
      );
      if (!response.ok) {
        await failureNotice(response, t("inbox.notice.editFailed"), t("inbox.notice.tryAgain"));
        return;
      }
      setEditingMessageId(null);
      setEditDraft("");
      await refreshConversations();
    } catch {
      setSendNotice({ state: "dependency-unavailable", title: t("inbox.notice.unreachable"), description: t("inbox.notice.editNotSaved") });
    } finally {
      setEditSaving(false);
    }
  }

  async function handleClearHistory() {
    if (!selected || clearing) return;
    setClearing(true);
    setSendNotice(null);
    try {
      const response = await fetch(`/api/conversations/${encodeURIComponent(selected.conversation.id)}/messages`, { method: "DELETE" });
      if (!response.ok) {
        await failureNotice(response, t("inbox.notice.clearFailed"), t("inbox.notice.tryAgain"));
        return;
      }
      setConfirmClear(false);
      setEditingMessageId(null);
      await refreshConversations();
    } catch {
      setSendNotice({ state: "dependency-unavailable", title: t("inbox.notice.unreachable"), description: t("inbox.notice.clearNotDone") });
    } finally {
      setClearing(false);
    }
  }

  const editControls = (message: ConversationMessageDto): EditControls => ({
    editing: editingMessageId === message.id,
    draft: editDraft,
    saving: editSaving,
    notifyWhatsApp: editNotifyWhatsApp,
    isWhatsApp: selected?.conversation.channel === "WHATSAPP" || selected?.conversation.channel === "TELEGRAM",
    onStart: () => { setEditingMessageId(message.id); setEditDraft(message.body); },
    onChange: setEditDraft,
    onToggleNotify: setEditNotifyWhatsApp,
    onCancel: () => { setEditingMessageId(null); setEditDraft(""); },
    onSave: () => void handleSaveEdit(),
  });

  return <div className="feature-page">
    {selected ? <AssistantRecord path={`/conversations/${selected.conversation.id}`} /> : null}
    <PageHeader title={t("titles.Inbox")} source="live" />
    <div className="conversation-layout">
      <aside className="conversation-list" aria-labelledby="conversation-list-title">
        <header className="conversation-list__header"><h2 id="conversation-list-title">{t("inbox.conversations")}</h2><span className="conversation-count">{liveModel.items.length}</span></header>
        <nav className="filter-chips conversation-filters" aria-label={t("inbox.filterLabel")}>{filters.map((filter) => <Link key={filter} className={`filter-chip ${liveModel.status === filter ? "filter-chip--active" : ""}`} href={inboxHref(filter, channel)} aria-current={liveModel.status === filter ? "true" : undefined}>{filterLabel(filter)}</Link>)}</nav>
        <nav className="filter-chips conversation-filters conversation-filters--channels" aria-label={t("inbox.channelFilterLabel")}>
          <Link className={`filter-chip ${channel === "all" ? "filter-chip--active" : ""}`} href={inboxHref(liveModel.status, "all")} aria-current={channel === "all" ? "true" : undefined}>{t("inbox.allChannels")}</Link>
          {channels.map((key) => <Link key={key} className={`filter-chip ${channel === key ? "filter-chip--active" : ""}`} href={inboxHref(liveModel.status, key)} aria-current={channel === key ? "true" : undefined} title={channelNames[key]}><ChannelIcon channel={key} size={12} /><span className="sr-only">{channelNames[key]}</span>{liveModel.channelCounts ? <span className="filter-chip__count">{liveModel.channelCounts[key]}</span> : null}</Link>)}
        </nav>
        {liveModel.items.length ? <nav aria-label={t("inbox.listLabel")}><ul className="conversation-items">{liveModel.items.map((item) => {
          const active = item.id === selected?.conversation.id;
          return <li key={item.id}><Link className={`conversation-row ${active ? "conversation-row--selected" : ""}`.trim()} href={`/conversations/${item.id}`} aria-current={active ? "page" : undefined}>
            <span className={`avatar avatar--hue-${avatarHue(customerName(item))} conversation-row__avatar`} aria-hidden="true">{initials(customerName(item))}</span>
            <span className="conversation-row__top"><strong>{customerName(item)}</strong><time>{when(item.last_at ?? item.updated_at, locale)}</time></span>
            <span className="conversation-row__preview">{item.last_message ?? t("inbox.noMessages")}</span>
            <span className="conversation-row__meta"><ChannelBadge channel={item.channel} fallback={t("inbox.channel")} /><span className="conversation-row__handler">{handler(t, item)}</span><StatusBadge state={conversationState(item)} /></span>
          </Link></li>;
        })}</ul></nav> : <EmptyState title={t("inbox.empty")} description={t("inbox.emptyDescription")} action={<Link className="context-link" href="/integrations">{t("inbox.connectChannel")}</Link>} />}
      </aside>
      {selected ? <>
        <section className="conversation-workspace" aria-labelledby="conversation-title">
          <header className="conversation-workspace__header">
            <span className={`avatar avatar--hue-${avatarHue(customerName(selected.conversation))}`} aria-hidden="true">{initials(customerName(selected.conversation))}</span>
            <div><h2 id="conversation-title">{customerName(selected.conversation)}</h2><p className="details-grid__inline"><ChannelBadge channel={selected.conversation.channel} fallback={t("inbox.connectedChannel")} /> · {t("inbox.messageCount", { count: selected.messages.length })}</p></div>
            <span className="conversation-workspace__actions">
              <StatusBadge state={conversationState(selected.conversation)} />
              {confirmClear ? <span className="conversation-clear-confirm">
                <Button type="button" variant="destructive" loading={clearing} loadingLabel={t("inbox.clear.clearing")} onClick={() => void handleClearHistory()}>{t("inbox.clear.confirm")}</Button>
                <Button type="button" variant="secondary" disabled={clearing} onClick={() => setConfirmClear(false)}>{t("inbox.clear.cancel")}</Button>
              </span> : <Button type="button" variant="ghost" disabled={selected.messages.length === 0 || clearing} onClick={() => setConfirmClear(true)}>{t("inbox.clear.button")}</Button>}
            </span>
          </header>
          <div ref={threadRef} className="message-thread" aria-label={t("inbox.messages")}>
            {selected.messages.length
              ? selected.messages.map((message) => <TimelineEntry key={message.id} message={message} customer={customerName(selected.conversation)} agent={agentName(t)} edit={editControls(message)} />)
              : <EmptyState title={t("inbox.emptyThread")} description={t("inbox.emptyThreadDescription")} />}
          </div>
          {sendNotice ? <StateNotice state={sendNotice.state} title={sendNotice.title} description={sendNotice.description} /> : null}
          {selected.channel_connected === false && selected.conversation.channel ? <div className="conversation-warning"><ChannelNotConnected channel={selected.conversation.channel} /></div> : null}
          <form className="conversation-composer" aria-label={t("inbox.composer.label")} onSubmit={handleSend}>
            <Textarea id="conversation-message" label={t("inbox.composer.label")} value={replyBody} onChange={(event) => setReplyBody(event.target.value)} placeholder={t("inbox.composer.placeholder")} rows={draft ? 4 : 2} maxLength={2000} disabled={sending} />
            <Button type="submit" loading={sending} loadingLabel={t("inbox.composer.sending")} disabled={sending || !replyBody.trim()}>{t("inbox.composer.send")}</Button>
            <p className="muted-copy">
              {draft && replyBody === draft ? <>{t("inbox.composer.draftNote")} </> : null}
              {selected.channel_connected === false ? null : t("inbox.composer.sentVia", { channel: selected.conversation.channel ? channelNames[selected.conversation.channel] : t("inbox.connectedChannel") })}
              {liveLost ? <> {t("inbox.composer.liveReconnecting")}</> : null}
            </p>
          </form>
        </section>
        <aside className="conversation-context details-panel" aria-labelledby="context-title">
          <section className="details-panel__group">
            <h3 id="context-title">{t("inbox.details")}</h3>
            <dl className="details-grid">
              <div><dt>{t("columns.status")}</dt><dd><StatusBadge state={conversationState(selected.conversation)} /></dd></div>
              <div><dt>{t("inbox.handledBy")}</dt><dd className="details-grid__inline"><Avatar variant={selected.conversation.status === "ESCALATED" ? "person" : "agent"} accessibleName={handler(t, selected.conversation)} colorKey="Human Operator" initials={initials(t("inbox.humanOperator"))} />{handler(t, selected.conversation)}</dd></div>
              <div><dt>{t("inbox.channel")}</dt><dd><ChannelBadge channel={selected.conversation.channel} fallback={t("inbox.unknownChannel")} /></dd></div>
              <div><dt>{t("inbox.customer")}</dt><dd><span className="details-grid__value">{customerName(selected.conversation)}</span><Link className="context-link" href={`/customers/${selected.conversation.customer_id}`}>{t("openCustomer")}</Link></dd></div>
              <div><dt>{t("inbox.lastMessage")}</dt><dd><span className="details-grid__value">{when(selected.conversation.last_at, locale)}</span>{lastMessage ? <span className="details-grid__source">{deliveryState(t, lastMessage.status)}</span> : null}</dd></div>
            </dl>
          </section>
          <section className="details-panel__group">
            <h3>{t("inbox.runs")}</h3>
            {selected.runs.length ? <ul className="run-list">{selected.runs.slice(0, 5).map((run) => <li key={run.id} className="run-list__row">
              <span className="details-grid__inline"><Avatar variant="agent" accessibleName={agentName(t, run)} initials="" />{agentName(t, run)}</span>
              <span className="run-list__meta"><StatusBadge state={conversationState({ status: "OPEN", run_status: run.status, outcome: run.outcome })} /><time>{when(run.created_at, locale)}</time>{run.handoff_count ? <span>{t("inbox.handedOverOnce")}</span> : null}</span>
              <span className="run-list__meta">{t(`inbox.mode.${run.mode}`)} · {t(`inbox.confidence.${run.routing_confidence}`)}</span>
            </li>)}</ul> : <p className="muted-copy">{t("inbox.noRuns")}</p>}
          </section>
        </aside>
      </> : <section className="conversation-workspace"><EmptyState title={t("inbox.select")} description={t("inbox.selectDescription")} /></section>}
    </div>
  </div>;
}
