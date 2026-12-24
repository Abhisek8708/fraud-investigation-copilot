# Evaluation report: offline rules, holdout set (30 cases)

| Metric | Value |
| --- | --- |
| cases | 30 |
| mode | offline |
| decision_accuracy | 0.867 |
| fraud_recall | 1.0 |
| false_escalation_rate | 0.143 |
| genuine_sent_to_monitor | 0.143 |
| ring_detection | 1.0 |
| evidence_completeness | 1.0 |
| groundedness | 1.0 |
| fallback_cases | 0 |
| avg_latency_s | 1.11 |
| avg_tokens_per_case | 0 |
| total_cost_usd | 0 |

## Misclassified cases

| Alert | Pattern | Expected | Predicted |
| --- | --- | --- | --- |
| A-0009 | genuine | close_genuine | block_card |
| A-0047 | genuine | close_genuine | monitor |
| A-0065 | genuine_travel | close_genuine | block_card |
| A-0197 | genuine_high_value | close_genuine | monitor |
