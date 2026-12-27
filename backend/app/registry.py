from functools import lru_cache

from app.contract import CORPUS, DEFAULT, SCHEMA, canonical, digest
from app.scoring import score
from app.store import all_docs, audit, current, get, lock, put, stamp, uid
from ml.train import verify

STEPS = {
    "draft": ["in_review"],
    "in_review": ["shadow", "retired"],
    "shadow": ["canary", "active", "retired"],
    "canary": ["active", "retired"],
    "active": [],
    "superseded": ["retired"],
    "retired": [],
}


def register(c, record):
    lock(c)
    verify(record)
    m = record["manifest"]
    k = m["model"]
    if get(c, "model_versions", k):
        raise ValueError("Version already exists")
    put(
        c,
        "model_versions",
        k,
        dict(record, id=k, state="draft", created=stamp(), approver=None, reason=None, target=None),
    )
    audit(c, "Registration", m["trainer"], k, artifact=m["sha256"])


def active(c):
    return next((x for x in all_docs(c, "model_versions") if x["state"] == "active"), None)


def save(c, d):
    from psycopg.types.json import Jsonb

    c.execute("UPDATE model_versions SET doc=%s WHERE id=%s", (Jsonb(d), d["id"]))


def ready(d):
    m = d["manifest"]
    verify(d)
    if (
        not m["card"]
        or not m["gates"]
        or not all(m["gates"].values())
        or "bands-v1" not in m["compatible"]
    ):
        raise ValueError("Artifact, card or evaluation gates failed")


def transition(c, k, state, actor, reason, run=None, bootstrap=False):
    lock(c)
    d = get(c, "model_versions", k)
    a = active(c)
    if not d or state not in STEPS[d["state"]]:
        raise ValueError("Invalid registry transition")
    if not reason.strip() or not actor.strip():
        raise ValueError("Actor and reason required")
    if state in ["active", "canary", "shadow"]:
        ready(d)
        if d["manifest"]["trainer"].casefold() == actor.strip().casefold():
            raise ValueError("Trainer cannot release")
    if state in ["active", "canary"]:
        if not (bootstrap and not a and k == "v1"):
            r = get(c, "shadow_runs", run or "")
            if (
                not a
                or not r
                or (r["left"], r["right"], r["policy"]) != (a["id"], k, current(c)["version"])
                or r["hashes"] != [x["manifest"]["sha256"] for x in [a, d]]
            ):
                raise ValueError("Matching shadow report required")
            if not r["gates"] or not all(r["gates"].values()):
                raise ValueError(
                    "Shadow release blocked: " + ", ".join(n for n, b in r["gates"].items() if not b)
                )
        if a:
            d["target"] = a["id"]
            if state == "active":
                a["state"] = "superseded"
                save(c, a)
        d.update(approver=actor, reason=reason, promoted=stamp())
    d["state"] = state
    save(c, d)
    return audit(c, "Transition", actor, k, state=state, reason=reason, run=run)


def rollback(c, k, actor, reason):
    lock(c)
    d = get(c, "model_versions", k)
    if not d or d["state"] not in ["canary", "active"] or not d["target"]:
        raise ValueError("No approved rollback target")
    prior = get(c, "model_versions", d["target"])
    if (
        prior["state"] != ("active" if d["state"] == "canary" else "superseded")
        or not prior["approver"]
    ):
        raise ValueError("Prior approval unavailable")
    ready(prior)
    if (
        not actor.strip()
        or not reason.strip()
        or actor.strip().casefold() == prior["manifest"]["trainer"].casefold()
    ):
        raise ValueError("Independent actor and reason required")
    d["state"] = "superseded"
    save(c, d)
    prior["state"] = "active"
    save(c, prior)
    return audit(c, "Rollback", actor, k, restored=prior["id"], reason=reason)


def add_policy(c, lo, hi, actor, reason):
    lock(c)
    if not 0 < lo < hi < 1 or not actor.strip() or not reason.strip():
        raise ValueError("Require 0 < elevated < high < 1, owner and reason")
    seq = len(all_docs(c, "threshold_policies")) + 1
    p = dict(
        DEFAULT,
        sequence=seq,
        version=f"TP-{seq}",
        elevated=lo,
        high=hi,
        owner=actor,
        reason=reason,
        effective=stamp(),
    )
    put(c, "threshold_policies", p["version"], p)
    audit(c, "Threshold policy", actor, p["version"], **p)
    return p


@lru_cache(maxsize=8)
def load_verified(snapshot):
    import json

    return verify(json.loads(snapshot))


def bundle(d):
    return load_verified(canonical({"manifest": d["manifest"], "signature": d["signature"]}))


def predict(d, model, row, now, policy, request, served, **metadata):
    m = d["manifest"]
    s = score(model, row, now, policy)
    return dict(
        s,
        id=uid(),
        synthetic=True,
        request_id=request,
        model=d["id"],
        data=m["data"],
        code=m["code"],
        schema=SCHEMA,
        corpus=CORPUS,
        policy=policy["version"],
        input_hash=digest(row),
        input=row,
        served=served,
        at=now.isoformat(),
        **metadata,
    )
