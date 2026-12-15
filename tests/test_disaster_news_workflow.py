"""Complete Part 4 -> Part 5 contract through the real unified Lambda router.

All provider records in workflow_cases.json are explicitly synthetic. Recorded
USGS/GDACS replays are separately covered by the existing adapter/news suites.
Only the provider edges and clocks are mocked here, never the cross-check.
"""

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

import lambda_function as LF
from services import deadline, disaster_cross_check as cross, disaster_news as news, feed_cache
from utils.model_fallback import ModelTarget

pytestmark = pytest.mark.contract
DATA = json.loads((Path(__file__).parent / "fixtures/disaster_news/workflow_cases.json").read_text())
CASES = {case["name"]: case for case in DATA["cases"]}
TARGETS = [ModelTarget(provider="gemini", model="gemini-fixture"), ModelTarget(provider="groq", model="groq-fixture")]


def instant(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def invoke(body, context=None):
    return LF.lambda_handler({"body": json.dumps(body)}, context)


@pytest.fixture(params=tuple(CASES))
def flow(request, monkeypatch):
    case = copy.deepcopy(CASES[request.param])
    now = instant(case["now"])
    event = case["event"]
    for field in ("started_at", "expires_at"):
        event[field] = instant(event[field]) if event[field] else None
    monkeypatch.setattr(feed_cache, "utcnow", lambda: now)
    geo = Mock(return_value=case["point"])
    monkeypatch.setattr(news.disaster_geocoding, "geocode_place", geo)
    monkeypatch.setattr(cross, "_default_targets", lambda: TARGETS)
    model = Mock(return_value='{"verdict":"same","notes":"Mock agreement, not a live check."}')
    monkeypatch.setattr(cross, "_default_llm", model)
    feeds = [news.usgs_earthquakes, news.gdacs_floods, news.gdacs_wildfires]
    selected = next(feed for feed in feeds if case["name"] in feed.EVENT_TYPES)
    originals = {feed: feed.fetch_events for feed in feeds}
    fetches = {}
    retrieved = now - timedelta(seconds=30)
    for feed in feeds:
        fetches[feed] = Mock(return_value=feed_cache.FeedAnswer([event] if feed is selected else [], retrieved, False))
        monkeypatch.setattr(feed, "fetch_events", fetches[feed])
    with patch.object(news, "datetime", wraps=datetime) as wall, patch.object(
        cross, "datetime", wraps=datetime
    ) as model_wall:
        wall.now.return_value = now
        model_wall.now.return_value = now
        yield SimpleNamespace(
            case=case,
            now=now,
            body=case["body"],
            event=event,
            feed=selected,
            fetch=fetches[selected],
            fetches=fetches,
            originals=originals,
            geo=geo,
            model=model,
            retrieved=retrieved,
        )


@pytest.mark.parametrize("verdict", ["same", "different", "unsure", "unavailable"])
def test_actual_router_matches_then_uses_established_model_verdict_policy(flow, verdict):
    if verdict == "unavailable":
        flow.model.side_effect = TimeoutError("provider-private-details")
    else:
        flow.model.return_value = json.dumps({"verdict": verdict, "notes": "Mock fixture verdict."})
    response = invoke(flow.body)
    assert response["statusCode"] == 200
    result = response["body"]
    assert result["status"] == "matched" and result["disaster_detected"] is True
    (event,) = result["events"]
    assert event["event_id"] == flow.event["event_id"]
    assert event["impact_zone_fallback"]["center"] == [flow.case["point"]["latitude"], flow.case["point"]["longitude"]]
    assert event["verified_by"] == [
        {"source": flow.case["source"], "url": flow.event["url"], "retrieved_at": news.dc._iso(flow.retrieved)}
    ]
    assert result["extracted"]["coordinates"] == flow.case["point"]
    assert result["extracted"]["occurred_at"] is None
    assert result["extracted"]["occurrence_time_range"] is not None
    check = event["llm_cross_check"]
    if verdict == "unavailable":
        assert check["status"] == "unavailable" and check["agrees"] is None
        assert [call.args[0].provider for call in flow.model.call_args_list] == ["gemini", "groq"]
        assert result["cross_check_summary"]["unavailable"] == 1
    else:
        assert check["status"] == "checked" and check["provider"] == "gemini"
        assert check["verdict"] == verdict
        assert check["agrees"] is {"same": True, "different": False, "unsure": None}[verdict]
        assert flow.model.call_count == 1
    expected = (
        {"high": "medium", "medium": "low"}[flow.event["confidence"]]
        if verdict == "different"
        else flow.event["confidence"]
    )
    assert result["confidence"] == expected
    assert result["cross_check_summary"]["disagreed"] == int(verdict == "different")
    assert "provider-private-details" not in json.dumps(response)
    for feed, fetch in flow.fetches.items():
        assert fetch.call_count == int(feed is flow.feed)


def test_gemini_failure_falls_back_to_groq_without_changing_authoritative_event(flow):
    flow.model.side_effect = [TimeoutError("private-key-text"), '{"verdict":"same","notes":"Fallback fixture."}']
    result = invoke(flow.body)["body"]
    assert result["disaster_detected"] is True
    assert result["events"][0]["llm_cross_check"]["provider"] == "groq"
    assert result["confidence"] == flow.event["confidence"]
    assert result["events"][0]["event_id"] == flow.event["event_id"]


def test_model_receives_resolved_range_and_timezone_instead_of_only_relative_text(flow):
    result = invoke(flow.body)["body"]
    prompt = flow.model.call_args.args[1]
    interval = result["extracted"]["occurrence_time_range"]
    assert interval["start"] in prompt and interval["end"] in prompt
    assert interval["timezone"] in prompt
    assert result["extracted"]["reported_severity"] == ("severe" if flow.case["name"] == "flood" else None)


def test_no_official_match_skips_model_and_retains_null_semantics(flow):
    flow.fetch.return_value = feed_cache.FeedAnswer([], flow.retrieved, False)
    response = invoke(flow.body)
    assert response["statusCode"] == 200
    result = response["body"]
    assert result["status"] == "unresolved" and result["disaster_detected"] is None
    assert result["confidence"] == "unverified" and result["events"] == []
    assert result["reason"] == "no_authoritative_match"
    assert "cross_check_summary" not in result
    flow.model.assert_not_called()


def test_multiple_official_candidates_do_not_select_first_or_ask_model(flow):
    flow.fetch.return_value = feed_cache.FeedAnswer(
        [flow.event, {**flow.event, "event_id": "second-fixture"}], flow.retrieved, False
    )
    result = invoke(flow.body)["body"]
    assert result["reason"] == "multiple_authoritative_matches"
    assert result["disaster_detected"] is None
    flow.model.assert_not_called()


def test_ambiguous_or_unknown_location_does_not_invoke_a_feed_or_model(flow):
    flow.geo.return_value = None
    result = invoke(flow.body)["body"]
    assert result["reason"] == "unknown_or_ambiguous_location"
    flow.fetch.assert_not_called()
    flow.model.assert_not_called()


@pytest.mark.parametrize("broken", ["geocoder", "feed", "stale_feed", "invalid_feed"])
def test_required_provider_error_stays_502_and_never_calls_model(flow, broken, capsys):
    if broken == "geocoder":
        flow.geo.side_effect = news.dc.DisasterCheckUnavailable("Geocoding unavailable")
    elif broken == "feed":
        flow.fetch.side_effect = TimeoutError("secret-provider-detail")
    elif broken == "stale_feed":
        flow.fetch.return_value = feed_cache.FeedAnswer([flow.event], flow.retrieved, True)
    else:
        flow.fetch.return_value = None
    response = invoke(flow.body)
    assert response["statusCode"] == 502
    assert response["body"]["code"] == "DISASTER_CHECK_UNAVAILABLE"
    assert response["body"]["retryable"] is True
    assert "disaster_detected" not in response["body"]
    assert "secret-provider-detail" not in json.dumps(response) + capsys.readouterr().out
    flow.model.assert_not_called()


@pytest.mark.parametrize("bad", [None, "", False, 123, [], {}])
def test_invalid_snippet_is_400_before_any_provider_or_model(flow, bad):
    response = invoke({**flow.body, "news_snippet": bad})
    assert response["statusCode"] == 400
    flow.geo.assert_not_called()
    flow.fetch.assert_not_called()
    flow.model.assert_not_called()


@pytest.mark.parametrize(
    "snippet",
    [
        "A tsunami struck Japan.",
        "A flood and earthquake hit Tokyo.",
        "A wildfire spread near Los Angeles, California.",
        "A wildfire spread yesterday.",
    ],
)
def test_unsupported_missing_location_or_missing_time_remains_unverified(flow, snippet):
    response = invoke({"service": "disaster_check", "news_snippet": snippet})
    assert response["statusCode"] == 200
    assert response["body"]["disaster_detected"] is None
    assert response["body"]["confidence"] == "unverified"
    flow.geo.assert_not_called()
    flow.model.assert_not_called()


def test_coordinate_path_still_queries_all_feeds_and_never_calls_model(flow):
    response = invoke({"service": "disaster_check", **flow.case["point"], "radius_km": 5})
    assert response["statusCode"] == 200
    assert response["body"]["disaster_detected"] is True
    assert response["body"]["events"][0]["event_type"] == flow.case["name"]
    assert len(response["body"]["sources_checked"]) == 3
    assert response["body"]["events"][0]["llm_cross_check"] is None
    assert all(fetch.call_count == 1 for fetch in flow.fetches.values())
    flow.geo.assert_not_called()
    flow.model.assert_not_called()


def test_feed_phase_can_leave_too_little_model_time_without_losing_match(flow, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(deadline, "clock", lambda: clock[0])

    def slow_feed(*args, **kwargs):
        clock[0] += 18.5
        return feed_cache.FeedAnswer([flow.event], flow.retrieved, False)

    flow.fetch.side_effect = slow_feed
    result = invoke(flow.body)["body"]
    assert result["disaster_detected"] is True
    assert result["confidence"] == flow.event["confidence"]
    assert result["events"][0]["llm_cross_check"]["status"] == "unavailable"
    assert "time limit" in result["events"][0]["llm_cross_check"]["notes"]
    flow.model.assert_not_called()
    assert deadline.remaining() is None


def test_small_lambda_budget_reaches_model_as_remaining_per_attempt_time(flow, monkeypatch):
    monkeypatch.setattr(deadline, "clock", lambda: 100.0)
    response = invoke(flow.body, SimpleNamespace(get_remaining_time_in_millis=lambda: 4000))
    assert response["statusCode"] == 200
    timeout = flow.model.call_args.kwargs["timeout"]
    assert 0 < timeout <= 1.5  # 4s Lambda - 1s reserve, divided over retry+attempt
    assert deadline.remaining() is None


def test_exhausted_request_with_uncached_feed_returns_retryable_502(flow, monkeypatch):
    monkeypatch.setattr(flow.feed, "fetch_events", flow.originals[flow.feed])
    with patch("urllib.request.urlopen") as http:
        response = invoke(flow.body, SimpleNamespace(get_remaining_time_in_millis=lambda: 500))
    assert response["statusCode"] == 502
    assert response["body"]["code"] == "DISASTER_CHECK_UNAVAILABLE"
    assert response["body"]["retryable"] is True
    assert "disaster_detected" not in response["body"]
    http.assert_not_called()
    flow.model.assert_not_called()
    assert deadline.remaining() is None


def test_explicit_timestamp_still_matches_without_reference_metadata(flow):
    body = {
        **flow.body,
        "news_snippet": (
            "A magnitude 6.5 earthquake struck near Tokyo, Japan on 2026-12-01T06:00:00Z."
            if flow.case["name"] == "earthquake"
            else flow.body["news_snippet"]
        ),
    }
    body.pop("reference_at", None)
    response = invoke(body)
    assert response["statusCode"] == 200 and response["body"]["disaster_detected"] is True


def test_published_time_alone_does_not_supply_missing_relative_context(flow):
    body = {
        "service": "disaster_check",
        "news_snippet": "A magnitude 6.5 earthquake struck near Tokyo, Japan yesterday.",
        "published_at": "2026-12-02T12:00:00Z",
    }
    result = invoke(body)["body"]
    assert result["reason"] == "missing_or_ambiguous_occurrence_time"
    assert result["disaster_detected"] is None and result["extracted"]["occurred_at"] is None
    flow.geo.assert_not_called()
    flow.model.assert_not_called()


def test_conflicting_severity_does_not_reach_model(monkeypatch):
    case = CASES["flood"]
    now = instant(case["now"])
    event = copy.deepcopy(case["event"])
    event.update(started_at=instant(event["started_at"]), expires_at=None, severity="extreme")
    monkeypatch.setattr(feed_cache, "utcnow", lambda: now)
    with patch.object(news, "datetime", wraps=datetime) as wall, patch.object(
        news.disaster_geocoding, "geocode_place", return_value=case["point"]
    ), patch.object(
        news.gdacs_floods, "fetch_events", return_value=feed_cache.FeedAnswer([event], now, False)
    ), patch.object(
        cross, "_default_llm"
    ) as model:
        wall.now.return_value = now
        result = invoke(case["body"])["body"]
    assert result["reason"] == "conflicting_reported_severity"
    assert result["disaster_detected"] is None
    model.assert_not_called()


@pytest.mark.parametrize("at_end", [False, True])
def test_quake_range_start_is_inclusive_and_end_exclusive(monkeypatch, at_end):
    case = copy.deepcopy(CASES["earthquake"])
    now = instant(case["now"])
    event = case["event"]
    event["started_at"] = instant("2026-12-01T15:00:00Z" if at_end else "2026-11-30T15:00:00Z")
    event["expires_at"] = now + timedelta(days=1)
    monkeypatch.setattr(feed_cache, "utcnow", lambda: now)
    with patch.object(news, "datetime", wraps=datetime) as wall, patch.object(
        news.disaster_geocoding, "geocode_place", return_value=case["point"]
    ), patch.object(
        news.usgs_earthquakes, "fetch_events", return_value=feed_cache.FeedAnswer([event], now, False)
    ), patch.object(
        cross, "_default_targets", return_value=TARGETS
    ), patch.object(
        cross, "_default_llm", return_value='{"verdict":"same","notes":"Mock."}'
    ) as model:
        wall.now.return_value = now
        result = invoke(case["body"])["body"]
    assert result["disaster_detected"] is (None if at_end else True)
    assert bool(model.called) is (not at_end)


def test_quake_tolerance_does_not_match_an_event_after_publication(monkeypatch):
    case = copy.deepcopy(CASES["earthquake"])
    now = instant(case["now"])
    event = case["event"]
    event["started_at"] = instant("2026-12-01T06:10:00Z")
    event["expires_at"] = now + timedelta(days=1)
    body = {
        **case["body"],
        "news_snippet": "A magnitude 6.5 earthquake struck near Tokyo, Japan on 2026-12-01T06:00:00Z.",
        "published_at": "2026-12-01T06:05:00Z",
    }
    monkeypatch.setattr(feed_cache, "utcnow", lambda: now)
    with patch.object(news, "datetime", wraps=datetime) as wall, patch.object(
        news.disaster_geocoding, "geocode_place", return_value=case["point"]
    ), patch.object(
        news.usgs_earthquakes, "fetch_events", return_value=feed_cache.FeedAnswer([event], now, False)
    ), patch.object(
        cross, "_default_llm"
    ) as model:
        wall.now.return_value = now
        result = invoke(body)["body"]
    assert result["reason"] == "no_authoritative_match"
    assert result["disaster_detected"] is None
    model.assert_not_called()
