"use client";
import { useEffect, useRef, useState, type InputHTMLAttributes } from "react";

type BaseProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "value" | "defaultValue" | "onChange" | "min" | "max">;

export interface NumericInputProps extends BaseProps {
  value: number | null;
  onChange?: (val: number | null) => void;
  onCommit?: (val: number | null) => void;
  min?: number;
  max?: number;
  integer?: boolean;
  nullable?: boolean;
  fallback?: number;
  commitOnEnter?: boolean;
}

function formatNum(v: number | null): string {
  return v == null || !Number.isFinite(v) ? "" : String(v);
}

export function NumericInput({
  value,
  onChange,
  onCommit,
  min,
  max,
  integer = false,
  nullable = false,
  fallback,
  commitOnEnter = false,
  className = "field",
  onFocus,
  onBlur,
  onKeyDown,
  ...rest
}: NumericInputProps) {
  const [draft, setDraft] = useState<string>(() => formatNum(value));
  const focused = useRef(false);

  useEffect(() => {
    if (!focused.current) {
      setDraft(formatNum(value));
    }
  }, [value]);

  const allowNegative = min === undefined || min < 0;

  function resolveValue(raw: string): number | null {
    const cleaned = raw.trim().replace(",", ".");
    if (cleaned === "" || cleaned === "-" || cleaned === "." || cleaned === "-.") {
      if (nullable) return null;
      return fallback ?? (min != null && min > 0 ? min : 0);
    }
    let parsed = Number(cleaned);
    if (!Number.isFinite(parsed)) {
      if (nullable) return null;
      return value ?? fallback ?? (min != null && min > 0 ? min : 0);
    }
    if (integer) parsed = Math.round(parsed);
    if (min != null && parsed < min) parsed = min;
    if (max != null && parsed > max) parsed = max;
    return parsed;
  }

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    let next = e.target.value.replace(/,/g, ".");
    const pattern = integer
      ? allowNegative ? /^-?\d*$/ : /^\d*$/
      : allowNegative ? /^-?\d*\.?\d*$/ : /^\d*\.?\d*$/;

    if (!pattern.test(next)) return;

    if (/^-?0\d/.test(next)) {
      next = next.replace(/^(-?)0+(?=\d)/, "$1");
    }

    setDraft(next);

    if (next === "" || next === "-" || next === "." || next === "-.") {
      if (nullable) onChange?.(null);
      return;
    }

    const parsed = Number(next);
    if (Number.isFinite(parsed)) {
      onChange?.(integer ? Math.round(parsed) : parsed);
    }
  }

  function commitCurrent(raw: string) {
    const resolved = resolveValue(raw);
    setDraft(formatNum(resolved));
    onChange?.(resolved);
    onCommit?.(resolved);
  }

  return (
    <input
      {...rest}
      type="text"
      inputMode={integer ? "numeric" : "decimal"}
      autoComplete="off"
      className={`${className} tabular-nums`}
      value={draft}
      onChange={handleChange}
      onFocus={(e) => {
        focused.current = true;
        onFocus?.(e);
      }}
      onBlur={(e) => {
        focused.current = false;
        commitCurrent(e.target.value);
        onBlur?.(e);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          commitCurrent(draft);
          if (commitOnEnter) e.currentTarget.blur();
        }
        onKeyDown?.(e);
      }}
    />
  );
}
