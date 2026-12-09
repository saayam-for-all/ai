"""Which events reach a location, and the zone drawn around each - issue #191.

``check_location`` is feed-neutral: it asks every adapter in ``FEEDS``, keeps
the events whose impact zone reaches the caller's circle, and draws the zone.
The feeds here are fakes, so these tests are about the selection and the
geometry rather than about USGS.

Two properties carry the safety argument of the whole service: a large event
whose epicentre is outside the caller's radius is still found, and a feed that
did not answer can never be reported as a feed that found nothing.
"""
from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest

from services import disaster_check as dc
from services.feed_cache import FeedAnswer

pytestmark = pytest.mark.unit

NOW = datetime(2026, 10, 1, 12, 0, 0, tzinfo=timezone.utc)


def _event(event_id="quake-1", latitude=0.0, longitude=0.0, radius_km=100.0,
           severity="extreme", confidence="high"):
    started_at = NOW - timedelta(hours=1)
    return {
        "event_id": event_id,
        "event_type": "earthquake",
        "severity": severity,
        "headline": f"M 7.0 - {event_id}",
        "started_at": started_at,
        "expires_at": started_at + timedelta(hours=72),
        "latitude": latitude,
        "longitude": longitude,
        "radius_km": radius_km,
        "volunteer_band_km": 50,
        "confidence": confidence,
        "url": f"https://feed.example/{event_id}",
    }


class _Feed:
    """A stand-in adapter: the four names FEEDS relies on, and a call log."""

    def __init__(self, events=(), raises=None, source="FEED", event_types=("earthquake",),
                 retrieved_at=NOW, stale=False):
        self.SOURCE = source
        self.EVENT_TYPES = event_types
        self.MAX_IMPACT_RADIUS_KM = 1000.0
        self.calls = []
        self._events, self._raises = list(events), raises
        self._retrieved_at, self._stale = retrieved_at, stale

    def fetch_events(self, latitude, longitude, search_radius_km, since):
        self.calls.append((latitude, longitude, search_radius_km, since))
        if self._raises:
            raise self._raises
        return FeedAnswer(self._events, self._retrieved_at, self._stale)


def _check(*feeds, latitude=0.0, longitude=0.0, radius_km=50.0, window_hours=72.0):
    with mock.patch.object(dc, "FEEDS", feeds):
        return dc.check_location(latitude, longitude, radius_km, window_hours, now=NOW)


# -------------------------------------------------------------------------
# Selection
# -------------------------------------------------------------------------

def test_a_location_inside_the_impact_zone_is_detected():
    result = _check(_Feed([_event(latitude=0.3)]))  # about 33 km away
    assert result["disaster_detected"] is True
    assert [e["event_id"] for e in result["events"]] == ["quake-1"]


def test_an_epicentre_beyond_the_callers_radius_still_reaches_them():
    """The false all-clear this service exists to avoid.

    The epicentre is about 111 km away and the caller asked about 50 km, but
    the zone is 100 km wide, so it overlaps the caller's circle.
    """
    result = _check(_Feed([_event(latitude=1.0, radius_km=100.0)]), radius_km=50.0)
    assert result["disaster_detected"] is True


def test_the_feed_is_searched_past_the_callers_radius():
    """Asking the feed only about the caller's circle would hide that event."""
    feed = _Feed()
    _check(feed, latitude=12.5, longitude=77.5, radius_km=50.0, window_hours=24.0)
    assert feed.calls == [(12.5, 77.5, 1050.0, NOW - timedelta(hours=24))]


def test_an_event_whose_zone_stops_short_is_not_detected():
    result = _check(_Feed([_event(latitude=2.0, radius_km=100.0)]), radius_km=50.0)  # ~222 km
    assert result["disaster_detected"] is False
    assert result["events"] == []
    assert result["confidence"] is None


