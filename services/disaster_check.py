"""Disaster check: is a natural disaster affecting a location? - issue #191.

Authoritative feeds decide. Nothing in this module asks a model anything: an
event exists here only because a feed in ``FEEDS`` listed it, and every event
carries that feed in ``verified_by``.

``calamity_check`` (part 11) turns the answer into the one word the Request
service needs for an "Is Calamity" request. It reads only what the feeds
returned, so a model can never make a report confirmed.

This is the coordinate half of the service. News extraction/matching lives in
disaster_news and optional corroboration in disaster_cross_check.
"""
import math
from datetime import timedelta, timezone

from services import feed_cache, gdacs_floods, gdacs_wildfires, usgs_earthquakes
from services.area_simplification import TOLERANCE_KM
from services.geometry import circle_polygon, distance_km, distance_to_area_km

# One adapter per authoritative feed. See services/usgs_earthquakes.py for the
# four names an adapter has to expose. Two feeds can come from one source, as
# GDACS's floods and wildfires do; they are told apart by their event types.
FEEDS = (usgs_earthquakes, gdacs_floods, gdacs_wildfires)

DEFAULT_RADIUS_KM = 50.0
MAX_RADIUS_KM = 500.0
DEFAULT_WINDOW_HOURS = 72.0
# A feed takes minutes to publish an event, so a window much shorter than
# this could only ever answer "nothing".
MIN_WINDOW_HOURS = 1.0
MAX_WINDOW_HOURS = 168.0

_SEVERITY_RANK = {"minor": 0, "moderate": 1, "severe": 2, "extreme": 3}

# Part 11: the names a caller may give for the calamity it was told about,
# mapped to the event types the feeds report. "fire" alone is left out on
# purpose: a building fire is not a wildfire, and no feed lists one.
CALAMITY_TYPES = {
    "earthquake": "earthquake",
    "earthquakes": "earthquake",
    "quake": "earthquake",
    "quakes": "earthquake",
    "flood": "flood",
    "floods": "flood",
    "flooding": "flood",
    "flash flood": "flood",
    "flash floods": "flood",
    "wildfire": "wildfire",
    "wildfires": "wildfire",
    "forest fire": "wildfire",
    "forest fires": "wildfire",
    "bushfire": "wildfire",
    "bushfires": "wildfire",
    "bush fire": "wildfire",
    "bush fires": "wildfire",
}
MAX_CALAMITY_TYPE_LENGTH = 64


class InvalidQuery(ValueError):
    """The caller's parameters cannot be used. The message is safe to return."""


class DisasterCheckUnavailable(Exception):
    """A feed did not answer, so there is no negative finding to report."""


def parse_query(body):
    """Validate a coordinate query and apply the defaults."""
    if body.get("latitude") in (None, "") or body.get("longitude") in (None, ""):
        raise InvalidQuery("latitude and longitude are required")
    query = {
        "latitude": _number(body, "latitude", -90, 90),
        "longitude": _number(body, "longitude", -180, 180),
        "radius_km": _number(body, "radius_km", 0, MAX_RADIUS_KM, DEFAULT_RADIUS_KM, above_low=True),
        "window_hours": _number(body, "window_hours", MIN_WINDOW_HOURS, MAX_WINDOW_HOURS, DEFAULT_WINDOW_HOURS),
    }
    calamity_type = _calamity_type(body.get("calamity_type"))
    if calamity_type:
        query["calamity_type"] = calamity_type
    return query


def _calamity_type(value):
    """The calamity a caller was told about, as a feed's event type if one covers it.

    Optional. A type no feed covers is kept, normalised, so the answer can say
    it was not covered; it is never an error, because the Request service
    passes on whatever its user picked.
    """
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise InvalidQuery("calamity_type must be a string")
    name = " ".join(value.replace("_", " ").replace("-", " ").lower().split())
    if len(name) > MAX_CALAMITY_TYPE_LENGTH:
        raise InvalidQuery(f"calamity_type must be at most {MAX_CALAMITY_TYPE_LENGTH} characters")
    return CALAMITY_TYPES.get(name, name) or None


