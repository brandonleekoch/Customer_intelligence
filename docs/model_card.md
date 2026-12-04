# Model card · next-calendar-month churn

| Item | Description |
|---|---|
| Model | L2 Logistic Regression (C = 0.15), training-only numeric imputation and scaling, one-hot encoding, and sigmoid calibration fitted on Jan–Mar 2025. |
| Intended use | Portfolio demonstration, synthetic aggregate recurring revenue exposure, and comparative retention prioritization research for currently active customers. |
| Out of scope | Automated outreach, decisions affecting real customers, causal intervention estimates, forecasts of cash or realized losses, and scoring across changed data contracts. |
| Training data | 216,242 customer-cutoff rows across Feb–Dec 2024, from 35,821 synthetic customers. The 34-feature allowlist uses only assignment-time attributes and completed observations. |
| Evaluation | Candidate fitting uses training, calibration uses Jan–Mar 2025, and selection uses Apr–Jul 2025. Untouched test is Aug–Dec 2025. Existing customers can recur in different time blocks. |
| Test performance | ROC-AUC 0.549, AP 0.0572 at 4.84% prevalence, Brier 0.045979, log loss 0.193101, calibration bias +0.11 pp. The highest-risk 10% ranking yields 6.41% precision and 13.25% recall. |
| Operating policy | Abstain at assumed $1 cost and 20% preventability under the observed validation comparisons. The per-cutoff capacity ceiling is 10%. |
| Risk and failure modes | Weak ordering, low precision, potentially drifting calibration, sparse or shifted categories, measurement delays, exposure truncation, and uncertain economics. Mean cohort age changes significantly over time. The observed model assumes canonical timestamps reflect when data are available. |
| Monitoring | Confirm schema and temporal availability, compare current tenure and engagement distributions to reference periods, track precision and calibration once labels mature, and audit assumption sensitivity before any action. |
| Synthetic data | All assignments, outcomes, usage and financial quantities are generated. Model and segmentation results carry no real-world validation or production-readiness claim. |

The local artifact is a Joblib serialization containing the model and preprocessing. Load only artifacts you generated and trust, since loading a Joblib file may execute code. See [feature definitions](modeling_methodology.md), [model analysis](../reports/machine_learning_analysis.md), and [reproduction](../README.md#reproduce-milestone-4).
