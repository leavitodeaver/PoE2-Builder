"""(MECHD34; TESTFIX1's lead (a)) a Mana-short bare Spark with Frost Bomb: the Cold Infusions are spread over the casts
the Mana pays for (PoB's Speed x build.mana_cap_scale), not PoB's uncut casts."""
from tests.test_engine_items import context, engine  # noqa: F401
from builder.search.context import make_payload


def test_the_infused_share_reads_the_paid_casts(engine):  # noqa: F811
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = context(main_skill="Spark")
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0].as_dict()
    search = Search(engine, None, make_payload(ctx.request), skeleton, 0)
    search.setup(quests=False)
    build, assumptions = search.build, search.assumptions
    build.set_group(gems=[{"name": "Frost Bomb", "level": 20, "quality": 0}])
    search.gems.choose_active_skill()
    search.settle()
    speed = build.call("stats", fields=["Speed"])["Speed"]
    paid = build.mana_cap_scale
    share, basis = assumptions.infusion_share("Cold", set())
    print("PROBE speed", speed, "paid", paid, "share", share, "|", basis[:300], "| infused", assumptions.infused and
          {k: assumptions.infused.get(k) for k in ("share", "factor")})
    assert paid < 1.0  # (the bare Spark is Mana-short: TESTFIX1's POE2T19510)
    assert "the Mana pays for" in basis
    # (TRAIN176G, the manager 06:58) MODEL18 a956d957c: infusion_share reads the cost cut PoB holds
    # (build.main_cost_cut, models.main_paid_cut) once a pass has published it, mana_cap_scale only before: the
    # uncut reading lifts both, so the test drives the cut the code reads.
    held = getattr(build, "main_cost_cut", None)
    build.mana_cap_scale = 1.0
    if held is not None:
        build.main_cost_cut = 1.0
    uncut, _ = assumptions.infusion_share("Cold", set())
    build.mana_cap_scale = paid
    if held is not None:
        build.main_cost_cut = held
    print("PROBE uncut share", uncut)
    assert share > uncut
