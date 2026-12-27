import hashlib
import hmac
import json
import os
import platform
import secrets
from importlib.metadata import version
from pathlib import Path

import numpy as np
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from app.contract import (
    BASE,
    DEFAULT,
    FEATURES,
    FIELDS,
    NUM,
    SCHEMA,
    canonical,
    check_columns,
    digest,
    vector,
)
from app.scoring import margin
from ml.evaluate import assess, gap, quality
from ml.generate_dataset import SEED, generate, split

HOME = Path(os.getenv("CALIBER_HOME", BASE / "var"))
CONFIG = dict(version="fit-1", iterations=105, leaves=23, learning_rate=0.09, stress=1.8, offset=0.43)


def key(name):
    path = HOME / name
    if not path.exists():
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(secrets.token_hex(32))
    return path.read_text().strip()


def signature(doc):
    return hmac.digest(bytes.fromhex(key("signing")), canonical(doc), "sha256").hex()


def verify(record):
    doc = record["manifest"]
    if not hmac.compare_digest(record["signature"], signature(doc)):
        raise ValueError("Manifest signature mismatch")
    if doc["schema_hash"] != digest(FIELDS) or doc["model"] not in ("v1", "v2", "v1r"):
        raise ValueError("Incompatible schema or version")
    blob = (HOME / (doc["model"] + ".json")).read_bytes()
    if hashlib.sha256(blob).hexdigest() != doc["sha256"]:
        raise ValueError("Artifact hash mismatch")
    return json.loads(blob)


def matrix(d):
    return np.array([vector(x) for x in d[FEATURES].to_dict("records")], dtype=float)


def fit(d, cols=FEATURES):
    check_columns(cols)
    tr, va, te = split(d)
    X, V, T = map(matrix, (tr, va, te))
    scaler = StandardScaler().fit(X)
    logistic = LogisticRegression(C=1, max_iter=500, random_state=SEED).fit(
        scaler.transform(X), tr.needed_review
    )
    tree = HistGradientBoostingClassifier(
        max_iter=CONFIG["iterations"],
        learning_rate=CONFIG["learning_rate"],
        max_leaf_nodes=CONFIG["leaves"],
        early_stopping=False,
        random_state=SEED,
    ).fit(X, tr.needed_review)
    w = logistic.coef_[0] / scaler.scale_
    models = [
        dict(weights=w.tolist(), bias=float(logistic.intercept_[0] - w @ scaler.mean_)),
        dict(
            bias=float(tree._baseline_prediction[0, 0]),
            trees=[
                [
                    [
                        int(n["feature_idx"]),
                        float(n["num_threshold"]),
                        int(n["left"]),
                        int(n["right"]),
                        float(n["value"]),
                    ]
                    for n in stage[0].nodes
                ]
                for stage in tree._predictors
            ],
        ),
    ]
    for j, m in enumerate(models):
        fn = tree.decision_function if j else lambda x: logistic.decision_function(scaler.transform(x))
        scale, offset = (CONFIG["stress"], CONFIG["offset"]) if j else (1.0, 0.0)
        raw = fn(V) * scale + offset
        cal = LogisticRegression(C=1e4, tol=1e-10).fit(raw[:, None], va.needed_review)
        a = cal.coef_[0, 0]
        b = cal.intercept_[0]
        m.update(
            a=float(a * scale),
            b=float(a * offset + b),
            median=float(tr.days.median()),
            center=scaler.mean_.tolist(),
            reference=np.median(X, axis=0)[: len(NUM)].tolist() + [1, 0, 0, 0],
        )
        z = fn(T)
        np.testing.assert_allclose([margin(m, row) for row in T], z, atol=1e-10)
        p = expit(z * m["a"] + m["b"]).round(8)
        report = assess(te, p)
        report["raw"] = quality(te.needed_review, expit(z * scale + offset))
        report["native"] = quality(te.needed_review, expit(z))
        report["abstention"] = {"k": 0, "n": len(te), "precision": None}
        yield m, report


def train(per=4000):
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    d = generate(per)
    csv = d.to_csv(index=False).encode()
    code = hashlib.sha256(
        b"".join(
            f.read_bytes() for folder in ["app", "ml"] for f in sorted((BASE / folder).glob("*.py"))
        )
    ).hexdigest()
    info = dict(
        data="DS-1" if per == 4000 else "smoke",
        generator="gen-1",
        seed=SEED,
        n=len(d),
        per=per,
        data_hash=hashlib.sha256(csv).hexdigest(),
        schema=SCHEMA,
        schema_hash=digest(FIELDS),
        code=code,
        config=CONFIG,
        policy=DEFAULT,
        trainer="demo-trainer",
        libraries={k: version(k) for k in ["scikit-learn", "pandas", "numpy", "scipy"]}
        | {"python": platform.python_version()},
        split={"train": "M01–08", "calibration": "M10–11", "test": "M13–15", "shadow": "M16–18"},
    )
    records = {}
    for vid, (model, report) in zip(["v1", "v2"], fit(d)):
        blob = canonical(model)
        (HOME / (vid + ".json")).write_bytes(blob)
        q = report["overall"]
        gates = {
            "AUC": q["auc"] >= 0.72,
            "Brier": q["brier"] < 0.21,
            "Calibration": q["ece"] < 0.08,
            "High band": abs(gap(q)) < 0.12,
        }
        print(
            vid,
            [(k, q[k]) for k in ("auc", "ap", "brier", "ece")],
            "raw/cal gap",
            gap(report["raw"]),
            gap(q),
            q["near80"],
            report["slices"]["Small partner"]["thresholds"][0],
            gates,
        )
        card = dict(
            algorithm="Logistic regression" if vid == "v1" else "Histogram gradient boosting",
            use="Plan synthetic document review queues",
            limit="Invented traffic only. No individual decisions.",
            excluded="Reviewer minutes are recorded after review and leak the outcome.",
            features=FEATURES,
        )
        doc = dict(
            info,
            model=vid,
            sha256=hashlib.sha256(blob).hexdigest(),
            bytes=len(blob),
            compatible=["bands-v1"],
            card=card,
            report=report,
            gates=gates,
        )
        records[vid] = dict(manifest=doc, signature=signature(doc))
    (HOME / "records.json").write_bytes(canonical(records))
    return records


if __name__ == "__main__":
    import sys

    if "--smoke" in sys.argv:
        HOME = HOME / "smoke"
    elif (HOME / "records.json").exists():
        sys.exit("Choose a new CALIBER_HOME to preserve existing artifacts.")
    train(800 if "--smoke" in sys.argv else 4000)
