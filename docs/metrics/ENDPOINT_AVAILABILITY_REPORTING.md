# Issue #260 — Reproducible per-endpoint availability reporting (review proposal)

**Scope:** Task C (weekly endpoint availability). Does not reimplement Niyathi's
Task A alarm proposals, change any Lambda, deploy CloudWatch alarms, or claim
live measurements. Intended as a small, reviewable code contribution.

Issue: https://github.com/saayam-for-all/ai/issues/260

## What the tool does

`scripts/endpoint_availability.py` accepts **sanitized, normalized** API request
observations as JSON Lines and emits a Markdown weekly availability report for
all five named AI services. The parser fails closed on ambiguous status
classification, unexpected fields, timestamp errors, mixed stages, and
conflicting duplicate request IDs. It treats an empty-traffic endpoint as N/A
rather than perfect availability. All calculations run offline with standard
Python and can be unit-tested without AWS access.

This is **not a production report** until DevSecOps provides a demonstrably
complete export, confirms deployed route mappings and status propagation, and
approves the counting policy. The example is wholly synthetic.

## Local usage

From the repository root:

```sh
python scripts/endpoint_availability.py \
  --input examples/synthetic_api_access_log.jsonl \
  --stage test \
  --week-start 2026-11-23

python -m pytest tests/test_endpoint_availability.py -q
```

`--week-start` must be a Monday (UTC). Window is `[Monday 00:00 UTC, next
Monday 00:00 UTC)`. `--output path.md` writes the result to a file.
Output must not be the input file or a symlink/hard-link alias of it. The
normalizer also protects its route-map file. These are local preflight checks,
not protection against another process replacing paths concurrently.

## Input data contract

One object per **unique API request**; not one object per Lambda invocation or
model retry:

```json
{
  "api_id": "example-api-id",
  "request_id": "example-request-id",
  "stage": "test",
  "endpoint": "generate_answer",
  "timestamp": "2026-11-24T12:00:00Z",
  "status": 502
}
```

Fields:

- `api_id`: required, nonblank identifier from the verified route mapping.
- `request_id`: required, nonblank request identifier. Deduplication uses
  `(api_id, stage, request_id)`, not the logical endpoint alone. A conflicting
  endpoint or outcome for the same identity rejects the report. Placeholder
  `"-"` values are rejected for API ID, stage, and request ID.
- `stage`: API stage/environment. Mixing environments is rejected.
- `endpoint`: canonical name; one of `predict_category`, `generate_subject`,
  `generate_answer`, `search_orgs`, `emergency_contacts`. Map from actual API
  routes **only after** confirming deployed API Gateway/Lambda configuration.
- `timestamp`: ISO 8601 with timezone; normalized to UTC.
- `status`: actual **client-visible HTTP** status, not a Lambda response body.
- `origin_429`: required only for 429, either `caller` or `server`, based on
  agreed evidence/ownership. Unknown is rejected, not guessed.
- `degraded`: optional boolean, default `false`. Set `true` only for a known
  degraded server-side **2xx** response using an approved service-specific
  rule. Otherwise a 200 is treated as success; this is an explicit gap.

Restrict each run to one approved AWS account and region. This schema does not
carry account/region identifiers, so it cannot detect mixed source contexts.
Files without `api_id` must be regenerated from the raw export and verified map;
do not invent a common API ID to make validation pass. Normalized files and
identifiers remain local operational data, not public anonymized fixtures.

Do not export request descriptions, payloads, email, phone numbers, IP addresses,
authorization headers, user identity, or other sensitive content. The parser
rejects unexpected keys to discourage accidental sharing.

## Counting policy (requires approval)

| Event | Handling |
| --- | --- |
| Valid 2xx without confirmed degradation | `successes += 1` |
| Client-visible 5xx | `server_failures += 1` |
| Caller-origin 4xx except 429 | excluded from eligible denominator |
| 429 with `origin_429=server` | server failure |
| 429 with `origin_429=caller` | excluded |
| 429 with unknown origin | **reject input** |
| Known degraded 2xx with `degraded=true` | server failure |
| 1xx or 3xx | **reject input** pending policy decision |
| Zero eligible traffic | **N/A** |

`availability = 100 * successes / (successes + server_failures)`.

Strictly speaking, 401/403/404/other 4xx are excluded on a *provisional*
assumption that they represent caller errors. DevSecOps/webapp owners must
validate this; a server-caused 4xx must not silently disappear. Application
failures returned as `200` require separate service-level detection. This
script does not claim the accepted policy has been approved.

**Avoid double counting:** a Lambda error that leads to an API 5xx counts as
one failed API request, not two. Grouping by `(api_id, stage, request_id)`
suppresses identical duplicate export rows without merging requests from
different APIs. Conflicting duplicates reject the report. Upstream retries inside
one API request are not additional user requests.

## Required AWS handoff to make it production-usable

1. **Deployment inventory:** AWS account/region, API type (REST or HTTP),
   stage, API/route/method -> one of five logical services, exact Lambda names
   and any aliases, Lambda integration type, actual timeouts.
