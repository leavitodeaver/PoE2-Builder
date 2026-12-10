"""(MECHD34; the manager 10 Dec 13:35 (2)) No Light Stun under Refutation's buff ("While this Buff is active, you cannot
be Light Stunned") nor from the hits Runic Reprieve Blocks while channelled ("you cannot be Light Stunned by Hits you
Block"): ActiveSkills refutation / runic_reprieve, game 26650308. An OVERCOUNT of Light Stuns on you before."""
import pytest

from builder.search import models, recovery
from tests.test_mechd33_blocked_light_stun import _stats


def _plain():
    stats = _stats(EffectiveBlockChance=30.0)
    rate, _ = recovery._light_stuns(stats)
    if rate <= 0:
        pytest.skip("the default boss's hits don't Light Stun at this threshold")
    return stats, rate


def test_refutations_buff_share_has_no_light_stun():
    stats, rate = _plain()
    blended, how = recovery._light_stuns_raised({**stats, "_refute_share": 0.25})
    assert blended == pytest.approx(0.75 * rate) and "Refutation's buff" in how
    assert recovery._light_stuns_raised(stats)[0] == pytest.approx(rate)  # (without the window: unchanged)


def test_reprieves_channelled_share_drops_its_blocked_hits_stuns_only():
    stats, rate = _plain()
    bubble, _ = recovery._light_stuns({**stats, "EffectiveBlockChance": 100.0, "_onyou_blocked_stuns": False})
    assert bubble < rate  # (the Blockable hits no longer Stun; the ones it can't Block still do)
    blended, how = recovery._light_stuns_raised({**stats, "_reprieve_share": 0.4})
    assert blended == pytest.approx(0.6 * rate + 0.4 * bubble) and "Runic Reprieve" in how


def test_the_windows_dont_overlap_past_the_whole_fight():
    stats, rate = _plain()
    blended, _ = recovery._light_stuns_raised({**stats, "_refute_share": 0.8, "_raised_share": 0.5,
                                               "_reprieve_share": 0.5})
    raised, _ = recovery._light_stuns({**stats, "StunThreshold": stats["StunThreshold"] * 1.5, "EvadeChance": 0.0,
                                       "EffectiveBlockChance": 100.0, "_onyou_blocked_stuns": False})
    assert blended == pytest.approx(0.2 * raised)  # (Refutation's 0.8 first, Raise Shield the 0.2 left, Reprieve none)


def test_the_parry_plan_gives_refutations_buff_share_only_when_it_casts_it():
    refutation = models.Skill("Refutation", spell=True, cast_time=0.65, cooldown=9.0)
    plan = models.parry_plan([refutation], {"enemySkillTime": 0.7, "Ward": 100}, True)
    assert plan.box > 0 and plan.guarded == pytest.approx(models.REFUTATION_BUFF / (9.0 + models.REFUTATION_BUFF))
    assert models.parry_plan([refutation], {"enemySkillTime": 0.7, "Ward": 0}, True).guarded == 0.0  # (not cast)
    stunned = models.parry_plan([refutation], {"enemySkillTime": 0.7, "Ward": 100}, True, refute=(1.0, "1.0 s in"))
    assert stunned.guarded == 0.0  # (not worth casting: not cast)
