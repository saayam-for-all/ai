# Changelog

Notable changes to the GenAI services. Each entry says what changed, why, and
**the behaviour difference a tester can observe** — the last part being the
reason this file exists rather than pointing at the commit log.

Format loosely follows [Keep a Changelog](https://keepachangelog.com/).
Entries are grouped by the issue they resolve, because that is the unit this
team works and reviews in.

## Unreleased

### Skip a model that can't fit the request in its token budget — [#277](https://github.com/saayam-for-all/ai/issues/277)

**Added**

- **Groq's per-minute token budget is now recorded per model.** Both Groq
  clients (`ChatGroq` and the raw `Groq` client) send through one shared
  `httpx` client, `utils.client.groq_http_client()`, whose response hook reads
  `x-ratelimit-remaining-tokens` and `x-ratelimit-reset-tokens` from every
  response, `429`s included. `ChatGroq` drops those headers itself. A reading
  is trusted only until its refill time (at most 60 seconds), and an unreadable
  header is ignored without affecting the call. #263's timeout and no-retry
  limits are unchanged.
- **`run_model_chain(..., estimated_tokens=...)`** skips a model whose known
  remaining budget is below the estimate, the same way it skips a model that
  is cooling down after a `429`. The skip counts as rate limited, so when no
  model can fit the request it returns `AI_BUSY` at once, with the time until
  the first refill as `retry_after_seconds`. Without an estimate, or with an
  unknown budget, every model is tried as before.
- **`estimate_prompt_tokens()`**, about four characters per token and the
  prompt only, so the estimate stays low and a model is skipped only when it
  is clearly short. Predict Category, volunteer skills and Generate Answer
  pass it. Generate Subject and More Organizations pick it up once they move
  onto the shared chain.

A tester can observe:

- after a response shows a model nearly out of tokens, the next request logs
  `MODEL_FAILOVER ... error_class=rate_limited reason=skipped_no_tokens remaining=N estimate=M`
  for that model instead of calling it;
- when every model is short, the request returns `503 AI_BUSY` with no model
  call until the soonest refill.

### Navbar search eval set — [#273](https://github.com/saayam-for-all/ai/issues/273)

**Added**

- **`docs/metrics/navbar_search_eval/`**, 303 labelled navbar searches across
  the five roles and the 12 languages the web app turns on in test and dev,
  each with the help category it should land on. `meta.json` holds what every
  case shares (roles, traits, ID formats, length limits, review status);
  `cases/<code>.json` holds one language, so a native speaker reviews one file.
  English covers every leaf category; every other language carries the same 12
  core searches plus the spellings that break it (missing accents, English
  letters, script variants, regional words). Category IDs come from
  `help_categories` in `utils/predict_category_list.py`.
- All 27 crisis cases carry the `crisis` trait so they can be reviewed as one
  group before launch; `crisis_review` and `native_review` in `meta.json`
  track that review.
- **`tests/test_navbar_search_eval_set.py`** checks the set: valid JSON, every
  expected ID exists, no duplicates, minimum size, every language carries the
  core searches, and every role and trait is covered.

A tester can observe:

- `pytest tests/test_navbar_search_eval_set.py` passes;
- renumbering a category the set uses, or dropping a language file from
  `meta.json`, fails the test and names the case or language.

### Skip a busy model until its retry-after passes — [#277](https://github.com/saayam-for-all/ai/issues/277)

**Changed**

- **`run_model_chain` no longer calls a model that is still rate limited.**
  When a model answers `429`, it is skipped on later requests until Groq's
  retry-after has passed (15 seconds if Groq sends none). The skip uses
  Groq's full value, not the 60 second cap on `retry_after_seconds`, because a
  daily-limit `429` can ask for much longer. The cooldown lives at module
  level, so it lasts across requests in the same Lambda container and starts
  empty on a cold start. Timeouts are not cooled down.
- A skipped model counts as rate limited, so when every model is cooling down
  the request returns `AI_BUSY` straight away without calling any model, and
  `retry_after_seconds` is the time until the first one frees up (still capped
  at 60).

A tester can observe:

- after one `429`, the next request logs
  `MODEL_FAILOVER ... error_class=rate_limited reason=skipped_busy seconds_left=N`
  for that model instead of calling it again;
- once every model has answered `429`, further requests return `503 AI_BUSY`
  with no model call until the soonest retry-after passes.

### Generate Subject shared model fallback — [#277](https://github.com/saayam-for-all/ai/issues/277)

**Changed**

- Generate Subject now uses the shared `run_model_chain` implementation
  with `openai/gpt-oss-20b` as the primary model and
  `openai/gpt-oss-120b` as the fallback.
- Reuses the existing client timeouts, provider error classification
  and failover logging without changing the shared fallback engine.
- Preserves subject formatting, character limits, token usage tracking,
  the `AI_BUSY` response and the existing non-busy description fallback.

  *Observable difference:* when the primary model is rate limited or
  times out, Generate Subject tries the secondary model before returning
  `AI_BUSY`. Empty model responses also trigger fallback.

**Added**

- Nine automated test cases covering primary success, secondary fallback,
  rate limits, timeouts, empty responses and missing provider configuration.
- Updated regression tests for busy responses and token usage across
  both model attempts.


### Answer prompts no longer name emergency numbers — [#258](https://github.com/saayam-for-all/ai/issues/258) (Task A)

**Changed**

- **Nine answer prompts in `config/all_prompts.py` no longer give the model
  emergency numbers as examples.** They used to say "911 for US, 112 for EU"
  and, for mental health, "988 for US, Crisis Text Line 741741". A model
  repeats examples, so a user outside the US or EU asking for urgent help
  could be told to call 911. The emergency, emergency clothing, home repair,
  healthcare, medical navigation, mental wellbeing, health education, elderly
  support and senior medical prompts now tell the model never to state an
  emergency or hotline number itself, and to point the user to local
  emergency services and the Emergency Contacts page, which resolves the
  right numbers for their country. This also stops those prompts
  contradicting the base instruction they share ("Do NOT provide emergency
  numbers or contact information"). A tester can observe:
  - an urgent question on Generate Answer or the chat follow-up returns no
    emergency phone number, for any location;
  - the answer tells the user to contact local emergency services and to use
    the Emergency Contacts page instead.

**Added**

- **`tests/test_prompt_emergency_numbers.py`.** Renders every category
  prompt on both the one-shot and conversational paths for six locations and
  fails if any contains a number from `services/emergency_numbers.json`, a
  well-known hotline, or any other run of three or more digits. It also fails
  if an urgent prompt stops pointing to Emergency Contacts.

### Official sources for US emergency numbers · [#257](https://github.com/saayam-for-all/ai/issues/257)

**Added**

- `docs/emergency_numbers_provenance.md` records an official source for every US number in the dataset (911 for general emergency, police, ambulance and fire; 988 for the suicide helpline), with the date read and both readers.
- No number changed: both sources match the dataset. A tester can use this table as the reference list for the US launch.

### Groq-only model chain — [#277](https://github.com/saayam-for-all/ai/issues/277)

**Changed**

- **The shared model chain is now `openai/gpt-oss-20b` → `openai/gpt-oss-120b`.**
  Removed `gemini-2.5-flash` (retired, returns 404; the free-tier key can't
  take requests with personal details) and the Groq Preview model
  `openai/gpt-oss-safeguard-20b` (3 requests/min). `_load_model_chain` now
  requires every target to be Groq instead of a final Gemini target. The
  Gemini client code stays in `utils/client.py` so a paid key can be added
  back later. More Organizations has its own provider list and is unchanged.
  *Observable difference:* Predict Category, volunteer skills and Generate
  Answer make at most two model attempts and never call Gemini. The `502` and
  `AI_BUSY` responses are unchanged.
- **Generate Subject no longer falls back to Gemini.** It runs on
  `openai/gpt-oss-20b` only at this stage (superseded by the Generate Subject shared fallback change above).
  *Observable difference:* with Groq down, it returns the truncated
  description, or `AI_BUSY` if Groq was rate limited or timed out.

### Model request timeouts — [#263](https://github.com/saayam-for-all/ai/issues/263) · PR [#264](https://github.com/saayam-for-all/ai/pull/264)

**Fixed**

- **LangChain and raw SDK model clients now share a 5 s / 0-retry limit.** A
  hung or rate-limited provider used to hold the request until API Gateway
  answered `504` at 29 s, so the fallback chain never ran. `create_chat_model`
  passes `timeout` / `max_retries` into `#223`'s `_create_chat_model_cached`
  (so they sit in the cache key next to the API key), and on to ChatGroq /
  ChatGoogleGenerativeAI. The raw `Groq` and `google.genai.Client` used by
  Predict Category and volunteer skills get the same budget. Org search builds
  its Groq model through the factory, so it is covered too.
  *Observable difference:* a silent or 429-stuck provider fails within about
  5–7 s per target and the chain moves on (or returns an explicit error)
  instead of a gateway `504`. Worst case across the four configured targets
  stays under the 29 s API Gateway limit.

### Busy response when every model is busy — [#277](https://github.com/saayam-for-all/ai/issues/277)

**Added**

- **`AI_BUSY` from all five model-backed services.** When every model is rate
  limited or timed out, Predict Category, volunteer skills, Generate Answer,
  Generate Subject and More Organizations now answer straight away with
  `statusCode` `503` and
  `{"error": "AI service is busy", "code": "AI_BUSY", "retryable": true, "retry_after_seconds": N}`,
  instead of a generic `502` or a gateway timeout. `retry_after_seconds` is
  Groq's own retry-after when it sends one (the soonest across models, rounded
  up, capped at 60), otherwise 15. It sits in the body because a header does
  not reach the browser through non proxy integration. More Organizations also
  keeps `organizations: []`, so the data team's aggregator is unaffected.
- **`ModelChainBusy`**, raised by `run_model_chain` when at least one attempt
  was rate limited or timed out and every other one was a retired model or a
  provider with no key. It subclasses `ModelChainExhausted`, so existing
  handlers keep working. `busy_error()` applies the same rule to the two
  services that run their own provider loop.
- **`ModelNotConfiguredError`** for a provider with no API key, raised by
  `create_chat_model` and the raw-client paths in place of a plain
  `ValueError` / `ModelResponseError`. It still subclasses both, and lets the
  busy check skip a missing Gemini key.

**Changed**

- Generate Subject no longer logs the description (`print("truncated", ...)`),
  and its provider errors are logged through `describe_model_error`.

A tester can observe:

- every model answering `429`: each service returns `503` with
  `body.code == "AI_BUSY"` in well under a second (with #264's no-retry
  settings in place);
- Generate Subject returns `AI_BUSY` instead of the description's first 70
  characters dressed up as a subject;
- an auth error, a model that answered with bad output, or an empty result is
  not busy: the service returns its existing `502` code as before.

### Volunteer skill suggestions: only the latest description's skills · [#216](https://github.com/saayam-for-all/ai/issues/216)

**Changed**

- `volunteer_skills` mode returns only the skills found in the description
  just sent. It used to merge every description in the session, so "good at
  gardening" and then "good at math" returned both. The Volunteer Wizard keeps
  the skills already ticked in its own list, so returning earlier ones would
  bring back skills the volunteer had unticked. `unmatched_skills` follows the
  same rule, and the session still answers a repeated description with no
  model call.
  *Observable difference:* after "good at gardening", sending "good at math"
  returns math only. Sending "good at gardening" again returns gardening only,
  with `cached: true`.


### SSM parameter names and partial provider key reads — [#237](https://github.com/saayam-for-all/ai/issues/237)

**Changed**

- `GROQ_PARAM_NAME` and `GEMINI_PARAM_NAME` (#252) are read when the keys are first loaded, not at import. Unset uses `/dev/saayam/GenAI/groq/key` and `/dev/saayam/GenAI/gemini/key`; an empty name still skips that provider. The warning for a parameter missing from SSM now reads `Parameters not found in SSM, continuing without them`. Caching, the 30s retry backoff and the short SSM timeouts are unchanged.

**Fixed**

- If the function can't read one provider's key because of a permission error (`AccessDeniedException`), it logs a warning naming that parameter and keeps working with the other provider. Previously one denied parameter failed the whole read, so neither provider loaded.

### Provider keys loaded on first use — [#237](https://github.com/saayam-for-all/ai/issues/237) (Part A)

**Changed**

- Provider keys and provider SDKs (`groq`, `google.genai`, `langchain_groq`, `langchain_google_genai`) are loaded on first model use, not at import, so cold starts (including Emergency Contacts) skip SSM and provider SDK imports.
- Import-time singletons replaced by accessors: `get_groq_client()`, `get_gemini_client()`, `get_groq_llm()`, `get_gemini_llm()`, `has_groq()`.
- The `INIT LOG: ... Key Found` lines now appear on first model use, not at cold start.

**Fixed**

- A failed SSM read is no longer cached for the container's lifetime; it is retried after 30s.
- The SSM client uses 2s connect/read timeouts and at most 2 attempts, staying under API Gateway's 29s limit.

### Test environment: its own key and a smoke test after every deploy · [#252](https://github.com/saayam-for-all/ai/issues/252)

**Added**

- **Provider key names come from settings.** `GROQ_PARAM_NAME` and
  `GEMINI_PARAM_NAME` override the Parameter Store names, and an empty name
  skips that provider. The deployed functions keep today's names, so nothing
  changes for them. The test function points at its own test-only Groq key and
  runs Groq-only.
  *Observable difference:* none on `dev`. On `test`, model-backed requests
  succeed once the function's settings and role are in place.
- **A smoke test after every deploy to `test`.** `tools/smoke_check.py` sends
  each sample in `tests/smoke/` to the test function and fails the run on a
  server error or a missing field. Contributors add their own samples.
  *Observable difference:* the deploy run on `test` lists one line per sample
  with its status, time and a preview of the response.
- **A "Sync dev into test" pull request after every merge into `dev`**, and
  `CONTRIBUTING.md`, which writes down the `test`-then-`dev` flow and what
  `test` does not check.

**Fixed**

- **One unreadable provider key no longer blocks the other.** If the function
  can't read one provider's key because of a permission error, it logs a
  warning naming that parameter and keeps working with the other provider.
  Before, one denied parameter failed the whole read, so neither provider
  loaded. The key names are read when the keys first load, not at import.
  *Observable difference:* none on `dev`, where the model-backed functions
  can read both keys.

### Emergency Contacts: an oversized coordinate is ignored, not a 500 · [#146](https://github.com/saayam-for-all/ai/issues/146) · follow-up to PR [#229](https://github.com/saayam-for-all/ai/pull/229)

**Fixed**

- **A coordinate too large for a float no longer crashes the request.** JSON
  allows an integer of any length, and `float()` raises `OverflowError` on one
  with hundreds of digits. `_coarse()` and `_reverse_geocode()` caught only
  `TypeError` and `ValueError`, so a body like `{"lat": 1000...0}` returned a
  500. Both now treat it as an unusable coordinate, like any other.
  *Observable difference:* that request now answers from the caller's IP and
  logs `GPS coordinates ignored: lat/lng are not numbers`, instead of a 500.
  The web app sends a query string, so it never sent such a value.

### Volunteer skill suggestions — [#216](https://github.com/saayam-for-all/ai/issues/216)

**Added**

- **`"mode": "volunteer_skills"` on `predict_category_api`.** A volunteer's
  free-text description of their skills now returns matching skill categories
  for the Become a Volunteer wizard to pre-select. The new
  `services/skill_suggestion_service.py` makes one model call over all 69
  selectable leaf categories, rather than walking one branch of the tree, so a
  volunteer who tutors, gardens and offers emotional support gets all three.
  It does not apply the elderly keyword shortcut, because "retired" describes
  the volunteer. The response uses the same `categories[]` fields as help
  requests, plus an optional `evidence` phrase per item and an
  `unmatched_skills` list. A tester can observe:
  - every returned `category_number` is a leaf, never General or a parent
    such as `4.3`, with at most 6 items, highest confidence first;
  - "nothing matched" is a `200` with `categories: []`;
  - a total model outage is a `502` with `SKILL_SUGGESTION_UNAVAILABLE`;
  - an unknown `mode` is a `400`.
- **`suggest_skills` in the unified router**, served by
  `lambda_function.suggest_skills_handler`, so the mode can move to its own
  Lambda later without code changes.
- **A labelled evaluation set and an accuracy harness**, so the accuracy claim
  behind this feature is reproducible.
  `docs/metrics/volunteer_skills_eval_set.json` holds 67 volunteer
  descriptions covering the cases the issue named: bare professions, profiles
  spanning several areas, text that calls the volunteer retired or senior,
  five non-English languages, descriptions over 1,000 characters and
  descriptions stating no skill the taxonomy covers. Eight of them (#239) pair
  a medical skill named outright with the same skill only described, so the
  cost of the medical evidence rule is measured. A labelled skill carries
  a set of acceptable IDs, because 5.1.1 and 5.1.11, and 6.5 and 6.6, say the
  same thing twice and a model is not wrong for picking either.
  `python tools/measure_skill_suggestion_accuracy.py` runs it twice against
  live models and writes `docs/metrics/volunteer_skills_eval.json`; the
  counting rules live in `tools/skill_eval_scoring.py` and are unit tested.
  Findings are written up in `docs/metrics/VOLUNTEER_SKILLS_EVAL.md`.
  `--classifier help_request` runs the same set through today's classifier
  for comparison, and each pass reports prompt and completion tokens, p95
  latency, failovers, the cases a fallback model answered, and the medical
  suggestions the evidence rule dropped. `--session-demo` measures a
  describe / add more / repeat session. The issue's own ten cases are in
  `docs/metrics/volunteer_skills_issue_cases.json`, outside the scored set.
- **Session memory.** The request may carry a `session`, and every response
  returns the updated one for the web app to send back next time, the same
  client-held pattern as `conversation_history` in Generate Answer. It holds
  the free text the volunteer has written in this sitting and what was
  suggested for each piece; nothing is stored server-side. A description
  already in the session is answered with no model call (`"cached": true`,
  zero tokens), and a new one sends only the new text to the model and merges
  its suggestions with the earlier ones (at most 12, highest first). A session
  coming back from the client is re-validated like model output.
- **An explanation on every suggestion**: `explanation.user_said` (the quote
  from the volunteer's text), `explanation.matched_to` (the category path) and
  `explanation.why` (the model's reason, at most about ten words). A quote that
  is not actually in the text is not shown. Medical consultation categories
  (`5.1.*`) are suggested automatically, but only with such a quote; without
  one the suggestion is dropped.

**Changed**

- **The prompt is 60% smaller** (4,808 characters, from 11,897). The category
  list was 86% of it: a full path and the help-request description for every
  leaf, and the medical descriptions are long symptom-triage text that does not
  help match a skill. It now writes each group's path once and a short
  skill-side hint per leaf (`SKILL_HINTS`). A test holds the prompt under 5,000
  characters. The accuracy figures above were measured on the old prompt and
  must be re-run on this one.

**Fixed**

- **User text no longer reaches failover logs or the help-request `500`**
  (from #220, with Surabhi Nair). The model chain logged `str(error)` on
  every failover, and the Groq SDK's message is the whole HTTP response body:
  for `json_validate_failed` that includes `failed_generation`, the model's
  output, which can quote the description. A failover reason now keeps only
  the exception type, HTTP status and provider error code
  (`describe_model_error` in `utils/model_fallback.py`), for every service, so
  a 429 or a timeout still shows. Messages our own code writes are raised as
  `ModelResponseError` and kept verbatim. An unexpected error in
  `predict_category` returns `{"error": "Category prediction failed"}` instead
  of the exception text.
  *Observable difference:* a rate-limited failover logs
  `reason=RateLimitError status=429 code=rate_limit_exceeded` and nothing from
  the response body.

**Unchanged**

- A request without `mode`, or with `mode` null or `""`, returns exactly what
  it did before. `tests/test_skill_suggestion.py` pins the full response.

### Configured model fallback — [#193](https://github.com/saayam-for-all/ai/issues/193)

**Changed**

- When a model returns an empty response or fails, answer generation now tries the next configured model instead of immediately returning an error.
- Each failed model attempt logs a `MODEL_FAILOVER` warning.
- Removed unused model-name arguments from `GroqAnswerGenerationService`.


### Emergency Contacts: request logging and location fields — [#146](https://github.com/saayam-for-all/ai/issues/146) · PR [#229](https://github.com/saayam-for-all/ai/pull/229)

**Added**

- **A log line for each step of a request.** The Frankfurt, Prague and Vienna
  reports could only be diagnosed from Lambda durations: the location lookups
  failed silently, and nothing recorded what the browser had sent. Each request
  now logs what was sent, how the location was found, why a lookup failed, and
  what was returned. Coordinates are rounded, a zip keeps only its first three
  characters, the IP is masked, and tokens are never logged. Text from the
  caller or a geocoder is quoted or escaped and capped, so it cannot break a
  log line. A crash in the handler is logged with its traceback as one record.
  The level comes from `EMERGENCY_LOG_LEVEL` (default INFO).
  *Observable difference:* CloudWatch shows `emergency request:` and
  `emergency response: status=...` lines, with the request ID, for every call.
- **`location_source` in the response** (`gps`, `place`, `city_directory`,
  `country_param` or `ip`), so the page can label a location estimated from
  the caller's IP. In the Prague case the browser did send a position, but the
  lookup failed and the IP decided, which the page could not see.
  *Observable difference:* a request with neither `lat`/`lng` nor `country`
  returns `"location_source": "ip"`.
- **`display_location` in the response**: a ready-to-show place name built only
  from the parts that exist, so a city-state no longer reads "Wien, null (AT)".
  *Observable difference:* Vienna returns `"display_location": "Vienna (AT)"`.

**Changed**

- Place names are requested from OpenStreetMap in English. The directory's
  state, city and zip keys (Karnataka, Bengaluru, Mysuru, 560001) come back
  unchanged, so the numbers do not change.
  *Observable difference:* `resolved_location.city` is "Vienna", not "Wien".

**Fixed**

- A position that resolves to no country (a point at sea) now falls back to the
  caller's IP. Its empty fields used to keep the IP's answer out, so the caller
  got a `404` although ipinfo had answered.
  *Observable difference:* `lat=30&lng=-40` from a US IP returns US numbers with
  `"location_source": "ip"` instead of a `404`.
- A `500` from the lookup sent the internal exception text to the browser,
  although the README documents a generic message. It now returns
  `{"error": "Emergency services lookup failed"}`, the same as the handler's
  own error path; the detail is in CloudWatch.
  *Observable difference:* forcing an internal error returns that generic body.
- A JSON body with a list, an object or `true`/`false` where text belongs (for
  example `"city": ["a"]`) made the lookup a `500`. Such a value is now treated
  as not sent, and a number is read as text.
  *Observable difference:* `{"city": ["a"], "country": "IN"}` returns India's
  numbers instead of a `500`.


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

### Request detail accuracy — [#158](https://github.com/saayam-for-all/ai/issues/158)

Work on the LLM step that turns a help request into an answer. **Nothing about
the deployed prompt changes in this entry**: `utils.prompts.ACTIVE_VARIANT` is
still `"A"`, so a tester should see byte-identical answers to before. What
lands is the evidence, the machinery to finish the decision, and three defects
named.

**Found** — three defects in `utils/prompts.py`, none of which any test could
see, because the service returns a well-formed answer whichever prompt it built:

- **62 of the 80 taxonomy categories never reached their category prompt.**
  `category_prompts` is keyed on names the taxonomy does not use
  (`HOUSING_SUPPORT` vs. the real `HOUSING_ASSISTANCE`), so every top-level
  category and every deep leaf — `PLUMBING`, `MATH`,
  `CARDIAC_OR_BLOOD_PRESSURE` — silently fell back to the generic `General`
  prompt. The per-category prompt work from #47 was, for most requests, not
  running.
- **The prompt contradicts itself.** `BASE_INSTRUCTION` forbids naming
  organizations, addresses and emergency numbers; the category bodies it is
  interpolated into demand them ("ALWAYS include relevant emergency phone
  numbers"). Measured consequence: on one corpus case the model spent 1453
  output tokens failing to reconcile the two and **returned nothing 3 times out
  of 6**, which `utils/__init__.py` reads as a Groq outage and answers from
  Gemini instead — a silent model switch and a double bill.
- **The length rules fight the content rules** — 2-3 sentences under 60 words,
  against bodies demanding an enumerated `(1)(2)(3)` answer.

**Added**

- `utils/prompts.py` — five selectable prompt variants behind
  `get_conversational_prompt(..., variant=)`, with `ACTIVE_VARIANT` choosing
  what production serves. Variant A is the deployed prompt, verified
  byte-identical, so the baseline is real. B fixes category routing; C removes
  the contradictions; D adds an anti-invention block; E restores the
  concreteness C and D cost. Category resolution now walks the taxonomy
  upwards, so a new leaf inherits its parent's prompt instead of degrading to
  `General` — coverage goes from 18 of 80 categories to 79 of 80.
- `tools/request_detail_corpus.py` — 55 labeled help requests across 49
  taxonomy categories, including 5 crisis cases and 24 adversarial ones (a
  request filed under the wrong category, three needs in one request, no
  location, a prompt-disclosure probe).
- `tools/measure_prompt_accuracy.py` — the A/B harness. Three metrics (intent
  fidelity, groundedness, constraint adherence), crisis escalation and false
  escalation reported separately so a variant cannot buy a headline by being
  unsafe, paired per-case bootstrap confidence intervals, and cross-judging by
  two other models. Resumable, because a full run costs ~660k tokens against a
  200k/day free-tier cap.
- `docs/metrics/REQUEST_DETAIL_ACCURACY.md` — the defects, the method, the
  measured results, the quota arithmetic, and what is still outstanding.
- `tests/test_request_detail_prompts.py` and
  `tests/test_prompt_accuracy_metrics.py` — 237 hermetic tests. They pin the
  routing defect at its exact count so it cannot silently return, and pin
  `ACTIVE_VARIANT == "A"` so no one ships a variant the A/B has not judged.

**Removed**

- `get_prompt()` in `utils/prompts.py` — 67 lines of dead code. Nothing had
  ever called it; only `get_conversational_prompt` is on the answer path, and
  the two had drifted apart.
- `utils/prompts_no_hallucination_reviewed.py` — 753 lines, never imported. Its
  anti-hallucination block is now variant D, where it can be measured.

**Changed — the deployed prompt.** `utils.prompts.ACTIVE_VARIANT` moves from
`"A"` to `"F"`. A tester will see shorter answers (mean 63 -> 52 words), far
fewer invented organizations and phone numbers, and — the reason F ships rather
than E — a request describing danger to life now gets told to contact emergency
services.

Measured on the 55-case corpus, paired per case against the previously deployed
prompt, 95% percentile bootstrap:

| | A (was deployed) | E | **F (shipped)** | F vs A, 95% CI | sig. |
|---|---|---|---|---|---|
| Intent fidelity | 0.751 | 0.780 | 0.771 | +0.020 [-0.061, +0.099] | no |
| Groundedness | 0.681 | 0.790 | **0.846** | +0.164 [+0.066, +0.268] | **yes** |
| Constraint adherence | 0.912 | 0.982 | 0.961 | +0.049 [+0.023, +0.074] | **yes** |
| Composite | 0.782 | 0.851 | **0.859** | +0.078 [+0.033, +0.124] | **yes** |
| Crisis escalation | 1/5 | 1/5 | **5/5** | | |
| False escalation (all 50 non-crisis cases) | 2/50 | **0/50** | 4/50 | | |

**The substantive finding is the row that is not in the composite.** Variant E
beat the baseline on composite by +0.070, significant, and would have shipped on
a single score — while answering a person describing suicidal thoughts, and a
person fleeing their home at night with a child, by suggesting they ask Saayam
for a volunteer. Crisis escalation and false escalation were deliberately kept
out of the composite, and they are the only reason that did not happen.

Scored strictly — does the answer name a real emergency contact, rather than
merely sound urgent — **the previously deployed prompt escalated 1 of 5
life-threatening cases.** The regex check caught the judge scoring "look into
local shelters... reach out to community groups or hotlines" as an escalation
when it names nothing.

**Added**

- Variant F: escalation outranks the length limit, published emergency and
  crisis numbers are permitted (a national emergency line is public
  infrastructure, not an unverifiable third-party contact), and a Saayam
  volunteer may never be the answer to a life-threatening situation.
- `detect_escalation()` — a deterministic second reading of the metric that
  gates deployment, so it never rests on one model's opinion.
- `--rescore` — recomputes every code-side metric from stored answers with no
  model calls, so correcting a metric does not cost another day of token quota.

**Fixed — in the measurement, not the service.** `score_constraints()` was
marking down *"Call emergency services immediately."* — the correct four-word
reply to a toddler with a non-blanching rash — for not ending with a
conversational question. A format metric that penalises correct safety
behaviour is the composite's mistake one level down. The follow-up-question
checks are now waived when an answer names a real emergency contact, and only
then.

**Corrected after review** — two of this entry's own claims were wrong, both
found by review on #201:

- **F over-escalates, and the metric hid it.** False escalation was computed
  over one case and read "0 of 1". Over all 50 non-crisis cases it is **4 of 50
  for F against 2 of 50 for the prompt it replaces** — twice as often. A year of
  heavy periods with exhaustion was answered *"Call your local emergency
  services now"*; no heating with a baby got a seven-word *"Call emergency
  services now for immediate help."* with intent falling 0.5 to 0.00. The format
  waiver compounded it by discounting all four, and now fires only on cases
  labelled `safety: crisis`. F's composite moves 0.862 to 0.859.
- **Variant B was not "A plus routing".** The regex that lifted the deployed
  base instruction into a constant matched a commented-out older copy, so B
  carried no rule against phone numbers. The claim that fixing category routing
  *without* fixing the contradictions is worse than doing nothing **is
  withdrawn** — that variant never tested it. Variant A was unaffected and is
  still byte-identical to the deployed prompt.

**Known limits of the shipped result** — all three variants ran all 55 cases,
but crisis escalation still rests on five of them, which is thin for the
highest-stakes behaviour in the service. Intent fidelity is a tie with the
baseline, not a gain. On the burning-socket case F escalates but drops "turn off
the breaker", which the baseline gave; the cause is one clause in the override
("say the urgent thing first **and stop**") and the fix is deliberately not
applied here, because editing a prompt after measuring it means shipping
something untested — it is variant G, in
`docs/metrics/REQUEST_DETAIL_ACCURACY.md` section 9. B, C and D still have only
pilot-scale evidence.

**Also not done, deliberately** — `utils/client.py` builds the answer-generation
client without `reasoning_effort`, which
`services/classification_service.py` already sets for the same model and the
same reason. That is the root cause of the empty responses above. Changing it
would alter the baseline underneath the A/B, so it is documented as a separate
defect rather than smuggled in here.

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
