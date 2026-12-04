import pytest

from assessments.instruments import INSTRUMENTS, band_for, score_answers

PHQ_CUTS = [(0, "minimal"), (4, "minimal"), (5, "mild"), (9, "mild"), (10, "moderate"),
            (14, "moderate"), (15, "moderately severe"), (19, "moderately severe"),
            (20, "severe"), (27, "severe")]
GAD_CUTS = [(0, "minimal"), (4, "minimal"), (5, "mild"), (9, "mild"), (10, "moderate"),
            (14, "moderate"), (15, "severe"), (21, "severe")]


@pytest.mark.parametrize("total,band", PHQ_CUTS)
def test_phq9_bands(total, band):
    assert band_for("PHQ9", total) == band


@pytest.mark.parametrize("total,band", GAD_CUTS)
def test_gad7_bands(total, band):
    assert band_for("GAD7", total) == band


def test_item_counts():
    assert len(INSTRUMENTS["PHQ9"].items) == 9 and len(INSTRUMENTS["GAD7"].items) == 7


def test_scoring_totals_and_item9():
    r = score_answers("PHQ9", [3] * 9)
    assert (r.total, r.band, r.item9) == (27, "severe", 3)
    r = score_answers("GAD7", [3] * 7)
    assert (r.total, r.band, r.item9) == (21, "severe", None)
    assert score_answers("PHQ9", [0] * 9).item9 == 0


@pytest.mark.parametrize("bad", [[], [1] * 8, [1] * 10, [1] * 8 + [4], [1] * 8 + [-1], [1] * 8 + ["1"], None])
def test_incomplete_or_invalid_rejected(bad):
    with pytest.raises(ValueError):
        score_answers("PHQ9", bad)
