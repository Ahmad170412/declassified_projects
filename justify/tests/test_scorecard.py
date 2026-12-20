"""Guard the one-result-set rule: the docs must quote the committed scorecard."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmark" / "scorecard_results.json"
RESULTS_PAGE = ROOT / "docs" / "results.md"


def _results() -> dict:
    return json.loads(RESULTS.read_text(encoding="utf-8"))


def test_scorecard_is_committed():
    assert RESULTS.is_file()
    assert _results()["generated_by"] == "python benchmark/scorecard.py"


def test_stable_numbers_match_the_results_page():
    r = _results()
    text = RESULTS_PAGE.read_text(encoding="utf-8")
    assert f"{r['replay']['packets_processed']}/{r['replay']['packets_in_fixture']}" in text
    assert f"{r['never_raises']['exceptions']} / {r['never_raises']['random_frames']}" in text
    assert str(r["never_raises"]["flagged_malformed"]) in text
    assert r["determinism"]["byte_identical"] is True
    assert r["original_goal"]["detection_or_attribution_implemented"] is False


def test_held_out_set_is_all_negative():
    cases = json.loads((ROOT / "benchmark" / "held_out.json").read_text(encoding="utf-8"))
    assert len(cases) == 6
    assert all(case["expected"] == "no signal" for case in cases)
    assert all(case["reason"].strip() for case in cases)


def test_sample_pcap_is_committed():
    sample = ROOT / "data" / "sample.pcap"
    assert sample.is_file()
    assert sample.read_bytes()[:4] in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4")
