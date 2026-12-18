import importlib
import json

import pytest

from golf_analyzer.checks import DEFAULT_GUIDES
from golf_analyzer.tour import SOURCES, TOUR, compare

GUIDES = {g.key: g for g in DEFAULT_GUIDES}


def test_every_tour_number_belongs_to_a_check_and_names_its_sources():
    for key, ref in TOUR.items():
        assert key in GUIDES, key
        assert ref.sources and all(s in SOURCES for s in ref.sources), key
        assert ref.note
        if ref.low is not None and ref.high is not None:
            assert ref.low < ref.high, key
        if ref.typical is not None and ref.low is not None and ref.high is not None:
            assert ref.low <= ref.typical <= ref.high, key
    assert all(s.url.startswith("https://") for s in SOURCES.values())


def test_compare_inside_and_outside():
    c = compare("top_hip_turn", 33.0)
    assert c["difference"] == -7.0 and c["within"] is False
    c = compare("top_hip_turn", 45.0)
    assert c["difference"] == 5.0 and c["within"] is True
    assert c["sources"][0]["url"].startswith("https://")


def test_compare_range_only_and_not_like_for_like():
    c = compare("top_hip_sway", -1.0)
    assert c["difference"] is None and c["within"] is True
    c = compare("tempo_ratio", 2.4)
    assert c["comparable"] is False and c["difference"] is None and c["within"] is None


def test_compare_without_a_value_or_a_tour_number():
    assert compare("top_hip_turn", None)["difference"] is None
    assert compare("addr_knee_flex", 25.0) is None


def test_older_saved_analyses_get_tour_numbers(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    monkeypatch.setenv("GOLF_ANALYZER_DATA", str(tmp_path))
    import golf_analyzer.server as server
    importlib.reload(server)
    d = tmp_path / "analyses" / "0123456789ab"
    d.mkdir(parents=True)
    checks = [{"key": "top_hip_turn", "value": 33.0}, {"key": "addr_knee_flex", "value": 25.0}]
    (d / "meta.json").write_text(json.dumps({"id": "0123456789ab", "status": "done",
                                             "summary": {"checks": checks}}))
    with TestClient(server.app) as client:
        got = client.get("/api/analyses/0123456789ab").json()["summary"]["checks"]
    assert got[0]["tour"]["difference"] == -7.0
    assert got[1]["tour"] is None
