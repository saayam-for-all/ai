"""Unit tests for the initial answer TTL cache (#277)."""

import pytest

from utils.answer_cache import AnswerCache, build_answer_cache_key


@pytest.fixture
def clock():
    current_time = [0.0]
    return current_time


@pytest.fixture
def cache(clock):
    return AnswerCache(
        ttl_seconds=10,
        max_entries=3,
        clock=lambda: clock[0],
    )


def test_cache_miss_returns_none(cache):
    assert cache.get("request-1") is None


def test_cache_stores_and_returns_answer(cache):
    cache.put("request-1", "Generated answer")
    assert cache.get("request-1") == "Generated answer"


def test_cache_keeps_answer_before_expiration(cache, clock):
    cache.put("request-1", "Generated answer")
    clock[0] = 9
    assert cache.get("request-1") == "Generated answer"


def test_cache_expires_at_ttl_boundary(cache, clock):
    cache.put("request-1", "Generated answer")
    clock[0] = 10
    assert cache.get("request-1") is None


def test_cache_evicts_least_recently_used_entry(cache):
    cache.put("request-1", "Answer 1")
    cache.put("request-2", "Answer 2")
    cache.put("request-3", "Answer 3")

    assert cache.get("request-1") == "Answer 1"

    cache.put("request-4", "Answer 4")

    assert cache.get("request-2") is None
    assert cache.get("request-1") == "Answer 1"
    assert cache.get("request-3") == "Answer 3"
    assert cache.get("request-4") == "Answer 4"


def test_cache_overwrites_existing_entry(cache):
    cache.put("request-1", "Original answer")
    cache.put("request-1", "Updated answer")

    assert cache.get("request-1") == "Updated answer"


def test_overwrite_refreshes_expiration(cache, clock):
    cache.put("request-1", "Original answer")

    clock[0] = 8
    cache.put("request-1", "Updated answer")

    clock[0] = 12
    assert cache.get("request-1") == "Updated answer"


def test_read_does_not_extend_expiration(cache, clock):
    cache.put("request-1", "Generated answer")

    clock[0] = 9
    assert cache.get("request-1") == "Generated answer"

    clock[0] = 10
    assert cache.get("request-1") is None


@pytest.mark.parametrize("answer", [None, "", "   ", 123])
def test_cache_rejects_invalid_answers(cache, answer):
    cache.put("request-1", answer)
    assert cache.get("request-1") is None


def test_cache_clear_removes_all_entries(cache):
    cache.put("request-1", "Answer 1")
    cache.put("request-2", "Answer 2")

    cache.clear()

    assert cache.get("request-1") is None
    assert cache.get("request-2") is None


@pytest.mark.parametrize("ttl", [0, -1])
def test_cache_rejects_invalid_ttl(ttl):
    with pytest.raises(ValueError):
        AnswerCache(ttl_seconds=ttl)


@pytest.mark.parametrize("capacity", [0, -1])
def test_cache_rejects_invalid_capacity(capacity):
    with pytest.raises(ValueError):
        AnswerCache(max_entries=capacity)


def test_expired_entries_do_not_evict_valid_entries(cache, clock):
    cache.put("request-1", "Answer 1")

    clock[0] = 5
    cache.put("request-2", "Answer 2")
    cache.put("request-3", "Answer 3")

    clock[0] = 10
    cache.put("request-4", "Answer 4")

    assert cache.get("request-1") is None
    assert cache.get("request-2") == "Answer 2"
    assert cache.get("request-3") == "Answer 3"
    assert cache.get("request-4") == "Answer 4"


@pytest.fixture
def request_inputs():
    return {
        "request_id": "REQ-123",
        "caller_identity": "USER-123",
        "category": "Housing",
        "subject": "Rental assistance",
        "description": "Looking for rental assistance",
        "location": "Michigan",
        "gender": None,
        "age": None,
    }


def test_cache_key_is_deterministic(request_inputs):
    first = build_answer_cache_key(**request_inputs)
    second = build_answer_cache_key(**request_inputs)

    assert first == second


def test_cache_key_is_sha256(request_inputs):
    key = build_answer_cache_key(**request_inputs)

    assert len(key) == 64
    assert all(char in "0123456789abcdef" for char in key)


@pytest.mark.parametrize(
    ("field", "new_value"),
    [
        ("request_id", "REQ-456"),
        ("caller_identity", "USER-456"),
        ("category", "Healthcare"),
        ("subject", "Emergency housing"),
        ("description", "Looking for temporary shelter"),
        ("location", "California"),
        ("gender", "Female"),
        ("age", 35),
    ],
)
def test_changed_input_produces_different_key(request_inputs, field, new_value):
    original = build_answer_cache_key(**request_inputs)

    modified = {**request_inputs, field: new_value}
    changed = build_answer_cache_key(**modified)

    assert original != changed


@pytest.mark.parametrize(
    "field",
    ["request_id", "caller_identity"],
)
@pytest.mark.parametrize("value", [None, "", "   ", "\t\n", 123, True])
def test_cache_key_requires_identity(request_inputs, field, value):
    request_inputs[field] = value

    with pytest.raises(ValueError):
        build_answer_cache_key(**request_inputs)


def test_cache_key_does_not_expose_raw_inputs(request_inputs):
    key = build_answer_cache_key(**request_inputs)

    assert request_inputs["request_id"] not in key
    assert request_inputs["caller_identity"] not in key
    assert request_inputs["description"] not in key


def test_cache_key_handles_unicode(request_inputs):
    request_inputs["description"] = "Necesito ayuda médica"

    first = build_answer_cache_key(**request_inputs)
    second = build_answer_cache_key(**request_inputs)

    assert first == second


def test_cache_key_handles_dictionary_order(request_inputs):
    request_inputs["location"] = {
        "city": "Detroit",
        "state": "Michigan",
    }
    first = build_answer_cache_key(**request_inputs)

    request_inputs["location"] = {
        "state": "Michigan",
        "city": "Detroit",
    }
    second = build_answer_cache_key(**request_inputs)

    assert first == second