def test_distance_is_measured_across_the_antimeridian():
    """Fiji sits on it: 179.9 and -179.9 are about 22 km apart, not a world."""
    result = _check(_Feed([_event(longitude=-179.9, radius_km=10.0)]), longitude=179.9)
    assert result["disaster_detected"] is True


def test_the_most_severe_event_comes_first():
    events = [
        _event("aftershock", radius_km=10.0, severity="moderate"),
        _event("mainshock", radius_km=250.0, severity="extreme"),
        _event("strong", radius_km=40.0, severity="severe"),
        _event("stronger", radius_km=90.0, severity="severe"),
    ]
    result = _check(_Feed(events))
    assert [e["event_id"] for e in result["events"]] == ["mainshock", "stronger", "strong", "aftershock"]


@pytest.mark.parametrize("mainshock,aftershock,expected", [
    ("high", "medium", "high"), ("medium", "high", "medium"), ("medium", "medium", "medium"),
])
def test_confidence_is_that_of_the_most_severe_event(mainshock, aftershock, expected):
    """A reviewed aftershock must not vouch for an unreviewed mainshock.

    The first event is the one a caller acts on. Grading the response by its
    best-attested event would report `high` over a headline nobody has
    reviewed.
    """
    events = [
        _event("aftershock", radius_km=10.0, severity="moderate", confidence=aftershock),
        _event("mainshock", radius_km=250.0, severity="extreme", confidence=mainshock),
    ]
    result = _check(_Feed(events))
    assert result["events"][0]["event_id"] == "mainshock"
    assert result["confidence"] == expected


# -------------------------------------------------------------------------
# What was actually consulted
# -------------------------------------------------------------------------

def test_a_negative_answer_says_what_it_covers():
    """`false` from an earthquake feed says nothing about floods."""
    result = _check(_Feed(source="USGS", event_types=("earthquake",)))
    assert result["disaster_detected"] is False
    assert result["sources_checked"] == [{
        "source": "USGS",
        "event_types": ["earthquake"],
        "status": "ok",
        "retrieved_at": "2026-10-01T12:00:00Z",
    }]


def test_no_feed_answering_is_an_error_not_an_all_clear():
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(_Feed(raises=RuntimeError("feed down")))


def test_a_bug_in_an_adapter_also_fails_closed():
    """Any exception from a feed is an unanswered question."""
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(_Feed(raises=KeyError("properties")))


def test_one_feed_down_does_not_hide_what_another_feed_found():
    """A detection stands on the feed that made it; the dead feed is named."""
    down = _Feed(raises=RuntimeError("feed down"), source="FLOODS", event_types=("flood",))
    up = _Feed([_event()], source="USGS")
    result = _check(down, up)
    assert result["disaster_detected"] is True
    assert [(s["source"], s["status"]) for s in result["sources_checked"]] == [
        ("FLOODS", "unavailable"), ("USGS", "ok"),
    ]
    assert "retrieved_at" not in result["sources_checked"][0]


def test_one_feed_down_is_never_a_negative_answer():
    """`false` needs every feed to have answered.

    With the flood feed down and the earthquake feed quiet, nobody has been
    asked about floods, so there is no `false` to give.
    """
    down = _Feed(raises=RuntimeError("feed down"), source="FLOODS", event_types=("flood",))
    quiet = _Feed(source="USGS")
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(down, quiet)
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(quiet, down)


def test_two_feeds_from_one_source_are_told_apart_by_event_type(capsys):
    """GDACS serves floods and wildfires as two feeds. With one of them down,
    the log and the error say which."""
    floods = _Feed(source="GDACS", event_types=("flood",))
    fires = _Feed(raises=RuntimeError("feed down"), source="GDACS", event_types=("wildfire",))
    with pytest.raises(dc.DisasterCheckUnavailable, match=r"^no current answer from: GDACS \(wildfire\)$"):
        _check(floods, fires)
    assert "disaster_check feed GDACS (wildfire) failed" in capsys.readouterr().out


