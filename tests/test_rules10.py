"""The 1.0 rules switch (builder/rules10.py): 1.0 is the default; POE2_RULES=0.5 turns 0.5's rules back on (R10 REL1)."""
from builder import rules10


def test_default_is_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert rules10.on() is True


def test_poe2_rules_0_5_turns_it_off(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert rules10.on() is False
    monkeypatch.setenv("POE2_RULES", " 0.5 ")
    assert rules10.on() is False


def test_other_values_keep_1_0(monkeypatch):
    for value in ("1.0", "1", ""):
        monkeypatch.setenv("POE2_RULES", value)
        assert rules10.on() is True
