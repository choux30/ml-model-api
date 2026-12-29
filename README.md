This system uses synthetic operational records only and estimates the probability that a synthetic application packet will need manual document review. It never decides eligibility, never denies a benefit, never approves or rejects a person, never moves money, and never takes a customer-facing action. A human owns the queue, the threshold policy, and every decision about a real case.

# Caliber | ML Model API

**[Live demo](https://caliber.kaseymerschoff.com/)** · Offline preview of saved synthetic results; the connected service runs locally.

A challenger ranked synthetic packets better and captured 80 fewer reviews than the baseline on one small slice of shadow traffic. Caliber keeps it out of service. The project follows a model from a reproducible training run through paired scoring, a blocked promotion and an isolated rollback drill.

[![Caliber checks](https://github.com/choux30/ml-model-api/actions/workflows/ci.yml/badge.svg)](https://github.com/choux30/ml-model-api/actions/workflows/ci.yml)

**Try it locally.** [Download Caliber.html](https://github.com/choux30/ml-model-api/raw/refs/heads/main/Caliber.html) and open it in a browser for an offline walkthrough. It includes the fitted v1 coefficients and the seeded evidence. Scoring and policy simulations work locally. Results are temporary. The [connected version](#run-locally) stores predictions, runs the shadow model and enforces writer authorization. The connected service runs locally.

![Registry and release evidence](docs/evidence/registry.png)

## Two-minute walkthrough

1. Select **Logistic regression**. Reviewer minutes would perfectly predict the outcome, but they arrive after review. The training contract rejects them.
2. In **Prediction explorer**, select **Out of distribution** and **Score packet**. The unseen channel, 420 pages and 49-hour-old features produce three named triggers and no probability. Try **Missing history** to see the one permitted imputation.
3. In **Shadow report**, inspect the small-partner recall gate. Under TP-1 the active model captured 123 of 206 reviews and the challenger captured 43. Better overall AUC cannot override this gate.
4. In **Monitoring**, switch from mail scan to all channels. The aggregate hides the alert. Compare the M11–12 control with the M12–13 change.
5. In **Audit log**, select **View rollback drill**. The rehearsal restored v1, with both prediction histories intact. In **Threshold simulator**, vary either cutoff to see the cost of bringing more packets forward.

## Run locally

From the extracted project folder on a Mac or Linux machine with Docker Compose, a running Docker engine and OpenSSL, run these three commands. Initial image and dependency downloads require network access. Training and inference use local computation.

```sh
sh setup.sh
docker compose up --build -d --wait
docker compose exec backend python -m ml.train --smoke
```

Open [the console](http://127.0.0.1:8080) or [FastAPI docs](http://127.0.0.1:8000/docs). Compose seeds a PostgreSQL 16 database, trains the full models, runs the gates and rehearsal, and starts an hourly monitoring job. The final command trains a smaller 14,400-row smoke fixture in its own directory. Exact demo measurements come from the full seed. Use `docker compose down` to stop without erasing volumes. Keep the artifact volume, secret file and database together. See [verification](docs/verification.md) for a Docker-free workflow.

## What the synthetic results show

DS-1 has 72,000 packets over 18 invented 30-day months. Training uses 32,000 rows in M01–08. M10–11 provides 8,000 calibration rows. M09 and M12 separate the fitting windows so labels have time to mature. The next tables cover 12,000 frozen M13–15 packets with 6,045 positive labels. There are no abstentions on these valid rows. Neither these figures nor the test count estimates performance on real applications. Real use would need representative labels, legal and policy review, reviewer testing and shadow validation on the actual workflow.

| Model | ROC AUC | Average precision | Brier | 10-bin ECE | At or above 35% | Captured reviews | Small partner recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 logistic | .7747 | .7837 | .1940 | .0321 | 7,657/12,000 | 4,958/6,045 | 250/370 |
| v2 boosting | .8187 | .8398 | .1706 | .0279 | 6,460/12,000 | 4,731/6,045 | 79/370 |

The high-band stress fixture deliberately inflates v2's native margin before calibration. Its mean high-band estimate was 91.2%, while 4,091 of 5,043 packets needed review (81.1%). After calibration the estimated 85.0% was close to the observed 3,529 of 4,128 (85.5%). Band membership changes. The [model card](docs/model-card.md) explains the stress fixture, model-specific explanations, release limits and uncertainty.

### Reliability on invented data

The bin limits are lower-inclusive and upper-exclusive, with 100% included in the last bin. Observations count positive labels among all scored packets in that bin. Near 80% (75% to below 85%), v1 estimated 79.8% and observed 833/985, while v2 estimated 80.4% and observed 780/966. Both are within the chosen five-point tolerance. This does not demonstrate calibration outside DS-1.

| Bin | v1 estimate | v1 observed | v2 estimate | v2 observed |
|---|---:|---:|---:|---:|
| 0–10% | 8.7% | 20/136 (14.7%) | 6.7% | 149/647 (23.0%) |
| 10–20% | 15.8% | 244/1334 (18.3%) | 15.4% | 463/2398 (19.3%) |
| 20–30% | 25.1% | 531/1960 (27.1%) | 24.4% | 518/1919 (27.0%) |
| 30–40% | 35.1% | 648/1843 (35.2%) | 34.5% | 359/1028 (34.9%) |
| 40–50% | 44.9% | 791/1645 (48.1%) | 44.7% | 314/680 (46.2%) |
| 50–60% | 54.9% | 838/1409 (59.5%) | 55.2% | 438/752 (58.2%) |
| 60–70% | 64.9% | 918/1277 (71.9%) | 64.9% | 548/861 (63.6%) |
| 70–80% | 74.8% | 879/1100 (79.9%) | 75.2% | 594/797 (74.5%) |
| 80–90% | 84.8% | 769/862 (89.2%) | 85.6% | 1147/1328 (86.4%) |
| 90–100% | 93.5% | 407/434 (93.8%) | 94.0% | 1515/1590 (95.3%) |

### Independent shadow window

The M16–18 replay sampled every second packet. Of 6,000 requests, 5,067 had mature labels and 933 were still pending. Both models abstained on 31/6,000. Of 26 mature abstentions, 13 actually needed review. Compare quality on the remaining 5,041 mature scored pairs. Among all 5,969 scored pairs, 1,083 moved up a band, 1,133 moved down and 3,753 stayed put. The [paired report](docs/evidence/shadow.json) preserves candidate volumes, latency, quality by slice and all seven checks.

Mail-scan legibility PSI reached 2.415 and missing-field PSI reached .793. Observed manual reviews rose from 218/536 to 396/526 scored packets in that channel. No other channel crossed the paired PSI and distribution-test limits. The [scanner record](docs/evidence/monitor.json) includes the stable comparison, score shift, sample sizes, missingness and effect sizes. These are deliberately planted changes.

## Architecture and operating rules

Python and scikit-learn generate the data, fit the two models, calibrate on a later window and export numeric JSON. FastAPI validates synthetic requests, loads verified artifacts and writes both served and unserved records to PostgreSQL. A React and TypeScript console reads the API through a same-origin reverse proxy. Separate scripts produce an offline preview and evidence bundle.

1. **Separate the estimate, policy and human decision.** The score estimates review need. The versioned queue policy assigns routine below .35, elevated from .35 and high from .65. A person controls the queue. No endpoint acts on a person.
2. **Gate calibration.** AUC measures ranking. The Brier score and reliability gaps test probability quality. An inflated score can waste review capacity even when ranks are unchanged.
3. **Require shadow evidence.** Scoring the same requests exposes band changes and small-slice regressions. A matched report is mandatory after the founding baseline. A separate rehearsal promotes an identical qualified copy through canary to active. The blocked challenger never serves.
4. **Preserve provenance.** Predictions contain the normalized snapshot and hash, dataset, training code hash, model, contract, policy, corpus, timestamp, warnings, explanation and latency. Audit entries link to the previous digest. Rollback changes registry state and preserves history.
5. **Abstain explicitly.** A typed contract violation yields human review and named triggers. The model never extrapolates a score for such a packet.

### FS-1 at a glance

All raw fields must be observable by intake. The snapshot may be at most 24 hours old. See the [data dictionary](backend/ml/data_dictionary.md) for exact distributions and the outcome formula.

| Input | Limits | Missing | Timing |
|---|---|---|---|
| Channel | Four exact intake categories | Abstain | Intake |
| Pages and duplicates | 1–60 and 0–12, duplicates below pages | Abstain | Intake |
| Missing fields and legibility | 0–15 and 0–1 | Abstain | Intake |
| UTC hour and prior corrections | 0–23 and 0–10 | Abstain | Intake |
| Days since closure | 0–730 | Warn and fill training median | Intake |
| Feature timestamp | Time zone required | Abstain | Validation only |
| Reviewer minutes and outcome | Excluded leakage | Never infer | Post-review |
| Audit code | Excluded evaluation slice | Never infer | Evaluation only |

Protected characteristics, real identifiers and documents have no place in this synthetic model. Audit codes measure invented slice variation and cannot establish fairness.

## Failures and guardrails

| Failure | Guardrail | Reproducible evidence |
|---|---|---|
| A post-outcome feature makes the model look perfect | Closed feature order, timing labels and explicit refusal | test_leakage, test_labels_and_split |
| Shuffling hides time-dependent changes | Ordered windows with maturation gaps | test_labels_and_split |
| Overconfident forecasts distort staffing | Validation sigmoid and high-band error checks | test_frozen |
| Better averages hide small-packet losses | Compare paired recall with a five-point tolerance | test_paired, test_api_denies_challenger |
| An unseen channel gets a confident score | Return all contract triggers without a score | test_contract and browser abstention check |
| A new cutoff overloads the queue | Mature-label simulation, separate policy history and writer key | test_policy, test_sim |
| Unsafe serialized model executes code | Signed local numeric artifacts and no upload path | test_integrity, test_banned |
| Rollback loses history | Isolated drill, state transition, append-only rows | test_rollback, test_immutable |
| Retry creates another batch | Lock and persist the response by key and payload hash | test_mixed_retry |

## Verification and limits

Local runs passed 185 backend tests and 92 frontend tests, including overlapping checks of 91 frozen cases. Four concurrent loopback clients produced 0 errors in 80 single and 24 ten-packet requests. Single p95 was 228 ms, batch p95 was 235 ms and process start through first prediction took 3.19 seconds against an already seeded database. These are local synthetic measurements. See [verification](docs/verification.md) for the hardware scope, automated accessibility checks and outstanding checks.

This build keeps the useful ideas from the evaluation harness, data pipeline, versioned rules, accessibility checks and deadline tracker. Relay's denominators, Dispatch's human routing, Proofsheet's provenance and Clausework's change history carry over. The new work is the learned model lifecycle, validation calibration, delayed outcomes, channel drift and paired release test.

A small custom registry makes state changes and failure cases inspectable. A team managing many models, independent owners or regulated releases should adopt a managed registry or MLflow with access controls, version retention and external audit storage. A feature platform becomes worthwhile when multiple pipelines must share point-in-time joins. The demo has no automatic retraining, unsupervised promotion, uploaded models, live canary splitting or real-world decision workflow. See [trust boundaries](docs/threat-model.md) and [API examples](docs/api.md).
