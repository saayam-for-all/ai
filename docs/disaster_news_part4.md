# Part 4: news processing integrated with Part 5 (#191 / #238)

Part 4 accepts a single bounded English earthquake, flood or wildfire report,
extracts its place and occurrence information, geocodes it, and requires one
matching authoritative record. The real unified Lambda handler then calls
Sundar's Part 5 Gemini-first/Groq-fallback cross-check. A model cannot create a
detection, edit the event, or increase its authoritative confidence.

## Integration and preservation

On 2 December 2026 the working tree was clean. Two unpushed commits (`3a62682`,
`155f9ef`) already contained GDACS news support and initial relative-date ranges.
They are preserved, with a safety reference at
`backup/kartik-part4-before-integration-2026-12-02`.

The shared feature branch at `4894c32` contains merged #218 (floods), #221
(caching), #233 (wildfires), and #254 (cross-check). It was merged normally into
`kartik/issue-191-news-snippet` in `7256adc`. Conflicts were resolved by preserving
the shared three-feed coordinate behavior, cache interface and tests alongside
the Part 4 extraction, magnitude field, flood type guards, and mixed-input
validation. Both USGS and GDACS now return `FeedAnswer`; news uses its `.events`,
`.retrieved_at` and `.stale` fields without inventing a new retrieval timestamp.

#256 remains outside the shared branch. #296 was merged only into that polygon
sub-branch. Its deadline API and targeted adapter/cache changes were reused
from `58d60e2` without merging the polygon branch or copying its simplification
code. `deadline.call` generalizes the same bounded-I/O worker used by its HTTP
reader so geocoding's lazy SSM lookup obeys the request budget too. There is one
request-deadline mechanism. Existing published history is not rewritten.

## Execution flow

```mermaid
flowchart TD
    A[Unified Lambda router] --> B[Shared request deadline]
    B --> C{Input mode}
    C -->|Coordinates| D[Existing USGS and GDACS coordinate check]
    C -->|News| E[Validate and extract type, place, severity, time]
    E --> F[Unique geocoding result]
    F --> G[Required authoritative feed and FeedAnswer]
    G --> H{Exactly one active consistent match?}
    H -->|No| I[Unresolved, null detection, no model]
    H -->|Yes| J[Part 5 with remaining request time]
    J --> K[Gemini, then Groq if needed]
    K --> L[Evidence preserved; model may lower confidence]
```

Provider errors remain explicit 502 responses. They are never represented by
an empty successful answer or an all-clear. Coordinates do not invoke an LLM.

## Request fields and supported language

| Field | Use |
|---|---|
| `service` | `disaster_check` on the unified router |
| `news_snippet` | Nonempty string (max 2000) for news; empty/null optional text uses coordinates |
| `published_at` | Optional ISO timestamp with timezone, not in the future; publication metadata only |
| `reference_at` | Independently trusted caller timestamp with timezone, required for relative dates; not in the future |
| `timezone` | Explicit IANA timezone, required for calendar dates and relative expressions |

A nonblank news snippet cannot be combined with `latitude`, `longitude`,
`radius_km` or `window_hours`, even null coordinate fields. An empty,
whitespace-only or null optional `news_snippet` instead uses the coordinate
path, preserving legacy callers; coordinates must still be present and valid.
Other non-string values remain invalid news input. Invalid inputs, genuine
mixed modes and malformed request JSON yield 400.

The entire snippet must describe one report. Optional final punctuation and a
comma before `on` are accepted. Patterns include:

- `[A] magnitude <number>|M <number> earthquake struck|hit|occurred near|in <place>`.
- `[A] [minor|moderate|severe|extreme] flood|flooding|wildfire|forest fire
  affected|struck|hit [near|in] <place>`.
- The same flood/fire subject followed by `was reported near|in <place>` or
  `spread near|in <place>`.

An optional ending supplies an ISO occurrence timestamp, `YYYY-MM-DD`, an
English `Month D, YYYY`, or one of the relative phrases below. Multiple reports,
unsupported types, negation/conditions, extra sentences and ambiguous location
conjunctions remain unresolved. General free-form/model-assisted extraction is
a follow-up, consistent with the MVP pattern decision in #254's review.

