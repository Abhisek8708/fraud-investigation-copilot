# Evaluation report

| Metric | Value |
| --- | --- |
| cases | 32 |
| mode | offline |
| decision_accuracy | 0.906 |
| fraud_recall | 1.0 |
| false_escalation_rate | 0.0 |
| genuine_sent_to_monitor | 0.188 |
| ring_detection | 1.0 |
| evidence_completeness | 1.0 |
| groundedness | 1.0 |
| fallback_cases | 0 |
| avg_latency_s | 0.95 |
| avg_tokens_per_case | 0 |
| total_cost_usd | 0 |

## Misclassified cases

| Alert | Pattern | Expected | Predicted |
| --- | --- | --- | --- |
| A-0100 | genuine_high_value | close_genuine | monitor |
| A-0109 | genuine_high_value | close_genuine | monitor |
| A-0205 | genuine_high_value | close_genuine | monitor |
