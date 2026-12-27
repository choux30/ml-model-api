import os
import uuid
from datetime import UTC, datetime

import psycopg
from psycopg.types.json import Jsonb

from app.contract import BASE, digest


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"])


def stamp():
    return datetime.now(UTC).isoformat()


def uid():
    return uuid.uuid4().hex


def migrate(c):
    c.execute((BASE / "app/schema.sql").read_text())


def lock(c):
    c.execute("SELECT pg_advisory_xact_lock(731922)")


def put(c, table, k, doc):
    # Table names here and in get/all_docs are constants supplied by internal callers.
    c.execute(f"INSERT INTO {table}(id,doc) VALUES(%s,%s)", (k, Jsonb(doc)))


def get(c, table, k):
    row = c.execute(f"SELECT doc FROM {table} WHERE id=%s", (k,)).fetchone()
    return row[0] if row else None


def all_docs(c, table):
    return [r[0] for r in c.execute(f"SELECT doc FROM {table} ORDER BY id")]


def current(c):
    return c.execute(
        "SELECT doc FROM threshold_policies ORDER BY (doc->>'sequence')::int DESC LIMIT 1"
    ).fetchone()[0]


def audit(c, event, actor, entity, **payload):
    lock(c)
    last = c.execute("SELECT doc FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    doc = dict(
        event=event,
        actor=actor,
        entity=entity,
        payload=payload,
        time=stamp(),
        previous=last[0]["hash"] if last else "0" * 64,
    )
    doc["hash"] = digest(doc)
    c.execute("INSERT INTO audit_log(doc) VALUES(%s)", (Jsonb(doc),))
    return doc


def chain(log):
    prev = "0" * 64
    for item in log:
        d = item.copy()
        h = d.pop("hash")
        if d["previous"] != prev or digest(d) != h:
            return False
        prev = h
    return True
