"""The packaged demo is the fixture. Run python -m app.seed first."""

import copy
import json
from datetime import timedelta

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.contract import BASE, CHANNELS, DEFAULT, EXCLUDED, FEATURES, FIELDS, band, instant, vector
from app.main import app
from app.registry import add_policy, rollback, transition
from app.reports import drift, mature
from app.scoring import margin, score
from app.store import all_docs, chain, connect, current, get, stamp, uid
from ml.evaluate import gap, quality, rate
from ml.generate_dataset import generate, mechanism, split
from ml.golden import CASES, NOW, check
from ml.train import HOME, fit, key, matrix, verify

records = json.loads((HOME / "records.json").read_text())
weights = verify(records["v1"])
headers = {"X-API-Key": key("reader")}
admin = {"X-API-Key": key("writer")}
client = TestClient(app)
packet = json.loads((BASE / "seeds/story_cases.json").read_text())["Mail scan"] | {
    "observed_at": stamp()
}


@pytest.mark.parametrize("case", CASES, ids=[x["id"] for x in CASES])
def test_contract(case):
    check(weights, case)


@pytest.mark.parametrize(
    "k", list(EXCLUDED) + ["age", "postcode", "ethnicity", "name", "id", "document"]
)
def test_leakage(k):
    with pytest.raises(ValueError, match="Forbidden"):
        next(fit(None, FEATURES + [k]))
    assert client.post("/predict", json=packet | {k: 3}, headers=headers).status_code == 422


@pytest.mark.parametrize("k", list(FIELDS))
def test_missing(k):
    x = packet.copy()
    x.pop(k)
    s = score(weights, x, instant(packet["observed_at"]), DEFAULT)
    assert bool(s["warnings"]) == (k == "days")
    assert (s["probability"] is None) == (k != "days")


@pytest.mark.parametrize(
    "p,expected",
    [
        (0, "Routine"),
        (0.34999999, "Routine"),
        (0.35, "Elevated"),
        (0.35000001, "Elevated"),
        (0.64999999, "Elevated"),
        (0.65, "High"),
        (1, "High"),
        (None, "Human review"),
    ],
)
def test_band(p, expected):
    assert band(p, DEFAULT) == expected


@pytest.mark.parametrize("i", range(0, 90, 4))
def test_parity(i):
    x = CASES[i]["input"] | dict(observed_at=stamp())
    off = score(weights, x, instant(x["observed_at"]), DEFAULT)
    online = client.post("/predict", json=x, headers=headers).json()
    batch = client.post(
        "/predict/batch", json={"rows": [x]}, headers=headers | {"Idempotency-Key": uid()}
    ).json()["rows"][0]
    for k in ["probability", "band", "status", "contributions", "triggers", "warnings"]:
        assert off[k] == online[k] == batch[k]
    assert online["served"] and online["model"] == "v1"
    with connect() as c:
        shadow = c.execute(
            "SELECT doc FROM predictions WHERE doc->>'request_id'=%s AND doc->>'model'='v2'",
            (online["request_id"],),
        ).fetchone()[0]
        assert not shadow["served"] and online["input_hash"] == shadow["input_hash"]
        assert (
            shadow["probability"]
            == score(verify(records["v2"]), x, instant(x["observed_at"]), DEFAULT)["probability"]
        )


def test_mixed_retry():
    h = headers | {"Idempotency-Key": uid()}
    body = {"rows": [packet, packet | {"hour": 24}, packet | {"pages": "9"}]}

    def call():
        return client.post("/predict/batch", headers=h, json=body)

    r = call().json()
    assert [v["status"] for v in r["rows"]] == ["scored", "abstained", "invalid"]
    assert r == call().json()
    body["rows"].pop()
    assert call().status_code == 409


@pytest.mark.parametrize(
    "path",
    ["/threshold-policies", "/models/v2/transition", "/models/v2/rollback", "/models/v2/register"],
)
def test_reader(path):
    assert client.post(path, json={}, headers=headers).status_code == 403
    assert client.get("/models").status_code == 401


@pytest.mark.parametrize(
    "path",
    [
        "/models",
        "/models/v1",
        "/monitoring",
        "/shadow-runs/SR-1",
        "/metrics",
        "/audit",
        "/threshold-policies",
        "/exports/predictions.json?limit=1",
        "/console",
    ],
)
def test_read_paths(path):
    assert client.get(path, headers=headers).status_code == 200


