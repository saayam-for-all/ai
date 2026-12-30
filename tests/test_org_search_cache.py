"""Unit tests for More Organizations result caching (#277)."""

import pytest

from utils.org_search_cache import (
    MAX_ENTRY_BYTES,
    OrganizationSearchCache,
    build_org_search_cache_key,
)


@pytest.fixture
def clock():
    return [0.0]


@pytest.fixture
def cache(clock):
    return OrganizationSearchCache(
        ttl_seconds=10,
        max_entries=3,
        clock=lambda: clock[0],
    )


@pytest.fixture
def result():
    return {
        "organizations": [
            {
                "organization_name": "Test Food Bank",
                "location": "Michigan",
                "rating": 4.5,
            }
        ]
    }


@pytest.fixture
def search_inputs():
    return {
        "caller_scope": "verified-caller-1",
        "subject": "Food assistance",
        "description": "Looking for grocery assistance",
        "location": "Michigan",
        "category": "Food Security",
    }


# Cache storage and retrieval


def test_cache_miss(cache):
    assert cache.get("missing") is None


def test_cache_stores_result(cache, result):
    cache.put("key", result)
    assert cache.get("key") == result


def test_cache_before_expiration(cache, clock, result):
    cache.put("key", result)
    clock[0] = 9
    assert cache.get("key") == result


def test_cache_expires_at_ttl_boundary(cache, clock, result):
    cache.put("key", result)
    clock[0] = 10
    assert cache.get("key") is None


def test_read_does_not_extend_ttl(cache, clock, result):
    cache.put("key", result)

    clock[0] = 9
    assert cache.get("key") == result

    clock[0] = 10
    assert cache.get("key") is None


def test_cache_evicts_least_recently_used(cache, result):
    for key in ("first", "second", "third"):
        cache.put(key, result)

    cache.get("first")
    cache.put("fourth", result)

    assert cache.get("second") is None
    assert cache.get("first") == result
    assert cache.get("third") == result
    assert cache.get("fourth") == result


def test_cache_overwrites_existing_result(cache, result):
    cache.put("key", result)

    updated = {
        "organizations": [
            {"organization_name": "Updated Organization"}
        ]
    }

    cache.put("key", updated)
    assert cache.get("key") == updated


def test_clear_removes_entries(cache, result):
    cache.put("key", result)
    cache.clear()
    assert cache.get("key") is None


# Mutation isolation


def test_mutating_original_does_not_change_cache(cache, result):
    cache.put("key", result)

    result["organizations"][0]["organization_name"] = "Changed"

    cached = cache.get("key")
    assert cached["organizations"][0]["organization_name"] == "Test Food Bank"


def test_mutating_cached_result_does_not_change_storage(cache, result):
    cache.put("key", result)

    retrieved = cache.get("key")
    retrieved["organizations"].clear()

    assert cache.get("key") == result


# Cache eligibility


@pytest.mark.parametrize(
    "invalid_result",
    [
        None,
        "",
        [],
        {},
        {"organizations": None},
        {"organizations": []},
        {"organizations": "invalid"},
        {"organizations": [None]},
        {"organizations": [{}]},
        {"organizations": [{"organization_name": ""}]},
        {"organizations": [{"organization_name": "   "}]},
        {"organizations": [{"organization_name": 123}]},
        {
            "error": "AI service is busy",
            "code": "AI_BUSY",
            "organizations": [],
        },
        {
            "error": "Organization search failed",
            "code": "ORG_SEARCH_UNAVAILABLE",
            "organizations": [],
        },
        {
            "error": "Provider failed",
            "organizations": [{"organization_name": "Example"}],
        },
        {
            "code": "AI_BUSY",
            "organizations": [{"organization_name": "Example"}],
        },
    ],
)
def test_invalid_results_are_not_cached(cache, invalid_result):
    cache.put("key", invalid_result)
    assert cache.get("key") is None


def test_non_serializable_result_is_not_cached(cache, result):
    result["organizations"][0]["rating"] = object()

    cache.put("key", result)
    assert cache.get("key") is None


@pytest.mark.parametrize("rating", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_rating_is_not_cached(cache, result, rating):
    result["organizations"][0]["rating"] = rating

    cache.put("key", result)
    assert cache.get("key") is None


def test_oversized_result_is_not_cached(cache, result):
    result["organizations"][0]["description"] = "x" * MAX_ENTRY_BYTES

    cache.put("key", result)
    assert cache.get("key") is None


# Cache key generation


def test_key_is_deterministic(search_inputs):
    assert (
        build_org_search_cache_key(**search_inputs)
        == build_org_search_cache_key(**search_inputs)
    )


def test_key_is_sha256(search_inputs):
    key = build_org_search_cache_key(**search_inputs)

    assert len(key) == 64
    assert all(char in "0123456789abcdef" for char in key)


@pytest.mark.parametrize(
    ("field", "new_value"),
    [
        ("caller_scope", "verified-caller-2"),
        ("subject", "Housing assistance"),
        ("description", "Looking for temporary housing"),
        ("location", "California"),
        ("category", "Housing"),
    ],
)
def test_changed_input_changes_cache_key(search_inputs, field, new_value):
    original = build_org_search_cache_key(**search_inputs)

    modified = {**search_inputs, field: new_value}

    assert build_org_search_cache_key(**modified) != original


@pytest.mark.parametrize("field", ["caller_scope", "description"])
@pytest.mark.parametrize("value", [None, "", "   ", "\t\n", 123, True])
def test_key_rejects_invalid_required_inputs(search_inputs, field, value):
    search_inputs[field] = value

    with pytest.raises(ValueError):
        build_org_search_cache_key(**search_inputs)


def test_key_does_not_expose_raw_inputs(search_inputs):
    key = build_org_search_cache_key(**search_inputs)

    for value in search_inputs.values():
        assert value not in key


def test_key_supports_unicode(search_inputs):
    search_inputs["description"] = "Necesito ayuda médica"

    assert (
        build_org_search_cache_key(**search_inputs)
        == build_org_search_cache_key(**search_inputs)
    )


def test_optional_category_changes_key(search_inputs):
    original = build_org_search_cache_key(**search_inputs)

    search_inputs["category"] = None

    assert build_org_search_cache_key(**search_inputs) != original
