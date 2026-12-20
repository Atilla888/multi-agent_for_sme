"use client";

import { useMemo, useRef, useState, type DragEvent, type ReactNode } from "react";
import { useLocale } from "next-intl";
import { Button, StateNotice } from "@/components/ui";
import { intlLocale, type AppLocale } from "@/i18n/locales";
import type { ImportKind, ImportMapping, ImportPreviewDto, ImportResultDto } from "@/services/api/reads";
import { callBff, fileUpload, useWords } from "./client";
import {
  assignColumn, autoMapping, checkTableFile, defaultFields, describeError, describeProblem, fieldLabel, fieldOfColumn,
  missingFields, previewSentence, remapPreview, sameMapping, type PageError, type Translate,
} from "./format";

type Step =
  | { readonly name: "idle" }
  | { readonly name: "reading"; readonly file: File }
  | { readonly name: "check"; readonly file: File; readonly preview: ImportPreviewDto; readonly mapping: ImportMapping; readonly busy: boolean }
  | { readonly name: "done"; readonly result: ImportResultDto };

export interface TableImportProps {
  readonly kind: ImportKind;
  /** Something is already uploaded, so the action reads "Update table". */
  readonly hasData: boolean;
  readonly exampleHref: string;
  /** Optional picture of the expected layout, shown under the upload action. */
  readonly example?: ReactNode;
  readonly onImported: (result: ImportResultDto) => void;
}

/** Upload a table → check how its columns were understood → import. Used for the catalog and for sales history. */
export function TableImport({ kind, hasData, exampleHref, example, onImported }: TableImportProps) {
  const t = useWords();
  const locale = intlLocale(useLocale() as AppLocale);
  const input = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState<Step>({ name: "idle" });
  const [error, setError] = useState<PageError | null>(null);
  const [dragging, setDragging] = useState(false);
  const busy = step.name === "reading" || (step.name === "check" && step.busy);

  async function read(file: File) {
    setError(null);
    const problem = checkTableFile(file);
    if (problem) { setStep({ name: "idle" }); setError({ code: problem, fields: [] }); return; }
    setStep({ name: "reading", file });
    const response = await callBff<unknown>(`/api/imports/${kind}/preview`, fileUpload(file, file.name));
    if (!response.ok) { setStep({ name: "idle" }); setError(response.error); return; }
    const preview = response.data as ImportPreviewDto;
    setStep({ name: "check", file, preview, mapping: autoMapping(preview.columns), busy: false });
  }

  async function confirm() {
    if (step.name !== "check" || step.busy) return;
    setError(null);
    setStep({ ...step, busy: true });
    const query = new URLSearchParams({ mapping: JSON.stringify(step.mapping) });
    const response = await callBff<ImportResultDto>(`/api/imports/${kind}?${query}`, fileUpload(step.file, step.file.name));
    if (!response.ok) { setStep({ ...step, busy: false }); setError(response.error); return; }
    setStep({ name: "done", result: response.data });
    onImported(response.data);
  }

  function chooseFile() {
    if (input.current) { input.current.value = ""; input.current.click(); }
  }

  function drop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file && !busy) void read(file);
  }

  const fileInput = <input ref={input} type="file" accept=".xlsx,.csv" className="sr-only" tabIndex={-1} aria-hidden="true"
    onChange={(event) => { const file = event.target.files?.[0]; if (file) void read(file); }} />;
  const errorNotice = error ? <StateNotice state="known-failure" title={t("errorTitle")} description={describeError(error, kind, t)} /> : null;

  if (step.name === "check") {
    return <div className="knowledge-import">
      {fileInput}
      <CheckStep kind={kind} t={t} locale={locale} preview={step.preview.file_name ? step.preview : { ...step.preview, file_name: step.file.name }} mapping={step.mapping} busy={step.busy}
        onMapping={(mapping) => setStep({ ...step, mapping })} onConfirm={() => void confirm()}
        onAnother={() => { setError(null); setStep({ name: "idle" }); chooseFile(); }} />
      {errorNotice}
    </div>;
  }

  if (step.name === "done") {
    const { result } = step;
    const more = result.skipped_total - result.skipped.length;
    return <div className="knowledge-import">
      {fileInput}
      <StateNotice state="success" title={t(`${kind}.result`, { imported: result.imported, rows: result.rows })} description={t("upload.resultDescription")} />
      {result.skipped_total > 0 ? <details className="knowledge-skipped">
        <summary>{t("upload.skipped", { count: result.skipped_total })}</summary>
        <ul>
          {result.skipped.map((row) => <li key={`${row.line}-${row.code}`}>{t("upload.lineProblem", { line: row.line, problem: describeProblem(row, t) })}</li>)}
          {more > 0 ? <li>{t("upload.skippedMore", { count: more })}</li> : null}
        </ul>
      </details> : null}
      <div className="related-actions"><Button variant="secondary" onClick={() => setStep({ name: "idle" })}>{t("upload.again")}</Button></div>
    </div>;
  }

  return <div className="knowledge-import">
    {fileInput}
    <div className={`knowledge-dropzone${dragging ? " knowledge-dropzone--active" : ""}`}
      onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={drop}>
      <Button onClick={chooseFile} loading={busy} loadingLabel={t("upload.reading")}>{hasData ? t(`${kind}.update`) : t(`${kind}.upload`)}</Button>
      <span className="muted-copy">{t("upload.dropHere")}</span>
      <span className="knowledge-dropzone__formats">{t("upload.formats")}</span>
    </div>
    {errorNotice}
    <p className="muted-copy">{t(`${kind}.hint`)} <a className="context-link" href={exampleHref} download>{t(`${kind}.example`)}</a></p>
    {example}
  </div>;
}

