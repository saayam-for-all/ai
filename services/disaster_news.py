"""Conservative news extraction and matching to USGS/GDACS evidence.

One supported report, one unambiguous place and one authoritative record are
required. Publication metadata never supplies an occurrence time. No LLM runs.
"""

import re
from datetime import datetime, timedelta, timezone
from datetime import datetime as _datetime_type
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from services import (
    disaster_check as dc,
    disaster_geocoding,
    feed_cache,
    gdacs_floods,
    gdacs_wildfires,
    geometry,
    usgs_earthquakes,
)

MAX_SNIPPET_LENGTH = 2000
MATCH_DISTANCE_KM = 50.0
MATCH_TIME = timedelta(minutes=15)
MAGNITUDE_TOLERANCE = 0.3
_CLOCK = r"(?:[01]\d|2[0-3]):[0-5]\d"
_TIMESTAMP = r"\d{4}-\d{2}-\d{2}T" + _CLOCK + r"(?::[0-5]\d)?(?:Z|[+-]" + _CLOCK + r")"
_MONTHS = {
    name: i
    for i, name in enumerate(
        (
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ),
        1,
    )
}
_DATE = r"(?:\d{4}-\d{2}-\d{2}|(?:" + "|".join(_MONTHS) + r") \d{1,2}, \d{4})"
_RELATIVE = r"(?:two days ago|earlier today|this morning|last night|yesterday|today)"
_SUFFIX = (
    r"(?P<place>[^.;!?\n]+?)(?:,?\s+(?:on|at)\s+(?P<time>"
    + _TIMESTAMP
    + "|"
    + _DATE
    + r")|\s+(?P<relative>"
    + _RELATIVE
    + r"))?\.?"
)
_REPORT = re.compile(
    r"(?:A\s+)?(?:magnitude\s+|M\s*)(?P<magnitude>\d+(?:\.\d+)?)\s+"
    r"earthquake\s+(?:struck|hit|occurred)\s+(?:near|in)\s+" + _SUFFIX,
    re.IGNORECASE,
)
_AREA_REPORT = re.compile(
    r"(?:A\s+)?(?:(?P<severity>minor|moderate|severe|extreme)\s+)?(?:flood(?:ing)?|wildfire|forest fire)\s+"
    r"(?:(?:affected|struck|hit)\s+(?:(?:near|in)\s+)?|(?:was reported|spread)\s+(?:near|in)\s+)" + _SUFFIX,
    re.IGNORECASE,
)
_TYPES = {
    "earthquake": r"\b(?:earthquakes?|quakes?)\b",
    "flood": r"\bflood(?:s|ing)?\b",
    "wildfire": r"\b(?:wildfires?|forest fires?)\b",
    "tsunami": r"\btsunamis?\b",
    "hurricane": r"\b(?:hurricanes?|cyclones?|typhoons?)\b",
    "tornado": r"\btornado(?:es)?\b",
    "volcano": r"\b(?:volcanic|volcano|eruption)\b",
}
_AREA_FEEDS = {"flood": gdacs_floods, "wildfire": gdacs_wildfires}


