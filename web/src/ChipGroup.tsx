import type { KeyboardEvent } from "react";
import { useEffect, useRef } from "react";

/** Radio chips with arrow-key movement; disabled chips explain themselves through ``note``. */
export function ChipGroup(props: {
  label: string;
  value: string;
  options: { value: string; label: string; hint?: string; enabled: boolean }[];
  onChange: (v: string) => void;
  note?: string;
}) {
  const { label, value, options, onChange, note } = props;
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const group = e.currentTarget;
    const en = options.filter((o) => o.enabled);
    const i = en.findIndex((o) => o.value === value);
    const n = en[(i + (e.key === "ArrowRight" ? 1 : en.length - 1)) % en.length];
    e.preventDefault();
    if (!n) return;
    onChange(n.value);
    requestAnimationFrame(() => (group.querySelector(`[data-v="${n.value}"]`) as HTMLElement | null)?.focus());
  };
  const hasDisabled = options.some((o) => !o.enabled);
  const rowRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = rowRef.current;
    const btn = row?.querySelector<HTMLElement>('[aria-checked="true"]');
    if (row && btn && row.scrollWidth > row.clientWidth) row.scrollLeft = btn.offsetLeft - row.offsetLeft - row.clientWidth / 2 + btn.offsetWidth / 2;
  }, [value]);
  return (
    <div className="chipgroup" role="radiogroup" aria-label={label} onKeyDown={onKey}>
      <span className="chipgroup-label">{label}</span>
      <div className="chips" ref={rowRef}>
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            data-v={o.value}
            aria-checked={o.value === value}
            tabIndex={o.value === value ? 0 : -1}
            className="chip"
            disabled={!o.enabled}
            onClick={() => onChange(o.value)}
          >
            {o.label}
            {o.hint && <span className="chip-hint">{o.hint}</span>}
          </button>
        ))}
      </div>
      {note && hasDisabled && <span className="chip-note">{note}</span>}
    </div>
  );
}
