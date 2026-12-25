"""MECHC91: the Rage edge (conditions.RAGE_EDGE's note; MECH133's POE2T10709 on NINJA1 5f4e2f03ca): a Rage reading that
flips across a whole-Rage edge every settle is held at the lower state, so two settles converge; a build that settles
anywhere else is untouched."""
from types import SimpleNamespace

from builder.search import conditions


class _Stub:
    def __init__(self):
        self.active = {}
        self.build = SimpleNamespace(rage_held=None)


def _settle(stub, f, rounds=8):
    """Run `rounds` settles of the Rage reader f(Rage in PoB) through _rage_edge_hold; the values written each round."""
    written = []
    for _ in range(rounds):
        have = (stub.active.get(conditions.RAGE_VAR) or {}).get("value")
        raw = f(have if have is not None else 0.0)
        found = conditions.Conditions._rage_edge_hold(stub, {conditions.RAGE_VAR: (raw, "basis")})
        stub.active[conditions.RAGE_VAR] = {"value": found[conditions.RAGE_VAR][0]}
        written.append(found[conditions.RAGE_VAR][0])
    return written, found


def test_a_flip_across_forty_rage_converges_at_the_lower_state():
    flip = lambda r: 39.96 if r >= 40 else 40.01  # (5f4e2f03ca: 40.01 <-> 39.96, every settle)
    written, found = _settle(_Stub(), flip)
    # two settles see the flip, the third tries the point between, the fourth holds the lower (SEARCHB51: RAGE_SWING's note)
    assert written[3:] == [39.96] * (len(written) - 3)
    assert written[-1] == written[-2]  # two settles in a row agree: settled
    assert "HELD at 39.96" in found[conditions.RAGE_VAR][1] and "40.01" in found[conditions.RAGE_VAR][1]


def test_a_reading_that_settles_or_leaves_the_band_is_untouched():
    written, found = _settle(_Stub(), lambda r: 37.5)
    assert written == [37.5] * len(written) and "HELD" not in found[conditions.RAGE_VAR][1]
    converge = lambda r: 30 + 0.5 * (r - 30) if r else 45.0  # a smooth reader: no edge hold
    written, _ = _settle(_Stub(), converge, rounds=6)
    assert written == sorted(written, reverse=True)
    stub = _Stub()
    _settle(stub, lambda r: 39.96 if r >= 40 else 40.01)
    assert stub.rage_edge == (39.96, 40.01)
    written, found = _settle(stub, lambda r: 25.0, rounds=2)  # the build changed: read afresh
    assert written == [25.0, 25.0] and not hasattr(stub, "rage_edge")


def test_the_switch_off_reads_as_before(monkeypatch):
    monkeypatch.setattr(conditions, "RAGE_EDGE", False)
    written, _ = _settle(_Stub(), lambda r: 39.96 if r >= 40 else 40.01, rounds=4)
    assert written == [40.01, 39.96, 40.01, 39.96]