def test_banned():
    for k in [
        "eligibility",
        "approve",
        "denial",
        "deny",
        "payment",
        "pickle",
        "upload",
        "race",
        "gender",
        "address",
        "ssn",
    ]:
        assert k not in json.dumps(app.openapi()["paths"]).lower()
        assert k not in (BASE / "app/schema.sql").read_text().lower()
    assert "multipart/form-data" not in json.dumps(app.openapi())


def test_labels_and_split():
    d = generate()
    assert len(d) == 72000 and d.equals(generate())
    assert (d.needed_review == (d.draw < mechanism(d))).all()
    assert (d.needed_review == (d.reviewer_minutes > 0)).all()
    a, b, c = split(d)
    for first, last in [(a, b), (b, c)]:
        assert mature(first.observed_at.max(), instant(last.observed_at.min()))
    np.testing.assert_allclose(matrix(a).mean(axis=0), weights["center"])
    assert weights["median"] == a.days.median()
    with pytest.raises(ValueError):
        split(d.sample(frac=1, random_state=42))


def test_retrain():
    a, b = tuple(fit(generate(400)))
    c, d = tuple(fit(generate(400)))
    assert a == c and b == d


@pytest.mark.parametrize(
    "vid,auc,ap,brier,ece,recall",
    [("v1", 0.77473, 0.78371, 0.194, 0.03207, 250), ("v2", 0.81868, 0.83980, 0.17058, 0.02790, 79)],
)
def test_frozen(vid, auc, ap, brier, ece, recall):
    doc = records[vid]["manifest"]
    assert doc["policy"] == DEFAULT == {"version": "TP-1", "elevated": 0.35, "high": 0.65}
    assert all(doc["gates"].values())
    q = doc["report"]["overall"]
    np.testing.assert_allclose(
        [q[k] for k in ["auc", "ap", "brier", "ece"]], [auc, ap, brier, ece], atol=0.0005
    )
    assert q["n"] == 12000 == sum(i["actual"]["n"] for i in q["bins"])
    assert abs(q["near80"]["actual"]["value"] - q["near80"]["mean"]) < 0.05
    assert doc["report"]["slices"]["Small partner"]["thresholds"][0]["recall"]["k"] == recall
    assert doc["report"]["slices"]["Audit Sparse"]["insufficient"]
    if vid == "v2":
        assert gap(doc["report"]["raw"]) > 0.09 and abs(gap(q)) < 0.02


def test_integrity(tmp_path, monkeypatch):
    import ml.train as module

    bad = copy.deepcopy(records["v1"])
    bad["manifest"]["trainer"] = "changed"
    with pytest.raises(ValueError, match="signature"):
        verify(bad)
    (tmp_path / "signing").write_text(key("signing"))
    (tmp_path / "v1.json").write_bytes(b"invalid JSON")
    monkeypatch.setattr(module, "HOME", tmp_path)
    with pytest.raises(ValueError, match="hash mismatch"):
        verify(records["v1"])


def test_terms():
    t = score(weights, packet, instant(packet["observed_at"]), DEFAULT)
    assert (
        abs(
            sum(v["delta"] for v in t["contributions"])
            - weights["a"] * (margin(weights, vector(packet)) - margin(weights, weights["center"]))
        )
        < 1e-5
    )
    m = verify(records["v2"])
    t = score(m, packet, instant(packet["observed_at"]), DEFAULT)
    assert len(t["contributions"]) == 8
    assert [abs(v["delta"]) for v in t["contributions"]] == sorted(
        [abs(v["delta"]) for v in t["contributions"]], reverse=True
    )


@pytest.mark.parametrize(
    "run,actor,reason",
    [
        (None, "lead", "Matching"),
        ("SR-1", "demo-trainer", "Trainer"),
        ("SR-1", "lead", "Small partner recall"),
    ],
)
def test_release_blocks(run, actor, reason):
    with connect() as c, pytest.raises(ValueError, match=reason):
        transition(c, "v2", "active", actor, "test", run)


def test_rollback():
    with connect() as c:
        r = get(c, "eval_runs", "drill")
        assert r["restored"] == "v1" and chain(r["events"])
        assert r["preserved"] == {"v1": 6000, "v1r": 6020}
        assert r["abstained"] == 5 and r["latency"]["p95"] > 5
        assert (
            c.execute(
                "SELECT id FROM rehearsal.model_versions WHERE doc->>'state'='active'"
            ).fetchone()[0]
            == "v1"
        )
        with pytest.raises(ValueError):
            rollback(c, "v1", "bad", "no target")


