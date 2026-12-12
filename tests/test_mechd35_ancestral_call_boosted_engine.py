"""(MECHD35; AUDIT78 A67-140) real PoB: Boneshatter supported by Ancestral Call I has a Boosted share equal to PoB's
AncestralCallUptimeRatio (before: 0, so "Boosted Skills ... Intimidate on hit" gave nothing on it)."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import conditions
from tests.test_gem69_engine import engine  # noqa: F401


def test_an_ancestral_call_strike_has_a_boosted_share(engine):  # noqa: F811
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    fields = list(conditions.BOOSTED_FIELDS) + ["Speed"]
    plain = build.call("setGroup", gems=[{"name": "Boneshatter"}], main=True, fullDPS=True, fields=fields)
    index = plain["group"]["index"]
    without = conditions.boosted_share(plain["stats"], None, "Boneshatter")
    stats = build.call("setGroup", index=index, gems=[{"name": "Boneshatter"}, {"name": "Ancestral Call I"}],
                       fields=fields)["stats"]
    share = conditions.boosted_share(stats, None, "Boneshatter")
    print("PROBE", conditions.__file__, "| without", plain["stats"], without, "| with", stats, share)
    assert without[0] == 0.0
    ratio = stats["AncestralCallUptimeRatio"]
    assert 0 < ratio < 100 and stats["BoostedAttackUptimeRatio"] == pytest.approx(ratio)
    assert share[0] == pytest.approx(ratio / 100)