These examples are syntax illustrations, not claims that the events occurred:

```json
{
  "service": "disaster_check",
  "news_snippet": "Severe flooding was reported in Chennai, India on November 28, 2026.",
  "timezone": "Asia/Kolkata"
}
```

```json
{
  "service": "disaster_check",
  "news_snippet": "A wildfire spread near Los Angeles, California on November 29, 2026.",
  "timezone": "America/Los_Angeles"
}
```

```json
{
  "service": "disaster_check",
  "news_snippet": "A magnitude 6.5 earthquake struck near Tokyo, Japan yesterday.",
  "reference_at": "2026-12-02T12:00:00Z",
  "timezone": "Asia/Tokyo",
  "published_at": "2026-12-02T12:30:00Z"
}
```

Without `reference_at` and `timezone`, the earthquake example in the task with
only `published_at: 2026-12-02T12:00:00Z` remains unresolved. No geocoder, feed or
model is called to guess the missing occurrence context.

## Time and matching policy

Publication and occurrence remain separate. ISO instants require an explicit
offset or Z; fractional seconds are currently unsupported. Calendar and relative
dates set `extracted.occurrence_time_range` with UTC `start`, `end`,
`end_exclusive: true` and the supplied timezone. `occurred_at` stays null.
The exact feed origin time is an event fact, not an invented extraction.

| Expression | Local-calendar range |
|---|---|
| Calendar date | Midnight through next midnight |
| Yesterday | Previous midnight through today's midnight |
| Two days ago | Midnight two days back through previous midnight |
| Today / earlier today | Today's midnight through `reference_at` |
| This morning | Today's midnight through noon, capped at `reference_at` |
| Last night | Previous day 18:00 through today 06:00, capped at `reference_at` |

These are explicit parsing conventions rather than inferred precise times.
Calendar arithmetic happens before conversion to UTC, preserving 23/25-hour
DST days. The caller must supply trustworthy reference context independently
of the snippet. Format validation cannot authenticate caller metadata. There is
no fallback to publication time, wall-clock time or a timezone inferred from
geocoding. Empty/unrepresentable ranges remain unresolved. Future parts of
ranges are clipped to request/publication bounds; missing times are never filled.

All reported occurrences must begin within the last 168 hours, not in the
future or after publication. Only currently active, unexpired records can
confirm news. Matching is disaster-specific:

| Type | Location and time | Other consistency checks |
|---|---|---|
| Earthquake | Epicentre within 50 km. Explicit instant within 15 minutes, or origin within the reported half-open range | Report magnitude 5–10, within 0.3 of USGS; origin not after publication; exactly one eligible event |
| Flood | Place inside published GDACS affected polygon; event activity contains the entire possible occurrence interval | Latest qualifying Orange/Red episode; exact agreement with an explicitly reported supported severity |
| Wildfire | Place inside published burned polygon; same whole-interval containment rule | Existing GDACS qualifying-grade policy, including highest grade for a running fire; explicit severity must agree |

The earthquake thresholds remain initial heuristics, not calibrated confidence
scores. No earthquake magnitude or epicentral-distance threshold is applied to
GDACS. GDACS centre-distance margins bound retrieval only; published polygons
make the match. Flood holes remain dry/excluded. Wildfire holes remain filled
as in the merged adapter. Running records have `expires_at: null`.

Zero candidates, multiple eligible candidates, wrong locations/times, expired
records and magnitude conflicts remain unresolved. A stated severity that
contradicts every otherwise matching record yields
`reason: conflicting_reported_severity`. Nearby events are not chosen by first
result, severity, size or recency to resolve ambiguity.

## Part 5 and response contract

The handler runs `cross_check_news_result(check_news(body), snippet,
time_left=deadline.remaining())` inside the request deadline. The model prompt
includes the resolved range/timezone, reported severity, place and magnitude,
plus the matched record. Provider construction, retries and fallback remain
Sundar's implementation.

| Authoritative result / model verdict | Final behavior |
|---|---|
| Unresolved | `disaster_detected: null`, `confidence: unverified`, empty events; no model call |
| Matched + same | Detection and feed confidence preserved |
| Matched + different | Event preserved, confidence lowered one grade; disagreement visible |
| Matched + unsure | Feed confidence preserved, `agrees: null` |
| Matched + both models unavailable / insufficient time | Detection and confidence preserved, cross-check unavailable |

