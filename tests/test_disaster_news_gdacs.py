"""Part 4 GDACS integration: recorded areas, safe uncertainty and API errors.

The lists and polygons are recordings from the upstream feed PRs. Overrides
are explicitly synthetic: the recorded India episode had eased to Green, and
historic Palisades is finished now. They are not current disaster evidence.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
import lambda_function as LF
from services import disaster_news as news, disaster_check as dc, disaster_cross_check, feed_cache

pytestmark = pytest.mark.integration
FIXTURES = Path(__file__).parent / "fixtures/gdacs"
FLOOD_NOW = datetime(2026, 10, 6, 12, tzinfo=timezone.utc)
FIRE_NOW = datetime(2025, 1, 10, 12, tzinfo=timezone.utc)
FLOOD_POINT = {"latitude": 13.0827, "longitude": 80.2707}
FIRE_POINT = {"latitude": 34.1082, "longitude": -118.5336}
SPECS = {
    "flood": (
        news.gdacs_floods,
        FLOOD_NOW,
        FLOOD_POINT,
        "A severe flood affected Chennai, India, on October 5, 2026.",
        "Asia/Kolkata",
        "orange_floods_2026-09-25.json",
        "affected_area_FL_1104121_22.json",
        1104121,
    ),
    "wildfire": (
        news.gdacs_wildfires,
        FIRE_NOW,
        FIRE_POINT,
        "A wildfire was reported near Los Angeles, California, on January 9, 2025.",
        "America/Los_Angeles",
        "orange_wildfires_2024-12-27.json",
        "burned_area_WF_1023255_13.json",
        1023255,
    ),
}


@pytest.fixture(params=["flood", "wildfire"])
def report(request, web):
    kind = request.param
    feed, now, point, snippet, zone, listing_name, area_name, event_id = SPECS[kind]
    listing = json.loads((FIXTURES / listing_name).read_text())
    feature = next(f for f in listing["features"] if f["properties"]["eventid"] == event_id)
    feature["properties"].update(iscurrent="true", episodealertlevel="Orange")
    listing["features"] = [feature]
    routes = {feed.LIST_URL: json.dumps(listing).encode(), feed.GEOMETRY_URL: (FIXTURES / area_name).read_bytes()}
    with patch.object(
        disaster_cross_check, "_default_llm", return_value='{"verdict":"same","notes":"Fixture agreement"}'
    ), patch.object(feed_cache, "utcnow", return_value=now), patch.object(
        news.disaster_geocoding, "geocode_place", return_value=point
    ) as geo, web(
        routes
    ) as http:
        yield {
            "kind": kind,
            "feed": feed,
            "now": now,
            "point": point,
            "snippet": snippet,
            "zone": zone,
            "geo": geo,
            "http": http,
            "listing": listing,
        }


def check(report, **overrides):
    body = {"news_snippet": report["snippet"], "timezone": report["zone"], **overrides}
    return news.check_news(body, now=report["now"])


def event_for(report):
    point = report["point"]
    return {
        "event_id": "synthetic-" + report["kind"],
        "event_type": report["kind"],
        "severity": "severe",
        "headline": "Authoritative test record",
        "started_at": report["now"] - timedelta(days=5),
        "expires_at": None,
        **point,
        "radius_km": 10.0,
        "volunteer_band_km": 30.0,
        "confidence": "medium",
        "url": "https://www.gdacs.org/report.aspx?eventid=1",
        "area": {
            "type": "Polygon",
            "coordinates": [
                [
                    [point["longitude"] - 0.1, point["latitude"] - 0.1],
                    [point["longitude"] + 0.1, point["latitude"] - 0.1],
                    [point["longitude"] + 0.1, point["latitude"] + 0.1],
                    [point["longitude"] - 0.1, point["latitude"] + 0.1],
                    [point["longitude"] - 0.1, point["latitude"] - 0.1],
                ]
            ],
        },
    }


def answer(report, events, *, stale=False, retrieved=None):
    return feed_cache.FeedAnswer(events, retrieved or report["now"], stale)


def test_recorded_geometry_confirms_only_one_typed_active_record(report):
    result = check(report)
    assert result["status"] == "matched" and result["disaster_detected"] is True
    (event,) = result["events"]
    assert event["event_type"] == report["kind"]
    assert event["boundary_source"] == "authoritative"
    assert event["impact_zone"]["type"] == "MultiPolygon"
    assert event["expires_at"] is None
    assert event["verified_by"][0]["source"] == "GDACS"
    assert event["verified_by"][0]["retrieved_at"] == dc._iso(report["now"])
    assert event["llm_cross_check"] is None
    assert result["extracted"]["magnitude"] is None
    assert result["extracted"]["occurred_at"] is None
    assert result["extracted"]["occurrence_time_range"]["end_exclusive"] is True
    assert result["sources_checked"][0]["event_types"] == [report["kind"]]
    assert json.loads(json.dumps(result)) == result


def test_iso_occurrence_point_matches_without_calendar_timezone(report):
    stamp = dc._iso(report["now"] - timedelta(days=1))
    prefix = report["snippet"].split(", on ")[0]
    result = check(report, news_snippet=prefix + " on " + stamp + ".", timezone="UTC")
    assert result["status"] == "matched"
    assert result["extracted"]["occurred_at"] == stamp
    assert result["extracted"]["occurrence_time_range"] is None


@pytest.mark.parametrize(
    "mode", ["none", "multiple", "wrong_type", "expired", "future", "wrong_location", "partial_day"]
)
def test_non_unique_conflicting_or_inactive_records_do_not_confirm(report, mode):
    event = event_for(report)
    events = [event]
    if mode == "none":
        events = []
    if mode == "multiple":
        events.append({**event, "event_id": "other"})
    if mode == "wrong_type":
        event["event_type"] = "earthquake"
    if mode == "expired":
        event["expires_at"] = report["now"]
    if mode == "future":
        event["started_at"] = report["now"] + timedelta(seconds=1)
    if mode == "wrong_location":
        event["area"] = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}
    if mode == "partial_day":
        event["started_at"] = report["now"] - timedelta(hours=12)
    with patch.object(report["feed"], "fetch_events", return_value=answer(report, events)):
        result = check(report)
    assert result["status"] == "unresolved" and result["disaster_detected"] is None
    assert result["events"] == []
    assert result["reason"] == ("multiple_authoritative_matches" if mode == "multiple" else "no_authoritative_match")


def test_center_circle_is_never_substituted_for_the_published_polygon(report):
    point = (
        {"latitude": 9.9312, "longitude": 76.2673}
        if report["kind"] == "flood"
        else {"latitude": 34.0, "longitude": -118.5}
    )
    report["geo"].return_value = point
    assert check(report)["reason"] == "no_authoritative_match"


def test_recorded_green_flood_cannot_be_promoted_from_snippet_severity(web):
    feed, now, point, snippet, zone, listing, area, event_id = SPECS["flood"]
    with patch.object(feed_cache, "utcnow", return_value=now), patch.object(
        news.disaster_geocoding, "geocode_place", return_value=point
    ), web({feed.LIST_URL: (FIXTURES / listing).read_bytes()}):
        result = news.check_news({"news_snippet": snippet, "timezone": zone}, now=now)
    assert result["reason"] == "no_authoritative_match"


def test_unknown_or_ambiguous_geocoding_does_not_query_feeds(report):
    report["geo"].return_value = None
    with patch.object(report["feed"], "fetch_events") as fetch:
        result = check(report)
    assert result["reason"] == "unknown_or_ambiguous_location"
    fetch.assert_not_called()


@pytest.mark.parametrize("mode", ["missing", "date_without_zone", "invalid_date", "vague"])
def test_unusable_occurrence_time_never_calls_providers(report, mode):
    body = {"news_snippet": report["snippet"], "timezone": report["zone"]}
    if mode == "missing":
        body["news_snippet"] = report["snippet"].split(", on ")[0] + "."
    if mode == "date_without_zone":
        body.pop("timezone")
    if mode == "invalid_date":
        body["news_snippet"] = report["snippet"].split(", on ")[0] + " on 2026-02-30."
    if mode == "vague":
        body["news_snippet"] = report["snippet"].split(", on ")[0] + " yesterday."
    result = news.check_news(body, now=report["now"])
    assert result["reason"] == "missing_or_ambiguous_occurrence_time"
    assert result["disaster_detected"] is None
    report["geo"].assert_not_called()
    report["http"].assert_not_called()


@pytest.mark.parametrize(
    "mode", ["timeout", "malformed", "stale", "naive_retrieval", "malformed_record", "missing_confidence", "geocoder"]
)
def test_required_provider_errors_are_502_with_no_all_clear_or_secrets(report, mode, capsys):
    feed = report["feed"]
    returned = answer(report, [event_for(report)])
    failure = None
    if mode == "timeout":
        failure = TimeoutError("private-provider-token")
    if mode == "malformed":
        returned = None
    if mode == "stale":
        returned = answer(report, [event_for(report)], stale=True)
    if mode == "naive_retrieval":
        returned = answer(report, [], retrieved=report["now"].replace(tzinfo=None))
    if mode == "malformed_record":
        returned = answer(report, [{"event_type": report["kind"]}])
    if mode == "missing_confidence":
        record = event_for(report)
        record.pop("confidence")
        returned = answer(report, [record])
    if mode == "geocoder":
        report["geo"].side_effect = dc.DisasterCheckUnavailable("Geocoding unavailable")
    with patch.object(feed, "fetch_events", return_value=returned, side_effect=failure), patch.object(
        news, "datetime", wraps=datetime
    ) as clock:
        clock.now.return_value = report["now"]
        result = LF.disaster_check_handler({"news_snippet": report["snippet"], "timezone": report["zone"]}, None)
    assert result["statusCode"] == 502
    assert result["body"]["code"] == "DISASTER_CHECK_UNAVAILABLE"
    assert "disaster_detected" not in result["body"]
    assert "private-provider-token" not in json.dumps(result) + capsys.readouterr().out


def test_only_required_feed_is_called_and_fetch_timestamp_is_honest(report):
    fetched = report["now"] - timedelta(minutes=5)
    with patch.object(
        report["feed"], "fetch_events", return_value=answer(report, [event_for(report)], retrieved=fetched)
    ) as fetch, patch.object(news.usgs_earthquakes, "fetch_events") as usgs:
        result = check(report)
    usgs.assert_not_called()
    assert result["events"][0]["verified_by"][0]["retrieved_at"] == dc._iso(fetched)
    assert fetch.call_args.args[2] == report["feed"].MAX_IMPACT_RADIUS_KM


def test_unified_router_preserves_object_body_and_gdacs_evidence(report):
    payload = {"service": "disaster_check", "news_snippet": report["snippet"], "timezone": report["zone"]}
    with patch.object(news, "datetime", wraps=datetime) as clock:
        clock.now.return_value = report["now"]
        response = LF.lambda_handler({"body": json.dumps(payload)}, None)
    assert response["statusCode"] == 200
    assert isinstance(response["body"], dict)
    assert response["body"]["status"] == "matched"
    assert response["body"]["events"][0]["verified_by"][0]["source"] == "GDACS"


@pytest.mark.parametrize("phrase", ["yesterday", "this morning", "last night", "earlier today"])
def test_relative_range_matches_active_polygon_only_with_trusted_metadata(report, phrase):
    prefix = report["snippet"].split(", on ")[0]
    result = check(report, news_snippet=prefix + " " + phrase + ".", reference_at=dc._iso(report["now"]))
    assert result["status"] == "matched"
    assert result["extracted"]["occurred_at"] is None
    assert result["extracted"]["occurrence_time_range"] is not None
    assert result["extracted"]["reference_at"] == dc._iso(report["now"])
    assert result["extracted"]["published_at"] is None


def test_publication_is_kept_separate_from_relative_reference(report):
    prefix = report["snippet"].split(", on ")[0]
    body = {"news_snippet": prefix + " yesterday.", "timezone": report["zone"], "published_at": dc._iso(report["now"])}
    result = news.check_news(body, now=report["now"])
    assert result["reason"] == "missing_or_ambiguous_occurrence_time"
    assert result["extracted"]["reference_at"] is None
    report["geo"].assert_not_called()


def test_expired_report_time_never_queries_feed(report):
    prefix = report["snippet"].split(", on ")[0]
    result = check(report, news_snippet=prefix + " on " + dc._iso(report["now"] - timedelta(days=9)) + ".")
    assert result["reason"] == "outside_supported_time_window"
    report["geo"].assert_not_called()


def test_occurrence_after_publication_is_unresolved(report):
    prefix = report["snippet"].split(", on ")[0]
    result = check(
        report,
        news_snippet=prefix + " on " + dc._iso(report["now"] - timedelta(hours=1)) + ".",
        published_at=dc._iso(report["now"] - timedelta(hours=2)),
    )
    assert result["reason"] == "inconsistent_occurrence_time"
    report["geo"].assert_not_called()


@pytest.mark.parametrize("prefix", ["No ", "Officials denied that ", "If "])
def test_negation_and_conditional_area_reports_do_not_call_providers(report, prefix):
    result = check(report, news_snippet=prefix + report["snippet"])
    assert result["status"] == "unresolved"
    report["geo"].assert_not_called()


def test_conflicting_types_and_extra_clauses_do_not_confirm(report):
    result = check(report, news_snippet=report["snippet"] + " An earthquake was also reported.")
    assert result["reason"] == "unsupported_or_ambiguous_disaster_type"
    report["geo"].assert_not_called()


def test_flood_list_cannot_mislabel_a_wildfire_record(web):
    feed, now, point, snippet, zone, listing, area, event_id = SPECS["flood"]
    payload = json.loads((FIXTURES / listing).read_text())
    payload["features"][0]["properties"].update(eventtype="WF", episodealertlevel="Orange")
    with patch.object(feed_cache, "utcnow", return_value=now), patch.object(
        news.disaster_geocoding, "geocode_place", return_value=point
    ), web({feed.LIST_URL: json.dumps(payload).encode(), feed.GEOMETRY_URL: (FIXTURES / area).read_bytes()}):
        with pytest.raises(dc.DisasterCheckUnavailable):
            news.check_news({"news_snippet": snippet, "timezone": zone}, now=now)


def test_flood_geometry_cannot_belong_to_a_different_disaster_type(web):
    feed, now, point, snippet, zone, listing, area, event_id = SPECS["flood"]
    payload = json.loads((FIXTURES / listing).read_text())
    payload["features"][0]["properties"].update(episodealertlevel="Orange", iscurrent="true")
    geometry = json.loads((FIXTURES / area).read_text())
    for feature in geometry["features"]:
        feature["properties"]["eventtype"] = "WF"
    with patch.object(feed_cache, "utcnow", return_value=now), patch.object(
        news.disaster_geocoding, "geocode_place", return_value=point
    ), web({feed.LIST_URL: json.dumps(payload).encode(), feed.GEOMETRY_URL: json.dumps(geometry).encode()}):
        with pytest.raises(dc.DisasterCheckUnavailable):
            news.check_news({"news_snippet": snippet, "timezone": zone}, now=now)


@pytest.mark.parametrize("conjunction", ["and", "or"])
def test_ambiguous_location_names_do_not_select_first_place(report, conjunction):
    original = "Chennai, India" if report["kind"] == "flood" else "Los Angeles, California"
    result = check(report, news_snippet=report["snippet"].replace(original, original + " " + conjunction + " Tokyo"))
    assert result["reason"] == "missing_location_or_unsupported_wording"
    report["geo"].assert_not_called()
