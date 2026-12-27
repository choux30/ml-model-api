"""Run with python -m app.monitor, or on the Compose schedule."""

from app.reports import frame, monitoring
from app.store import connect, get, put, stamp


def refresh():
    with connect() as c:
        records = c.execute("""SELECT p.doc,l.doc->'value' FROM predictions p LEFT JOIN labels l USING(id)
   WHERE p.doc->>'stream'='scanner' ORDER BY p.id""").fetchall()
        frames = frame([r for r, _ in records], {r["id"]: v for r, v in records if v is not None})
        window = stamp()
        recent = c.execute("""SELECT doc->>'model',count(*),count(*) FILTER (WHERE doc->>'status'='abstained'),
  percentile_cont(ARRAY[0.5,0.95,0.99]) within group (order by (doc->>'latency_ms')::float)
  FROM predictions WHERE doc->>'stream'='explorer' AND created_at >= now()-interval '24 hours' GROUP BY 1""").fetchall()
        total, bad, failed, lag = c.execute(
            """SELECT count(*),count(*) FILTER (WHERE status BETWEEN 400 AND 499),count(*) FILTER (WHERE status>=500),percentile_cont(ARRAY[0.5,0.95,0.99]) WITHIN GROUP (ORDER BY elapsed) FROM service_stats WHERE at >= now()-interval '24 hours'"""
        ).fetchone()
        put(
            c,
            "monitoring_snapshots",
            "tick-" + window,
            dict(
                at=window,
                requests_24h=dict(n=total, client_errors=bad, service_errors=failed, latency_ms=lag),
                scanner=monitoring(frames),
                explorer_24h=[
                    dict(model=k, n=n, abstained=a, latency_ms=p, mature=0) for k, n, a, p in recent
                ],
                shadow=get(c, "shadow_runs", "SR-1")["quality"],
            ),
        )


if __name__ == "__main__":
    refresh()
