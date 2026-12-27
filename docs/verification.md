# Local verification record

These results cover the local synthetic run. The [GitHub Actions history](https://github.com/choux30/ml-model-api/actions/workflows/ci.yml) shows the checks for each published revision.

| Check | Local result |
|---|---|
| Training | Reduced smoke and full 72,000-row fit. Reproducibility test on a smaller fixture. Both JSON scorers checked against native margins on every frozen test row to numerical tolerance. |
| Database | PostgreSQL 16.2 started with an empty data directory. Schema creation, seeding, re-entry, scheduled computation and immutable row triggers tested. |
| Python | 185 passed. Two upstream deprecation warnings from pytest/AnyIO and Starlette's httpx test client. Ruff and mypy passed for service and ML modules. |
| Frontend | Strict TypeScript build and 92 passing Node tests. The frontend and backend suites both cover GC-1, so their case counts overlap. |
| Browser | Playwright Chromium checked both file and API-backed modes, keyboard activation, outlier reasons, blocked promotion, scanner control, threshold keyboard input and the rollback record. All seven navigation pages checked for page overflow at 390 pixels. |
| Accessibility | axe-core 4.10.3 reported zero violations under the configured WCAG A and AA tags across ten desktop states. The [raw result](evidence/axe.json) lists states. Automated checks do not establish conformance. Full manual tab order, VoiceOver, physical iPhone, zoom and independent user checks remain pending. |
| Remaining environment checks | Docker was unavailable locally. Compose configuration was parsed, but the container build and launch still need verification. CI includes image builds. No public host wake-time measurement is available. |

## Evidence map

- [Training and leakage](evidence/model-card.png) and [outlier handling](evidence/abstention.png)
- [Challenger and slice gate](evidence/shadow.png) and [scanner drift](evidence/monitoring.png)
- [Rollback record](evidence/drill.json) and [rehearsal view](evidence/rollback.png)
- [Golden results](evidence/golden.json), [frozen cases](../backend/golden/cases.json), [mobile form](evidence/mobile.png) and [load measurements](evidence/benchmark.json)

GC-1 contains 91 deliberately chosen feature, timing and combination scenarios. The score bounds were recorded from the frozen logistic fit with ±.002 tolerance. These are regression fixtures, not independent human labels. Exact band cutoffs, partial batches, retries and missing keys have separate tests. Offline, HTTP and batch equality is checked on 23 representative inputs. Changes to a stored fixture or the frozen metric tolerances require a rationale in review.

The shadow window ends at 2026-06-25 00:00 UTC on the synthetic clock. Labels require 336 elapsed hours. None of the 933 pending rows contribute to quality. The rehearsal uses copies of the v1 weights under a newly signed v1r record. Identical paired scores allow promotion through the gates. The drill delays 20 requests by six milliseconds and makes five stale. With 5/20 abstentions and measured p95 above five milliseconds the exercise restores v1. Rehearsal traffic stays in a separate PostgreSQL schema.

## Local benchmark

One Linux sandbox, Python 3.12, PostgreSQL on loopback, one Uvicorn process, four concurrent HTTP clients, single-thread numerical libraries. The benchmark includes request validation, serving and shadow scoring, explanations and database writes. Model latency in the shadow report measures only the scoring call. Times depend on host load. None represent a hosted service.

| Request | Calls | Errors | p50 | p95 | p99 |
|---|---:|---:|---:|---:|---:|
| Single | 80 | 0 | 102.1 ms | 227.9 ms | 254.8 ms |
| Batch of ten | 24 | 0 | 155.1 ms | 234.7 ms | 254.9 ms |

Process launch through first successful prediction took 3.19 s with a seeded database. Local manifest verification and JSON loading took 2.29 ms for v1 and 23.06 ms for v2. Peak child RSS was 185,640 KiB. CI stops on any benchmark error or p95 of at least 2,000 ms. Artifact sizes are in the model reports.

## Reproduce without Docker

Use Python 3.12, Node 22, npm and an empty, dedicated PostgreSQL 16 database on which the owner can create a rehearsal schema. Set DATABASE_URL in the environment. Start at the repository root. Local training generates private keys and artifacts under backend/var. Do not commit that directory.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cd backend
python -m pip install -r requirements-dev.txt
ruff check app ml tests
mypy app ml
python -m ml.train --smoke
python -m app.seed
python -m pytest -q
python -m ml.benchmark
python -m app.monitor
python -m ml.snapshot
cd ../frontend
npm ci
npm run build
npm test
python -m playwright install chromium
python tests/browser.py
cd ../backend
python -m uvicorn dev:site --port 8099
```

Open [the development console](http://127.0.0.1:8099). In this mode API paths start with /api/. Set CONSOLE_URL to the development console URL when running the browser script in a second shell to exercise live scoring. The snapshot and browser scripts replace local evidence with measurements and screenshots from the new run. The standalone build is in frontend/dist. An offline preview is a snapshot, so export it again after a deliberate model or policy change.
