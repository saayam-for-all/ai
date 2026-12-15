# Changelog

Notable changes to the GenAI services. Each entry says what changed, why, and
**the behaviour difference a tester can observe** — the last part being the
reason this file exists rather than pointing at the commit log.

Format loosely follows [Keep a Changelog](https://keepachangelog.com/).
Entries are grouped by the issue they resolve, because that is the unit this
team works and reviews in.

## Unreleased

### Disaster Check — "Is Calamity" answer for the Request service — [#191](https://github.com/saayam-for-all/ai/issues/191), part 11

**Added**

- Every `200` to a `disaster_check` coordinate query carries `calamity_check`: `result`
  (`confirmed`, `unverified` or `unavailable`), `reason`, `calamity_type` and
  `matched_event_id`.
  *Observable difference:* a location inside an event a feed lists returns
  `"result": "confirmed"` naming that event; a quiet location with every feed
  answering returns `"result": "unverified"`.
- An optional `calamity_type` in the request (`flood`, `earthquake`,
  `wildfire` and a few other names for them).
  *Observable difference:* a reported flood where only an earthquake is
  listed is `unverified` with `reason: "other_event_found"`, and the
  earthquake is still in `events`. A type no feed covers, such as `cyclone`,
  is `unverified` with `reason: "type_not_covered"`. A `calamity_type` that
  is not text is a `400`.

**Unchanged**

- With nothing found and a feed down the answer is still
  `502 DISASTER_CHECK_UNAVAILABLE`, whatever type was claimed. Requests
  without `calamity_type` get the same fields as before, plus
  `calamity_check`.

### Disaster Check — news processing and Part 5 integration — [#191](https://github.com/saayam-for-all/ai/issues/191), part 4

**Added**

- Bounded English earthquake, flood and wildfire news parsing, unique-location
  geocoding, and matching against the existing USGS/GDACS adapters. Date-only
  and supported relative phrases retain timezone-aware ranges; publication
  time never supplies missing occurrence context.
  *Observable difference:* a uniquely matched active official event returns
  evidence and Gemini/Groq corroboration; unmatched, ambiguous or conflicting
  reports stay `unverified` with `disaster_detected: null` and no model call.
- One request budget for geocoding, lazy SSM loading, feeds and Part 5, using
  the deadline API from #296. Model outages keep authoritative findings;
  required-feed outages return retryable 502 errors without an all-clear.

**Changed**

- Empty, whitespace-only or null optional `news_snippet` values use the
  coordinate path. Nonblank news mixed with coordinate fields and invalid
  non-string snippets remain 400 errors.
  *Observable difference:* a coordinate request with `news_snippet: ""` or
  `news_snippet: null` checks all three feeds and does not call a model.
- Added deterministic unified-router, provider-failure and deadline tests;
  documented the supported grammar, time policies and deployment prerequisites.

### Disaster Check — one time limit per request — [#191](https://github.com/saayam-for-all/ai/issues/191), part 7

**Added**

- `services/deadline.py` limits a `disaster_check` request to 20 seconds for
  all its feeds together, or to 1 second less than the Lambda has left.
  *Observable difference:* a slow feed gives `502 DISASTER_CHECK_UNAVAILABLE`
  where the caller could get API Gateway's `504` or a killed function. With a
  3-second function timeout the `502` comes after about 2 seconds.
  *Observable difference:* events found before time ran out are reported, with
  the feeds that did not answer `unavailable` in `sources_checked`.

**Changed**

- A feed's 8-second timeout now covers its whole answer, not each wait for a
  piece of it.
  *Observable difference:* a feed that trickles for longer than 8 seconds is
  `unavailable`. Before, its answer was waited for, however long it took.
- A feed cut short because the request ran out of time is not paused for a
  minute.
  *Observable difference:* retrying the `502` at once asks that feed again.

### Disaster Check — smaller flood and wildfire zones — [#191](https://github.com/saayam-for-all/ai/issues/191), part 8

**Changed**

- A flood's or wildfire's `impact_zone` is now a smaller copy of the area
  GDACS publishes, made by the new `services/area_simplification.py`. It
  covers the whole published area and reaches at most 0.5 km beyond it
  (`TOLERANCE_KM`, chosen in review over the 1 km first proposed), and adds
  no edge longer than 20 km.
  *Observable difference:* a response with the recorded India flood in it is
  about a third of the size: its `impact_zone` has 3,677 positions instead
  of 11,568. A few positions in it are not GDACS's own: corners just outside an
  outward bulge, written to 5 decimal places.
  *Observable difference:* the advisory of such an event ends "drawn with
  fewer points, and reaches at most 0.5 km beyond it".
  *Observable difference:* `impact_zone_fallback.radius_km` is sized to cover
  the copy, so it can be slightly larger: 384.3 km rather than 384.2 km for
  the recorded India flood.
- Whether a flood or fire reaches the caller is still decided on the full
  published area.
  *Observable difference:* none in `disaster_detected`. Someone up to 0.5 km
  outside the published area can be inside `impact_zone`, but is not
  reported as in the flood unless their own radius reaches the area.
- If making the copy fails, the area is sent as published and a
  `WARNING: area not simplified` line is logged.

### Disaster Check — wildfires from GDACS — [#191](https://github.com/saayam-for-all/ai/issues/191), part 3

**Added**

- Wildfires, from GDACS, which takes them from the European Commission's
  Global Wildfire Information System. A burning fire is reported while its
  own grade, the highest it reached, is Orange or Red; a stopped fire while
  its latest update's grade is. No API key is involved.
  *Observable difference:* a burning fire that eased to Green is still
  reported, as `severe` or `extreme`, to callers in its burned area.
  Raised in the review of part 3.
  *Observable difference:* a location inside the burned area of a current
  Orange or Red fire answers `disaster_detected: true` with a `wildfire`
  event, and `sources_checked` has a third row, `GDACS` with
  `event_types: ["wildfire"]`.
- A fire's zone is the area GDACS reports burned, with
  `boundary_source: "authoritative"`. Holes in it are filled: unburned ground
  surrounded by fire is in the zone.
  *Observable difference:* against the recorded 2025 Palisades fire, a point
  2.6 km inside the burned area is in it; Santa Monica, inside the circle
  around the fire but 3.9 km from burned ground, is in it only once the
  caller's radius reaches 3.9 km.
- A fire counts until the end of the last day GDACS dates it, and while GDACS
  marks it as burning, with `expires_at: null`.
- The wildfire list is cached like the flood list, and each burned area by
  fire and update.
- Every later ring of a burned polygon must lie inside its first, checked
  position by position, since only the first is kept. Raised in the review
  of part 3.
  *Observable difference:* a burned area with a hole listed first, or with a
  second burned patch written as an extra ring, is a `502` near that fire
  rather than a zone missing burned ground.
- An error logged for the wildfire feed names the fire, or the request,
  that failed.
- `tests/fixtures/gdacs/`: every Orange and Red fire since 27 December 2024,
  and the burned areas of the two Los Angeles fires of January 2025 and of a
  Red fire in France in July 2026, recorded from GDACS.

**Changed**

- A negative answer now needs the wildfire feed to have answered too.
  *Observable difference:* a quiet location costs three feed requests when
  nothing is cached, not two, and a wildfire feed outage with nothing found
  is a `502`.
- A failing feed is named in the log with its event types, such as
  `GDACS (wildfire)`, since two feeds now come from GDACS.

### Disaster Check — caching — [#191](https://github.com/saayam-for-all/ai/issues/191), part 6

**Added**

- `services/feed_cache.py`: an in-memory cache for feed answers, kept by each
  running Lambda. USGS answers are reused for 1 minute, the GDACS flood list
  for 15 minutes and each affected area for 24 hours.
  *Observable difference:* a second request within those times asks no feed,
  and a negative answer no longer waits for GDACS each time.
- While GDACS cannot be reached, its last flood list stands in for up to
  6 hours, reported with `"status": "stale"` in `sources_checked`. It
  reports the floods it lists, but never backs a `false`: it may be missing
  a flood raised to Orange since, and a client reading only
  `disaster_detected` would not see that it was stale (raised by Sameer in
  the review of part 6). A GDACS that answers with something unreadable or
  incomplete is unavailable instead, never stood in for. An earthquake
  answer never stands in.
  *Observable difference:* during a GDACS outage, a location inside a flood
  from the earlier list is still detected; a quiet location is a `502`, as
  before caching.
- After a feed fails it is not asked again for 60 seconds, so callers are
  answered at once rather than each waiting 8 seconds.

**Changed**

- `retrieved_at` in `sources_checked` and `verified_by` is when the feed
  actually answered, not when the request came in. Raised by Sameer in the
  review of part 1.
- USGS is asked once for every magnitude 5+ earthquake worldwide in the last
  seven days, and each request keeps its own window and location. Results for
  any one location are unchanged when USGS's answer is readable. One
  unreadable event anywhere now makes USGS unavailable for every caller,
  where before it affected only callers whose query included it, so the
  logged error names the event, flood or request that failed.
- Each shared answer reaches back an hour more than the longest window, so
  a request made as midnight (or, for USGS, the hour) passes does not fetch
  a feed twice.
- A review status written in capitals (`REVIEWED`, as the Pacific Tsunami
  Warning Center writes it) is now graded `high`, like `reviewed`.
- `fetch_events` returns a `FeedAnswer` (events, when the feed answered,
  whether it is stale) instead of a list.
- The recorded USGS answers in `tests/fixtures/usgs/` are now worldwide ones;
  the 6 February 2023 answer holds the same 15 earthquakes as before.

### Disaster Check — floods from GDACS — [#191](https://github.com/saayam-for-all/ai/issues/191), part 2

**Added**

- Floods, from GDACS, the UN and European Commission disaster alert system.
  A flood is reported while the grade of its latest update is Orange or Red;
  a flood that has eased to Green is not. No API key is involved.
  *Observable difference:* a location inside the affected area of a current
  Orange or Red flood answers `disaster_detected: true` with a `flood` event,
  and `sources_checked` now lists GDACS beside USGS.
- A flood's zone is the affected area GDACS publishes, with
  `boundary_source: "authoritative"`, not a circle. Measured across 24
  floods, affected areas reached 5 km to 567 km from their centres.
  *Observable difference:* against the recorded India flood, Chennai, 265 km
  from its centre, is in it; Kochi, 74 km from any of its water, is not.
  `impact_zone_fallback` is drawn to cover the whole area, Kochi included,
  so it is for display only: alerts must use `impact_zone`. A response with
  a flood in it is about 200 to 350 KB.
- A flood GDACS marks as running is reported with `expires_at: null`. Its
  end date is only the date of its latest update, which can be days old.
- `services/geometry.py`: the distance from a point to a published area. The
  circle code moved here from `services/disaster_check.py`, unchanged.
- `tests/fixtures/gdacs/`: three responses recorded from GDACS, and the tests
  that replay them.

**Changed**

- A feed that returns a severity outside `minor`, `moderate`, `severe` and
  `extreme` is treated as unavailable. Before, the unknown value raised in the
  sort and the whole request became a `500`, including any earthquake found.
  Raised by Sameer in the review of part 1.
  *Observable difference:* none with today's two feeds, which only produce
  known values; a future feed that passes CAP's `Unknown` through can no
  longer take the others down.
- With two feeds, a GDACS outage with nothing found answers `502`
  `DISASTER_CHECK_UNAVAILABLE`, the same rule as a USGS outage. A negative
  answer costs one call per feed and takes a few seconds, because GDACS is
  slow; caching (part 6) is the fix.

### Disaster Check — coordinate query for earthquakes — [#191](https://github.com/saayam-for-all/ai/issues/191)

The first slice of #191. Not yet built: the news-snippet query, the LLM
cross-check, floods, wildfires, caching, and a deployed route.

**Added**

- `disaster_check`, a sixth service on the unified router. It takes a
  latitude and longitude and reports the earthquakes whose impact zone
  reaches that location, from the USGS feed. No API key is involved.
  *Observable difference:* `{"service": "disaster_check", "latitude": 37.07,
  "longitude": 37.38}` used to answer `400 Unknown service` and now answers
  `200` with `disaster_detected`.
- An explicit outage. With USGS unreachable, or answering with something
  unreadable (including an event whose magnitude or position is NaN or out of
  range), the response is `502` `DISASTER_CHECK_UNAVAILABLE` and the body
  has **no** `disaster_detected` field.
  *Observable difference:* an outage can be told apart from "nothing is
  happening" without reading a log.
- `sources_checked` on every `200`, naming the feeds consulted and the event
  types they cover. This is an addition to the contract in the issue: without
  it, `disaster_detected: false` from an earthquake feed reads as an all-clear
  for floods.
- A modelled impact zone for each event: a GeoJSON polygon, the
  centre-and-radius fallback, and `boundary_source: "modelled"`. The radius
  model and three other first-pass values are listed in the README as awaiting
  review.
- `tests/fixtures/usgs/` — two responses recorded from the live feed, and 127
  tests, most of which replay them.
- A request carrying `news_snippet` is answered `501`
  `NEWS_SNIPPET_NOT_SUPPORTED` rather than being answered from its
  coordinates with the snippet ignored.

**Changed**

- The router's `Unknown service` message now lists `disaster_check`.

### Token usage tracking & reasoning effort — [#194](https://github.com/saayam-for-all/ai/issues/194)

**Fixed**

- **LangChain reasoning token double counting in telemetry.** In standard LangChain
  (`ChatGroq`, `ChatGoogleGenerativeAI`), `output_tokens` already includes
  reasoning/thinking tokens, and `output_token_details.reasoning` is an itemized
  breakdown. Telemetry previously added reasoning tokens a second time unless reasoning
  strictly equaled completion tokens. `utils/token_usage.py` now avoids double-counting
  reasoning tokens while still adding reasoning if output tokens omit it.
- **Unbounded reasoning tokens in subject and answer generation.** The shared `groq_llm`
  model target in `utils/client.py` did not specify `reasoning_effort`, causing completion
  tokens on Groq's `gpt-oss-20b` (which defaults to medium reasoning effort) to spend
  hundreds of tokens on invisible reasoning. `utils/client.py` now explicitly pins
  `reasoning_effort="low"` on `ModelTarget`.

**Changed**

- `tools/measure_token_baseline.py` updated to build `groq_llm` via `client.create_chat_model`
  with `ModelTarget(reasoning_effort=GROQ_REASONING_EFFORT)`, ensuring measurement runs
  accurately reflect production model settings.

### Testing infrastructure — [#171](https://github.com/saayam-for-all/ai/issues/171)

**Added**

- `pytest.ini` — fixed `testpaths`, strict markers and strict config. `pytest`
  previously worked only by accident of filename discovery at the repository
  root and collected `__pycache__` noise.
- `tests/` — the loose root-level `test_*.py` files moved into one package,
  with `tests/conftest.py` providing shared fixtures (event builders, fakes for
  the model, the database and organization search, and a body reader that
  handles both integration styles) so tests stop re-declaring their own mocks.
- Kind markers on every test: `unit`, `contract`, `dataset`, `integration`,
  plus `slow` and `needs_network`. QA can now run a slice —
  `python -m pytest -m contract` — instead of the whole suite.
- **A network guardrail.** An autouse fixture fails any unmarked test that
  opens a URL. Some tests were reaching ipinfo.io and Nominatim live, so the
  suite's result depended on a third party's uptime and rate limits.
- `pytest-cov` and `requirements-dev.txt`, kept out of `requirements.txt` so
  the Lambda bundle does not carry test tooling.
- `tests/test_router.py` — 31 tests covering `lambda_handler`, which nothing
  tested before. Each service suite calls its own handler directly, so a
  routing mistake would have passed every test while breaking the deployed API.
- `tools/gen_test_catalogue.py` and the documentation set: `QA_RUNBOOK.md`,
  `TEST_CATALOGUE.md` (generated from the suite, so it cannot go stale),
  `COVERAGE.md` and `REGRESSION_AUDIT.md`.

**Fixed** — two defects the router tests surfaced:

- A **malformed request body returned `500`**. The router parsed the body before
  dispatch to find the service name and let `JSONDecodeError` escape. A client
  error reported as a server error is unactionable in an alert.
  *Observable difference:* `POST` with body `{not json` now returns **`400`**
  with `{"error": "Request body is not valid JSON"}` instead of a `500`. When
  the query string already names the service, dispatch proceeds and the routed
  handler reports the bad payload in its own error contract.
- The router's catch-all **returned the raw exception text to the caller**
  (`{"error": str(e)}`). Provider and driver messages quote the API key, the
  host and the connection string, so this path could hand a caller a
  credential. The individual handlers had been hardened; the router had not.
  *Observable difference:* an unexpected failure now returns
  `{"error": "Request failed"}` and the detail appears in CloudWatch only.

**Observable difference overall:** `python -m pytest` runs green from a clean
checkout with a stated count (**63** on this branch), in about a second rather
than five, with no network access required.

---

The three entries below describe work on separate branches, each with its own
pull request. They are recorded here so QA has one place to see what is
changing and what to verify. Full detail, including residual risk, is in
[`docs/testing/REGRESSION_AUDIT.md`](docs/testing/REGRESSION_AUDIT.md).

### Emergency Contacts — [#146](https://github.com/saayam-for-all/ai/issues/146) · PR [#175](https://github.com/saayam-for-all/ai/pull/175)

**Fixed**

- Resolution never crosses a border. A missing state or city falls back to that
  **same country's** general emergency line; an unresolvable country returns
  `404` with no numbers rather than another country's.
  *Observable difference:* request a country with a partial directory entry and
  you get that country's own general line flagged `is_fallback: true`, or a
  `404` — never US numbers.
- `AU` corrected from `"0"` to `"000"`. `"0"` is not dialable; Australia's
  Triple Zero had lost its leading zeros. `general_emergency` backfilled where
  it was missing.
- The `502`. Emergency Contacts is the only method on **PROXY** integration,
  which requires a string body; the error path returned an object, so API
  Gateway rejected our own response.
  *Observable difference:* forcing an error returns a `500` whose body is a
  JSON **string**, instead of an undiagnosable `502`.

**Added** — `docs/emergency_numbers_provenance.md` (every changed number traced
to an official source, plus the rule that a model may research a number but
never decide one, and is never called at request time); a `test` job in the
deploy workflow gating `build` and `deploy`; PRs run tests only and never touch
AWS.

### Generate Answer — [#169](https://github.com/saayam-for-all/ai/issues/169) · PR [#176](https://github.com/saayam-for-all/ai/pull/176)

**Changed**

- The database is a source, not a precondition. A payload carrying `subject`
  and `description` is answered **without opening a Postgres connection**.
  *Observable difference:* with the request store down, the More Information
  button works for any caller that sends the text it already has.
- `psycopg2` is imported lazily. At module scope, a packaging problem in that
  one compiled dependency took down every service in the deployment.

**Fixed**

- Error classification. `404` (no such request), `503`
  `REQUEST_STORE_UNAVAILABLE` with `retryable: true` (store down), `502`
  `ANSWER_GENERATION_FAILED` / `ANSWER_EMPTY` (model), `400` (bad payload).
  *Observable difference:* a model outage used to return `200` with the string
  `"Error: Failed to generate answer"` as the answer, rendered to the
  beneficiary as advice. It is now a `502`.
- Identifier aliases accept the spellings the web client sends.
- Errors no longer leak the DSN, host or API key; logging records payload key
  names, never values.

### Generate Answer — request table pluralization — [#169](https://github.com/saayam-for-all/ai/issues/169)

**Fixed**

- **The request lookup read a table that no longer exists.** The database team
  renamed `virginia_dev_saayam_rdbms.request` to `requests` in the live
  Virginia database on **2026-08-17**, as part of the pluralization tracked in
  [database#73](https://github.com/saayam-for-all/database/issues/73) and
  recorded in [CAPA#3](https://github.com/saayam-for-all/CAPA/issues/3). Our
  statement still named the singular table, so every lookup raised
  `UndefinedTable`.
  *Observable difference:* a More Information call that falls back to the
  database — one sending `user_id` and `req_id` without `subject` and
  `description` — returned `503 REQUEST_STORE_UNAVAILABLE` on **every** attempt
  since 17 August. It now reaches the row.
  Only the request table was in the rename set; `req_add_info`,
  `req_add_info_metadata` and `list_item_metadata` keep their singular names.

**Changed**

- **A stale statement is no longer dressed up as an outage.** A
  `psycopg2.ProgrammingError` — `UndefinedTable`, `UndefinedColumn` or a syntax
  error — is classified `schema_mismatch` and returns `500`
  `REQUEST_STORE_SCHEMA_MISMATCH` with `retryable: false`, instead of the
  retryable `503` used for a database that is down.
  *Observable difference:* this is why the rename went unnoticed for thirteen
  days. Every caller was told "store unavailable, please retry", so the
  signature looked like a database still being rebuilt rather than a query that
  had gone stale. The driver message still goes to CloudWatch only.
- The schema and request table names are read from `SAAYAM_DB_SCHEMA` and
  `SAAYAM_DB_REQUESTS_TABLE`. The DDL in `saayam-for-all/database` is applied to
  the live database by hand and lags it — the schema files on `dev` and `main`
  still create a singular `request` today — so a deployment has to be
  correctable without a code change if a rename lands or is rolled back.

**Added**

- `tests/test_request_db_schema.py` — 9 tests naming, in one reviewable place,
  every table and key column we depend on in another team's schema. Nothing in
  the suite executed this statement before: all endpoint tests mock the lookup
  at `_lookup_request`, which is precisely why a renamed table passed 190 green
  tests. Includes a guard on `req_user_id`, which the same wiki page lists as
  pending rename to `creator_id`.

### Generate Answer — owner column rename and schema drift — [#169](https://github.com/saayam-for-all/ai/issues/169)

The second half of the same migration. Pluralization was only one of the
changes applied to the live `requests` table; the entry above fixed the table
name, and the very next call failed on a column.

**Fixed**

- **`req_user_id` no longer exists.** It was renamed to `creator_id` and
  `beneficiary_id` / `lead_volunteer_id` were added alongside it, per
  [database#224](https://github.com/saayam-for-all/database/issues/224). Our
  statement both projected and filtered on the old name, so every
  database-backed lookup raised `UndefinedColumn`.
  *Observable difference:* a More Information call sending `user_id` and
  `req_id` returned `500 REQUEST_STORE_SCHEMA_MISMATCH` on every attempt. It
  now reaches the row.
- **Both owner columns are matched.** `creator_id` and `beneficiary_id` are
  different people — the creator raised the request, the beneficiary is who it
  is for. The web client resolves the `user_id` it sends from whichever its
  page happens to hold, so filtering on one alone returned "no request found"
  for a large share of real traffic.

**Added**

- **Schema introspection.** The statement is now built from what
  `information_schema` reports the request store actually has, resolved once
  per Lambda container and cached per schema. A renamed optional column is
  projected as `NULL`; a missing additional-info table drops the join; a
  singular `request` table with `req_user_id` — which the DDL repository and
  the Ireland region scripts still describe — produces the old statement
  instead of an outage.
  *Observable difference:* neither of the two renames that took this endpoint
  down would have taken it down under this code.
- **A degraded answer instead of a dead end.** When the request store cannot
  be read and the person has asked a follow-up question, that question is
  answered on its own and the response carries `source: "conversation"` and
  `degraded: "<code>"`. The failure is still logged to CloudWatch and still
  named in the response.
  *Observable difference:* mid-conversation, a store outage now produces an
  answer marked as general rather than an error dialog.
- **A presentable `message` on store-failure responses**, so a client can show
  the person something human. Deliberately not called `answer`: it is never
  advice and must never be rendered as any.
- **The additional-info join is finally read.** `req_add_info` and its metadata
  have been fetched on every lookup since this endpoint was written and the
  result was discarded. The answers the beneficiary filled in now reach the
  model as request context.
  *Observable difference:* answers reference details from the request form —
  household size, dates, documents held — that were previously invisible to the
  model.
- `gender` and `age` are passed through to the prompt builder when the caller
  sends them. The builder has always accepted them; the handler never sent
  them.

**Changed**

- Two new operator overrides beside the existing `SAAYAM_DB_SCHEMA` and
  `SAAYAM_DB_REQUESTS_TABLE`: `SAAYAM_DB_REQUEST_OWNER_COLUMNS` (comma
  separated) pins the owner predicate, and `SAAYAM_DB_SCHEMA_INTROSPECTION=off`
  disables discovery. Configuration still beats discovery so an incident can be
  handled without a release; a pin that names a column the database no longer
  has degrades to the discovered set rather than breaking.

**Security**

- The owner predicate is never dropped. If a schema is ever found with no
  recognised owner column the lookup fails closed with `schema_mismatch`,
  rather than widening to `WHERE req_id = %s` and handing any request to
  anyone holding its id.
- The degraded path is not reachable from `not_found`. A request that does not
  exist, or does not belong to the caller, is still a `404` even when a
  follow-up question is present — otherwise a guessed `req_id` would be
  answered on the strength of the question alone.

**Added — tests** (`tests/test_request_db_schema.py`, `tests/test_generate_answer.py`)

- 249 tests pass, up from 190. Coverage 65%, up from 56%;
  `utils/request_db.py` 84%, `lambda_function.py` 93%.
- The guard written in the previous entry did its job: the test asserting
  `WHERE r.req_user_id = %s` failed on the first run after the rename landed,
  naming the WHERE clause. It has been rewritten to assert the current columns
  and now records that history.
- New coverage for every degradation path — rolled-back database, missing
  optional column, missing join tables, introspection denied, introspection
  disabled, stale operator pin, two regions with different layouts — and for
  every refusal: no request table, no owner column, no `req_desc`.
### Generate Answer — follow-up questions — [#183](https://github.com/saayam-for-all/ai/issues/183)

**Fixed**

- **The chat answered the original request instead of the follow-up question.**
  The More Information modal appends the person's new question to
  `conversation_history` and sends nothing else, so from the second turn
  onwards the last entry of the transcript *is* the question. The service put
  it one turn upstream and made the final message
  `Subject: <subject>\nQuestion: <original description>` — and the final
  message is the one a model answers. Every follow-up was therefore answered as
  if the person had re-asked their request.
  *Observable difference:* asking "which documents do I need to bring?" used to
  return another general answer about the original request. It now answers the
  question. Demonstrated before and after on the same payload:

  ```
  before  'Subject: Need help with fixing wooden cabinet\nQuestion: Need help with tiling wooden cabinet'
  after   'Which documents do I need to bring?'
  ```

  The request itself is still given to the model — as background appended to
  the system prompt, which is where context belongs rather than in the position
  the model treats as the question.
- **A transcript that was not a list raised `TypeError` from inside the
  service.** The handler drops a non-list before it gets there, but this is a
  public service method and the data team's aggregator invokes the package
  directly, so it cannot assume a caller has checked.

**Changed**

- Single-shot behaviour is unchanged, deliberately and byte-for-byte: with no
  history — the opening click, and the aggregator's direct invoke — the prompt
  is exactly what it was, and the request-context block is not added at all.

**Security**

- A `system` role in the client transcript is still dropped, so a caller cannot
  replace the instructions the answer is generated under. This was already true
  and is now covered by a test, because the follow-up path is a second place
  that reads the transcript.

**Added**

- Bounds on what a client transcript can spend: `MAX_HISTORY_MESSAGES` (20
  most recent turns) and `MAX_MESSAGE_CHARS` (4000 per message). The modal
  enforces five questions and 250 characters in the browser, which is a UI
  convenience, not a limit anyone else is held to. Trimming never removes the
  question being asked.
- `tests/test_answer_conversation.py` — 21 tests over the exact message list
  that would be sent to the provider. Nothing in the suite asserted prompt
  assembly before, which is why a wrong final turn passed 200 green tests.
  Includes the regression test for this defect, the single-shot prompt asserted
  literally, transcript hygiene (non-dict entries, unknown roles, blank turns,
  a trailing assistant turn) and the Groq→Gemini fallback on a follow-up.

### Organizations search — [#170](https://github.com/saayam-for-all/ai/issues/170) · PR [#177](https://github.com/saayam-for-all/ai/pull/177)

**Added**

- A Gemini fallback. Answer generation had had one since the model migration in
  #150; organization search had none, so a single Groq outage emptied the tab.
  *Observable difference:* with Groq unavailable, results still return.
- `normalize_organization()` guarantees all 13 names in `ORGANIZATION_FIELDS`
  on every row, with rating, size and org type coerced to stable types.

**Fixed**

- A total provider outage returned an empty success. It is now `502` with
  `code: ORG_SEARCH_UNAVAILABLE` **and** `organizations: []`, so an outage is
  distinguishable from "no results" while the tab still renders.

**Documented** — this endpoint is the GenAI half of `orgAggregatorList`, which
answers open question **D15** in the BRD. Its envelope and field names are a
contract a consumer in another repository depends on.
