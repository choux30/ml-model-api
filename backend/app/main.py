import json
import secrets
import time
from datetime import UTC, datetime
from typing import Annotated, Literal

import numpy as np
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.background import BackgroundTasks
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.contract import BASE, CHANNELS, CORPUS, FIELDS, SCHEMA, digest, instant
from app.registry import add_policy, bundle, predict, register, rollback, transition
from app.store import all_docs, chain, connect, current, get, put, uid
from ml.evaluate import point
from ml.train import HOME, key


def reader(x_api_key: str = Header(default="")):
    if not any(
        secrets.compare_digest(x_api_key.encode(), key(role).encode()) for role in ["reader", "writer"]
    ):
        raise HTTPException(401, "Reader key required")


def writer(x_api_key: str = Header(default="")):
    if not secrets.compare_digest(x_api_key.encode(), key("writer").encode()):
        raise HTTPException(403, "Writer key required")


app = FastAPI(
    title="Caliber • Synthetic review planning", version="1.0", dependencies=[Depends(reader)]
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Packet(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    channel: str | None = Field(None, max_length=80)
    pages: int | None = None
    missing: int | None = None
    legibility: float | None = None
    duplicates: int | None = None
    hour: int | None = None
    corrections: int | None = None
    days: int | None = None
    observed_at: str | None = Field(None, max_length=64)


class Forecast(BaseModel):
    model_config = ConfigDict(extra="allow")
    probability: float | None
    band: str
    id: str
    model: str
    policy: str
    schema_version: str = Field(alias="schema")
    triggers: list[str]
    warnings: list[str]


class Batch(Strict):
    rows: list[dict] = Field(min_length=1, max_length=100)


class Note(Strict):
    actor: str = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=1, max_length=240)


class Move(Note):
    state: Literal["in_review", "shadow", "canary", "active", "retired"]
    run: str | None = None


class Cuts(Strict):
    elevated: float
    high: float


class Policy(Cuts, Note):
    pass


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return JSONResponse(
        status_code=422,
        content={
            "detail": [{"field": ".".join(map(str, e["loc"])), "rule": e["msg"]} for e in exc.errors()]
        },
    )


@app.exception_handler(ValueError)
async def problem(req, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


def record_request(status, elapsed):
    # No request body, credentials or IP address in operational telemetry.
    with connect() as c:
        c.execute("INSERT INTO service_stats(status,elapsed) VALUES(%s,%s)", (status, elapsed))


@app.middleware("http")
async def public_key(req: Request, call_next):
    if req.url.path.endswith("/demo-reader") and req.method == "GET":
        return JSONResponse({"key": key("reader")}, headers={"Cache-Control": "no-store"})
    start = time.perf_counter()
    tasks = BackgroundTasks()
    try:
        res = await call_next(req)
    except Exception:
        if req.url.path.endswith(("/predict", "/predict/batch")):
            tasks.add_task(record_request, 500, (time.perf_counter() - start) * 1000)
            await tasks()
        raise
    if req.url.path.endswith(("/predict", "/predict/batch")):
        tasks.add_task(record_request, res.status_code, (time.perf_counter() - start) * 1000)
        res.background = tasks
    res.headers["X-Caliber-Schema"] = SCHEMA
    res.headers["X-Caliber-Corpus"] = CORPUS
    res.headers["Server-Timing"] = f"total;dur={(time.perf_counter() - start) * 1000:.3f}"
    return res


def prepare(c):
    versions = all_docs(c, "model_versions")
    live = [x for x in versions if x["state"] in ["active", "shadow", "canary"]]
    return [(d, bundle(d)) for d in live], current(c)


def handle(c, config, row, batch=None):
    models, policy = config
    now = datetime.now(UTC)
    request = uid()
    answer = None
    row = row.copy()
    if row.get("channel") is not None and row["channel"] not in CHANNELS:
        row["channel"] = "Unknown"
    if row.get("observed_at") is not None:
        try:
            row["observed_at"] = instant(row["observed_at"]).isoformat()
        except ValueError:
            row["observed_at"] = "Invalid"
    for d, m in models:
        served = d["state"] == "active"
        res = predict(d, m, row, now, policy, request, served, stream="explorer", batch=batch)
        put(c, "predictions", res["id"], res)
        if served:
            answer = res
    if not answer:
        raise ValueError("No active model")
    return answer


@app.post("/predict", response_model=Forecast)
def single(x: Packet):
    with connect() as c:
        return handle(c, prepare(c), x.model_dump())


@app.post("/predict/batch")
def batch(x: Batch, idempotency_key: Annotated[str, Header(min_length=1, max_length=100)]):
    from pydantic import ValidationError

    with connect() as c:
        token = digest(idempotency_key)
        h = digest(x.rows)
        c.execute("SELECT pg_advisory_xact_lock(%s)", (int(token[:14], 16),))
        prior = get(c, "batches", token)
        if prior:
            if prior["hash"] != h:
                raise ValueError("Idempotency key already used with different rows")
            return prior
        config = prepare(c)
        rows = []
        for i, r in enumerate(x.rows):
            try:
                rows.append(handle(c, config, Packet.model_validate(r).model_dump(), token))
            except ValidationError as exc:
                rows.append(
                    dict(
                        index=i,
                        status="invalid",
                        errors=[dict(field=e["loc"][0], rule=e["msg"]) for e in exc.errors()],
                    )
                )
        result = dict(hash=h, rows=rows, synthetic=True)
        put(c, "batches", token, result)
        return result


def item(c, table, k):
    doc = get(c, table, k)
    if not doc:
        raise HTTPException(404, "Unknown version or report")
    return doc


@app.get("/models")
def models():
    with connect() as c:
        return all_docs(c, "model_versions")


@app.get("/models/{k}")
def model(k: str):
    with connect() as c:
        return item(c, "model_versions", k)


@app.post("/models/{k}/register", dependencies=[Depends(writer)])
def registration(k: str):
    records = json.loads((HOME / "records.json").read_text())
    if k not in records:
        raise HTTPException(404, "Local training record required")
    with connect() as c:
        register(c, records[k])
        return get(c, "model_versions", k)


@app.post("/models/{k}/transition", dependencies=[Depends(writer)])
def promote(k: str, x: Move):
    with connect() as c:
        return transition(c, k, **x.model_dump())


@app.post("/models/{k}/rollback", dependencies=[Depends(writer)])
def restore(k: str, x: Note):
    with connect() as c:
        return rollback(c, k, **x.model_dump())


@app.get("/shadow-runs/{k}")
def shadow(k: str):
    with connect() as c:
        return item(c, "shadow_runs", k)


@app.get("/monitoring")
def monitor():
    with connect() as c:
        latest = c.execute("SELECT doc FROM monitoring_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        return dict(scanner=get(c, "monitoring_snapshots", "scanner"), latest=latest[0])


@app.get("/threshold-policies")
def policies():
    with connect() as c:
        return all_docs(c, "threshold_policies")


@app.post("/threshold-policies", dependencies=[Depends(writer)])
def change(x: Policy):
    with connect() as c:
        return add_policy(c, x.elevated, x.high, x.actor, x.reason)


def sample(c, k):
    return c.execute(
        """SELECT (p.doc->>'probability')::float,(l.doc->>'value')::int,p.doc->'input'->>'channel',(p.doc->'input'->>'pages')::int
 FROM predictions p JOIN labels l USING(id) WHERE p.doc->>'stream'='shadow' AND p.doc->>'model'=%s AND p.doc->>'status'='scored' ORDER BY p.id""",
        (k,),
    ).fetchall()


@app.post("/threshold-policies/simulate")
def simulate(x: Cuts):
    if not 0 < x.elevated < x.high < 1:
        raise ValueError("Require 0 < elevated < high < 1")
    with connect() as c:
        k = next(d["id"] for d in all_docs(c, "model_versions") if d["state"] == "active")
        rows = sample(c, k)

        def sim(items):
            p, y = map(np.asarray, zip(*[r[:2] for r in items]))
            return [point(y, p, t) for t in (x.elevated, x.high)]

        return dict(
            model=k,
            window="M16–18",
            mature_scored=len(rows),
            overall=sim(rows),
            small_partner=sim([r for r in rows if r[2] == CHANNELS[-1] and r[3] <= 5]),
        )


@app.get("/metrics")
def metrics():
    with connect() as c:
        return all_docs(c, "eval_runs")


@app.get("/audit")
def logs(entity: str | None = None, event: str | None = None):
    with connect() as c:
        log = all_docs(c, "audit_log")
        return dict(
            verified=chain(log),
            events=[
                e
                for e in log
                if (not entity or e["entity"] == entity) and (not event or e["event"] == event)
            ],
        )


@app.get("/exports/predictions.json")
def export(limit: int = 100, after: str = ""):
    if not 1 <= limit <= 1000:
        raise HTTPException(422, "Limit must be 1–1000")
    with connect() as c:
        data = [
            x[0]
            for x in c.execute(
                "SELECT doc FROM predictions WHERE id>%s ORDER BY id LIMIT %s", (after, limit)
            )
        ]
        return dict(
            synthetic=True,
            window="Per record at timestamp",
            rows=data,
            next=data[-1]["id"] if data else None,
        )


@app.get("/console")
def snapshot():
    with connect() as c:
        log = all_docs(c, "audit_log")
        versions = all_docs(c, "model_versions")
        return dict(
            synthetic=True,
            fields=FIELDS,
            stories=json.loads((BASE / "seeds/story_cases.json").read_text()),
            models=versions,
            policy=current(c),
            policies=all_docs(c, "threshold_policies"),
            weights={d["id"]: bundle(d) for d in versions if d["state"] == "active"},
            shadow=get(c, "shadow_runs", "SR-1"),
            monitor=get(c, "monitoring_snapshots", "scanner"),
            drill=get(c, "eval_runs", "drill"),
            golden=get(c, "eval_runs", "golden"),
            benchmark=next(
                (
                    r[0]
                    for r in c.execute(
                        "SELECT doc FROM eval_runs WHERE id LIKE 'load-%' ORDER BY doc->>'at' DESC LIMIT 1"
                    )
                ),
                None,
            ),
            log=log,
            verified=chain(log),
            sample=sample(c, next(d["id"] for d in versions if d["state"] == "active")),
        )
