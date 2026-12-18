"""(MECHR31, AUDIT104 A67-426) Blood-Soaked uses of Blade Plunge / Worldcutter feed parse-3's Blood Stance ground."""
from builder.search import assumptions, mechr1


def test_chosen_payoff_takes_coats_on_its_uses_outside_the_entries():
    stance = {"Blade Plunge (from Blood Stance)": (0.2, "entries", 4.0, 2.5)}
    grounds = {"Blade Plunge": (1.0, 4.0, 2.5)}
    out = mechr1.soaked_stance_ground(stance, grounds, {"Blade Plunge": (0.5, "Blood Harvest 50% of the fight")})
    rate, how, secs, rad = out["Blade Plunge (from Blood Stance)"]
    assert abs(rate - (0.2 + 0.8 * 0.5)) < 1e-9 and (secs, rad) == (4.0, 2.5)
    assert "Blood Harvest" in how and "upper reading" in how


def test_always_soaked_makes_every_use_count_and_no_entries_needed():
    grounds = {"Blade Plunge": (1.0, 4.0, 2.5), "Worldcutter": (0.5, 8.0, 3.0)}
    out = mechr1.soaked_stance_ground({}, grounds, {n: (1.0, "You are Blood-Soaked: every use") for n in grounds})
    assert out["Blade Plunge (Blood-Soaked)"][0] == 1.0 and out["Worldcutter (Blood-Soaked)"][2:] == (8.0, 3.0)
    assert all(len(v) == 4 for v in out.values())
    assert "upper reading" not in out["Worldcutter (Blood-Soaked)"][1]


def test_no_coat_leaves_parse3s_output_as_it_was():
    stance = {"Worldcutter (from Blood Stance)": (0.1, "entries", 8.0, 3.0)}
    assert mechr1.soaked_stance_ground(stance, {"Worldcutter": (0.5, 8.0, 3.0)}, {}) == stance
    assert mechr1.soaked_stance_ground(stance, {"Worldcutter": (0.5, 8.0, 3.0)},
                                       {"Worldcutter": (0.0, "")}) == stance


def test_soaked_blood_chances_reads_the_coat_model(monkeypatch):
    from builder import rules10
    from builder.preview import buried

    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name: (
        (0.8, "its rate", {}) if name in ("Blade Plunge", "Sword Slash") else (0.0, "", {})))
    monkeypatch.setattr(assumptions, "coat_kills", lambda *a: (0.0, 0.0, ()))

    class B:
        blood_harvest = 0.0

    got = assumptions.soaked_blood_chances(B(), None, {}, [], ["You are Blood-Soaked"],
                                           ["Blade Plunge", "Worldcutter", "Not A Consumer"])
    assert got == {"Blade Plunge": (1.0, "You are Blood-Soaked: every use")}
    assert assumptions.soaked_blood_chances(B(), None, {}, [], [], ["Blade Plunge"]) == {}
