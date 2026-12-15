# Saayam For All AI Services (AWS Lambda)

A suite of serverless backend services built on AWS Lambda that provides context-aware AI capabilities, classification, search, and emergency contact resolution for the Saayam platform.

These services run independently as separate Lambda functions or under a single unified routing Lambda function.

---

## Architecture & Deployment Model

This codebase supports two hosting paradigms:
1. **Unified Endpoint Routing**: Routing all service requests through a single entry point (`lambda_function.lambda_handler`) using a `"service"` selector parameter.
2. **Independent Microservices (Recommended)**: Deploying five separate AWS Lambda functions sharing the same deployment package, each pointing to its own dedicated handler entry point.

### Handlers & Configurations

| Lambda Service | Entry Point Handler | Recommended Memory | Recommended Timeout |
| :--- | :--- | :--- | :--- |
| **Predict Category** | `lambda_function.predict_category_handler` | 256 MB | 15 seconds |
| **Generate Subject** | `lambda_function.generate_subject_handler` | 256 MB | 15 seconds |
| **Generate Answer** | `lambda_function.generate_answer_handler` | 1024 MB | 60 seconds |
| **Emergency Contacts** | `lambda_function.emergency_contacts_handler` | 256 MB | 15 seconds |
| **More Organizations** | `lambda_function.search_orgs_handler` | 512 MB | 45 seconds |

---

## Project Structure

```text
ai/
├── .github/workflows/
│   └── deploy_aws_lambda.yml      # CI/CD pipeline deploying all 5 functions in parallel
├── services/
│   ├── disaster_check.py          # Disaster check: which events reach a location, and their impact zones
│   ├── usgs_earthquakes.py        # USGS earthquake feed adapter for disaster_check
│   ├── emergency.py               # Emergency contact geolocation and lookup logic
│   ├── emergency_numbers.json     # Global emergency numbers database by country/state/city
│   └── classification_service.py  # Category prediction algorithms
├── utils/
│   ├── categories.py              # Category mappings
│   ├── categories_with_description.py # Category description mappings
│   ├── client.py                  # SSM Parameter Store LLM client bootstrap (Groq/Gemini)
│   ├── generate_answer_service.py # Core answer generation service
│   ├── request_db.py              # Database request details fetcher
│   ├── search_orgs.py             # More Organizations (search nonprofits/for-profits)
│   └── subject_generator.py       # Subject line generation service
├── lambda_function.py             # Entry points for all AWS Lambda functions
├── requirements.txt               # Pipeline dependencies
└── README.md                      # This file
```

---

## Environment & Secrets Configuration

All services leverage **AWS SSM Parameter Store** (and IAM Roles) to access keys rather than exposing them as raw environment variables.
* **SSM Parameter Names**:
  - `/dev/saayam/GenAI/groq/key` (Groq API Key)
  - `/dev/saayam/GenAI/gemini/key` (Gemini API Key)

---

## Service Details & curl Test Cases

### 1. Predict Category
Classifies description text into a ranked list of help categories.

#### request Payload
```json
{
  "description": "Need help with tutoring in math"
}
```

#### curl Command
```bash
curl -X POST https://<api-gateway-url>/predict-category \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Need help with tutoring in math"
  }'
```

---

### 2. Generate Subject
Generates a short, descriptive subject line from a user's request details.

#### request Payload
```json
{
  "description": "Need help finding and leasing the best apartment  in San Jose under 1500$ budget"
}
```

#### curl Command
```bash
curl -X POST https://<api-gateway-url>/generate-subject \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Need help finding and leasing the best apartment  in San Jose under 1500$ budget"
  }'
```

---

### 3. Generate Answer
Generates a structured, context-aware response to a help request. Backs the
**More Information** button on the Request Details page.

The database is a *source* of the request text, not a precondition. Send the
text you already have and the request row is never read; send identifiers and
the row is read to fill in what is missing. See issue #169.

#### request Payload — text supplied by the caller (no database read)
```json
{
  "subject": "Need winter coats",
  "description": "Two children, no warm clothing, snow forecast next week.",
  "location": "Chicago",
  "category": "Clothing",
  "conversation_history": []
}
```

#### request Payload — looked up from the request row
```json
{
  "user_id": "SID-00-000-02-356",
  "req_id": "REQ-00-000-000-0377",
  "conversation_history": []
}
```

`user_id` also accepts `userId`, `req_user_id`, `beneficiary_id`,
`beneficiaryId` and `userDBid`. `req_id` also accepts `request_id`,
`requestId` and `id`, which is what the Request Details page holds. At least
one of the two payload styles must be satisfied: either `subject` **and**
`description`, or `user_id` **and** `req_id`.

#### Response
```json
{ "answer": "<markdown>", "source": "request" }
```

This method uses **non-proxy** integration, so the client reads
`response.body.answer`. `source` is `"request"` when the text came from the
payload and `"database"` when it came from the request row.

| Status | Meaning |
|---|---|
| 200 | Answer generated |
| 400 | Neither text nor identifiers supplied, or the body is not a JSON object |
| 404 | No request row for that `user_id` / `req_id` |
| 503 | `REQUEST_STORE_UNAVAILABLE` — Postgres is down; retryable |
| 502 | `ANSWER_GENERATION_FAILED` / `ANSWER_EMPTY` — the model failed |

A model failure is never reported as a 200. Driver-level database errors are
logged to CloudWatch and never returned to the caller.

#### What the client must do with each status

| Status | Client behaviour |
| --- | --- |
| `200` | Render `answer`. It is markdown. |
| `400` | A payload bug — the request did not carry text *or* identifiers. Do not retry unchanged. |
| `404` | The request genuinely does not exist. Do not retry. |
| `503` | Postgres is down. The body carries `"retryable": true` — offer a retry rather than showing a permanent failure. |
| `502` | Answer generation failed. Show "couldn't generate an answer", **not** the raw body. |

The old behaviour returned `200` with the literal string
`"Error: Failed to generate answer"` in `answer`, which the page rendered to
the beneficiary as if it were advice, and which hid model outages from every
metric. Clients must stop treating a `200` as proof of a usable answer and
must branch on the status code.

**Send the text when you have it.** The Request Details page already displays
`subject` and `description`, so passing them means the answer does not depend
on the request store being up at all. Sending only identifiers makes the call
fail whenever Postgres is unavailable.

#### Operational notes

`utils/request_db.py` imports `psycopg2`, a compiled C extension, and is
imported **lazily** inside the lookup rather than at module scope. At module
scope a packaging problem in that one dependency took down every service in the
deployment — including `predict_category` and `emergency_contacts`, which never
touch the database — before any handler code could run.

The handler logs the **key names** of the payload and never its values. A help
request description carries health, housing and financial detail, and the
headers carry the caller's token.

`.github/scripts/deploy_lambda.sh` verifies the deployed function's Python
runtime and fails the deploy on a mismatch, because a silent runtime drift is
how the `psycopg2` breakage reached production in the first place.

#### Regression tests covering this service

| File | Proves |
| --- | --- |
| `test_generate_answer.py` | Every row of the status table above; that a payload carrying text performs **no** database call; that all identifier aliases resolve; and that no API key, host or provider name appears in any error body. |
| `test_client_imports.py` | The module imports without the database driver present, so one dependency cannot take down the other services. |

#### curl Command
```bash
curl -X POST https://<api-gateway-url>/generate-answer \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "SID-00-000-02-356",
    "req_id": "REQ-00-000-000-0377",
    "conversation_history": []
  }'
```

---

### 4. Emergency Contacts
Resolves matching emergency numbers based on query parameters (latitude/longitude, zipcode, or IP geolocation).

#### request Payload (Body or Query string)
```json
{
  "zip": "95112",
  "country": "US",
  "language": "en"
}
```

#### curl Command (POST)
```bash
curl -X POST https://<api-gateway-url>/emergency-contacts \
  -H "Content-Type: application/json" \
  -d '{
    "zip": "95112",
    "country": "US",
    "language": "en"
  }'
```

#### curl Command (GET query fallback)
```bash
curl -X GET "https://<api-gateway-url>/emergency-contacts?zip=95112&country=US&language=en"
```

#### Response

```json
{
  "services": {
    "general_emergency": { "dial_number": "112", "display_number": "११२", "source": "directory", "is_fallback": false },
    "fire":              { "dial_number": "101", "display_number": "१०१", "source": "directory", "is_fallback": false },
    "women_helpline":    { "dial_number": "112", "display_number": "११२", "source": "general_emergency_fallback", "is_fallback": true }
  },
  "language": "hi",
  "country": "IN",
  "match_level": "country",
  "resolved_location": { "country": "IN" }
}
```

- `dial_number` is always ASCII and is what a click-to-call link must use.
  `display_number` is the same number in the requested language's numerals.
