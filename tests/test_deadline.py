"""The time limit for a whole request - issue #191, part 7.

``deadline.read`` is the one way a feed adapter asks a feed. What keeps it
safe: it waits for the whole answer rather than each piece of it, it never
waits past the request's limit, and an answer that did not arrive in time is
an error, never an empty answer.

The feeds here hang on an event, so nothing waits longer than the short
limits the tests set.
"""
import io
import threading
import time
import urllib.error
import urllib.request
from unittest import mock

import pytest

from services import deadline, feed_cache, gdacs_floods, gdacs_wildfires, usgs_earthquakes

pytestmark = pytest.mark.unit

REQUEST = urllib.request.Request("https://feed.example/list")
FEEDS = [usgs_earthquakes, gdacs_floods, gdacs_wildfires]


class _Answer(io.BytesIO):
    status = 200


@pytest.fixture
def hung():
    """Patch the network edge so that an answer never completes.

    ``connecting`` hangs before there is an answer at all, as a name lookup or
    a feed that sends no headers would. ``reading`` hangs in the body, as a
    feed that keeps trickling would: its socket timeout never fires.
    """
    release = threading.Event()

    class _Trickling(_Answer):
        def read(self, *args):
            release.wait(10)
            return b"too late"

    def _patch(stage):
        def connecting(*args, **kwargs):
            release.wait(10)
            return _Answer(b"too late")

        edge = connecting if stage == "connecting" else lambda *a, **k: _Trickling()
        return mock.patch("urllib.request.urlopen", side_effect=edge)

    yield _patch
    release.set()


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    clock = _Clock()
    with mock.patch.object(deadline, "clock", clock):
        yield clock


@pytest.fixture
def short_attempts(monkeypatch):
    """Let a feed be asked with little time left, so a test can wait less."""
    monkeypatch.setattr(deadline, "MIN_ATTEMPT_SECONDS", 0.01)


def _answering(answer):
    return mock.patch("urllib.request.urlopen", side_effect=[answer])


# -------------------------------------------------------------------------
# Reading an answer
# -------------------------------------------------------------------------

def test_an_answer_is_returned_with_its_status():
    with _answering(_Answer(b"{}")) as urlopen:
        assert deadline.read(REQUEST, 8) == (200, b"{}")
    assert urlopen.call_args.args == (REQUEST,)
    assert urlopen.call_args.kwargs == {"timeout": 8}


@pytest.mark.parametrize("failure", [
    urllib.error.URLError("no route to host"),
    urllib.error.HTTPError("https://feed.example", 400, "Bad Request", None, None),
    ValueError("a bug in the adapter's request"),
    AssertionError("the test suite's own guard against live calls"),
])
def test_a_failure_is_raised_as_it_was_to_the_caller_who_asked(failure):
    """Not swallowed in the thread that met it, and not changed on the way."""
    with mock.patch("urllib.request.urlopen", side_effect=failure):
        with pytest.raises(type(failure)) as raised:
            deadline.read(REQUEST, 8)
    assert raised.value is failure


@pytest.mark.parametrize("stage", ["connecting", "reading"])
def test_the_timeout_covers_the_whole_answer(hung, stage):
    """urlopen's own timeout covers neither a name lookup nor a trickle."""
    started = time.monotonic()
    with hung(stage):
        with pytest.raises(TimeoutError):
            deadline.read(REQUEST, 0.1)
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("stage", ["connecting", "reading"])
def test_an_attempt_is_cut_off_when_the_request_runs_out_of_time(hung, stage, short_attempts):
    started = time.monotonic()
    with hung(stage), deadline.limit(0.25):
        with pytest.raises(feed_cache.OutOfTime):
            deadline.read(REQUEST, 8)
    assert time.monotonic() - started < 5


def test_a_feed_that_had_its_full_time_failed_by_itself(hung):
    """With time to spare the feed is to blame, so its own timeout is raised."""
    with hung("reading"), deadline.limit(60):
        with pytest.raises(TimeoutError):
            deadline.read(REQUEST, 0.1)


def test_a_feed_is_not_asked_when_there_is_no_time_left(clock):
    with _answering(_Answer(b"{}")) as urlopen, deadline.limit(20):
        clock.now += 19.75
        with pytest.raises(feed_cache.OutOfTime):
            deadline.read(REQUEST, 8)
    assert urlopen.call_count == 0


