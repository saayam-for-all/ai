"""A time limit for a whole request - issue #191, part 7.

API Gateway gives up on a request after 29 seconds, and Lambda kills one that
passes the function's own timeout. Either way the caller gets an error that is
not ours. ``limit`` sets how long a request may spend, and ``read`` is how the
feed adapters ask a feed within it.

``read`` waits for the whole answer, not for each piece of it. ``urlopen``'s
own ``timeout`` starts again with every piece that arrives and does not cover
the name lookup, so a feed that trickles can hold a caller far longer than it.

The limit belongs to the request, so nothing is passed through the adapters.
Code that does not set one, such as a script calling an adapter, still gets
the whole-answer timeout of each feed.
"""
import contextvars
import threading
import time
import urllib.request
from contextlib import contextmanager

from services import feed_cache

# What one request may spend before it has to answer. It leaves 9 of API
# Gateway's 29 seconds for a cold start, for an area that arrives just in
# time to be simplified, and for sending the answer. A first-pass value
# awaiting review - see the README.
REQUEST_SECONDS = 20.0

# Kept back from the Lambda's own remaining time, so that the answer is sent
# before the function is killed.
RESERVE_SECONDS = 1.0

# A feed is not asked at all with less than this left: it could not answer.
MIN_ATTEMPT_SECONDS = 0.5

_ends_at = contextvars.ContextVar("disaster_check_deadline", default=None)


def clock():
    """Seconds that only go forward. Tests set the time by patching this."""
    return time.monotonic()


def seconds_for(context):
    """How long a request may take, given its Lambda context.

    The function's timeout is set outside this code and may be shorter than
    REQUEST_SECONDS: Lambda's default is 3 seconds.
    """
    try:
        left = context.get_remaining_time_in_millis() / 1000 - RESERVE_SECONDS
        return max(0.0, min(REQUEST_SECONDS, left))
    except (AttributeError, TypeError):
        # No Lambda context: a test, or the handler run locally.
        return REQUEST_SECONDS


@contextmanager
def limit(seconds):
    """Allow what runs inside this many seconds. An outer limit still holds."""
    ends_at = clock() + seconds
    outer = _ends_at.get()
    token = _ends_at.set(ends_at if outer is None else min(outer, ends_at))
    try:
        yield
    finally:
        _ends_at.reset(token)


def remaining():
    """Seconds left, never below zero, or None when there is no limit."""
    ends_at = _ends_at.get()
    return None if ends_at is None else max(0.0, ends_at - clock())


def read(request, timeout):
    """Read an HTTP status and whole body with the existing request budget."""
    def operation():
        # Adapter endpoints are fixed HTTPS URLs; credentials stay in headers.
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            return response.status, response.read()
    return call(operation, timeout)


def call(operation, timeout):
    """Bound one I/O operation, reusing Part 7's single deadline mechanism.

    The worker must only perform I/O and return a value: no cache writes.
    Generalized from PR #296's HTTP reader so lazy SSM credential loading can
    obey the same limit. A late result is dropped; the caller alone updates
    caches after a successful return.
    """
    left = remaining()
    if left is not None and left < MIN_ATTEMPT_SECONDS:
        raise feed_cache.OutOfTime("no time left to ask")
    cut_short = left is not None and left < timeout
    wait = left if cut_short else timeout
    outcome = {}

    def ask():
        try:
            outcome["answer"] = operation()
        except BaseException as error:
            outcome["error"] = error

    # A thread is the only way to stop waiting that covers the name lookup,
    # the headers and the body alike. One that is abandoned touches nothing
    # shared, not even a cache: its late answer is dropped with ``outcome``.
    worker = threading.Thread(target=ask, name="feed-read", daemon=True)
    worker.start()
    worker.join(wait)
    # Not is_alive(): what counts is whether the answer is complete, and the
    # thread can finish between the wait ending and this line.
    if "answer" in outcome:
        return outcome["answer"]
    if "error" in outcome:
        raise outcome["error"]
    if cut_short:
        raise feed_cache.OutOfTime(f"the request's time ran out after waiting {wait:.1f} s")
    raise TimeoutError(f"no complete answer within {timeout:g} s")
