"""FIX3: U613 (Charged Staff is one buff, up to your maximum Power Charges), U611 and U840 (names that 1.0 changed). Pure: no PoB."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions as a
from builder.search import models


class _Build:
    def __init__(self, spent, presses, most=3, duration=1.0):
        self.consume_all = {"Power": {a.CHARGED_STAFF: (spent, presses, "stand-in")}}
        self.most, self.duration, self.equipped = most, duration, {}
        self.ctx = SimpleNamespace(gems={}, request=SimpleNamespace(forbid_ledger_entries=[]))

    def call(self, what, **args):
        return {"activeSkills": {"skills": [{"name": a.CHARGED_STAFF, "group": 2, "levelStats": {
                    a.CHARGED_STAFF_MIN: 1, a.CHARGED_STAFF_MAX: 22, a.CHARGED_STAFF_MS: 6000}}]},
                "useRates": {"rates": [{"durationMod": self.duration}]}, "getConfig": {"input": {}},
                "stats": {"PowerChargesMax": self.most, "Speed": 2.0, "HitChance": 100.0}}[what]


def _staff(spent, presses, **kw):
    build = _Build(spent, presses, **kw)
    main = SimpleNamespace(name="Falling Thunder", group=1, attack=True)
    skills = [{"name": a.CHARGED_STAFF, "group": 2}]
    mods, notes = a.Assumptions.charged_staff(SimpleNamespace(build=build), skills, main)
    return {m["name"]: m["value"] for m in mods}, notes[0]


@pytest.mark.parametrize("spent, presses, stacks", [
    (0.1, 0.1 / 3, 1.8),  # (3 stacks for 18 s, pressed every 30 s: 60 % of the time; before: 0.6)
    (1 / 6, 1 / 18, 3.0),  # (the buff never ends)
    (0.5, 1 / 6, 3.0),
    (2.0, 2 / 3, 3.0)])  # (before: 12)
def test_the_stacks_stop_at_the_maximum(spent, presses, stacks):
    mods, note = _staff(spent, presses)
    assert mods["LightningMin"] == pytest.approx(stacks) and mods["LightningMax"] == pytest.approx(22 * stacks)
    assert f"{stacks:.1f} stacks on average" in note["value"] and "ONE buff" in note["basis"]


def test_a_higher_maximum_and_a_longer_buff_count():
    assert _staff(0.5, 0.1, most=5)[0]["LightningMin"] == pytest.approx(5.0)
    assert _staff(0.1, 0.1 / 3, duration=1.5)[0]["LightningMin"] == pytest.approx(0.9 * 3)
    assert _staff(0.0, 0.0)[0] == {}


def test_the_switch_gives_the_old_stacks(monkeypatch):
    monkeypatch.setattr(a, "CHARGED_STAFF_CAP", False)
    assert _staff(2.0, 2 / 3)[0]["LightningMin"] == pytest.approx(12.0)


def test_the_shockwave_lasts_as_long_as_the_buff(monkeypatch):
    seen = []
    monkeypatch.setattr(models, "charged_shockwave_model", lambda main, staff, uses, stacks, *x, **kw: seen.append(stacks) or ([], []))
    monkeypatch.setattr(a, "main_time_share", lambda build, main: 1.0)
    monkeypatch.setattr(a, "gem_named", lambda ctx, name: {"weaponTypes": ["Staff"]})
    found = [SimpleNamespace(name=models.CHARGED_SHOCKWAVE, group=2)]
    main = SimpleNamespace(name="Falling Thunder", group=1, attack=True, triggered=False)
    owner = SimpleNamespace(build=_Build(0.1, 0.1 / 3, duration=1.5))
    a.Assumptions.charged_shockwave(owner, found, main, {"Speed": 2.0})
    monkeypatch.setattr(a, "CHARGED_STAFF_CAP", False)
    a.Assumptions.charged_shockwave(owner, found, main, {"Speed": 2.0})
    assert seen == [pytest.approx(0.9), pytest.approx(0.6)]


def test_the_bells_threshold_by_either_name(monkeypatch):
    assert models.bell_threshold({"spawned_object_ailment_threshold": 6357}) == 6357
    assert models.bell_threshold({"bell_ailment_threshold": 6000}) == 6000
    assert models.bell_threshold(None) == models.bell_threshold({}) == 0
    monkeypatch.setattr(models, "BELL_THRESHOLD_10", False)
    assert models.bell_threshold({"spawned_object_ailment_threshold": 6357}) == 0


def test_retaliates_bonus_is_known_by_its_1_0_name(monkeypatch):
    from builder.search import recovery

    monkeypatch.setattr(recovery, "stun_bar_of", lambda *x: (0.25, "stand-in"))
    monkeypatch.setattr(a, "stun_bar_plan", lambda *x: None)
    monkeypatch.setattr(a, "retaliate_taps_of", lambda build, found, main: "taps")
    for stat in ("support_max_attack_damage_+%_final_from_current_poise", "support_max_attack_damage_+%_final_if_current_poise_is_nonzero"):
        got = a.stun_bar_stats(SimpleNamespace(), [SimpleNamespace(support_stats={stat: 35})], None)
        assert got[models.RETALIATE_TAPS_KEY] == "taps" and got[models.STUN_BAR_STAT] == 0.25
    assert a.stun_bar_stats(SimpleNamespace(), [SimpleNamespace(support_stats={})], None) == {}