def test_a_feed_is_asked_while_there_is_just_enough_time(clock):
    with _answering(_Answer(b"{}")), deadline.limit(20):
        clock.now += 19.5
        assert deadline.read(REQUEST, 8) == (200, b"{}")


def test_running_out_of_time_is_unreachable_but_not_a_network_error():
    """Unreachable, so the cache may use an older answer. Not an OSError, or
    the adapters would turn it into a failure of the feed's and pause it."""
    assert issubclass(feed_cache.OutOfTime, feed_cache.Unreachable)
    assert not issubclass(feed_cache.OutOfTime, OSError)


@pytest.mark.parametrize("feed", FEEDS)
def test_a_feed_cut_off_by_the_limit_is_asked_again_next_time(hung, feed, short_attempts):
    since = feed_cache.utcnow()
    with hung("reading") as urlopen:
        for _ in range(2):
            with deadline.limit(0.25), pytest.raises(feed_cache.OutOfTime):
                feed.fetch_events(0.0, 0.0, 1000.0, since)
    assert urlopen.call_count == 2


@pytest.mark.parametrize("feed", FEEDS)
def test_a_feed_that_trickles_past_its_own_timeout_is_unreachable_and_paused(hung, feed, monkeypatch):
    monkeypatch.setattr(feed, "TIMEOUT_SECONDS", 0.1)
    since = feed_cache.utcnow()
    with hung("reading") as urlopen:
        with pytest.raises(feed.FeedUnreachable):
            feed.fetch_events(0.0, 0.0, 1000.0, since)
        with pytest.raises(feed_cache.BackingOff):
            feed.fetch_events(0.0, 0.0, 1000.0, since)
    assert urlopen.call_count == 1


# -------------------------------------------------------------------------
# The limit
# -------------------------------------------------------------------------

def test_without_a_limit_there_is_no_time_remaining_to_report():
    assert deadline.remaining() is None


def test_the_time_remaining_counts_down_and_stops_at_zero(clock):
    with deadline.limit(20):
        assert deadline.remaining() == 20
        clock.now += 15
        assert deadline.remaining() == 5
        clock.now += 15
        assert deadline.remaining() == 0
    assert deadline.remaining() is None


@pytest.mark.parametrize("inner,left", [(5, 5), (60, 20)])
def test_a_limit_inside_another_can_only_shorten_it(clock, inner, left):
    with deadline.limit(20):
        with deadline.limit(inner):
            assert deadline.remaining() == left
        assert deadline.remaining() == 20


def test_a_request_that_fails_leaves_no_limit_behind():
    """A warm Lambda would otherwise start its next request out of time."""
    with pytest.raises(RuntimeError):
        with deadline.limit(1):
            raise RuntimeError("boom")
    assert deadline.remaining() is None


# -------------------------------------------------------------------------
# How long a request may take
# -------------------------------------------------------------------------

class _Context:
    def __init__(self, milliseconds):
        self.milliseconds = milliseconds

    def get_remaining_time_in_millis(self):
        return self.milliseconds


@pytest.mark.parametrize("milliseconds,seconds", [
    (120_000, 20.0),
    (21_000, 20.0),
    (15_000, 14.0),
    (3_000, 2.0),       # Lambda's default timeout
    (400, 0.0),
])
def test_a_request_ends_before_the_function_is_killed(milliseconds, seconds):
    assert deadline.seconds_for(_Context(milliseconds)) == seconds


@pytest.mark.parametrize("context", [None, {}, object(), _Context(None), _Context("soon")])
def test_without_a_usable_lambda_context_the_full_limit_applies(context):
    assert deadline.seconds_for(context) == deadline.REQUEST_SECONDS


def test_the_limit_fits_under_the_gateway_and_over_two_timeouts():
    """Under API Gateway's 29 s with time for an area to be simplified, and
    long enough that two feeds can time out, and be paused, in one request."""
    assert deadline.REQUEST_SECONDS <= 29 - 5
    assert deadline.REQUEST_SECONDS >= 2 * max(feed.TIMEOUT_SECONDS for feed in FEEDS)
