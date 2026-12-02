"""Deterministic occurrence ranges, explicit caller timezone and reference clock."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from unittest.mock import patch

import pytest
from services import disaster_news as news, disaster_check as dc

pytestmark = pytest.mark.unit
NOW = datetime(2026, 11, 6, 15, tzinfo=timezone.utc)
BASE = "A severe flood affected Chennai, India"


@pytest.mark.parametrize(
    "phrase,start,end",
    [
        ("yesterday", "2026-11-05T00:00:00Z", "2026-11-06T00:00:00Z"),
        ("this morning", "2026-11-06T00:00:00Z", "2026-11-06T12:00:00Z"),
        ("last night", "2026-11-05T18:00:00Z", "2026-11-06T06:00:00Z"),
        ("earlier today", "2026-11-06T00:00:00Z", "2026-11-06T15:00:00Z"),
        ("Yesterday", "2026-11-05T00:00:00Z", "2026-11-06T00:00:00Z"),
        ("today", "2026-11-06T00:00:00Z", "2026-11-06T15:00:00Z"),
        ("two days ago", "2026-11-04T00:00:00Z", "2026-11-05T00:00:00Z"),
    ],
)
def test_relative_phrase_produces_uncertainty_range_not_invented_instant(phrase, start, end):
    extracted = news.extract_report(BASE + " " + phrase + ".", zone=ZoneInfo("UTC"), reference=NOW)
    assert extracted["reported_location"] == "Chennai, India"
    assert extracted["occurred_at"] is None
    assert extracted["time_text"] == phrase
    assert extracted["occurrence_time_range"] == {"start": start, "end": end, "end_exclusive": True, "timezone": "UTC"}


def test_ongoing_morning_is_capped_at_reference_and_not_wall_clock():
    reference = datetime(2026, 11, 6, 8, tzinfo=timezone.utc)
    report = news.extract_report(BASE + " this morning.", zone=ZoneInfo("UTC"), reference=reference)
    assert report["occurrence_time_range"]["end"] == "2026-11-06T08:00:00Z"


def test_last_night_is_capped_when_reference_is_before_dawn():
    reference = datetime(2026, 11, 6, 3, tzinfo=timezone.utc)
    report = news.extract_report(BASE + " last night.", zone=ZoneInfo("UTC"), reference=reference)
    assert report["occurrence_time_range"]["end"] == "2026-11-06T03:00:00Z"


def test_yesterday_uses_local_calendar_and_preserves_25_hour_dst_day():
    reference = datetime(2026, 11, 2, 20, tzinfo=timezone.utc)
    report = news.extract_report(BASE + " yesterday.", zone=ZoneInfo("America/Los_Angeles"), reference=reference)
    assert report["occurrence_time_range"]["start"] == "2026-11-01T07:00:00Z"
    assert report["occurrence_time_range"]["end"] == "2026-11-02T08:00:00Z"


def test_calendar_date_preserves_23_hour_dst_day():
    report = news.extract_report(BASE + " on March 8, 2026.", zone=ZoneInfo("America/Los_Angeles"))
    assert report["occurrence_time_range"]["start"] == "2026-03-08T08:00:00Z"
    assert report["occurrence_time_range"]["end"] == "2026-03-09T07:00:00Z"


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"published_at": "2026-11-06T10:00:00Z"},
        {"reference_at": "2026-11-06T10:00:00Z"},
        {"timezone": "Asia/Kolkata"},
    ],
)
def test_relative_times_require_both_reference_and_timezone(extra):
    with patch.object(news.disaster_geocoding, "geocode_place") as geo:
        result = news.check_news({"news_snippet": BASE + " yesterday.", **extra}, now=NOW)
    assert result["reason"] == "missing_or_ambiguous_occurrence_time"
    geo.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("reference_at", None),
        ("reference_at", False),
        ("reference_at", "2026-11-06"),
        ("reference_at", "2026-11-06T10:00:00"),
        ("reference_at", "2026-11-07T00:00:00Z"),
        ("timezone", None),
        ("timezone", False),
        ("timezone", ""),
        ("timezone", "Not/A_Zone"),
        ("timezone", "/etc/passwd"),
        ("published_at", "9999-12-31T23:59:59-23:00"),
    ],
)
def test_invalid_or_future_reference_and_invalid_timezone_are_400_errors(field, value):
    with patch.object(news.disaster_geocoding, "geocode_place") as geo:
        with pytest.raises(dc.InvalidQuery):
            news.check_news({"news_snippet": BASE + " yesterday.", field: value}, now=NOW)
    geo.assert_not_called()


def test_quake_range_requires_authoritative_match_not_invented_instant():
    from services import feed_cache

    with patch.object(
        news.disaster_geocoding, "geocode_place", return_value={"latitude": 35.68, "longitude": 139.69}
    ) as geo, patch.object(feed_cache, "utcnow", return_value=NOW), patch.object(
        news.usgs_earthquakes, "fetch_events", return_value=feed_cache.FeedAnswer([], NOW, False)
    ):
        result = news.check_news(
            {
                "news_snippet": "A magnitude 6.5 earthquake struck near Tokyo, Japan last night.",
                "reference_at": "2026-11-06T15:00:00Z",
                "timezone": "Asia/Tokyo",
            },
            now=NOW,
        )
    assert result["reason"] == "no_authoritative_match"
    assert result["disaster_detected"] is None
    assert result["extracted"]["occurred_at"] is None
    assert result["extracted"]["occurrence_time_range"] is not None
    geo.assert_called_once()


@pytest.mark.parametrize(
    "snippet,place,kind",
    [
        ("A severe flood affected Chennai, India, on November 5, 2026.", "Chennai, India", "flood"),
        (
            "A wildfire was reported near Los Angeles, California, on November 6, 2026.",
            "Los Angeles, California",
            "wildfire",
        ),
    ],
)
def test_requested_examples_extract_date_location_and_type(snippet, place, kind):
    report = news.extract_report(snippet, zone=ZoneInfo("UTC"))
    assert report["reported_location"] == place
    assert report["event_type"] == kind
    assert report["occurrence_time_range"] is not None
    assert report["occurred_at"] is None


def test_extreme_old_reference_is_unresolved_without_datetime_overflow():
    with patch.object(news.disaster_geocoding, "geocode_place") as geo:
        result = news.check_news(
            {"news_snippet": BASE + " yesterday.", "reference_at": "0001-01-01T00:00:00Z", "timezone": "UTC"}, now=NOW
        )
    assert result["status"] == "unresolved"
    geo.assert_not_called()
