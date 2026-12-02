"""Deterministic tests for #260 weekly availability counting (no AWS access)."""

from datetime import date
import json

import pytest

from scripts.endpoint_availability import (
    ENDPOINTS,
    ObservationError,
    main,
    parse_observation,
    render_markdown,
    summarize,
)

WEEK = date(2026, 11, 23)


def event(id, endpoint="generate_answer", status=200, **extras):
    return {
        "api_id": "api-a",
        "request_id": id,
        "stage": "test",
        "endpoint": endpoint,
        "timestamp": "2026-11-24T12:00:00Z",
        "status": status,
        **extras,
    }


def parse(v, line=1):
    return parse_observation(v, line)


def report(*raw):
    return summarize([parse(r, i + 1) for i, r in enumerate(raw)], stage="test", week_start=WEEK)


def test_success_5xx_excluded_4xx_and_denominator():
    c = report(event("1", status=201), event("2", status=502), event("3", status=400), event("4", status=404))["generate_answer"]
    assert (c.observed, c.successes, c.server_failures, c.caller_4xx, c.eligible) == (4, 1, 1, 2, 2)
    assert c.availability_percent == 50.0


def test_429_needs_explicit_origin():
    with pytest.raises(ObservationError, match="HTTP 429 needs reviewed origin"):
        parse(event("r", status=429))


def test_server_and_caller_429_are_not_conflated():
    c = report(event("s", status=429, origin_429="server"), event("c", status=429, origin_429="caller"), event("x"))["generate_answer"]
    assert (c.successes, c.server_failures, c.caller_4xx) == (1, 1, 1)
    assert c.availability_percent == 50.0


def test_200_degraded_is_not_a_success():
    c = report(event("r", status=200, degraded=True))["generate_answer"]
    assert c.successes == 0
    assert c.server_failures == 1
    assert c.degraded_success_responses == 1
    assert c.availability_percent == 0.0


def test_no_eligible_traffic_is_not_100_percent():
    counts = report(event("client", status=400))
    assert counts["generate_answer"].availability_percent is None
    assert counts["search_orgs"].availability_percent is None
    text = render_markdown(counts, stage="test", week_start=WEEK)
    assert "N/A" in text
    assert "100.00%" not in text
    assert all(endpoint in text for endpoint in ENDPOINTS)


def test_identical_duplicate_same_request_id_is_counted_once():
    o = event("r")
    assert report(o, o)["generate_answer"].observed == 1


def test_conflicting_duplicate_request_id_is_rejected():
    with pytest.raises(ObservationError, match="conflicting observations"):
        report(event("r", status=200), event("r", status=500))


def test_same_request_id_different_apis_and_endpoints_counts_separately():
    counts = report(event("r"), event("r", api_id="api-b", endpoint="search_orgs"))
    assert counts["generate_answer"].observed == 1
    assert counts["search_orgs"].observed == 1


def test_other_weeks_are_excluded_boundary_is_end_exclusive():
    c = report(event("in"), event("out", timestamp="2026-11-30T00:00:00Z"))["generate_answer"]
    assert c.observed == 1


def test_mixed_stages_fail_instead_of_silent_merging():
    with pytest.raises(ObservationError, match="mixed stages"):
        report(event("r", stage="prod"))


@pytest.mark.parametrize("bad", [
    {"status": True}, {"status": "200"}, {"status": 999},
    {"timestamp": "2026-11-24T12:00:00"},
    {"endpoint": "unknown_api"}, {"request_id": ""},
    {"degraded": "false"}, {"extra_private_field": "PII"},
    {"status": 301}, {"status": 100},
    {"status": 201, "degraded": True, "origin_429": "caller"},
    {"status": 429, "origin_429": "unknown"},
])
def test_invalid_inputs_fail_closed(bad):
    with pytest.raises(ObservationError):
        parse(event("r", **bad))


def test_monday_is_required():
    with pytest.raises(ObservationError, match="Monday"):
        summarize([], stage="test", week_start=date(2026, 11, 24))


def test_jsonl_cli_success(tmp_path, capsys):
    log = tmp_path / "requests.jsonl"
    log.write_text("\n".join([json.dumps(event("1")), json.dumps(event("2", status=502))]) + "\n", encoding="utf-8")
    assert main(["--input", str(log), "--stage", "test", "--week-start", "2026-11-23"]) == 0
    output = capsys.readouterr().out
    assert "50.00%" in output
    assert "Not a verified production availability figure" in output


def test_jsonl_cli_rejects_malformed_file(tmp_path):
    log = tmp_path / "bad.jsonl"
    log.write_text('{"request_id":', encoding="utf-8")
    with pytest.raises(SystemExit) as ex:
        main(["--input", str(log), "--stage", "test", "--week-start", "2026-11-23"])
    assert ex.value.code == 2


def test_timezone_offset_normalizes_to_utc():
    parsed = parse(event("r", timestamp="2026-11-24T04:00:00-08:00"))
    assert parsed.timestamp.isoformat() == "2026-11-24T12:00:00+00:00"


def test_request_id_is_scoped_by_api_not_only_logical_endpoint():
    counts = report(event("r"), event("r", api_id="api-b"))
    assert counts["generate_answer"].observed == 2


def test_same_api_request_assigned_to_two_endpoints_is_a_conflict():
    with pytest.raises(ObservationError, match="conflicting observations"):
        report(event("r"), event("r", endpoint="search_orgs"))


def test_normalized_record_requires_api_id():
    row = event("r")
    del row["api_id"]
    with pytest.raises(ObservationError, match="api_id"):
        parse(row)


@pytest.mark.parametrize("field", ["api_id", "request_id", "stage"])
@pytest.mark.parametrize("invalid", [None, "", "  ", "-", " - ", 123, False])
def test_identity_fields_reject_missing_or_placeholder_values(field, invalid):
    with pytest.raises(ObservationError, match=field):
        parse(event("r", **{field: invalid}))


@pytest.mark.parametrize("alias", ["same", "symlink", "hardlink"])
def test_report_does_not_overwrite_input_through_alias(tmp_path, alias):
    source = tmp_path / "requests.jsonl"
    source.write_text(json.dumps(event("r")) + "\n", encoding="utf-8")
    before = source.read_bytes()
    destination = source if alias == "same" else tmp_path / "alias.jsonl"
    if alias == "symlink":
        destination.symlink_to(source)
    elif alias == "hardlink":
        destination.hardlink_to(source)
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(source), "--output", str(destination),
              "--stage", "test", "--week-start", "2026-11-23"])
    assert exc.value.code == 2
    assert source.read_bytes() == before


def test_report_writes_separate_output_and_preserves_input(tmp_path):
    source = tmp_path / "requests.jsonl"
    source.write_text(json.dumps(event("r")) + "\n", encoding="utf-8")
    before = source.read_bytes()
    output = tmp_path / "report.md"
    assert main(["--input", str(source), "--output", str(output),
                 "--stage", "test", "--week-start", "2026-11-23"]) == 0
    assert "100.00%" in output.read_text(encoding="utf-8")
    assert source.read_bytes() == before
