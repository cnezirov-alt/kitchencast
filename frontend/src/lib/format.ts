export type Lang = "en" | "az";

export const numLocale = (lang: Lang = "en") => (lang === "az" ? "az-AZ" : "en-US");

export const pct = (x: number | null | undefined, digits = 1, lang: Lang = "en") =>
  x === null || x === undefined
    ? "—"
    : `${new Intl.NumberFormat(numLocale(lang), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(x * 100)}%`;

export const money = (x: number, currency = "AZN", lang: Lang = "en", digits = 2) =>
  `${new Intl.NumberFormat(numLocale(lang), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(x)} ${currency}`;

export const numFmt = (x: number, lang: Lang = "en", maxDigits = 0) =>
  new Intl.NumberFormat(numLocale(lang), { maximumFractionDigits: maxDigits }).format(x);

export const unitLabel = (unit: string, lang: Lang = "en") => {
  const u = unit.toUpperCase();
  if (lang === "az") {
    return ({ UNIT: "əd.", KG: "kq", G: "q", L: "l", ML: "ml" } as Record<string, string>)[u] ?? unit.toLowerCase();
  }
  return ({ UNIT: "pcs", KG: "kg", G: "g", L: "L", ML: "ml" } as Record<string, string>)[u] ?? unit.toLowerCase();
};

export const qty = (x: number, unit: string, lang: Lang = "en") =>
  `${numFmt(x, lang, unit === "UNIT" ? 0 : 3)} ${unitLabel(unit, lang)}`;

const WD_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const WD_AZ = ["B.", "B.e.", "Ç.a.", "Ç.", "C.a.", "C.", "Ş."];
const MO_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MO_AZ = ["Yan", "Fev", "Mar", "Apr", "May", "İyn", "İyl", "Avq", "Sen", "Okt", "Noy", "Dek"];

export const dayLabel = (iso: string, lang: Lang = "en") => {
  const d = new Date(`${iso.slice(0, 10)}T12:00:00Z`);
  const wd = lang === "az" ? WD_AZ[d.getUTCDay()] : WD_EN[d.getUTCDay()];
  const mo = lang === "az" ? MO_AZ[d.getUTCMonth()] : MO_EN[d.getUTCMonth()];
  const day = d.getUTCDate();
  return lang === "az" ? `${wd}, ${day} ${mo}` : `${wd}, ${mo} ${day}`;
};

export const shortDayLabel = (iso: string, lang: Lang = "en") => {
  const d = new Date(`${iso.slice(0, 10)}T12:00:00Z`);
  const mo = lang === "az" ? MO_AZ[d.getUTCMonth()] : MO_EN[d.getUTCMonth()];
  const day = d.getUTCDate();
  return lang === "az" ? `${day} ${mo}` : `${mo} ${day}`;
};

export const dateTimeLabel = (iso: string, lang: Lang = "en") => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const mo = lang === "az" ? MO_AZ[d.getMonth()] : MO_EN[d.getMonth()];
  const day = d.getDate();
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${day} ${mo}, ${hh}:${mm}`;
};

export const addDays = (iso: string, n: number) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};