def _number(body, key, low, high, default=None, above_low=False):
    value = body.get(key)
    if value in (None, ""):
        value = default
    # bool is an int in Python, and True must not be read as a latitude of 1.
    if isinstance(value, bool):
        raise InvalidQuery(f"{key} must be a number")
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise InvalidQuery(f"{key} must be a number") from None
    except OverflowError:
        # An integer too large for a float is out of range, not unreadable.
        value = math.inf
    # NaN fails every comparison, so it is caught by the range check too.
    if not (low <= value <= high) or (above_low and value == low):
        bounds = f"greater than {low:g} and at most {high:g}" if above_low else f"between {low:g} and {high:g}"
        raise InvalidQuery(f"{key} must be {bounds}")
    return value


def check_location(latitude, longitude, radius_km, window_hours, now=None, calamity_type=None):
    """Events whose impact zone reaches the circle around a point.

    A detection stands on the feed that made it, even on an earlier answer
    standing in while the feed cannot be reached. A negative answer needs
    every feed to have answered now: if any did not, or only an earlier
    answer stood in for it, and nothing was found, this raises
    DisasterCheckUnavailable rather than hand the caller
    ``disaster_detected: false`` for an event type nobody was asked about.
    """
    now = now or feed_cache.utcnow()
    since = now - timedelta(hours=window_hours)

    events = []
    sources_checked = []
    for feed in FEEDS:
        # A large event far away can still cover the caller, so the feed is
        # asked about a wider circle than the caller's and the events are
        # narrowed below, once each one's own zone is known.
        search_radius_km = radius_km + feed.MAX_IMPACT_RADIUS_KM
        source = {"source": feed.SOURCE, "event_types": list(feed.EVENT_TYPES)}
        try:
            answer = feed.fetch_events(latitude, longitude, search_radius_km, since)
            # Checked and matched inside the guard, so an event this module
            # cannot use takes down its own feed rather than the whole request.
            reached = _reached(answer.events, latitude, longitude, radius_km)
            # When the feed actually answered, which for a cached answer is
            # earlier than this request. A stale answer is one used because
            # the feed could not be reached: what it lists is reported, but it
            # may be missing an event published since, so it backs no `false`.
            retrieved_at = _iso(answer.retrieved_at)
        except Exception as e:
            # Fail closed: anything a feed raises, including a bug in its
            # adapter, is an unanswered question rather than an empty answer.
            print(f"ERROR: disaster_check feed {_label(source)} failed: {type(e).__name__}: {e}")
            sources_checked.append({**source, "status": "unavailable"})
            continue
        status = "stale" if answer.stale else "ok"
        sources_checked.append({**source, "status": status, "retrieved_at": retrieved_at})
        events += [(event, feed.SOURCE, retrieved_at) for event in reached]

    # Raised in the review of part 6: a client that reads only
    # disaster_detected never sees a stale status, so a stale answer must not
    # stand behind a `false`.
    not_current = [_label(source) for source in sources_checked if source["status"] != "ok"]
    if not_current and not events:
        raise DisasterCheckUnavailable(f"no current answer from: {', '.join(not_current)}")

    events.sort(
        key=lambda found: (_SEVERITY_RANK[found[0]["severity"]], found[0]["radius_km"]),
        reverse=True,
    )
    return {
        "disaster_detected": bool(events),
        # The grade of the first event, the one a caller acts on - not the
        # best grade in the list, or a reviewed aftershock would vouch for an
        # unreviewed mainshock. With nothing detected there is nothing to
        # grade; sources_checked says what the negative answer covers.
        "confidence": events[0][0]["confidence"] if events else None,
        "events": [_render(event, source, retrieved_at) for event, source, retrieved_at in events],
        "sources_checked": sources_checked,
        "calamity_check": _calamity_check(calamity_type, [event for event, _, _ in events], sources_checked),
    }


def _calamity_check(calamity_type, events, sources_checked):
    """Part 11: the one-word answer the Request service acts on.

    ``confirmed`` needs an event a feed listed, of the claimed type if one
    was given. ``unverified`` is reached only where ``false`` would be: every
    feed for the claimed type answered now. It means "could not confirm",
    never "fake". When the claimed type's feed did not answer now,
    ``unavailable`` - the body of a 200 can say so when other events were
    found; with nothing found at all the request is already a 502.
    """
    covered = {event_type for feed in FEEDS for event_type in feed.EVENT_TYPES}
    matching = [event for event in events if calamity_type in (None, event["event_type"])]
    if matching:
        result, reason = "confirmed", "event_found"
    elif calamity_type is not None and calamity_type not in covered:
        result, reason = "unverified", "type_not_covered"
    elif calamity_type is not None and any(
        source["status"] != "ok" for source in sources_checked if calamity_type in source["event_types"]
    ):
        result, reason = "unavailable", "feed_unavailable"
    elif events:
        result, reason = "unverified", "other_event_found"
    else:
        result, reason = "unverified", "no_event_found"
    return {
        "result": result,
        "reason": reason,
        "calamity_type": calamity_type,
        "matched_event_id": matching[0]["event_id"] if matching else None,
    }


