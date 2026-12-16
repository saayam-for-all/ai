"""Monitoring for the disaster check - issue #191, part 10.

One log line per request says what the disaster check answered and how long
it took. The line is CloudWatch Embedded Metric Format (EMF): Lambda sends
it to CloudWatch Logs as usual, and CloudWatch turns the numbers in it into
metrics on its own. So the alarms in the README need no metrics code and no
AWS calls from here, only someone with console access to create them.

Why it exists: the August outage (README, Mission 3) ran for weeks because a
failure looked like an ordinary answer and nothing counted it. This counts
every answer by kind, so "every request is unavailable" or "the cross-check
never runs" shows up as a number someone can alarm on.

What is never logged: the request's coordinates, the news snippet, anything
extracted from it, and any requester identity. The line carries kinds,
counts and statuses only. Location is personal data, and a log is the wrong
place for it.

Use it as a decorator on the handler, so it sees exactly what the caller
got and adds nothing to the response:

    @disaster_metrics.recorded
    def disaster_check_handler(event, context): ...

Recording can never break a request: if building or printing the line fails,
the failure is logged and the response is returned unchanged.
"""
import functools
import json
import logging
import time

logger = logging.getLogger(__name__)

NAMESPACE = "Saayam/GenAI/DisasterCheck"

# The grep handle for Logs Insights. EMF needs the whole line to be JSON, so
# unlike TOKEN_USAGE it is a field rather than a prefix.
LOG_NAME = "DISASTER_CHECK"

# Metric dimensions stay low-cardinality on purpose: every distinct value is a
# separate CloudWatch metric. Path is one of PATHS and Outcome one of OUTCOMES.
PATHS = ("coordinates", "news_snippet", "invalid")
OUTCOMES = (
    "detected",       # 200, disaster_detected true
    "not_detected",   # 200, disaster_detected false: every feed answered now
    "unresolved",     # 200, a news snippet that could not be confirmed
    "unavailable",    # 502 DISASTER_CHECK_UNAVAILABLE: a feed did not answer
    "bad_request",    # 400
    "not_supported",  # 501
    "error",          # 500, or the handler raised
    "other",          # any other status: a new path nobody mapped yet
)

METRICS = (
    ("Requests", "Count"),
    ("DurationMs", "Milliseconds"),
    ("FeedsUnavailable", "Count"),
    ("FeedsStale", "Count"),
    ("CrossCheckChecked", "Count"),
    ("CrossCheckDisagreed", "Count"),
    ("CrossCheckUnavailable", "Count"),
)


def clock():
    """Seconds that only go forward, for the duration. Tests patch this."""
    return time.monotonic()


def wall_ms():
    """Milliseconds since the epoch, for the EMF timestamp. Tests patch this."""
    return int(time.time() * 1000)


# ------------------------------------------------------------------ reading

def _request_body(event):
    """The request's fields, read the way the handler reads them, or None."""
    if not isinstance(event, dict):
        return None
    raw = event.get("body")
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except ValueError:
            return None
        return parsed if isinstance(parsed, dict) else None
    if isinstance(raw, dict):
        return raw
    return event


def _asks_news(body):
    """The handler's own rule for the news path, kept in step with it.

    disaster_check_handler takes the news path when ``news_snippet`` is in
    the body and is neither None nor blank text. Any other value, such as
    [], 0, false or {}, still goes there and fails validation with a 400, so
    it is a news request too. test_path_agrees_with_the_handler pins this.
    """
    if "news_snippet" not in body:
        return False
    snippet = body["news_snippet"]
    return not (snippet is None or (isinstance(snippet, str) and not snippet.strip()))


def path_of(event):
    """Which query the request made: coordinates, news_snippet or invalid."""
    body = _request_body(event)
    if body is None:
        return "invalid"
    if _asks_news(body):
        return "news_snippet"
    if body.get("latitude") not in (None, "") or body.get("longitude") not in (None, ""):
        return "coordinates"
    return "invalid"


def _response_body(response):
    body = response.get("body") if isinstance(response, dict) else None
    if isinstance(body, str):
        # The proxy shape serialises the body; ours does not, but read both.
        try:
            body = json.loads(body)
        except ValueError:
            return {}
    return body if isinstance(body, dict) else {}