def test_every_real_feed_has_what_the_check_relies_on():
    """The four names, an answer shared across every window a caller may ask
    for, and event types no other feed also answers for."""
    for feed in dc.FEEDS:
        assert isinstance(feed.SOURCE, str) and feed.SOURCE
        assert feed.EVENT_TYPES and all(isinstance(t, str) for t in feed.EVENT_TYPES)
        assert feed.MAX_IMPACT_RADIUS_KM > 0
        assert callable(feed.fetch_events)
        assert feed.COVER_HOURS >= dc.MAX_WINDOW_HOURS
    event_types = [t for feed in dc.FEEDS for t in feed.EVENT_TYPES]
    assert sorted(event_types) == ["earthquake", "flood", "wildfire"]


# -------------------------------------------------------------------------
# When each feed answered
# -------------------------------------------------------------------------

def test_each_feed_reports_when_it_actually_answered():
    """A cached answer is older than the request, and says so.

    Raised in the review of part 1: stamping every answer with the request
    time would make a cached one look current.
    """
    earlier = NOW - timedelta(minutes=12)
    result = _check(
        _Feed([_event("quake-1")], source="USGS"),
        _Feed(source="GDACS", event_types=("flood",), retrieved_at=earlier),
    )
    assert [(s["source"], s["retrieved_at"]) for s in result["sources_checked"]] == [
        ("USGS", "2026-10-01T12:00:00Z"), ("GDACS", "2026-10-01T11:48:00Z"),
    ]


def test_an_event_carries_the_time_its_own_feed_answered():
    earlier = NOW - timedelta(minutes=12)
    (event,) = _check(_Feed([_event("quake-1")], source="USGS", retrieved_at=earlier))["events"]
    assert event["verified_by"][0]["retrieved_at"] == "2026-10-01T11:48:00Z"


def test_a_stale_answer_never_backs_a_negative_answer():
    """Raised in the review of part 6. A feed that could not be reached,
    standing in with an older answer, may be missing an event it has
    published since - and a client that reads only `disaster_detected` would
    never see the `stale` beside it. So nothing found is a 502, not `false`."""
    earlier = NOW - timedelta(hours=2)
    with pytest.raises(dc.DisasterCheckUnavailable, match=r"^no current answer from: GDACS \(flood\)$"):
        _check(
            _Feed(source="USGS"),
            _Feed(source="GDACS", event_types=("flood",), retrieved_at=earlier, stale=True),
        )


def test_a_stale_answer_still_reports_what_it_lists():
    """What the older answer does list is still there, so it is reported,
    named as stale, with the time the feed gave it."""
    earlier = NOW - timedelta(hours=2)
    result = _check(
        _Feed(source="USGS"),
        _Feed([_event("flood-1")], source="GDACS", event_types=("flood",), retrieved_at=earlier, stale=True),
    )
    assert result["disaster_detected"] is True
    assert [e["event_id"] for e in result["events"]] == ["flood-1"]
    assert result["events"][0]["verified_by"][0]["retrieved_at"] == "2026-10-01T10:00:00Z"
    assert [(s["source"], s["status"], s["retrieved_at"]) for s in result["sources_checked"]] == [
        ("USGS", "ok", "2026-10-01T12:00:00Z"), ("GDACS", "stale", "2026-10-01T10:00:00Z"),
    ]


def test_another_feeds_detection_still_stands_beside_a_stale_one():
    result = _check(
        _Feed([_event("quake-1")], source="USGS"),
        _Feed(source="GDACS", event_types=("flood",), stale=True),
    )
    assert result["disaster_detected"] is True
    assert [(s["source"], s["status"]) for s in result["sources_checked"]] == [("USGS", "ok"), ("GDACS", "stale")]


def test_a_stale_answer_does_not_cover_for_a_feed_that_is_down():
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(
            _Feed(source="USGS", raises=RuntimeError("feed down")),
            _Feed(source="GDACS", event_types=("flood",), stale=True),
        )


