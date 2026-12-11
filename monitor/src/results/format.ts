export function num(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "—";
  }
  return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
}

export function interval(value: { low?: number | null; high?: number | null } | null | undefined): string {
  if (!value || typeof value.low !== "number" || typeof value.high !== "number") {
    return "—";
  }
  return `${num(value.low)} to ${num(value.high)}`;
}

export function readingLine(value: string | null | undefined): string {
  if (value === "sign-flip passes") {
    return "Sign-flip passes.";
  }
  if (value === "upper bound below delta") {
    return "Upper bound below delta.";
  }
  if (value === "unresolved") {
    return "Unresolved.";
  }
  if (typeof value === "string" && value.trim()) {
    return value;
  }
  return "The reading is not in this batch.";
}
