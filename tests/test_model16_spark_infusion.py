"""(R10 MODEL16, AUDIT82 A67-162) the 1.0 Spark gem still consumes a Cold Infusion: it stays in the 1.0 consumers."""
from builder.search import conditions


def test_spark_consumes_cold_infusion_under_both_rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert conditions.infusion_consumers()["Spark"] == ("Cold",)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.infusion_consumers()["Spark"] == ("Cold",)