# -------------------------------------------------------------------------
# Severity outside the shared scale
# -------------------------------------------------------------------------

def test_an_unknown_severity_takes_down_only_its_own_feed():
    """CAP's fifth value, "Unknown", is not on the scale events are ranked by.

    Passed through, it used to raise a KeyError in the sort and turn the whole
    request into a 500, earthquake findings included. Now the feed that sent
    it counts as unavailable and the others still answer.
    """
    careless = _Feed([_event("weather-1", severity="unknown")], source="ALERTS", event_types=("storm",))
    quakes = _Feed([_event("quake-1")], source="USGS")
    result = _check(careless, quakes)
    assert [e["event_id"] for e in result["events"]] == ["quake-1"]
    assert [(s["source"], s["status"]) for s in result["sources_checked"]] == [
        ("ALERTS", "unavailable"), ("USGS", "ok"),
    ]


def test_an_unknown_severity_far_away_still_counts_against_its_feed():
    """Checked on every event the feed returns, not only the ones that reach
    the caller, so a feed with an unmapped scale is caught on its first answer."""
    careless = _Feed([_event("weather-1", latitude=60.0, severity="unknown")], source="ALERTS")
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(careless)


@pytest.mark.parametrize("unusable", [
    _event("weather-7", latitude=60.0, severity="unknown"),
    {**_event("quake-9"), "radius_km": None},
])
def test_the_logged_error_names_the_event_that_could_not_be_used(capsys, unusable):
    """Raised in the review of part 6: one event anywhere can take a feed
    down for every caller, so the log has to lead to it."""
    careless = _Feed([_event("quake-1", latitude=60.0), unusable], source="ALERTS")
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(careless)
    assert f"disaster_check feed ALERTS (earthquake) failed: UnusableEvent: event {unusable['event_id']!r}: " in capsys.readouterr().out


def test_an_event_that_is_not_a_record_is_still_reported_as_unusable(capsys):
    with pytest.raises(dc.DisasterCheckUnavailable):
        _check(_Feed(["not an event"], source="ALERTS"))
    assert "disaster_check feed ALERTS (earthquake) failed: UnusableEvent: event None: " in capsys.readouterr().out


# -------------------------------------------------------------------------
# Events with a published area
# -------------------------------------------------------------------------

# A strip two degrees long and a tenth of a degree high along the equator.
STRIP = {"type": "MultiPolygon", "coordinates": [[[[0, 0], [2, 0], [2, 0.1], [0, 0.1], [0, 0]]]]}


def _flood(**overrides):
    return {**_event("flood-1", latitude=0.05, longitude=1.0, radius_km=111.3, severity="severe",
                     confidence="medium"), "area": STRIP, **overrides}


@pytest.mark.parametrize("latitude,longitude,radius_km,detected", [
    (0.05, 1.9, 1.0, True),      # inside the strip, 100 km from its centre
    (0.6, 1.0, 10.0, False),     # 56 km from the strip, though inside the covering circle
    (0.6, 1.0, 60.0, True),      # the same place, with a radius that reaches the strip
])
def test_an_event_with_a_published_area_is_judged_by_the_area(latitude, longitude, radius_km, detected):
    result = _check(_Feed([_flood()]), latitude=latitude, longitude=longitude, radius_km=radius_km)
    assert result["disaster_detected"] is detected


def test_a_published_area_is_rendered_as_it_was_published():
    (event,) = _check(_Feed([_flood()], source="GDACS"), latitude=0.05, longitude=1.0)["events"]
    assert event["impact_zone"] == STRIP
    assert event["boundary_source"] == "authoritative"
    assert event["impact_zone_fallback"] == {"center": [0.05, 1.0], "radius_km": 111.3}
    assert event["advisory"].endswith("The impact zone is the affected area published by GDACS.")


