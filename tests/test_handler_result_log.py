"""Every non proxy handler logs the status it really returned (#386).

Non proxy routes reach the client as HTTP 200 whatever `statusCode` says, so
the HANDLER_RESULT line is the only place a failure we return can be counted.
"""
import json
from types import SimpleNamespace

import pytest

import lambda_function as LF
from utils.search_orgs import OrganizationSearchError

pytestmark = pytest.mark.contract

CONTEXT = SimpleNamespace(aws_request_id="req-1")


def _results(capsys):
    """Every HANDLER_RESULT line printed so far, parsed."""
    prefix = "HANDLER_RESULT "
    return [
        json.loads(line[len(prefix):])
        for line in capsys.readouterr().out.splitlines()
        if line.startswith(prefix)
    ]


@pytest.mark.parametrize(
    "service, event, status",
    [
        ("predict_category", {"body": {}}, 400),
        ("suggest_skills", {"body": {}}, 400),
        ("search_orgs", {"subject": "food"}, 400),
        ("generate_answer", {"body": {}}, 400),
        ("generate_subject", {"body": {}}, 400),
    ],
)
def test_each_handler_logs_one_line_with_its_status(capsys, service, event, status):
    response = getattr(LF, f"{service}_handler")(event, CONTEXT)

    assert response["statusCode"] == status
    (result,) = _results(capsys)
    assert result["service"] == service
    assert result["status"] == status
    assert result["request_id"] == "req-1"
    assert result["duration_ms"] >= 0


def test_a_routed_request_is_logged_once(capsys):
    LF.lambda_handler({"body": {"service": "generate_subject"}}, CONTEXT)
    assert [r["service"] for r in _results(capsys)] == ["generate_subject"]


def test_a_search_that_fails_on_every_provider_is_logged_as_502(capsys, monkeypatch):
    """The failure that moved the live mean in #245, which logged no status."""
    def fail(**_kwargs):
        raise OrganizationSearchError("every provider failed")

    monkeypatch.setattr("utils.search_orgs.find_organizations", fail)
    monkeypatch.setattr(LF, "find_organizations", fail, raising=False)

    LF.search_orgs_handler({"subject": "food", "description": "need food"}, CONTEXT)

    (result,) = _results(capsys)
    assert (result["status"], result["code"]) == (502, "ORG_SEARCH_UNAVAILABLE")


def test_busy_and_degraded_answers_can_be_told_apart(capsys):
    LF._logs_result("a")(lambda e, c: LF._busy_response(20))({}, CONTEXT)
    LF._logs_result("b")(
        lambda e, c: LF._response(200, {"answer": "x", "degraded": "REQUEST_NOT_FOUND"})
    )({}, CONTEXT)

    busy, degraded = _results(capsys)
    assert (busy["status"], busy["code"]) == (503, LF.AI_BUSY_CODE)
    assert (degraded["status"], degraded["degraded"]) == (200, "REQUEST_NOT_FOUND")


def test_the_line_never_carries_request_or_response_text(capsys):
    handler = LF._logs_result("x")(
        lambda e, c: LF._response(500, {"error": "private reply"})
    )
    handler({"body": {"description": "private request"}}, CONTEXT)

    (result,) = _results(capsys)
    assert set(result) == {
        "service", "status", "code", "degraded", "duration_ms", "request_id",
    }
    assert "private" not in json.dumps(result)


def test_a_handler_that_raises_is_logged_and_still_raises(capsys):
    def broken(event, context):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        LF._logs_result("x")(broken)({}, None)

    (result,) = _results(capsys)
    assert result["status"] is None
    assert result["request_id"] is None


def test_a_logging_problem_never_fails_the_request(capsys):
    """Telemetry must not turn an answered request into an error."""
    response = LF._response(200, {"code": object()})
    assert LF._logs_result("x")(lambda e, c: response)({}, CONTEXT) is response
    assert "WARN: could not log the x result" in capsys.readouterr().out
