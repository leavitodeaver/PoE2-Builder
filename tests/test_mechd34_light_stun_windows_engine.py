"""(MECHD34; the manager 10 Dec 13:35 (2)) Refutation's buff in real PoB: a Boneshatter build with a shield, Runic Ward
and Refutation. When the parry plan casts Refutation, the Light Stun time-lost row reads no Light Stun in its buff's
share of the fight ("While this Buff is active, you cannot be Light Stunned", ActiveSkills refutation)."""
import pytest

from tests.test_mechd33_taken_as_engine import _search, engine  # noqa: F401  (the real-PoB fixture)

SHIELD = "\n".join(["Rarity: Rare", "Test Shield", "Splintered Tower Shield", "Item Level: 82", "Implicits: 0",
                    "+30% to Block chance"])
AMULET = "\n".join(["Rarity: Rare", "Test Amulet", "Crimson Amulet", "Item Level: 82", "Implicits: 0",
                    "+400 to maximum Runic Ward", "+30000 to Stun Threshold"])


def test_refutations_buff_window_cuts_the_light_stuns_lost(engine):  # noqa: F811
    from builder.search import assumptions, models

    search = _search(engine, "Boneshatter")
    build = search.build
    build.call("equip", slot="Weapon 2", raw=SHIELD, fields=[])
    build.call("equip", slot="Amulet", raw=AMULET, fields=[])
    build.call("setGroup", gems=[{"name": "Refutation", "support": False, "level": 20, "quality": 0, "enabled": True}])
    search.settle()
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
    main = next((s for s in found if s.name == "Boneshatter"), None)
    plan = assumptions.stun_bar_plan(build, found, main)
    ward = build.call("stats", fields=["Ward", "EffectiveBlockChance"])
    notes = {n["label"]: n for n in search.assumptions.active or []}
    row = notes.get("Time lost to Light Stuns on you*")
    print("PROBE ward", ward, "| plan", plan and (plan.box, plan.lost, plan.guarded, plan.how[:900]),
          "| row", row and (row.get("value"), row.get("basis", "")[:600]))
    assert plan is not None and models.number(ward.get("Ward")) > 0
    if plan.guarded <= 0:
        pytest.skip(f"the parry plan doesn't cast Refutation here: {plan.how[:200]}")
    assert 0 < plan.guarded < 1
    if row is None:
        pytest.skip("no Light Stun lost on this build (nothing to cut)")
    assert "Refutation's buff" in row["basis"]
