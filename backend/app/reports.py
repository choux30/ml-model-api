from datetime import timedelta

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, ks_2samp

from app.contract import CHANNELS, DEFAULT, NUM, instant
from ml.evaluate import assess, gap, rate, slices


def pct(x):
    return {f"p{k}": float(np.percentile(x, k)) for k in [50, 95, 99]} if len(x) else {}


def drift(a, b, categorical=False):
    if categorical:
        counts = np.array([[sum(x == c) for c in CHANNELS] for x in [a, b]])
        counts = counts[:, counts.sum(axis=0) > 0]
        p = chi2_contingency(counts).pvalue if counts.shape[1] > 1 else 1.0
        effect = 0.5 * abs(counts[0] / len(a) - counts[1] / len(b)).sum()
    else:
        edges = np.r_[-np.inf, np.unique(np.quantile(a, np.arange(0.1, 1, 0.1))), np.inf]
        counts = np.array([np.histogram(x, edges)[0] for x in [a, b]])
        effect, p = ks_2samp(a, b, method="asymp")
    u, v = (counts + 0.5) / (counts + 0.5).sum(axis=1, keepdims=True)
    psi = float(((u - v) * np.log(u / v)).sum())
    return dict(
        psi=psi,
        effect=float(effect),
        p=float(p),
        flag=bool(psi > 0.2 and p < 0.01),
        before=None if categorical else float(a.mean()),
        after=None if categorical else float(b.mean()),
        n=[len(a), len(b)],
    )


def frame(rows, labels):
    return pd.DataFrame(
        [
            dict(
                r["input"],
                **{
                    k: r[k]
                    for k in [
                        "month",
                        "probability",
                        "band",
                        "latency_ms",
                        "request_id",
                        "audit_group",
                    ]
                },
                needed_review=labels.get(r["id"]),
            )
            for r in rows
        ]
    )


def monitoring(d):
    result = {}
    for ch in ["All"] + CHANNELS:
        g = d if ch == "All" else d[d.channel == ch]
        periods = {}
        for m in [11, 12, 13]:
            x = g[g.month == m]
            q = x.dropna(subset=["needed_review", "probability"])
            periods[str(m)] = dict(
                n=len(x),
                mature=int(x.needed_review.count()),
                actual=rate(q.needed_review.sum(), len(q)),
                abstained=rate(x.probability.isna().sum(), len(x)),
                latency=pct(x.latency_ms),
                errors=rate(0, len(x)),
                missingness={k: rate(x[k].isna().sum(), len(x)) for k in NUM},
                quality=assess(q, q.probability.to_numpy())["overall"],
            )
        changes = {}
        for m in [12, 13]:
            a = g[g.month == m - 1]
            b = g[g.month == m]
            changes[str(m)] = {
                k: drift(a[k].dropna(), b[k].dropna(), k == "channel")
                for k in NUM + ["channel", "probability"]
            }
        result[ch] = dict(periods=periods, changes=changes)
    return result


def compare(a, b, hashes, policy=DEFAULT, left="v1", right="v2"):
    if not a.request_id.equals(b.request_id) or not a.needed_review.equals(b.needed_review):
        raise ValueError("Unpaired shadow requests")
    ok = a.probability.notna() & b.probability.notna()
    both = ok & a.needed_review.notna()
    x = a[ok]
    y = b[ok]

    def tally(i):
        rank = {"Routine": 0, "Elevated": 1, "High": 2}
        diff = y.band[i].map(rank) - x.band[i].map(rank)
        return dict(
            n=len(diff),
            up=int((diff > 0).sum()),
            down=int((diff < 0).sum()),
            same=int((diff == 0).sum()),
        )

    lo, hi = policy["elevated"], policy["high"]
    qa, qb = [assess(z[both], z[both].probability.to_numpy(), lo, hi) for z in [a, b]]
    sa, sb = [q["slices"]["Small partner"] for q in [qa, qb]]
    ca, cb = qa["overall"], qb["overall"]
    lag = [pct(z.latency_ms) for z in [a, b]]
    abstain = [rate(z.probability.isna().sum(), len(z)) for z in [a, b]]
    gates = {
        "Ranking": cb["auc"] >= ca["auc"] - 0.005 and cb["ap"] >= ca["ap"] - 0.005,
        "Calibration": cb["brier"] <= ca["brier"] + 0.005 and cb["ece"] < 0.06 and abs(gap(cb)) < 0.07,
        "Small partner recall": not sb.get("insufficient")
        and not sa.get("insufficient")
        and sb["thresholds"][0]["recall"]["value"] >= sa["thresholds"][0]["recall"]["value"] - 0.05,
        "Abstention": abstain[1]["value"] <= abstain[0]["value"] + 0.01,
        "Latency": lag[1]["p95"] < 50,
        "Queue volume": abs(
            cb["thresholds"][0]["volume"]["value"] - ca["thresholds"][0]["volume"]["value"]
        )
        < 0.2,
        "Paired evidence": int(both.sum()) >= 1000,
    }
    return dict(
        left=left,
        right=right,
        policy=policy["version"],
        hashes=hashes,
        n=len(a),
        mature=int(a.needed_review.count()),
        window="M16–18",
        gates=gates,
        correlation=float(x.probability.corr(y.probability)),
        mad=float((x.probability - y.probability).abs().mean()),
        flips=tally(np.ones(len(x), dtype=bool)),
        slice_flips={k: tally(i) for k, i in slices(x).items()},
        quality=[qa, qb],
        latency=lag,
        abstain=abstain,
        abstention_precision=[
            rate(
                z.needed_review[z.probability.isna()].sum(),
                z.needed_review[z.probability.isna()].count(),
            )
            for z in (a, b)
        ],
        candidates={
            str(t): [rate((q.probability >= t).sum(), len(q)) for q in [x, y]]
            for t in [0.25, 0.35, 0.45, 0.55, 0.65, 0.75]
        },
    )


def mature(at, asof):
    return instant(at) + timedelta(days=14) <= asof
