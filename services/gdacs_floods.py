"""GDACS flood feed adapter for disaster_check - issue #191, part 2.

GDACS, the Global Disaster Alert and Coordination System, is run by the UN
(OCHA) and the European Commission's Joint Research Centre. Its flood alerts
come from GloFAS river forecasts. The API is public and takes no key.

GDACS publishes no magnitude for a flood, and the affected areas measured
while building this reach anywhere from 5 km to 567 km from the centre GDACS
gives, with no link to the alert level. No circle drawn from that centre would
be right, so each flood's zone is the affected area GDACS publishes for it,
reported as ``boundary_source: "authoritative"``.

Exposes the same four names as services/usgs_earthquakes.py.

The flood list is the same for every caller worldwide, so it is cached and
shared, and each flood's affected area is cached by flood and update.
"""
import http.client
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from services import area_simplification, deadline, feed_cache
from services.geometry import distance_km, farthest_km

SOURCE = "GDACS"
EVENT_TYPES = ("flood",)

LIST_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
GEOMETRY_URL = "https://www.gdacs.org/gdacsapi/api/polygons/getgeometry"
REPORT_URL = "https://www.gdacs.org/report.aspx"
TIMEOUT_SECONDS = 8
# The most floods GDACS returns in one page of results.
PAGE_SIZE = 100

# GDACS grades every flood Green, Orange or Red by expected humanitarian
# impact. Green, "low impact", was 98 of the 100 most recent floods, and the
# issue holds a false alert to be worse than silence, so only Orange and Red
# are reported. A first-pass value awaiting review - see the README.
ALERT_LEVELS = ("Orange", "Red")
SEVERITY = {"Green": "minor", "Orange": "severe", "Red": "extreme"}

# GDACS updates a running flood every one to nine days, and until the next
# update its end date is the date of the last one. The list is asked for
# from this much earlier than the window, so a flood that is still running
# is not dropped for an end date that has not caught up.
LOOKBACK_DAYS = 10

# Only floods whose centre is within this distance of the caller's circle
# have their affected area fetched. The farthest any affected area reached
# from its centre, across 24 floods measured in October 2026, was 567 km.
MAX_IMPACT_RADIUS_KM = 1000.0

# The value the issue's own flood example uses. Awaiting review.
VOLUNTEER_BAND_KM = 30

# GDACS publishes its flood list about once a day, so a list is reused for 15
# minutes, and for up to 6 hours while GDACS cannot be reached - marked stale,
# with the time GDACS actually answered. An affected area belongs to one
# update of one flood and never changes, so it is kept for a day, and an
# older copy is as good as a new one. First-pass values awaiting review.
LIST_FRESH_SECONDS = 15 * 60
LIST_STALE_SECONDS = 6 * 60 * 60
AREA_FRESH_SECONDS = 24 * 60 * 60
AREA_STALE_SECONDS = 7 * 24 * 60 * 60

# The shared list reaches back far enough for the longest window
# disaster_check accepts, and an hour more, so one list serves every caller
# whatever their window, and across midnight. The extra hour covers the
# seconds between a request reading the clock and the list being fetched,
# after USGS has answered: without it, a request made as midnight passed
# would find the list starting a day after its window needs, and fetch the
# list a second time. A window reaching further back is asked for on its own.
COVER_HOURS = 169

_LISTS = feed_cache.FeedCache(fresh_seconds=LIST_FRESH_SECONDS, stale_seconds=LIST_STALE_SECONDS, max_entries=1)
# The recorded India area, 205 KB as JSON, takes about 1.5 MB once read, so
# eight of that size take about 12 MB. Only Orange and Red floods near a
# caller are fetched: 2 of the 100 most recent floods were Orange.
_AREAS = feed_cache.FeedCache(fresh_seconds=AREA_FRESH_SECONDS, stale_seconds=AREA_STALE_SECONDS, max_entries=8)


class FeedError(Exception):
    """The feed could not be reached, or answered with something unusable."""


class FeedUnreachable(FeedError, feed_cache.Unreachable):
    """GDACS could not be reached: a network error, a timeout or an HTTP error."""


