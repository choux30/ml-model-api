import json

from app.contract import BASE, CORPUS, DEFAULT, instant
from app.scoring import score
from app.store import audit, put

NOW = instant("2026-01-01T00:00:00Z")
CASES = json.loads((BASE / "golden/cases.json").read_text())


def check(m, x):
    s = score(m, x["input"], NOW, DEFAULT)
    for k in ["status", "band", "warnings", "triggers"]:
        assert s[k] == x[k], x["id"]
    if x["bounds"]:
        assert x["bounds"][0] <= s["probability"] <= x["bounds"][1]
    else:
        assert s["probability"] is None


def run(c, m):
    for x in CASES:
        check(m, x)
        put(c, "golden_cases", x["id"], x)
    summary = dict(
        corpus=CORPUS,
        n=len(CASES),
        passed=len(CASES),
        model="v1",
        abstentions=sum(x["status"] == "abstained" for x in CASES),
    )
    put(c, "eval_runs", "golden", summary)
    audit(c, "Contract evaluation", "test-runner", "v1", **summary)
