"""PBEXPORT8 (PBEXPORT7's routed UNDERCOUNT; AUDIT96): Catalysing Discharge at 1.0. The bridge copies the overlay's
Fire / Lightning / Cold sets onto set 1 (POE2T29502); 1.0 grants a spell AND an Attack Discharge under one name, and only
the one matching the supported skill fires (models.CATALYSING_KIND_10; POE2T29503). Pure."""
import re
from pathlib import Path
from types import SimpleNamespace

from builder.search import models
from builder.search.assumptions import Assumptions

FIRE = {"Fire": (1.0, "own Ignited Ground")}


def _kill(mods):
    return [m for m in mods if m.get("name") == "Damage" and m.get("type") == "MORE" and m.get("modFlags")]


def test_kind_takes_the_other_discharge_out_by_its_mod_flag():
    mods, notes = models.catalysing_discharge_model(2.0, "test", FIRE, 0.5, None, frozenset(), kind="Attack")
    kill = _kill(mods)
    assert len(kill) == 1 and kill[0]["modFlags"] == ["Spell"] and kill[0]["value"] == -100.0
    assert kill[0]["skill"] == models.CATALYSING_DISCHARGE
    assert "the Attack Discharge fires" in notes[0]["basis"]
    mods, _ = models.catalysing_discharge_model(2.0, "test", FIRE, 0.5, None, frozenset(), kind="Spell")
    assert _kill(mods)[0]["modFlags"] == ["Attack"]


def test_no_kind_changes_nothing():
    with_none, notes = models.catalysing_discharge_model(2.0, "test", FIRE, 0.5, None, frozenset())
    assert not _kill(with_none) and "1.0: the supported skill" not in notes[0]["basis"]


def test_the_kill_line_follows_the_group_tag():
    mods, _ = models.catalysing_discharge_model(2.0, "test", FIRE, 0.5, 3, frozenset(), kind="Attack")
    assert _kill(mods)[0]["group"] == 3


def _run(found, uses):
    calls = []
    real = models.catalysing_discharge_model

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real(*args, **kwargs)

    fake = SimpleNamespace(build=SimpleNamespace(ignited_ground_up=(1.0, "test")),
                           supported_uses=lambda name, main, stats, fired: (uses, None))
    models.catalysing_discharge_model, saved = spy, real
    try:
        mods, notes, live = Assumptions.catalysing_discharge(fake, found, None, {}, set())
    finally:
        models.catalysing_discharge_model = saved
    return calls, mods, notes, live


def _cd(group, attack):
    return models.Skill(models.CATALYSING_DISCHARGE, group, spell=not attack, attack=attack, triggered=True,
                        cooldown=0.5)


def test_one_group_with_both_discharges_is_one_call_named_wide_with_the_attack_kind():
    found = [models.Skill("Whirling Slash", 2, attack=True, melee=True), _cd(2, False), _cd(2, True)]
    calls, mods, notes, live = _run(found, [(2, 1.5, "test")])
    assert len(calls) == 1 and len(notes) == 1 and live == {2}
    args, kwargs = calls[0]
    assert kwargs["kind"] == "Attack" and args[4] is None  # (one group: name-wide, POE2T9813's Full DPS rule)


def test_a_spell_supported_group_fires_the_spell_one():
    found = [models.Skill("Eye of Winter", 1, spell=True), _cd(1, False), _cd(1, True)]
    calls, *_ = _run(found, [(1, 1.0, "test")])
    assert calls[0][1]["kind"] == "Spell"


def test_two_groups_are_tagged_by_group_each_with_its_own_kind():
    found = [models.Skill("Eye of Winter", 1, spell=True), _cd(1, False), _cd(1, True),
             models.Skill("Twister", 2, attack=True), _cd(2, False), _cd(2, True)]
    calls, *_ = _run(found, [(1, 1.0, "test"), (2, 1.0, "test")])
    assert [(c[0][4], c[1]["kind"]) for c in calls] == [(1, "Spell"), (2, "Attack")]


def test_0_5_data_one_discharge_a_group_has_no_kind():
    found = [models.Skill("Whirling Slash", 2, attack=True), _cd(2, False)]
    calls, *_ = _run(found, [(2, 1.5, "test")])
    assert calls[0][1]["kind"] is None


def test_the_bridge_reads_both_1_0_discharges_own_sets():
    text = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    start = text.index("local table05 = {")
    block = text[start:text.index("installStatSetSlots()", start)]
    assert '"TriggeredCatalysingDischargePlayer"' in block and '"TriggeredCatalysingDischargeAttackPlayer"' in block
    assert 'spell_minimum_base_%s_damage' in block and 'main_hand_weapon_minimum_%s_damage' in block
    assert re.search(r"fallback = table05", block)


# (AUDIT97 A67-324) a triggered supported skill, or both kinds / neither, never lets both Discharges fire (~x1.75 OVER)
def test_a_triggered_supported_spell_still_names_the_kind():
    found = [models.Skill("Eye of Winter", 1, spell=True, triggered=True), _cd(1, False), _cd(1, True)]
    calls, *_ = _run(found, [(1, 1.0, "test")])
    assert calls[0][1]["kind"] == "Spell"


def test_a_group_of_both_kinds_or_neither_keeps_one_labelled():
    found = [models.Skill("Tornado", 1, spell=True, triggered=True), models.Skill("Cyclone", 1, attack=True),
             _cd(1, False), _cd(1, True)]
    calls, *_ = _run(found, [(1, 1.0, "test")])
    assert calls[0][1]["kind"] == "Attack" and "both an Attack and a Spell" in calls[0][1]["kind_how"]
    found = [models.Skill("Mystery", 1), _cd(1, False), _cd(1, True)]
    calls, *_ = _run(found, [(1, 1.0, "test")])
    assert calls[0][1]["kind"] == "Spell" and "LOW" in calls[0][1]["kind_how"]


def test_catalysing_kind_never_returns_none_and_the_main_decides_a_mixed_group():
    tornado, cyclone = models.Skill("Tornado", 1, spell=True), models.Skill("Cyclone", 1, attack=True)
    assert models.catalysing_kind([tornado, cyclone], tornado)[0] == "Spell"
    assert models.catalysing_kind([tornado, cyclone], None)[0] == "Spell"  # (the first non-triggered)
    assert models.catalysing_kind([], None)[0] == "Spell"
    mods, notes = models.catalysing_discharge_model(2.0, "test", FIRE, 0.5, None, frozenset(), kind="Attack",
                                                    kind_how="the group supports both")
    assert "the group supports both" in notes[0]["basis"]
