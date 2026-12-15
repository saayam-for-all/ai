# GenAI Cost Model

**Rates Verified On:** 14 December 2026  
**Last Reviewed:** 14 December 2026  
**Model Currency Check:** 14 December 2026  
**Status:** Active  

---

## What Changed Since the October Measurement

The token counts here were measured on commit `271a402` in October 2026, at 4,850 tokens per help request on Groq alone. They still hold: a burst test on 23 November measured about 4,600, and the live logs for 1 to 14 December average 4,834. The prices, the free plan and the fallback have changed:

| | October 2026 | 14 December 2026 |
| :--- | :--- | :--- |
| Groq `gpt-oss-20b`, per 1M tokens | $0.075 in, $0.30 out | **$0.17 in, $0.36 out** |
| Groq free plan, per model | 30 requests a minute, 1,000 a day | **10 requests a minute, 100 a day** |
| Shared model chain | 20B, 120B, Safeguard 20B, then Gemini | **20B, then 120B** ([#328](https://github.com/saayam-for-all/ai/pull/328)) |
| When Groq's limit is reached | The request moved to Gemini | **The API answers `503 AI_BUSY` with a retry time** ([#318](https://github.com/saayam-for-all/ai/pull/318)) |
| `gemini-2.5-flash` | Answered 2 of 8 organization searches | **Retired by Google on 1 December.** `search_orgs` still tries it second, and the call fails |

---

## 1. Executive Summary

This document sets out what the Saayam Generative AI microservices cost, how much traffic they can take, and how we keep their models current, in response to leadership direction:
> *"We should be using the latest and the greatest LLM model services at the cheapest price. Please keep this as our goal... Please come up with our cost model - how much we are spending now, how much we may have to pay based on some approximate number of end users. We need to monitor this expense regularly."*

* **Today's model bill is $0**, because we are on Groq's free plan.
* **At Groq's paid prices, a full help request costs about $0.0011.** That is $1.09 for 1,000 requests and about $109 for 100,000.
* **The free plan covers about 19 full help requests a day** from 14 December 2026. After that the API asks people to try again later.

### Key Figures at a Glance

| Metric | Today (14 December) | October, Groq Only | October, with Gemini Fallback | What It Means |
| :--- | :---: | :---: | :---: | :--- |
| **Tokens per Help Request** | **4,850** | 4,850 | 6,313 | Down from 8,116 before the reasoning-effort fix (PR #212). |
| **Cost per Help Request** | **$0.0011** | $0.00068 | about $0.004 | Up 61% since October, because Groq raised its prices. |
| **Cost per 1,000 Help Requests** | **$1.09** | $0.68 | about $4 | $1.49 if `gpt-oss-120b` answers everything it can. |
| **Help Requests a Day on the Free Plan** | **19** | 41 | 41 | The limit on requests is now reached before the limit on tokens. |
| **Self-Hosting Breakeven** | **~347,000 / mo** | ~558,000 / mo | ~90,000 to ~102,000 / mo | See section 6. |

*Token counts come from 8 benchmark requests in `docs/metrics/token_baseline.json`, so treat small differences as noise. Earlier figures, for the record: 3,434 tokens and $0.00043 (first estimate, 16 September), then 8,116 tokens and about $0.0016 (September run, before PR #212).*

---

## 2. Token Baseline per Help Request

Tokens are measured against live model calls in `docs/metrics/token_baseline.json` across 8 benchmark scenarios. A standard help request uses four model-backed services.

### Measured Service Breakdown (Commit `271a402`)

| Service | Calls / Req | Prompt Tokens | Completion Tokens | Total Tokens | Live Average, 1 to 14 Dec | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `predict_category` | 2.25 *(1 to 3)* | 1,172 | 253 | 1,426 | 1,431 | Walks the category tree, one call per level. |
| `search_orgs` *(Groq only)* | 1.00 | 1,227 | 936 | 2,163 | 2,168 | 6 organizations × 13 fields. Half the cost of a help request. |
| `generate_subject` | 1.00 | 523 | 110 | 634 | 576 | Shortens the description to a title of up to 70 characters. |
| `generate_answer` | 1.00 | 528 | 101 | 628 | 659 | One answer, or one follow-up turn. |
| `emergency_contacts`| 0.00 | 0 | 0 | 0 | 0 | Looks up a country directory (zero LLM calls). |
| **Total, Groq Only** | **5.25** | **3,450** | **1,400** | **4,850** | **4,834** | A normal request today. |
| *October mean, with 2 Gemini fallbacks* | *5.50* | *3,732* | *2,582* | *6,313* | | `search_orgs` averaged 3,626 tokens, because 2 of its 8 runs went on to Gemini. |

### Accuracy & Measurement Notes

1. **Classification Descent Depth:** The taxonomy has 80 help categories, 70 of them leaves. The walk stops at a leaf (e.g., `1 -> 1.1` takes 2 calls; `3 -> 3.3 -> 3.3.1` takes 3). Deterministic pre-routing cuts unambiguous domains (e.g. elderly assistance) to a single call.
2. **LangChain Reasoning Token Accounting (PR #212):** In standard LangChain (`langchain-groq`, `langchain-google-genai`), `output_tokens` already includes reasoning/thought tokens; `output_token_details.reasoning` is an itemized breakdown. Prior to PR #212, `utils/token_usage.py` added reasoning a second time. The counting logic now correctly handles itemized breakdowns without double-counting.
3. **Reasoning Effort Control:** Groq's `openai/gpt-oss-20b` defaults to `medium` reasoning effort in provider API specifications. Explicitly pinning `reasoning_effort="low"` across `ModelTarget` and `config/model_routing.json` prevents runaway completion tokens while maintaining high summary quality.
4. **Observed Reduction Consistency:** The whole-request mean fell 22% between the September and October runs (8,116 to 6,313 tokens), in line with the ~23% saving estimated from the reasoning effort pin alone.
5. **The `search_orgs` Fallback Finding:** In the benchmark suite, `housing-short` (8,492 tokens) and `food-short` (7,537 tokens) got an empty list from Groq and went on to Gemini. The other 6 runs (including `clothing-short`) completed on Groq at 2,062 to 2,231 tokens. In October that made empty results, rather than token count drift, the primary cost driver. Gemini no longer answers, so these searches now end as an error (section 5.3).
6. **Live Check:** The live averages come from the `TOKEN_USAGE` log lines of 243 requests, 31 to 110 per service. Means are rounded, so totals can differ by 1.

---

## 3. Provider Rates & Fallback Architecture

*Rates checked on 14 December 2026 on Groq's own model pages: [gpt-oss-20b](https://console.groq.com/docs/model/openai/gpt-oss-20b) lists $0.17 input, $0.09 cached input and $0.36 output, and [gpt-oss-120b](https://console.groq.com/docs/model/openai/gpt-oss-120b) lists $0.33, $0.17 and $0.71, all per 1M tokens. [OpenRouter](https://openrouter.ai/openai/gpt-oss-20b) and [LiteLLM](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json) list the same Groq prices.*

### Rate Table

| Provider | Model | Role Today | Input / 1M Tokens | Output / 1M Tokens | October Price (In / Out) |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Groq** | `openai/gpt-oss-20b` | First choice for every service | **$0.17** | **$0.36** | $0.075 / $0.30 |
| **Groq** | `openai/gpt-oss-120b` | Second choice in the shared chain | **$0.33** | **$0.71** | $0.15 / $0.60 |
| **Groq** | `openai/gpt-oss-safeguard-20b`| Not used since PR #328 (Preview model) | $0.17 | $0.36 | $0.075 / $0.30 |
| **Google Gemini** | `gemini-2.5-flash` | Retired on 1 December 2026 | $0.30 | $2.50 | $0.30 / $2.50 |

**Groq's free plan**, per model and per organization, as shown on the Free Plan Limits tab of Groq's [rate limits page](https://console.groq.com/docs/rate-limits) on 14 December 2026:

| Limit | Until 13 December 2026 | From 14 December 2026 |
| :--- | :---: | :---: |
| Requests a minute | 30 | **10** |
| Requests a day | 1,000 | **100** |
| Tokens a minute | 8,000 | 8,000 |
| Tokens a day | 200,000 | 200,000 |

*Note on Groq Prompt Caching:* Groq reuses the matching start of a prompt automatically, in blocks of 512 tokens, at about half the input price ($0.09/M on GPT-OSS 20B). Cached tokens do not count against rate limits.

### Service Fallback Path Matrix

On `dev` since PR [#328](https://github.com/saayam-for-all/ai/pull/328) (9 December 2026):

| Service | Models Tried, in Order | In October | Implementation Module |
| :--- | :--- | :--- | :--- |
| `predict_category` | 20B → 120B | 20B → 120B → Safeguard 20B → Gemini | `services/classification_service.py` via `run_model_chain` |
| `generate_answer` | 20B → 120B | 20B → 120B → Safeguard 20B → Gemini | `utils/__init__.py` via `run_model_chain` (#213) |
| `generate_subject` | 20B only | 20B → Gemini | `utils/subject_generator.py` |
| `search_orgs` | 20B → Gemini, which no longer answers | 20B → Gemini | `utils/search_orgs.py` (its own loop) |

The `volunteer_skills` mode of Predict Category uses the same chain. When every model is rate limited or times out, the API answers `503 AI_BUSY` with `retry_after_seconds`. A model that has just answered `429`, or has too few tokens left for the request, is skipped ([#333](https://github.com/saayam-for-all/ai/pull/333), [#347](https://github.com/saayam-for-all/ai/pull/347)). The last two services join the shared chain next: `generate_subject` through [#330](https://github.com/saayam-for-all/ai/pull/330), which is on `test`, and `search_orgs` through [#193](https://github.com/saayam-for-all/ai/issues/193).

### Cost Calculation per Help Request (Reproducible Arithmetic)

```text
1. A help request today (gpt-oss-20b, 14 December prices):
   Prompt Cost:     3,450 tokens × ($0.170 / 1,000,000) = $0.000587
   Completion Cost: 1,400 tokens × ($0.360 / 1,000,000) = $0.000504
   ------------------------------------------------------------------
   Total:                                               = $0.001091 ≈ $0.0011 / request ($1.09 / 1k reqs)

2. The same request when gpt-oss-120b answers Predict Category and Generate Answer:
   On 120B: 1,700 prompt × ($0.330 / 1M) +   354 completion × ($0.710 / 1M) = $0.000812
   On 20B:  1,750 prompt × ($0.170 / 1M) + 1,046 completion × ($0.360 / 1M) = $0.000674
   ------------------------------------------------------------------
   Total:                                               = $0.001486 ≈ $0.0015 / request ($1.49 / 1k reqs)

3. October, for comparison (gpt-oss-20b at $0.075 / $0.300):
   Prompt Cost:     3,450 tokens × ($0.075 / 1,000,000) = $0.000259
   Completion Cost: 1,400 tokens × ($0.300 / 1,000,000) = $0.000420
   ------------------------------------------------------------------
   Total:                                               = $0.000679 ≈ $0.00068 / request

4. October's mean, with 2 of 8 organization searches answered by Gemini ($0.300 / $2.500):
   Between $0.0037 and $0.0042 / request. The data file keeps each run's total, not how it splits
   between the two providers. The low end assumes Groq used its usual 936 completion tokens before
   returning an empty list, and the high end assumes it used none.
```

> [!WARNING]
> **Before adding a fallback from another provider, check two things.** It needs a paid key: help requests can contain personal details, and on the free quota of our Gemini key Google may use what we send ([#277](https://github.com/saayam-for-all/ai/issues/277)). And its output tokens need watching: Gemini 2.5 Flash billed thinking tokens as output at $2.50/M. In the September runs, one unconstrained Gemini call for `search_orgs` produced over 12,000 completion tokens (~$0.030 on its own). In October, a help request served entirely by Gemini would have cost about 6.7× the Groq price.

---

## 4. Volume Projections

Monthly model expenditure at Groq's paid prices, projected across representative volumes:

| Monthly Help Requests | All on `gpt-oss-20b` ($0.00109) | With `gpt-oss-120b` Fallback ($0.00149) | Implied Active Users (at 1 req/user/mo)* |
| ---: | ---: | ---: | ---: |
| **1,000** | $1.09 | $1.49 | 1,000 |
| **10,000** | $10.91 | $14.86 | 10,000 |
| **50,000** | $54.53 | $74.32 | 50,000 |
| **100,000** | $109.06 | $148.65 | 100,000 |
| **500,000** | $545.28 | $743.23 | 500,000 |
| **1,000,000** | $1,090.56 | $1,486.47 | 1,000,000 |

The fallback column is the upper end: `gpt-oss-120b` answers every Predict Category and Generate Answer call.

*\*Note: 1.0 request per active user per month is a documented placeholder pending empirical user analytics from the Product and Request teams.*

---

## 5. Capacity Constraints & Operational Risks

### 5.1 The Free-Tier Limit
* **Daily Request Limit:** From 14 December 2026, Groq's free plan allows 100 requests a day per model. `generate_subject` and `search_orgs` can only use `gpt-oss-20b`, and every service tries it first.
* **Effective Platform Capacity:**
  ```text
  Per day:     100 requests ÷ 5.25 model calls per help request ≈ 19 help requests
  Per minute:   10 requests ÷ 5.25 model calls per help request ≈ 1.9 help requests
  ```
  Past that point, Predict Category and Generate Answer can still use the 100 requests of `gpt-oss-120b`. Limits are per organization, so testing uses up the same allowance.
* **What Happens at the Limit:** The API answers `503 AI_BUSY` with a retry time, and the page can ask the person to try again. Requests no longer move to Gemini, so reaching the limit now costs availability rather than money.
* **Mitigation:** Upgrade to Groq's paid plan prior to public launch. At 5,000 to 10,000 requests/month that is about **$5 to $15/month**.

### 5.2 Caller-Controlled Follow-up Transcripts
* `generate_answer` supports multi-turn follow-ups bounded by `MAX_HISTORY_MESSAGES = 20` and `MAX_MESSAGE_CHARS = 4000` (`utils/__init__.py`).
* **Typical turn:** 5 short messages ≈ 666 prompt tokens (about $0.0001).
* **Worst-case turn:** 20 × 4,000 characters ≈ **16,781 prompt tokens** (about $0.0029).
* **Operational Consequence:** A single worst-case turn is larger than the 8,000 tokens a minute that Groq's free plan allows per model, so neither Groq model can take it. There is no Gemini step to catch it any more, so the turn fails instead. Tighter bounds are in review in [#352](https://github.com/saayam-for-all/ai/pull/352).

### 5.3 Empty Results in `search_orgs`
* `utils/search_orgs.py` moves to its second provider not only on an outage, but whenever Groq returns zero organizations. In the October run, 2 of 8 cases did, and Gemini answered them.
* Gemini no longer answers, so an empty list now ends as a `502` and the person sees no organizations. Asking `gpt-oss-120b` second would cost about $0.0011 for each of those searches. This is the top item in section 11, for reliability more than cost.

---

## 6. Self-Hosting Feasibility (Resolution of Issue #23)

Issue #23 proposed self-hosting open models (e.g., on AWS EC2) to eliminate per-token API charges. The economics indicate this is currently unviable:

* **EC2 GPU Instance (`g4dn.xlarge` - 1x NVIDIA T4, 16GB VRAM):** On-demand price is ~$0.526/hour in `us-east-1`, totaling **~$378.72/month** regardless of traffic volume.
* **Breakeven Calculation:**
  ```text
  Today, all on gpt-oss-20b ($0.0010906/req):
    $378.72 / $0.0010906 ≈ 347,000 requests/month (~11,600 requests/day)

  With gpt-oss-120b fallback ($0.0014865/req):
    $378.72 / $0.0014865 ≈ 255,000 requests/month (~8,500 requests/day)

  October's prices, Groq only ($0.0006788/req):
    $378.72 / $0.0006788 ≈ 558,000 requests/month (~18,600 requests/day)
  ```
* **Conclusion:** Self-hosting on dedicated EC2 GPU infrastructure remains more expensive than serverless API calls until platform traffic surpasses **~347,000 requests/month**, or **~255,000** if `gpt-oss-120b` answers everything it can. Self-hosting also introduces cold starts, GPU driver patching, auto-scaling overhead, and high-availability management that is impractical for a non-profit engineering team.

---

## 7. Model Strategy: Tiering vs. Single Frontier Model

Leadership requested: *"We should be using the latest and the greatest LLM model services at the cheapest price."*

Frontier models cost substantially more (10× to 50×) than open-weight lightweight tiers. A single frontier model across all microservices is financially inefficient because each microservice performs a fundamentally distinct task:

| Service | Real Task | Frontier Required? | Recommended Tier |
| :--- | :--- | :---: | :--- |
| `predict_category` | Choose from 7 to 13 options; JSON output | **No** | Small, fast open-weights (`gpt-oss-20b`) or classical ML classifier. |
| `generate_subject` | 1-line summary under 70 chars | **No** | Small, fast open-weights (`gpt-oss-20b`). |
| `emergency_contacts`| Country directory lookup | **No LLM** | Deterministic static dataset (zero hallucination risk). |
| `search_orgs` | Structured organization extraction | **No** | Small open-weights with retrieval grounding. |
| `generate_answer` | Empathetic, nuanced guidance | **Yes (conditional)** | Frontier or mid-tier model with reasoning capabilities. |

*(Note on `generate_answer`: today it runs on `gpt-oss-20b`, then `gpt-oss-120b`. Trying a larger model is a future option, strictly conditional on quality and empathy evaluations against beneficiary golden sets).*

**Standing Policy:**
> Route each microservice to the lowest-cost model that satisfies its deterministic quality bar. Reserve frontier models strictly for services where reasoning and empathy directly touch the beneficiary (`generate_answer`).

---

## 8. Open Access Gaps

Operational inputs requiring cross-team coordination:

| Gap | Responsible Team / Reference | Current Status / Details |
| :--- | :--- | :--- |
| **Requests per User per Month** | Product & Request Teams | Tracked with a placeholder of **1.0 request/user/month** pending user analytics. |
| **AWS Lambda Configurations** | DevOps / AWS Cloud Administrator | Mustakim recorded live AWS Console readings on #153 (9 Sep 2026), updated `Predict Category` in late Sep 2026, and raised `Generate Answer` on 22 Nov 2026. All five were read again on 14 Dec 2026:<br>• `Predict Category`: 512 MB, 10 s *(updated late Sep 2026)*<br>• `Generate Subject`: 128 MB, 30 s *(9 Sep 2026)*<br>• `Generate Answer`: 512 MB, 120 s *(updated 22 Nov 2026)*<br>• `Search Orgs`: 512 MB, 30 s *(9 Sep 2026)*<br>• `Emergency Contacts`: 256 MB, 10 s *(128 MB, 3 s on 9 Sep 2026)*<br>*Status:* Readings documented; formal DevOps re-confirmation pending. |
| **Provider Billing Tiers & Nonprofit Pricing** | DevOps / Account Administrator | Investigated in weekly AI meetings (Nov 2025; Saurabh's LLM comparison sheet with nonprofit pricing). Status: confirming whether educational/nonprofit grant credits are currently applied to Groq and Google accounts. |

---

## 9. Model Currency & Deprecation Audit

Every model named in code must be checked quarterly against provider deprecation logs:
* **Google Gemini API Deprecations:** [https://ai.google.dev/gemini-api/docs/deprecations](https://ai.google.dev/gemini-api/docs/deprecations)
* **Groq Supported Models:** [https://console.groq.com/docs/models](https://console.groq.com/docs/models)
* **Groq Deprecations List:** [https://console.groq.com/docs/deprecations](https://console.groq.com/docs/deprecations)

### Quarterly Currency Audit Log

#### Audit 1: 13 October 2026 (Reported by @shivam131284)

| Model Name | Code Location | Status as of 13 Oct 2026 | Deprecation / Sunset Schedule |
| :--- | :--- | :---: | :--- |
| `openai/gpt-oss-20b` | `config/model_routing.json`, `utils/client.py` | Active / Production | Production model; not on Groq deprecation list. |
| `openai/gpt-oss-120b` | `config/model_routing.json` | Active / Production | Production model; not on Groq deprecation list. |
| `openai/gpt-oss-safeguard-20b`| `config/model_routing.json` | Active / **Preview** | Listed under Preview Models on Groq; subject to sudden withdrawal. |
| `gemini-2.5-flash` | `config/model_routing.json`, `utils/client.py` | Active / GA | GA; no shutdown date announced on Gemini API deprecations page. |

#### Audit 2: 28 October 2026 (Live Provider Re-check)

| Model Name | Code Location (Commit `271a402`) | Status as of 28 Oct 2026 | Deprecation / Sunset Schedule |
| :--- | :--- | :---: | :--- |
| `openai/gpt-oss-20b` | `config/model_routing.json`, `utils/client.py:20` | Active / Production | Production model; verified active. |
| `openai/gpt-oss-120b` | `config/model_routing.json` | Active / Production | Production model; verified active. |
| `openai/gpt-oss-safeguard-20b`| `config/model_routing.json` | Active / **Preview** | Preview status unchanged. **Preview risk heightened:** PR #213 placed this model 3rd in the chain for answer generation as well as classification. |
| `gemini-2.5-flash` | `config/model_routing.json`, `utils/client.py:23` | Active / GA | "No shutdown date announced". |

#### Audit 3: 14 December 2026

| Model Name | Code Location (`dev`) | Status as of 14 Dec 2026 | Deprecation / Sunset Schedule |
| :--- | :--- | :---: | :--- |
| `openai/gpt-oss-20b` | `config/model_routing.json`, `utils/client.py` | Active | Answering live requests. Price raised since October (section 3). |
| `openai/gpt-oss-120b` | `config/model_routing.json` | Active | Answered live requests in December. Price raised since October (section 3). |
| `openai/gpt-oss-safeguard-20b`| None | No longer used | Removed from the chain in PR #328. |
| `gemini-2.5-flash` | `utils/client.py`, called only by `utils/search_orgs.py` | **Retired** | Google lists 1 December 2026 as the shutdown date and `gemini-3.5-flash-lite` as the replacement. Our calls return `404`. |

*Groq's deprecations page was not read for this audit, so check it at the next review.*

*API Platform Clarification:* Saayam calls Google models through the **Gemini API** (`ChatGoogleGenerativeAI` / `genai.Client` with an AI Studio API key stored in AWS SSM), **not** Google Vertex AI / Agent Platform. Retirement schedules specific to Vertex AI do not apply.

---

## 10. Governance & Review Rhythm

1. **Monthly Review Agenda:** A standing agenda item during the final weekly AI meeting of each calendar month:
   * Total token usage by service (extracted from CloudWatch `TOKEN_USAGE` logs).
   * Actual monthly spend versus volume projections.
   * How often `gpt-oss-120b` stepped in or a request ended as `AI_BUSY` (the `MODEL_FAILOVER` log lines).
   * Free-tier / rate-limit headroom.
2. **Quarterly Model Currency Review:** Review all model identifiers against provider deprecation schedules. Any model scheduled for retirement within 60 days must have a replacement PR opened immediately.
3. **Audit Freshness:** This documentation must display a **Last Reviewed** date. If the date is older than 30 days, the monthly review has lapsed.

---

## 11. Cost-Reduction Shortlist

The following optimization candidates are tracked. Reference the companion wiki guide: *[Cut Wasted AI Token Spend](https://github.com/saayam-for-all/ai/wiki/Cut-Wasted-AI-Token-Spend-%E2%80%90-Optimize-AI-spend)*.

| Optimization Candidate | Expected Impact | Status | Notes |
| :--- | :--- | :---: | :--- |
| **Pin `reasoning_effort="low"` on Groq** | Eliminates reasoning token runaway | **Implemented (PR #212)** | Behind most of the 22% drop in tokens per request. |
| **Replace the Gemini Step in `search_orgs`** | An empty Groq list no longer ends as an error | **Top Target (#193)** | 25% of benchmark runs came back empty from Groq. A second try on `gpt-oss-120b` costs about $0.0011. |
| **Trim Organization Description Fields** | Reduces 20 to 40% of `search_orgs` completion tokens | **Unmeasured** | Requires cross-team alignment on the `ORGANIZATION_FIELDS` contract (#170). |
| **Tighten `MAX_MESSAGE_CHARS` / History Limits** | Keeps a single follow-up turn within Groq's per-minute token limit | **In review (#352)** | Enforced today in `_normalize_history()` (`utils/__init__.py`) at 20 messages of 4,000 characters. #352 proposes 12 messages of 2,000, and 6,000 characters in total. |
| **Deterministic Pre-Routing Expansion** | Cuts 2 to 3 model calls down to 1 call | **Unmeasured** | Measured on `elderly-medium` (1 call, 526 tokens). Can expand to other unambiguous domain terms. It also stretches the free plan, which now counts requests. |
| **Groq Prompt Caching** | About half price on cached input, and cached tokens do not count against rate limits | **Implemented on `dev` (#354)** | With the fixed text first, 2 of 5 More Organizations calls reused 1,024 tokens each. Predict Category already does on 2 of 8 calls, so its prompt stays as it is. |

---

## 12. Telemetry Query (CloudWatch Logs Insights)

Token metrics are written to CloudWatch Logs under the `TOKEN_USAGE` prefix by `utils/token_usage.py` (Issue #159). To inspect usage across services in CloudWatch Logs Insights:

```sql
fields @timestamp, @message
| filter @message like /^TOKEN_USAGE /
| parse @message /"service": "(?<service>[^"]+)"/
| parse @message /"total_tokens": (?<total_tokens>\d+)/
| stats 
    count(*) as requests,
    avg(total_tokens) as avg_tokens,
    max(total_tokens) as max_tokens,
    sum(total_tokens) as sum_tokens
  by service
```

The two `parse` patterns were checked against real log lines from all four services on 14 December 2026.

---

## 13. Scope Boundaries & Out of Scope

* **Token Instrumentation (Issue #159):** Instrumentation of services is owned by `utils/token_usage.py`. This document consumes that telemetry.
* **Model Fallback Implementation (Issues #193 and #277):** Fallback chain implementations are owned by PR #199 (`predict_category`) and PR #213 (`generate_answer`). Later changes to the chain are tracked in #277.
* **Implementation of Reduction Shortlist:** Optimizations in §11 are documented candidates for future review; each requires independent measurement and its own PR.
* **Commercial & Account Operations:** Negotiating nonprofit grant pricing with Groq or Google.
* **Non-AI Services:** Applies exclusively to Lambda functions in the `ai` repository.

---

## 14. Recommendations & Future Scope

1. **Busy and Fallback Alerting:** Configure a CloudWatch metric alarm for when **more than 5% of requests** in any 1-hour window end as `AI_BUSY` or log `MODEL_FAILOVER` (detecting a Groq outage or a spent allowance).
2. **Automated CloudWatch Custom Metrics via EMF:** Upgrading `TOKEN_USAGE` log emission to native CloudWatch Custom Metrics using `aws-lambda-powertools` Metrics utility, enabling out-of-the-box alerting without running parse queries.
3. **Dynamic Quality-Gated Model Routing:** Feeding cost and latency telemetry into the tiering policy outlined in §7 using curated golden evaluation sets.
4. **Empirical User Activity Forecasting:** Replacing the 1.0 request/active user/month placeholder with empirical analytics from the Request microservice once available.
