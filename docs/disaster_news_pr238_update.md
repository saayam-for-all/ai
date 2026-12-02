## What changes

News queries now work with the current shared disaster implementation and
Sundar's merged Part 5. A bounded earthquake, flood or wildfire report is parsed,
geocoded, and matched to exactly one active USGS/GDACS record before Gemini is
asked to corroborate it. Groq remains the model fallback. The model cannot
create a detection or raise authoritative confidence.

The matcher consumes `FeedAnswer` and preserves actual cache retrieval times.
Explicit timestamps, calendar dates and supported relative phrases retain their
precision; ranges require trusted `reference_at` and IANA timezone context.
Earthquakes use magnitude/distance and origin-time criteria; floods/wildfires
use published polygons and whole activity intervals, with reported severity
checked against the record. Incomplete or non-unique reports remain
`unresolved`, `unverified`, and `disaster_detected: null` without a model call.

The unified handler shares one request budget across geocoding, lazy SSM loading,
feeds and Part 5. This reuses #296's deadline API without merging the still-open
#256 polygon branch. Model outages keep the feed finding; required feed failures
remain retryable 502 responses without a false all-clear. Existing three-feed
coordinate behavior is preserved and makes no model calls.

## Validation

- Focused suite: **873 passed**.
- Full suite: **1297 passed** on Python 3.11 and the existing Python 3.14 environment.
- Application coverage: **95.13%**, exceeding the 90% CI gate.
- Full router tests cover all verdicts, fallback/outages, no-match/no-model,
  ambiguity, invalid input, deadline exhaustion and coordinate behavior.
- Scoped Part 4 lint is clean; full repository lint has the same **253 existing
  findings** as the target branch, with no new findings.
- Standard Bandit passes. Recursive Bandit finds four pre-existing findings in
  unchanged emergency/database files, none in the disaster changes.

Documentation and fully labelled mock request/response examples are in
`docs/disaster_news_part4.md`, `docs/disaster_news_part4_completion.md`, and
`docs/examples/disaster_news_workflow.json`. Reproduce the examples with
`python -m tools.replay_disaster_news`.

## Limits and deployment

Patterns remain deliberately bounded; general model-assisted extraction is a
follow-up. Publication time is never substituted for occurrence time. GDACS
covers qualifying Orange/Red records and latest published areas; model
confidence is not a calibrated probability. No live-provider or deployment
verification is claimed. Live use requires the documented SSM keys, IAM/KMS,
timezone data, Lambda-compatible dependencies, timeouts and routing.

Refs #191. This completes the documented Part 4 MVP integration; it does not
close the umbrella issue or implement notification delivery.
