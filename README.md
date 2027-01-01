# Saayam For All AI Services (AWS Lambda)

> **You are on `test`, the GenAI sandbox branch.** Its code is a copy of `dev`,
> kept in sync with it, and it deploys to its own Lambda (`ai-app-test`) so the
> latest tech stack can be tried without touching `dev` or production. See
> [Branches & the `test` Sandbox](#branches--the-test-sandbox) for how it works.

A suite of serverless backend services built on AWS Lambda that provides context-aware AI capabilities, classification, search, and emergency contact resolution for the Saayam platform.

These services run independently as separate Lambda functions or under a single unified routing Lambda function.

---

## Architecture & Deployment Model

This codebase supports two hosting paradigms:
1. **Unified Endpoint Routing**: Routing all service requests through a single entry point (`lambda_function.lambda_handler`) using a `"service"` selector parameter.
2. **Independent Microservices (Recommended)**: Deploying six separate AWS Lambda functions sharing the same deployment package, each pointing to its own dedicated handler entry point.

### Handlers & Configurations

| Lambda Service | Entry Point Handler | Recommended Memory | Recommended Timeout |
| :--- | :--- | :--- | :--- |
| **Predict Category** | `lambda_function.predict_category_handler` (also serves `"mode": "volunteer_skills"`) | 256 MB | 15 seconds |
| **Generate Subject** | `lambda_function.generate_subject_handler` | 256 MB | 15 seconds |
| **Generate Answer** | `lambda_function.generate_answer_handler` | 1024 MB | 60 seconds |
| **Emergency Contacts** | `lambda_function.emergency_contacts_handler` | 256 MB | 15 seconds |
| **More Organizations** | `lambda_function.search_orgs_handler` | 512 MB | 45 seconds |
| **Navbar Search** | `lambda_function.navbar_search_handler` | 512 MB | 10 seconds |

---

## Project Structure

```text
ai/
├── .github/workflows/
│   └── deploy_aws_lambda.yml      # CI/CD pipeline deploying all 6 functions in parallel
├── config/
│   ├── category_with_desc.json    # Category mappings along with descriptions
│   ├── all_prompts.py             # Prompts Database
├── services/
│   ├── emergency.py               # Emergency contact geolocation and lookup logic
│   ├── emergency_numbers.json     # Global emergency numbers database by country/state/city
│   ├── classification_service.py  # Category prediction algorithms
│   ├── session_memory.py          # Agentic memory: rolling summaries of turns past the cap
│   ├── memory_summarizer.py       # Agentic memory: summarization through the model chain
│   ├── sqlite_memory_store.py     # Agentic memory: local SQLite session store
│   ├── memory_validation.py       # Agentic memory: transcript validation
│   ├── memory_privacy.py          # Agentic memory: secret redaction
│   ├── memory_store.py            # Agentic memory: shared VersionConflict error
│   └── skill_suggestion_service.py # Volunteer skill suggestions (predict_category mode "volunteer_skills")
├── utils/
│   ├── categories.py              # Category mappings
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

| Status | Body | When |
| :--- | :--- | :--- |
| 400 | `{"error": "Description is required"}` | Missing or blank `description` |
| 502 | `{"error": "Category prediction failed", "code": "CATEGORY_PREDICTION_UNAVAILABLE"}` | Every model in the fallback chain failed |
| 500 | `{"error": "Category prediction failed"}` | Any other failure. The exception type is logged; its text is not, because it can quote the description |

#### Volunteer skills mode (issue #216)
The Become a Volunteer wizard sends a volunteer's own description of their
skills to the same endpoint with `"mode": "volunteer_skills"`. A request without
`mode` (or with `mode` null or `""`) is answered exactly as above; any other
`mode` value is a `400`.

```json
{
  "description": "I'm a licensed electrician and I also do some plumbing on weekends.",
  "mode": "volunteer_skills"
}
```

This mode makes one model call over every selectable leaf category, and can
return skills from several unrelated areas. Unlike help requests, it does not
apply the elderly keyword shortcut: "retired" describes the volunteer, not
someone who needs care.

```json
{
  "statusCode": 200,
  "body": {
    "categories": [
      {
        "category_number": "3.3.3",
        "category_name": "ELECTRICIAN",
        "confidence": 0.95,
        "hierarchy": "Housing Assistance > Repair Maintenance Support > Electrician",
        "evidence": "licensed electrician",
        "explanation": {
          "user_said": "licensed electrician",
          "matched_to": "Housing Assistance > Repair Maintenance Support > Electrician",
          "why": "states a licensed electrical trade"
        }
      }
    ],
    "unmatched_skills": [],
    "token_usage": { "...": "..." },
    "cached": false,
    "session": { "entries": [ "..." ] }
  }
}
```

| Guarantee | |
| :--- | :--- |
| `category_number` | Always a leaf in `utils/predict_category_list.py`. Never General (`0.0.0.0.0`), never a parent such as `4.3`, never repeated. |
| Size and order | At most 6 items with confidence ≥ 0.5, highest first. Override with the `SKILL_SUGGESTION_MAX_RESULTS` and `SKILL_SUGGESTION_MIN_CONFIDENCE` environment variables. |
| `evidence` | Optional. The phrase from the description that supports the suggestion, shown only if it is really in the text. |
| `explanation` | Always present: `user_said` (the quote, or null), `matched_to` (the category path) and `why` (the model's short reason, or null). |
| Medical (`5.1.*`) | Suggested only with a quote from the volunteer's own text; otherwise dropped. |
| `unmatched_skills` | Always a list. Skills the volunteer stated that fit no category, e.g. `["accounting"]`. |
| `categories: []` | A valid `200`: nothing matched. The web app keeps its manual picker. |
| `session` | Always returned. Send it back unchanged with the next description from the same volunteer. |
| `cached` | `true` when the description was already in the session: answered with no model call. |

**Session memory.** The web app keeps the returned `session` for as long as
the volunteer is in the wizard (component state or `sessionStorage`) and sends
it with each call, as it already does with `conversation_history` for Generate
Answer. Nothing is stored server-side. A repeated description costs no tokens;
a new one sends only the new text to the model, and `categories` merges every
description in the session (at most 12, `SKILL_SUGGESTION_MAX_SESSION_RESULTS`).

```json
{
  "description": "I also tutor maths at weekends.",
  "mode": "volunteer_skills",
  "session": {
    "entries": [
      {
        "text": "I'm a licensed electrician.",
        "skills": [{"category": "3.3.3", "confidence": 0.95,
                    "evidence": "licensed electrician", "reason": "states a licensed trade"}],
        "unmatched_skills": []
      }
    ]
  }
}
```

| Status | Body | When |
| :--- | :--- | :--- |
| 400 | `{"error": "Description is required"}` | Missing or blank `description` |
| 400 | `{"error": "Unsupported mode", "supported_modes": ["volunteer_skills"]}` | Unknown `mode` |
| 502 | `{"error": "Skill suggestion failed", "code": "SKILL_SUGGESTION_UNAVAILABLE"}` | Every model in the fallback chain failed |

The description is trimmed and capped at 2,000 characters. It is never logged,
and neither is `evidence`, which quotes it. The unified router also reaches this
mode as `"service": "suggest_skills"` (`lambda_function.suggest_skills_handler`).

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

Follow-ups can use conversation history when the original request cannot be
looked up. These responses include `source: "conversation"` and a `degraded` code:

- `REQUEST_OWNER_MISSING`: `user_id` or `req_id` is missing; request lookup is skipped.
- `REQUEST_NOT_FOUND`: no request matches the supplied user and request IDs.

Without a follow-up, the existing 400/404 responses still apply.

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

#### Who can ask about a request

`user_id` has to be one of the people the request belongs to: its creator or
its beneficiary. Stewards, Admins and Super Admins see everyone's requests in
their dashboards, so they can ask about any of them. For these roles `req_id`
is enough, and `user_id` doesn't have to match.

Their role comes from the login the web app sends in the `Authorization`
header, once `services/cognito_token.py` has checked its signature, issuer, app
client and expiry. A role written anywhere else in the request is ignored. The
login is checked only when no request is found for that `user_id`. If it is
missing or fails the check, the answer is the same as without a login.

This needs two things that are set up outside this repository. Without either
one, everyone gets the answer they would get without a login:

- The API Gateway template for this route passes the `Authorization` header on.
- The function has the settings `SAAYAM_COGNITO_USER_POOL_ID` and
  `SAAYAM_COGNITO_CLIENT_IDS` (more than one is separated by commas).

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
  "resolved_location": { "country": "IN" },
  "location_source": "country_param",
  "display_location": "IN"
}
```

For a browser position in Vienna the last three fields read:

```json
  "resolved_location": { "zip": "1010", "city": "Vienna", "state": null, "country": "AT" },
  "location_source": "gps",
  "display_location": "Vienna (AT)"
```

- `dial_number` is always ASCII and is what a click-to-call link must use.
  `display_number` is the same number in the requested language's numerals.
- `is_fallback` is `true` when the directory holds no entry for that service in
  that country and the country's own general emergency line is being returned
  instead. Label those rows as a general emergency line rather than presenting
  them as the specific service.
- `location_source` says how the location was found: `gps` (the browser's
  position), `place` (a `zip`, `city` or `state` that was searched),
  `city_directory` (a bare `city` found in the directory), `country_param` (the
  `country` parameter) or `ip` (the caller's IP address). **`ip` is an
  estimate**: a VPN, a phone hotspot or a roaming phone can place it in another
  country, so show it as "Location estimated from your internet connection". It
  can be `ip` even when the browser sent a position, if that position could not
  be resolved (OpenStreetMap failed, or the point is at sea), so the client
  cannot work this out on its own.
- `display_location` is a ready-to-show place name, built only from the parts
  that exist: "Vienna (AT)", "Osaka, Osaka Prefecture (JP)", "City of
  Westminster, England (GB)", "Doha (QA)". It never contains "null". Prefer it to
  assembling `resolved_location` yourself: countries name their regions
  differently (state, prefecture, province), and city-states have none.
- Place names are requested from OpenStreetMap in English ("Vienna", not "Wien").
- Numbers never cross a border. If the country cannot be resolved, or the
  country is not in the directory, the endpoint answers `404` rather than
  returning another country's numbers. **Clients must render "unavailable" in
  that case and must not substitute a default of their own** — a hardcoded
  `911` or `988` is the safety violation described in
  [issue #146](https://github.com/saayam-for-all/ai/issues/146).
- Pass `service=<name>` to request a single service. Recognised names are
  `general_emergency`, `police`, `ambulance`, `fire`, `disaster_management`,
  `women_helpline`, `suicide_helpline`, `child_helpline`, `coastguard`,
  `traffic_police`, `gendarmerie`, `gas_leak` and `general_emergency_alternate`.
- In a JSON body, a list, an object or `true`/`false` where text belongs
  (`zip`, `city`, `state`, `country`, `service`, `language`) is treated as not
  sent, and a number is read as text, so a malformed body cannot turn a lookup
  into a `500`.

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
caller IP. The caller IP also takes over when the coordinates resolve to no
country (a point at sea), and its answer then replaces the position's entirely.
An explicit `country` overrides all of the above and **discards**
finer-grained fields resolved elsewhere, so a city belonging to a different
country cannot match by coincidence. A `country` that only confirms the
position's own country changes nothing, and `location_source` stays `gps`.

Within a country: the requested state or city entry, else that **same
country's** `general_emergency` line, marked `is_fallback: true`. There is no
step that leaves the country.

#### Logs

Every request writes these lines to CloudWatch (log group
`/aws/lambda/emergency_number_api`), each prefixed with the Lambda request ID:
- `emergency request:` what was sent (whether GPS was present, and the names of
  the parameters received);
- one line per OpenStreetMap or ipinfo lookup, with the result or the reason it
  failed (`timeout`, `HTTP 429 (rate limited)`, `HTTP 503`, `network error`);
- `emergency response:` the status, country, `match_level`, how the location was
  found (`source=`) and the numbers returned, or why it was a `404`. A `500`
  logs its traceback as one record, so CloudWatch shows it as one event.

What is kept out of the logs:
- **Coordinates** are rounded to one decimal (about 11 km).
- **A zip code** keeps only its first three characters (`560*`): a full UK
  postcode or a US ZIP+4 can point to a handful of addresses.
- **An IP address** loses its last part (`203.0.113.x`); IPv6 is cut to its
  `/48`.
- **Headers and login tokens** are never logged.

Everything else the caller sends (city, state, country, service, language) is
logged in quotes, cut after 80 characters, with line breaks and other
invisible characters escaped, so a value can never start a log line of its own
or pass for one of ours. Place names from OpenStreetMap and ipinfo are escaped
the same way.

The level is INFO; set the environment variable `EMERGENCY_LOG_LEVEL` (e.g.
`WARNING`) to change it. A value that is not a level name falls back to INFO.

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
| `test_emergency_s3_reader.py` | Loading the directory from S3: one attempt that fits the function timeout, the warm-container cache, and the fallback to the bundled copy when S3 fails or returns a malformed or incomplete object. |
| `test_emergency_logging.py` | What each request logs, that exact coordinates, full IP addresses, full zip codes and login tokens never reach the log, and that text from a caller or a geocoder cannot break a log line. |
| `test_emergency_location_fields.py` | `location_source` and `display_location`, English place names, the IP fallback for a position with no country, and that the older fields keep their shape. |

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

---

### 6. Navbar Search

Searches help requests, people and organizations the signed-in role is allowed
to see. It also recognises help categories, flags crisis-related searches for
the Emergency Contacts card, and opens an accessible full request or person ID.
Search text is neither stored nor logged. The `Authorization` header must carry
the caller's Cognito ID token as `Bearer <token>`; the role is derived from its
verified groups, never from a `role` field or request context. Missing or
invalid sign-in returns `401`. Until sign-in verification is configured, a
validly formatted request can return `503`.

#### Request

Send `q`, the search text, and optional `mode` either in the JSON body or as
query-string parameters. JSON body values override query-string values when
both are supplied. `mode` is `results` by default when the user presses Enter,
or `suggest` while they type. Queries must contain 2–200 characters after
normalization. Results mode asks for up to 20 matches per result type. Suggest
mode asks for up to 3.

```json
{
  "q": "winter coats",
  "mode": "results"
}
```

#### Response

The endpoint uses API Gateway proxy integration. The HTTP response body is a
JSON object. For ordinary searches it contains these fields:

```json
{
  "query": "winter coats",
  "mode": "results",
  "role": "Volunteer",
  "crisis": {"show_emergency_contacts": false, "kinds": []},
  "question": false,
  "categories": [{"id": "2.3", "name": "EMERGENCY_CLOTHING_ASSISTANCE", "score": 1.0}],
  "id_matches": [],
  "rate_limited": false,
  "sections": [
    {
      "type": "help_requests",
      "best_points": 90,
      "results": [
        {
          "id": "REQ-00-000-001-0042",
          "points": 90,
          "reasons": [{"code": "exact_phrase", "field": "subject"}],
          "reason_text": "Exact phrase in subject",
          "updated_at": "2026-12-10T12:00:00+00:00",
          "subject": "Winter coats for two children",
          "category_id": "2.3",
          "category": "EMERGENCY_CLOTHING_ASSISTANCE",
          "location": "Raleigh",
          "status": "CREATED",
          "view": "summary"
        }
      ]
    }
  ],
  "best_points": 90,
  "skipped": [],
  "fallback": {"needed": false, "reason": null}
}
```

`query` is the normalized text and `mode` is the accepted mode. `role` is one
of `Beneficiary`, `Volunteer`, `Steward`, `Admin` or `Super Admin`. `crisis`
contains a boolean `show_emergency_contacts` and the detected `kinds` list.
`question` says whether the text is a question. `categories` contains up to
five `{id, name, score}` category suggestions. `id_matches` lists visible
partial ID matches, and `rate_limited` says whether partial-ID lookup reached
its limit. Each `sections` entry has a `type`, its `best_points`, and ranked
`results`. A result has `id`, `points`, `reasons`, English `reason_text` and
`updated_at`. Request results also have `subject`, `category_id`, `category`,
`location`, `status` and `view`. Person results have `name`, `view`, and
`email` only when that role may see it. Organization results have `name`,
`city` and `state`. `best_points` is the strongest match across sections.
`skipped` lists result types whose database lookup timed out or failed.
`fallback.needed` is true for a question or when the best score is under 50.
`fallback.reason` is `question`, `low_score`, or null. The service marks this
for the client; it does not generate an AI answer.

When a full request ID or SID is visible to the caller, the response returns
early with `open` and omits `question`, `categories`, `id_matches`,
`rate_limited`, `sections`, `best_points`, `skipped` and `fallback`:

```json
{
  "query": "req-00-000-001-0042",
  "mode": "results",
  "role": "Volunteer",
  "crisis": {"show_emergency_contacts": false, "kinds": []},
  "open": {"type": "help_request", "id": "REQ-00-000-001-0042", "view": "summary"}
}
```

| Role | Search results returned |
| --- | --- |
| Beneficiary | Help requests only. Their own requests are full; other open requests are summaries. They can open only visible request IDs. |
| Volunteer | Help requests, other volunteers and organizations. Assigned requests are full, other open requests are summaries. Other volunteers' profiles are public. |
| Steward | Help requests, volunteers and organizations. Visible request results are full; volunteer results include email. |
| Admin | Help requests, people and organizations, with full request and person fields. |
| Super Admin | Same search result visibility as Admin. |

The role comes from the highest recognised group in the verified login. No
recognised group defaults to Beneficiary. `open.view` is `full`, `summary` or
`public` according to the record and caller's access. Unavailable database
lookups appear in `skipped`; the other result types can still be returned.

#### Status codes

| Status | Meaning and web app behavior |
| --- | --- |
| 200 | Search succeeded. Render the returned fields. `fallback.needed` is a signal for the UI to handle, not an answer generated by this endpoint. |
| 400 | Query is missing, shorter than 2 or longer than 200 characters, or `mode` is not `results` or `suggest`. Show the validation error and let the user edit the query. |
| 401 | Authorization token is absent or invalid. Prompt the user to sign in again. |
| 503 | Sign-in verification keys are unavailable, or verification is not configured. Show a temporary unavailable message and allow retry. |
| 500 | Unexpected search failure. Show a generic failure message and allow retry. Internal exception details are not returned. |

#### Example

```bash
curl -X POST 'https://<api-gateway-url>/navbar-search' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <login-id-token>' \
  -d '{"q":"winter coats","mode":"results"}'
```

The same `q` and `mode` can be sent in the query string. For example,
`?q=winter%20coats&mode=suggest`. Do not put the login token in the URL.

#### Regression tests covering this service

| File | Proves |
| --- | --- |
| `tests/test_navbar_search.py` | Query normalization and validation, suggest/results limits, crisis flags, full and partial IDs, rate limiting, role-based fields and visibility, timeouts, fallback flags, Authorization verification, 400/401/503/500 responses, proxy response shape and router dispatch. |
| `tests/test_response_contract.py` | Shared API Gateway response contracts and the proxy response envelope on error paths. |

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

### Counting failures in CloudWatch

The model-backed routes use **non-proxy** integration, so API Gateway answers
HTTP 200 even when the handler returns a `502` or `503`. Its 5xx metric and
access logs do not show those failures. The aggregator's direct calls to More
Organizations skip API Gateway altogether.

Those handlers therefore log the status they returned, as one line:

```
HANDLER_RESULT {"service": "search_orgs", "status": 502, "code": "ORG_SEARCH_UNAVAILABLE", "degraded": null, "duration_ms": 1675, "request_id": "..."}
```

To get the status distribution in CloudWatch Logs Insights, select the log
groups of the functions and run:

```sql
fields @timestamp, @message
| filter @message like /^HANDLER_RESULT /
| parse @message /"service": "(?<service>[^"]+)"/
| parse @message /"status": (?<status>\d+|null)/
| parse @message /"duration_ms": (?<duration_ms>\d+)/
| stats count(*) as requests, avg(duration_ms) as mean_ms, pct(duration_ms, 95) as p95_ms
  by service, status
```

An invocation with a `REPORT` line and no `HANDLER_RESULT` line was stopped
before it finished, normally by the function's timeout. `duration_ms` leaves out
Lambda's start-up time. Emergency Contacts and Navbar Search use proxy
integration, so the gateway already shows their real status.

---

## Agentic Memory (issue #197)

Generate Answer forwards only the last 20 messages of `conversation_history`
(`MAX_HISTORY_MESSAGES`, `utils/__init__.py`), so in a long chat the earliest
turns - often the ones that state the actual need - are silently dropped.
Session memory summarizes turns as they leave that window and passes the
summary to the model alongside the recent turns, so what truncation drops is
kept.

**Status: local demonstration only.** Memory runs only when
`SAAYAM_SESSION_MEMORY_DEMO=1` is set and never inside AWS Lambda, because the
store is a local SQLite file and Lambda instances share no disk. With the flag
off, Generate Answer behaves exactly as documented above and does not import
any memory module.

#### How it works

1. The client sends a `session_id` with `conversation_history`.
2. Turns older than the 20-message window are summarized in batches of five
   through the existing shared model chain
   (`services/memory_summarizer.py`). At most three batches run per request,
   each saved before the next, so a long backlog catches up over several
   requests rather than holding one past API Gateway's timeout.
3. The summary is capped at 2,000 characters (`MAX_SUMMARY_CHARS`) and stored
   with the count and fingerprint of the turns it covers. The raw transcript
   is never stored. Sessions expire after 24 hours.
4. The answer model receives the summary as untrusted reference data, ahead
   of the recent turns.

Passwords, PINs, OTPs, API keys, card numbers and SSNs are redacted before the
summarizer sees a turn and again before a summary is saved. Concurrent writes
to one session are detected with an optimistic version check.

#### request Payload
```json
{
  "subject": "Transport assistance",
  "description": "I need a ride.",
  "category": "Transportation",
  "session_id": "session-3f9c2a71",
  "conversation_history": [
    {"role": "user", "content": "I need transportation every Friday."}
  ]
}
```

`session_id` is 8-128 characters of letters, digits, `_` and `-`. Without it,
memory is skipped. Use a new id for each new conversation.

#### Status codes added by memory

| Status | Meaning |
| --- | --- |
| 400 | `session_id` is malformed. |
| 410 | The session was deleted. Start a new session. |

Nothing else about memory can fail a request. A model outage, a write
conflict, a locked database, a transcript over 500 messages, or a transcript
that no longer starts with the turns already summarized (trimmed by the
client, or restarted under the same id) all answer **without** memory. A
restarted transcript discards the stored summary and summarizes afresh, so an
answer is never built from a conversation the client no longer has.

#### View and delete memory

`local_memory_controls_handler` views or deletes a session's summary. It is
local only and **not routed** by `lambda_handler`; it is not an authenticated
API.

```json
{ "session_id": "session-3f9c2a71", "action": "view" }
```

`action` is `view` or `delete`. A deleted session id cannot be reused: later
requests with it receive 410.

#### Running it locally

Create `.env` in the repository root (it is git-ignored):

```dotenv
GROQ_API_KEY=your_groq_key
SAAYAM_LOCAL_MODEL_KEYS=1
```

`SAAYAM_LOCAL_MODEL_KEYS=1` lets `utils/client.py` fall back to keys from the
environment when Parameter Store is unreachable. It is ignored inside AWS.
Then set the flags and call the handler:

```powershell
$env:SAAYAM_SESSION_MEMORY_DEMO = "1"
$env:SAAYAM_MEMORY_SQLITE_PATH = ".local/session_memory.db"   # optional; this is the default
python -m pytest tests/test_lambda_session_memory.py           # offline, model mocked
```

`.local/` is git-ignored.

#### Regression tests covering this feature

All run offline: the summarizer and the answer model are mocked, and SQLite
uses a temporary file.

| File | Proves |
| --- | --- |
| `test_lambda_session_memory.py` | Memory is off by default and never imported when off; sessions are isolated; 400/410 mapping; every server-side failure answers without memory. |
| `test_session_memory_corrections.py` | Facts the 20-message cap would drop survive in the summary, and a corrected fact replaces the old one. |
| `test_memory_integration.py` | The complete pipeline across requests through SQLite. |
| `test_session_sqlite.py` | Only summaries are stored; expiry; optimistic locking; restart on an edited or trimmed transcript; the per-request batch limit. |
| `test_session_memory_privacy.py` | Secrets never reach the summarizer or the store; deleted sessions stay deleted; summaries are capped after redaction. |
| `test_memory_validation.py` | Transcript validation, and that it keeps exactly the messages the answer service keeps. |
| `test_memory_summarizer.py` | Model fallback and summary handling. |
| `test_answer_memory.py` | The summary reaches the prompt as untrusted data, within the size cap. |
| `test_memory_controls.py` | View and delete. |

#### Limitations before production

- **Store:** SQLite must be replaced by a store shared across Lambda instances
  (for example DynamoDB with TTL) before the AWS gate can be lifted.
- **Authorization:** memory is keyed by `session_id` alone. In production it
  must also be bound to `user_id`, or anyone holding a session id can read it.
- **Client:** the web app does not yet send `session_id`, and the More
  Information chat stops at five questions (at most 11 messages), which never
  reaches the 20-message window. Memory has no effect on that chat until both
  change.

See [`docs/concepts/agentic_memory_implementation.md`](docs/concepts/agentic_memory_implementation.md)
for the design and the evaluation results.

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

## Branches & the `test` Sandbox

| Branch | Role | Deploys to | Coverage gate |
| --- | --- | --- | --- |
| `main` | Production | `ai-app-prod` | 90% |
| `dev` | Integration — every feature PR targets this | `ai-app-dev` | 90% |
| `test` | Sandbox — a mirror of `dev` for trying the latest tech stack | `ai-app-test` | none |

`test` exists so new libraries, models, runtimes and infrastructure ideas can be
tried against the current `dev` codebase, on a real Lambda, without risking the
integration or production environments. The deploy job in
`.github/workflows/python-ci-cd.yml` uploads a `test` build to
`s3://saayam-virginia-private/code/test/` and creates or updates the
`ai-app-test` function; tests still run, but without the 90% coverage gate.

### Rules for the sandbox

- **`test` follows `dev`.** It is refreshed from `dev` regularly. Do not
  keep work on it that is not also on a feature branch.
- **Real changes still go to `dev`.** If an experiment on `test` works, open a
  normal pull request into `dev` from a feature branch based on `origin/dev`.
- **Pull requests into `test` run the test suite**, the same as pull requests
  into `dev`.

### Syncing `test` with `dev`

`test` is `dev` plus this sandbox README and the CI trigger for pull requests
into `test`. To bring in the latest `dev`, merge it:

```bash
git fetch origin
git switch test
git merge origin/dev
git push origin test
```

That push triggers the sandbox build and deploy. If `dev` changed `README.md`,
keep `dev`'s version and re-apply the sandbox banner and this section. To drop
an experiment that is no longer needed, revert its merge on `test`.

### Trying an experiment

```bash
git fetch origin
git switch -c experiment/<topic> origin/test
# make the change, then
git push origin experiment/<topic>
# open a pull request into test; merge it to deploy to ai-app-test
```

### History before the sandbox

Before it became a mirror of `dev`, `test` carried the original Flask
prototype (`app.py`, `MetaAIAPI_app.py`, `templates/`, `static/`) and the
`Issue42/` volunteer-matching prototype. That content was replaced by `dev`'s
code in a merge, so it is still in `test`'s history and is also tagged
`archive/test-2025-04`.

---

## AI tech stack: grounded retrieval 

Grounded retrieval answers "which organizations can help with this?" from records
a person has verified, with a source behind every claim, instead of asking a
model to recall them. It returns nothing when nothing matches. It is an
experiment for issue #197 and is not wired into the deployed handler.

**Why.** `utils/search_orgs.py` asks a model for six "verified" organizations
with a size and a 0.0-5.0 rating from its own memory (`build_prompt`, line 118),
and nothing checks them. Here a record is served only if it is verified and every
claim has an `https` source. No model is called, so it is deterministic and has
no provider outage.

**Files added**

| File | What it is |
| --- | --- |
| `utils/grounded_orgs.py` | The module: dataset rules, the taxonomy as a graph, retrieval, `audit`, and the `--demo`. |
| `services/organizations.json` | The dataset. Currently 10 clearly labelled PROXY records (3 cities, plus one national helpline). |
| `docs/organizations_provenance.md` | The rules for adding a record. |
| `tests/test_grounded_orgs.py` | Offline tests. |
| `tests/fixtures/grounded_orgs_test_records.json` | Test-only fake records. Never copy these into the dataset. |

No existing code file is changed. This README section is the only edit to an existing
file, and `requirements.txt` is unchanged (standard library only).

**How it works.** `Taxonomy` builds a graph from the classifier's dotted category
IDs, so a request for "looking for a rental" (`3.5`) also reaches an organization
filed under the broader "housing assistance" (`3`). Rows are scored (exact, then
broader, then narrower, then keyword), filtered by service area, and returned in
the same shape as `find_organizations`, so every field the data team's aggregator
reads is present. A `grounding` block lists each result's `source_id` and the
source URL behind each field. `audit(organizations)` compares organizations from
any other source, such as the model, against the verified records.

### Run the experiment

Run everything from the repo root (the `ai/` folder), with your virtual
environment active. No API keys, AWS credentials or network are needed.

1. **Install** (once):

   ```
   pip install -r requirements.txt -r requirements-dev.txt
   ```

2. **Run the demo.** It sends six sample requests through grounded retrieval and
   prints what comes back:

   ```
   python -m utils.grounded_orgs --demo
   ```

   Expected output:

   ```
   Dataset: 10 records, each served only if verified and sourced

   REQUEST  category=HOUSING_ASSISTANCE  location="Chicago, IL"  text="I need a place to stay"
     -> Sample Chicago Shelter Network (proxy data)
        matched via: exact  (score 1.0, location fit 3)
        name sourced from: https://example.org/proxy/proxy-003

     -> Sample National Housing Helpline (proxy data)
        matched via: exact  (score 1.0, location fit 1)
        name sourced from: https://example.org/proxy/proxy-010

   REQUEST  category=LOOKING_FOR_RENTAL  location="Houston, TX"  text="looking for a rental"
     -> Sample Houston Shelter Network (proxy data)
        matched via: broader  (score 0.6, location fit 3)
        name sourced from: https://example.org/proxy/proxy-006

     -> Sample National Housing Helpline (proxy data)
        matched via: broader  (score 0.6, location fit 1)
        name sourced from: https://example.org/proxy/proxy-010

   REQUEST  category=DONATE_CLOTHES  location="Seattle, WA"  text="I want to donate clothes"
     -> Sample Seattle Clothing Closet (proxy data)
        matched via: exact  (score 1.0, location fit 3)
        name sourced from: https://example.org/proxy/proxy-008

   REQUEST  category=HOUSING_ASSISTANCE  location="Denver, CO"  text="I need a place to stay"
     -> Sample National Housing Helpline (proxy data)
        matched via: exact  (score 1.0, location fit 1)
        name sourced from: https://example.org/proxy/proxy-010

   REQUEST  category=FOOD_ASSISTANCE  location="Denver, CO"  text="I need food"
     -> nothing returned (no verified record matches)

   REQUEST  category=TUTORING  location="Chicago, IL"  text="math tutoring"
     -> nothing returned (no verified record matches)
   ```

   Importing the project's existing `utils/search_orgs.py` may first print a few
   `INIT` lines saying no Groq or Gemini key and no AWS region were found. That is
   expected here: this experiment calls no model and no cloud service.

3. **Try your own request.** The arguments are subject, description, location and
   (optionally) a category name from `utils/predict_category_list.py`. It prints
   the JSON the handler would return, plus the `grounding` block:

   ```
   python -m utils.grounded_orgs "shelter" "I need a place to stay" "Chicago, IL" HOUSING_ASSISTANCE
   ```

4. **Run the tests** (offline by default; nothing here is marked `needs_network`):

   ```
   pytest tests/test_grounded_orgs.py -v
   pytest -m dataset        # the dataset rules and the proxy-data checks
   ```

### How to read the output

- **matched via** says how the record relates to the category asked for: `exact`,
  `broader` (the record is filed under a parent category), `narrower` (under a
  child) or `keyword` (only its keywords matched).
- **location fit** is 3 for a city match, 2 for a state, 1 for a national
  organization. A record that does not serve the place is never returned. When
  no location is given (the handler sends "United States"), only national
  organizations are returned: a city shelter is unlikely to help someone we
  cannot place.
- **name sourced from** is the URL the organization's name is backed by. Every
  claim in a served record has one; a record without them is dropped when the
  dataset is loaded.
- **nothing returned** is the intended answer when no verified record matches. The
  model-based search would instead write six plausible organizations.

### What the experiment shows

- A request is answered only from verified, sourced records (requests 1 and 3).
- The category graph finds a record a flat lookup would miss: a rental request
  reaches the shelter filed under Housing (request 2).
- Where there is no local record, only a national one answers (request 4), and
  where there is none at all, the answer is empty (requests 5 and 6).

**Limitations.** The shipped records are proxy data (made up, labelled `(proxy data)`), agreed
for this experiment; real use needs people to verify real records.
Matching is deliberately simple (category graph plus keywords). `size` and `rating`
are blank unless a source supports them. It is not wired into `find_organizations`.

`audit()` limits: it matches organizations to records by name only, so with real
data the same name in several cities (chains, national charities with local
chapters) would need a smarter key; a field the record leaves blank is reported as
`unsourced_fields`, not as a contradiction; and `location` is compared with the
record's service area, not the whole address string. `causes`, `categories`,
`service_area` and `keywords` are labels we assign, not sourced claims (see
`docs/organizations_provenance.md`).

---

## CI/CD GitHub Actions Deployment

Any push to the `dev` branch triggers the multi-job parallel deploy workflow defined in `.github/workflows/deploy_aws_lambda.yml`. 

To ensure successful deployments, define the respective AWS credentials (`*_ACCESS_KEY`, `*_SECRET_KEY`, and `*_LAMBDA_ARN`) as repository action secrets in GitHub.