# The strip with a margin of 0.004 degrees, about 450 m, all round: what a
# smaller copy of it reaching up to 0.5 km beyond it could look like.
STRIP_COPY = {"type": "MultiPolygon", "coordinates": [[[
    [-0.004, -0.004], [2.004, -0.004], [2.004, 0.104], [-0.004, 0.104], [-0.004, -0.004],
]]]}


def test_a_published_area_is_sent_as_its_smaller_copy_when_there_is_one():
    (event,) = _check(_Feed([_flood(zone=STRIP_COPY)], source="GDACS"), latitude=0.05, longitude=1.0)["events"]
    assert event["impact_zone"] == STRIP_COPY
    assert event["boundary_source"] == "authoritative"
    assert event["advisory"].endswith(
        "The impact zone covers the affected area published by GDACS, "
        "drawn with fewer points, and reaches at most 0.5 km beyond it."
    )


def test_the_area_not_its_copy_decides_who_an_event_reaches():
    """The copy can reach up to 0.5 km beyond the area. Someone in that
    margin, here 330 m south of the strip, is not in the flood."""
    beside = _check(_Feed([_flood(zone=STRIP_COPY)]), latitude=-0.003, longitude=1.0, radius_km=0.1)
    assert beside["disaster_detected"] is False
    inside = _check(_Feed([_flood(zone=STRIP_COPY)]), latitude=0.001, longitude=1.0, radius_km=0.1)
    assert inside["disaster_detected"] is True


def test_an_area_the_check_cannot_read_takes_down_only_its_own_feed():
    broken = _Feed([_flood(area={"type": "Point", "coordinates": [1, 0]})], source="GDACS")
    quakes = _Feed([_event("quake-1")], source="USGS")
    result = _check(broken, quakes)
    assert [e["event_id"] for e in result["events"]] == ["quake-1"]
    assert result["sources_checked"][0]["status"] == "unavailable"


def test_earthquakes_and_floods_are_ranked_together():
    events = _check(
        _Feed([_flood()], source="GDACS"),
        _Feed([_event("quake-1", radius_km=100.0, severity="extreme")], source="USGS"),
        latitude=0.05, longitude=1.0,
    )["events"]
    assert [e["event_id"] for e in events] == ["quake-1", "flood-1"]


# -------------------------------------------------------------------------
# The rendered event
# -------------------------------------------------------------------------

def test_the_rendered_event_carries_its_evidence_and_its_zone():
    (event,) = _check(_Feed([_event(latitude=13.08, longitude=80.25, radius_km=18.04)], source="USGS"),
                      latitude=13.0, longitude=80.2)["events"]
    assert event["started_at"] == "2026-10-01T11:00:00Z"
    assert event["expires_at"] == "2026-10-04T11:00:00Z"
    assert event["boundary_source"] == "modelled"
    assert event["impact_zone_fallback"] == {"center": [13.08, 80.25], "radius_km": 18.0}
    assert event["verified_by"] == [{
        "source": "USGS",
        "url": "https://feed.example/quake-1",
        "retrieved_at": "2026-10-01T12:00:00Z",
    }]
    assert event["llm_cross_check"] is None
    assert event["volunteer_band_km"] == 50
    assert "modelled" in event["advisory"] and "18 km" in event["advisory"]


# -------------------------------------------------------------------------
# Geometry
# -------------------------------------------------------------------------

def test_one_degree_of_latitude_is_about_111_km():
    assert dc.distance_km(0, 0, 1, 0) == pytest.approx(111.195, abs=0.01)


def test_distance_to_the_same_point_is_zero():
    assert dc.distance_km(37.2256, 37.0143, 37.2256, 37.0143) == 0


def _signed_area(ring):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:])) / 2


ZONES = [
    (37.2256, 37.0143, 251.2),   # the recorded mainshock
    (-18.0, 179.5, 300.0),       # across the antimeridian
    (64.0, -150.0, 10.0),        # high latitude, small zone
    (0.0, 0.0, 1000.0),          # the largest zone the model produces
]


