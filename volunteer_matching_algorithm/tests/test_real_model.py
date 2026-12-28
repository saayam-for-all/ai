import importlib.util
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.slow
@pytest.mark.skipif(
    importlib.util.find_spec("sentence_transformers") is None,
    reason="sentence-transformers is not installed",
)
def test_real_model_matches_danny_for_req4(monkeypatch):
    # data_loader uses paths relative to volunteer_matching_algorithm/.
    monkeypatch.chdir(PROJECT_DIR)

    # Import here to load the actual embeddings model.
    from app.matcher import match_volunteers

    results = match_volunteers("REQ_4", top_k=3)

    assert list(results["VolunteerName"]) == [
        "Danny",
        "Lara",
        "Deborah Barker",
    ]

    assert results.iloc[0]["VolunteerId"] == "VOL_6"
    assert results.iloc[0]["FinalScore"] == pytest.approx(0.76, abs=0.02)