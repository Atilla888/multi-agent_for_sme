"use client";

import { useId, useRef, useState } from "react";
import { Badge, Button, Input, StateNotice, Textarea } from "@/components/ui";
import type { ShopRuleDto } from "@/services/api/reads";
import { callBff, fileUpload, useWords } from "./client";
import { presetOf, rulePresets, type RulePreset } from "./presets";
import { describeError, maxUploadBytes, ruleExtensions, type PageError } from "./format";

export { rulePresets, presetOf, type RulePreset } from "./presets";

const maxAnswer = 20_000;

/** Splits saved rules into the ready cards they fill and the owner's own questions. */
export function sortRules(rules: readonly ShopRuleDto[]): { readonly presets: Partial<Record<RulePreset, ShopRuleDto>>; readonly custom: readonly ShopRuleDto[] } {
  const presets: Partial<Record<RulePreset, ShopRuleDto>> = {};
  const custom: ShopRuleDto[] = [];
  for (const rule of rules) {
    const preset = presetOf(rule.question);
    if (preset && !presets[preset]) presets[preset] = rule; else custom.push(rule);
  }
  return { presets, custom };
}

export function ShopRules({ initial, onChanged }: { readonly initial: readonly ShopRuleDto[]; readonly onChanged: () => void }) {
  const t = useWords();
  const [rules, setRules] = useState<readonly ShopRuleDto[]>(initial);
  const [drafts, setDrafts] = useState<readonly number[]>([]);
  const nextDraft = useRef(1);
  const { presets, custom } = sortRules(rules);

  function saved(rule: ShopRuleDto) {
    setRules((current) => current.some((item) => item.id === rule.id) ? current.map((item) => item.id === rule.id ? rule : item) : [...current, rule]);
    onChanged();
  }
  function deleted(id: string) {
    setRules((current) => current.filter((item) => item.id !== id));
    onChanged();
  }

  return <div className="knowledge-rules">
    {rulePresets.map((preset) => <RuleCard key={preset} preset={preset} rule={presets[preset] ?? null} onSaved={saved} onDeleted={deleted} />)}
    {custom.map((rule) => <RuleCard key={rule.id} rule={rule} onSaved={saved} onDeleted={deleted} />)}
    {drafts.map((draft) => <RuleCard key={`draft-${draft}`} rule={null}
      onSaved={(rule) => { setDrafts((current) => current.filter((item) => item !== draft)); saved(rule); }}
      onDeleted={() => undefined} onCancel={() => setDrafts((current) => current.filter((item) => item !== draft))} />)}
    <div className="related-actions">
      <Button variant="secondary" onClick={() => { const id = nextDraft.current++; setDrafts((current) => [...current, id]); }}>{t("rules.custom")}</Button>
    </div>
  </div>;
}

interface RuleCardProps {
  /** A ready card; without it the card is one of the owner's own questions. */
  readonly preset?: RulePreset;
  readonly rule: ShopRuleDto | null;
  readonly onSaved: (rule: ShopRuleDto) => void;
  readonly onDeleted: (id: string) => void;
  /** Only for a new, unsaved own question. */
  readonly onCancel?: () => void;
}

type Busy = "save" | "delete" | "file" | null;

