"use client";

/** A small either/or switch inside a chart header. */
export function ChartSwitch<T extends string>({ label, options, value, onChange }: { readonly label: string; readonly options: readonly { readonly value: T; readonly label: string }[]; readonly value: T; readonly onChange: (value: T) => void }) {
  return <div className="chart-switch" role="group" aria-label={label}>
    {options.map((option) => <button key={option.value} type="button" className="chart-switch__option" aria-pressed={option.value === value} onClick={() => onChange(option.value)}>{option.label}</button>)}
  </div>;
}
