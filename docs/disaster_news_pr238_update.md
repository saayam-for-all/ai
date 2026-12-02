## What I completed

I expanded Part 4 news-snippet processing for #191 from the initial earthquake implementation to earthquake, flood and wildfire reports, and connected it to Sundar’s merged Part 5 verification.

I merged the latest `feature/issue-191-disaster-detection` branch normally and resolved the conflicts while preserving the existing coordinate checks, Kevin’s feed adapters and caching, Sundar’s cross-check, and my earlier Part 4 work. I reused the existing USGS and GDACS adapters rather than adding another set of API clients.

## How the flow works now

I extract the disaster type, place, occurrence time or time range, magnitude where applicable, and supported severity information. I reuse the maps.co geocoder and require a unique location result before matching official records.

- For earthquakes, I check magnitude, epicentral distance and occurrence time. A precise timestamp uses the existing 15-minute tolerance; a date range requires the official origin inside that range.
- For floods and wildfires, I check the published GDACS polygon and activity interval. I do not apply earthquake magnitude thresholds to them. Explicit reported severity must agree with the official record.
- I confirm a report only when exactly one active authoritative record matches. Missing details, ambiguous locations, expired or conflicting records, and zero or multiple matches remain unresolved with `disaster_detected: null` and `confidence: "unverified"`.

I updated news processing to consume the current `FeedAnswer` interface and preserve the actual feed retrieval timestamps, including cached answers.

## Relative dates and Gemini integration

I added support for explicit calendar dates and phrases including yesterday, today, earlier today, this morning, last night and two days ago. Relative dates require an independently trusted `reference_at` timestamp and an explicit IANA timezone. I retain uncertain occurrence times as ranges, test DST boundaries, and keep publication time separate. Publication time alone never fills in a missing occurrence time.

After an authoritative match, I pass the result to Sundar’s Gemini-first cross-check, with Groq as fallback. The model receives the resolved time range and reported details. Agreement preserves the feed’s confidence; disagreement lowers it one step; uncertainty or model unavailability leaves the authoritative finding intact. Unresolved reports do not trigger model calls.

I also reused the request-deadline API from #296 without merging the #256 polygon branch. The handler shares the remaining budget across geocoding, lazy SSM loading, feeds and Part 5. Required provider failures stay retryable 502 errors, and late I/O results cannot populate the feed or credential caches. Coordinate requests still use the existing three-feed path and do not call a model.

## Testing I completed

I used mocked providers and the existing recorded USGS/GDACS fixtures. I added end-to-end tests through the actual unified `lambda_handler` for all three disaster types, model agreement/disagreement/uncertainty, Gemini-to-Groq fallback, model outages, no-match/no-model behavior, invalid input, deadline exhaustion and coordinate queries.

| Check | Result |
|---|---:|
| Focused disaster suite | **873 passed** |
| Full suite on Python 3.11 | **1,297 passed** |
| Full suite on the existing Python 3.14 environment | **1,297 passed** |
| Application coverage | **95.13%; 90% gate passed** |
| Scoped Part 4 Flake8 | **Clean** |

I also ran the repository-wide checks. Flake8 reports the same **253 inherited findings** as the shared target branch, with no new findings. The standard Bandit command passes; the additional recursive scan finds four existing medium findings in unchanged emergency/database files, and none in the disaster changes. I did not change unrelated code to hide those findings.

## Documentation and examples

I updated the request/response documentation, matching rules, reference-time policy, configuration prerequisites and limitations. I added a reproducible workflow replay containing clearly labelled synthetic official records and model replies.

- [Part 4 implementation guide](https://github.com/saayam-for-all/ai/blob/kartik/issue-191-news-snippet/docs/disaster_news_part4.md)
- [Completion report and exact validation commands](https://github.com/saayam-for-all/ai/blob/kartik/issue-191-news-snippet/docs/disaster_news_part4_completion.md)
- [Mock request/response examples](https://github.com/saayam-for-all/ai/blob/kartik/issue-191-news-snippet/docs/examples/disaster_news_workflow.json)

The examples can be reproduced with `python -m tools.replay_disaster_news`.

## Remaining limits

The parser supports a bounded English grammar, rather than arbitrary articles. GDACS coverage is limited to its qualifying records and latest published areas. Relative dates need trusted reference/timezone metadata, and model confidence is not a calibrated probability.

I have not performed live-provider or deployment verification. Live use still needs the documented SSM keys, IAM/KMS access, timezone data, Lambda-compatible dependencies, timeouts and routing. I am keeping this PR as a draft for review; this work does not implement notification delivery or close the full parent issue.

Refs #191. Integration references: #218, #221, #233, #254 and the deadline API from #296; #256 polygon changes are not included.
