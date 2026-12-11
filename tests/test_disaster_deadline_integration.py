"""No late I/O may populate a cache or turn deadline exhaustion into safety."""

import io
import json
import threading
from unittest.mock import Mock

import pytest

from services import deadline, disaster_geocoding as geo
from services.disaster_check import DisasterCheckUnavailable

pytestmark = pytest.mark.integration


def test_slow_ssm_lookup_respects_request_deadline_and_does_not_cache_late_key(monkeypatch):
    release, finished = threading.Event(), threading.Event()

    def lookup(**kwargs):
        release.wait(2)
        finished.set()
        return {"Parameter": {"Value": "late-fixture-key"}}

    client = Mock()
    client.get_parameter.side_effect = lookup
    monkeypatch.setattr("boto3.client", lambda *args, **kwargs: client)
    monkeypatch.setattr(deadline, "MIN_ATTEMPT_SECONDS", 0.001)
    geo._api_key.cache_clear()
    try:
        with deadline.limit(0.02), pytest.raises(DisasterCheckUnavailable) as error:
            geo._api_key()
        assert "late-fixture-key" not in str(error.value)
        assert geo._api_key.cache_info().currsize == 0
    finally:
        release.set()
        assert finished.wait(2)
        assert geo._api_key.cache_info().currsize == 0
        geo._api_key.cache_clear()


def test_geocoder_whole_body_timeout_is_sanitized_and_does_not_retry(monkeypatch):
    release = threading.Event()

    class SlowAnswer(io.BytesIO):
        status = 200

        def read(self, *args):
            release.wait(2)
            return json.dumps([{"lat": 35.68, "lon": 139.69}]).encode()

    http = Mock(side_effect=lambda *args, **kwargs: SlowAnswer())
    monkeypatch.setattr("urllib.request.urlopen", http)
    monkeypatch.setattr(geo, "_api_key", lambda: "fixture-key")
    monkeypatch.setattr(deadline, "MIN_ATTEMPT_SECONDS", 0.001)
    try:
        with deadline.limit(0.02), pytest.raises(DisasterCheckUnavailable) as error:
            geo.geocode_place("Tokyo, Japan")
        assert "fixture-key" not in str(error.value)
        assert http.call_count == 1
    finally:
        release.set()
