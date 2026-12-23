"""Hermetic REST/HTTP API Gateway access-log adapter tests for #260."""

import json
from datetime import date

import pytest

from scripts.endpoint_availability import ObservationError, read_jsonl, summarize
from scripts.normalize_apigateway_access_logs import (
    load_routes,
    main,
    normalize_jsonl,
    normalize_record,
)

ROUTES = {
    "api-rest|POST /predict-category": "predict_category",
    "api-http|POST /generate-answer": "generate_answer",
}


def raw(**changes):
    return {
        "apiId": "api-rest", "stage": "test", "requestId": "r1",
        "extendedRequestId": "e1", "httpMethod": "POST",
        "resourcePath": "/predict-category", "requestTimeEpoch": "1795524000000",
        "status": "200", "ip": "203.0.113.14", **changes,
    }


def test_rest_access_log_has_only_whitelisted_output():
    normalized = normalize_record(raw(), ROUTES, 1)
    assert normalized["api_id"] == "api-rest"
    assert normalized["request_id"] == "e1"  # REST extended ID is not caller-overridable
    assert normalized["endpoint"] == "predict_category"
    assert normalized["stage"] == "test"
    assert normalized["status"] == 200
    assert "ip" not in normalized
    assert "requestTimeEpoch" not in normalized


def test_http_api_route_key_used():
    normalized = normalize_record(raw(apiId="api-http", routeKey="POST /generate-answer"), ROUTES, 1)
    assert normalized["endpoint"] == "generate_answer"


def test_unknown_route_rejected_instead_of_dropping_request():
    with pytest.raises(ObservationError, match="unmapped deployed route"):
        normalize_record(raw(resourcePath="/missing"), ROUTES, 1)


def test_default_route_rejected_when_service_cannot_be_identified():
    with pytest.raises(ObservationError, match="cannot distinguish"):
        normalize_record(raw(routeKey="$default"), ROUTES, 1)


def test_malformed_epoch_rejected():
    with pytest.raises(ObservationError, match="invalid requestTimeEpoch"):
        normalize_record(raw(requestTimeEpoch="NaN"), ROUTES, 1)


def test_http_429_requires_reviewed_origin():
    with pytest.raises(ObservationError, match="429"):
        normalize_record(raw(status="429"), ROUTES, 1)


def test_route_map_rejects_default_endpoint(tmp_path):
    f = tmp_path / "routes.json"
    f.write_text('{"a|$default":"generate_answer"}')
    with pytest.raises(ObservationError, match="\\$default"):
        load_routes(f)


def test_normalizer_and_weekly_report_end_to_end(tmp_path, capsys):
    source = tmp_path / "raw.jsonl"
    output = tmp_path / "clean.jsonl"
    routes_path = tmp_path / "routes.json"
    source.write_text("\n".join([
        json.dumps(raw(requestId="x", extendedRequestId="ex")),
        json.dumps(raw(requestId="y", extendedRequestId="ey", status="502")),
    ]) + "\n")
    routes_path.write_text(json.dumps(ROUTES))
    assert main(["--input", str(source), "--routes", str(routes_path), "--output", str(output)]) == 0
    assert "Normalized 2" in capsys.readouterr().out
    clean = output.read_text()
    assert "203.0.113" not in clean
    counts = summarize(read_jsonl(output), stage="test", week_start=date(2026, 11, 23))
    c = counts["predict_category"]
    assert (c.observed, c.successes, c.server_failures, c.availability_percent) == (2, 1, 1, 50.0)


def test_fail_does_not_write_partial_output(tmp_path):
    source = tmp_path / "raw.jsonl"
    output = tmp_path / "clean.jsonl"
    source.write_text(json.dumps(raw()) + "\n" + json.dumps(raw(status="429")) + "\n")
    with pytest.raises(ObservationError):
        normalize_jsonl(source, output, ROUTES)
    assert not output.exists()


@pytest.mark.parametrize("placeholder", [None, "", "   ", "-", " - "])
def test_placeholder_extended_id_falls_back_to_request_id(placeholder):
    row = normalize_record(raw(extendedRequestId=placeholder, requestId="actual-id"), ROUTES, 1)
    assert row["request_id"] == "actual-id"


@pytest.mark.parametrize("fallback", [None, "", "   ", "-", " - "])
def test_missing_usable_request_id_fails_closed(fallback):
    with pytest.raises(ObservationError, match="API request ID is required"):
        normalize_record(raw(extendedRequestId="-", requestId=fallback), ROUTES, 1)


@pytest.mark.parametrize("invalid", [True, 123, [], {}])
def test_non_string_extended_id_is_a_validation_error(invalid):
    with pytest.raises(ObservationError, match="extendedRequestId must be a string"):
        normalize_record(raw(extendedRequestId=invalid), ROUTES, 1)


def test_two_apis_do_not_collapse_into_one_request(tmp_path):
    routes = {**ROUTES, "api-other|POST /predict-category": "predict_category"}
    source = tmp_path / "raw.jsonl"
    output = tmp_path / "clean.jsonl"
    source.write_text("\n".join(json.dumps(row) for row in [
        raw(), raw(apiId="api-other"),
    ]) + "\n", encoding="utf-8")
    assert normalize_jsonl(source, output, routes) == 2
    counts = summarize(read_jsonl(output), stage="test", week_start=date(2026, 11, 23))
    assert counts["predict_category"].observed == 2


def test_placeholder_ids_do_not_collapse_distinct_requests(tmp_path):
    source = tmp_path / "raw.jsonl"
    output = tmp_path / "clean.jsonl"
    source.write_text("\n".join(json.dumps(row) for row in [
        raw(extendedRequestId="-", requestId="first"),
        raw(extendedRequestId="-", requestId="second"),
    ]) + "\n", encoding="utf-8")
    assert normalize_jsonl(source, output, ROUTES) == 2
    counts = summarize(read_jsonl(output), stage="test", week_start=date(2026, 11, 23))
    assert counts["predict_category"].observed == 2


@pytest.mark.parametrize("protected", ["input", "routes"])
@pytest.mark.parametrize("alias", ["same", "symlink", "hardlink"])
def test_normalizer_cannot_overwrite_input_or_route_map(tmp_path, protected, alias):
    source = tmp_path / "raw.jsonl"
    route_map = tmp_path / "routes.json"
    source.write_text(json.dumps(raw()) + "\n", encoding="utf-8")
    route_map.write_text(json.dumps(ROUTES), encoding="utf-8")
    before_source, before_routes = source.read_bytes(), route_map.read_bytes()
    target = source if protected == "input" else route_map
    destination = target if alias == "same" else tmp_path / "alias.jsonl"
    if alias == "symlink":
        destination.symlink_to(target)
    elif alias == "hardlink":
        destination.hardlink_to(target)
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(source), "--routes", str(route_map), "--output", str(destination)])
    assert exc.value.code == 2
    assert source.read_bytes() == before_source
    assert route_map.read_bytes() == before_routes


def test_normalize_jsonl_direct_call_rejects_input_alias(tmp_path):
    source = tmp_path / "raw.jsonl"
    source.write_text(json.dumps(raw()) + "\n", encoding="utf-8")
    before = source.read_bytes()
    with pytest.raises(ObservationError, match="output must not overwrite"):
        normalize_jsonl(source, source, ROUTES)
    assert source.read_bytes() == before
