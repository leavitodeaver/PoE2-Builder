"""FIX186B (TRAIN186A's FIX REQUEST 18 Dec 22:40): a raise judged worse against the score from BEFORE its trial is put
back and the old level resolved the same way; if the old level scores no better (within RELEVEL_TOLERANCE) the drop was
the build still settling and the raise is kept (gems.RELEVEL_SAME_SETTLE). The real case: parse-3's bare Furious Slam
build, whose Rage -> Bear Endurance -> Ferocious Roar bypass loop takes ~4 resolves to settle, scores -96.598052 at roar
level 1 and 3 at rest (probe POE2T33984), and the relevel kept level 1 against an unsettled -96.5776. Pure: a stand-in
build whose every resolve walks the settle down, whatever the gem level."""
from types import SimpleNamespace

from builder.search import gems, state

SETTLE = [-96.577567, -96.593614, -96.598231, -96.599239, -96.598052]  # (POE2T33984's resolve rounds)


class Drifting:
    """A build whose score follows the settle rounds above at any roar level (the level moves nothing)."""

    def __init__(self):
        self.round, self.score = 0, SETTLE[0]
        self.level = 1
        self.phase, self.reverts, self.stats = "relevel", {}, {}

    def judging_keeps(self):
        return False

    worse = state.Build.worse

    def groups(self):
        return [{"index": 2, "label": gems.ROAR_LABEL, "fromItem": False, "main": False,
                 "gems": [{"name": "Ferocious Roar", "level": self.level, "quality": 0, "enabled": True,
                           "support": False}]}]

    def set_group(self, index, gems):
        self.level = gems[0]["level"]

    def resolve(self):
        self.round = min(self.round + 1, len(SETTLE) - 1)
        self.score = SETTLE[self.round]
        return True


def relevel(monkeypatch, same_settle: bool):
    monkeypatch.setattr(gems, "RELEVEL_SAME_SETTLE", same_settle)
    monkeypatch.setattr(gems, "RELEVEL_ALL", False)
    build = Drifting()
    owner = SimpleNamespace(build=build, resolve=build.resolve, usable_level=lambda name: 3,
                            ctx=SimpleNamespace(gems={"Ferocious Roar": {}},
                                                request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=0))))
    owner._drift_not_level = lambda trial: gems.Gems._drift_not_level(owner, trial)
    gems.Gems.relevel_added(owner)
    return build.level


def test_a_raise_the_settle_alone_pulls_down_is_kept(monkeypatch):
    assert relevel(monkeypatch, True) == 3


def test_the_old_rule_kept_the_lower_level(monkeypatch):
    assert relevel(monkeypatch, False) == 1  # (what the test on parse-3 failed on: 1 == 3)


def test_a_real_loss_is_still_refused(monkeypatch):
    monkeypatch.setattr(gems, "RELEVEL_SAME_SETTLE", True)
    build = Drifting()
    build.resolve = lambda: True  # (no settle drift: the old level stays where it was)
    owner = SimpleNamespace(build=build, resolve=build.resolve)
    build.score = -96.60  # (the old level, put back)
    assert not gems.Gems._drift_not_level(owner, -96.65)  # (the raise lost 5%: a loss, not the settle)
    assert gems.Gems._drift_not_level(owner, -96.6005)  # (within the settle's noise)
