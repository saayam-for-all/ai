# Part 4: news-snippet processing (#191)

This branch supports a bounded English report grammar for earthquakes, floods
and wildfires. It matches authoritative records; it does not complete Part 5's
LLM extraction/corroboration or the rest of issue #191. It adds no deployment,
notification delivery or automated alerts.

## Integration checked before implementation

On 11 November 2026, `git fetch origin` and GitHub PR inspection showed:

| PR | Head revision inspected | State/base |
|---|---|---|
| [#218 floods](https://github.com/saayam-for-all/ai/pull/218) | `00e2792` | Open, targets `feature/issue-191-disaster-detection` |
| [#221 caching](https://github.com/saayam-for-all/ai/pull/221) | `0f7fa37` | Open, stacked on the flood branch |
| [#233 wildfires](https://github.com/saayam-for-all/ai/pull/233) | `0a36442` | Open, stacked on the caching branch |
| [#238 this branch](https://github.com/saayam-for-all/ai/pull/238) | `6852d14` before this work | Open, targets the shared feature branch |

The shared branch was still `4aa8098`, with USGS only. The working tree was
clean and this branch matched its remote before editing. No stacked branch was
merged. Instead, four required modules were reused at their **existing paths**
from `0a364422d9409e693c364e8f46a53ada9e9a2d48`: `gdacs_floods.py`,
`gdacs_wildfires.py`, `feed_cache.py`, and `geometry.py`. The flood/cache/geometry
code there includes the current #221 review updates. Apart from two explicit
FL event-type checks added to the flood parser, these modules are unchanged
from that revision. This is dependency reuse, not another GDACS implementation.
Future integration must reconcile with the current versions of those PRs;
these PRs are still under review.

Their recorded GDACS fixtures and adapter/geometry tests are reused too. Cache
tests cover the generic cache and GDACS settings; the upstream USGS-cache
settings test is inapplicable because USGS caching was not imported. Shared
fixtures add URL-routed HTTP recordings and clear caches around every test.
Existing tests were not weakened. Neither `lambda_function.py` nor
`disaster_geocoding.py` needed changes. The current coordinate `FEEDS` remains
USGS-only: activating coordinate floods/wildfires belongs to those other PRs.

## Supported requests

Inputs below illustrate syntax; they are **not claims that these events
occurred**. A live confirmation still needs exactly one matching active record.

```json
{
  "service": "disaster_check",
  "news_snippet": "A severe flood affected Chennai, India, on November 5, 2026.",
  "timezone": "Asia/Kolkata"
}
```

```json
{
  "service": "disaster_check",
  "news_snippet": "A wildfire was reported near Los Angeles, California, on November 6, 2026.",
  "timezone": "America/Los_Angeles"
}
```

```json
{
  "service": "disaster_check",
  "news_snippet": "A wildfire was reported near Los Angeles, California yesterday.",
  "reference_at": "2026-11-07T18:00:00Z",
  "timezone": "America/Los_Angeles",
  "published_at": "2026-11-07T18:30:00Z"
}
```

```json
{
  "service": "disaster_check",
  "news_snippet": "A magnitude 6.5 earthquake struck near Tokyo, Japan on 2026-11-04T01:00:00Z.",
  "published_at": "2026-11-04T02:00:00Z"
}
```

The entire snippet (at most 2000 characters) must describe a single report:

- Earthquake: `[A] magnitude <number>|M <number> earthquake
  struck|hit|occurred near|in <place>`.
- Flood/wildfire: `[A] [severe] flood|wildfire|forest fire
  affected|struck|hit [near|in] <place>`, or
  `[A] [severe] flood|wildfire|forest fire was reported near|in <place>`.
- Optional ending: `on|at <ISO timestamp with explicit offset/Z>`,
  `on <YYYY-MM-DD>`, `on <Month D, YYYY>`, or a supported relative phrase.
  A comma before `on` and a final period are allowed.

Unsupported prose, negation, conditions, additional sentences, conjunctions
joining locations, and multiple event types remain unresolved. No LLM is used
to interpret broader wording. A missing time is never filled from the feed,
publication date, machine clock or geocoded location.

## Occurrence time, reference time and publication

All rendered instants are UTC. ISO timestamps require a timezone; fractional
seconds remain unsupported. Date-only descriptions require an explicit IANA
`timezone` and produce a half-open calendar-day range in
`extracted.occurrence_time_range`. Their `occurred_at` remains null.

Relative phrases require **both** `reference_at` and `timezone`. The caller
must supply an independently trusted reference timestamp, for example verified
article context from its ingestion backend. The API validates its format and
rejects future values; it cannot authenticate the provenance of caller metadata.
Do not copy a model's guessed timestamp or arbitrary article text into this
field. There is no fallback to request time or `published_at`.

| Phrase | Local-calendar interval |
|---|---|
| Yesterday | Previous local midnight to today's midnight |
| This morning | Today's midnight to noon, capped at `reference_at` |
| Last night | Previous day 18:00 to today 06:00, capped at `reference_at` |
| Earlier today / today | Today's midnight to `reference_at` |

These are explicit parsing conventions, not inferred precise occurrence times.
Calendar arithmetic occurs in the supplied timezone before UTC conversion, so
23- and 25-hour DST days remain correct. Endpoints are exclusive. Empty or
unrepresentable ranges remain unresolved. A current-day range is bounded by
request time and, if supplied, publication time; this only narrows impossible
future occurrences and never supplies a missing occurrence.

`extracted.published_at`, `reference_at`, `time_text`, `occurred_at`, and
`occurrence_time_range` remain separate. Earthquake reports with day-wide or
relative ranges are still unresolved: their matching rule requires a precise
instant. Invalid metadata yields 400; missing context yields unresolved 200.

## Authoritative matching rules

| Report | Spatial rule | Temporal rule | Other fields |
|---|---|---|---|
| Earthquake | Epicentre within 50 km of geocoded place | Origin within 15 minutes of precise reported time; active now | Magnitude >=5, <=10; difference <=0.3 |
| Flood | Place inside GDACS affected polygon | GDACS activity interval contains the reported instant or the **entire** possible range; active now | Latest episode Orange/Red, inherited adapter policy; no magnitude threshold |
| Wildfire | Place inside GDACS burned polygon | Same full-containment rule; active now | Running fires use highest Orange/Red grade, finished fires use latest grade in the adapter; no magnitude threshold |

All occurrences must begin within the last 168 hours and cannot start in the
future or after publication. Finished/expired records cannot confirm a current
alert. Running GDACS records have `expires_at: null`; the adapter's end date is
only its latest update date while running. Future starts are not matches.
Only the required type's feed is called. Zero matches, wrong type/location,
conflicting timing or multiple matching records remain unresolved.

GDACS gives daily activity intervals rather than an earthquake-like origin
instant, so exact-day overlap or a nearby centre alone does not establish a
match. The centre-distance limits (1000 km flood, 500 km wildfire) bound area
retrieval only; the published polygon decides. No matching radius or magnitude
is borrowed from earthquakes. Flood holes remain dry/excluded; wildfire holes
are filled by the upstream adapter to include unburned ground surrounded by
fire. The fallback covering circle is display-only and must not replace the
published polygon for victim/volunteer spatial queries.

Only exactly one match returns `status: matched`, `disaster_detected: true`,
the authoritative event, and `verified_by` evidence. GDACS responses preserve
the actual feed retrieval time and authoritative geometry. Confidence is the
adapter's grade (flood medium: forecast; wildfire high: mapped satellite area),
not a calibrated probability or independent verification of every snippet word.
Severity, headline, zone, advisory, URL and confidence come from the feed, not
the snippet's adjectives. `llm_cross_check` stays null.

Unresolved results retain `disaster_detected: null`, `confidence: unverified`,
empty events, a reason, extracted fields and the not-an-all-clear advisory.
Consumers must require exact boolean true to treat a result as a detection.
The Lambda response body remains an object for both direct and routed calls.
A required feed/geocoder outage or malformed answer returns 502
`DISASTER_CHECK_UNAVAILABLE`, without a misleading detection boolean. A stale
GDACS list fallback is rejected even if it contains a candidate match; it is
not silently relabelled fresh. Fresh cache entries retain their true fetch
stamp. Immutable geometry for the same episode uses the existing versioned
area cache. USGS list-returning behavior is unchanged.

## Providers and limitations

Geocoding reuses the existing maps.co adapter. Store its key as an SSM
SecureString at `/dev/saayam/GenAI/geocoding/key`, or configure the parameter
name using `DISASTER_GEOCODING_KEY_PARAMETER`. The Lambda role needs
`ssm:GetParameter` and applicable KMS decrypt access. Only the extracted place
is sent; credentials stay in the Authorization header. Loading is lazy, with
bounded timeouts. The adapter accepts exactly one candidate; unknown/multiple
candidates remain unresolved. A unique but incorrect provider result cannot be
independently identified here. No country or timezone is guessed from it.

GDACS adapters are public and require no key. They retain upstream pagination,
malformed-payload and episode-ID checks, cache lifetimes and backoff. Cached
lists are shared per warm Lambda, not globally; cold starts clear them.
Only qualifying Orange/Red records are covered, so this cannot verify every
real flood or wildfire. Geometry is the latest published area, not a historical
footprint at the reported occurrence; whole-interval matching is deliberately
strict and can reject legitimate vague reports. Forecast floods are not ground
observations. No live provider smoke test, deployment, broader NLP, Gemini
cross-check or complete disaster-confidence model is claimed. The runtime must
provide IANA timezone data for calendar/relative parsing.

## Deterministic tests and fixture provenance

```sh
.venv/bin/python -m pytest -q tests/test_disaster_news*.py tests/test_disaster_geocoding.py tests/test_disaster_check*.py tests/test_usgs_earthquakes.py tests/test_gdacs_*.py tests/test_feed_cache.py tests/test_geometry.py
.venv/bin/python -m pytest -q
```

The imported GDACS recordings are unchanged: India/China flood list and areas,
Orange/Red wildfire list, and Palisades/Eaton/France burned areas. Flood tests
explicitly set the recorded India's latest grade from Green back to Orange;
integration tests also override `iscurrent` to exercise ongoing records with
frozen clocks. Those changes are **test-only synthetic overrides**, not proof
of current disasters. Palisades' recording is a later published burned area;
replaying it is not a reconstruction of the footprint at an earlier date.
No test reaches live providers or requires SSM/model credentials.

Final validation (Python 3.14.8, mocked providers):

- Focused disaster suite: **505 passed**.
- Complete `.venv/bin/python -m pytest -q`: **1000 passed**.
- CI application coverage scope (`lambda_function`, `services`, `utils`):
  **1000 passed, 94.40% coverage**, exceeding the 90% gate.
- News matching: **97%** line/branch aggregate coverage; both GDACS adapters:
  **100%**. `disaster_check.py` and geocoding remain **100%**.
- Diff whitespace checks passed. No live API or deployment test was performed.
- Bandit was not available in the existing environment and was not run.

The exact coverage command was:

```sh
COVERAGE_FILE=/private/tmp/issue191-coverage .venv/bin/python -m pytest -q tests --cov=lambda_function --cov=services --cov=utils --cov-report=term --cov-fail-under=90
```

New coverage adds
recorded flood/wildfire matches, missing/ambiguous/incorrect locations, absent
and vague times, no/multiple/expired/conflicting records, type/ID safety,
provider failures, stale data and honest retrieval stamps, API response shapes,
relative phrases and DST. Original earthquake and coordinate tests stay intact.