def _label(source):
    """A feed's name for logs, such as "GDACS (wildfire)"."""
    return f"{source['source']} ({', '.join(source['event_types'])})"


class UnusableEvent(ValueError):
    """A feed returned an event this module cannot rank or place."""


def _reached(events, latitude, longitude, radius_km):
    """The events whose zone reaches the caller.

    Every event is checked, not only those nearby. One that cannot be used
    fails, named by its ID, so that a feed failing for every caller can be
    traced to the record that caused it.
    """
    reached = []
    for event in events:
        try:
            _require_known_severity(event)
            if _reaches(event, latitude, longitude, radius_km):
                reached.append(event)
        except Exception as e:
            event_id = event.get("event_id") if isinstance(event, dict) else None
            raise UnusableEvent(f"event {event_id!r}: {type(e).__name__}: {e}") from e
    return reached


def _require_known_severity(event):
    """Adapters map their feed's own scale onto the four values ranked here.

    A fifth value, such as CAP's "Unknown", means the feed has not been read
    properly yet. It fails here, as that feed being unavailable, rather than
    in the sort as a 500 that takes every other feed's findings with it.
    """
    if event["severity"] not in _SEVERITY_RANK:
        raise ValueError(f"severity {event['severity']!r} is not one of {sorted(_SEVERITY_RANK)}")


def _reaches(event, latitude, longitude, radius_km):
    """Whether an event's impact zone comes within radius_km of the point.

    An event with an ``area`` - a boundary the feed itself publishes - is
    judged by that boundary. Any other is a modelled circle around a centre.
    """
    if event.get("area"):
        return distance_to_area_km(latitude, longitude, event["area"]) <= radius_km
    return distance_km(latitude, longitude, event["latitude"], event["longitude"]) <= radius_km + event["radius_km"]


def _render(event, source, retrieved_at):
    area = event.get("area")
    # Around a published area the fallback circle must cover all of it, so its
    # radius is rounded up rather than to the nearest 100 m.
    radius_km = math.ceil(event["radius_km"] * 10) / 10 if area else round(event["radius_km"], 1)
    zone = event.get("zone")
    if zone:
        advisory = (
            f"The impact zone covers the affected area published by {source}, "
            f"drawn with fewer points, and reaches at most {TOLERANCE_KM:g} km beyond it."
        )
    elif area:
        advisory = f"The impact zone is the affected area published by {source}."
    else:
        advisory = (
            f"The impact zone is a modelled circle of about {radius_km:g} km, "
            "not an observed boundary."
        )
    return {
        "event_id": event["event_id"],
        "event_type": event["event_type"],
        "severity": event["severity"],
        "headline": event["headline"],
        "started_at": _iso(event["started_at"]),
        "expires_at": _iso(event["expires_at"]) if event["expires_at"] else None,
        # A published area is judged in full by _reaches, but sent as its
        # smaller copy when there is one: it covers the whole area.
        "impact_zone": zone or area or circle_polygon(event["latitude"], event["longitude"], event["radius_km"]),
        # [latitude, longitude], as in the issue's contract - the opposite
        # order to the GeoJSON positions in impact_zone. Around a published
        # area, the adapter sizes this circle to cover all of it.
        "impact_zone_fallback": {
            "center": [event["latitude"], event["longitude"]],
            "radius_km": radius_km,
        },
        "boundary_source": "authoritative" if area else "modelled",
        "verified_by": [{"source": source, "url": event["url"], "retrieved_at": retrieved_at}],
        # No model runs on the coordinate path, so there is nothing to report.
        "llm_cross_check": None,
        "volunteer_band_km": event["volunteer_band_km"],
        "advisory": f"{event['headline']}, reported by {source}. {advisory}",
    }


def _iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
