from time import perf_counter

from app.contract import FEATURES, NUM, band, sigmoid, validate, vector


def margin(m, x):
    if "weights" in m:
        return m["bias"] + sum(a * b for a, b in zip(m["weights"], x))
    s = m["bias"]
    for nodes in m["trees"]:
        i = 0
        while True:
            j, t, left, r, v = nodes[i]
            if not left:
                s += v
                break
            i = left if x[j] <= t else r
    return s


def score(m, row, now, policy, explain=True):
    start = perf_counter()
    clean, reasons, warnings = validate(row, now, m["median"])
    p = None
    terms = []
    if not reasons:
        x = vector(clean)
        raw = margin(m, x)
        p = round(sigmoid(raw * m["a"] + m["b"]), 8)
        if explain:
            for k in FEATURES:
                idx = [NUM.index(k)] if k != "channel" else list(range(len(NUM), len(x)))
                if "weights" in m:
                    delta = sum((x[i] - m["center"][i]) * m["weights"][i] for i in idx) * m["a"]
                else:
                    ref = x.copy()
                    for i in idx:
                        ref[i] = m["reference"][i]
                    delta = (raw - margin(m, ref)) * m["a"]
                terms.append(dict(field=k, delta=round(delta, 6)))
            terms.sort(key=lambda t: -abs(t["delta"]))
    return dict(
        status="abstained" if reasons else "scored",
        probability=p,
        band=band(p, policy),
        warnings=warnings,
        triggers=reasons,
        contributions=terms,
        latency_ms=round((perf_counter() - start) * 1000, 5),
    )
