export type RuleMode = "once" | "every" | "dates";

export interface RuleForm {
  mode: RuleMode;
  amount: number;
  unit: "minutes" | "hours" | "days";
  dates: string;
  at: string;
  windowEnabled: boolean;
  windowStart: string;
  windowEnd: string;
  days: number[];
}

export const emptyRule: RuleForm = {
  mode: "once",
  amount: 1,
  unit: "hours",
  dates: "",
  at: "",
  windowEnabled: false,
  windowStart: "09:00",
  windowEnd: "17:00",
  days: [],
};

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** Serialises the form to the JSON string the API stores in `rule`; null means run once. */
export function buildRule(form: RuleForm): string | null {
  if (form.mode === "once") return null;
  const rule: Record<string, unknown> = {};
  if (form.mode === "every") {
    rule.every = { [form.unit]: form.amount };
    if (form.windowEnabled) rule.window = { start: form.windowStart, end: form.windowEnd };
    if (form.days.length > 0) rule.days = [...form.days].sort();
  } else {
    rule.dates = form.dates.split(/[\s,]+/).filter(Boolean);
    if (form.at) rule.at = form.at;
  }
  return JSON.stringify(rule);
}

/** Inverse of buildRule; unknown shapes fall back to "once" so editing never throws. */
export function parseRule(raw: string | null): RuleForm {
  if (!raw) return emptyRule;
  try {
    const data = JSON.parse(raw) as Record<string, unknown>;
    const form: RuleForm = { ...emptyRule };
    if (data.every && typeof data.every === "object") {
      const [unit, amount] = Object.entries(data.every as Record<string, number>)[0] ?? [];
      form.mode = "every";
      if (unit === "minutes" || unit === "hours" || unit === "days") form.unit = unit;
      if (typeof amount === "number") form.amount = amount;
      const window = data.window as { start: string; end: string } | undefined;
      if (window) {
        form.windowEnabled = true;
        form.windowStart = window.start;
        form.windowEnd = window.end;
      }
      if (Array.isArray(data.days)) form.days = data.days as number[];
    } else if (Array.isArray(data.dates)) {
      form.mode = "dates";
      form.dates = (data.dates as string[]).join("\n");
      if (typeof data.at === "string") form.at = data.at;
    }
    return form;
  } catch {
    return emptyRule;
  }
}

export function describeRule(raw: string | null): string {
  if (!raw) return "once";
  const form = parseRule(raw);
  if (form.mode === "every") {
    const parts = [`every ${form.amount} ${form.unit}`];
    if (form.windowEnabled) parts.push(`${form.windowStart}-${form.windowEnd}`);
    if (form.days.length) parts.push([...form.days].sort().map((d) => WEEKDAYS[d]).join(","));
    return parts.join(", ");
  }
  if (form.mode === "dates") {
    const count = form.dates.split(/\s+/).filter(Boolean).length;
    return `${count} date${count === 1 ? "" : "s"}${form.at ? ` at ${form.at}` : ""}`;
  }
  return raw;
}
