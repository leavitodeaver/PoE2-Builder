"""MECHC95: coverage templates closed by MECH-C models (pure: no PoB engine)."""
from builder.search import flasks

ZERPHI = "38% increased Corrupted Charms effect duration"


def test_corrupted_charm_duration_reads_the_line():
    assert flasks.corrupted_charm_duration([ZERPHI, "10% reduced Corrupted Charms effect duration"]) == 28
    assert flasks.corrupted_charm_duration(["38% increased Charm Effect Duration"]) == 0
    assert flasks.corrupted_charm_duration(None) == 0


def test_corrupted_charm_duration_only_lengthens_corrupted_charms():
    gain = flasks.Charges(charm_duration_inc=20, corrupted_charm_duration_inc=38)
    charm = {"kind": "Charm", "duration": 4.0}
    assert flasks.duration(charm, gain) == 4.0 * 1.2
    assert abs(flasks.duration({**charm, "corrupted": True}, gain) - 4.0 * 1.58) < 1e-9
    # a corrupted FLASK isn't a charm: the line doesn't touch it
    assert flasks.duration({"kind": "Flask", "duration": 4.0, "corrupted": True}, gain) == 4.0


def test_charm_slow_potency_scales_by_the_recent_share():
    from builder.search import recovery

    share, row = recovery.charm_recent_share(0.25)
    assert abs(share - (1 - 2.718281828459045 ** -1)) < 1e-9 and row == 1.0
    assert recovery.charm_recent_share(0.0) == (0.0, 0.0)
    line = "20% reduced Slowing Potency of Debuffs on You if you've used a Charm Recently"
    out = recovery.charm_slow_potency([line, "other"], 0.5)
    assert out == ["10% reduced Slowing Potency of Debuffs on You", "other"]
    assert recovery.SLOW_POTENCY.match(out[0])
    assert recovery.charm_slow_potency([line], 0.0) == []


class _SanguineBuild:
    def __init__(self, kills):
        self.kills = kills

    def call(self, name, **kwargs):
        assert name == "activeSkills"
        return {"skills": [{"name": "Sanguine Revelry", "levelStats": {
            "sanguine_revelry_%_change_to_create_remnant_on_killing_bleeding_enemy": 100}}]}


def test_sanguine_kill_remnants_from_bleeding_adds():
    from builder.search import assumptions

    rate, how = assumptions.sanguine_kill_remnants(0.2, "hits", _SanguineBuild((0.5, 0.5, "adds")),
                                                   {"BleedChancePerHit": 40})
    assert abs(rate - (0.2 + 1.0 * 0.5 * 0.4)) < 1e-9 and "kill-made" in how
    rate, how = assumptions.sanguine_kill_remnants(0.2, "hits", _SanguineBuild((0.0, 0.0, "")), {"BleedChancePerHit": 40})
    assert rate == 0.2 and "no enemy dies" in how


def test_charged_shots_refund_every_third_shot():
    from builder.search import recovery

    rows = recovery.charged_shots_refund([("Lightning Arrow", 30.0, 2.4, "main"), ("Free", 0.0, 1.0, "")])
    assert len(rows) == 1 and rows[0].pool == "Mana"
    assert abs(rows[0].per_second - 30.0 * 2.4 / 3) < 1e-9
    assert recovery.charged_shots_refund([("x", 30.0, 2.4, "")], every=0) == []


def test_barkskin_armour_from_es_lost_capped_by_item_armour(monkeypatch):
    from builder.search import recovery

    monkeypatch.setattr(recovery, "es_hit_loss", lambda stats: 200.0)
    mods, notes = recovery.barkskin_armour(50, 6.0, {"ArmourOnAllArmourItems": 10000})
    assert mods[0]["name"] == "Armour" and abs(mods[0]["value"] - 600.0) < 1e-9
    mods, notes = recovery.barkskin_armour(50, 6.0, {"ArmourOnAllArmourItems": 400})
    assert abs(mods[0]["value"] - 400.0) < 1e-9 and "capped" in notes[0]["basis"]
    assert recovery.barkskin_armour(50, 6.0, {"ArmourOnAllArmourItems": 0})[0] == []
    monkeypatch.setattr(recovery, "es_hit_loss", lambda stats: 0.0)
    assert recovery.barkskin_armour(50, 6.0, {"ArmourOnAllArmourItems": 1000})[0] == []


def test_mist_raven_culls_read_the_kills_and_the_quality_extra():
    from builder.search import conditions

    line = "The raven grants you a Frenzy Charge for each enemy it Culls"
    assert conditions.KILL_LINE.search(line)  # (the gate that reads the build's kills)
    base = conditions._charge_rate_uncapped(line, "Frenzy", {"_kills": (0.5, 0.5, "adds")})[0]
    more = conditions._charge_rate_uncapped(line, "Frenzy", {"_kills": (0.5, 0.5, "adds"), "_raven_extra": 20})[0]
    assert abs(base - 0.5) < 1e-9 and abs(more - 0.6) < 1e-9