def _timestamp(value, field="published_at"):
    if not isinstance(value, str) or not re.fullmatch(_TIMESTAMP, value, re.IGNORECASE):
        raise dc.InvalidQuery(f"{field} must be an ISO 8601 timestamp with timezone")
    try:
        return datetime.fromisoformat(value.upper().replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise dc.InvalidQuery(f"{field} must be a valid timestamp") from None


def _zone(body):
    if "timezone" not in body:
        return None
    value = body["timezone"]
    if not isinstance(value, str) or not value:
        raise dc.InvalidQuery("timezone must be an IANA timezone name")
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise dc.InvalidQuery("timezone must be an IANA timezone name") from None


def _date_range(text, zone):
    if zone is None:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            day = datetime.fromisoformat(text)
        else:
            month, day_number, year = text.replace(",", "").lower().split()
            day = datetime(int(year), _MONTHS[month], int(day_number))
        start = day.replace(tzinfo=zone)
        end = start + timedelta(days=1)
        return _range(start, end, zone)
    except (ValueError, KeyError, OverflowError):
        return None


def _range(start, end, zone):
    return {"start": dc._iso(start), "end": dc._iso(end), "end_exclusive": True, "timezone": zone.key}


def _relative_range(text, reference, zone):
    """Calendar ranges from trusted caller metadata, never publication or now.

    Policy: morning is local midnight–noon; last night is previous local
    18:00–today 06:00. Ongoing periods stop at the supplied reference instant.
    Calendar arithmetic precedes UTC conversion so DST days keep their length.
    """
    if reference is None or zone is None:
        return None
    try:
        local = reference.astimezone(zone)
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        phrase = text.lower()
        if phrase == "yesterday":
            start, end = midnight - timedelta(days=1), midnight
        elif phrase == "two days ago":
            start, end = midnight - timedelta(days=2), midnight - timedelta(days=1)
        elif phrase == "this morning":
            start, end = midnight, min(midnight + timedelta(hours=12), local)
        elif phrase == "last night":
            start = midnight - timedelta(hours=6)
            end = min(midnight + timedelta(hours=6), local)
        else:  # today / earlier today
            start, end = midnight, local
        if end.astimezone(timezone.utc) <= start.astimezone(timezone.utc):
            return None
        return _range(start, end, zone)
    except (ValueError, OverflowError):
        return None


def extract_report(snippet, *, zone=None, reference=None):
    """Extract literal facts; date-only reports retain day-wide uncertainty."""
    types = [name for name, pattern in _TYPES.items() if re.search(pattern, snippet, re.IGNORECASE)]
    extracted = {
        "event_type": types[0] if len(types) == 1 else None,
        "reported_location": None,
        "occurred_at": None,
        "occurrence_time_range": None,
        "time_text": None,
        "magnitude": None,
        "reported_severity": None,
    }
    if len(types) != 1 or types[0] not in ("earthquake", "flood", "wildfire"):
        return extracted
    match = (_REPORT if types[0] == "earthquake" else _AREA_REPORT).fullmatch(snippet)
    if not match:
        return extracted
    place = match["place"].strip(" ,")
    if not re.fullmatch(r"[^\W\d_](?:[^\W\d_]|[ ,'’\-])*", place) or re.search(
        r"\b(?:and|or|on|at|today|yesterday|not|no|after|before|"
        r"denied|drill|if|this|morning|last|night|earlier|two|days|ago|unconfirmed)\b",
        place,
        re.I,
    ):
        return extracted
    extracted.update(reported_location=place, time_text=match["time"] or match["relative"])
    if types[0] == "earthquake":
        extracted["magnitude"] = float(match["magnitude"])
    elif match["severity"]:
        extracted["reported_severity"] = match["severity"].lower()
    if match["time"]:
        if re.fullmatch(_TIMESTAMP, match["time"], re.IGNORECASE):
            try:
                extracted["occurred_at"] = dc._iso(_timestamp(match["time"], "occurred_at"))
            except dc.InvalidQuery:
                pass
        else:
            extracted["occurrence_time_range"] = _date_range(match["time"], zone)
    elif match["relative"]:
        extracted["occurrence_time_range"] = _relative_range(match["relative"], reference, zone)
    return extracted


def _unresolved(extracted, reason, sources=None):
    return {
        "status": "unresolved",
        "reason": reason,
        "disaster_detected": None,
        "confidence": "unverified",
        "events": [],
        "sources_checked": sources or [],
        "extracted": extracted,
        "advisory": "This report is unresolved. This is not an all-clear for the location.",
    }


def _quake_matches(found, point, occurred, magnitude, now, end=None, published=None):
    return [
        event
        for event in found
        if (
            event["event_type"] == "earthquake"
            and dc.distance_km(point["latitude"], point["longitude"], event["latitude"], event["longitude"])
            <= MATCH_DISTANCE_KM
            and (
                (occurred <= event["started_at"] < end)
                if end is not None
                else abs(event["started_at"] - occurred) <= MATCH_TIME
            )
            and event["started_at"] <= now < event["expires_at"]
            and (published is None or event["started_at"] <= published)
            and abs(event["magnitude"] - magnitude) <= MAGNITUDE_TOLERANCE + 1e-9
        )
    ]


def _area_matches(events, event_type, point, start, end, now):
    matches = []
    for event in events:
        if event["event_type"] != event_type:
            continue
        if event["severity"] not in dc._SEVERITY_RANK:
            raise ValueError("Unusable severity")
        begins, expires = event["started_at"], event["expires_at"]
        # A day-wide statement must be backed for its entire possible interval,
        # not merely overlap another event that started later that day.
        if begins > start or begins > now:
            continue
        if expires is not None and (now >= expires or start >= expires or (end is not None and end > expires)):
            continue
        # The adapter's broad centre-distance margin is only a retrieval bound.
        # Matching requires the place inside the published polygon, including
        # the adapter's deliberate flood/wildfire treatment of holes.
        if geometry.distance_to_area_km(point["latitude"], point["longitude"], event["area"]) == 0:
            matches.append(event)
    return matches


def _require_current_answer(answer):
    """Both USGS and GDACS use FeedAnswer; never re-stamp cached evidence."""
    if (
        not isinstance(answer, feed_cache.FeedAnswer)
        or not isinstance(answer.events, list)
        or not isinstance(answer.retrieved_at, _datetime_type)
        or answer.retrieved_at.tzinfo is None
        or answer.retrieved_at > feed_cache.utcnow()
        or answer.stale
    ):
        raise ValueError("No current authoritative answer")


def check_news(body, now=None):
    """Resolve one bounded report without inventing a place, time or event."""
    snippet = body["news_snippet"]
    if not isinstance(snippet, str) or not snippet.strip() or len(snippet) > MAX_SNIPPET_LENGTH:
        raise dc.InvalidQuery("news_snippet must be a non-empty string of at most 2000 characters")
    if any(key in body for key in ("latitude", "longitude", "radius_km", "window_hours")):
        raise dc.InvalidQuery("news_snippet cannot be combined with coordinates, radius_km or window_hours")
    now = now or datetime.now(timezone.utc)
    published = _timestamp(body["published_at"]) if "published_at" in body else None
    if published and published > now:
        raise dc.InvalidQuery("published_at cannot be in the future")
    reference = _timestamp(body["reference_at"], "reference_at") if "reference_at" in body else None
    if reference and reference > now:
        raise dc.InvalidQuery("reference_at cannot be in the future")
    extracted = extract_report(snippet.strip(), zone=_zone(body), reference=reference)
    extracted["reference_at"] = dc._iso(reference) if reference else None
    extracted["published_at"] = dc._iso(published) if published else None
    kind = extracted["event_type"]
    if kind not in ("earthquake", "flood", "wildfire"):
        return _unresolved(extracted, "unsupported_or_ambiguous_disaster_type")
    if not extracted["reported_location"]:
        return _unresolved(extracted, "missing_location_or_unsupported_wording")
    occurred = extracted["occurred_at"]
    interval = extracted["occurrence_time_range"]
    if not occurred and not interval:
        return _unresolved(extracted, "missing_or_ambiguous_occurrence_time")
    start = datetime.fromisoformat((occurred or interval["start"]).replace("Z", "+00:00"))
    end = datetime.fromisoformat(interval["end"].replace("Z", "+00:00")) if interval else None
    if start > now or (published and start > published):
        return _unresolved(extracted, "inconsistent_occurrence_time")
    if start < now - timedelta(hours=dc.MAX_WINDOW_HOURS):
        return _unresolved(extracted, "outside_supported_time_window")
    if kind == "earthquake" and not usgs_earthquakes.MIN_MAGNITUDE <= extracted["magnitude"] <= 10:
        return _unresolved(extracted, "outside_supported_magnitude_range")
    # A calendar day is still in progress: only its past part could describe
    # an event already reported. Publication is a consistency bound, not an
    # invented occurrence instant.
    if end:
        end = min(end, now, published or now)
        if end <= start:
            return _unresolved(extracted, "inconsistent_occurrence_time")
        if end != datetime.fromisoformat(interval["end"].replace("Z", "+00:00")):
            extracted["occurrence_time_range"] = {**interval, "end": dc._iso(end)}
    point = disaster_geocoding.geocode_place(extracted["reported_location"])
    if point is None:
        return _unresolved(extracted, "unknown_or_ambiguous_location")
    extracted["coordinates"] = point
    feed = usgs_earthquakes if kind == "earthquake" else _AREA_FEEDS[kind]
    try:
        if kind == "earthquake":
            since = start if end is not None else start - MATCH_TIME
            answer = feed.fetch_events(point["latitude"], point["longitude"], MATCH_DISTANCE_KM, since)
            _require_current_answer(answer)
            matches = _quake_matches(
                answer.events, point, start, extracted["magnitude"], now, end=end, published=published
            )
            retrieved_at = dc._iso(answer.retrieved_at)
        else:
            answer = feed.fetch_events(point["latitude"], point["longitude"], feed.MAX_IMPACT_RADIUS_KM, start)
            # A stale fallback means the required feed failed: do not confirm
            # the report or mask an outage with an unresolved successful answer.
            _require_current_answer(answer)
            retrieved_at = dc._iso(answer.retrieved_at)
            matches = _area_matches(answer.events, kind, point, start, end, now)
        reported_severity = extracted["reported_severity"]
        conflicting_severity = bool(matches) and bool(reported_severity)
        if reported_severity:
            matches = [event for event in matches if event["severity"] == reported_severity]
        conflicting_severity = conflicting_severity and not matches
        rendered = dc._render(matches[0], feed.SOURCE, retrieved_at) if len(matches) == 1 else None
        confidence = matches[0]["confidence"] if len(matches) == 1 else None
    except Exception:
        raise dc.DisasterCheckUnavailable(f"{feed.SOURCE} {kind} news matching unavailable") from None
    sources = [{"source": feed.SOURCE, "event_types": [kind], "status": "ok", "retrieved_at": retrieved_at}]
    if len(matches) != 1:
        return _unresolved(
            extracted,
            (
                "conflicting_reported_severity"
                if conflicting_severity
                else "no_authoritative_match" if not matches else "multiple_authoritative_matches"
            ),
            sources,
        )
    return {
        "status": "matched",
        "disaster_detected": True,
        "confidence": confidence,
        "events": [rendered],
        "sources_checked": sources,
        "extracted": extracted,
    }