def outcome_of(status_code, body):
    """What the caller was told, as one of OUTCOMES."""
    if status_code == 200:
        if body.get("disaster_detected") is True:
            return "detected"
        if body.get("disaster_detected") is False:
            return "not_detected"
        # Part 4's unresolved answer carries disaster_detected: null.
        return "unresolved"
    if status_code == 502:
        return "unavailable"
    if status_code == 400:
        return "bad_request"
    if status_code == 501:
        return "not_supported"
    if isinstance(status_code, int) and status_code >= 500:
        return "error"
    return "other"


# ------------------------------------------------------------------ the line

def _sources(body):
    rows = []
    for source in body.get("sources_checked") or []:
        if isinstance(source, dict):
            rows.append({
                "source": str(source.get("source")),
                "event_types": [str(t) for t in source.get("event_types") or []],
                "status": str(source.get("status")),
            })
    return rows


def build_record(event, response, duration_ms, timestamp_ms):
    """The EMF document for one request. Pure: no clock, no output."""
    status_code = response.get("statusCode") if isinstance(response, dict) else None
    body = _response_body(response)
    path = path_of(event)
    outcome = outcome_of(status_code, body)

    sources = _sources(body)
    events = [e for e in body.get("events") or [] if isinstance(e, dict)]
    summary = body.get("cross_check_summary")
    summary = summary if isinstance(summary, dict) else {}

    return {
        "_aws": {
            "Timestamp": timestamp_ms,
            "CloudWatchMetrics": [{
                "Namespace": NAMESPACE,
                # Per path and outcome, and per path alone for rates.
                "Dimensions": [["Path", "Outcome"], ["Path"]],
                "Metrics": [{"Name": name, "Unit": unit} for name, unit in METRICS],
            }],
        },
        "log": LOG_NAME,
        # Dimensions
        "Path": path,
        "Outcome": outcome,
        # Metrics
        "Requests": 1,
        "DurationMs": round(duration_ms, 1),
        "FeedsUnavailable": sum(s["status"] == "unavailable" for s in sources),
        "FeedsStale": sum(s["status"] == "stale" for s in sources),
        # Checked and unavailable together are the events a cross-check was
        # tried on, so unavailable / (checked + unavailable) is a rate that
        # cannot pass 100%, whatever the number of events per request.
        "CrossCheckChecked": int(summary.get("checked") or 0),
        "CrossCheckDisagreed": int(summary.get("disagreed") or 0),
        "CrossCheckUnavailable": int(summary.get("unavailable") or 0),
        # Searchable in Logs Insights, not metrics
        "status_code": status_code,
        "error_code": body.get("code"),
        "reason": body.get("reason"),
        "disaster_detected": body.get("disaster_detected"),
        "confidence": body.get("confidence"),
        "event_count": len(events),
        "event_types": sorted({str(e.get("event_type")) for e in events}),
        "sources": sources,
        "cross_check": summary or None,
    }


def _warn(message):
    """Log a failure of the monitoring itself, without ever raising.

    If stdout itself is broken, logging can fail the same way; the request
    still matters more than the line about it.
    """
    try:
        logger.exception(message, LOG_NAME)
    except Exception:
        pass


def emit(record):
    """Print the record as one JSON line. Never raises."""
    try:
        print(json.dumps(record, ensure_ascii=False, default=str, separators=(",", ":")))
    except Exception:
        _warn("%s: could not write the monitoring line")


def recorded(handler):
    """Record one line for every call of a disaster check handler."""
    @functools.wraps(handler)
    def wrapper(event, context):
        started = clock()
        try:
            response = handler(event, context)
        except BaseException:
            # The handler catches everything itself, so this is a bug. Count
            # it, then let it propagate exactly as before.
            _record(event, {"statusCode": 500, "body": {}}, started)
            raise
        _record(event, response, started)
        return response
    return wrapper


def _record(event, response, started):
    try:
        record = build_record(event, response, (clock() - started) * 1000, wall_ms())
    except Exception:
        _warn("%s: could not build the monitoring line")
        return
    emit(record)
