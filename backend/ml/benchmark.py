"""Loopback measurements against a fresh ASGI process and a warm, seeded database."""

import json
import resource
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from app.contract import BASE
from app.reports import pct
from app.store import connect, put, stamp, uid
from ml.train import HOME, key, verify


def main():
    base = "http://127.0.0.1:9818"
    headers = {"X-API-Key": key("reader")}
    start = time.perf_counter()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "9818", "--log-level", "error"]
    )
    try:
        with httpx.Client(base_url=base, headers=headers, timeout=20, trust_env=False) as client:
            row = json.loads((BASE / "seeds/story_cases.json").read_text())["Mail scan"] | dict(
                observed_at=stamp()
            )
            for _ in range(400):
                if proc.poll() is not None:
                    raise RuntimeError("ASGI process failed")
                try:
                    client.post("/predict", json=row).raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("Service did not start")
            cold = (time.perf_counter() - start) * 1000
            records = json.loads((HOME / "records.json").read_text())
            load = {}
            for k, r in records.items():
                start = time.perf_counter()
                verify(r)
                load[k] = (time.perf_counter() - start) * 1000

            def job(size):
                h = {"Idempotency-Key": uuid.uuid4().hex}
                start = time.perf_counter()
                response = client.post(
                    "/predict" if size == 1 else "/predict/batch",
                    headers=h,
                    json=row if size == 1 else {"rows": [row] * size},
                )
                return (time.perf_counter() - start) * 1000, response.status_code != 200

            tests = []
            with ThreadPoolExecutor(4) as pool:
                for size, n in [(1, 80), (10, 24)]:
                    times, errors = zip(*pool.map(job, [size] * n))
                    tests.append(dict(kind=f"{size} packet(s)", n=n, errors=sum(errors), **pct(times)))
    finally:
        proc.terminate()
        proc.wait(timeout=20)
    report = dict(
        synthetic=True,
        versions=["v1", "v2"],
        policy="TP-1",
        schema="FS-1",
        data="DS-1",
        corpus="GC-1",
        at=stamp(),
        concurrency=4,
        tests=tests,
        cold_ms=cold,
        load_ms=load,
        peak_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    )
    (HOME / "benchmark.json").write_text(json.dumps(report, indent=2))
    with connect() as c:
        put(c, "eval_runs", "load-" + uid(), report)
    print(report)
    assert all(r["errors"] == 0 and r["p95"] < 2000 for r in tests)


if __name__ == "__main__":
    main()
