# API walkthrough

The API runs at http://127.0.0.1:8000 with Compose. The console proxies requests under /api/. The demo reader credential is intentionally public at /demo-reader. Send it as X-API-Key. The service stores every new valid request and pairs v1 with unserved v2. The browser preview has no network or persistence.

```sh
BASE=http://127.0.0.1:8000
READER=$(curl -fsS "$BASE/demo-reader" | python3 -c 'import json,sys; print(json.load(sys.stdin)["key"])')
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
curl -fsS "$BASE/predict" -H "X-API-Key: $READER" -H "Content-Type: application/json" \
  -d "{\"observed_at\":\"$NOW\",\"channel\":\"Mail scan\",\"pages\":12,\"missing\":4,\"legibility\":0.57,\"duplicates\":1,\"hour\":14,\"corrections\":2,\"days\":89}"
curl -fsS "$BASE/threshold-policies/simulate" -H "X-API-Key: $READER" \
  -H "Content-Type: application/json" -d '{"elevated":0.40,"high":0.70}'
```

| Method | Path | Behavior |
|---|---|---|
| POST | /predict | Single synthetic packet. Probability rounded to eight decimal places or null. |
| POST | /predict/batch | JSON object containing rows, 1–100 objects. Include Idempotency-Key. Valid rows score even when others have schema errors. |
| GET | /models and /models/{id} | Registry state, training record, card, signed manifest and release evidence |
| POST | /models/{id}/register | Writer only. Resolve an existing signed local training record, with no artifact upload. |
| POST | /models/{id}/transition | Writer only. Actor, reason, state and matching run for promotion. |
| POST | /models/{id}/rollback | Writer only. Actor and reason. A previously approved target must exist. |
| GET | /shadow-runs/SR-1 | Frozen comparison on the paired replay |
| GET | /monitoring | Scanner replay and latest monitoring snapshot |
| GET, POST | /threshold-policies | List or append. Writer needed to append. Use actor, reason, elevated and high. |
| POST | /threshold-policies/simulate | Evaluate cutoffs on mature scored shadow records |
| GET | /metrics | Evaluation runs, rehearsal and any local benchmarks |
| GET | /audit | Optional entity and event filters. Chain check covers the unfiltered log. |
| GET | /exports/predictions.json | Use limit up to 1,000 and after with the returned next ID. Read on a quiet dataset for a consistent export. |
| GET | /console | Synthetic UI data and scoring artifacts for the active version |

Only the local operator should access the writer key with `docker compose exec backend cat var/writer`. Keep it out of source control, screenshots and public clients. Example writer transition body for /models/v2/transition follows. The seeded gate returns HTTP 409 because the slice failed.

```json
{"state":"active","actor":"demo-reviewer","reason":"Inspect the release gates","run":"SR-1"}
```

The initial v1 has no prior release. Inspect the isolated rehearsal via /metrics or the console. Rerunning the entire seed in a fresh database produces another drill. The hourly job recomputes the planted scanner window from stored records and summarizes recent API activity. Explorer packets have no invented follow-up outcomes. Fixed shadow results refer to TP-1 and the stated synthetic cutoff. A newer policy requires new paired evidence before promotion.

Each prediction has its own ID. The request ID links the served and shadow records. Use the recorded timestamp as the reference clock when replaying a snapshot. The same packet, artifact and policy must match within 1e-8 with identical bands. Missing fields and outliers return 200 with warnings or explicit abstention. Invalid types and extra keys return 422. Missing authentication gives 401, reader writes give 403 and registry or idempotency conflicts give 409.
