"use client";

import { useCallback, useId, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, ChannelIcon, Input, StateNotice } from "@/components/ui";
import { intlLocale } from "@/i18n/locales";
import { describeWhen } from "@/features/integration/knowledge/format";
import type { ChannelsDto, ChannelStatusDto, MessengerChannel } from "@/services/api/reads";
import { channelError, channelFields, keySteps, metaSteps, orderedChannels, serviceOf, type ChannelErrorCode, type ChannelField } from "./model";

type Words = (key: string, values?: Record<string, string | number>) => string;

/** Translator for integrations.* that also takes keys built at run time (channel, step). */
function useWords(): Words {
  const t = useTranslations("administration.integrations");
  return useCallback((key: string, values?: Record<string, string | number>) => (t as unknown as Words)(key, values), [t]);
}

type Result = { readonly ok: true; readonly data: unknown } | { readonly ok: false; readonly code: ChannelErrorCode };

async function call(url: string, init?: RequestInit): Promise<Result> {
  let response: Response;
  try {
    response = await fetch(url, { cache: "no-store", ...init });
  } catch {
    return { ok: false, code: "UNAVAILABLE" };
  }
  const body: unknown = response.status === 204 ? null : await response.json().catch(() => null);
  return response.ok ? { ok: true, data: body } : { ok: false, code: channelError(response.status, body) };
}

const pathOf = (channel: MessengerChannel) => `/api/channels/${channel.toLowerCase()}`;

export interface ChannelsBoardProps {
  readonly initial: ChannelsDto;
  /** The signed-in account is the owner: only the owner sees the forms (the backend refuses everyone else). */
  readonly canManage: boolean;
  /** Fixed "now" for tests; the page uses the current time. */
  readonly now?: Date;
}

/** The three messenger cards. Each one connects and disconnects on its own and updates in place. */
export function ChannelsBoard({ initial, canManage, now: fixedNow }: ChannelsBoardProps) {
  const t = useWords();
  const [now] = useState(() => fixedNow ?? new Date());
  const [items, setItems] = useState(() => orderedChannels(initial));
  const replace = useCallback((item: ChannelStatusDto) => setItems((current) => current.map((entry) => entry.channel === item.channel ? item : entry)), []);
  return <div className="channel-board">
    {canManage ? null : <StateNotice state="permission-denied" title={t("ownerOnly.title")} description={t("ownerOnly.description")} />}
    <div className="channel-grid">
      {items.map((item) => <ChannelCard key={item.channel} item={item} publicUrlReady={initial.public_url_ready} canManage={canManage} now={now} onChange={replace} />)}
    </div>
  </div>;
}

interface ChannelCardProps {
  readonly item: ChannelStatusDto;
  readonly publicUrlReady: boolean;
  readonly canManage: boolean;
  readonly now: Date;
  readonly onChange: (item: ChannelStatusDto) => void;
}

function ChannelCard({ item, publicUrlReady, canManage, now, onChange }: ChannelCardProps) {
  const t = useWords();
  const name = t(`channels.${item.channel}`);
  const titleId = `channel-${item.channel.toLowerCase()}-title`;
  return <Card className={`channel-card${item.connected ? " channel-card--connected" : ""}`} aria-labelledby={titleId}>
    <CardHeader>
      <div className="channel-card__title"><ChannelIcon channel={item.channel} size={20} /><CardTitle id={titleId}>{name}</CardTitle></div>
      <Badge tone={item.connected ? "success" : "neutral"}>{item.connected ? t("connected") : t("notConnected")}</Badge>
    </CardHeader>
    <CardContent className="channel-card__body">
      <p className="channel-card__pitch">{t(`pitch.${item.channel}`)}</p>
      {item.connected
        ? <ConnectedChannel item={item} publicUrlReady={publicUrlReady} canManage={canManage} now={now} onChange={onChange} />
        : canManage ? <ConnectForm channel={item.channel} onConnected={onChange} /> : null}
    </CardContent>
  </Card>;
}

