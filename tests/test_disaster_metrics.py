"""Monitoring for the disaster check - issue #191, part 10.

Every request leaves one CloudWatch EMF line saying what the caller was told
and how long it took. These pin:

    the outcome          one per kind of answer, so each can be alarmed on
    the metrics          counts that CloudWatch turns into graphs and alarms
    what is not logged   no coordinates, no snippet, nothing extracted from it
    safety               recording never changes or breaks a response

The last tests run the real handler over the recorded USGS answer, so the
line is pinned against what the handler actually returns.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest

import lambda_function as LF
from services import disaster_metrics as M
from services import feed_cache, gdacs_floods, gdacs_wildfires, usgs_earthquakes

pytestmark = pytest.mark.unit

USGS = Path(__file__).parent / "fixtures" / "usgs"
GAZIANTEP = {"latitude": 37.0662, "longitude": 37.3833}


def _lines(capsys):
    """Every monitoring line printed so far, parsed."""
    out = []
    for line in capsys.readouterr().out.splitlines():
        line = line.strip()
        if line.startswith("{") and f'"log":"{M.LOG_NAME}"' in line:
            out.append(json.loads(line))
    return out


def _one(capsys):
    lines = _lines(capsys)
    assert len(lines) == 1, f"expected one monitoring line, got {len(lines)}"
    return lines[0]


def _handler(status, body):
    """A fake handler returning the envelope lambda_function._response builds."""
    @M.recorded
    def handler(event, context):
        return {"statusCode": status, "headers": {}, "body": body}
    return handler


COORDS = {"body": json.dumps(GAZIANTEP)}
SNIPPET = {"body": json.dumps({"news_snippet": "A magnitude 7.8 earthquake struck near Gaziantep."})}

SOURCES_OK = [
    {"source": "USGS", "event_types": ["earthquake"], "status": "ok", "retrieved_at": "x"},
    {"source": "GDACS", "event_types": ["flood"], "status": "ok", "retrieved_at": "x"},
]


# -------------------------------------------------------------------------
# One outcome per kind of answer
# -------------------------------------------------------------------------

@pytest.mark.parametrize("status, body, expected", [
    (200, {"disaster_detected": True, "events": [{"event_type": "flood"}]}, "detected"),
    (200, {"disaster_detected": False, "events": []}, "not_detected"),
    (200, {"status": "unresolved", "disaster_detected": None, "confidence": "unverified"}, "unresolved"),
    (502, {"error": "Disaster check failed", "code": "DISASTER_CHECK_UNAVAILABLE"}, "unavailable"),
    (400, {"error": "latitude must be between -90 and 90"}, "bad_request"),
    (501, {"code": "NEWS_SNIPPET_NOT_SUPPORTED"}, "not_supported"),
    (500, {"error": "Disaster check failed"}, "error"),
    (503, {}, "error"),
    (302, {}, "other"),
])
def test_each_kind_of_answer_gets_its_own_outcome(capsys, status, body, expected):
    _handler(status, body)(COORDS, None)
    assert _one(capsys)["Outcome"] == expected
    assert expected in M.OUTCOMES


@pytest.mark.parametrize("event, expected", [
    (COORDS, "coordinates"),
    ({"body": GAZIANTEP}, "coordinates"),
    (GAZIANTEP, "coordinates"),
    ({"body": json.dumps({"latitude": 10})}, "coordinates"),
    (SNIPPET, "news_snippet"),
    ({"body": json.dumps({"news_snippet": "   "})}, "invalid"),
    ({"body": "{not json"}, "invalid"),
    ({"body": "[1, 2]"}, "invalid"),
    ({"body": json.dumps({})}, "invalid"),
    (None, "invalid"),
])
def test_the_path_says_which_query_was_made(capsys, event, expected):
    _handler(400, {})(event, None)
    assert _one(capsys)["Path"] == expected
    assert expected in M.PATHS


# -------------------------------------------------------------------------
# The metrics
# -------------------------------------------------------------------------

def test_the_line_is_valid_cloudwatch_emf():
    record = M.build_record(COORDS, {"statusCode": 200, "body": {"disaster_detected": False}},
                            12.34, 1_700_000_000_000)
    directive = record["_aws"]["CloudWatchMetrics"][0]

    assert record["_aws"]["Timestamp"] == 1_700_000_000_000
    assert directive["Namespace"] == M.NAMESPACE
    # Every dimension and metric the directive names must be a top-level field.
    for dimension_set in directive["Dimensions"]:
        for name in dimension_set:
            assert isinstance(record[name], str)
    for metric in directive["Metrics"]:
        assert isinstance(record[metric["Name"]], (int, float)), metric
    assert record["Requests"] == 1
    assert record["DurationMs"] == 12.3


def test_dimensions_stay_low_cardinality():
    """Each distinct dimension value is a separate, billed CloudWatch metric."""
    record = M.build_record(SNIPPET, {"statusCode": 200, "body": {"disaster_detected": True}}, 1, 1)
    dims = {name for s in record["_aws"]["CloudWatchMetrics"][0]["Dimensions"] for name in s}
    assert dims == {"Path", "Outcome"}


def test_duration_is_measured_around_the_handler(capsys):
    times = iter([100.0, 100.75])
    with mock.patch.object(M, "clock", lambda: next(times)), \
         mock.patch.object(M, "wall_ms", lambda: 42):
        _handler(200, {"disaster_detected": False})(COORDS, None)
    line = _one(capsys)
    assert line["DurationMs"] == 750.0
    assert line["_aws"]["Timestamp"] == 42


def test_unavailable_and_stale_feeds_are_counted(capsys):
    body = {"disaster_detected": True, "events": [{"event_type": "earthquake"}], "sources_checked": [
        {"source": "USGS", "event_types": ["earthquake"], "status": "ok"},
        {"source": "GDACS", "event_types": ["flood"], "status": "unavailable"},
        {"source": "GDACS", "event_types": ["wildfire"], "status": "stale"},
    ]}
    _handler(200, body)(COORDS, None)
    line = _one(capsys)
    assert line["FeedsUnavailable"] == 1
    assert line["FeedsStale"] == 1
    assert [s["status"] for s in line["sources"]] == ["ok", "unavailable", "stale"]


def test_cross_check_disagreements_and_outages_are_counted(capsys):
    body = {"status": "matched", "disaster_detected": True, "confidence": "medium",
            "events": [{"event_type": "earthquake"}],
            "cross_check_summary": {"checked": 1, "agreed": 0, "disagreed": 1, "unavailable": 0}}
    _handler(200, body)(SNIPPET, None)
    line = _one(capsys)
    assert line["CrossCheckDisagreed"] == 1
    assert line["CrossCheckUnavailable"] == 0
    assert line["cross_check"]["disagreed"] == 1


def test_a_coordinate_answer_has_no_cross_check_counts(capsys):
    _handler(200, {"disaster_detected": False, "sources_checked": SOURCES_OK})(COORDS, None)
    line = _one(capsys)
    assert line["CrossCheckDisagreed"] == 0 and line["CrossCheckUnavailable"] == 0
    assert line["cross_check"] is None


def test_detail_fields_are_recorded_for_logs_insights(capsys):
    body = {"status": "unresolved", "reason": "no_authoritative_match", "disaster_detected": None,
            "confidence": "unverified", "events": [], "sources_checked": SOURCES_OK}
    _handler(200, body)(SNIPPET, None)
    line = _one(capsys)
    assert line["reason"] == "no_authoritative_match"
    assert line["confidence"] == "unverified"
    assert line["disaster_detected"] is None
    assert line["event_count"] == 0 and line["event_types"] == []


def test_the_error_code_is_recorded(capsys):
    _handler(502, {"code": "DISASTER_CHECK_UNAVAILABLE"})(COORDS, None)
    line = _one(capsys)
    assert line["error_code"] == "DISASTER_CHECK_UNAVAILABLE"
    assert line["status_code"] == 502


def test_event_types_are_listed_once_each(capsys):
    body = {"disaster_detected": True, "events": [
        {"event_type": "earthquake"}, {"event_type": "earthquake"}, {"event_type": "flood"}]}
    _handler(200, body)(COORDS, None)
    line = _one(capsys)
    assert line["event_types"] == ["earthquake", "flood"]
    assert line["event_count"] == 3


# -------------------------------------------------------------------------
# What is never logged
# -------------------------------------------------------------------------

def test_no_location_snippet_or_extracted_text_is_logged(capsys):
    event = {"body": json.dumps({"news_snippet": "Flooding near 221B Baker Street, London",
                                 "published_at": "2026-12-01T10:00:00Z"})}
    body = {"status": "matched", "disaster_detected": True, "confidence": "high",
            "events": [{"event_type": "flood", "headline": "Flood, London",
                        "impact_zone_fallback": {"center": [51.52, -0.16], "radius_km": 5}}],
            "extracted": {"reported_location": "221B Baker Street", "coordinates":
                          {"latitude": 51.5237, "longitude": -0.1585}}}
    _handler(200, body)(event, None)
    raw = json.dumps(_one(capsys))
    # "news_snippet" may appear as the Path value; the snippet's text may not.
    for leak in ("Baker", "London", "51.52", "-0.15", "-0.16", "published_at", "2026-12-01"):
        assert leak not in raw, leak


def test_request_coordinates_are_not_logged(capsys):
    _handler(200, {"disaster_detected": False})({"body": json.dumps(GAZIANTEP)}, None)
    raw = json.dumps(_one(capsys))
    assert "37.06" not in raw and "37.38" not in raw


# -------------------------------------------------------------------------
# Recording never changes or breaks a request
# -------------------------------------------------------------------------

def test_the_response_is_returned_unchanged(capsys):
    response = {"statusCode": 200, "headers": {"X": "1"}, "body": {"disaster_detected": False}}

    @M.recorded
    def handler(event, context):
        return response

    assert handler(COORDS, None) is response


def test_a_broken_record_never_breaks_the_request(capsys):
    with mock.patch.object(M, "build_record", side_effect=RuntimeError("bug")):
        out = _handler(200, {"disaster_detected": False})(COORDS, None)
    assert out["statusCode"] == 200
    assert _lines(capsys) == []


def test_a_broken_print_never_breaks_the_request():
    with mock.patch("builtins.print", side_effect=OSError("stdout closed")):
        out = _handler(200, {"disaster_detected": False})(COORDS, None)
    assert out["statusCode"] == 200


def test_odd_responses_are_recorded_not_raised(capsys):
    for response in (None, "text", {"statusCode": 200, "body": "not json"},
                     {"statusCode": 200, "body": json.dumps({"disaster_detected": True})},
                     {"statusCode": 200, "body": {"events": "x", "sources_checked": [1, None],
                                                  "cross_check_summary": "x"}}):
        @M.recorded
        def handler(event, context, response=response):
            return response
        assert handler(COORDS, None) is response
    lines = _lines(capsys)
    assert len(lines) == 5
    assert lines[3]["Outcome"] == "detected", "a serialised proxy body is read too"


def test_a_handler_that_raises_is_counted_as_an_error_and_still_raises(capsys):
    @M.recorded
    def handler(event, context):
        raise ValueError("bug")

    with pytest.raises(ValueError):
        handler(COORDS, None)
    line = _one(capsys)
    assert line["Outcome"] == "error" and line["status_code"] == 500


def test_the_decorator_keeps_the_handlers_name():
    assert LF.disaster_check_handler.__name__ == "disaster_check_handler"
    assert LF.disaster_check_handler.__wrapped__ is not None


# -------------------------------------------------------------------------
# Through the real handler
# -------------------------------------------------------------------------

@pytest.fixture
def at_the_earthquake():
    moment = datetime(2023, 2, 6, 12, 0, 0, tzinfo=timezone.utc)
    with mock.patch.object(feed_cache, "utcnow", lambda: moment):
        yield


def _feeds(web, usgs="worldwide_m5_2023-02-06.geojson"):
    return web({
        f"{gdacs_floods.LIST_URL}?eventlist=FL&": 204,
        f"{gdacs_wildfires.LIST_URL}?eventlist=WF&": 204,
        usgs_earthquakes.QUERY_URL: (USGS / usgs).read_bytes() if usgs else OSError("down"),
    })


@pytest.mark.integration
def test_a_real_detection_leaves_one_line(web, at_the_earthquake, capsys):
    with _feeds(web):
        res = LF.disaster_check_handler({"body": json.dumps(GAZIANTEP)}, None)
    assert res["statusCode"] == 200 and res["body"]["disaster_detected"] is True

    line = _one(capsys)
    assert line["Path"] == "coordinates" and line["Outcome"] == "detected"
    assert "earthquake" in line["event_types"]
    assert line["FeedsUnavailable"] == 0
    assert line["confidence"] == res["body"]["confidence"]


@pytest.mark.integration
def test_a_real_feed_outage_is_counted_as_unavailable(web, at_the_earthquake, capsys):
    with _feeds(web, usgs=None):
        res = LF.disaster_check_handler({"body": json.dumps(GAZIANTEP)}, None)
    assert res["statusCode"] == 502

    lines = _lines(capsys)
    assert len(lines) == 1
    assert lines[0]["Outcome"] == "unavailable"
    assert lines[0]["error_code"] == "DISASTER_CHECK_UNAVAILABLE"


@pytest.mark.integration
def test_the_router_leaves_exactly_one_line_too(web, at_the_earthquake, capsys):
    with _feeds(web):
        LF.lambda_handler({"body": json.dumps({"service": "disaster_check", **GAZIANTEP})}, None)
    assert len(_lines(capsys)) == 1


@pytest.mark.integration
def test_a_bad_request_is_counted(capsys):
    res = LF.disaster_check_handler({"body": json.dumps({"latitude": 91, "longitude": 0})}, None)
    assert res["statusCode"] == 400
    line = _one(capsys)
    assert line["Outcome"] == "bad_request" and line["Path"] == "coordinates"


# -------------------------------------------------------------------------
# Review of #355: Path follows the handler's own rule
# -------------------------------------------------------------------------

ODD_SNIPPETS = [[], 0, False, {}, 7, ["text"], {"text": "x"}]


@pytest.mark.parametrize("snippet", ODD_SNIPPETS)
def test_a_non_text_snippet_is_a_news_request(snippet):
    """The handler sends these to the news path, where they fail with a 400."""
    event = {"body": json.dumps({"news_snippet": snippet, "latitude": 1, "longitude": 2})}
    assert M.path_of(event) == "news_snippet"


@pytest.mark.parametrize("snippet", [None, "", "   ", "\n\t"])
def test_a_missing_or_blank_snippet_is_a_coordinate_request(snippet):
    event = {"body": json.dumps({"news_snippet": snippet, "latitude": 1, "longitude": 2})}
    assert M.path_of(event) == "coordinates"


@pytest.mark.parametrize("snippet", ODD_SNIPPETS + [None, "", "   ", "A flood hit Chennai.", "absent"])
def test_path_agrees_with_the_handler(snippet):
    """Whichever path the real handler takes, the line names the same one."""
    body = {"latitude": 1, "longitude": 2}
    if snippet != "absent":
        body["news_snippet"] = snippet
    event = {"body": json.dumps(body)}

    with mock.patch.object(LF, "check_news", return_value={"status": "unresolved"}) as news, \
         mock.patch.object(LF, "cross_check_news_result", side_effect=lambda r, *a, **k: r), \
         mock.patch.object(LF, "check_location", return_value={"disaster_detected": False}) as coords:
        LF.disaster_check_handler(event, None)

    took = "news_snippet" if news.called else "coordinates" if coords.called else None
    assert took is not None
    assert M.path_of(event) == took


def test_the_reviewers_example():
    assert M.path_of({"news_snippet": [], "latitude": 1, "longitude": 2}) == "news_snippet"


# -------------------------------------------------------------------------
# Review of #355: a denominator for the cross-check alarm
# -------------------------------------------------------------------------

def test_checked_events_are_counted_so_the_alarm_has_a_denominator(capsys):
    body = {"status": "matched", "disaster_detected": True, "events": [{"event_type": "flood"}] * 4,
            "cross_check_summary": {"checked": 2, "agreed": 1, "disagreed": 1, "unavailable": 1}}
    _handler(200, body)(SNIPPET, None)
    line = _one(capsys)
    assert line["CrossCheckChecked"] == 2
    assert line["CrossCheckUnavailable"] == 1
    rate = line["CrossCheckUnavailable"] / (line["CrossCheckChecked"] + line["CrossCheckUnavailable"])
    assert 0 <= rate <= 1


def test_cross_check_checked_is_a_published_metric():
    record = M.build_record(SNIPPET, {"statusCode": 200, "body": {"disaster_detected": True}}, 1, 1)
    names = [m["Name"] for m in record["_aws"]["CloudWatchMetrics"][0]["Metrics"]]
    assert "CrossCheckChecked" in names
    assert record["CrossCheckChecked"] == 0
