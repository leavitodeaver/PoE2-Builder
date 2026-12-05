"""COVU4 (the affix / unique coverage lane after COVU3, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
from builder.ledger import entries
from builder.search import models

SINE_AEQUO = ["30% Surpassing chance per enemy Power to gain", "Mountain's Teachings on Immobilising an enemy if",
              "you have the [AscendancyMonk1Notable6|Way of the Mountain] Ascendancy Passive Skill"]
JOINED = ("30% Surpassing chance per enemy Power to gain Mountain's Teachings on Immobilising an enemy if you have the Way "
          "of the Mountain Ascendancy Passive Skill")


def test_sine_aequo_fragments_joined():
    texts = ["+10 to Strength", *SINE_AEQUO, "Lose a Mountain's Teaching when you are Hit"]
    out = models.join_split_lines(texts)
    assert out[:len(texts)] == texts and out[len(texts):] == [JOINED]  # fragments kept, the joined line added
    plain = [s.replace("[AscendancyMonk1Notable6|Way of the Mountain]", "Way of the Mountain") for s in SINE_AEQUO]
    assert models.join_split_lines(plain)[-1] == JOINED
    # out of order or apart: not joined
    assert models.join_split_lines([SINE_AEQUO[1], SINE_AEQUO[0], SINE_AEQUO[2]]) == [SINE_AEQUO[1], SINE_AEQUO[0], SINE_AEQUO[2]]
    assert models.join_split_lines([SINE_AEQUO[0], "x", *SINE_AEQUO[1:]])[-1] == "you have the [AscendancyMonk1Notable6|Way of the Mountain] Ascendancy Passive Skill"
    assert models.join_split_lines([]) == []
    if hasattr(models, "MOUNTAIN_GAIN"):  # (TRAIN 168's reader) the joined line is the one it reads
        assert models.MOUNTAIN_GAIN.match(JOINED)


def test_sine_aequo_entry_waits_its_hook():
    import re
    from pathlib import Path

    import yaml
    assert all(e.id != "model-covu4-sine-aequo-split-mountain-line" for e in entries())  # (pending_hook: not ACTIVE)
    raw = yaml.safe_load(Path(__file__).parents[1].joinpath("ledger/entries/items-covu4.yaml").read_text(encoding="utf-8"))
    entry = {e["id"]: e for e in raw}["model-covu4-sine-aequo-split-mountain-line"]
    assert entry["status"] == "pending_hook"
    pat = re.compile(entry["match"], re.I)
    assert pat.match("(25-35)% Surpassing chance per enemy Power to gain") and pat.match(SINE_AEQUO[0])
    assert pat.match(SINE_AEQUO[1]) and not pat.match(JOINED)
