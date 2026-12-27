import { useState, useEffect, Fragment, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Layers3,
  SlidersHorizontal,
  GitCompareArrows,
  ScanLine,
  ScrollText,
  ChartNoAxesCombined,
  Download,
  ArrowRight,
  ArrowLeft,
  ChevronRight,
  CheckCircle2,
  CircleAlert,
  Menu,
  X,
  ShieldCheck,
  RotateCcw,
  FlaskConical,
  OctagonPause,
  Database,
} from "lucide-react";
import {
  api,
  forecast,
  estimate,
  display,
  pct,
  type Answer,
  type Data,
  type Dict,
  type Packet,
} from "./client";

const pages = [
  "Model registry",
  "Prediction explorer",
  "Shadow report",
  "Monitoring",
  "Threshold simulator",
  "Evaluation",
  "Audit log",
  "Model card",
];
const icons = [
  Layers3,
  ScanLine,
  GitCompareArrows,
  Activity,
  SlidersHorizontal,
  ChartNoAxesCombined,
  ScrollText,
];
const offline = !!window.SNAPSHOT;
const root = createRoot(document.getElementById("root")!);
let D: Data;
let go: (page: number) => void;
let pick: (k: number) => void;
const fmt = (v: number) => (v == null ? "N/A" : v.toFixed(3));
const n = (x: number) => x.toLocaleString("en-US");
const name = (i: number) => (i ? "Gradient boosting" : "Logistic regression");
const dot = (j: number) => <i className={"dot d" + j} />;
const badge = (s: string) => (
  <span className={"badge " + s.toLowerCase().replaceAll(" ", "-")}>
    {["Blocked", "Hold", "Human review"].includes(s) ? (
      <OctagonPause />
    ) : s === "Shadow" ? (
      <GitCompareArrows />
    ) : (
      <CheckCircle2 />
    )}
    {s}
  </span>
);
function Table({ cols, rows }: { cols: string[]; rows: ReactNode[][] }) {
  return (
    <div
      className="scroll"
      tabIndex={0}
      role="region"
      aria-label={cols.join(", ")}
    >
      <table>
        <thead>
          <tr>
            {cols.map((v) => (
              <th scope="col" key={v}>
                {v}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j} data-label={cols[j]}>
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Panel({
  title,
  sub,
  children,
  action,
}: {
  title: string;
  sub?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section>
      <div className="panelHead">
        <div>
          <h2>{title}</h2>
          {sub && <p>{sub}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
function Note({ children }: { children: ReactNode }) {
  return (
    <div className="note">
      <CircleAlert size={19} />
      <div>{children}</div>
    </div>
  );
}
function Reliability({ q }: { q: Dict }) {
  return (
    <Table
      cols={[
        "Score range",
        "Mean estimate",
        "Observed reviews",
        "95% interval",
      ]}
      rows={q.bins.map((b: Dict) => [
        pct(b.low, 0) + " – " + pct(b.high, 0),
        pct(b.mean),
        display(b.actual),
        b.actual.ci?.map((a: number) => pct(a)).join(" – ") || "No cases",
      ])}
    />
  );
}
function Curve() {
  const [raw, set] = useState(false);
  const values = D.models.map(
    (m, i) => m.manifest.report[raw && i ? "raw" : "overall"],
  );
  return (
    <Panel
      title="Calibration"
      sub="Frozen test · M13–15 · 12,000 mature labels"
      action={
        <select
          aria-label="Challenger calibration"
          value={raw ? "raw" : "cal"}
          onChange={(e) => set(e.target.value === "raw")}
        >
          <option value="cal">Calibrated</option>
          <option value="raw">Raw challenger</option>
        </select>
      }
    >
      <div className="legend">
        {dot(0)}v1 Active {dot(1)}v2 {raw ? "Raw" : "Shadow"}{" "}
        <span className="dash" />
        Ideal
      </div>
      <div className="chart" aria-hidden="true">
        <div className="vertical">Observed review rate</div>
        <div className="plot">
          {[0, 25, 50, 75, 100].map((t) => (
            <Fragment key={t}>
              <div className="rule" style={{ bottom: t + "%" }}>
                <span>{t}%</span>
              </div>
              <div className="tick" style={{ left: t + "%" }}>
                {t}%
              </div>
            </Fragment>
          ))}
          <svg
            width="100%"
            height="100%"
            preserveAspectRatio="none"
            viewBox="0 0 100 100"
          >
            <path
              d="M0 100L100 0"
              strokeDasharray="5 5"
              stroke="#84858e"
              vectorEffect="non-scaling-stroke"
            />
            {values.map((q, j) => (
              <polyline
                key={j}
                className={"line d" + j}
                vectorEffect="non-scaling-stroke"
                points={q.bins
                  .filter((b: Dict) => b.mean != null)
                  .map((b: Dict) =>
                    [b.mean * 100, 100 - 100 * b.actual.value].join(","),
                  )
                  .join(" ")}
              />
            ))}
          </svg>
          {values.map((q, j) =>
            q.bins.map(
              (b: Dict, i: number) =>
                b.mean != null && (
                  <i
                    key={i}
                    className={"mark d" + j}
                    style={{
                      left: b.mean * 100 + "%",
                      bottom: 100 * b.actual.value + "%",
                    }}
                  />
                ),
            ),
          )}
        </div>
        <div className="axis">Predicted probability</div>
      </div>
      <details>
        <summary>View reliability tables</summary>
        {values.map((q, i) => (
          <div key={i}>
            <h3>{name(i)}</h3>
            <Reliability q={q} />
          </div>
        ))}
      </details>
    </Panel>
  );
}
function Gates() {
  const gates = D.shadow.gates;
  return (
    <Panel
      title="Release gates"
      sub="v2 · M16–18 · 5,067 of 6,000 mature"
      action={badge(Object.values(gates).every(Boolean) ? "Pass" : "Blocked")}
    >
      <div className="gates">
        {Object.entries(gates).map(([k, v]) => (
          <div className="between" key={k}>
            <span>{k}</span>
            {v ? (
              <span className="good">
                <CheckCircle2 />
                Pass
              </span>
            ) : (
              <span className="bad">
                <CircleAlert />
                Fail
              </span>
            )}
          </div>
        ))}
      </div>
      <button className="link" onClick={() => go(2)}>
        Inspect shadow report <ArrowRight />
      </button>
    </Panel>
  );
}
function Registry() {
  return (
    <>
      <div className="panel">
        <div className="panelHead">
          <h2>
            Registered models <small>{D.models.length}</small>
          </h2>
          <span className="subtext">
            <Database /> DS-1 · 72,000 synthetic packets
          </span>
        </div>
        <Table
          cols={[
            "Model version",
            "State",
            "ROC AUC",
            "Brier score",
            "Cal. error",
            "Release lead",
            "Details",
          ]}
          rows={D.models.map((m, i) => {
            const q = m.manifest.report.overall;
            return [
              <button className="model" onClick={() => pick(i)}>
                {dot(i)}
                {name(i)} <code>{m.id}</code>
              </button>,
              badge(m.state[0].toUpperCase() + m.state.slice(1)),
              fmt(q.auc),
              fmt(q.brier),
              pct(q.ece),
              m.approver || "Pending",
              <button
                className="link"
                onClick={() => pick(i)}
                aria-label={"Model card " + m.id}
              >
                Card <ChevronRight />
              </button>,
            ];
          })}
        />
        <div className="caption">
          Frozen test · Months 13–15 · 12,000 of 12,000 labels mature
        </div>
      </div>
      <div className="split">
        <Curve />
        <Gates />
      </div>
    </>
  );
}
function Scores({ q }: { q: Dict }) {
  return (
    <>
      <Table
        cols={[
          "Mature scored",
          "ROC AUC",
          "Avg. precision",
          "Brier",
          "Calibration error",
        ]}
        rows={[[n(q.n), fmt(q.auc), fmt(q.ap), fmt(q.brier), pct(q.ece)]]}
      />
      <Table
        cols={["Cutoff", "Queue volume", "Recall", "Precision"]}
        rows={q.thresholds.map((t: Dict) => [
          pct(t.cut),
          display(t.volume),
          display(t.recall),
          display(t.precision),
        ])}
      />
    </>
  );
}
function Slices({ s }: { s: Dict }) {
  return (
    <Table
      cols={["Slice", "Scored", "ROC AUC", "Brier", "Recall at 35%"]}
      rows={Object.entries(s).map(([k, v]) => [
        k,
        v.n,
        fmt(v.auc),
        fmt(v.brier),
        v.insufficient ? "Insufficient data" : display(v.thresholds[0].recall),
      ])}
    />
  );
}
function Card({ i }: { i: number }) {
  const d = D.models[i],
    m = d.manifest,
    q = m.report.overall;
  return (
    <>
      <button className="link" onClick={() => go(0)}>
        <ArrowLeft /> Registry
      </button>
      <Panel
        title={m.algorithm + " · " + d.id}
        sub="Synthetic review planning · Frozen test M13–15 · All labels mature"
        action={badge(i ? "Shadow" : "Active")}
      >
        <p>
          {m.card.use}. {m.card.limit} A seeded formula combines document
          quality, missing fields, channel, timing and packet complexity with a
          random draw. The target is manual review within 14 days.
        </p>
        <Note>
          <b>Leakage prevented.</b> {m.card.excluded} Training rejects this
          field even though it predicts the label perfectly.
        </Note>
        <Scores q={q} />
        <h3>Reliability by score</h3>
        <Reliability q={q} />
      </Panel>
      <Panel
        title="Slice performance"
        sub="At least 80 cases and 15 of each outcome are required."
      >
        <Slices s={m.report.slices} />
      </Panel>
      <Panel
        title="Feature contract"
        sub="Available at intake · 24-hour freshness limit"
      >
        <Table
          cols={["Feature", "Allowed input", "Missing value"]}
          rows={[
            ...Object.values(D.fields).map((f) => [
              f.label,
              f.choices?.join(", ") ||
                (f.type === "timestamp"
                  ? "Timestamp with offset"
                  : f.min + " – " + f.max),
              f.missing,
            ]),
            ["Reviewer minutes", "Post-review leakage", "Excluded"],
          ]}
        />
      </Panel>
      <Panel title="Provenance">
        <p>
          Rollback target · {d.target || "None"} · {m.data} · {m.schema} ·{" "}
          {m.trainer}
        </p>
        <details>
          <summary>Training manifest and history</summary>
          <pre>
            {JSON.stringify(
              {
                ...m,
                report: undefined,
                history: D.log.filter((e) => e.entity === d.id),
              },
              null,
              2,
            )}
          </pre>
        </details>
      </Panel>
    </>
  );
}
function Explorer() {
  const [scenario, choose] = useState("Mail scan"),
    [input, fill] = useState(D.stories[scenario]),
    [answer, show] = useState<Answer | null>(null),
    [error, warn] = useState("");
  function change(x: Packet) {
    fill(x);
    show(null);
    warn("");
  }
  async function run() {
    const { age, ...row } = input;
    row.observed_at =
      age === null
        ? null
        : new Date(Date.now() - Number(age || 0) * 3600000).toISOString();
    try {
      show(offline ? forecast(D, row) : await api("predict", row));
    } catch (e) {
      warn(String(e));
    }
  }
  return (
    <div className="split form">
      <Panel
        title="Synthetic packet"
        sub="Choose a scenario or edit the fields."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          <label>
            Scenario
            <select
              value={scenario}
              onChange={(e) => {
                choose(e.target.value);
                change(D.stories[e.target.value]);
              }}
            >
              {Object.keys(D.stories).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <div className="grid">
            {[
              "channel",
              "pages",
              "missing",
              "legibility",
              "duplicates",
              "hour",
              "corrections",
              "days",
              "observed_at",
            ].map((field) => {
              const f = D.fields[field];
              const k = field === "observed_at" ? "age" : field;
              return (
                <label key={k}>
                  {k === "age" ? "Feature age (hours)" : f.label}
                  {f.choices ? (
                    <select
                      value={String(input[k] || "")}
                      onChange={(e) =>
                        change({ ...input, [k]: e.target.value || null })
                      }
                    >
                      {[...f.choices, "Courier", ""].map((v) => (
                        <option key={v} value={v}>
                          {v || "Missing"}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type="number"
                      step={f.type === "number" ? "any" : "1"}
                      value={
                        input[k] ??
                        (k === "age" && input[k] === undefined ? 0 : "")
                      }
                      placeholder="Missing"
                      onChange={(e) =>
                        change({
                          ...input,
                          [k]:
                            e.target.value === ""
                              ? null
                              : Number(e.target.value),
                        })
                      }
                    />
                  )}
                </label>
              );
            })}
          </div>
          <button className="primary">
            Score packet <ArrowRight />
          </button>
          {error && <p role="alert">{error}</p>}
        </form>
      </Panel>
      <section aria-live="polite">
        <h2>Review estimate</h2>
        {!answer ? (
          <div className="empty">
            <ScanLine size={46} />
            <p>
              Score the packet to see its priority band and the features that
              shaped the estimate.
            </p>
          </div>
        ) : (
          <>
            <div className="big">
              {answer.probability == null
                ? "No score"
                : pct(answer.probability)}
            </div>
            {badge(answer.band)}
            <p>
              {answer.probability == null
                ? "This packet needs human review because it falls outside the feature contract."
                : "This synthetic packet has an estimated " +
                  pct(answer.probability) +
                  " chance of needing manual document review, placing it in the " +
                  answer.band.toLowerCase() +
                  " band under " +
                  answer.policy +
                  "."}
            </p>
            {[...answer.triggers, ...answer.warnings].map((t) => (
              <Note key={t}>{t}</Note>
            ))}
            {answer.contributions.length > 0 && (
              <>
                <h3>Largest contributions</h3>
                {answer.contributions.slice(0, 4).map((t) => (
                  <div className="between" key={t.field}>
                    {D.fields[t.field].label}
                    <b>
                      {t.delta > 0
                        ? "Raised"
                        : t.delta < 0
                          ? "Lowered"
                          : "Neutral"}{" "}
                      · {fmt(t.delta)}
                    </b>
                  </div>
                ))}
                <p>
                  Signed log-odds contributions describe the model. They do not
                  establish causes or provide advice.
                </p>
              </>
            )}
            <code>
              {answer.model} · {answer.schema} · {answer.policy} · {answer.id}
            </code>
          </>
        )}
      </section>
    </div>
  );
}
function Shadow() {
  const r = D.shadow,
    f = r.flips,
    [a, b] = r.quality.map(
      (q: Dict) => q.slices["Small partner"].thresholds[0].recall,
    );
  const report = D.models[1].manifest.report;
  return (
    <>
      <Note>
        <b>Promotion blocked.</b> Small partner recall fell from {display(a)} to{" "}
        {display(b)} at the 35% cutoff. The maximum allowed drop is 5 percentage
        points.
      </Note>
      <div className="split">
        <Panel
          title="Paired predictions"
          sub={
            "M16–18 · " +
            n(r.n) +
            " requests · " +
            n(r.mature) +
            " mature · " +
            n(r.n - r.mature) +
            " pending"
          }
        >
          <Table
            cols={["Measure", "v1 Active", "v2 Shadow"]}
            rows={[
              "ROC AUC",
              "Avg. precision",
              "Brier score",
              "Calibration error",
              "Mature scored",
              "Abstentions",
              "p95 latency",
            ].map((k, i) => [
              k,
              ...r.quality.map(
                (v: Dict, j: number) =>
                  [
                    fmt(v.overall.auc),
                    fmt(v.overall.ap),
                    fmt(v.overall.brier),
                    pct(v.overall.ece),
                    n(v.overall.n),
                    display(r.abstain[j]),
                    fmt(r.latency[j].p95) + " ms",
                  ][i],
              ),
            ])}
          />
          <h3>Band changes · {n(f.n)} scored pairs</h3>
          <div className="bar" aria-hidden="true">
            {["down", "same", "up"].map((k) => (
              <span key={k} style={{ width: (100 * f[k]) / f.n + "%" }} />
            ))}
          </div>
          <div className="between">
            <span>Lower {n(f.down)}</span>
            <span>Same {n(f.same)}</span>
            <span>Higher {n(f.up)}</span>
          </div>
          <p>
            Score correlation {fmt(r.correlation)} · Mean absolute difference{" "}
            {fmt(r.mad)}
          </p>
        </Panel>
        <Gates />
      </div>
      <Panel
        title="Overconfidence check"
        sub="Frozen test · M13–15 · 12,000 mature labels · High band ≥ 65%"
      >
        <Table
          cols={["Challenger", "Mean estimate", "Observed reviews"]}
          rows={["raw", "overall"].map((k, i) => {
            const b = report[k].bands[2];
            return [
              i ? "Calibrated" : "Stress test before calibration",
              pct(b.mean),
              display(b.actual),
            ];
          })}
        />
        <p>
          The stress test deliberately exaggerates the tree margin before
          validation calibration. The high band can contain different packets
          after calibration.
        </p>
      </Panel>
      <Panel
        title="Queue estimates"
        sub="M16–18 · All paired scores, including pending outcomes"
      >
        <Table
          cols={["Cutoff", "Active", "Shadow"]}
          rows={Object.entries(r.candidates).map(([t, v]) => [
            pct(+t),
            ...(v as any[]).map(display),
          ])}
        />
      </Panel>
      <Panel title="Band changes by slice">
        <Table
          cols={["Slice", "Paired", "Lower", "Same", "Higher"]}
          rows={Object.entries(r.slice_flips).map(([k, v]: [string, any]) => [
            k,
            v.n,
            v.down,
            v.same,
            v.up,
          ])}
        />
      </Panel>
    </>
  );
}
function Monitoring() {
  const [channel, set] = useState("Mail scan"),
    [m, period] = useState(13);
  const d = D.monitor[channel],
    p = d.periods[m],
    b = d.periods[m - 1];
  return (
    <>
      <Note>
        In month 13, mail scans became harder to read and had more missing
        fields. Observed review need rose too. The other channels stayed below
        the drift alert limits.
      </Note>
      <Panel
        title="Scanner drift"
        sub="v1 · Seeded monitoring stream · All 14-day windows complete"
      >
        <div className="grid">
          <label>
            Intake channel
            <select value={channel} onChange={(e) => set(e.target.value)}>
              {Object.keys(D.monitor).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <label>
            Comparison
            <select value={m} onChange={(e) => period(+e.target.value)}>
              <option value={13}>M12 → M13 · Scanner change</option>
              <option value={12}>M11 → M12 · Control</option>
            </select>
          </label>
        </div>
        <Table
          cols={[
            "Window",
            "Packets",
            "Reviews among scored",
            "Abstentions",
            "p95 ms",
            "Scoring errors",
          ]}
          rows={[b, p].map((v, j) => [
            "M" + (m - 1 + j),
            v.n,
            display(v.actual),
            display(v.abstained),
            fmt(v.latency.p95),
            display(v.errors),
          ])}
        />
        <h3>Feature and score drift</h3>
        <Table
          cols={[
            "Feature",
            "Before mean",
            "After mean",
            "PSI",
            "Effect",
            "p-value",
            "Status",
          ]}
          rows={Object.entries(d.changes[m]).map(([k, v]: [string, any]) => [
            D.fields[k]?.label || "Review score",
            fmt(v.before),
            fmt(v.after),
            fmt(v.psi),
            fmt(v.effect),
            v.p < 0.001 ? "<0.001" : fmt(v.p),
            v.flag ? "Investigate" : "Stable",
          ])}
        />
        <p>
          Flag when PSI exceeds 0.20 and p is below 0.01. Effect is the KS
          distance for numbers and total variation for channels. Missing values
          are excluded per feature.
        </p>
        <details>
          <summary>Missingness by feature</summary>
          <Table
            cols={["Feature", "Before", "After"]}
            rows={Object.keys(p.missingness).map((k) => [
              D.fields[k].label,
              display(b.missingness[k]),
              display(p.missingness[k]),
            ])}
          />
        </details>
      </Panel>
      <Panel title={"M" + m + " · Mature scored packets"}>
        <Scores q={p.quality} />
        <Reliability q={p.quality} />
      </Panel>
      <Panel
        title="Delayed labels · M16–18"
        sub={
          n(D.shadow.mature) +
          " mature of 6,000 · " +
          n(6000 - D.shadow.mature) +
          " pending · Abstentions excluded"
        }
      >
        <Slices s={D.shadow.quality[0].slices} />
      </Panel>
    </>
  );
}
function Simulator() {
  const [lo, l] = useState(35),
    [hi, h] = useState(65),
    [message, msg] = useState("");
  const valid = lo < hi;
  return (
    <>
      <Panel
        title="Queue planning"
        sub={
          "v1 · M16–18 · " +
          n(D.sample.length) +
          " mature scores · Pending outcomes and abstentions excluded"
        }
      >
        <div className="grid">
          {[lo, hi].map((v, i) => (
            <label key={i}>
              {i ? "High" : "Elevated"} cutoff · {v}%
              <input
                type="range"
                min="1"
                max="99"
                value={v}
                onChange={(e) => (i ? h : l)(+e.target.value)}
              />
            </label>
          ))}
        </div>
        {!valid ? (
          <Note>The high cutoff must exceed the elevated cutoff.</Note>
        ) : (
          <Table
            cols={["Queue", "Volume", "Recall", "Precision"]}
            rows={[
              D.sample,
              D.sample.filter((r) => r[2] === "Partner referral" && r[3] <= 5),
            ].flatMap((set, j) =>
              [lo, hi].map((t) => [
                (j ? "Small partner" : "All") + " ≥ " + t + "%",
                ...estimate(set, t / 100),
              ]),
            )}
          />
        )}
        <p>
          Each cutoff includes every packet at or above it. Changes here only
          simulate workload.
        </p>
        <button
          className="link"
          onClick={() => {
            l(D.policy.elevated * 100);
            h(D.policy.high * 100);
          }}
        >
          <RotateCcw /> Reset to {D.policy.version}
        </button>
      </Panel>
      <Panel title="Policy history">
        <Table
          cols={["Version", "Elevated", "High", "Owner", "Reason"]}
          rows={D.policies.map((p: Dict) => [
            p.version,
            pct(p.elevated),
            pct(p.high),
            p.owner,
            p.reason,
          ])}
        />
        {!offline && (
          <details>
            <summary>Save a new policy with a writer key</summary>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                try {
                  await api(
                    "threshold-policies",
                    {
                      actor: f.get("actor"),
                      reason: f.get("reason"),
                      elevated: lo / 100,
                      high: hi / 100,
                    },
                    String(f.get("key")),
                  );
                  location.reload();
                } catch (e) {
                  msg(String(e));
                }
              }}
            >
              <label>
                Owner label
                <input required name="actor" />
              </label>
              <label>
                Reason
                <input required name="reason" />
              </label>
              <label>
                Writer key
                <input type="password" required name="key" />
              </label>
              <button className="primary" disabled={!valid}>
                Save policy
              </button>
              <p role="alert">{message}</p>
            </form>
          </details>
        )}
      </Panel>
    </>
  );
}
function Metrics() {
  const [idx, set] = useState(0);
  const m = D.models[idx].manifest,
    g = D.golden;
  return (
    <>
      <Panel
        title="Golden contract"
        sub="GC-1 · Frozen v1 · Synthetic boundary cases"
      >
        <h3>
          {g.passed} of {g.n} cases passed
        </h3>
        <p>
          {g.abstentions} expected abstentions · {g.n - g.abstentions} scored
          cases · Probability tolerance ±0.002
        </p>
      </Panel>
      <Panel
        title="Test performance"
        sub="M13–15 · All labels mature · TP-1"
        action={
          <select
            aria-label="Model"
            value={idx}
            onChange={(e) => set(+e.target.value)}
          >
            <option value={0}>v1 Logistic</option>
            <option value={1}>v2 Boosting</option>
          </select>
        }
      >
        <Scores q={m.report.overall} />
        <h3>Calibration</h3>
        <Reliability q={m.report.overall} />
        <h3>Recall by slice</h3>
        <Slices s={m.report.slices} />
      </Panel>
      {D.benchmark && (
        <Panel
          title="Local benchmark"
          sub="Synthetic requests · Four concurrent clients"
        >
          <Table
            cols={["Request", "Count", "p50 ms", "p95 ms", "p99 ms", "Errors"]}
            rows={D.benchmark.tests.map((v: Dict) => [
              v.kind,
              v.n,
              fmt(v.p50),
              fmt(v.p95),
              fmt(v.p99),
              v.errors,
            ])}
          />
        </Panel>
      )}
    </>
  );
}
function Audit() {
  const [filter, set] = useState("All events"),
    [entity, choose] = useState("All entities"),
    [drill, open] = useState(false);
  const events: Dict[] = drill ? D.drill.events : D.log;
  const log = events.filter(
    (v) =>
      (filter === "All events" || v.event === filter) &&
      (entity === "All entities" || v.entity === entity),
  );
  return (
    <>
      <Panel
        title={drill ? "Rollback drill" : "Event history"}
        sub={
          (drill ? D.drill.verified : D.verified)
            ? "Hash chain verified"
            : "Chain verification failed"
        }
        action={
          <button
            className="link"
            onClick={() => {
              set("All events");
              choose("All entities");
              open(!drill);
            }}
          >
            <RotateCcw />
            {drill ? "Main history" : "View rollback drill"}
          </button>
        }
      >
        {drill && (
          <Note>
            <b>Restored v1.</b> The isolated v1r rehearsal recorded{" "}
            {D.drill.abstained} abstentions in 20 packets and{" "}
            {fmt(D.drill.latency.p95)} ms p95. Both the 10% and 5 ms limits were
            crossed. The registry retained {n(D.drill.preserved.v1)} v1 and{" "}
            {n(D.drill.preserved.v1r)} v1r predictions.
          </Note>
        )}
        <div className="grid">
          <label>
            Event
            <select value={filter} onChange={(e) => set(e.target.value)}>
              {["All events", ...new Set(events.map((e) => e.event))].map(
                (k) => (
                  <option key={k}>{k}</option>
                ),
              )}
            </select>
          </label>
          <label>
            Entity
            <select value={entity} onChange={(e) => choose(e.target.value)}>
              {["All entities", ...new Set(events.map((e) => e.entity))].map(
                (k) => (
                  <option key={k}>{k}</option>
                ),
              )}
            </select>
          </label>
        </div>
        {log.length === 0 && <p>No matching events.</p>}
        {log
          .slice()
          .reverse()
          .map((e) => (
            <details key={e.hash}>
              <summary>
                {e.event} · {e.entity} {e.payload.state || ""}{" "}
                <small>{e.actor}</small>
              </summary>
              <pre>{JSON.stringify(e, null, 2)}</pre>
            </details>
          ))}
      </Panel>
    </>
  );
}
function download() {
  const file = new Blob(
    [
      JSON.stringify(
        {
          synthetic: true,
          schema: "FS-1",
          policy: D.policy,
          corpus: "GC-1",
          dataset: "DS-1",
          test: "M13–15",
          models: D.models,
          shadow: D.shadow,
          monitoring: D.monitor,
          drill: D.drill,
        },
        null,
        2,
      ),
    ],
    { type: "application/json" },
  );
  const a = document.createElement("a");
  a.href = URL.createObjectURL(file);
  a.download = "Caliber-synthetic-report.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function App() {
  const [page, set] = useState(0),
    [card, select] = useState(0),
    [menu, toggle] = useState(false);
  go = (i) => {
    set(i);
    toggle(false);
    window.scrollTo(0, 0);
    requestAnimationFrame(() => document.getElementById("heading")?.focus());
  };
  pick = (i) => {
    select(i);
    go(7);
  };
  useEffect(() => {
    document.title = pages[page] + " | Caliber";
  }, [page]);
  return (
    <>
      <a href="#heading" className="skip">
        Skip to main content
      </a>
      <aside className={menu ? "open" : ""}>
        <div className="brand">
          <svg aria-hidden="true" width="34" height="34" viewBox="0 0 36 36">
            <path
              fill="none"
              stroke="currentColor"
              strokeWidth="5"
              d="M30 9 A15 15 0 1 0 30 27 M25 13 A8 8 0 1 0 25 23 M18 18H35"
            />
          </svg>
          Caliber
        </div>
        <nav aria-label="Model operations">
          {icons.map((Icon, i) => (
            <Fragment key={i}>
              {[0, 3, 5].includes(i) && (
                <div className="navtitle">
                  {i === 0 ? "Workspace" : i === 3 ? "Operations" : "Evidence"}
                </div>
              )}
              <button
                aria-current={
                  page === i || (page === 7 && i === 0) ? "page" : undefined
                }
                onClick={() => go(i)}
              >
                <Icon />
                {pages[i]}
              </button>
            </Fragment>
          ))}
        </nav>
        <div className="sidefoot">
          <ShieldCheck />
          Human review only
        </div>
      </aside>
      <main>
        <header>
          <button
            className="mobile"
            aria-label="Navigation"
            aria-expanded={menu}
            onClick={() => toggle(!menu)}
          >
            {menu ? <X /> : <Menu />} Caliber
          </button>
          <span className="crumb">
            Review triage <ChevronRight /> {pages[page]}
          </span>
          <span className="env">
            <FlaskConical /> Synthetic data only
          </span>
        </header>
        <article>
          <div className="title">
            <div>
              <h1 id="heading" tabIndex={-1}>
                {pages[page]}
              </h1>
              <p>
                {
                  [
                    "Compare model performance and release readiness.",
                    "Estimate whether a packet will need manual review within 14 days.",
                    "Compare two models on the same synthetic requests.",
                    "Check input shifts against mature outcomes.",
                    "Preview changes to the human review queue.",
                    "Inspect frozen results and contract checks.",
                    "Trace releases, policy changes and the rollback rehearsal.",
                    "Inspect intended use, evidence and model history.",
                  ][page]
                }
              </p>
            </div>
            <button className="primary" onClick={download}>
              <Download /> Export report
            </button>
          </div>
          {
            [
              <Registry />,
              <Explorer />,
              <Shadow />,
              <Monitoring />,
              <Simulator />,
              <Metrics />,
              <Audit />,
              <Card i={card} />,
            ][page]
          }
          <footer>
            {offline ? "Offline preview" : "Connected API"} ·{" "}
            {D.models.find((m) => m.state === "active")!.id} · FS-1 ·{" "}
            {D.policy.version} · DS-1 · GC-1
            <br />
            Synthetic performance only. Humans own all review decisions.
          </footer>
        </article>
      </main>
    </>
  );
}
async function start() {
  D = window.SNAPSHOT || (await api("console"));
  root.render(<App />);
}
start().catch(() =>
  root.render(
    <main>Console unavailable. Check the API connection and refresh.</main>,
  ),
);
