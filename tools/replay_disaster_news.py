"""Replay the real unified router with explicitly synthetic provider records.

Run from the repository root: python -m tools.replay_disaster_news
No live provider is contacted. The output includes requests, mock official
records, extraction, coordinates, evidence, model verdicts and final responses.
"""

import argparse
import contextlib
import copy
import importlib
import io
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests/fixtures/disaster_news/workflow_cases.json"


def instant(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def replay(case, *, verdict="same", no_match=False, published_only=False):
    # Even import-time credential loading is blocked. This process is a mock
    # demonstration, never a live AWS/Groq/Gemini or feed verification.
    ssm = Mock()
    ssm.get_parameters.return_value = {"Parameters": []}
    with (
        contextlib.redirect_stdout(io.StringIO()),
        contextlib.redirect_stderr(io.StringIO()),
        patch("boto3.client", return_value=ssm),
        patch("urllib.request.urlopen", side_effect=AssertionError("Network disabled for replay")),
    ):
        LF = importlib.import_module("lambda_function")
        news = importlib.import_module("services.disaster_news")
        cross = importlib.import_module("services.disaster_cross_check")
        cache = importlib.import_module("services.feed_cache")
        targets = importlib.import_module("utils.model_fallback")
        now = instant(case["now"])
        body = copy.deepcopy(case["body"])
        if published_only:
            body.pop("reference_at", None)
            body.pop("timezone", None)
            body["published_at"] = "2026-12-02T12:00:00Z"
        event = copy.deepcopy(case["event"])
        for field in ("started_at", "expires_at"):
            event[field] = instant(event[field]) if event[field] else None
        feed = news.usgs_earthquakes if case["name"] == "earthquake" else news._AREA_FEEDS[case["name"]]
        provider = Mock(
            return_value=SimpleNamespace(
                content=json.dumps({"verdict": verdict, "notes": "Synthetic model verdict; no live check."}),
                usage_metadata={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
            )
        )
        if verdict == "unavailable":
            provider.side_effect = TimeoutError("Synthetic provider outage")
        with patch.object(news, "datetime", wraps=datetime) as wall, patch.object(
            cross, "datetime", wraps=datetime
        ) as model_wall, patch.object(cache, "utcnow", return_value=now), patch.object(
            news.disaster_geocoding, "geocode_place", return_value=case["point"]
        ), patch.object(
            feed, "fetch_events", return_value=cache.FeedAnswer([] if no_match else [event], now, False)
        ), patch.object(
            cross,
            "_default_targets",
            return_value=[
                targets.ModelTarget(provider="gemini", model="gemini-fixture"),
                targets.ModelTarget(provider="groq", model="groq-fixture"),
            ],
        ), patch.object(
            cross, "_default_llm", provider
        ):
            wall.now.return_value = now
            model_wall.now.return_value = now
            response = LF.lambda_handler({"body": json.dumps(body)}, None)
        return {
            "scenario": case["name"] + ("_no_match" if no_match else "_published_only" if published_only else ""),
            "input": body,
            "mock_official_record": None if no_match or published_only else case["event"],
            "mock_model_calls": provider.call_count,
            "response": response,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verdict", choices=["same", "different", "unsure", "unavailable"], default="same")
    args = parser.parse_args()
    document = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cases = document["cases"]
    results = [replay(case, verdict=args.verdict) for case in cases]
    results += [replay(cases[0], published_only=True)]
    results += [replay(case, no_match=True) for case in cases]
    print(
        json.dumps(
            {
                "verification": "Deterministic mock replay only; not live provider verification.",
                "fixture_provenance": document["provenance"],
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
