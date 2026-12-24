from copilot.evaluation import run_eval


async def test_offline_eval_meets_thresholds(settings):
    report = await run_eval(settings, write_reports=False)
    s = report["summary"]
    assert s["evidence_completeness"] == 1.0
    assert s["groundedness"] == 1.0
    assert s["decision_accuracy"] >= 0.85
    assert s["fraud_recall"] >= 0.9
    assert s["false_escalation_rate"] <= 0.15