2. **Export source:** Is API Gateway **access logging** enabled for every
   relevant API/stage/route? Does it include request ID, route, timestamp,
   **actual response status**, and relevant application-failure indicators?
   If not, agree on a source that can provide complete, per-request outcomes.
   Establish retention, request-count reconciliation, and a controlled export
   with only the whitelisted schema above.
3. **HTTP response semantics:** Check that a Lambda-returned `statusCode` is
   surfaced as the real client HTTP status. Non-proxy integration may need
   response mapping. Verify that 429s and degraded 2xx can be classified.
4. **Comprehensive coverage:** Confirm whether the five services are exposed
   through separate routes, a unified router, or both. A stage-wide aggregate
   cannot be reported as per-endpoint availability without a valid split.
5. **Data evidence:** Export the 30-day sample required by #260, record its
   exact time window, source and query, stage, completeness check, and log
   processing gaps. Never relabel the synthetic example as production data.
6. **Reporting owner:** Approve endpoint SLI policy, weekly UTC boundary (or
   change it deliberately), report delivery channel, human reviewer, and
   archival policy. A weekly report generated from partial logs is not valid.
7. **Monitoring:** Combine the approved Task A alarms (Niyathi's work), Task B
   recipients, and the final Task C report into Task D's DevSecOps checklist.
   This script creates **no** alarms and requires **no** AWS permissions.

**Important CloudWatch limitation:** Standard API Gateway metrics are often
aggregated at API/stage scope. AWS documents that per-route/per-method detailed
metrics require enabling detailed metrics, which incur cost. REST metrics use
`Count`, `4XXError`, `5XXError`; HTTP APIs use `Count`, `4xx`, `5xx`.
These aggregate metrics cannot by themselves distinguish all caller-origin
4xx or detect every application failure returned with HTTP 200. Avoid treating
`Count - 4xx - 5xx` as proven 2xx success without status-policy review.

AWS references:
- REST metrics: https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-metrics-and-dimensions.html
- HTTP metrics: https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-metrics.html

## Review/acceptance checklist

- [ ] Confirm this is approved Task C scope and not overlapping Gouri's work.
- [ ] Confirm deployed route-to-endpoint mapping and API integration type.
- [ ] Approve SLI interpretation for 4xx, 429, 3xx, degraded 200, retries, and no traffic.
- [ ] Prove log export completeness and reconciliation on the deployed stage.
- [ ] Run with real sanitized data; attach **measured** report and source window.
- [ ] Have DevSecOps sign off before using numbers externally.

## Testing evidence

Run `python -m pytest tests/test_endpoint_availability.py -q` locally. It
covers success and errors, 429 classification, known degraded 2xx, no traffic,
duplicate suppression/conflict handling, UTC window boundaries, stage separation,
input validation, and CLI operation.

Do not claim tests have passed in a PR until they have been executed in the
actual checkout/CI environment.

## Optional raw API Gateway access-log normalization

A second utility, `scripts/normalize_apigateway_access_logs.py`, accepts
**local JSONL access logs** with AWS `$context` variables, converts them to the
minimal input schema above, and drops other raw fields such as IP addresses.
It is tested against synthetic REST and HTTP API-style records, but **not yet
against Saayam's deployed log format**. Do not submit raw access logs, request
identifiers, PII, or AWS account details to a public repository.

Example (the API IDs, routes, and records are all invented):

```sh
python -m scripts.normalize_apigateway_access_logs \
  --input examples/synthetic_apigateway_raw.jsonl \
  --routes examples/synthetic_route_map.json \
  --output /tmp/saayam_sanitized_requests.jsonl

python scripts/endpoint_availability.py \
  --input /tmp/saayam_sanitized_requests.jsonl \
  --stage test --week-start 2026-11-23
```

Route-map format: `{ "apiId|POST /route": "logical_endpoint" }`.
The adapter accepts HTTP API `routeKey` or REST `httpMethod` + `resourcePath`.
An unknown route fails instead of being excluded from the denominator, and a
`$default` route fails because it cannot distinguish services. Verify the
actual API identifiers and route configuration before substituting a live map.

The raw log JSON must include `apiId`, `stage`, `requestId` (ideally
`extendedRequestId` for REST), `requestTimeEpoch` in milliseconds, `status`,
plus either `routeKey` or `httpMethod` + `resourcePath`. DevSecOps may need to
configure this minimal format if access logging is absent. No credentials or
live service requests are needed for local testing.

The adapter preserves `apiId` as `api_id`. It prefers a usable
`extendedRequestId`, falling back to `requestId` when the extended ID is absent,
null, blank, or `"-"`. It rejects malformed ID types and records with no usable
ID. The export owner must confirm that the chosen IDs reliably identify requests;
falling back does not independently establish that guarantee.

AWS log-format documentation:
- REST: https://docs.aws.amazon.com/apigateway/latest/developerguide/set-up-access-logging.html
- HTTP: https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging.html

The adapter is intentionally offline. AWS access, authorization, automated
exports and scheduled execution are deployment follow-ups, not claims.
