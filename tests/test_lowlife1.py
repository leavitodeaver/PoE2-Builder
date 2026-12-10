"""LOWLIFE1: the player's Low Life / Low Mana held all fight (builder/search/lowlife.py), pure (no PoB)."""

import pytest

from builder.search import lowlife

COWARD_05 = "You are considered on Low Life while at 75% of maximum Life or below instead"
IDLE_HANDS = "You are considered on Low Mana while at 50% of maximum Mana or below instead"
SERPENT_LIFE = "You count as on Low Life while at 35% of maximum Mana or below"
SERPENT_MANA = "You count as on Low Mana while at 35% of maximum Life or below"
COWARD_10 = "You count as on Low Life"
PAYOFF = "20% increased Cast Speed when on Low Life"
MANA_PAYOFF = "25% more Attack damage while on Low Mana"


def entries(*texts, source="item:Belt"):
    return [{"source": source, "text": t} for t in texts]


def stats(life=1000, free_life=1000, mana=500, free_mana=500):
    return {"Life": life, "LifeUnreserved": free_life, "Mana": mana, "ManaUnreserved": free_mana}


def test_instead_replaces_and_cross_pool_is_no_threshold():
    assert lowlife.thresholds([COWARD_05, SERPENT_LIFE]) == (0.75, 0.35)
    assert lowlife.thresholds([IDLE_HANDS, SERPENT_MANA]) == (0.35, 0.5)


def test_threshold_fix_cancels_pobs_sum():
    # PoB: 0.75 + 0.35 (the Mana-side line read as Life) = 1.10, Low Life at full Life: corrected back to 0.75
    fix = lowlife.threshold_fix([COWARD_05, SERPENT_LIFE, SERPENT_MANA])
    by = {m["name"]: m["value"] for m in fix}
    assert by == {"LowLifePercentage": pytest.approx(-0.35)}  # (Mana: 0.35 alone = PoB's default: right)
    fix = lowlife.threshold_fix([IDLE_HANDS, SERPENT_MANA])
    assert {m["name"]: m["value"] for m in fix} == {"LowManaPercentage": pytest.approx(-0.35)}
    assert lowlife.threshold_fix([COWARD_05]) == []
    assert lowlife.threshold_fix([SERPENT_LIFE]) == []


def test_reserved_life_and_raised_threshold():
    on, how = lowlife.all_fight([PAYOFF], stats(free_life=340))["Life"]
    assert on and "reserved" in how
    assert not lowlife.all_fight([PAYOFF], stats(free_life=500))["Life"][0]
    assert lowlife.all_fight([COWARD_05, PAYOFF], stats(free_life=500))["Life"][0]  # (75%: 50% unreserved is in)


def test_count_as_lines():
    assert lowlife.all_fight([COWARD_10], stats())["Life"][0]
    # the Mana-conditional line is NOT all fight with full Mana (was: any "count as on Low Life" line)
    assert not lowlife.all_fight([SERPENT_LIFE], stats())["Life"][0]
    assert lowlife.all_fight([SERPENT_LIFE], stats(free_mana=100))["Life"][0]
    # Serpent's Lesson on a reserved-Life build: Low Mana too
    assert lowlife.all_fight([SERPENT_MANA], stats(free_life=300))["Mana"][0]
    assert not lowlife.all_fight([SERPENT_MANA], stats(free_life=400))["Mana"][0]


def test_model_flags_only_with_a_reader(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, rows, _ = lowlife.model(entries(COWARD_10), stats())
    assert not any(m["name"] == "Condition:LowLife" for m in mods) and not rows
    mods, rows, state = lowlife.model(entries(COWARD_10, PAYOFF), stats())
    assert any(m["name"] == "Condition:LowLife" and m["type"] == "FLAG" for m in mods)
    assert state["Life"][0] and rows[0]["value"] == "yes"
    mods, rows, _ = lowlife.model(entries(SERPENT_MANA, MANA_PAYOFF), stats(free_life=300))
    assert any(m["name"] == "Condition:LowMana" for m in mods)
    # an enemy-side line is not a reader
    mods, _, _ = lowlife.model(entries(COWARD_10, "30% increased Damage with Hits against Enemies that are on Low Life"),
                               stats())
    assert not any(m["name"] == "Condition:LowLife" for m in mods)


def test_beidat_10(monkeypatch):
    two = [{"source": f"passive:{n}", "text": "Reserves 25% of Life"} for n in ("Beidat's Gaze", "Beidat's Will")]
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, _, state = lowlife.model(two + entries(PAYOFF), stats(free_life=500))
    beidat = [m for m in mods if m["name"] == "ExtraLifeReserved"]
    assert beidat and beidat[0]["value"] == 16  # 2 x (33 - 25)
    assert state["Life"][0]  # 50% - 16% = 34% unreserved: Low Life (1.0) before PoB holds the mod
    _, _, state = lowlife.model(two + entries(PAYOFF), stats(free_life=340), installed_beidat=True)
    assert state["Life"][0]
    # a 33% tree line (1.0 data) or Midnight Bargain's 15% takes nothing
    assert lowlife.beidat_pending([{"source": "passive:Beidat's Hand", "text": "Reserves 33% of Life"},
                                   {"source": "item:Weapon 1", "text": "Reserves 15% of Life"}]) == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert lowlife.beidat_mods(two) == []




def test_guide_trials_only_for_own_readers():
    from builder.search import play_guide

    class Build:
        def __init__(self, *texts):
            self.texts = texts

        def call(self, name, **_):
            return {"lines": [{"source": "item:Belt", "text": t} for t in self.texts]}

    assert play_guide._own_low_readers(Build(PAYOFF)) == {"conditionLowLife"}
    assert play_guide._own_low_readers(Build(MANA_PAYOFF, COWARD_10)) == {"conditionLowMana"}
    assert play_guide._own_low_readers(Build("30% increased Damage with Hits against Enemies that are on Low Life")) == set()


def test_reads_yours_whatever_the_subject():  # (AUDIT69 A67-69)
    assert lowlife.reads(["Minions deal 30% increased Damage while you are on Low Life"], lowlife.OWN_LOW_LIFE)
    assert not lowlife.reads(["Totems Explode for 10% of their Life as Fire Damage when on Low Life"], lowlife.OWN_LOW_LIFE)
    assert not lowlife.reads(["Enemies on Low Life take 5% increased Damage per Frenzy Charge"], lowlife.OWN_LOW_LIFE)
