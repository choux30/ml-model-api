import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
CHANNELS = ["Online upload", "Mail scan", "In-person scan", "Partner referral"]
SCHEMA = "FS-1"
CORPUS = "GC-1"
DEFAULT = {"version": "TP-1", "elevated": 0.35, "high": 0.65}
FIELDS: dict[str, dict] = {
    "channel": dict(label="Intake channel", choices=CHANNELS, type="category"),
    "pages": dict(label="Page count", min=1, max=60, type="integer"),
    "missing": dict(label="Missing fields", min=0, max=15, type="integer"),
    "legibility": dict(label="Legibility", min=0, max=1, type="number"),
    "duplicates": dict(label="Duplicate pages", min=0, max=12, type="integer"),
    "hour": dict(label="Submission hour", min=0, max=23, type="integer"),
    "corrections": dict(label="Prior corrections", min=0, max=10, type="integer"),
    "days": dict(label="Days since closure", min=0, max=730, type="integer"),
    "observed_at": dict(label="Feature timestamp", type="timestamp"),
}
for k, f in FIELDS.items():
    f.update(
        missing="training median" if k == "days" else "abstain",
        available="intake",
        max_age_hours=24,
        leakage=False,
    )
EXCLUDED = {
    "reviewer_minutes": "after review",
    "needed_review": "outcome",
    "audit_group": "audit only",
    "month": "split only",
    "draw": "generator only",
}
FEATURES = list(FIELDS)[:-1]
NUM = FEATURES[1:]


def canonical(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def check_columns(cols):
    for col in cols:
        if col not in FEATURES or FIELDS[col]["leakage"]:
            raise ValueError(f"Forbidden feature {col}: " + EXCLUDED.get(col, "outside contract"))
    if list(cols) != FEATURES:
        raise ValueError("Feature order must match contract")


def instant(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError("UTC offset required")
    return t.astimezone(UTC)


def validate(row, now, median):
    if not isinstance(row, dict) or row.keys() - FIELDS.keys():
        raise ValueError("Only synthetic schema fields are accepted")
    x = row.copy()
    reasons = []
    warnings = []
    for k, f in FIELDS.items():
        v = x.get(k)
        if v is None:
            if f["missing"] == "training median":
                x[k] = median
                warnings.append(f"Days since closure filled with training median ({median:g})")
            else:
                reasons.append(f["label"] + " missing")
        elif k == "channel":
            if v not in CHANNELS:
                reasons.append("Unseen intake channel")
        elif k == "observed_at":
            try:
                age = (now - instant(v)).total_seconds()
            except (ValueError, TypeError):
                reasons.append("Invalid feature timestamp with UTC offset")
                continue
            if age > 86400:
                reasons.append("Feature timestamp older than 24 hours")
            if age < 0:
                reasons.append("Feature timestamp in the future")
        elif type(v) not in (int, float) or (f["type"] == "integer" and type(v) is not int):
            raise ValueError(f["label"] + " requires a " + f["type"])
        elif not f["min"] <= v <= f["max"]:
            reasons.append(f"{f['label']} outside range {f['min']}–{f['max']}")
    if not reasons and x["duplicates"] >= x["pages"]:
        reasons.append("Duplicate count must be below page count")
    return x, reasons, warnings


def vector(x):
    return [x[k] for k in NUM] + [int(x["channel"] == c) for c in CHANNELS]


def band(p, policy):
    return (
        "Human review"
        if p is None
        else "High"
        if p >= policy["high"]
        else "Elevated"
        if p >= policy["elevated"]
        else "Routine"
    )


def sigmoid(x):
    return 1 / (1 + math.exp(-x))
