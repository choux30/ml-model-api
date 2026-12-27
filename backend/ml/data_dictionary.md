# DS-1 data dictionary

Seed 261226 gives 4,000 synthetic rows per 30-day month starting 2025-01-01 UTC. There are no people, documents or agency records. Each row is independent. The public input is a closed schema. Only the first eight fields enter either model. All inputs are snapshots at intake.

| Field | Generation and domain | Missing or invalid |
|---|---|---|
| channel | Online upload 39%, Mail scan 27%, In-person scan 16%, Partner referral 18% | Exact text required. Unknown or absent routes to a human. |
| pages | Geometric p=.085, capped at 60, minimum 1 | Abstain |
| missing | Count of blank form fields, Poisson mean 1.85, capped at 15 | Abstain |
| legibility | Normal mean .785 and standard deviation .126, clipped to [0,1], four decimals | Abstain |
| duplicates | Poisson mean .65, bounded by 12 and pages minus one | Abstain |
| hour | Integer UTC hour 0 through 23 | Abstain |
| corrections | Prior correction count, Poisson mean 1.13, capped at 10 | Abstain |
| days | Days since a related packet closed, integer 0 through 730 | Use training median 363 with a warning if absent. Abstain outside bounds. |
| observed_at | Offset-aware ISO timestamp, from 0 through 24 hours old | Abstain if missing, malformed, stale or future. Never a model feature. |

Bad types and extra fields produce validation errors. A valid typed packet with a contract violation receives a successful abstention and all applicable triggers. Channel values outside the vocabulary and malformed timestamps are normalized before persistence. Only synthetic inputs belong here.

## Outcome generation

The code in generate_dataset.py implements the following logit. Brackets denote indicator functions. Draw an independent uniform value u and record needed_review = 1 when u is below sigmoid(z).

```text
z = -2.25 + .21 missing + 2.15 (.8 - legibility)
    + .23 duplicates + .22 corrections
    + .38 [days < 21] + .47 [hour < 6] + .30 [pages > 20]
    + 2.40 [missing >= 3 and legibility < .75]
    + 1.65 [duplicates > 0 and pages <= 12]
    + 1.55 [hour >= 19 and corrections >= 2]
    + .60 [partner] - 2.90 [partner and pages <= 5 and month <= 12]
```

Starting in month 13, only mail scans lose .215 legibility before clipping and have 1.65 additional expected blank fields. Separately, the special small-partner discount disappears. The latter change represents a shift in the relationship between features and labels. A tree that learned the old interaction can now miss reviews. The label represents manual document review within 336 hours and is withheld until that window closes.

## Fields withheld from scoring

- reviewer_minutes equals zero for a negative outcome and a random integer from 1 to 50 for a positive one. It perfectly leaks the answer.
- needed_review and draw are the target and private generator draw. Neither is available at intake.
- month controls temporal splits and the two planted changes.
- audit_group is an independent fictional A, B or Sparse code with respective probabilities .54, .458 and .002. It is only for measuring slices. No protected attributes enter the dataset or input contract.

Slices group packets by channel, pages (1–5, 6–20, 21–60), legibility (below .60, .60 to below .80, .80 and above), audit code and the small-partner intersection. Quality is withheld below 80 scored mature cases or 15 of either outcome. No inference about real-world fairness follows from these categories.
