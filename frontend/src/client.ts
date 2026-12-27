export type Dict = Record<string, any>;
export type Rate = { k: number; n: number; value: number | null };
export type Packet = Record<string, string | number | null>;
export type Answer = {
  probability: number | null;
  band: string;
  warnings: string[];
  triggers: string[];
  model: string;
  policy: string;
  schema: string;
  id: string;
  contributions: { delta: number; field: string }[];
};
export type Data = Dict & {
  models: Dict[];
  fields: Record<string, Dict>;
  sample: [number, number, string, number][];
  stories: Record<string, Packet>;
  log: Dict[];
};
declare global {
  interface Window {
    SNAPSHOT: Data | null;
  }
}
export const pct = (v: number | null, d = 1) =>
  v == null ? "N/A" : (100 * v).toFixed(d) + "%";
export const display = (v: Rate) =>
  v.n ? pct(v.value) + " (" + v.k + "/" + v.n + ")" : "N/A (0 cases)";
export function forecast(data: Data, x: Packet): Answer {
  const model = data.models.find((m) => m.state === "active")!.id;
  const m = data.weights[model],
    policy = data.policy;
  const warnings: string[] = [],
    triggers: string[] = [];
  const vals: number[] = [],
    keys: string[] = [];
  for (const k of [
    "channel",
    "pages",
    "missing",
    "legibility",
    "duplicates",
    "hour",
    "corrections",
    "days",
    "observed_at",
  ]) {
    const f = data.fields[k];
    let v = x[k];
    if (v == null) {
      if (k === "days") {
        v = m.median;
        warnings.push(
          "Days since closure filled with training median (" + v + ")",
        );
      } else {
        triggers.push(f.label + " missing");
        continue;
      }
    }
    if (k === "channel") {
      if (!f.choices.includes(v)) triggers.push("Unseen intake channel");
    } else if (k === "observed_at") {
      const age = Date.now() - Date.parse(String(v));
      if (
        !Number.isFinite(age) ||
        !/(Z|[+-][0-9]{2}:[0-9]{2})$/.test(String(v))
      )
        triggers.push("Invalid feature timestamp with UTC offset");
      else if (age > 86400000)
        triggers.push("Feature timestamp older than 24 hours");
      else if (age < 0) triggers.push("Feature timestamp in the future");
    } else {
      if (Number(v) < f.min || Number(v) > f.max)
        triggers.push(f.label + " outside range " + f.min + "–" + f.max);
      vals.push(Number(v));
      keys.push(k);
    }
  }
  if (!triggers.length && Number(x.duplicates) >= Number(x.pages))
    triggers.push("Duplicate count must be below page count");
  for (const c of data.fields.channel.choices) {
    vals.push(Number(x.channel === c));
    keys.push("channel");
  }
  const parts: Record<string, number> = {};
  let z = m.bias;
  if (!triggers.length)
    vals.forEach((v, i) => {
      z += m.weights[i] * v;
      parts[keys[i]] =
        (parts[keys[i]] || 0) + m.weights[i] * (v - m.center[i]) * m.a;
    });
  const p = triggers.length
    ? null
    : Number((1 / (1 + Math.exp(-(z * m.a + m.b)))).toFixed(8));
  return {
    probability: p,
    band:
      p == null
        ? "Human review"
        : p >= policy.high
          ? "High"
          : p >= policy.elevated
            ? "Elevated"
            : "Routine",
    warnings,
    triggers,
    contributions: Object.entries(parts)
      .map(([field, delta]) => ({ field, delta }))
      .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta)),
    model,
    policy: policy.version,
    schema: "FS-1",
    id: "preview-" + Math.random().toString(36).slice(2, 10),
  };
}
let reader = "";
export async function api(url: string, data?: unknown, writer?: string) {
  if (!reader) reader = (await (await fetch("/api/demo-reader")).json()).key;
  const r = await fetch("/api/" + url, {
    headers: {
      "X-API-Key": writer || reader,
      "Content-Type": "application/json",
    },
    method: data ? "POST" : "GET",
    body: data ? JSON.stringify(data) : undefined,
  });
  const j = await r.json();
  if (!r.ok)
    throw Error(
      typeof j.detail === "string"
        ? j.detail
        : "Check the input types and required fields.",
    );
  return j;
}
export function estimate(rows: Data["sample"], cut: number) {
  const n = rows.length,
    chosen = rows.filter((r) => r[0] >= cut),
    hit = chosen.filter((r) => r[1]).length,
    pos = rows.filter((r) => r[1]).length;
  return [
    chosen.length + " / " + n,
    display({ k: hit, n: pos, value: hit / pos }),
    display({ k: hit, n: chosen.length, value: hit / chosen.length }),
  ];
}