The body remains an object. Matched news includes `status`, `extracted`,
`events`, `sources_checked`, and Part 5's `cross_check_summary`. Each event
retains source evidence/actual retrieval time, its authoritative or modelled
zone and advisory; `llm_cross_check` records the model outcome. Model output
never adds or removes a feed event. Notes are untrusted plain text.

A required geocoder/feed failure, malformed provider answer or stale GDACS list
fallback yields 502 `DISASTER_CHECK_UNAVAILABLE` with `retryable: true` and no
`disaster_detected` field. A model failure does not have that effect. Coordinate
responses retain the shared boolean contract: any unavailable/stale feed with
no detection is a 502, while existing positive evidence may still be reported.

## Deadlines and deployment prerequisites

The shared request limit is 20 seconds, capped at Lambda time remaining minus
one second. Feed whole-answer limits remain eight seconds, geocoding four,
and lazy SSM loading four; they all use the smaller available request budget.
Only the main request thread parses/caches successful results. Late worker
answers cannot populate feed or credential caches. Budget exhaustion does not
put an otherwise healthy feed into backoff, preserving retryability.

Part 5 receives the remaining budget: at most 12 seconds, no call with less
than two seconds left, at most eight seconds per attempt with one retry. It
still relies on provider SDK timeout behavior; processing already-arrived data
is not preempted. An abandoned I/O worker cannot be killed and may finish in the
background; its result is ignored. This is not a guarantee of deployment timing.

Configure separately before live use:

- maps.co key: SSM SecureString `/dev/saayam/GenAI/geocoding/key`; optional
  `DISASTER_GEOCODING_KEY_PARAMETER` changes the parameter name, not the secret.
- Existing model keys: `/dev/saayam/GenAI/gemini/key` and
  `/dev/saayam/GenAI/groq/key`, as read by `utils/client.py`.
- Appropriate SSM/KMS permissions, AWS region and provider quotas. No key belongs
  in code or example files.
- Python 3.11 plus IANA timezone data. Package dependencies for Lambda's actual
  Linux architecture; local macOS tests do not validate the deployment wheel ABI.
- A suitable function timeout (about 30 seconds), API Gateway routing and caller
  throttling. Deployment, notification delivery and shared external caching are
  outside this change.

## Deterministic workflow examples and checks

```sh
python -m tools.replay_disaster_news
python -m tools.replay_disaster_news --verdict different
python -m tools.replay_disaster_news --verdict unavailable
python -m pytest -q tests/test_disaster_news*.py tests/test_disaster_geocoding.py tests/test_disaster_deadline_integration.py tests/test_disaster_cross_check.py tests/test_deadline.py tests/test_disaster_check*.py tests/test_gdacs*.py tests/test_usgs_earthquakes.py tests/test_feed_cache.py tests/test_geometry.py
python -m pytest -q
```

[Saved replay](examples/disaster_news_workflow.json) includes all three matches,
the publication-only unresolved input and no-match cases, with extraction,
coordinates, mock official record, model-call count and full final response.
Records in `tests/fixtures/disaster_news/workflow_cases.json` are explicitly
synthetic. The tool blocks network/real AWS access and uses fake model replies;
**this is not live API verification**. Existing recorded USGS/GDACS adapter and
news replays remain covered separately. Historical geometry replay is not a
reconstruction of an earlier fire footprint.

Validation results and implementation handoff notes are recorded in the
[PR #238 handoff comment](https://github.com/saayam-for-all/ai/pull/238#issuecomment-7566328424), rather than
maintained as separate repository handoff documents.

## Remaining limits

The bounded grammar does not parse arbitrary articles. Missing reference/timezone
context stays unresolved. GDACS covers qualifying Orange/Red records, not every
flood or fire; floods are forecasts, not observed water. Published polygons are
latest-known areas, not historical footprints or instantaneous fire fronts.
Geocoding requires a unique candidate but cannot independently prove a single
provider result is correct. Part 5 confidence is not a calibrated probability.
#256 polygon improvements were not imported. No live providers, AWS deployment
or alert delivery have been verified by this work.