def fetch_events(latitude, longitude, search_radius_km, since):
    """Orange and Red floods running at any time since a moment, near a point.

    Raises FeedError when GDACS is unreachable or its answer cannot be read,
    including when a nearby flood's affected area cannot be fetched, or
    feed_cache.BackingOff in the minute after a failure with nothing cached
    to stand in. No floods is therefore a real answer: GDACS was asked and
    listed nothing.
    """
    listing = _LISTS.get("floods", _shared)
    from_date, floods = listing.value
    retrieved_at, stale = listing.fetched_at, listing.stale
    needed = _from_date(since)
    if needed < from_date:
        floods, retrieved_at, stale = _floods(needed), feed_cache.utcnow(), False

    events = []
    for flood in floods:
        if flood["alert_level"] not in ALERT_LEVELS:
            continue
        if not flood["running"] and flood["ended_at"] < since:
            continue
        if distance_km(latitude, longitude, flood["latitude"], flood["longitude"]) > search_radius_km:
            continue
        try:
            area = _AREAS.get((flood["event_id"], flood["episode_id"]), lambda: area_simplification.with_zone(_affected_area(flood)))
        except (KeyError, TypeError, ValueError, OverflowError) as e:
            raise FeedError(
                f"GDACS affected area of {_name(flood)} was not in the expected shape: {type(e).__name__}: {e}"
            ) from e
        # The event carries the list's retrieved_at, not the time its area was
        # fetched. That is harmless: an area belongs to one update of one
        # flood and never changes, so an area cached for days is still current.
        events.append(_event(flood, *area.value))
    return feed_cache.FeedAnswer(events, retrieved_at, stale)


def _shared():
    from_date = _from_date(feed_cache.utcnow() - timedelta(hours=COVER_HOURS))
    return from_date, _floods(from_date)


def _from_date(since):
    """The date GDACS is asked from for a window starting at ``since``.

    GDACS returns the floods whose end date is on or after it. Dates written
    this way sort as text.
    """
    return (since - timedelta(days=LOOKBACK_DAYS)).astimezone(timezone.utc).strftime("%Y-%m-%d")


def _floods(from_date):
    """Every flood GDACS lists from a date, read and checked, or FeedError."""
    listing = _get(LIST_URL, {
        "eventlist": "FL",
        "alertlevel": ";".join(ALERT_LEVELS),
        "fromDate": from_date,
        "pageSize": PAGE_SIZE,
        "pageNumber": 1,
        "caller": "saayam",
    }, "the flood list")
    if listing is None:
        return []
    try:
        features = _features(listing)
    except ValueError as e:
        raise FeedError(f"GDACS payload was not in the expected shape: {e}") from e
    if len(features) >= PAGE_SIZE:
        # A full page may have left floods on the next one, and a flood that
        # is not looked at cannot be reported.
        raise FeedError(f"GDACS returned a full page of {PAGE_SIZE}; the list may be incomplete")
    # The list is worldwide, so an error names the flood that failed.
    floods = []
    for feature in features:
        try:
            floods.append(_flood(feature))
        except (KeyError, TypeError, ValueError, OverflowError) as e:
            raise FeedError(
                f"GDACS flood {_listed_id(feature)} was not in the expected shape: {type(e).__name__}: {e}"
            ) from e
    return floods


def _listed_id(feature):
    """The event ID a listed feature gives itself, for an error message."""
    try:
        return repr(feature["properties"]["eventid"])
    except (KeyError, TypeError):
        return "with no ID"


def _name(flood):
    """A flood and its update, for an error message."""
    return f"flood {flood['event_id']} (update {flood['episode_id']})"


def _get(url, params, what):
    """The decoded JSON object, or None when GDACS answers 204 No Content.

    GDACS answers a search with nothing to report with an empty 204, not an
    empty list. None is reserved for that: any other answer has to be a JSON
    object, or a 200 whose body is a bare ``null`` would read as "nothing".
    ``what`` names the request in an error.
    """
    request = urllib.request.Request(
        f"{url}?{urllib.parse.urlencode(params)}",
        headers={"User-Agent": "saayam-disaster-check"},
    )
    try:
        status, body = deadline.read(request, TIMEOUT_SECONDS)
    except (OSError, http.client.HTTPException) as e:
        # GDACS reports its own overload as a 400, so every HTTP error counts.
        raise FeedUnreachable(f"GDACS request for {what} failed: {type(e).__name__}: {e}") from e
    if status == 204:
        return None
    try:
        payload = json.loads(body.decode("utf-8-sig"))
    except ValueError as e:
        raise FeedError(f"GDACS answer for {what} is not JSON: {e}") from e
    if not isinstance(payload, dict):
        raise FeedError(f"GDACS answered {what} with a JSON {type(payload).__name__}, not an object")
    return payload


def _features(payload):
    # Anything other than a list would iterate as "no floods".
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise ValueError("no list of features")
    return features


