/** The API sends exact ratios as strings ("1/2", "-1/3", "4"); format them for reading. */
export function parseRatio(value: unknown): number | null {
  if (typeof value !== "string" || !/^-?\d+(\/\d+)?$/.test(value)) return null;
  const [numerator, denominator = "1"] = value.split("/");
  const result = Number(numerator) / Number(denominator);
  return Number.isFinite(result) ? result : null;
}

function oneDecimal(value: number): string {
  return String(Math.round(value * 10) / 10);
}

export function formatDays(value: unknown): string | null {
  const days = parseRatio(value);
  return days === null ? null : `${oneDecimal(days)} days`;
}

export function formatPercentChange(value: unknown): string | null {
  const ratio = parseRatio(value);
  if (ratio === null) return null;
  return `${ratio > 0 ? "+" : ""}${oneDecimal(ratio * 100)}%`;
}
