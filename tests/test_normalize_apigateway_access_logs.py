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
