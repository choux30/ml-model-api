import numpy as np
import pandas as pd
from scipy.special import expit

from app.contract import CHANNELS, FEATURES, FIELDS

SEED = 261226


def mechanism(d):
    return expit(
        -2.25
        + 0.21 * d.missing
        + 2.15 * (0.8 - d.legibility)
        + 0.23 * d.duplicates
        + 0.22 * d.corrections
        + 0.38 * (d.days < 21)
        + 0.47 * (d.hour < 6)
        + 0.3 * (d.pages > 20)
        + 2.4 * ((d.missing >= 3) & (d.legibility < 0.75))
        + 1.65 * ((d.duplicates > 0) & (d.pages <= 12))
        + 1.55 * ((d.hour >= 19) & (d.corrections >= 2))
        + 0.6 * (d.channel == CHANNELS[3])
        - 2.9 * ((d.channel == CHANNELS[3]) & (d.pages <= 5) & (d.month <= 12))
    )


def generate(per=4000, seed=SEED):
    rng = np.random.default_rng(seed)
    n = 18 * per
    m = np.repeat(np.arange(1, 19), per)
    ch = rng.choice(CHANNELS, n, p=[0.39, 0.27, 0.16, 0.18])
    fault = (m >= 13) & (ch == CHANNELS[1])
    pages = np.clip(rng.geometric(0.085, n), 1, 60)
    d = pd.DataFrame(
        dict(
            month=m,
            channel=ch,
            pages=pages,
            missing=np.minimum(15, rng.poisson(1.85 + 1.65 * fault)),
            legibility=np.clip(rng.normal(0.785, 0.126, n) - fault * 0.215, 0, 1).round(4),
            duplicates=np.minimum(np.minimum(rng.poisson(0.65, n), pages - 1), 12),
            hour=rng.integers(0, 24, n),
            corrections=np.minimum(10, rng.poisson(1.13, n)),
            days=rng.integers(0, 731, n),
            audit_group=rng.choice(["A", "B", "Sparse"], n, p=[0.54, 0.458, 0.002]),
            draw=rng.random(n),
        )
    )
    d["observed_at"] = (
        pd.Timestamp("2025-01-01", tz="UTC")
        + pd.to_timedelta(np.arange(n) * 30 * 86400 // per, unit="s")
    ).astype(str)
    d["needed_review"] = (d.draw < mechanism(d)).astype(int)
    d["reviewer_minutes"] = d.needed_review * rng.integers(1, 51, n)
    return d


def split(d):
    if not d.observed_at.is_monotonic_increasing:
        raise ValueError("Shuffled timestamps")
    for k in FEATURES:
        f = FIELDS[k]
        if not (d[k].isin(f["choices"]) if "choices" in f else d[k].between(f["min"], f["max"])).all():
            raise ValueError(k)
    return d[d.month <= 8], d[d.month.between(10, 11)], d[d.month.between(13, 15)]
