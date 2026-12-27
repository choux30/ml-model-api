import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from app.contract import CHANNELS

MIN = 80


def rate(k, n):
    k, n = int(k), int(n)
    if not n:
        return dict(k=k, n=0, value=None, ci=None)
    p = k / n
    z = 1.96
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / (1 + z * z / n)
    return dict(k=k, n=n, value=p, ci=[mid - half, mid + half])


def point(y, p, t):
    chosen = p >= t
    hit = int(y[chosen].sum())
    return dict(
        cut=t,
        volume=rate(chosen.sum(), len(y)),
        precision=rate(hit, chosen.sum()),
        recall=rate(hit, y.sum()),
    )


def binrow(y, p, left, h):
    i = (p >= left) & ((p < h) if h < 1 else (p <= h))
    return dict(
        low=left,
        high=h,
        mean=float(p[i].mean()) if i.any() else None,
        actual=rate(y[i].sum(), i.sum()),
    )


def quality(y, p, lo=0.35, hi=0.65):
    y = np.asarray(y)
    p = np.asarray(p)
    n = len(y)
    if n < MIN or min(y.sum(), n - y.sum()) < 15:
        return dict(n=n, insufficient=True, positives=int(y.sum()))
    bins = [binrow(y, p, i / 10, (i + 1) / 10) for i in range(10)]
    return dict(
        n=n,
        positives=int(y.sum()),
        auc=float(roc_auc_score(y, p)),
        ap=float(average_precision_score(y, p)),
        brier=float(np.mean((y - p) ** 2)),
        ece=sum(
            abs(b["mean"] - b["actual"]["value"]) * b["actual"]["n"]
            for b in bins
            if b["mean"] is not None
        )
        / n,
        bins=bins,
        near80=binrow(y, p, 0.75, 0.85),
        bands=[binrow(y, p, 0, lo), binrow(y, p, lo, hi), binrow(y, p, hi, 1)],
        thresholds=[point(y, p, t) for t in [lo, hi]],
    )


def slices(d):
    groups = {c: d.channel == c for c in CHANNELS}
    groups.update(
        {
            "Small partner": (d.channel == CHANNELS[-1]) & (d.pages <= 5),
            "Small": d.pages <= 5,
            "Medium": d.pages.between(6, 20),
            "Large": d.pages > 20,
            "Low legibility": d.legibility < 0.6,
            "Fair legibility": d.legibility.between(0.6, 0.8, inclusive="left"),
            "Clear": d.legibility >= 0.8,
        }
    )
    for k in ["A", "B", "Sparse"]:
        groups["Audit " + k] = d.audit_group == k
    return {k: np.asarray(i) for k, i in groups.items()}


def assess(d, p, lo=0.35, hi=0.65):
    y = d.needed_review.to_numpy()
    return dict(
        overall=quality(y, p, lo, hi),
        slices={k: quality(y[i], p[i], lo, hi) for k, i in slices(d).items()},
    )


def gap(q):
    b = q["bands"][2]
    return b["mean"] - b["actual"]["value"]
