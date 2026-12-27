import shutil
import time
from datetime import timedelta

from psycopg.types.json import Jsonb

from app.contract import DEFAULT, FEATURES, FIELDS, SCHEMA, instant
from app.registry import active, add_policy, bundle, predict, register, rollback, transition
from app.reports import compare, frame, mature, monitoring, pct
from app.store import all_docs, audit, chain, connect, get, lock, migrate, put
from ml.generate_dataset import generate
from ml.train import HOME, key, signature, train, verify

ASOF = instant("2026-06-25T00:00:00Z")


def many(c, table, rows):
    with c.cursor().copy(f"COPY {table}(id,doc) FROM STDIN") as copy:
        for k, d in rows:
            copy.write_row((k, Jsonb(d)))


def setup(c, records):
    migrate(c)
    add_policy(c, 0.35, 0.65, "queue-lead", "Initial synthetic queue bands")
    for k, r in records.items():
        audit(c, "Training", "demo-trainer", k, data_hash=r["manifest"]["data_hash"])
        register(c, r)
        transition(c, k, "in_review", "demo-trainer", "Review artifact")
        transition(c, k, "shadow", "release-lead", "Signed evaluation passed")
        if k == "v1":
            transition(c, k, "active", "release-lead", "Founding baseline", bootstrap=True)


def stream(c, d, versions, tag):
    models = [get(c, "model_versions", k) for k in versions]
    bundles = list(map(bundle, models))
    rows: list[list[dict]] = [[] for _ in versions]
    labels = {}
    data = []
    for idx, r in enumerate(d.to_dict("records")):
        t = instant(r["observed_at"])
        x = {k: r[k] for k in FEATURES + ["observed_at"]}
        if idx % 113 == 27:
            x["days"] = None
        if idx % 197 == 81:
            x["observed_at"] = (t - timedelta(days=2)).isoformat()
        for j, (v, model) in enumerate(zip(models, bundles)):
            res = predict(
                v,
                model,
                x,
                t,
                DEFAULT,
                f"{tag}-{idx}",
                j == 0,
                month=r["month"],
                audit_group=r["audit_group"],
                stream=tag,
            )
            rows[j].append(res)
            if mature(res["at"], ASOF):
                labels[res["id"]] = r["needed_review"]
                data.append(
                    (
                        res["id"],
                        dict(
                            value=r["needed_review"],
                            source="generator",
                            matured_at=(t + timedelta(days=14)).isoformat(),
                        ),
                    )
                )
    many(c, "predictions", ((item["id"], item) for group in rows for item in group))
    many(c, "labels", data)
    return [frame(group, labels) for group in rows]


def report(c, versions, frames):
    hashes = [get(c, "model_versions", k)["manifest"]["sha256"] for k in versions]
    r = compare(frames[0], frames[1], hashes, left=versions[0], right=versions[1])
    r["asof"] = ASOF.isoformat()
    put(c, "shadow_runs", "SR-1", r)
    audit(c, "Shadow report", "monitor", versions[1], gates=r["gates"], requests=r["n"])
    return r


def drill(c, baseline, d):
    # Keep the rehearsal in a distinct namespace. Never change the primary registry.
    c.execute("CREATE SCHEMA rehearsal")
    c.execute("SET LOCAL search_path TO rehearsal")
    shutil.copyfile(HOME / "v1.json", HOME / "v1r.json")
    doc = dict(baseline["manifest"], model="v1r")
    setup(c, {"v1": baseline, "v1r": dict(manifest=doc, signature=signature(doc))})
    versions = ["v1", "v1r"]
    frames = stream(c, d, versions, "drill")
    report(c, versions, frames)
    for state in ["canary", "active"]:
        transition(c, "v1r", state, "drill-lead", "Rehearse release", "SR-1")
    model = active(c)
    weights = bundle(model)
    test = []
    for i, x in enumerate(d[FEATURES + ["observed_at"]].head(20).to_dict("records")):
        now = instant(x["observed_at"])
        if i % 4 == 0:
            x["observed_at"] = (now - timedelta(hours=30)).isoformat()
        start = time.perf_counter()
        time.sleep(0.006)
        res = predict(model, weights, x, now, DEFAULT, "defect-" + str(i), True, stream="fault")
        res["latency_ms"] = (time.perf_counter() - start) * 1000
        put(c, "predictions", res["id"], res)
        test.append(res)
    lag = pct([x["latency_ms"] for x in test])
    n = sum(x["probability"] is None for x in test)
    if lag["p95"] > 5 and n / len(test) > 0.10:
        audit(c, "Halt", "monitor", "v1r", abstained=n, n=len(test), latency=lag)
        rollback(c, "v1r", "drill-lead", "Exceeded 10% abstention and 5 ms p95")
    assert active(c)["id"] == "v1"
    counts = dict(c.execute("SELECT doc->>'model',count(*) FROM predictions GROUP BY 1").fetchall())
    log = all_docs(c, "audit_log")
    c.execute("SET LOCAL search_path TO public")
    result = dict(
        events=log,
        verified=chain(log),
        preserved=counts,
        restored="v1",
        latency=lag,
        abstained=n,
        n=len(test),
    )
    put(c, "eval_runs", "drill", result)
    audit(c, "Rollback drill", "drill-lead", "v1r", restored="v1", preserved=counts)


def seed():
    HOME.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        lock(c)
        migrate(c)
        if get(c, "model_versions", "v1"):
            for v in all_docs(c, "model_versions"):
                verify(v)
            return
        for name in ["reader", "writer"]:
            key(name)
        records = train()
        setup(c, records)
        m = records["v1"]["manifest"]
        put(
            c,
            "dataset_versions",
            m["data"],
            {k: m[k] for k in ["n", "data_hash", "seed", "generator", "schema"]},
        )
        put(c, "feature_schemas", SCHEMA, FIELDS)
        for k, r in records.items():
            put(c, "training_runs", k, r["manifest"])
            put(c, "eval_runs", k, dict(report=r["manifest"]["report"], gates=r["manifest"]["gates"]))
        d = generate()
        control = d[d.month.between(11, 13)].iloc[::2]
        shadow = d[d.month >= 16].iloc[::2]
        (a,) = stream(c, control, ["v1"], "scanner")
        mon = monitoring(a)
        put(c, "monitoring_snapshots", "scanner", mon)
        r = report(c, ["v1", "v2"], stream(c, shadow, ["v1", "v2"], "shadow"))
        print("Shadow", r["gates"], r["mature"])
        drill(c, records["v1"], shadow)
        from ml.golden import run

        run(c, verify(records["v1"]))


if __name__ == "__main__":
    seed()