interface CheckStepProps {
  readonly kind: ImportKind;
  readonly t: Translate;
  readonly locale: string;
  readonly preview: ImportPreviewDto;
  readonly mapping: ImportMapping;
  readonly busy: boolean;
  readonly onMapping: (mapping: ImportMapping) => void;
  readonly onConfirm: () => void;
  readonly onAnother: () => void;
}

/** "Check that we read the table correctly": one choice per column, then the first rows as sentences. */
export function CheckStep({ kind, t, locale, preview, mapping, busy, onMapping, onConfirm, onAnother }: CheckStepProps) {
  const fields = preview.fields.length ? preview.fields : defaultFields[kind];
  const rows = useMemo(() => remapPreview(preview, mapping), [preview, mapping]);
  const missing = missingFields(kind, fields, mapping);
  const detected = sameMapping(mapping, autoMapping(preview.columns));
  return <section className="knowledge-check" aria-labelledby={`${kind}-check-title`}>
    <div>
      <h3 id={`${kind}-check-title`}>{t("upload.checkTitle")}</h3>
      <p className="muted-copy">{t("upload.fileSummary", { file: preview.file_name, rows: preview.rows_total })}</p>
    </div>
    <div className="knowledge-check__block">
      <h4>{t("upload.columnsTitle")}</h4>
      <ul className="knowledge-mapping">
        {preview.columns.map((column) => {
          const header = column.header.trim() || t("upload.unnamedColumn", { number: column.index + 1 });
          const samples = [...new Set(column.samples.map((sample) => sample.trim()).filter(Boolean))].slice(0, 2);
          const field = fieldOfColumn(mapping, column.index);
          return <li key={column.index} className="knowledge-mapping__row">
            <div className="knowledge-mapping__source">
              <span>{t("upload.yourColumn", { header })}</span>
              <span className="table-cell-note">{samples.length ? t("upload.samples", { values: samples.join(", ") }) : t("upload.noSamples")}</span>
            </div>
            <span className="knowledge-mapping__arrow" aria-hidden="true">→</span>
            <select className="field__control field__control--select" aria-label={t("upload.columnChoice", { header })} value={field ?? ""} disabled={busy}
              onChange={(event) => onMapping(assignColumn(mapping, column.index, event.target.value || null))}>
              {fields.map((option) => <option key={option.key} value={option.key}>{fieldLabel(kind, option.key, t)}</option>)}
              <option value="">{t("upload.skip")}</option>
            </select>
          </li>;
        })}
      </ul>
      {missing.map((field) => <p key={field} className="knowledge-missing" role="alert">
        {["name", "price", "date"].includes(field) ? t(`upload.missing.${field}`) : t("upload.missing.other", { field: fieldLabel(kind, field, t) })}
      </p>)}
    </div>
    {rows.length ? <div className="knowledge-check__block">
      <h4>{t("upload.previewTitle")}</h4>
      <ol className="knowledge-preview">
        {rows.map((row) => <li key={row.line} className={row.problem ? "knowledge-preview__row knowledge-preview__row--problem" : "knowledge-preview__row"}>
          <span className="knowledge-preview__line">{t("upload.line", { line: row.line })}</span>
          <span>{previewSentence(kind, row.values, t, locale) || "—"}</span>
          {row.problem ? <span className="knowledge-preview__problem">{describeProblem(row.problem, t)}</span> : null}
        </li>)}
      </ol>
      {detected && preview.problems_total > 0 ? <p className="muted-copy">{t("upload.problemsTotal", { count: preview.problems_total })}</p> : null}
    </div> : null}
    <div className="related-actions">
      <Button onClick={onConfirm} disabled={missing.length > 0} loading={busy} loadingLabel={t("upload.importing")}>{t("upload.confirm")}</Button>
      <Button variant="secondary" onClick={onAnother} disabled={busy}>{t("upload.another")}</Button>
    </div>
  </section>;
}