def _flood(feature):
    properties = feature["properties"]
    if properties["eventtype"] != "FL":
        raise ValueError("listed event is not a flood")
    longitude, latitude = feature["geometry"]["coordinates"][:2]
    # A flood's own alert level is the highest it has ever reached. The
    # episode's level is where it stands at the latest update, and that is
    # what an alert sent now is about: a flood that was Orange for a day and
    # Green for weeks after is not reported for those weeks.
    alert_level = properties["episodealertlevel"]
    if alert_level not in SEVERITY:
        raise ValueError(f"unknown alert level {alert_level!r}")
    running = properties["iscurrent"]
    if running not in ("true", "false"):
        raise ValueError(f"iscurrent is {running!r}")
    return {
        "event_id": _whole(properties["eventid"]),
        "episode_id": _whole(properties["episodeid"]),
        "alert_level": alert_level,
        "name": str(properties["name"]),
        "latitude": _real(latitude, -90, 90),
        "longitude": _real(longitude, -180, 180),
        "running": running == "true",
        "started_at": _utc(properties["fromdate"]),
        "ended_at": _utc(properties["todate"]),
    }


def _affected_area(flood):
    """The affected area GDACS publishes for one flood, as a MultiPolygon.

    The geometry is requested by ID rather than through the URL in the
    listing, and every feature in the answer must carry that ID: GDACS answers
    a request for an ID it does not know with another event's geometry.
    """
    payload = _get(GEOMETRY_URL, {
        "eventtype": "FL",
        "eventid": flood["event_id"],
        "episodeid": flood["episode_id"],
        "polygontype": "Affected",
    }, f"the affected area of {_name(flood)}")
    wanted = (flood["event_id"], flood["episode_id"])
    polygons = []
    for feature in _features(payload) if payload is not None else []:
        properties = feature["properties"]
        if properties["eventtype"] != "FL":
            raise ValueError("affected area is not for a flood")
        if (properties["eventid"], properties["episodeid"]) != wanted:
            raise ValueError(f"asked for flood {wanted}, answered for {(properties['eventid'], properties['episodeid'])}")
        if properties.get("Class") != "Poly_Affected":
            continue
        geometry = feature["geometry"]
        if geometry["type"] == "Polygon":
            polygons.append(geometry["coordinates"])
        elif geometry["type"] == "MultiPolygon":
            polygons.extend(geometry["coordinates"])
        else:
            raise ValueError(f"affected area is a {geometry['type']!r}")
    if not polygons:
        # Without the area there is no telling who is in the flood, and
        # leaving the flood out could tell someone in it that nothing is
        # happening.
        raise ValueError(f"no affected area published for flood {wanted}")
    area = []
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("an affected polygon has no rings")
        rings = []
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4:
                raise ValueError("an affected ring has fewer than four positions")
            rings.append([_position(position) for position in ring])
        area.append(rings)
    return {"type": "MultiPolygon", "coordinates": area}


def _position(position):
    """[longitude, latitude] as finite numbers, dropping anything after them.

    An altitude is not used, and passing one through unchecked could put a
    NaN into the response, which is not valid JSON.
    """
    if not isinstance(position, list) or len(position) < 2:
        raise ValueError(f"{position!r} is not a position")
    return [_real(position[0], -180, 180), _real(position[1], -90, 90)]


def _event(flood, area, zone):
    report = urllib.parse.urlencode({
        "eventid": flood["event_id"],
        "episodeid": flood["episode_id"],
        "eventtype": "FL",
    })
    return {
        "event_id": f"gdacs-FL-{flood['event_id']}",
        "event_type": "flood",
        "severity": SEVERITY[flood["alert_level"]],
        "headline": f"{flood['alert_level']} flood alert: {flood['name']}",
        "started_at": flood["started_at"],
        # Open while GDACS reports the flood as running: its end date is then
        # only the date of its latest update, and a client that read it as an
        # expiry would stop alerting about a flood that is still going.
        "expires_at": None if flood["running"] else flood["ended_at"],
        "latitude": flood["latitude"],
        "longitude": flood["longitude"],
        # The area decides who the flood reaches. The zone is what is sent:
        # a smaller copy that covers all of it - see area_simplification.
        "area": area,
        "zone": zone,
        # The centre-and-radius fallback has to cover the whole zone, which
        # can reach a little beyond the area.
        "radius_km": farthest_km(flood["latitude"], flood["longitude"], zone or area),
        "volunteer_band_km": VOLUNTEER_BAND_KM,
        # GDACS flood alerts are GloFAS forecasts, not observations.
        "confidence": "medium",
        "url": f"{REPORT_URL}?{report}",
    }


def _real(value, low, high):
    """A finite number within bounds, or ValueError.

    The JSON parser accepts NaN and Infinity, and a NaN coordinate would fail
    every comparison that places the flood.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"{value!r} is not a number between {low} and {high}")
    return float(value)


def _whole(value):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{value!r} is not an ID")
    return value


def _utc(text):
    if not isinstance(text, str):
        raise ValueError(f"{text!r} is not a date")
    moment = datetime.fromisoformat(text)
    # GDACS writes its times without a zone. They are UTC.
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)