def test_audit():
    with connect() as c:
        log = all_docs(c, "audit_log")
        assert chain(log)
        log[1]["actor"] = "altered"
        assert not chain(log)


@pytest.mark.parametrize("table", ["predictions", "labels", "audit_log", "threshold_policies"])
def test_immutable(table):
    with pytest.raises(psycopg.Error), connect() as c:
        c.execute(f"DELETE FROM {table} WHERE false")


def test_policy():
    with connect() as c:
        with c.transaction(force_rollback=True):
            prev = current(c)
            versions = all_docs(c, "model_versions")
            assert add_policy(c, 0.36, 0.7, "demo", "test")["version"] != prev["version"]
            assert versions == all_docs(c, "model_versions")
            assert current(c)["elevated"] == 0.36
            with pytest.raises(ValueError):
                add_policy(c, 0.6, 0.5, "lead", "bad")


def test_sim():
    r = client.post(
        "/threshold-policies/simulate", json=dict(elevated=0.35, high=0.65), headers=headers
    ).json()
    with connect() as c:
        q = get(c, "shadow_runs", "SR-1")["quality"][0]
        assert q["overall"]["thresholds"] == r["overall"]
        assert q["slices"]["Small partner"]["thresholds"] == r["small_partner"]


def test_paired():
    with connect() as c:
        r = get(c, "shadow_runs", "SR-1")
        f = r["flips"]
        assert f["n"] == f["same"] + f["up"] + f["down"] == 5969
        assert r["mature"] == 5067 and r["n"] == 6000
        assert [k for k, v in r["gates"].items() if not v] == ["Small partner recall"]
        assert r["quality"][0]["overall"]["n"] < r["mature"]
        assert (
            c.execute(
                "SELECT count(*) FROM predictions p JOIN labels l USING(id) WHERE (l.doc->>'matured_at')::timestamptz < (p.doc->>'at')::timestamptz + interval '336 hours'"
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize("ch", CHANNELS + ["All"])
def test_drift(ch):
    with connect() as c:
        r = get(c, "monitoring_snapshots", "scanner")[ch]["changes"]
    assert not any(v["flag"] for v in r["12"].values())
    assert {k for k, v in r["13"].items() if v["flag"]} == (
        {"probability", "missing", "legibility"} if ch == "Mail scan" else set()
    )


def test_controls():
    a = np.arange(100)
    assert drift(a, a)["psi"] == 0 and drift(a, a + 100)["effect"] == 1
    assert quality(a[:10], a[:10])["insufficient"]
    assert rate(0, 0)["value"] is None
    assert not mature(NOW.isoformat(), NOW + timedelta(days=13, hours=23))
    assert mature(NOW.isoformat(), NOW + timedelta(days=14))


def test_artifact_card_gates():
    from app.registry import ready
    from ml.train import signature

    for field, value in [("card", {}), ("compatible", []), ("gates", {"Brier": False})]:
        record = copy.deepcopy(records["v2"])
        record["manifest"][field] = value
        record["signature"] = signature(record["manifest"])
        with pytest.raises(ValueError):
            ready(record)


def test_api_denies_challenger():
    r = client.post(
        "/models/v2/transition",
        headers=admin,
        json={
            "actor": "release-lead",
            "reason": "Test blocked transition",
            "state": "active",
            "run": "SR-1",
        },
    )
    assert r.status_code == 409 and "Small partner" in r.text


def test_initial_facts():
    assert client.get("/demo-reader").json() == {"key": key("reader")}
    assert key("writer") not in client.get("/console", headers=headers).text
    assert (
        client.post(
            "/models/v2/transition",
            headers=admin,
            json={"actor": "release-lead", "state": "active", "reason": " "},
        ).status_code
        == 422
    )


def test_stamps():
    data = client.get("/exports/predictions.json?limit=3", headers=headers).json()
    assert data["synthetic"] and len(data["rows"]) == 3
    for r in data["rows"]:
        assert {
            "code",
            "model",
            "policy",
            "schema",
            "data",
            "corpus",
            "at",
            "input_hash",
            "band",
            "served",
            "latency_ms",
        } <= r.keys()
