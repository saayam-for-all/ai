"""Handler integration tests for More Organizations caching (#277)."""

import json
from unittest import mock

import pytest

import lambda_function as LF
from utils.search_orgs import (
    OrganizationSearchBusy,
    OrganizationSearchError,
    normalize_result,
)


@pytest.fixture(autouse=True)
def fresh_cache():
    LF._ORG_SEARCH_CACHE.clear()
    yield
    LF._ORG_SEARCH_CACHE.clear()


@pytest.fixture
def payload():
    return {
        "subject": "Food assistance",
        "description": "Looking for grocery assistance",
        "location": "Michigan",
        "category": "Food Security",
    }


@pytest.fixture
def result():
    return normalize_result({
        "organizations": [
            {
                "organization_name": "Test Food Bank",
                "location": "Michigan",
                "rating": 4.5,
            }
        ]
    })


def event(payload):
    return {"body": json.dumps(payload)}


def test_repeated_verified_search_uses_cache(payload, result):
    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        first = LF.search_orgs_handler(event(payload), None)
        second = LF.search_orgs_handler(event(payload), None)

    assert first["statusCode"] == 200
    assert first == second
    assert first["body"] == result
    assert found.call_count == 1


def test_different_callers_do_not_share_cache(payload, result):
    with mock.patch.object(
        LF,
        "_verified_answer_cache_identity",
        side_effect=["caller-1", "caller-2", "caller-1"],
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        LF.search_orgs_handler(event(payload), None)
        LF.search_orgs_handler(event(payload), None)
        LF.search_orgs_handler(event(payload), None)

    assert found.call_count == 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("subject", "Housing assistance"),
        ("description", "Looking for temporary housing"),
        ("location", "California"),
        ("category", "Housing"),
    ],
)
def test_changed_inputs_bypass_existing_entry(
    payload, result, field, value
):
    changed = {**payload, field: value}

    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        LF.search_orgs_handler(event(payload), None)
        LF.search_orgs_handler(event(changed), None)

    assert found.call_count == 2


@pytest.mark.parametrize("direct", [True, False])
def test_unverified_requests_use_shared_cache(payload, result, direct):
    request = payload if direct else event(payload)

    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value=None
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        first = LF.search_orgs_handler(request, None)
        second = LF.search_orgs_handler(request, None)

    assert first["statusCode"] == 200
    assert first == second
    assert first["body"] == result
    assert found.call_count == 1


def test_unverified_caller_cannot_reuse_verified_entry(payload, result):
    with mock.patch.object(
        LF,
        "_verified_answer_cache_identity",
        side_effect=["caller-1", None],
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        LF.search_orgs_handler(event(payload), None)
        LF.search_orgs_handler(event(payload), None)

    assert found.call_count == 2


def test_busy_response_is_not_cached(payload, result):
    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch(
        "utils.search_orgs.find_organizations",
        side_effect=[
            OrganizationSearchBusy("Models busy", 15),
            result,
        ],
    ) as found:
        first = LF.search_orgs_handler(event(payload), None)
        second = LF.search_orgs_handler(event(payload), None)
        third = LF.search_orgs_handler(event(payload), None)

    assert first["statusCode"] == 503
    assert first["body"]["code"] == "AI_BUSY"
    assert first["body"]["organizations"] == []
    assert second["statusCode"] == 200
    assert second == third
    assert found.call_count == 2


def test_provider_failure_is_not_cached(payload, result):
    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch(
        "utils.search_orgs.find_organizations",
        side_effect=[
            OrganizationSearchError("Provider unavailable"),
            result,
        ],
    ) as found:
        first = LF.search_orgs_handler(event(payload), None)
        second = LF.search_orgs_handler(event(payload), None)
        third = LF.search_orgs_handler(event(payload), None)

    assert first["statusCode"] == 502
    assert first["body"]["organizations"] == []
    assert second["statusCode"] == 200
    assert second == third
    assert found.call_count == 2


def test_empty_result_is_not_cached(payload, result):
    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch(
        "utils.search_orgs.find_organizations",
        side_effect=[{"organizations": []}, result],
    ) as found:
        first = LF.search_orgs_handler(event(payload), None)
        second = LF.search_orgs_handler(event(payload), None)

    assert first["body"]["organizations"] == []
    assert second["body"] == result
    assert found.call_count == 2


def test_cache_lookup_failure_does_not_break_search(payload, result):
    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch.object(
        LF._ORG_SEARCH_CACHE,
        "get",
        side_effect=RuntimeError("Cache unavailable"),
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        response = LF.search_orgs_handler(event(payload), None)

    assert response["statusCode"] == 200
    assert response["body"] == result
    assert found.call_count == 1


def test_cache_storage_failure_does_not_break_search(payload, result):
    with mock.patch.object(
        LF, "_verified_answer_cache_identity", return_value="caller-1"
    ), mock.patch.object(
        LF._ORG_SEARCH_CACHE,
        "put",
        side_effect=RuntimeError("Cache unavailable"),
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        response = LF.search_orgs_handler(event(payload), None)

    assert response["statusCode"] == 200
    assert response["body"] == result
    assert found.call_count == 1


def test_missing_description_is_rejected_before_cache_lookup():
    with mock.patch.object(
        LF._ORG_SEARCH_CACHE, "get"
    ) as lookup, mock.patch(
        "utils.search_orgs.find_organizations"
    ) as found:
        response = LF.search_orgs_handler(event({}), None)

    assert response["statusCode"] == 400
    lookup.assert_not_called()
    found.assert_not_called()


def test_identity_verification_failure_bypasses_cache(payload, result):
    with mock.patch.object(
        LF,
        "_verified_answer_cache_identity",
        side_effect=RuntimeError("Verification unavailable"),
    ), mock.patch(
        "utils.search_orgs.find_organizations", return_value=result
    ) as found:
        response = LF.search_orgs_handler(event(payload), None)

    assert response["statusCode"] == 200
    assert response["body"] == result
    assert found.call_count == 1