function RuleCard({ preset, rule, onSaved, onDeleted, onCancel }: RuleCardProps) {
  const t = useWords();
  const [question, setQuestion] = useState(rule?.question ?? "");
  const [answer, setAnswer] = useState(rule?.answer ?? "");
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<PageError | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const uid = useId().replace(/[^A-Za-z0-9_-]/g, "");
  const id = preset ? `rule-${preset}` : rule ? `rule-${rule.id}` : `rule-new-${uid}`;
  const title = preset ? t(`rules.presets.${preset}.question`) : rule ? rule.question : t("rules.customTitle");
  const savedQuestion = preset ? (rule?.question ?? title) : question.trim();
  const unchanged = rule !== null && answer.trim() === rule.answer.trim() && (preset !== undefined || question.trim() === rule.question.trim());
  const state = unchanged ? "saved" : rule === null && !answer.trim() && (preset !== undefined || !question.trim()) ? "empty" : "unsaved";

  async function save() {
    setError(null);
    setInfo(null);
    if (!preset && !question.trim()) return setError({ code: "EMPTY_QUESTION", fields: [] });
    if (!answer.trim()) return rule ? void remove() : setError({ code: "EMPTY_ANSWER", fields: [] });
    if (answer.trim().length > maxAnswer) return setError({ code: "TOO_LONG", fields: [] });
    setBusy("save");
    const body = JSON.stringify({ question: savedQuestion, answer: answer.trim() });
    const response = await callBff<ShopRuleDto>(rule ? `/api/rules/${encodeURIComponent(rule.id)}` : "/api/rules", { method: rule ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body });
    setBusy(null);
    if (!response.ok) return setError(response.error);
    setAnswer(response.data.answer);
    onSaved(response.data);
  }

  async function remove() {
    if (!rule || !window.confirm(t("rules.confirmClear", { question: rule.question }))) return;
    setError(null);
    setInfo(null);
    setBusy("delete");
    const response = await callBff<unknown>(`/api/rules/${encodeURIComponent(rule.id)}`, { method: "DELETE" });
    setBusy(null);
    if (!response.ok) return setError(response.error);
    setAnswer("");
    onDeleted(rule.id);
  }

  async function insertFrom(file: File) {
    setError(null);
    setInfo(null);
    const name = file.name.toLowerCase();
    if (!ruleExtensions.some((extension) => name.endsWith(extension))) return setError({ code: "UNSUPPORTED_FILE", fields: [] });
    if (file.size === 0) return setError({ code: "EMPTY_FILE", fields: [] });
    if (file.size > maxUploadBytes) return setError({ code: "TOO_LARGE", fields: [] });
    setBusy("file");
    const response = await callBff<{ text: string }>("/api/rules/extract", fileUpload(file, file.name));
    setBusy(null);
    if (!response.ok) return setError(response.error);
    setAnswer(typeof response.data?.text === "string" ? response.data.text.trim() : "");
    setInfo(t("rules.fileInserted", { file: file.name }));
  }

  return <section className="knowledge-rule" aria-labelledby={`${id}-title`}>
    <header className="knowledge-rule__header">
      <h3 id={`${id}-title`}>{title}</h3>
      <Badge tone={state === "saved" ? "success" : state === "empty" ? "neutral" : "warning"}>{t(`rules.${state}`)}</Badge>
    </header>
    {preset ? <p className="muted-copy">{t(`rules.presets.${preset}.hint`)}</p> : <Input id={`${id}-question`} label={t("rules.questionLabel")} value={question} maxLength={300}
      placeholder={t("rules.questionPlaceholder")} onChange={(event) => setQuestion(event.target.value)} disabled={busy !== null} />}
    <Textarea id={`${id}-answer`} label={t("rules.answerLabel")} value={answer} rows={3} maxLength={maxAnswer}
      onChange={(event) => setAnswer(event.target.value)} disabled={busy !== null} />
    <input ref={fileInput} type="file" accept=".txt,.md,.docx" className="sr-only" tabIndex={-1} aria-hidden="true"
      onChange={(event) => { const file = event.target.files?.[0]; if (file) void insertFrom(file); }} />
    {info ? <p className="muted-copy" role="status">{info}</p> : null}
    {error ? <StateNotice state="known-failure" title={t("errorTitle")} description={describeError(error, null, t)} /> : null}
    <div className="knowledge-rule__actions">
      <Button onClick={() => void save()} disabled={busy !== null || state !== "unsaved"} loading={busy === "save"} loadingLabel={t("rules.saving")}>{t("rules.save")}</Button>
      <button type="button" className="knowledge-link-button" disabled={busy !== null}
        onClick={() => { if (fileInput.current) { fileInput.current.value = ""; fileInput.current.click(); } }}>{busy === "file" ? t("rules.readingFile") : t("rules.fromFile")}</button>
      {rule ? <Button variant="ghost" onClick={() => void remove()} disabled={busy !== null} loading={busy === "delete"} loadingLabel={t("rules.deleting")}>{preset ? t("rules.clear") : t("rules.remove")}</Button> : null}
      {onCancel ? <Button variant="ghost" onClick={onCancel} disabled={busy !== null}>{t("rules.cancel")}</Button> : null}
    </div>
  </section>;
}