@pytest.mark.parametrize("latitude,longitude,radius_km", ZONES)
def test_the_zone_is_a_closed_counterclockwise_ring(latitude, longitude, radius_km):
    polygon = dc.circle_polygon(latitude, longitude, radius_km)
    (ring,) = polygon["coordinates"]

    assert polygon["type"] == "Polygon"
    assert len(ring) == 33 and ring[0] == ring[-1]
    # RFC 7946: an exterior ring is counterclockwise.
    assert _signed_area(ring) > 0


@pytest.mark.parametrize("latitude,longitude,radius_km", ZONES)
def test_the_zone_covers_the_whole_modelled_circle(latitude, longitude, radius_km):
    """Nobody the radius includes may fall outside the polygon.

    A ring drawn through 32 points on the circle cuts inside it between them,
    by about 5 km on the largest zone. The vertices sit just outside instead,
    so the closest the boundary comes to the centre - the middle of an edge -
    is the radius itself.
    """
    (ring,) = dc.circle_polygon(latitude, longitude, radius_km)["coordinates"]
    for (lon1, lat1), (lon2, lat2) in zip(ring, ring[1:]):
        vertex = dc.distance_km(latitude, longitude, lat1, lon1)
        midpoint = dc.distance_km(latitude, longitude, (lat1 + lat2) / 2, (lon1 + lon2) / 2)
        assert vertex == pytest.approx(radius_km * 1.0048, rel=0.002)
        assert radius_km * 0.998 <= midpoint <= radius_km * 1.006


@pytest.mark.parametrize("latitude,radius_km", [
    (87.1423389, 10 ** 2.5),   # an M8.0 here raised `math domain error` before the clamp
    (90.0, 251.2), (-90.0, 251.2), (89.9999999, 10.0), (88.0, 1000.0),
])
def test_a_zone_reaching_a_pole_still_returns_a_ring(latitude, radius_km):
    """Rounding at the pole must not turn a finding into a 500.

    When the edge of a zone lands on a pole the sine of the vertex latitude
    can come out one rounding step above 1, which `asin` refuses. The ring is
    not a valid polygon there - the fallback is the exact form - but the
    response has to be produced.
    """
    (ring,) = dc.circle_polygon(latitude, 10.0, radius_km)["coordinates"]
    assert len(ring) == 33
    assert all(-90 <= vertex_latitude <= 90 for _, vertex_latitude in ring)


def test_a_zone_across_the_antimeridian_does_not_jump_to_the_far_side():
    """Wrapping longitudes into +/-180 would draw the ring around the world."""
    (ring,) = dc.circle_polygon(-18.0, 179.5, 300.0)["coordinates"]
    assert max(abs(a[0] - b[0]) for a, b in zip(ring, ring[1:])) < 10
    assert max(longitude for longitude, _ in ring) > 180


# -------------------------------------------------------------------------
# Query validation
# -------------------------------------------------------------------------

def test_defaults_are_applied():
    assert dc.parse_query({"latitude": 37.7749, "longitude": -122.4194}) == {
        "latitude": 37.7749, "longitude": -122.4194, "radius_km": 50.0, "window_hours": 72.0,
    }


def test_numeric_strings_and_zero_coordinates_are_accepted():
    """0, 0 is a real place; a falsy check would reject it as missing."""
    assert dc.parse_query({"latitude": "0", "longitude": 0, "radius_km": "25", "window_hours": 6}) == {
        "latitude": 0.0, "longitude": 0.0, "radius_km": 25.0, "window_hours": 6.0,
    }


