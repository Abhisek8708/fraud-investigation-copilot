# LLM evaluation report (openai/gpt-oss-120b)

| Metric | Value |
| --- | --- |
| cases | 32 |
| mode | openai/gpt-oss-120b |
| decision_accuracy | 0.531 |
| fraud_recall | 1.0 |
| false_escalation_rate | 0.25 |
| genuine_sent_to_monitor | 0.688 |
| ring_detection | 1.0 |
| evidence_completeness | 1.0 |
| groundedness | 0.531 |
| fallback_cases | 0 |
| avg_latency_s | 1.84 |
| avg_tokens_per_case | 3446 |
| total_cost_usd | 0.0228 |

## Misclassified cases

| Alert | Pattern | Expected | Predicted |
| --- | --- | --- | --- |
| A-0016 | genuine | close_genuine | monitor |
| A-0060 | genuine | close_genuine | monitor |
| A-0087 | genuine_high_value | close_genuine | monitor |
| A-0094 | genuine | close_genuine | monitor |
| A-0096 | genuine_travel | close_genuine | monitor |
| A-0099 | genuine_travel | close_genuine | monitor |
| A-0100 | genuine_high_value | close_genuine | monitor |
| A-0109 | genuine_high_value | close_genuine | block_card |
| A-0119 | genuine | close_genuine | monitor |
| A-0127 | genuine | close_genuine | monitor |
| A-0136 | genuine_travel | close_genuine | block_card |
| A-0176 | genuine_travel | close_genuine | monitor |
| A-0177 | genuine_travel | close_genuine | monitor |
| A-0181 | genuine_high_value | close_genuine | block_card |
| A-0205 | genuine_high_value | close_genuine | block_card |
