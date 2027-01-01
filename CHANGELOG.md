# Changelog

Notable changes to the GenAI services. Each entry says what changed, why, and
**the behaviour difference a tester can observe** — the last part being the
reason this file exists rather than pointing at the commit log.

Format loosely follows [Keep a Changelog](https://keepachangelog.com/).
Entries are grouped by the issue they resolve, because that is the unit this
team works and reviews in.

## Unreleased

### Telugu native review of the navbar search words — [#273](https://github.com/saayam-for-all/ai/issues/273)

The Telugu crisis phrases and category words were machine-translated, formal
Telugu that people don't type (దుస్తులు, వసతి సహాయం), and Telugu typed in
English letters matched almost nothing. A native speaker reviewed both lists
for the words people actually use, which mix in a lot of English.

**Changed**

- **Crisis phrases (te, te-Latn)**: everyday ways of saying self-harm, danger,
  medical and disaster phrases, in Telugu script and English letters. A phrase
  counts only with its context: "nenu chachi potha" fires, "nen pota office ki"
  doesn't. Bare `మంటలు` is removed, because "kadupu lo mantalu" means acidity.
- **Category words (te)**: formal terms replaced with what people type
  ("battalu", "pipe leak", "roommate kavali", "table ammali", "old age home").
- **Eval set (te)**: 13 cases become 29, mostly romanized, with crisis
  lookalikes. Telugu is marked natively reviewed.

**What a tester sees**: "naaku blankets kavali" lands on Emergency Clothing,
"pannu noppi ga undi" on Dentist, "nenu inka batakanu" shows the Emergency
Contacts card, and "kadupu lo mantalu" doesn't.

### Set each service's model order in config · [#375](https://github.com/saayam-for-all/ai/issues/375)

Groq's free plan now allows 100 requests a day per model. Every service starts
on `gpt-oss-20b`, so it carries nearly all the calls while `gpt-oss-120b`
mostly waits. Moving a service to the other model should be a config change.

**Added**

- **`service_order` in `config/model_routing.json`** sets the model order for
  each service: More Organizations, Generate Answer, Predict Category,
  volunteer skills, Generate Subject and Summarize Memory. `model_chain` is
  unchanged and still holds each model's options. `search_orgs` is set to
  `gpt-oss-120b` then `gpt-oss-20b`; every other service keeps `gpt-oss-20b`
  then `gpt-oss-120b`.
- `run_model_chain` without `targets` uses the order set for its operation's
  service (the part of the name before the first dot), and the default chain
  for a service that isn't listed. A model a service doesn't list stays at
  the end as a fallback. A bad `service_order` fails the cold start.

A tester can observe: nothing yet. Every live service keeps its current
order. More Organizations reads this order once its own hardcoded order is
removed.

### Generate Subject: a faster first call after idle · [#322](https://github.com/saayam-for-all/ai/issues/322)

**Changed**

- **A cold start loads only the service it serves.** All five functions share
  `lambda_function.py`, which imported every service at module scope, so each
  cold start paid for all of them, LangChain included. Each handler now
  imports its own service, the way `_lookup_request` already imported the
  database driver.
- **`utils/__init__.py` no longer loads LangChain.** The chat answer service
  moved to `utils/chat_service.py`. Every service imports something from
  `utils`, so Predict Category was loading `langchain_core` without using it.
- **Generate Subject calls Groq through the raw SDK**, like Predict Category,
  instead of LangChain's `ChatGroq`. Same model, temperature, reasoning effort,
  prompt, 70-character limit, fallbacks and `AI_BUSY` behaviour.
  *Observable difference:* the first Generate Subject call after the function
  has been idle is faster. Locally, the cold path (import plus first client
  build, no model call) went from 10.65 s to 4.55 s and peak memory from
  55.3 MB to 34.2 MB; importing `lambda_function` went from 7.9 s to 1.0 s.
  Deployed numbers are recorded on the issue. Responses and warm-call times
  are unchanged. More Organizations and Generate Answer still use LangChain.

**Added**

- **One `SUBJECT_TIMING` log line per Generate Subject request**, next to
  `TOKEN_USAGE`: `key_load_ms`, `client_build_ms`, `model_call_ms`, `total_ms`,
  `attempts`, the last model tried, and `answered_by` (`groq`, or `null` when
  no model answered). When the model chain falls back, `model_call_ms` adds up
  every attempt and the key and client times are the first attempt's. It
  never contains the description or the subject.
  *Observable difference:* CloudWatch shows where a slow call spent its time.
- **`tests/test_cold_start_imports.py`** checks, in a fresh interpreter, that
  importing `lambda_function` loads no LangChain or provider SDK, and that
  Generate Subject and Predict Category answer without LangChain.

### Log the status our handlers really return — [#386](https://github.com/saayam-for-all/ai/issues/386)

The model-backed routes use non proxy integration, so a `502` or `503` we
return reaches the client, the API Gateway metrics and the access logs as HTTP
200. Nothing recorded the real status, so failures could only be counted by
hand.

**Added**

- **One `HANDLER_RESULT` line per request** from Predict Category, volunteer
  skills, Generate Subject, Generate Answer and More Organizations: the
  service, the status, our error `code` or `degraded` marker, the duration and
  the Lambda request ID. It never contains the request or the answer.

A tester can observe: a new log line in CloudWatch. Responses are unchanged.

### GenAI cost model · [#194](https://github.com/saayam-for-all/ai/issues/194) · PR [#227](https://github.com/saayam-for-all/ai/pull/227)

**Added**

- **`docs/metrics/GENAI_COST_MODEL.md`**: what a help request costs, what it
  would cost at higher volumes, what the free plan covers, when self-hosting
  would pay off, and a monthly review. Documentation only, no service changes.
- **A full help request costs about $0.0011** ($1.09 per 1,000) at Groq's
  December 2026 prices, or up to $0.0015 when `gpt-oss-120b` answers the two
  services that can fall back to it. The same request cost $0.00068 at
  October's prices.
- **Groq's free plan covers about 19 full help requests a day.** From
  14 December 2026 it allows 100 requests a day per model, and one help request
  makes 5.25 model calls. Past the limit the API answers `503 AI_BUSY`.
- **Self-hosting breaks even at about 347,000 help requests a month.**

**Changed**

- **The token baseline is measured again**, on `271a402` after #212 and #213.
  A help request uses 4,850 tokens on Groq alone, down from 8,116 in the
  September run. The live logs for 1 to 14 December average 4,834.
- **The CloudWatch query in `TOKEN_BASELINE.md`** now pulls `service` and
  `total_tokens` out of the log line with patterns. The `TOKEN_USAGE` prefix
  stops CloudWatch from reading them as fields.

### Keep the Groq SDK's HTTP defaults on the shared client — [#277](https://github.com/saayam-for-all/ai/issues/277)

**Fixed**

- `groq_http_client()` is now built from the Groq SDK's `DefaultHttpxClient`
  instead of a plain `httpx.Client`. Passing our own client replaced the SDK's,
  which dropped its defaults: following redirects and its connection limits.
  The rate-limit hook and #263's timeout and retry settings are unchanged.

A tester can observe: nothing in normal use. Groq calls behave as before; a
redirect from Groq would now be followed instead of failing.

### Generate Answer: Stewards and above can ask about any request · [#169](https://github.com/saayam-for-all/ai/issues/169)

**Added**

- **Stewards, Admins and Super Admins can use the AI chat on someone else's
  request.** The lookup only finds a request for its creator or beneficiary, so
  an Admin asking about anyone else's got "No request found". Their role now
  comes from the login the web app already sends, checked the same way as for
  the navbar search, and for those three roles the request is found by its ID.
  The login is checked only when the lookup finds nothing, so people asking
  about their own requests are answered exactly as before, and a login that is
  missing, expired, changed or can't be checked gets today's answer.
  *Observable difference:* none until the DevSecOps step below is done. After
  that, an Admin asking about another person's request gets 200 with
  `source: "database"` instead of 404. A Beneficiary or Volunteer still gets
  404.

**Changed**

- **The code that reads a person's role from their login moved** from
  `services/navbar_search.py` to `services/caller.py`, unchanged, so Generate
  Answer can use it without loading the search. *Observable difference:* none.

**Waiting on other teams**

- DevSecOps: pass the `Authorization` header on to Generate Answer, and give
  the function the same two sign-in settings the navbar search needs.
- Frontend: the Steward dashboard still lists sample requests, which aren't in
  the database, so Stewards can't use this from the web app yet. Admins and
  Super Admins can.

### Navbar search: loads on the test function, and reads the database's current names · [#273](https://github.com/saayam-for-all/ai/issues/273)

**Fixed**

- **The search answered 500 on the test function.** The build runs on a newer
  Linux than Lambda does, so pip packed a build of `cryptography` that can't
  load there, and the search is the first code to import it. The build now asks
  for packages made for Lambda. One of the 59 files it packs changes. The live
  functions are built in AWS's own container, which already picked the right one.
  *Observable difference:* the smoke sample "Navbar search: refuses a call
  without a login" gets 401 instead of 500. No other service changes.
- **The search used table names the live database no longer has.**
  `services/search_store.py` read `request`, `req_user_id`, `request_status` and
  `user_category`, renamed under
  [database#73](https://github.com/saayam-for-all/database/issues/73) and
  [database#224](https://github.com/saayam-for-all/database/issues/224), so ID
  lookups, a person's own requests and the people results would have failed
  there. It now asks the database which names it has, once per container, as
  Generate Answer does, and works with either set. A person's role comes from
  `user_category_map` where there is one, the highest if they hold several, and
  their own requests include those created for them.
- **Statuses go by name, not by number.** The Request service and the database
  repo number the same statuses one apart, so a fixed number could have shown a
  deleted request. The names now come from the database's own status table, and
  a request whose status has no name stays hidden.

**Waiting on other teams**

- Database: the search functions merged in
  [database#262](https://github.com/saayam-for-all/database/pull/262) still use
  the old names, so they need the current ones before they can run on the live
  database, as well as the design's scopes.

### Navbar search: the endpoint, roles from the login, help categories and crisis words · [#273](https://github.com/saayam-for-all/ai/issues/273)

**Added**

- **A `navbar_search` route** (`navbar_search_handler`) runs the Saayam Search
  Design in order: clean the text, the role from the login, crisis words, IDs,
  help categories, the three searches in parallel, ranking (#338's
  `rank_results`) and the fallback flag. `mode=suggest` returns 3 results per
  type while typing; `mode=results`, the default, returns 20 on Enter.
- **The role comes from the login's Cognito groups**, the ones the dashboards
  use, read from the ID token the web app already sends in the Authorization
  header. `services/cognito_token.py` checks the token's signature with the
  user pool's public keys, its issuer, app client and expiry, so nothing a
  caller writes into the request, `requestContext` included, can claim a
  role. The highest group wins; no group means Beneficiary. No token, or one
  that fails the check, gets 401. The caller's email finds their own records
  only once Cognito has verified it.
- **Every row is checked against what the role's dashboards show**, whatever
  the database returns, and only that role's fields are returned:
  - Beneficiaries: their own requests in full and others' open requests as a
    summary (subject, category, location, status). No people or organizations.
  - Volunteers: the same, plus the requests they manage in full; other
    volunteers by name only, never contact details; organizations.
  - Stewards: every request, volunteers and organizations. Admins and Super
    Admins: everything.
  - Resolved and cancelled requests show only to the people on them and to
    Stewards and above. Deleted requests never show. Descriptions are never
    returned.
- **`services/search_categories.py`**: help categories from the text with no
  AI, using `config/category_synonyms/`. It compares word stems, drops
  stopwords, applies the curated spelling fixes, and guesses a typo fix only
  when the text as typed names no category, so "medicne" finds Medicine but
  "ac not cooling" stays with HVAC instead of turning into cooking.
- **`config/crisis_words.json` and `services/crisis_words.py`**: crisis phrases
  in all 12 languages, in four kinds (self harm, danger, medical, disaster). A
  match sets `crisis.show_emergency_contacts`, so the web app puts the
  Emergency Contacts card on top, and the search still runs. The phrases need
  an expert's and native speakers' review before launch; the file records that
  as pending.
- **`services/search_store.py`**: the database reads. It calls the Database
  team's `search_requests`, `search_users` and `search_organizations` with the
  caller's access level, on a read-only session with a 1 second statement
  timeout. When the database can't be reached it stops trying for 30 seconds,
  and the search answers without those results.
- **`services/search_text.py`**: text folding shared by both, so accents,
  letter variants (Hindi nukta, Arabic and Urdu letter forms) and punctuation
  don't matter.
- The search text is never stored or logged.

**Changed**

- **Ranking (#338) splits words the way the help-category step does**, with
  `services/search_text.py`. "fontaneria" now matches "Fontanería" and "dont"
  matches "Don't" as an exact phrase, Arabic and Urdu letter forms match, a
  Hindi word with vowel signs stays one word, so "पानी" (water) no longer
  counts as a word match for "पैसे" (money), and Chinese, which has no spaces,
  is matched by its two-character pieces.

**Waiting on other teams**

- DevSecOps: a route for `navbar_search` with PROXY integration, so the
  Authorization header reaches the function, and two settings on the
  function, `SAAYAM_COGNITO_USER_POOL_ID` and `SAAYAM_COGNITO_CLIENT_IDS`.
  Until they are set the search answers 503.
- Database: below access level 4 the three functions return only the caller's
  own rows, so until they follow the design's scopes, Beneficiaries, Volunteers
  and Stewards find only their own requests, and no people or organizations.
- Data: the archive lookup. Product: whether the AI fallback ships in 1.0;
  until then the response only flags `fallback.needed`.

A tester can observe:

- `pytest tests/test_navbar_search.py tests/test_cognito_token.py
  tests/test_search_categories.py tests/test_crisis_words.py
  tests/test_search_store.py tests/test_search_text.py` passes;
- all 267 of the eval set's scored queries land on an expected help category;
- all 27 crisis queries in the eval set show the card, and none of the others
  do;
- "fontaneria urgente" ranks "Fontanería urgente en casa" as an exact phrase
  (90 points);
- the smoke test calls `navbar_search` without a login and gets 401, and a
  forged `requestContext` naming Super Admin gets 401 too.

### Navbar search ranking and the reason on each result · [#273](https://github.com/saayam-for-all/ai/issues/273)

**Added**

- **`services/search_ranking.py`**, step 7 of the Saayam Search Design.
  `rank_results` takes what `fetch_all` returned and scores each result with
  the design's fixed points table: exact phrase in the subject or name 90,
  every word 80, starts with the text 70, some of the words 60, close spelling
  50, found only through its help category 40; help requests add +20, +10 or +5
  for the same, a sibling or the parent help category of the top match, and +10
  when open and updated in the last 7 days.
- Results within a section are ordered by points, then the latest update, then
  the ID, so the same text and role always give the same order. Organizations
  are listed contributors first, then collaborators, then everyone else, once
  the database returns those flags. Sections come best match first, and
  `best_points` is returned for the "under 50" fallback rule.
- Every result carries `reasons`, codes with their values (such as
  `same_category` with its category ID) so the web app can show them in each
  language, and `reason_text`, the same reasons in English, such as "some of
  your words in the subject, same help category: Donate Clothes, updated 2 days
  ago".
- `search_requests` returns only `submission_date`, so that stands in for the
  latest update until a last-updated column is added; `last_updated_date` is
  used as soon as a row has it.
- No database and no network: everything arrives as arguments, and `now` can be
  passed in.

A tester can observe:

- `pytest tests/test_search_ranking.py` passes, including the design's worked
  example: for "donat winter cloths", "Giving away winter jackets" scores 90
  and comes before "Winter clothes for two kids" at 70;
- the same rows in any input order come back in the same order.

### Put fixed prompt text first so Groq can cache it — [#277](https://github.com/saayam-for-all/ai/issues/277)

Groq caches the matching start of a prompt on `gpt-oss-20b` and `gpt-oss-120b`,
in 512-token blocks, and cached tokens don't count toward the rate limit. That
only helps when the fixed text comes first and the user's text comes last.

**Changed**

- **More Organizations** no longer puts `{location}` in the system message,
  and the Subject, Description and Location lines moved from the top of the
  user message to the end. About 1,100 tokens of fixed text now come first.
  The wording is unchanged. In a live check with 5 different requests, 2 got
  1,024 cached tokens each, which the old order could not get.
- **Predict Category is unchanged.** Its fixed text was already past 512 tokens
  before the description, so a reorder got no more cache hits (1 in 8 calls
  against 2 in 8 with the current order) and would only risk accuracy.

**Added**

- **Cached tokens in `TOKEN_USAGE` logs.** `token_usage.extract_cached_tokens()`
  reads them from both `ChatGroq` and the raw Groq client. Every log line has
  `total_cached_tokens` (0 when nothing was cached). `cached_tokens` and
  `total_cached_tokens` are added to `body.token_usage` only on a cache hit,
  so a response without one looks exactly as before.

A tester can observe:

- More Organizations requests show `total_cached_tokens` of 1024 on some
  `TOKEN_USAGE` lines, even when the subject and location differ. Hits depend
  on which Groq server takes the request, so not every call gets one
- Predict Category prompts read exactly as before this change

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

### Navbar search eval set · [#273](https://github.com/saayam-for-all/ai/issues/273)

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

### Elderly check matches whole words — [#321](https://github.com/saayam-for-all/ai/issues/321)

**Fixed**

- **`is_elderly_context()` no longer matches parts of words.** Triggers and
  cues now match whole words, with an optional plural "s", so "managing",
  "packaging", "seniority", "apparent", "badly", "moment" and "spill" no
  longer send a request to Elderly Community Assistance. "parents" and
  "seniors" still match. Added "transportation" and "falling" to the cues, since
  "transport" and "fall" no longer cover them. "transporting" and
  "transported" no longer match through "transport". Added "eldercare" to the
  strong triggers so it still matches now that "elder" no longer covers it.
  *Observable difference:* those requests get top-level suggestions again. A
  family word plus a cue ("my mom ... clinic") still goes to category 6; that
  is a follow-up on #321.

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

**Changed**

- The second read of the US sources is recorded: @Atharva2223 opened both sources independently on 2026-12-16 and all five entries match. The US table no longer shows any reader as pending.
- The 988 source now points to `https://www.samhsa.gov/mental-health/988`, where SAMHSA moved the page. No number changed.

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