@pytest.mark.parametrize("body,message", [
    ({}, "latitude and longitude are required"),
    ({"latitude": 10}, "latitude and longitude are required"),
    ({"latitude": "", "longitude": 10}, "latitude and longitude are required"),
    ({"latitude": "north", "longitude": 10}, "latitude must be a number"),
    ({"latitude": True, "longitude": 10}, "latitude must be a number"),
    ({"latitude": [10], "longitude": 10}, "latitude must be a number"),
    ({"latitude": 90.1, "longitude": 10}, "latitude must be between -90 and 90"),
    ({"latitude": 10, "longitude": -180.5}, "longitude must be between -180 and 180"),
    ({"latitude": "nan", "longitude": 10}, "latitude must be between -90 and 90"),
    ({"latitude": 10, "longitude": "inf"}, "longitude must be between -180 and 180"),
    ({"latitude": 10, "longitude": 10, "radius_km": 0}, "radius_km must be greater than 0 and at most 500"),
    ({"latitude": 10, "longitude": 10, "radius_km": -5}, "radius_km must be greater than 0 and at most 500"),
    ({"latitude": 10, "longitude": 10, "radius_km": 501}, "radius_km must be greater than 0 and at most 500"),
    ({"latitude": 10, "longitude": 10, "window_hours": 169}, "window_hours must be between 1 and 168"),
    ({"latitude": 10, "longitude": 10, "window_hours": "soon"}, "window_hours must be a number"),
    # A window shorter than the feed takes to publish can only ever say no.
    ({"latitude": 10, "longitude": 10, "window_hours": 0.0001}, "window_hours must be between 1 and 168"),
    ({"latitude": 10, "longitude": 10, "window_hours": 0}, "window_hours must be between 1 and 168"),
    # Too large for a float: out of range, not a crash.
    ({"latitude": 10 ** 400, "longitude": 10}, "latitude must be between -90 and 90"),
    ({"latitude": 10, "longitude": 10, "radius_km": 10 ** 400}, "radius_km must be greater than 0 and at most 500"),
])
def test_an_unusable_query_is_refused_with_a_reason(body, message):
    with pytest.raises(dc.InvalidQuery, match=message):
        dc.parse_query(body)


# -------------------------------------------------------------------------
# The "Is Calamity" answer for the Request service (part 11)
# -------------------------------------------------------------------------

def _claimed_flood(event_id="flood-1", **changes):
    return {**_event(event_id, **changes), "event_type": "flood", "headline": f"Flood {event_id}"}


def _quakes_and_floods(quakes=(), floods=(), floods_raise=None, floods_stale=False):
    return (
        _Feed(quakes, source="USGS"),
        _Feed(floods, raises=floods_raise, source="GDACS", event_types=("flood",), stale=floods_stale),
    )


def _calamity(*feeds, calamity_type=None):
    with mock.patch.object(dc, "FEEDS", feeds):
        result = dc.check_location(0.0, 0.0, 50.0, 72.0, now=NOW, calamity_type=calamity_type)
    return result, result["calamity_check"]


def test_without_a_type_any_event_found_confirms_the_calamity():
    result, check = _calamity(*_quakes_and_floods(quakes=[_event("big"), _event("small", radius_km=60.0)]))
    assert check == {"result": "confirmed", "reason": "event_found", "calamity_type": None, "matched_event_id": "big"}
    assert result["disaster_detected"] is True


def test_without_a_type_a_quiet_location_is_unverified_not_fake():
    result, check = _calamity(*_quakes_and_floods())
    assert check == {"result": "unverified", "reason": "no_event_found", "calamity_type": None, "matched_event_id": None}
    assert result["disaster_detected"] is False


def test_the_claimed_type_is_matched_even_behind_a_more_severe_event():
    feeds = _quakes_and_floods(quakes=[_event("quake", severity="extreme")], floods=[_claimed_flood(severity="moderate")])
    result, check = _calamity(*feeds, calamity_type="flood")
    assert (check["result"], check["matched_event_id"]) == ("confirmed", "flood-1")
    assert [e["event_id"] for e in result["events"]] == ["quake", "flood-1"], "the order is unchanged"


def test_a_different_event_is_reported_but_does_not_confirm_the_claim():
    result, check = _calamity(*_quakes_and_floods(quakes=[_event("quake")]), calamity_type="flood")
    assert (check["result"], check["reason"], check["matched_event_id"]) == ("unverified", "other_event_found", None)
    assert result["disaster_detected"] is True
    assert [e["event_id"] for e in result["events"]] == ["quake"]