function ConnectForm({ channel, onConnected }: { readonly channel: MessengerChannel; readonly onConnected: (item: ChannelStatusDto) => void }) {
  const t = useWords();
  const fields = channelFields[channel];
  const [values, setValues] = useState<Record<string, string>>({});
  const [shown, setShown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ChannelErrorCode | null>(null);
  const uid = useId().replace(/[^A-Za-z0-9_-]/g, "");
  const label = (field: ChannelField) => "meta" in field.label ? field.label.meta : t(field.label.words);

  async function connect() {
    setError(null);
    const body: Record<string, string> = {};
    for (const field of fields) {
      const value = (values[field.name] ?? "").trim();
      if (!value) return setError("EMPTY_FIELD");
      if (value.length > 4096) return setError("TOO_LONG");
      body[field.name] = value;
    }
    setBusy(true);
    const result = await call(pathOf(channel), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    setBusy(false);
    if (!result.ok) return setError(result.code);
    setValues({});
    onConnected(result.data as ChannelStatusDto);
  }

  return <form className="channel-connect" autoComplete="off" onSubmit={(event) => { event.preventDefault(); void connect(); }}>
    <div className="channel-steps">
      <h3 className="channel-steps__title">{t("howTo")}</h3>
      <ol>{keySteps[channel].map((step) => <li key={step}>{t(`steps.${channel}.${step}`)}</li>)}</ol>
    </div>
    {fields.map((field) => <Input key={field.name} id={`channel-${uid}-${field.name}`} name={field.name} label={label(field)}
      type={shown ? "text" : "password"} autoComplete="off" spellCheck={false} maxLength={4096} disabled={busy}
      value={values[field.name] ?? ""} onChange={(event) => setValues((current) => ({ ...current, [field.name]: event.target.value }))} />)}
    {error ? <StateNotice state="known-failure" title={t("errors.title")} description={t(`errors.${error}`, { service: serviceOf(channel) })} /> : null}
    <div className="channel-actions">
      <Button type="submit" loading={busy} loadingLabel={t("connecting")}>{t("connect")}</Button>
      <Button type="button" variant="ghost" onClick={() => setShown((value) => !value)} aria-pressed={shown}>{shown ? t("fields.hide") : t("fields.show")}</Button>
    </div>
  </form>;
}

function ConnectedChannel({ item, publicUrlReady, canManage, now, onChange }: ChannelCardProps) {
  const t = useWords();
  const locale = intlLocale(useLocale());
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ChannelErrorCode | null>(null);
  const name = t(`channels.${item.channel}`);
  const last = item.last_message_at ? describeWhen(item.last_message_at, now, locale) : null;

  async function disconnect() {
    setError(null);
    setBusy(true);
    const result = await call(pathOf(item.channel), { method: "DELETE" });
    setBusy(false);
    if (!result.ok) return setError(result.code);
    setConfirming(false);
    onChange({ channel: item.channel, connected: false, account: null, connected_at: null, last_message_at: null, setup: null });
  }

  return <div className="channel-connected">
    {item.account ? <p className="channel-connected__account"><span className="muted-copy">{t(`account.${item.channel}`)}</span> <strong>{item.account}</strong></p> : null}
    <p className="muted-copy">{last ? t(`lastMessage.${last.day}`, { date: last.date, time: last.time }) : t("noMessages")}</p>
    {item.channel !== "TELEGRAM" && item.setup ? <MetaStep channel={item.channel} callbackUrl={publicUrlReady ? item.setup.callback_url : null} verifyToken={item.setup.verify_token} done={item.last_message_at !== null} /> : null}
    {error ? <StateNotice state="known-failure" title={t("errors.title")} description={t(`errors.${error}`, { service: serviceOf(item.channel) })} /> : null}
    {canManage ? confirming
      ? <div className="channel-confirm" role="group" aria-label={t("disconnect")}>
          <p>{t("confirmDisconnect", { channel: name })}</p>
          <div className="channel-actions">
            <Button variant="destructive" onClick={() => void disconnect()} loading={busy} loadingLabel={t("disconnecting")}>{t("confirmYes")}</Button>
            <Button variant="ghost" onClick={() => { setConfirming(false); setError(null); }} disabled={busy}>{t("cancel")}</Button>
          </div>
        </div>
      : <div className="channel-actions"><Button variant="secondary" onClick={() => setConfirming(true)}>{t("disconnect")}</Button></div>
      : null}
  </div>;
}

/**
 * The two values the owner pastes once into Meta. Highlighted until the first message arrives;
 * afterwards folded away, still there if the owner needs them again.
 */
function MetaStep({ channel, callbackUrl, verifyToken, done }: { readonly channel: Exclude<MessengerChannel, "TELEGRAM">; readonly callbackUrl: string | null; readonly verifyToken: string; readonly done: boolean }) {
  const t = useWords();
  const body = callbackUrl === null
    ? <StateNotice state="not-configured" title={t("meta.noAddress.title")} description={t("meta.noAddress.description")} />
    : <>
        <ol>{metaSteps[channel].map((step) => <li key={step}>{t(`meta.steps.${channel}.${step}`)}</li>)}</ol>
        <CopyValue label="Callback URL" value={callbackUrl} />
        <CopyValue label="Verify token" value={verifyToken} />
      </>;
  return done
    ? <details className="channel-meta channel-meta--done"><summary>{t("meta.doneTitle")}</summary>{body}</details>
    : <section className="channel-meta" aria-label={t("meta.title")}><h3 className="channel-meta__title">{t("meta.title")}</h3>{body}</section>;
}

function CopyValue({ label, value }: { readonly label: string; readonly value: string }) {
  const t = useWords();
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const id = `channel-copy-${useId().replace(/[^A-Za-z0-9_-]/g, "")}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
      window.setTimeout(() => setState("idle"), 2000);
    } catch {
      (document.getElementById(id) as HTMLInputElement | null)?.select();
      setState("failed");
    }
  }

  return <div className="channel-copy">
    <Input id={id} label={label} value={value} readOnly onFocus={(event) => event.currentTarget.select()} spellCheck={false} />
    <Button variant="secondary" onClick={() => void copy()} aria-label={`${t("meta.copy")}: ${label}`}>{state === "copied" ? t("meta.copied") : t("meta.copy")}</Button>
    {state === "failed" ? <p className="muted-copy" role="status">{t("meta.copyFailed")}</p> : null}
  </div>;
}