- `is_fallback` is `true` when the directory holds no entry for that service in
  that country and the country's own general emergency line is being returned
  instead. Label those rows as a general emergency line rather than presenting
  them as the specific service.
- Numbers never cross a border. If the country cannot be resolved, or the
  country is not in the directory, the endpoint answers `404` rather than
  returning another country's numbers. **Clients must render "unavailable" in
  that case and must not substitute a default of their own** — a hardcoded
  `911` or `988` is the safety violation described in
  [issue #146](https://github.com/saayam-for-all/ai/issues/146).
- Pass `service=<name>` to request a single service. Recognised names are
  `general_emergency`, `police`, `ambulance`, `fire`, `disaster_management`,
  `women_helpline` and `suicide_helpline`.

Provenance for the numbers in `services/emergency_numbers.json` is recorded in
[`docs/emergency_numbers_provenance.md`](docs/emergency_numbers_provenance.md).

#### Status codes

| Code | Meaning | What the client should do |
| --- | --- | --- |
| `200` | Numbers resolved for the requested country. | Render them. Label any row with `is_fallback: true` as a general emergency line. |
| `404` | The country could not be resolved, or is not in the directory. **No numbers are returned.** | Render "unavailable". **Never substitute a default.** |
| `500` | The lookup itself failed. Body is `{"error": "Emergency services lookup failed"}`. | Render "unavailable" and retry. Detail is in CloudWatch, deliberately not in the response. |

This method is the only one on **Lambda PROXY integration**, so its body is a
JSON **string**. Returning an object body here is what made API Gateway reject
our own response and surface an undiagnosable `502` — the failure reported in
[issue #146](https://github.com/saayam-for-all/ai/issues/146). Every path,
including the error paths and the router fallback, now goes through
`_proxy_response`.

#### Resolution order

`lat`/`lng` (reverse geocoded) → `zip`/`city`/`state` (geocoded) → bare `city`
matched in the directory, but **only when exactly one country contains it** →
caller IP. An explicit `country` overrides all of the above and **discards**
finer-grained fields resolved elsewhere, so a city belonging to a different
country cannot match by coincidence.

Within a country: the requested state or city entry, else that **same
country's** `general_emergency` line, marked `is_fallback: true`. There is no
step that leaves the country.

#### Known limitation

`country` is matched as an **ISO 3166 alpha-2 code** (`DE`, `IN`, `BR`).
Full country *names* resolve only through a small alias map covering the United
States, India, the United Kingdom and the UAE, so `?country=DE` resolves but
`?country=Germany` returns `404`. This is pre-existing behaviour and it fails
*safely* — no numbers rather than the wrong country's — but callers should send
the alpha-2 code. Widening this is tracked as remaining work on issue #146.

#### Regression tests covering this service

| File | Proves |
| --- | --- |
| `test_emergency_dataset.py` | Every entry in the shipped directory is well-formed: no empty or undialable value, no number belonging to another country. |
| `test_emergency_locale.py` | Resolution order, within-country fallback, `is_fallback` flagging, per-service match level, and numeral localisation. |
| `test_response_contract.py` | The proxy envelope, including on the error paths, so the `502` cannot come back. |

---

### 5. More Organizations
Returns 6 verified organizations (3 nonprofit, 3 for-profit) close to the user's location related to their request.

**This endpoint has a second consumer outside this repository.** The data
team's `saayam-org-aggregator` serves `v1/ml/orgAggregatorList` for the Request
Details **Organizations** tab, and reaches this function by direct
`lambda.invoke` rather than through API Gateway:

```python
# saayam-for-all/data : data-engineering/src/saayam-org-aggregator/helpers.py
response = lambda_client.invoke(
    FunctionName="More_Org_GenAI_Py_v3126",
    Payload=json.dumps({"subject": ..., "description": ..., "location": ...}),
)
orgs = pd.DataFrame(json.loads(response["Payload"].read())["body"]["organizations"])
```

Two things follow, and both are pinned by `test_org_search_contract.py`:

* `body` **must stay a JSON object**, not a string. Serialising it breaks the
  Organizations tab from a different repository (this is what PR #165 would
  have done before PR #166 reverted it).
* The field names below are a **contract**, not an implementation detail.
  Renaming or dropping one is a cross-team change. See issue #170.

#### request Payload
```json
{
  "subject": "shelter",
  "description": "i am on the streets now i dont have a place to stay please help",
  "location": "San Jose, CA",
  "category": "Housing"
}
```

`subject` and `location` are optional — `location` defaults to
`"United States"`. `category` is optional and, when the aggregator passes the
one it already resolved for its database half, seeds the `causes` field.

#### Response
```json
{
  "organizations": [
    {
      "organization_name": "Second Harvest Food Bank",
      "org_type": "nonprofit",
      "size": "large",
      "rating": 4.8,
      "location": "San Jose, CA",
      "contact": "+1-408-555-0100",
      "email": "info@example.org",
      "source": "https://www.charitynavigator.org/example",
      "web_url": "https://example.org",
      "mission": "...",
      "description": "...",
      "relevance": "...",
      "causes": "Food Security"
    }
  ]
}
```

Every field in `utils.search_orgs.ORGANIZATION_FIELDS` is present on every row,
even when the model omits it, so a caller building a DataFrame never gets a
ragged frame. `rating` is always a float clamped to 0.0–5.0 with one decimal
(a 0–100 source score is divided by 20); `size` is `small`/`medium`/`large` or
empty; `org_type` is `nonprofit`/`for-profit` or empty.

| Status | Meaning |
|---|---|
| 200 | Organizations found |
| 400 | `description` missing |
| 502 | `ORG_SEARCH_UNAVAILABLE` — every model provider failed |

The search tries **Groq first, then Gemini**. A single-provider outage no
longer takes the Organizations tab down. `organizations` is present as `[]`
even on the error responses, so a caller that reads it before checking the
status gets an empty list rather than a `KeyError`.

#### This endpoint is the GenAI half of `orgAggregatorList`

The data team's `saayam-org-aggregator` Lambda invokes this function directly
behind `v1/ml/orgAggregatorList` and reads `payload["body"]["organizations"]`.
That makes the envelope and the field names a **contract**, not an
implementation detail. Two consequences:

- The body stays a JSON **object**. This method is on **non-proxy**
  integration, so API Gateway returns the structure as-is and the caller reads
  `body.organizations` directly. Serialising the body to a string here would
  turn every one of those reads into `undefined`.
- The 13 names in `utils.search_orgs.ORGANIZATION_FIELDS` are fixed. Renaming
  or dropping one silently breaks a consumer in a different repository, so
  `test_org_search_contract.py` pins them.

This answers open question **D15** in the BRD for
[issue #170](https://github.com/saayam-for-all/ai/issues/170): the Lambda GenAI
owes for `orgAggregatorList` is this one, `search_orgs`.

The service is reachable under `search_orgs`, `search_org` and
`find_nonprofits`.

#### Normalisation rules and their edges

Model output is prose, so every row is coerced before it leaves:

| Field | Rule |
| --- | --- |
| `rating` | Float clamped to `0.0`–`5.0`, one decimal. A value above `5` is read as a 0–100 score and divided by 20. Anything unparseable becomes `0.0`. |
| `size` | `small` / `medium` / `large`, else empty. |
| `org_type` | `nonprofit` / `for-profit`, else empty. |
| `location` | Falls back to the request's `location` when the model omits it. |
| `causes` | Seeded from the request's `category` when the model omits it. |
| all others | Present as `""` rather than absent. |

**Known edge:** because any rating above `5` is treated as a 0–100 score, a
model that answers on a 0–10 scale has `7.5` rewritten to `0.4`. Ratings are
only as trustworthy as the source the model cites, and no caller should rank
organizations on this field alone.

#### Regression tests covering this service

| File | Proves |
| --- | --- |
| `test_org_search_contract.py` | The body is an object; all 13 field names are present on every row even when the model returns a ragged one; the Groq to Gemini fallback; and that a total outage returns `502` with `ORG_SEARCH_UNAVAILABLE` and `organizations: []` rather than a silent empty `200`. |

#### curl Command
```bash
curl -X POST https://<api-gateway-url>/more-organizations \
  -H "Content-Type: application/json" \
  -d '{
    "subject": "shelter",
    "description": "i am on the streets now i dont have a place to stay please help",
    "location": "San Jose, CA"
  }'
```

---

### 6. Disaster Check
Answers whether a natural disaster is affecting a location, from authoritative
feeds, and returns the impact zone of each event
([issue #191](https://github.com/saayam-for-all/ai/issues/191)).

**Implemented here:** coordinate checks and conservative news matching for
earthquakes (USGS), floods and wildfires (GDACS), with cached authoritative
feeds. Matched news is corroborated by Gemini, with Groq as fallback; the model
cannot establish a disaster without feed evidence. News geocoding uses a
maps.co key in Parameter Store. See [Part 4 setup, policies and examples](docs/disaster_news_part4.md).

It is reachable through the unified router as `"service": "disaster_check"`.
It has no dedicated Lambda function or API Gateway route yet.

#### request Payload
```json
{
  "service": "disaster_check",
  "latitude": 37.0662,
  "longitude": 37.3833,
  "radius_km": 50,
  "window_hours": 72
}
```

| Field | Required | Default | Accepted |
| --- | --- | --- | --- |
| `latitude` | yes | | `-90` to `90` |
| `longitude` | yes | | `-180` to `180` |
| `radius_km` | no | `50` | greater than `0`, at most `500` |
| `window_hours` | no | `72` | `1` to `168` |
| `calamity_type` | no | | the calamity the requester reported, as text of at most 64 characters; see "Is Calamity" requests |

`radius_km` is the area the caller is asking about, not a limit on how far
away an epicentre may be. An event is returned when its **impact zone reaches
that area**, so a large earthquake 150 km away is reported to a caller who
asked about 50 km.

#### News-snippet requests (Parts 4 and 5)

```json
{
  "service": "disaster_check",
  "news_snippet": "A magnitude 6.5 earthquake struck near Tokyo, Japan yesterday.",
  "reference_at": "2026-12-02T12:00:00Z",
  "timezone": "Asia/Tokyo",
  "published_at": "2026-12-02T12:30:00Z"
}
```

This illustrates syntax, not an actual event claim. News processing now supports
bounded earthquake, flood/flooding and wildfire/forest-fire reports, including
`Severe flooding was reported in Chennai, India on November 28, 2026.` and
`A wildfire spread near Los Angeles, California on November 29, 2026.`

| Field | Requirement |
|---|---|
| `news_snippet` | One nonempty report, at most 2000 characters |
| `published_at` | Optional publication timestamp with explicit timezone; never supplies occurrence time |
| `timezone` | Explicit IANA name for calendar/relative dates |
| `reference_at` | Independently trusted timezone-aware reference, required for relative expressions |

ISO occurrence timestamps keep their explicit offset. Calendar dates and
`yesterday`, `today`, `earlier today`, `this morning`, `last night`, and
`two days ago` retain a half-open `extracted.occurrence_time_range`; no precise
`occurred_at` is invented. Calendar arithmetic respects DST. A relative report
with only `published_at` remains unresolved; the parser never substitutes it
or request time for a missing reference. See [Part 4](docs/disaster_news_part4.md)
for the exact grammar, timezone policy, matching rules and prerequisites.

Earthquakes require one active USGS record within 50 km and 0.3 magnitude units,
with a reported magnitude from 5 through 10. Explicit occurrence instants use a
15-minute tolerance; date/relative ranges require the origin inside that range.
Flood/wildfire matching instead requires the geocoded place inside the official
GDACS polygon and the event activity interval to contain the entire reported
instant/range. No earthquake magnitude or distance threshold applies to GDACS.
Explicit supported severity must agree with the record. Expired, conflicting
or non-unique candidates cannot confirm a report.

Both feed adapters return `FeedAnswer`; cached retrieval timestamps are preserved.
Only a unique authoritative match goes to Sundar's Gemini-first/Groq-fallback
cross-check, inside the request deadline and with its remaining time budget.
Agreement preserves the feed's confidence; disagreement lowers it one step;
uncertainty or model unavailability leaves it unchanged. The model cannot
establish a disaster without feed evidence or add/remove events.

Matched responses keep the event/evidence schema and add `status: matched`,
`extracted`, event `llm_cross_check`, and `cross_check_summary`. Unresolved news
returns HTTP 200 with `disaster_detected: null`, `confidence: unverified`, an
explanation and empty events, without model calls. This is not an all-clear.
Consumers must require exact boolean true before treating it as a detection.

Do not mix nonblank snippets with `latitude`, `longitude`, `radius_km` or
`window_hours`, even null coordinate fields: genuine mixed modes and invalid
news snippets/metadata return 400. An empty, whitespace-only or null optional
`news_snippet` uses the ordinary coordinate path; coordinates are still required
and validated. Non-string snippets remain invalid and cannot bypass validation. Required
feed/geocoder failures and stale news feed fallbacks return retryable 502
`DISASTER_CHECK_UNAVAILABLE`, without a detection boolean. A model outage alone
does not invalidate authoritative evidence.

[Deterministic mock examples](docs/examples/disaster_news_workflow.json) show
all three matched event types, publication-only uncertainty and no official
match. Reproduce them with `python -m tools.replay_disaster_news`; these examples
are not live provider verification.

#### Response
The Gaziantep query above, replayed against the feed's record of 6 February
2023 (first of six events shown, ring shortened):

```json
{
  "disaster_detected": true,
  "confidence": "high",
  "events": [
    {
      "event_id": "usgs-us6000jllz",
      "event_type": "earthquake",
      "severity": "extreme",
      "headline": "M 7.8 - Pazarcik earthquake, Kahramanmaras earthquake sequence",
      "started_at": "2023-02-06T01:17:34Z",
      "expires_at": "2023-02-09T01:17:34Z",
      "impact_zone": {
        "type": "Polygon",
        "coordinates": [[[37.0143, 39.4955], [36.4409, 39.4505], "...", [37.0143, 39.4955]]]
      },
      "impact_zone_fallback": { "center": [37.2256, 37.0143], "radius_km": 251.2 },
      "boundary_source": "modelled",
      "verified_by": [
        {
          "source": "USGS",
          "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us6000jllz",
          "retrieved_at": "2023-02-06T12:00:00Z"
        }
      ],
      "llm_cross_check": null,
      "volunteer_band_km": 50,
      "advisory": "M 7.8 - Pazarcik earthquake, Kahramanmaras earthquake sequence, reported by USGS. The impact zone is a modelled circle of about 251.2 km, not an observed boundary."
    }
  ],
  "sources_checked": [
    { "source": "USGS", "event_types": ["earthquake"], "status": "ok", "retrieved_at": "2023-02-06T12:00:00Z" },
    { "source": "GDACS", "event_types": ["flood"], "status": "ok", "retrieved_at": "2023-02-06T12:00:00Z" },
    { "source": "GDACS", "event_types": ["wildfire"], "status": "ok", "retrieved_at": "2023-02-06T12:00:00Z" }
  ],
  "calamity_check": {
    "result": "confirmed",
    "reason": "event_found",
    "calamity_type": null,
    "matched_event_id": "usgs-us6000jllz"
  }
}
```

With nothing happening:

```json
{
  "disaster_detected": false,
  "confidence": null,
  "events": [],
  "sources_checked": [
    { "source": "USGS", "event_types": ["earthquake"], "status": "ok", "retrieved_at": "2023-02-06T12:00:00Z" },
    { "source": "GDACS", "event_types": ["flood"], "status": "ok", "retrieved_at": "2023-02-06T12:00:00Z" },
    { "source": "GDACS", "event_types": ["wildfire"], "status": "ok", "retrieved_at": "2023-02-06T12:00:00Z" }
  ],
  "calamity_check": { "result": "unverified", "reason": "no_event_found", "calamity_type": null, "matched_event_id": null }
}
```

Reading the fields:

- **`disaster_detected: false` covers only what `sources_checked` lists.**
  Today that is earthquakes, Orange and Red floods, and Orange and Red
  wildfires. It is not an all-clear for anything else, such as a smaller
  fire or a storm, and a caller must not present it as one.
- **`events`** are ordered most severe first. `severity` uses the CAP
  vocabulary (`moderate`, `severe`, `extreme`) so that every event type can
  share one scale.
- **`confidence`** grades the first event, the most severe one: `high` when
  USGS has reviewed its solution, `medium` while it is still automatic. A
  reviewed aftershock does not raise the grade of an unreviewed mainshock. A
  flood is always `medium`, because GDACS flood alerts are forecasts. A
  wildfire is always `high`: its burned area is observed by satellite, and
  GDACS sets Orange and Red with expert review. It is `null` when nothing is
  detected.
- **`impact_zone`** is GeoJSON, so positions are `[longitude, latitude]`.
  For an earthquake it is a 32-sided counterclockwise polygon drawn just
  outside the modelled circle, so it covers everyone the radius includes, and
  `boundary_source` is `modelled`. For a flood it is the affected area GDACS
  publishes, and for a wildfire the area GDACS reports burned; for both,
  `boundary_source` is `authoritative`. Both are sent as a smaller copy that
  covers the whole published area and reaches at most 0.5 km beyond it (see
  Smaller zones below).
  **`impact_zone_fallback.center` is `[latitude, longitude]`**, as in the
  issue's contract. The two orders differ.
- **When `boundary_source` is `authoritative`, decide who is affected from
  `impact_zone`, never from `impact_zone_fallback`.** Around a published
  area the fallback circle is drawn to cover all of it, so it also covers
  places outside it, and is for display only. Alerting everyone inside it
  would be a false alert: the recorded India flood's circle reaches 384.3 km
  and takes in Kochi, which is 74 km from any of the flood's water.
- **A response with a flood in it is still the largest**, at about a third
  of the size of the area GDACS publishes: the recorded India area has 11,568
  positions as published and 3,677 as sent, about 66 KB of JSON. An
  earthquake's zone is a few KB.
- **`expires_at`** is `null` for a flood or wildfire GDACS still marks as
  running.
- **`llm_cross_check`** is `null`: no model runs on the coordinate path.
  On the news-snippet path it is filled in by the cross-check below.
- **`sources_checked`** is an addition to the issue's contract. It is what
  makes a negative answer traceable. Each feed's `status` is `ok`, `stale`
  (an earlier answer used while the feed is down, see Caching below) or
  `unavailable`, and `retrieved_at` is when that feed actually answered. A
  detection can come back while another feed is down, or from a feed's stale
  answer, and that feed is named here. **A `false` is only ever returned when
  every feed answered now, with `status: "ok"`.** A stale answer may be
  missing an event the feed has published since, and a client that reads
  only `disaster_detected` would never see the `stale` beside it. Floods and
  wildfires both come from GDACS, as two feeds, so two rows name `GDACS`;
  they are told apart by `event_types`.
- **`cross_check_summary`** is an addition to the issue's contract, on the
  news-snippet path only. It counts the events that were cross-checked,
  agreed, disagreed or could not be checked. With one event per answer today
  it repeats `events[0].llm_cross_check`; it earns its place once part 8
  brings a second source per event type.
- **`calamity_check`** is an addition for the Request service's "Is
  Calamity" requests (part 11). See "Is Calamity" requests below.

#### Status codes

| Status | Meaning |
|---|---|
| 200 | Coordinate finding (including partial/stale evidence), or news `matched` / `unresolved` result. Read the status and `disaster_detected`. |
| 400 | Invalid coordinates, invalid snippet/publication timestamp, mixed input modes, or a `calamity_type` that is not text or is longer than 64 characters. `error` says which. |
| 502 | `DISASTER_CHECK_UNAVAILABLE` — a required feed, geocoder or geocoding credentials could not be used. Retryable; back off on provider throttling. |
| 500 | An unexpected failure. The body is `{"error": "Disaster check failed"}`. |

**A `502` or `500` body carries no `disaster_detected` field at all.** An
outage is never reported as an all-clear. One event in the feed's answer that
cannot be read, or that carries a magnitude or position that is not a finite
number in range, fails the whole answer rather than being skipped. The body is an object on
every path, as [#170](https://github.com/saayam-for-all/ai/issues/170)
requires.

#### Earthquakes: the impact zone is modelled, and the model is a first pass

USGS publishes an epicentre and a magnitude, not a boundary, so the zone is a
circle whose radius comes from magnitude alone:

`radius_km = 10 ^ (0.5 * magnitude - 1.5)`, capped at 1000 km.

| Magnitude | Radius | `severity` |
| --- | ---: | --- |
| 5.0 | 10 km | `moderate` |
| 6.0 | 32 km | `severe` |
| 7.0 | 100 km | `extreme` |
| 7.8 | 251 km | `extreme` |
| 8.0 | 316 km | `extreme` |
| 9.0 and above | 1000 km | `extreme` |

This is a heuristic chosen to be easy to check, not a shaking model. It
ignores depth, fault geometry, soil and building stock. Every zone built from
it says `boundary_source: "modelled"`, and it should be replaced by observed
shaking where a feed publishes it.

These values decide who is warned, and all four are **awaiting review**:

| Constant | Value | Where |
| --- | --- | --- |
| Smallest earthquake reported | magnitude 5.0 | `services/usgs_earthquakes.py` `MIN_MAGNITUDE` |
| Radius model | above | `services/usgs_earthquakes.py` `impact_radius_km` |
| How long an earthquake stays live (`expires_at`) | 72 hours | `services/usgs_earthquakes.py` `ALERT_LIFETIME_HOURS` |
| Volunteer band outside the zone | 50 km | `services/usgs_earthquakes.py` `VOLUNTEER_BAND_KM` |

#### Floods: the impact zone is the area GDACS publishes

Floods come from [GDACS](https://www.gdacs.org), the Global Disaster Alert
and Coordination System run by the UN and the European Commission's Joint
Research Centre. Its flood alerts are generated from GloFAS river forecasts.

GDACS gives each flood a centre and an alert level but no magnitude, so there
is nothing to size a circle from. Measured across 24 recent floods, the
affected areas reached anywhere from 5 km to 567 km from the centre, with no
link to the alert level. So the zone is the affected area GDACS publishes for
each flood: a MultiPolygon, with `boundary_source: "authoritative"`.

- **A flood counts** when the caller's location is inside its affected area,
  or within `radius_km` of its edge. Holes in the area are outside it: dry
  ground in the middle of a flood is not in the flood.
- **`impact_zone_fallback` is for display only.** It is centred where GDACS
  puts the flood and is wide enough to cover the whole affected area, so it
  is much larger than the area itself. The area decides; the circle is for
  clients that cannot draw a polygon. An alert, or a search for people or
  volunteers in the flood, must use `impact_zone`: everyone in Kochi is
  inside the India flood's circle and none of them is in the flood.
- **The alert level is the latest one.** GDACS updates a flood every one to
  nine days and grades each update. The flood's own grade is the highest it
  has ever reached, so a flood that was Orange for a day and Green for weeks
  after would stay on alert for those weeks. Only the grade of the latest
  update is used. Both Orange floods in the recorded list had eased to Green.
- **The time window:** a flood counts if GDACS marks it as running, or if it
  was running at any point inside the window, since floods last weeks.
  `started_at` is the date GDACS gives. While a flood is running its end
  date is only the date of its latest update, which can be days old, so
  `expires_at` is `null` until GDACS marks it as over.
- **`confidence`** is always `medium`, because these are forecasts.

| Constant | Value | Where |
| --- | --- | --- |
| Alert levels reported, at the latest update | Orange and Red (Green, "low impact", was 98 of the 100 most recent floods) | `services/gdacs_floods.py` `ALERT_LEVELS` |
| Severity | Orange `severe`, Red `extreme` | `services/gdacs_floods.py` `SEVERITY` |
| How far before the window the flood list is asked from | 10 days (updates came every one to nine days) | `services/gdacs_floods.py` `LOOKBACK_DAYS` |
| How far from the caller a flood's centre may be for its area to be fetched | 1000 km (the farthest reach measured was 567 km) | `services/gdacs_floods.py` `MAX_IMPACT_RADIUS_KM` |
| Volunteer band outside the area | 30 km, the value in the issue's flood example | `services/gdacs_floods.py` `VOLUNTEER_BAND_KM` |

These are first-pass values **awaiting review**, like the earthquake ones.

GDACS has a few habits the adapter guards against, each of which would
otherwise turn into a false all-clear:

- A search with nothing to report is answered `204 No Content`, not an empty
  list. That, or a well-formed empty list, is read as "no floods". Any other
  answer that is not a JSON object, such as a bare `null`, fails the check.
- GDACS reports its own overload as a `400` carrying a database timeout, and
  has taken over 20 seconds to answer a request sent without a time limit.
  Both count as GDACS being unavailable; the adapter waits 8 seconds for
  each answer.
- Results come in pages of at most 100. A full page fails the check rather
  than risk a flood left on the next page.
- A geometry request for an ID GDACS does not know returns another event's
  geometry, so every feature must carry the ID that was asked for.
- A nearby flood whose affected area cannot be fetched or read fails the
  check: without the area there is no telling who is in the flood.
- Positions in the affected area are reduced to longitude and latitude. An
  altitude is not used, and an unchecked `NaN` in one would make the whole
  response invalid JSON.

GDACS publishes its data without accepting liability for its use. Credit it
as the source wherever a flood or wildfire finding is shown.

#### Wildfires: the impact zone is the area GDACS reports burned

Wildfires also come from GDACS, which takes them from GWIS, the Global
Wildfire Information System run by the European Commission's Joint Research
Centre. GWIS maps the area each fire has burned from MODIS and VIIRS
satellite detections every day. The zone is that burned area, a MultiPolygon
with `boundary_source: "authoritative"`.

- **Only Orange and Red fires are reported.** GDACS grades a fire Orange when
  it directly affects people or built-up areas, and Red when the impact is
  severe, with expert review. They are rare: 14 to 15 a year since 2021,
  mostly around the Mediterranean, in Chile and in the US, and none was
  burning when this was built. Green is given automatically to every fire
  past 5,000 ha "even in absence of impacts", about 160 at a time worldwide.
  It is left out because those lists run to many pages and GDACS pages them
  unreliably: the same query paged at different sizes left out different
  fires. A list that may be missing a fire cannot back a `false`.
- **A fire counts** when the caller's location is inside its burned area, or
  within `radius_km` of its edge. **Holes are filled**: unburned ground
  surrounded by fire is in the fire zone. Floods differ here: dry ground in a
  hole is outside the flood.
- **The centre GDACS gives a fire can lie outside its burned area**, as it
  does for the 2025 Palisades fire in the recorded data. The centre only
  decides which burned areas are fetched. `impact_zone_fallback` is centred
  on it and wide enough to cover the whole area.
- **A burning fire is reported at its own level, the highest it reached.**
  Once GDACS marks it as stopped, its latest update's level decides, as for
  floods. A fire that eased to Green while still burning therefore stays in,
  and someone inside its burned area is not told `false`. Raised in the
  review of part 3. GDACS's `alertlevel` filter matches a fire's own level,
  not its latest update's: the recorded India flood was listed as Orange
  while its latest update was Green, so an eased fire does reach the
  adapter. In practice the case is rare: across all 58 Orange and Red fires
  since 2021, measured in November 2026, none had eased at its latest
  update. Levels do rise: Palisades was Green for its first two updates and
  Orange from the third.
- **Each update has its own burned area.** GDACS publishes a new update of
  a burning fire one to three times a day, each with its own, larger, burned
  area. While the list is fresh, an earlier update's area never stands in
  for a later one: it could leave out ground that has burned since. A list
  standing in while GDACS cannot be reached can be an update or two behind,
  and so can the areas of the updates it names.
- **The time window:** a fire counts if GDACS marks it as burning, or if it
  burned at any point inside the window. GDACS dates fires by whole days, so
  a fire last dated 12 January counts until the end of that day, and its
  `expires_at` is 13 January, 00:00 UTC. While a fire is burning its end date
  trails real time by one to three days, so `expires_at` is `null`.
- **`confidence`** is `high`: the burned area is observed, not forecast.

| Constant | Value | Where |
| --- | --- | --- |
| Alert levels reported | Orange and Red: the fire's own level while it burns, its latest update's once it has stopped | `services/gdacs_wildfires.py` `ALERT_LEVELS` |
| Severity | Orange `severe`, Red `extreme` | `services/gdacs_wildfires.py` `SEVERITY` |
| How far before the window the fire list is asked from | 7 days (end dates trailed by one to three days) | `services/gdacs_wildfires.py` `LOOKBACK_DAYS` |
| How far from the caller a fire's centre may be for its area to be fetched | 500 km (the farthest reach measured was 40 km) | `services/gdacs_wildfires.py` `MAX_IMPACT_RADIUS_KM` |
| Volunteer band outside the area | 30 km, as for floods | `services/gdacs_wildfires.py` `VOLUNTEER_BAND_KM` |

These are first-pass values **awaiting review**, like the flood ones.

The flood habits above apply to fires as well: `204` for nothing, pages of
100, the ID check on every geometry feature, positions reduced to longitude
and latitude. Fires add three of their own:

- The burned area is asked for with `polygontype=area`, in lower case, and is
  the feature of class `Poly_area`. Asked for `Affected`, as floods are,
  GDACS answers with the fire's centre point alone, which fails the check.
- Event IDs are numbered per type, so a flood and a fire can share one. The
  list and every geometry feature must say `WF`.
- A geometry request for a fire or update GDACS does not know is answered
  `404` or `400`. Like any HTTP error, that counts as GDACS being
  unavailable, so a nearby fire whose area cannot be fetched fails the check.
- Only the outline of each polygon is kept, so every other ring has to lie
  inside it, as GeoJSON's holes do. Every position of every later ring is
  checked against the outline. A hole listed first, or a second burned patch
  written as an extra ring of the same polygon, fails the check rather than
  dropping burned ground from the zone. The second case was raised in the
  review of part 3. The check passed on 60 live burned areas in November
  2026, with 1,760 holes between them, and took at most about 10 ms. It
  uses its own point-in-ring test rather than
  `geometry.distance_to_area_km`, which agrees with it but took 20 seconds
  on the largest of those areas, 7,924 positions.

`services/gdacs_wildfires.py` is a copy of `services/gdacs_floods.py` with
these differences. The GDACS code the two share can move to one module once
both are merged.

#### Smaller zones: a simplified copy of each published area

GDACS publishes a flood's affected area at 200 to 350 KB of JSON, every
river bend in it. `impact_zone` carries a copy with far fewer positions
instead, made by `services/area_simplification.py` when the area is fetched,
and cached with it. The copy keeps three promises, which its tests hold it to
on every recorded area:

- **It covers the whole published area.** Nobody in the flood or fire is
  outside `impact_zone`. Positions are only removed where the shape grows,
  never where it would cut into the area, and holes only ever shrink.
- **It reaches at most 0.5 km beyond the area.** That margin is the price
  of the smaller size: someone up to 0.5 km outside the published area can
  be inside `impact_zone`.
- **It is still a valid area.** A change that would make an edge cross or
  touch another, or close a ring over another ring, is not made.

**Who an event reaches is still decided on the full published area**, so
`disaster_detected` is the same as before. The advisory says when the zone
is a copy: "drawn with fewer points, and reaches at most 0.5 km beyond it".
The fallback circle is sized to cover the copy, so it can come out slightly
larger than before: 384.3 km rather than 384.2 km for the recorded India
flood.

Measured on 101 live and recorded flood and burned areas in November 2026,
the copies came to 1.07 MB against 3.26 MB, written as compact JSON. The
recorded India area goes from 11,568 positions and 202 KB to 3,677 positions
and 66 KB. Every position and edge midpoint of every one of those areas,
357,878 points, is inside its copy, at 0.5, 1 and 2 km alike. Making a copy
took at most 0.7 s, on an area of 16,050
positions; it is made once per flood or fire update, when its area is first
fetched.

Most positions in a copy are GDACS's own. Where the outline bulges outward,
the copy adds two corners just outside the bulge instead, written to 5
decimal places. No edge the copy adds is longer than 20 km: GeoJSON draws
an edge straight in longitude and latitude, while a map or a distance
along the globe follows a slightly different line, and on a long edge the
two drift apart. With no limit, one live flood copy had an edge of 280 km
whose line along the globe ran 112 m inside the area.

Some published rings, or parts of them, are kept exactly as they are, and
the copy keeps clear of them:

- where a ring crosses or touches itself, or passes the same position
  twice, it splits into two loops. Either loop that runs the opposite way
  to the ring, or has no area, as in a spike out and back, is kept, and so
  are the two edges that cross. GDACS areas have these: 36 of 332 live
  rings had one, none of more than 32 positions, and the main ring of the
  recorded India area has 7, of 2 to 5 positions each. The rest of each
  ring is still simplified; a ring where such a loop has more than 50
  positions is kept whole;
- a ring with no area, or a hole that does not lie inside its outline;
- an area that crosses the antimeridian, which is sent as published.

If making the copy fails, the failure is logged and the area is sent as
published, so a bug in it never costs a detection.

| Constant | Value | Where |
| --- | --- | --- |
| How far beyond a published area the copy may reach | 0.5 km | `services/area_simplification.py` `TOLERANCE_KM` |
| The longest edge the copy may add | 20 km | `services/area_simplification.py` `_MAX_EDGE_KM` |

**Why 0.5 km.** Clients are told to decide who is affected from
`impact_zone`, and for this API a false alert is worse than none (#191,
Risks 1), so the margin a copy adds is kept small. 1 km was first proposed;
0.5 km was chosen in the review of #256. It costs some size: the 101 areas
came to 1.07 MB at 0.5 km against 0.78 MB at 1 km, and the India area to
66 KB against 49 KB, still under a third of the published 202 KB. Making a
copy takes about as long at either. The 20 km edge limit costs about 1% in
size.

#### Caching: one answer per feed, shared by every caller

Every feed is asked for a worldwide answer reaching back seven days, the
longest window allowed, and an hour more. One answer per feed is kept in
memory and shared by every caller, whatever their window; each request then
keeps the events in its own window that reach its own location. USGS is
asked for every magnitude 5+ earthquake worldwide (about 45 KB for a week).
GDACS's flood and wildfire lists were already worldwide. The extra hour is
for the seconds between a request reading the clock and a feed being asked:
without it, a request made as midnight passed would fetch a GDACS list
twice.

| Answer | Reused for | Used past that while the feed cannot be reached | Where |
| --- | --- | --- | --- |
| USGS earthquakes | 1 minute | Never: an earthquake can happen at any minute | `services/usgs_earthquakes.py` `FRESH_SECONDS` |
| GDACS flood list | 15 minutes | Up to 6 hours: GDACS publishes about once a day | `services/gdacs_floods.py` `LIST_FRESH_SECONDS`, `LIST_STALE_SECONDS` |
| GDACS affected area | 24 hours | Up to 7 days: an area belongs to one update of one flood and never changes | `services/gdacs_floods.py` `AREA_FRESH_SECONDS`, `AREA_STALE_SECONDS` |
| GDACS wildfire list | 15 minutes | Up to 6 hours, as for floods | `services/gdacs_wildfires.py` `LIST_FRESH_SECONDS`, `LIST_STALE_SECONDS` |
| GDACS burned area | 24 hours | Up to 7 days, for the update it belongs to only | `services/gdacs_wildfires.py` `AREA_FRESH_SECONDS`, `AREA_STALE_SECONDS` |

- **`retrieved_at` is when the feed actually answered.** A cached answer is
  older than the request, and says so. An earlier answer that stands in while
  a feed cannot be reached is reported with `"status": "stale"` in
  `sources_checked`.
- **A stale answer reports what it lists, but never backs a `false`.** While
  GDACS is down, a flood or fire in the earlier list is still reported. With
  nothing found, the answer is a `502`, because the earlier list may be
  missing a flood or fire GDACS has raised to Orange since. Raised in the
  review of part 6.
- **An earlier answer stands in only when the feed cannot be reached**: a
  network error, a timeout or an HTTP error, which includes GDACS's overload
  `400`. A feed that did answer, with something unreadable or incomplete such
  as a full page, may be listing something the earlier answer does not have,
  so that feed is unavailable instead. Because there is one answer per feed,
  it stands in across midnight and for every window.
- **After a feed failure, it is not asked again for 60 seconds** (a request
  budget cutoff is not a feed failure and does not cause this pause), whatever
  the caller's window. In that minute, callers get the stale answer if one is
  allowed, or a `502` at once, instead of each waiting out an 8-second
  timeout.
- **Memory:** up to 8 affected areas are kept, each with its smaller copy.
  The recorded India area takes about 1.5 MB once read, and its copy about a
  quarter of that, so about 15 MB for 8 of that size. Up to 8 burned areas
  are kept as well; they are small, 5 to 90 KB as JSON.
- **A failed or unreadable answer is never cached.** A cache can make an
  answer older, never wrong.
- **Each running Lambda keeps its own cache**, and loses it on a cold start.
  Nothing is shared between Lambdas; a shared cache needs AWS, which is
  part 7.
- **Rate limiting** of how often callers reach this service belongs to API
  Gateway, as a usage plan in part 7 (see the list below). Caching already
  bounds how often this service reaches the feeds: once a minute for USGS and
  once every 15 minutes for each GDACS list, per running Lambda, plus one
  request per flood or fire update for its area.

These durations are first-pass values **awaiting review**.

#### One time limit per request

API Gateway gives up on a request after 29 seconds, and Lambda kills one that
passes the function's timeout. Either way the caller gets an error that is
not ours. So each request has one limit for all its feeds
(`services/deadline.py`), and a slow feed ends in
`502 DISASTER_CHECK_UNAVAILABLE`.

| What | Value | Where |
| --- | --- | --- |
| One request, all feeds together | 20 seconds, or 1 second less than the Lambda has left, whichever is shorter | `REQUEST_SECONDS`, `RESERVE_SECONDS` |
| One request to one feed | 8 seconds for the whole answer | `TIMEOUT_SECONDS` in each adapter |
| Least time left for a feed to be asked at all | 0.5 seconds | `MIN_ATTEMPT_SECONDS` |

- **Running out of time is never an all-clear.** A feed that did not answer
  in time is `unavailable`, or `stale` if an earlier GDACS answer can stand
  in. Either way, events already found are reported, and with nothing found
  the answer is the `502`.
- **The 8 seconds cover the whole answer**: the name lookup, the connection,
  the headers and the body. `urlopen`'s own timeout starts again with every
  piece that arrives. Measured against a local server sending one byte a
  second, three feeds held a request for 120 seconds before this limit, and
  20 seconds with it.
- **A feed that was cut short is not paused.** The one-minute pause after a
  failure is for a feed that had its full 8 seconds. One that did not, because
  another feed used the time up, is asked again by the next request, which
  also has the answers that did arrive, from the cache. So `retryable` holds
  at once, not in a minute.
- **A cached answer needs no time**, and is used even with none left.
- The limit applies to anything the handler runs, so the news path (part 4)
  and the cross-check (part 5) can read what is left with
  `deadline.remaining()`, and can set a shorter limit of their own with
  `deadline.limit(seconds)`. The cross-check (#254) already takes
  `time_left` and uses the smaller of its own 12 seconds and that, so once
  the handler passes `time_left=deadline.remaining()` the two together stay
  inside one limit.

These values are first-pass and **awaiting review**.

#### "Is Calamity" requests (part 11)

When someone creates a help request and selects **Is Calamity**, the Request
service can ask this check whether the calamity is real before alerting
volunteers and beneficiaries. It sends the request's coordinates and,
optionally, the calamity the user picked:

```json
{ "service": "disaster_check", "latitude": 13.0827, "longitude": 80.2707, "radius_km": 5, "calamity_type": "flood" }
```

Every `200` to a coordinate query carries `calamity_check`, with or without
a `calamity_type`. As everywhere in this service, an event counts when its
impact zone reaches the circle of `radius_km` around the location, which is
50 km unless the caller sends less; a Request service that wants "at the
help location" should send a small `radius_km`.

| `result` | `reason` | Meaning |
| --- | --- | --- |
| `confirmed` | `event_found` | A feed lists an event, of the claimed type if one was given, whose impact zone comes within `radius_km` of the location. `matched_event_id` names it in `events`. |
| `unverified` | `no_event_found` | Every feed answered now and none covers the location. |
| `unverified` | `other_event_found` | Every feed for the claimed type answered now and none lists one here, but another kind of event is here. It is still in `events`, and `disaster_detected` is `true`. |
| `unverified` | `type_not_covered` | No feed covers the claimed type, such as a storm or a building fire. |
| `unavailable` | `feed_unavailable` | The claimed type's feed did not answer now (or only an earlier answer stood in) and lists nothing here. Seen only in a `200` when another event was found; otherwise the request is a `502`. A caller should treat both the same way. |

- **`unverified` means "could not confirm", never "fake".** A local
  emergency such as a building fire never appears in these feeds.
- **Only a feed can confirm.** `calamity_check` reads nothing but the events
  the feeds returned, so no model can make a report `confirmed`.
- **An outage is still the `502`.** With nothing found and a feed down, the
  answer is `502 DISASTER_CHECK_UNAVAILABLE`, with no `calamity_check`,
  whatever type was claimed. The Request service carries on as it does
  today.
- **`calamity_type`** is matched without regard to case, spaces, `_` or `-`.
  `earthquake`, `quake`, `flood`, `flooding`, `flash flood`, `wildfire`,
  `forest fire` and `bushfire`, and their plurals, map to the feeds' event types,
  and come back as `earthquake`, `flood` or `wildfire`. Anything else is
  returned as given, lower-cased, with `type_not_covered`. `fire` on its own
  is deliberately not a wildfire.
- **Nothing about the requester is read.** Only the coordinates, the radius,
  the window and `calamity_type` are used; any other field, such as a name,
  email or description, is ignored and never returned. The description is
  for the news-snippet path (parts 4 and 5).
- **Never block creating the request.** The Request service should save the
  request first, run this check after, and attach the result when it
  arrives. A `confirmed` event's `impact_zone` is the area to alert
  beneficiaries in, not everyone; an `unverified` report should be labelled
  as such in any alert.

```bash
curl -X POST https://<api-gateway-url>/<unified-router-route> \
  -H "Content-Type: application/json" \
  -d '{
    "service": "disaster_check",
    "latitude": 13.0827,
    "longitude": 80.2707,
    "radius_km": 5,
    "calamity_type": "flood"
  }'
```

#### Implementation status and follow-up

The rest of [#191](https://github.com/saayam-for-all/ai/issues/191), as
tracked there. Each part is its own pull request.

| Part | What | Notes |
| ---: | --- | --- |
| 4 | News-snippet processing | Implemented here for bounded earthquake, flood and wildfire reports, with explicit/range time matching; broader model-assisted extraction remains follow-up |
| 5 | LLM cross-check | #254 is merged; wired here through the unified handler with the remaining request budget and deterministic end-to-end verdict/failure tests |
| 7 | Deployment: the API Gateway route and the Gemini key | Needs AWS access. Includes **caller rate limiting, as an API Gateway usage plan**; a shared cache, so that a cold start does not wait on every feed; and **a function timeout of about 30 s**, since Lambda's default of 3 s leaves a request 2 s for every feed. The overall deadline per request is done (see One time limit per request). The news path (#238) runs inside the same limit and passes the remaining time to part 5 |
| 8 | Polygons and corroboration | Simplifying published areas is done (see Smaller zones). Still open: merging the same event reported twice, which no feed was seen doing (no repeated ID in 196 live earthquakes, 13 Orange and Red floods or 58 fires in November 2026), so it waits for a second source per event type; and, if GDACS is ever seen listing a fire's update before its burned area, letting the previous update's area back a detection (raised in the review of part 3) |
| 9 | Hand-off to Geospatial | Volunteer and victim searches use `impact_zone` when `boundary_source` is `authoritative`, never the fallback circle |
| 10 | Monitoring | |
| 11 | "Is Calamity" requests | The answer is done (see "Is Calamity" requests). Still to do: the route (part 7), then the Request service calling it after a request is saved and using the result in its alerts (request#94, request#100) |

#### Known limitations

- `disaster_detected` answers for the window asked. A caller who sets
  `window_hours` above 72 can be handed an earthquake that is past its own
  `expires_at`.
- A zone that crosses the antimeridian has longitudes beyond +/-180 in
  `impact_zone` rather than a ring that jumps to the far side of the map. A
  zone that covers a pole is not a valid ring. `impact_zone_fallback` is exact
  in both cases.
- An aftershock sequence is returned as separate events. Nothing merges them.
- GDACS is slow: 1.5 to 3.8 s for the flood list and 2 to 3 s for each
  affected area, measured in October 2026, and over 20 s while it was
  overloaded. With caching, only the first request in 15 minutes waits for
  it, per running Lambda. The first request after a cold start still does.
- **Request timing:** the handler now uses the #296 request deadline: 20 s,
  capped at Lambda time left minus 1 s. Feed/geocoding/SSM I/O is bounded for
  the whole operation; a cut-short feed is not put into backoff. Part 5 gets
  the remaining time, rather than adding its 12 s on top. Work on an answer
  already received is not preempted, SDK model timeouts still apply, and a
  timed-out worker may finish in the background with its result ignored.
- The feeds are asked one after another: USGS, the flood list and the area
  of each nearby flood not yet cached, then the same for wildfires. A slow
  one uses up time the others needed. The two GDACS feeds keep separate
  pauses after a failure, so while GDACS is down each waits out its own
  timeout.
- The time limit covers waiting for feeds. Work on an answer that has arrived
  is not interrupted, such as simplifying an area: up to 0.64 s each,
  measured locally in November 2026, and longer on a small Lambda. The 9
  seconds between the limit and API Gateway's are for that and for a cold
  start, which API Gateway counts and the Lambda's remaining time does not.
- A request to a feed that is given up on cannot be stopped, only ignored.
  Its thread ends when the feed stops sending, or goes quiet for 8 seconds.
- One answer is shared worldwide, so one event in it that cannot be read
  makes that feed unavailable for every caller, not only those near it. That
  fails safe, as a `502`, and USGS and GDACS answers are well-formed in
  practice. Before caching, an unreadable earthquake affected only callers
  whose location query included it. The error logged names the event that
  could not be read.
- The same earthquake occasionally appears twice, when two networks report
  it and USGS has not yet merged their reports: on 20 October 2026 a Vanuatu
  earthquake was listed as both `pt26293000` (M6.6) and `us6000u3jl` (M6.3).
  Nothing merges them.
- A flood's affected area is returned as GDACS publishes it, about 200 to
  350 KB for a large flood. Nothing simplifies it yet.
- Flood findings are forecasts, and with only Orange and Red alerts
  reported they are rare: 2 of the 100 most recent GDACS floods.
- Wildfire findings are rarer still: GDACS raised 14 to 15 Orange or Red
  fires a year since 2021. A `false` for wildfires means no Orange or Red
  fire, not no fire: a fire that has not yet affected people is not
  reported. In the US, the published NIFC fire perimeters could add
  coverage in a later part.
- A burned area is mapped from satellite passes and published a few times a
  day, so a moving fire front can be ahead of it. Near an active fire, a
  generous `radius_km` is the safer question.
- While GDACS cannot be reached, a list up to 6 hours old stands in. It can
  name an earlier, smaller, burned area for a fire. A caller inside that
  area is still told about the fire; one outside it gets a `502`, since a
  stale answer never backs a `false`.
- **A new update listed before its burned area is published** would make
  the wildfire feed unavailable for every caller within 500 km of that
  fire's centre: a `502`, never a `false`, but also for people inside the
  previous update's area. Raised in the review of part 3. We looked for this
  gap in November 2026 and did not see it: the 40 most recent updates of
  running fires all had their burned area, and three new updates, caught
  within 15 to 25 seconds of first being listed, already had theirs. The
  `400 "No data found"` seen while building this came from asking for an
  update that does not exist. If the gap is ever seen, part 8 can let the
  previous update's area back a detection.

#### Adding a feed

A feed is one module exposing `SOURCE`, `EVENT_TYPES`, `MAX_IMPACT_RADIUS_KM`
and `fetch_events(latitude, longitude, search_radius_km, since)`, added to
`FEEDS` in `services/disaster_check.py`. Two feeds may share a `SOURCE`, as
GDACS's floods and wildfires do, but not an event type. `fetch_events` returns a
`services.feed_cache.FeedAnswer`: the events, when the feed actually answered,
and whether that answer is stale. Use a `feed_cache.FeedCache` for anything
the same for every caller, and store only answers that have been fully read. `services/usgs_earthquakes.py` is the
example to copy for a feed that gives a point and a magnitude, and
`services/gdacs_floods.py` or `services/gdacs_wildfires.py` for one that
publishes a boundary: an event that
carries an `area` (a GeoJSON Polygon or MultiPolygon) is matched and drawn by
that area. `fetch_events` must raise when the feed cannot be read; an empty
list means the feed was asked and listed nothing. Ask the feed through
`deadline.read`, which keeps to the request's time limit, and let its
`feed_cache.OutOfTime` through. Every event's `severity`
must be one of `minor`, `moderate`, `severe` or `extreme`. A feed that
returns anything else, such as CAP's `Unknown`, is treated as unavailable.

#### The LLM cross-check (news-snippet path)

`services/disaster_cross_check.py` runs on the answer from the news-snippet
path (part 4, `services/disaster_news.py`):

```python
from services import deadline
from services.disaster_news import check_news
from services.disaster_cross_check import cross_check_news_result
with deadline.limit(deadline.seconds_for(context)):
    response = cross_check_news_result(
        check_news(body), body["news_snippet"], time_left=deadline.remaining(),
    )
```

The feeds decide; the model only corroborates. When part 4 has matched the
snippet to an authoritative record, Gemini (then the first Groq model in
`config/model_routing.json` if Gemini fails) is shown the snippet, what part 4
extracted from it, and the record, and asked one question: do they describe
the same event? Its only output is a verdict, `same`, `different` or
`unsure`, with a one-line note. It cannot add, remove or edit an event.

**How many calls, and how long.** At most the first three events are
cross-checked, and each can try Gemini and then Groq, so the ceiling is two
calls per event and six per answer. Part 4 returns one event, so in practice
it is at most two. Each call gets 8 s per attempt and one retry, and the
whole cross-check for an answer has a 12 s budget: no new call starts once
less than 2 s is left, so it stays within about 12 s whatever the providers
do. Running out of time is reported like an outage, and the feed's grade
stands. The values are `CALL_TIMEOUT_SECONDS`, `CALL_MAX_RETRIES`,
`TIME_BUDGET_SECONDS` and `MIN_CALL_SECONDS` in
`services/disaster_cross_check.py`.

**Sharing the request's time limit.** The 12 s do not fit on top of a full
request limit (part 7, #296): the two together would pass 29 s. So
`cross_check_news_result` takes an optional `time_left`, the seconds the
request has left, and uses the smaller of that and its own 12 s. With less
than 2 s left it calls no model, and the feed's grade stands. The handler
passes it in, so this module does not depend on part 7:

```python
cross_check_news_result(check_news(body), body["news_snippet"],
                        time_left=deadline.remaining())
```

| Part 4 answer | Model | Result |
|---|---|---|
| `unresolved` (no record, several records, unreadable report) | not asked | returned unchanged: `confidence: "unverified"`, `disaster_detected: null`, no model call |
| `matched` | `same` | the feed's grade stands, `agrees: true` |
| `matched` | `different` | the event stays, the grade drops one step (`high` to `medium`, `medium` to `low`), `agrees: false` |
| `matched` | `unsure` | the feed's grade stands, `agrees: null` |
| `matched` | every model down or unreadable, or the time limit reached | the feed's grade stands, `status: "unavailable"`, `agrees: null` |

So the model can lower a grade but never raise one, and a snippet that
tries to instruct the model can at most cost confidence. When nothing was
matched it is not even read.

`llm_cross_check` on each event:

```json
{
  "status": "checked",
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "verdict": "same",
  "agrees": true,
  "notes": "Both describe the M7.8 earthquake near Gaziantep.",
  "checked_at": "2023-02-06T12:00:03Z"
}
```

`status` is `checked`, `unavailable` (no model answered in time) or
`not_checked` (past the first three events). A cross-checked answer also
carries `cross_check_summary`: how many events were checked, agreed,
disagreed or could not be checked.

**Show `notes` as plain text, never as HTML.** It is written by a model that
was shown untrusted input. It is bounded to 300 characters and labelled as the
model's, but a client must still escape it like any other user content.

#### Regression tests covering this service

| File | Proves |
| --- | --- |
| `test_disaster_check_contract.py` | Against responses recorded from USGS and GDACS: a location inside a known earthquake, flood or wildfire is detected with the feed's record in `verified_by`; Chennai, 265 km from the centre of the recorded India flood, is in it, while Kochi, 74 km from any of its water, is not; Santa Monica, inside the circle around the recorded 2025 Palisades fire but 3.9 km from burned ground, is in it at a 5 km radius but not at 3 km; a quiet location is a `false` from one call per feed, including a request made as midnight passed; any feed outage with nothing found is `502` `DISASTER_CHECK_UNAVAILABLE` with no `disaster_detected` field, and so is a quiet location while a GDACS list is only stale, and a request that runs out of time, whose retry finishes at once; a hung feed is answered before the function is killed; mixed snippet/coordinate inputs are rejected with `400`; the body is an object on every path; a reported flood inside the recorded flood is `confirmed` with its event named, outside it `unverified`, and a reported earthquake there `unverified` with the flood still listed; a reported wildfire 3.9 km from the Palisades burned area is `confirmed` at a 5 km radius and `unverified` at 3 km; coordinates alone get a `calamity_check`; a reported calamity with its feed down and nothing found is still the `502`; nothing about the requester is echoed. |
| `test_disaster_check.py` | An epicentre beyond the caller's radius is still found when its zone reaches them; a feed that did not answer, or answered only with a stale answer, is never a `false`, while a stale answer's events are still reported; an event a feed returns that cannot be used fails that feed, named in the log; two feeds from one source are told apart in the log; `confidence` is that of the most severe event; the zone is a closed counterclockwise ring that covers the modelled circle, including across the antimeridian and at a pole; query validation; `calamity_check` confirms only an event of the claimed type, reports another type as `unverified`, a claimed type whose feed is down or stale as `unavailable`, and a type no feed covers as `unverified` without narrowing the `502`; `calamity_type` aliases and refusals. |
| `test_disaster_cross_check.py` | Against part 4's answer shape: an `unresolved` report is returned unchanged, still `unverified`, and costs no model call; agreement keeps the feed's grade; disagreement drops it one step and is reported; `unsure` is not disagreement; the model cannot raise a grade or add, remove or edit an event; a snippet cannot close its own data block or reach the model without a feed record; Gemini failing falls back to Groq; an unusable reply is a failed attempt; every model down keeps the detection; provider error text never reaches the response; only the first three events cost a model call; each call has a per-attempt time limit and the answer one shared time budget, after which no new call starts and the feed's grade stands; the budget shrinks to the request's `time_left` when that is shorter, and with too little left, or an unusable value, no model is called; one run over a recorded USGS answer through `check_location`. |
| `test_usgs_earthquakes.py` | The worldwide query sent to USGS; the recorded payload becomes events with latitude and longitude the right way round; events before the window are left out; one answer is shared for a minute and never stands in once USGS is down; an unreachable feed, an unreadable answer, or an event with a NaN or out-of-range magnitude or position raises rather than returning an empty list. |
| `test_gdacs_floods.py` | The queries sent to GDACS; the recorded India flood becomes an event with its affected area; `204` means no floods; a full page, a geometry answered for another event, a missing affected area, or an unreadable flood raises rather than returning an empty list. |
| `test_gdacs_wildfires.py` | The queries sent to GDACS, with `polygontype=area` for the burned area; the recorded Los Angeles fires become events with their burned areas, holes filled; a fire counts while GDACS marks it as burning, and until the end of its last day; a burning fire that eased to Green is still reported at its own level, and a stopped one is not; `204` means no fires; a full page, a flood listed as a fire, geometry for another fire or update, a missing burned area, a later ring that is not inside the first, or an unreadable fire raises rather than returning an empty list; the point-in-ring test agrees with `geometry.distance_to_area_km` across the recorded outlines; errors name the fire and the request that failed; a new update of a fire never reuses the older update's area; a request made as midnight passed asks for the list once. |
| `test_area_simplification.py` | The smaller copy of a published area, on every recorded flood and burned area: every position and edge midpoint of the area is inside it, it reaches no more than 0.5 km beyond it, no edge it adds is longer than 20 km, and no edge of it crosses or touches another unless the area's did; it keeps every polygon, ring and ring direction; a convex outline is covered from outside, a hole only shrinks, a bay is not closed over an island in it, rings side by side are not drawn across each other; a ring that crosses itself, runs out and back, or has no area is kept as it is, or only its small loops are; a corner rounding would pull inside is not used; a failure to simplify sends the area as published. |
| `test_geometry.py` | Distance to a published area: zero inside, to the nearest edge outside, holes counted as outside, the antimeridian measured the short way, checked against the 11,568 vertices of the recorded India flood. |
| `test_deadline.py` | The time limit: a feed that hangs while connecting or in its body is given up on after its own timeout, or sooner when the request runs out of time; a feed is not asked with no time left; one cut short is not paused and one that had its full time is; a failure reaches the request that asked, unchanged; the limit follows the Lambda's remaining time and leaves nothing behind for the next request. |
| `test_feed_cache.py` | The cache: fresh answers reused, failed ones never stored, an earlier answer standing in only inside its limit and marked stale, the pause after a failure, no pause for a request that ran out of time, the clock going backwards, the size limit, and that the suite empties every cache before each test. |

The fixtures are in `tests/fixtures/usgs/` and `tests/fixtures/gdacs/`. No
test in the default run calls either feed.
| `test_disaster_news.py`, `test_disaster_news_contract.py` | Earthquake extraction, matching, news routing and outage contracts. |
| `test_disaster_news_gdacs.py`, `test_disaster_news_time.py` | Flood/wildfire news matching, explicit time ranges and relative-date policies. |
| `test_disaster_geocoding.py` | Unique places, ambiguous/unknown results, encoded requests and lazy credentials. |
| `test_disaster_news_workflow.py` | Full router flow for all three types, model verdicts/fallback/outages, no-match/no-model, invalid input, deadlines and coordinate queries. |
| `test_deadline.py`, `test_disaster_deadline_integration.py` | Shared request/whole-answer limits, no late cache writes, and bounded geocoding/SSM I/O. |

#### curl Command
```bash
curl -X POST https://<api-gateway-url>/<unified-router-route> \
  -H "Content-Type: application/json" \
  -d '{
    "service": "disaster_check",
    "latitude": 37.0662,
    "longitude": 37.3833,
    "radius_km": 50,
    "window_hours": 72
  }'
```

---

## Testing

The suite is hermetic: no API keys, no AWS credentials, and no network access.

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

A clean run is **63 tests** in about a second. Run one slice with a marker —
`python -m pytest -m contract` is the one to start from for any web-client bug
report, because contract tests mirror what the browser actually sees.

| Marker | Scope |
| --- | --- |
| `unit` | One function, collaborators mocked, no I/O. |
| `contract` | The Lambda event in, the JSON envelope out. |
| `dataset` | The shipped data files, such as `services/emergency_numbers.json`. |
| `integration` | Several modules together, still hermetic. Routing and blast radius. |
| `needs_network` | Hits a live service. **Excluded from the default run and from CI.** |

`tests/conftest.py` fails any unmarked test that opens a URL, so the suite
cannot start depending on a third party's uptime by accident.

| Document | What it is for |
| --- | --- |
| [`docs/testing/QA_RUNBOOK.md`](docs/testing/QA_RUNBOOK.md) | Run the suite and interpret the result with no prior context. |
| [`docs/testing/TEST_CATALOGUE.md`](docs/testing/TEST_CATALOGUE.md) | What each test protects. Generated by `tools/gen_test_catalogue.py`. |
| [`docs/testing/COVERAGE.md`](docs/testing/COVERAGE.md) | Current coverage, the CI threshold, and what is deliberately uncovered. |
| [`docs/testing/REGRESSION_AUDIT.md`](docs/testing/REGRESSION_AUDIT.md) | Per-issue: the defect, the fix, the covering tests, the residual risk. |
| [`CHANGELOG.md`](CHANGELOG.md) | What changed and the behaviour difference a tester can observe. |

Every pull request into `dev` runs the full suite and the coverage gate. Build
and deploy are skipped on pull requests, so a PR never touches AWS.

---

## CI/CD GitHub Actions Deployment

Any push to the `dev` branch triggers the multi-job parallel deploy workflow defined in `.github/workflows/deploy_aws_lambda.yml`. 

To ensure successful deployments, define the respective AWS credentials (`*_ACCESS_KEY`, `*_SECRET_KEY`, and `*_LAMBDA_ARN`) as repository action secrets in GitHub.