def test_a_claimed_type_whose_feed_did_not_answer_is_unavailable_not_unverified():
    feeds = _quakes_and_floods(quakes=[_event("quake")], floods_raise=TimeoutError("slow"))
    result, check = _calamity(*feeds, calamity_type="flood")
    assert (check["result"], check["reason"]) == ("unavailable", "feed_unavailable")
    assert result["disaster_detected"] is True


def test_a_claimed_type_resting_on_an_earlier_answer_is_unavailable():
    """The list standing in may be missing a flood raised since it was fetched."""
    feeds = _quakes_and_floods(quakes=[_event("quake")], floods_stale=True)
    _, check = _calamity(*feeds, calamity_type="flood")
    assert (check["result"], check["reason"]) == ("unavailable", "feed_unavailable")


def test_an_event_on_an_earlier_answer_still_confirms():
    """A detection stands on the feed that made it, as everywhere else."""
    _, check = _calamity(*_quakes_and_floods(floods=[_claimed_flood()], floods_stale=True), calamity_type="flood")
    assert (check["result"], check["matched_event_id"]) == ("confirmed", "flood-1")


def test_another_feed_being_down_does_not_stop_a_confirmation():
    feeds = _quakes_and_floods(quakes=[_event("quake")], floods_raise=TimeoutError("slow"))
    _, check = _calamity(*feeds, calamity_type="earthquake")
    assert (check["result"], check["matched_event_id"]) == ("confirmed", "quake")


@pytest.mark.parametrize("found", [[], [_event("quake")]])
def test_a_type_no_feed_covers_is_unverified_not_an_error(found):
    _, check = _calamity(*_quakes_and_floods(quakes=found), calamity_type="hurricane")
    assert check == {"result": "unverified", "reason": "type_not_covered", "calamity_type": "hurricane",
                     "matched_event_id": None}


def test_a_type_no_feed_covers_does_not_turn_an_outage_into_an_answer():
    """The fail-closed rule is not narrowed by type: nothing found with a feed
    down is still the 502, whatever the caller said happened."""
    with pytest.raises(dc.DisasterCheckUnavailable):
        _calamity(*_quakes_and_floods(floods_raise=TimeoutError("slow")), calamity_type="hurricane")


@pytest.mark.parametrize("given,expected", [
    ("flood", "flood"), ("Flooding", "flood"), ("  FLASH-flood ", "flood"), ("floods", "flood"),
    ("Earthquake", "earthquake"), ("quake", "earthquake"),
    ("wildfire", "wildfire"), ("forest_fire", "wildfire"), ("Bush  Fire", "wildfire"), ("Bush fires", "wildfire"), ("quakes", "earthquake"),
    # Not a wildfire: a building fire is in no feed, so it stays as given.
    ("fire", "fire"), ("Cyclone", "cyclone"),
])
def test_the_claimed_type_is_read_into_a_feeds_event_type(given, expected):
    query = dc.parse_query({"latitude": 1, "longitude": 2, "calamity_type": given})
    assert query["calamity_type"] == expected


@pytest.mark.parametrize("given", [None, "", "   "])
def test_no_claimed_type_leaves_the_query_as_it_was(given):
    assert "calamity_type" not in dc.parse_query({"latitude": 1, "longitude": 2, "calamity_type": given})


@pytest.mark.parametrize("given,message", [
    (5, "calamity_type must be a string"),
    (True, "calamity_type must be a string"),
    (["flood"], "calamity_type must be a string"),
    ("x" * 65, "calamity_type must be at most 64 characters"),
])
def test_an_unusable_claimed_type_is_refused(given, message):
    with pytest.raises(dc.InvalidQuery, match=message):
        dc.parse_query({"latitude": 1, "longitude": 2, "calamity_type": given})
