import type { WindowDef } from "./types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function parts(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return { y: y ?? 1970, m: m ?? 1, d: d ?? 1 };
}

export function fmtDay(iso: string, withYear = false) {
  const p = parts(iso);
  return `${p.d} ${MONTHS[p.m - 1] ?? ""}${withYear ? ` ${p.y}` : ""}`;
}

/** "20–27 Feb 2022" or "27 Jan – 3 Feb 2022" */
export function fmtWindow(w: WindowDef | undefined, withYear = true) {
  if (!w) return "—";
  const a = parts(w.start);
  const b = parts(w.end);
  const year = withYear ? ` ${b.y}` : "";
  if (a.m === b.m) return `${a.d}–${b.d} ${MONTHS[b.m - 1] ?? ""}${year}`;
  return `${a.d} ${MONTHS[a.m - 1] ?? ""} – ${b.d} ${MONTHS[b.m - 1] ?? ""}${year}`;
}

export function fmtWindowShort(w: WindowDef | undefined) {
  return w ? fmtDay(w.start) : "—";
}

export function fmtNum(v: number | null | undefined, digits = 0) {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtPct(v: number | null | undefined, digits = 0) {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}

export function fmtHa(m2: number) {
  return fmtNum(m2 / 10_000, 2);
}

/** Volume in m3 for a depth in mm over an area in m2. */
export function mmToM3(mm: number, areaM2: number) {
  return (mm / 1000) * areaM2;
}

export function fmtVolume(m3: number) {
  if (m3 >= 1_000_000) return `${fmtNum(m3 / 1_000_000, 2)} Mm³`;
  if (m3 >= 10_000) return `${fmtNum(m3 / 1000, 0)} k m³`;
  return `${fmtNum(m3, 0)} m³`;
}

export function daysBetween(fromIso: string, toMs: number) {
  return Math.round((toMs - new Date(fromIso).getTime()) / 86_400_000);
}

export function relDays(iso: string, nowMs: number) {
  const d = daysBetween(iso, nowMs);
  if (d === 0) return "today";
  if (d > 0) return `${d} day${d === 1 ? "" : "s"} ago`;
  return `in ${-d} day${d === -1 ? "" : "s"}`;
}

export function fmtDateTime(iso: string) {
  const d = new Date(iso);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()] ?? ""} ${d.getUTCFullYear()}, ${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} UTC`;
}

export function fmtDuration(s: number) {
  const m = Math.floor(s / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min ${Math.round(s % 60)} s`;
}
