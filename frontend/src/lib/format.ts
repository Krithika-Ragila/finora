// Formatting helpers. Money arrives from the API as exact decimal strings; we group digits
// on the string itself so no floating-point arithmetic ever touches a displayed figure.

export function inr(value: string | null | undefined, opts: { symbol?: boolean } = {}): string {
  if (value === null || value === undefined || value === "") return "Not available";
  const neg = value.startsWith("-");
  const [intPart, dec = "00"] = value.replace("-", "").split(".");
  let grouped = intPart;
  if (intPart.length > 3) {
    const last3 = intPart.slice(-3);
    const rest = intPart.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
    grouped = `${rest},${last3}`;
  }
  const out = `${opts.symbol === false ? "" : "₹"}${grouped}.${dec.padEnd(2, "0").slice(0, 2)}`;
  return neg ? `-${out}` : out;
}

/** For chart geometry only. Never used to compute displayed totals. */
export const toNumber = (v: string | null | undefined) => (v ? Number(v) : 0);

export function date(value: string | null | undefined): string {
  if (!value) return "Not stated";
  const d = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return "";
  return new Date(value).toLocaleString("en-IN", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  });
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export const humanize = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
