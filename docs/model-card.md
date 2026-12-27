# Model card • FS-1 and TP-1

Caliber estimates a synthetic packet's probability of needing human document review within 14 days. Its only use is demonstrating queue planning and model operations. People own policy, work order and any real decision. No real-world accuracy, fairness or staffing claims are supported.

Both models train on M01–08. A full month separates each fitted stage from the next. The M10–11 sigmoid calibrator fits only validation labels. M13–15 is the untouched frozen evaluation. The M16–18 stream provides separate paired evidence. See [inputs and generating mechanism](../backend/ml/data_dictionary.md). The perfect post-review feature, reviewer minutes, is rejected before training.

- **v1** uses logistic regression with training-only standardization, one-hot channels and a validation sigmoid. The exported weights incorporate the standardization. Signed contributions equal calibrated weights times deviations from training means, grouped by input. Add the calibrated margin at the training center to their sum to reproduce the logit, within rounding.
- **v2** uses 105 histogram boosting iterations with up to 23 leaves. A stress fixture applies 1.8 times the native margin plus 0.43 before sigmoid calibration. The report preserves native, stressed and recalibrated values separately. A positive affine transformation preserves ranking. The deliberate stress demonstrates a calibration failure and does not imply this library naturally exhibits that error. Local explanations compare each feature to its training median or the online channel with all other features fixed. Eight single replacements bound cost. These differences can interact, need not sum to the margin and can create unusual combinations.
- Neither explanation identifies causes or gives advice. A higher score means higher estimated review workload only.

## Release criteria

To enter shadow, a signed local artifact must include a card and compatible band format, AUC at least .72, Brier below .21, ten-bin ECE below .08 and absolute high-band error below .12. The initial v1 bootstrap has no predecessor. Later activation and canary transitions need an independent label, reason and matching model hashes and policy in a paired report.

Shadow gates require at least 1,000 mature scored pairs, AUC and average precision no more than .005 below baseline, Brier at most .005 worse, ECE below .06, absolute high-band gap below .07, small-partner recall loss at most .05, abstention increase at most .01, p95 scoring time below 50 ms and absolute change in elevated-or-higher share below .20. The shadow slice failure is an expected regression test. v2 stays in shadow. Release requires remediation and a fresh evaluation. No exception button exists.

JSON evidence includes the exact [v1](evidence/v1-report.json) and [v2](evidence/v2-report.json) training reports, ten-bin counts, Wilson intervals for proportions and synthetic slice denominators. AUC, AP, Brier and ECE are point estimates. The 75% to below 85% check allows a five percentage point gap from the mean estimate. This local tolerance is a teaching example.
