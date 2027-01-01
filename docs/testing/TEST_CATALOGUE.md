# Test catalogue

**Generated from the suite by `tools/gen_test_catalogue.py`. Do not edit by
hand.** A catalogue maintained separately from the tests goes stale, and a
stale catalogue is worse than none, because it is believed.

This is the document to read when deciding whether a behaviour is adequately
covered. Each row names the behaviour a test protects, not merely what it
calls.

## Test kinds

| Kind | Meaning | Trust it for |
| --- | --- | --- |
| **Unit** | One function, collaborators mocked, no I/O. | Internal logic: fallback selection, field normalisation. |
| **Contract** | The shape of what crosses a boundary - the Lambda event in, the JSON envelope out. | Whether the web client will break. **These mirror what the browser actually sees, so trust these most.** |
| **Dataset** | Assertions over shipped data files. | Data quality, independent of code. |
| **Integration** | Several modules together, still hermetic. | Wiring, and blast radius between services. |

No test in the default run touches the network: `tests/conftest.py` fails any
unmarked test that opens a URL. Anything that genuinely needs the network must
be marked `needs_network`, which is excluded from the default run and from CI.

## Files

| File | Kind | Issue | Covers | Tests |
| --- | --- | --- | --- | ---: |
| [`tests/test_answer_cache.py`](../../tests/test_answer_cache.py) | - | #277 | `utils/answer_cache.py` | 43 |
| [`tests/test_answer_conversation.py`](../../tests/test_answer_conversation.py) | Unit | #183 | `utils/__init__.py prompt assembly` | 24 |
| [`tests/test_answer_memory.py`](../../tests/test_answer_memory.py) | Unit | #197 | `utils/__init__.py memory_context` | 4 |
| [`tests/test_busy_response.py`](../../tests/test_busy_response.py) | Contract | #277 | `AI_BUSY response from every service` | 26 |
| [`tests/test_category_synonyms.py`](../../tests/test_category_synonyms.py) | Dataset | #273 | `config/category_synonyms/` | 79 |
| [`tests/test_classification_privacy.py`](../../tests/test_classification_privacy.py) | Unit | #216 | `utils/model_fallback.py failover reasons, predict_category 500` | 11 |
| [`tests/test_classification_resilience.py`](../../tests/test_classification_resilience.py) | Unit | - | `services/classification_service.py` | 10 |
| [`tests/test_classification_rules.py`](../../tests/test_classification_rules.py) | - | #376 | `services/classification_service.py rules first, services/search_categories.py` | 33 |
| [`tests/test_client_factory.py`](../../tests/test_client_factory.py) | Unit | #193 | `utils/client.py create_chat_model` | 20 |
| [`tests/test_client_imports.py`](../../tests/test_client_imports.py) | Integration | #154 | `utils/client.py` | 3 |
| [`tests/test_cognito_token.py`](../../tests/test_cognito_token.py) | Unit | #273 | `services/cognito_token.py` | 61 |
| [`tests/test_cold_start_imports.py`](../../tests/test_cold_start_imports.py) | Integration | #322 | `lambda_function.py cold start imports` | 3 |
| [`tests/test_crisis_words.py`](../../tests/test_crisis_words.py) | Dataset | #273 | `services/crisis_words.py` | 26 |
| [`tests/test_elderly_context.py`](../../tests/test_elderly_context.py) | Unit | #321 | `utils/routing_for_categories.py` | 21 |
| [`tests/test_emergency_dataset.py`](../../tests/test_emergency_dataset.py) | Dataset | #146 | `services/emergency_numbers.json` | 17 |
| [`tests/test_emergency_locale.py`](../../tests/test_emergency_locale.py) | Unit | #146 | `services/emergency.py` | 67 |
| [`tests/test_emergency_location_fields.py`](../../tests/test_emergency_location_fields.py) | Contract | #146, webapp#1959 | `location_source, display_location` | 59 |
| [`tests/test_emergency_logging.py`](../../tests/test_emergency_logging.py) | Unit | #146 | `services/emergency.py logging` | 100 |
| [`tests/test_emergency_s3_reader.py`](../../tests/test_emergency_s3_reader.py) | Unit | #334 | `services/emergency.py S3 reader` | 23 |
| [`tests/test_endpoint_availability.py`](../../tests/test_endpoint_availability.py) | - | #260 | `scripts/endpoint_availability.py` | 54 |
| [`tests/test_gardening_category.py`](../../tests/test_gardening_category.py) | Unit | #217 | `services/classification_service.py` | 15 |
| [`tests/test_generate_answer.py`](../../tests/test_generate_answer.py) | Contract | #169 | `generate_answer_handler` | 53 |
| [`tests/test_generate_answer_login.py`](../../tests/test_generate_answer_login.py) | Contract | #169, #277 | `generate_answer_handler, services/caller.py, initial answer and organization search caching` | 65 |
| [`tests/test_grounded_orgs.py`](../../tests/test_grounded_orgs.py) | Unit | #197 | `utils/grounded_orgs.py` | 48 |
| [`tests/test_handler_result_log.py`](../../tests/test_handler_result_log.py) | Contract | #386 | `lambda_function.py HANDLER_RESULT log line` | 11 |
| [`tests/test_id_handling.py`](../../tests/test_id_handling.py) | - | #273 | `services/id_handling.py` | 16 |
| [`tests/test_import_blast_radius.py`](../../tests/test_import_blast_radius.py) | Integration | #169, #171 | `module-scope imports` | 4 |
| [`tests/test_induced_failure_drills.py`](../../tests/test_induced_failure_drills.py) | Unit | #195 | `provider outages across the four GenAI handlers` | 32 |
| [`tests/test_lambda_session_memory.py`](../../tests/test_lambda_session_memory.py) | Integration | #197 | `generate_answer_handler session memory` | 11 |
| [`tests/test_lazy_provider_keys.py`](../../tests/test_lazy_provider_keys.py) | Unit | #237 | `utils/client.py key loading` | 24 |
| [`tests/test_memory_controls.py`](../../tests/test_memory_controls.py) | Integration | #197 | `local_memory_controls_handler` | 5 |
| [`tests/test_memory_integration.py`](../../tests/test_memory_integration.py) | Integration | #197 | `session_memory + SQLite store` | 1 |
| [`tests/test_memory_summarizer.py`](../../tests/test_memory_summarizer.py) | Unit | #197 | `services/memory_summarizer.py` | 5 |
| [`tests/test_memory_validation.py`](../../tests/test_memory_validation.py) | Unit | #197 | `services/memory_validation.py` | 13 |
| [`tests/test_model_fallback.py`](../../tests/test_model_fallback.py) | Unit | #193 | `utils/model_fallback.py` | 96 |
| [`tests/test_navbar_search.py`](../../tests/test_navbar_search.py) | Integration | #273 | `services/navbar_search.py` | 72 |
| [`tests/test_navbar_search_eval_set.py`](../../tests/test_navbar_search_eval_set.py) | Dataset | #273 | `docs/metrics/navbar_search_eval/` | 92 |
| [`tests/test_normalize_apigateway_access_logs.py`](../../tests/test_normalize_apigateway_access_logs.py) | - | #260 | `scripts/normalize_apigateway_access_logs.py` | 32 |
| [`tests/test_org_search_cache.py`](../../tests/test_org_search_cache.py) | - | #277 | `utils/org_search_cache.py` | 53 |
| [`tests/test_org_search_cache_integration.py`](../../tests/test_org_search_cache_integration.py) | - | #277 | `search_orgs_handler caching` | 16 |
| [`tests/test_org_search_contract.py`](../../tests/test_org_search_contract.py) | Contract | #170 | `utils/search_orgs.py` | 25 |
| [`tests/test_prompt_brand_name.py`](../../tests/test_prompt_brand_name.py) | - | #258 | `config/all_prompts.py` | 1 |
| [`tests/test_prompt_config.py`](../../tests/test_prompt_config.py) | - | #160 | `config/all_prompts.py, utils/prompts.py, utils/prompts_no_hallucination_reviewed.py` | 11 |
| [`tests/test_prompt_emergency_numbers.py`](../../tests/test_prompt_emergency_numbers.py) | Unit | #258 | `config/all_prompts.py answer prompts` | 17 |
| [`tests/test_prompt_prefix.py`](../../tests/test_prompt_prefix.py) | Unit | #277 | `stable prompt prefix for Groq prompt caching` | 3 |
| [`tests/test_provider_key_settings.py`](../../tests/test_provider_key_settings.py) | Unit | #252 | `utils/client.py key names` | 3 |
| [`tests/test_question_words.py`](../../tests/test_question_words.py) | - | #273 | `config/question_words.json` | 37 |
| [`tests/test_request_db_schema.py`](../../tests/test_request_db_schema.py) | Unit | #169 | `utils/request_db.py` | 56 |
| [`tests/test_response_contract.py`](../../tests/test_response_contract.py) | Contract | #146, #169, #170 | `response envelopes` | 12 |
| [`tests/test_router.py`](../../tests/test_router.py) | Integration | #171 | `lambda_function.lambda_handler` | 36 |
| [`tests/test_search_categories.py`](../../tests/test_search_categories.py) | Dataset | #273 | `services/search_categories.py` | 51 |
| [`tests/test_search_ranking.py`](../../tests/test_search_ranking.py) | Unit | #273 | `services/search_ranking.py` | 54 |
| [`tests/test_search_service.py`](../../tests/test_search_service.py) | Unit | #273 | `services/search_service.py` | 33 |
| [`tests/test_search_store.py`](../../tests/test_search_store.py) | Unit | #273 | `services/search_store.py` | 39 |
| [`tests/test_search_text.py`](../../tests/test_search_text.py) | Unit | #273 | `services/search_text.py` | 24 |
| [`tests/test_session_memory_corrections.py`](../../tests/test_session_memory_corrections.py) | Integration | #197 | `services/session_memory.py corrections` | 1 |
| [`tests/test_session_memory_privacy.py`](../../tests/test_session_memory_privacy.py) | Integration | #197 | `services/session_memory.py redaction` | 16 |
| [`tests/test_session_sqlite.py`](../../tests/test_session_sqlite.py) | Integration | #197 | `services/sqlite_memory_store.py` | 21 |
| [`tests/test_skill_eval_dataset.py`](../../tests/test_skill_eval_dataset.py) | Dataset | #216 | `docs/metrics/volunteer_skills_eval_set.json` | 28 |
| [`tests/test_skill_eval_scoring.py`](../../tests/test_skill_eval_scoring.py) | Unit | #216 | `tools/skill_eval_scoring.py` | 36 |
| [`tests/test_skill_suggestion.py`](../../tests/test_skill_suggestion.py) | Unit | #216 | `services/skill_suggestion_service.py` | 78 |
| [`tests/test_smoke_tool.py`](../../tests/test_smoke_tool.py) | Unit | #252 | `tools/smoke_check.py, tests/smoke/` | 26 |
| [`tests/test_subject_generator.py`](../../tests/test_subject_generator.py) | Unit | - | `utils/subject_generator.py` | 29 |
| [`tests/test_taxonomy_config.py`](../../tests/test_taxonomy_config.py) | - | #160 | `config/category_with_desc.json, utils/predict_category_list.py, services/classification_service.py` | 6 |
| [`tests/test_text_scrubber.py`](../../tests/test_text_scrubber.py) | Unit | #273 | `services/text_scrubber.py` | 42 |
| [`tests/test_token_budget.py`](../../tests/test_token_budget.py) | Unit | #277 | `Groq token budget from rate-limit headers` | 33 |
| [`tests/test_token_usage.py`](../../tests/test_token_usage.py) | - | #159 | `utils/token_usage.py` | 67 |
| [`tests/test_webapp_chat_contract.py`](../../tests/test_webapp_chat_contract.py) | Contract | #219 | `generate_answer_handler webapp payloads` | 5 |
| | | | **Total** | **2138** |

## Every test

### `test_answer_cache.py`

*- · issue #277 · 43 tests*

Unit tests for the initial answer TTL cache (#277).

| Test | Behaviour it protects |
| --- | --- |
| `test_cache_miss_returns_none` | Cache miss returns none. |
| `test_cache_stores_and_returns_answer` | Cache stores and returns answer. |
| `test_cache_keeps_answer_before_expiration` | Cache keeps answer before expiration. |
| `test_cache_expires_at_ttl_boundary` | Cache expires at ttl boundary. |
| `test_cache_evicts_least_recently_used_entry` | Cache evicts least recently used entry. |
| `test_cache_overwrites_existing_entry` | Cache overwrites existing entry. |
| `test_overwrite_refreshes_expiration` | Overwrite refreshes expiration. |
| `test_read_does_not_extend_expiration` | Read does not extend expiration. |
| `test_cache_rejects_invalid_answers` | Cache rejects invalid answers. |
| `test_cache_clear_removes_all_entries` | Cache clear removes all entries. |
| `test_cache_rejects_invalid_ttl` | Cache rejects invalid ttl. |
| `test_cache_rejects_invalid_capacity` | Cache rejects invalid capacity. |
| `test_expired_entries_do_not_evict_valid_entries` | Expired entries do not evict valid entries. |
| `test_cache_key_is_deterministic` | Cache key is deterministic. |
| `test_cache_key_is_sha256` | Cache key is sha256. |
| `test_changed_input_produces_different_key` | Changed input produces different key. |
| `test_cache_key_requires_identity` | Cache key requires identity. |
| `test_cache_key_does_not_expose_raw_inputs` | Cache key does not expose raw inputs. |
| `test_cache_key_handles_unicode` | Cache key handles unicode. |
| `test_cache_key_handles_dictionary_order` | Cache key handles dictionary order. |

> 20 test functions expand to 43 cases through parametrisation.

### `test_answer_conversation.py`

*Unit · issue #183 · 24 tests*

What the model is actually asked, turn by turn - issue #183.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_follow_up_question_is_what_the_model_is_asked` | The regression test for #183. This fails against the previous code. |
| `test_the_request_is_still_given_to_the_model_as_background` | Answering the question must not mean losing what it is about. |
| `test_the_turns_before_the_question_are_kept_in_order` | A follow-up only makes sense against what was already said. |
| `test_a_single_shot_call_is_untouched` | No history: the description is the question, exactly as before. |
| `test_a_single_shot_call_gets_no_request_context_block` | The block exists to keep the request out of the question position. |
| `test_anything_that_is_not_a_transcript_is_a_single_shot_call` | Anything that is not a transcript is a single shot call. |
| `test_a_transcript_ending_in_an_assistant_turn_has_no_pending_question` | A resumed session, or a client that posts our reply back to us. |
| `test_entries_that_are_not_messages_are_dropped` | Entries that are not messages are dropped. |
| `test_a_blank_turn_is_not_a_question` | Whitespace is not something to ask a model to answer. |
| `test_a_system_turn_in_the_transcript_never_becomes_a_system_message` | The transcript is user input; the system prompt is ours. |
| `test_only_the_most_recent_turns_are_forwarded` | An unbounded transcript is an unbounded prompt and an unbounded bill. |
| `test_the_question_survives_the_cap` | Trimming the oldest turns must never trim the thing being asked. |
| `test_an_oversized_message_is_truncated_rather_than_forwarded_whole` | The 250-character limit is enforced in the browser, which is not a limit. |
| `test_a_follow_up_still_falls_back_when_the_first_model_is_down` | Fallback works and every model receives the same conversation history. |
| `test_primary_success_does_not_invoke_fallback` | A valid primary answer returns without trying another model. |
| `test_an_empty_primary_answer_falls_back_to_the_next_model` | An empty primary answer should trigger fallback. |
| `test_all_answer_models_failing_raises_model_chain_exhausted` | Raise the chain exhaustion error when every answer model fails. |
| `test_a_missing_subject_or_description_does_not_break_the_context_block` | The degraded path in #169 answers with neither, and must still work. |
| `test_the_answer_is_returned_stripped` | The answer is returned stripped. |
| `test_location_gender_and_age_still_reach_the_system_prompt` | Location gender and age still reach the system prompt. |

> 20 test functions expand to 24 cases through parametrisation.

### `test_answer_memory.py`

*Unit · issue #197 · 4 tests*

Tests for memory-aware answer generation.

| Test | Behaviour it protects |
| --- | --- |
| `test_memory_reaches_answer_prompt` | Memory reaches answer prompt. |
| `test_no_memory_preserves_existing_message_flow` | No memory preserves existing message flow. |
| `test_oversized_memory_is_rejected` | Oversized memory is rejected. |
| `test_wrapper_forwards_memory` | Wrapper forwards memory. |

### `test_busy_response.py`

*Contract · issue #277 · 26 tests*

Every model busy: the services answer fast with AI_BUSY (#277).

| Test | Behaviour it protects |
| --- | --- |
| `test_predict_category_returns_busy_when_every_model_is_rate_limited` | Predict category returns busy when every model is rate limited. |
| `test_predict_category_busy_passes_on_the_providers_retry_after` | Predict category busy passes on the providers retry after. |
| `test_predict_category_busy_when_gemini_is_retired` | Predict category busy when gemini is retired. |
| `test_predict_category_auth_failure_is_not_busy` | Predict category auth failure is not busy. |
| `test_predict_category_busy_does_not_log_the_description` | Predict category busy does not log the description. |
| `test_volunteer_skills_returns_busy_when_every_model_is_rate_limited` | Volunteer skills returns busy when every model is rate limited. |
| `test_volunteer_skills_auth_failure_is_not_busy` | Volunteer skills auth failure is not busy. |
| `test_generate_answer_returns_busy_when_every_model_is_rate_limited` | Generate answer returns busy when every model is rate limited. |
| `test_generate_answer_busy_skips_a_provider_with_no_key` | Generate answer busy skips a provider with no key. |
| `test_generate_answer_auth_failure_is_not_busy` | Generate answer auth failure is not busy. |
| `test_generate_subject_returns_busy_instead_of_the_description` | Generate subject returns busy instead of the description. |
| `test_generate_subject_non_busy_failure_keeps_the_old_fallback` | Generate subject non busy failure keeps the old fallback. |
| `test_generate_subject_never_logs_the_description` | Generate subject never logs the description. |
| `test_more_organizations_returns_busy_and_keeps_the_organizations_list` | More organizations returns busy and keeps the organizations list. |
| `test_more_organizations_busy_when_second_model_is_not_configured` | More organizations busy when second model is not configured. |
| `test_more_organizations_a_provider_that_answered_empty_is_not_busy` | More organizations a provider that answered empty is not busy. |
| `test_more_organizations_auth_failure_is_not_busy` | More organizations auth failure is not busy. |
| `test_busy_org_search_is_still_an_organization_search_error` | Busy org search is still an organization search error. |
| `test_more_organizations_empty_response_then_busy_is_unavailable` | More organizations empty response then busy is unavailable. |
| `test_second_request_returns_busy_without_calling_groq_again` | Second request returns busy without calling groq again. |
| `test_generate_answer_skips_a_model_still_in_its_retry_after` | Generate answer skips a model still in its retry after. |
| `test_predict_category_is_busy_without_a_call_when_no_model_can_fit` | Predict category is busy without a call when no model can fit. |
| `test_volunteer_skills_is_busy_without_a_call_when_no_model_can_fit` | Volunteer skills is busy without a call when no model can fit. |
| `test_generate_answer_is_busy_without_a_call_when_no_model_can_fit` | Generate answer is busy without a call when no model can fit. |

> 24 test functions expand to 26 cases through parametrisation.

### `test_category_synonyms.py`

*Dataset · issue #273 · 79 tests*

Checks config/category_synonyms/, the navbar search synonyms in 12 languages (issue #273).

| Test | Behaviour it protects |
| --- | --- |
| `test_there_is_one_file_per_language` | There is one file per language. |
| `test_each_file_names_its_own_language` | Each file names its own language. |
| `test_every_category_id_exists_in_the_taxonomy` | Every category id exists in the taxonomy. |
| `test_every_category_except_general_has_enough_terms` | Every category except general has enough terms. |
| `test_the_general_category_has_no_terms` | The general category has no terms. |
| `test_terms_are_already_normalized` | Terms are already normalized. |
| `test_no_term_is_listed_under_two_categories` | No term is listed under two categories. |
| `test_a_term_shared_by_two_languages_means_the_same_category` | A term shared by two languages means the same category. |
| `test_spelling_fixes_are_single_lowercase_words` | Spelling fixes are single lowercase words. |
| `test_no_fix_rewrites_a_word_the_terms_use` | No fix rewrites a word the terms use. |
| `test_every_fix_points_at_a_word_the_terms_use` | Every fix points at a word the terms use. |
| `test_fixes_do_not_chain` | Fixes do not chain. |
| `test_english_meets_the_minimum_size` | English meets the minimum size. |

> 13 test functions expand to 79 cases through parametrisation.

### `test_classification_privacy.py`

*Unit · issue #216 · 11 tests*

Help-request and volunteer text stays out of logs and error bodies (issue #216).

| Test | Behaviour it protects |
| --- | --- |
| `test_model_failure_does_not_log_private_text` | Model failure does not log private text. |
| `test_prediction_error_does_not_expose_private_text` | Prediction error does not expose private text. |
| `test_model_not_found_error_logs_safe_reason` | Model not found error logs safe reason. |
| `test_a_provider_error_keeps_status_and_code_but_not_text` | A 429 or a timeout must still show in CloudWatch; the text must not. |
| `test_our_own_response_errors_are_logged_verbatim` | A ModelResponseError is written by our code, so its message is kept. |
| `test_a_free_text_error_with_no_code_logs_only_its_type` | A free text error with no code logs only its type. |
| `test_classification_failover_never_logs_the_description` | Classification failover never logs the description. |

> 7 test functions expand to 11 cases through parametrisation.

### `test_classification_resilience.py`

*Unit · issue - · 10 tests*

Guards the two failure modes behind "every request lands in General".

| Test | Behaviour it protects |
| --- | --- |
| `test_classifier_does_not_own_hardcoded_model_ids` | Classifier does not own hardcoded model ids. |
| `test_gpt_oss_uses_low_reasoning_effort` | Gpt oss uses low reasoning effort. |
| `test_retired_model_error_does_not_crash_request` | Retired model error does not crash request. |
| `test_json_validate_failed_does_not_crash_request` | Json validate failed does not crash request. |
| `test_parsing_errors_still_handled` | Parsing errors still handled. |
| `test_primary_failure_tries_secondary_groq_before_gemini` | Both raw classification calls must use the shared model chain. |
| `test_healthy_primary_is_not_retried` | Healthy primary is not retried. |
| `test_all_groq_failures_exhaust_the_chain_without_gemini` | All groq failures exhaust the chain without gemini. |
| `test_total_chain_failure_is_a_clear_502` | Total chain failure is a clear 502. |

> 9 test functions expand to 10 cases through parametrisation.

### `test_classification_rules.py`

*- · issue #376 · 33 tests*

Rules first for Predict Category (#376): a clear synonym match skips the model.

| Test | Behaviour it protects |
| --- | --- |
| `test_clear_match_skips_the_model` | Clear match skips the model. |
| `test_usage_keeps_its_shape_with_zero_calls` | Usage keeps its shape with zero calls. |
| `test_parent_of_the_top_pick_is_not_a_rival` | Parent of the top pick is not a rival. |
| `test_wide_margin_over_a_rival_is_clear` | Wide margin over a rival is clear. |
| `test_unclear_cases_fall_through_to_the_model` | Unclear cases fall through to the model. |
| `test_long_description_falls_through` | Long description falls through. |
| `test_elderly_context_falls_through` | Elderly context falls through. |
| `test_kill_switch_falls_through` | Kill switch falls through. |
| `test_non_text_or_empty_description_falls_through` | Non text or empty description falls through. |
| `test_usage_line_says_where_the_answer_came_from` | Usage line says where the answer came from. |
| `test_usage_line_never_contains_the_description` | Usage line never contains the description. |
| `test_handler_response_shape_is_unchanged` | Handler response shape is unchanged. |
| `test_plan_guessed_defaults_to_false` | Plan guessed defaults to false. |
| `test_elderly_category_hit_goes_to_the_model` | Elderly category hit goes to the model. |
| `test_confidence_is_capped` | Confidence is capped. |
| `test_exact_tie_between_unrelated_leaves_goes_to_the_model` | Exact tie between unrelated leaves goes to the model. |
| `test_risky_or_long_text_goes_to_the_model` | Risky or long text goes to the model. |
| `test_rules_failure_falls_back_to_the_model` | Rules failure falls back to the model. |
| `test_nested_parent_goes_to_the_model` | Nested parent goes to the model. |
| `test_real_typo_goes_to_the_model` | Real typo goes to the model. |

> 20 test functions expand to 33 cases through parametrisation.

### `test_client_factory.py`

*Unit · issue #193 · 20 tests*

Unit tests for target-aware LangChain client construction.

| Test | Behaviour it protects |
| --- | --- |
| `test_groq_factory_uses_the_target_model_temperature_and_credentials` | Groq factory uses the target model temperature and credentials. |
| `test_groq_factory_omits_unconfigured_reasoning_effort` | Groq factory omits unconfigured reasoning effort. |
| `test_gemini_factory_uses_the_target_model_temperature_and_credentials` | Gemini factory uses the target model temperature and credentials. |
| `test_factory_reuses_cached_model_for_same_configuration` | Factory reuses cached model for same configuration. |
| `test_factory_does_not_reuse_model_for_different_configuration` | Factory does not reuse model for different configuration. |
| `test_factory_rejects_a_target_whose_provider_has_no_key` | Factory rejects a target whose provider has no key. |
| `test_factory_rejects_an_unsupported_provider` | Factory rejects an unsupported provider. |
| `test_constructor_failure_can_fall_through_to_another_provider` | Constructor failure can fall through to another provider. |
| `test_legacy_groq_defaults_include_low_reasoning_effort` | Legacy groq defaults include low reasoning effort. |
| `test_default_timeout_budget_fits_under_api_gateway_limit` | Configured chain × per-call limit (plus client overhead) stays under 29 s. |
| `test_factory_passes_timeout_and_max_retries_to_both_providers` | Factory passes timeout and max retries to both providers. |
| `test_different_timeout_limits_produce_different_cached_clients` | timeout is part of _create_chat_model_cached's key (#223 / #263). |
| `test_create_chat_model_groq_gives_up_on_a_silent_server` | request_timeout from create_chat_model must make a hung Groq call raise. |
| `test_create_chat_model_gemini_gives_up_on_a_silent_server` | timeout from create_chat_model must make a hung Gemini call raise. |
| `test_raw_groq_client_gives_up_on_a_silent_server` | Predict Category's raw Groq client must honour the shared timeout. |
| `test_raw_sdk_clients_are_built_with_shared_limits` | Predict Category / volunteer skills share the LangChain timeout budget. |
| `test_timed_out_invoke_falls_through_to_the_next_target` | A real timed-out Groq call must let run_model_chain try the next target. |
| `test_shared_groq_model_is_built_with_low_reasoning_effort` | get_groq_llm serves subject generation; it must request low effort. |
| `test_accessors_reuse_one_client_per_container` | Accessors reuse one client per container. |

> 19 test functions expand to 20 cases through parametrisation.

### `test_client_imports.py`

*Integration · issue #154 · 3 tests*

Guard against the utils/client.py import regression that broke dev.

| Test | Behaviour it protects |
| --- | --- |
| `test_client_exports_all_required_names` | Client exports all required names. |
| `test_client_no_longer_exports_import_time_names` | Client no longer exports import time names. |
| `test_core_modules_import` | Core modules import. |

### `test_cognito_token.py`

*Unit · issue #273 · 61 tests*

The sign-in check behind the navbar search (#273): Cognito ID tokens are verified with the user pool's public keys. The keys are made here and the key fetch is faked, so nothing touches the network or a real pool.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_real_token_gives_its_claims` | A real token gives its claims. |
| `test_the_keys_are_fetched_once` | The keys are fetched once. |
| `test_a_token_just_past_expiry_is_within_the_leeway` | A token just past expiry is within the leeway. |
| `test_a_token_signed_with_another_key_is_refused` | A token signed with another key is refused. |
| `test_a_token_whose_claims_were_changed_is_refused` | A token whose claims were changed is refused. |
| `test_only_rs256_is_accepted` | Only rs256 is accepted. |
| `test_claims_that_do_not_fit_are_refused` | Claims that do not fit are refused. |
| `test_malformed_tokens_are_refused_without_fetching_keys` | Malformed tokens are refused without fetching keys. |
| `test_an_unknown_key_fetches_again_at_most_every_5_minutes` | An unknown key fetches again at most every 5 minutes. |
| `test_unreachable_keys_wait_before_the_next_fetch` | Unreachable keys wait before the next fetch. |
| `test_a_bad_key_document_means_keys_unavailable` | A bad key document means keys unavailable. |
| `test_keys_of_other_kinds_are_skipped` | Keys of other kinds are skipped. |
| `test_keys_are_fetched_over_https_with_a_timeout` | Keys are fetched over https with a timeout. |
| `test_a_failed_or_oversized_key_fetch_means_keys_unavailable` | A failed or oversized key fetch means keys unavailable. |
| `test_a_pool_id_of_the_wrong_form_is_refused` | A pool id of the wrong form is refused. |
| `test_at_least_one_app_client_is_needed` | At least one app client is needed. |
| `test_settings_from_the_environment` | Settings from the environment. |
| `test_the_token_comes_only_from_the_authorization_header` | The token comes only from the authorization header. |

> 18 test functions expand to 61 cases through parametrisation.

### `test_cold_start_imports.py`

*Integration · issue #322 · 3 tests*

What a cold start loads (#322).

| Test | Behaviour it protects |
| --- | --- |
| `test_importing_lambda_function_loads_no_langchain_and_no_provider_sdk` | Init is shared by all five functions, so it must stay this light. |
| `test_generate_subject_answers_without_langchain_or_gemini` | Generate subject answers without langchain or gemini. |
| `test_predict_category_answers_without_langchain` | Predict category answers without langchain. |

### `test_crisis_words.py`

*Dataset · issue #273 · 26 tests*

Crisis words for the navbar search (#273, design step 3).

| Test | Behaviour it protects |
| --- | --- |
| `test_every_crisis_case_in_the_eval_set_shows_the_card` | Every crisis case in the eval set shows the card. |
| `test_no_other_eval_case_shows_the_card` | No other eval case shows the card. |
| `test_lookalikes_do_not_show_the_card` | Lookalikes do not show the card. |
| `test_crisis_phrases_in_any_form` | Crisis phrases in any form. |
| `test_kinds_come_in_the_files_order` | Kinds come in the files order. |
| `test_the_file_is_well_formed_and_awaits_review` | The file is well formed and awaits review. |
| `test_the_file_is_read_once` | The file is read once. |

> 7 test functions expand to 26 cases through parametrisation.

### `test_elderly_context.py`

*Unit · issue #321 · 21 tests*

The elderly check matches whole words (#321).

| Test | Behaviour it protects |
| --- | --- |
| `test_issue_descriptions_are_not_elderly` | Issue descriptions are not elderly. |
| `test_clear_elderly_requests_still_match` | Clear elderly requests still match. |
| `test_elderly_request_is_limited_to_category_6` | Elderly request is limited to category 6. |
| `test_false_positive_is_not_forced_into_category_6` | False positive is not forced into category 6. |

> 4 test functions expand to 21 cases through parametrisation.

### `test_emergency_dataset.py`

*Dataset · issue #146 · 17 tests*

Integrity checks on services/emergency_numbers.json.

| Test | Behaviour it protects |
| --- | --- |
| `test_bundled_file_is_the_s3_ground_truth` | The fallback must say exactly what S3 says. |
| `test_the_shipped_file_passes_the_loader_shape_check` | The loader rejects a misshapen dataset; the shipped one must not be. |
| `test_the_file_is_not_empty` | The file is not empty. |
| `test_country_keys_are_iso_alpha2` | Country keys are iso alpha2. |
| `test_every_number_is_dialable` | No blanks, no prose, no truncated values. |
| `test_no_us_only_number_appears_outside_the_us` | The core safety invariant of issue #146, asserted against the data. |
| `test_every_country_can_answer_a_general_emergency` | Every country must have something for the fallback to reach for. |
| `test_service_names_are_from_the_known_vocabulary` | An unmodelled service name is silently invisible to the client. |
| `test_specific_corrected_values` | Specific corrected values. |

> 9 test functions expand to 17 cases through parametrisation.

### `test_emergency_locale.py`

*Unit · issue #146 · 67 tests*

Behaviour tests for issue #146 - Emergency Contacts must never show a user a number from another country, and must never leave a field empty for the web client to fill with a hardcoded US default (911 / 988).

| Test | Behaviour it protects |
| --- | --- |
| `test_india_fire_is_indian_not_911` | Reported symptom 1: the India Fire row showed US 911. |
| `test_india_mental_health_is_indian_not_988` | Reported symptom 2: the India Mental Health row showed US 988. |
| `test_india_returns_the_routes_the_ticket_asks_for` | India returns the routes the ticket asks for. |
| `test_india_full_directory_has_no_us_numbers` | India full directory has no us numbers. |
| `test_no_response_ever_contains_a_foreign_number` | Every number returned for a country appears in that country's own record. |
| `test_every_country_answers_every_modelled_service` | No modelled service comes back empty for a country we know. |
| `test_no_non_us_country_ever_shows_988` | 988 is the North American mental health line (legitimate in US and Canada). |
| `test_missing_service_falls_back_to_the_countrys_own_general_line` | Missing service falls back to the countrys own general line. |
| `test_a_fallback_is_labelled_as_one` | A general emergency line must not be passed off as the real service. |
| `test_a_real_entry_is_never_overwritten_by_the_fallback` | A real entry is never overwritten by the fallback. |
| `test_unmodelled_service_is_unavailable_not_the_general_line` | Asking for something we do not model must not be answered with 112. |
| `test_no_service_filter_returns_the_whole_directory` | An absent or blank service parameter means "give me everything". |
| `test_city_entry_inherits_the_services_it_does_not_list` | Bengaluru lists only police and ambulance. |
| `test_single_service_reports_the_level_it_actually_came_from` | Bengaluru matches at city level but does not list a fire number. |
| `test_more_specific_levels_override_broader_ones` | More specific levels override broader ones. |
| `test_country_with_no_dialable_number_at_all_is_unavailable` | We report nothing rather than invent a fallback out of nothing. |
| `test_country_name_normalizes_to_iso` | Country name normalizes to iso. |
| `test_truly_unknown_country_is_unavailable_not_us` | A country we do not have is answered "unavailable", never with US numbers. |
| `test_us_still_works` | Us still works. |
| `test_a_foreign_state_name_does_not_leak_into_another_country` | "Karnataka" under "US" must not match anything US-side. |
| `test_explicit_country_discards_a_contradicting_geocode` | Explicit country discards a contradicting geocode. |
| `test_agreeing_country_override_keeps_the_finer_detail` | Agreeing country override keeps the finer detail. |
| `test_ambiguous_bare_city_is_not_guessed` | A city name in two countries must not pick one of them. |
| `test_is_dialable` | Is dialable. |
| `test_a_non_ip_is_never_put_into_the_lookup_url` | The IP comes from a request header, so it is validated before use. |
| `test_out_of_range_coordinates_are_rejected_before_any_request` | Out of range coordinates are rejected before any request. |
| `test_display_number_is_localized_but_dial_number_stays_ascii` | Display number is localized but dial number stays ascii. |
| `test_unknown_language_falls_back_to_the_ascii_digits` | Unknown language falls back to the ascii digits. |
| `test_end_to_end_india_response` | End to end india response. |
| `test_end_to_end_unknown_country_is_404_not_us_numbers` | End to end unknown country is 404 not us numbers. |
| `test_end_to_end_with_nothing_to_go_on_is_404` | No parameters and no client IP: we say we do not know. |
| `test_missing_language_defaults_to_english` | Missing language defaults to english. |
| `test_ip_lookup_reads_ipinfo_and_never_assumes_a_country` | Ip lookup reads ipinfo and never assumes a country. |
| `test_ip_lookup_failure_is_an_empty_location` | Ip lookup failure is an empty location. |
| `test_reverse_geocode_reads_the_nominatim_address` | Reverse geocode reads the nominatim address. |
| `test_reverse_geocode_failure_is_no_location` | Reverse geocode failure is no location. |
| `test_place_search_encodes_the_name_then_reverse_geocodes_the_match` | A place name is user text: `&` must not split the query string. |
| `test_place_search_without_a_match_is_no_location` | Place search without a match is no location. |
| `test_place_search_with_nothing_to_search_makes_no_request` | Place search with nothing to search makes no request. |

> 39 test functions expand to 67 cases through parametrisation.

### `test_emergency_location_fields.py`

*Contract · issue #146, webapp#1959 · 59 tests*

location_source and display_location in the Emergency Contacts response.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_resolved_gps_position_is_reported_as_gps` | A resolved gps position is reported as gps. |
| `test_gps_that_did_not_resolve_is_reported_as_an_ip_estimate` | The Prague report: the browser sent a position, the answer came from the IP. |
| `test_a_position_with_no_country_falls_back_to_the_ip` | A point at sea: Nominatim answers, but with no country. |
| `test_an_ip_answer_replaces_everything_the_gps_answer_left` | Nothing from a GPS answer without a country survives into the IP's result: not its region (a name mixing two sources), not its empty keys. |
| `test_a_request_without_gps_is_reported_as_an_ip_estimate` | A request without gps is reported as an ip estimate. |
| `test_a_country_parameter_alone_is_reported_as_country_param` | A country parameter alone is reported as country param. |
| `test_a_country_parameter_that_confirms_the_gps_result_keeps_gps` | A country parameter that confirms the gps result keeps gps. |
| `test_a_country_parameter_that_overrides_the_gps_result_is_reported_as_country_param` | A country parameter that overrides the gps result is reported as country param. |
| `test_a_place_search_is_reported_as_place` | A place search is reported as place. |
| `test_a_city_found_only_in_the_directory_is_reported_as_city_directory` | A city found only in the directory is reported as city directory. |
| `test_a_404_body_is_unchanged` | A 404 body is unchanged. |
| `test_a_position_that_found_no_country_is_logged_with_source_none` | A position that found no country is logged with source none. |
| `test_a_city_state_reads_without_null` | Vienna has no separate state; the old page printed "Wien, null (AT)". |
| `test_a_prefecture_given_as_province_is_used_for_the_name_only` | A prefecture given as province is used for the name only. |
| `test_a_region_given_under_another_key_is_used_for_the_name` | A region given under another key is used for the name. |
| `test_a_municipality_is_used_when_there_is_no_city_town_or_village` | A municipality is used when there is no city town or village. |
| `test_a_real_state_and_city_win_over_the_other_keys` | The other keys only fill a gap: a district or municipality never replaces a state or city Nominatim did give. |
| `test_a_resolver_used_twice_does_not_carry_names_over` | One resolver per request in production; this keeps resolve() self-contained anyway. |
| `test_both_nominatim_lookups_ask_for_english_names` | Both nominatim lookups ask for english names. |
| `test_display_location_uses_only_the_parts_that_exist` | Display location uses only the parts that exist. |
| `test_a_json_value_that_is_not_text_is_treated_as_not_sent` | Only a JSON body can carry these types. A list or object used to raise (city.title(), or a list as a dict key) and turn the lookup into a 500. |
| `test_a_number_where_text_belongs_is_read_as_text` | A number where text belongs is read as text. |
| `test_the_response_only_adds_the_two_fields` | Every field the page already reads keeps its name and shape. |
| `test_the_lambda_handler_returns_both_fields_through_api_gateway` | The lambda handler returns both fields through api gateway. |

> 24 test functions expand to 59 cases through parametrisation.

### `test_emergency_logging.py`

*Unit · issue #146 · 100 tests*

Logging for the Emergency Contacts Lambda (follow-up to issue #146).

| Test | Behaviour it protects |
| --- | --- |
| `test_nominatim_reverse_lookup_uses_cache` | Nominatim reverse lookup uses cache. |
| `test_ipinfo_lookup_uses_cache` | Ipinfo lookup uses cache. |
| `test_location_cache_expires_entries` | Location cache expires entries. |
| `test_gps_request_logs_what_was_sent_how_it_was_found_and_what_came_back` | Gps request logs what was sent how it was found and what came back. |
| `test_exact_coordinates_and_full_ip_never_reach_the_log` | Exact coordinates and full ip never reach the log. |
| `test_gps_that_does_not_resolve_says_the_ip_was_used_instead` | The Prague report: a position was sent, but the answer came from the IP. |
| `test_a_rate_limited_lookup_is_named_as_one` | A rate limited lookup is named as one. |
| `test_ip_only_request_is_logged_with_the_ip_as_its_source` | Ip only request is logged with the ip as its source. |
| `test_country_parameter_is_logged_as_the_source_without_any_lookup` | Country parameter is logged as the source without any lookup. |
| `test_place_search_without_a_match_is_logged` | Place search without a match is logged. |
| `test_failed_place_search_is_logged_with_the_reason` | Failed place search is logged with the reason. |
| `test_ipinfo_answer_without_a_country_is_a_warning` | Ipinfo answer without a country is a warning. |
| `test_a_position_with_no_country_is_a_warning` | A point at sea: Nominatim answers, but with no country in it. |
| `test_every_parameter_name_is_logged_but_not_its_value` | A client sending "latitude" instead of "lat" is visible as the reason GPS was ignored. |
| `test_parameter_names_are_capped_in_length_and_number` | A JSON body can carry any number of keys, of any length. |
| `test_a_postcode_is_logged_cut_to_its_region` | A full UK postcode or a US ZIP+4 can point to a handful of addresses. |
| `test_caller_text_cannot_start_a_log_line_of_its_own` | A value made to look like one of our lines stays escaped inside its own field. |
| `test_a_404_reason_escapes_the_service_it_names` | With a valid country the 404 reason quotes the service as sent. |
| `test_names_from_the_geocoder_are_escaped_too` | Names from the geocoder are escaped too. |
| `test_a_long_value_is_cut_short` | A long value is cut short. |
| `test_the_response_line_names_the_services_filled_with_the_general_number` | The response line names the services filled with the general number. |
| `test_the_response_line_leaves_the_fallback_part_out_when_nothing_fell_back` | The response line leaves the fallback part out when nothing fell back. |
| `test_a_city_in_several_countries_is_logged_as_not_guessed` | A city in several countries is logged as not guessed. |
| `test_a_handler_failure_logs_its_traceback_as_one_record` | Logged, not printed: Lambda splits printed output into one event per line, while a logged record, traceback included, stays one event with the request ID. |
| `test_an_invalid_caller_ip_is_logged_without_the_value` | An invalid caller ip is logged without the value. |
| `test_unusable_coordinates_are_logged` | Unusable coordinates are logged. |
| `test_a_coordinate_too_large_for_a_float_is_ignored_not_a_500` | JSON allows an integer of any length, and float() cannot hold one with 400 digits. It used to escape `_coarse()` and `_reverse_geocode()` as an OverflowError and turn the request into a 500 (follow-up to #229). Now it is an unusable coordinate like any other, and the IP answers. |
| `test_a_404_logs_why` | A 404 logs why. |
| `test_both_location_lookups_fail_without_guessing_country` | Both location lookups fail without guessing country. |
| `test_an_unexpected_error_is_logged_with_its_traceback` | An unexpected error is logged with its traceback. |
| `test_the_handler_never_logs_the_login_token` | The handler never logs the login token. |
| `test_logging_does_not_change_the_fields_the_web_client_reads` | Logging adds nothing to the body; location_source and display_location are pinned in test_emergency_location_fields.py. |
| `test_info_lines_are_emitted_even_though_the_root_logger_is_at_warning` | The Lambda runtime leaves root at WARNING; the module's own level must let INFO through. |
| `test_log_level_comes_from_the_environment_and_a_typo_falls_back_to_info` | Log level comes from the environment and a typo falls back to info. |
| `test_ip_addresses_are_masked` | Ip addresses are masked. |
| `test_lookup_failures_are_described_in_a_few_words` | Lookup failures are described in a few words. |
| `test_a_zip_keeps_only_its_first_three_characters` | A zip keeps only its first three characters. |
| `test_clean_escapes_what_is_not_printable_and_caps_the_length` | Clean escapes what is not printable and caps the length. |
| `test_a_refused_connection_is_a_network_error` | A refused connection is a network error. |
| `test_location_description_skips_empty_parts` | Location description skips empty parts. |

> 40 test functions expand to 100 cases through parametrisation.

### `test_emergency_s3_reader.py`

*Unit · issue #334 · 23 tests*

Unit tests for issue #334 - S3 dataset loader with caching and zero-downtime fallback.

| Test | Behaviour it protects |
| --- | --- |
| `test_load_emergency_numbers_from_s3_success` | Verify that when S3 returns a valid JSON, it is loaded into the cache. |
| `test_warm_container_caching_avoids_repeated_s3_calls` | Verify that once loaded, subsequent invocations read from the in-memory cache. |
| `test_fallback_to_local_file_on_s3_error` | When S3 returns an error (e.g. AccessDenied, timeout), fall back to local file. |
| `test_custom_environment_variables_for_bucket_and_key` | Verify that environment variables control S3 bucket and key. |
| `test_runtime_error_when_both_s3_and_local_file_unavailable` | When both S3 and local file are absent, raise RuntimeError. |
| `test_location_resolution_with_mocked_reverse_geocode` | Verify reverse geocoding path when lat and lng are provided. |
| `test_location_resolution_with_mocked_geocode_place` | Verify geocode place path when city/state/zip is provided without lat/lng. |
| `test_location_resolution_with_mocked_ip_lookup` | Verify fallback to client IP location when coordinate/place fields are absent. |
| `test_location_resolution_inferred_city` | Verify city inference when city exists and no country was resolved. |
| `test_s3_client_makes_one_attempt_that_fits_the_lambda_timeout` | An unreachable S3 must fail over well inside the 3 s function timeout. |
| `test_misshapen_s3_object_falls_back_to_the_bundled_file` | Valid JSON of the wrong shape is treated like an unreadable object. |
| `test_s3_load_logs_its_source_and_checksum` | CloudWatch must show that S3 answered, and which upload it served. |
| `test_fallback_logs_that_the_bundled_file_answered` | Fallback logs that the bundled file answered. |
| `test_incomplete_s3_object_falls_back_to_the_bundled_file` | Well formed but incomplete is treated like unreadable. |
| `test_s3_that_differs_from_the_bundled_copy_is_served_and_flagged` | S3 is the ground truth, so it answers, but the drift is logged. |
| `test_s3_is_used_as_is_when_no_bundled_copy_is_packaged` | Without a bundled copy there is nothing to compare against. |

> 16 test functions expand to 23 cases through parametrisation.

### `test_endpoint_availability.py`

*- · issue #260 · 54 tests*

Deterministic tests for #260 weekly availability counting (no AWS access).

| Test | Behaviour it protects |
| --- | --- |
| `test_success_5xx_excluded_4xx_and_denominator` | Success 5xx excluded 4xx and denominator. |
| `test_429_needs_explicit_origin` | 429 needs explicit origin. |
| `test_server_and_caller_429_are_not_conflated` | Server and caller 429 are not conflated. |
| `test_200_degraded_is_not_a_success` | 200 degraded is not a success. |
| `test_no_eligible_traffic_is_not_100_percent` | No eligible traffic is not 100 percent. |
| `test_identical_duplicate_same_request_id_is_counted_once` | Identical duplicate same request id is counted once. |
| `test_conflicting_duplicate_request_id_is_rejected` | Conflicting duplicate request id is rejected. |
| `test_same_request_id_different_apis_and_endpoints_counts_separately` | Same request id different apis and endpoints counts separately. |
| `test_other_weeks_are_excluded_boundary_is_end_exclusive` | Other weeks are excluded boundary is end exclusive. |
| `test_mixed_stages_fail_instead_of_silent_merging` | Mixed stages fail instead of silent merging. |
| `test_invalid_inputs_fail_closed` | Invalid inputs fail closed. |
| `test_monday_is_required` | Monday is required. |
| `test_jsonl_cli_success` | Jsonl cli success. |
| `test_jsonl_cli_rejects_malformed_file` | Jsonl cli rejects malformed file. |
| `test_timezone_offset_normalizes_to_utc` | Timezone offset normalizes to utc. |
| `test_request_id_is_scoped_by_api_not_only_logical_endpoint` | Request id is scoped by api not only logical endpoint. |
| `test_same_api_request_assigned_to_two_endpoints_is_a_conflict` | Same api request assigned to two endpoints is a conflict. |
| `test_normalized_record_requires_api_id` | Normalized record requires api id. |
| `test_identity_fields_reject_missing_or_placeholder_values` | Identity fields reject missing or placeholder values. |
| `test_report_does_not_overwrite_input_through_alias` | Report does not overwrite input through alias. |
| `test_report_writes_separate_output_and_preserves_input` | Report writes separate output and preserves input. |

> 21 test functions expand to 54 cases through parametrisation.

### `test_gardening_category.py`

*Unit · issue #217 · 15 tests*

Guards issue #217: "Need help gardening" must reach 3.3.5 GARDEN, not General.

| Test | Behaviour it protects |
| --- | --- |
| `test_garden_description_matches_category_name` | Garden description matches category name. |
| `test_gardening_hint_routes_to_the_most_specific_available_category` | Gardening hint routes to the most specific available category. |
| `test_ranked_prompt_includes_gardening_hint` | Ranked prompt includes gardening hint. |
| `test_leaf_results_deduplicate_and_exclude_parent_categories` | Leaf results deduplicate and exclude parent categories. |
| `test_general_is_returned_once_only_when_no_specific_result_exists` | General is returned once only when no specific result exists. |
| `test_general_is_omitted_when_a_specific_category_exists` | General is omitted when a specific category exists. |
| `test_gardening_hint_is_absent_when_garden_path_is_not_a_candidate` | Gardening hint is absent when garden path is not a candidate. |
| `test_walk_descends_past_general_when_a_specific_path_is_offered` | Walk descends past general when a specific path is offered. |
| `test_walk_keeps_general_when_specific_alternative_is_below_threshold` | Walk keeps general when specific alternative is below threshold. |
| `test_walk_accepts_specific_top_choice_regardless_of_confidence` | Walk accepts specific top choice regardless of confidence. |
| `test_walk_keeps_general_when_alternatives_are_below_threshold` | Walk keeps general when alternatives are below threshold. |
| `test_walk_keeps_general_when_it_is_the_only_option` | Walk keeps general when it is the only option. |

> 12 test functions expand to 15 cases through parametrisation.

### `test_generate_answer.py`

*Contract · issue #169 · 53 tests*

Tests for the generate_answer endpoint - issue #169.

| Test | Behaviour it protects |
| --- | --- |
| `test_subject_and_description_answer_without_touching_the_database` | The whole point of the fix: no Postgres call when the caller has the text. |
| `test_database_is_still_used_when_only_identifiers_are_supplied` | Database is still used when only identifiers are supplied. |
| `test_lookup_fills_only_what_the_caller_did_not_send` | Lookup fills only what the caller did not send. |
| `test_neither_text_nor_identifiers_is_a_400_that_names_both_options` | Neither text nor identifiers is a 400 that names both options. |
| `test_request_details_page_payload_is_accepted` | RequestDetails.jsx holds `id`, not `req_id`, and `userDBid`, not `user_id`. |
| `test_beneficiary_id_alias_is_accepted` | Beneficiary id alias is accepted. |
| `test_canonical_names_still_win_over_aliases` | Canonical names still win over aliases. |
| `test_missing_request_is_404` | Missing request is 404. |
| `test_database_down_is_a_retryable_503_and_leaks_no_connection_detail` | Database down is a retryable 503 and leaks no connection detail. |
| `test_a_schema_mismatch_is_not_reported_as_a_retryable_outage` | A renamed table is our defect, not an outage - issue #169. |
| `test_an_empty_rebuilt_database_is_not_reported_as_an_outage` | During the rebuild the tables exist but hold no rows: that is a 404. |
| `test_row_with_empty_description_is_400_not_a_generated_answer` | Row with empty description is 400 not a generated answer. |
| `test_model_exception_is_a_502_not_a_200` | Model exception is a 502 not a 200. |
| `test_empty_answer_is_a_502_not_a_200_with_an_empty_string` | Empty answer is a 502 not a 200 with an empty string. |
| `test_no_success_response_ever_carries_an_error_string_as_the_answer` | The old handler returned 200 with answer='Error: Failed to generate answer'. |
| `test_all_three_invocation_envelopes_work` | All three invocation envelopes work. |
| `test_malformed_json_body_is_400_not_500` | Malformed json body is 400 not 500. |
| `test_non_object_body_is_400_not_500` | Non object body is 400 not 500. |
| `test_conversation_history_that_is_not_a_list_is_dropped` | Conversation history that is not a list is dropped. |
| `test_conversation_history_list_is_passed_through` | Conversation history list is passed through. |
| `test_category_id_from_the_row_is_mapped_to_a_category_name` | Category id from the row is mapped to a category name. |
| `test_unknown_category_id_falls_back_to_general` | Unknown category id falls back to general. |
| `test_caller_supplied_category_is_used_as_is` | Caller supplied category is used as is. |
| `test_logging_records_the_shape_but_never_the_description` | Logging records the shape but never the description. |
| `test_request_db_is_not_imported_at_module_scope` | A driver built for the wrong Python minor version used to fail the whole module, taking predict_category, generate_subject, emergency_contacts and search_orgs down with generate_answer. Only generate_answer needs it. |
| `test_other_services_survive_a_broken_request_database` | A psycopg2 failure must not reach the four services that never use it. |
| `test_an_unexpected_lookup_exception_is_a_500_with_no_internals` | An unexpected lookup exception is a 500 with no internals. |
| `test_unified_router_reaches_generate_answer` | Unified router reaches generate answer. |
| `test_a_follow_up_question_is_answered_when_the_request_store_is_down` | The person asked something answerable. An outage is not their problem. |
| `test_follow_up_without_user_id_uses_conversation` | Follow up without user id uses conversation. |
| `test_follow_up_from_non_owner_uses_conversation` | Follow up from non owner uses conversation. |
| `test_missing_owner_with_empty_history_still_returns_400` | Missing owner with empty history still returns 400. |
| `test_non_owner_with_empty_history_still_returns_404` | Non owner with empty history still returns 404. |
| `test_a_follow_up_question_is_answered_when_the_schema_has_moved` | The failure this issue is about. It must not reach the beneficiary. |
| `test_degrading_still_logs_the_failure_it_degraded_around` | A fallback that hides the outage from CloudWatch is how #169 lasted 13 days. |
| `test_the_degraded_flag_is_absent_on_a_healthy_call` | Nothing that does not care about degradation has to learn a new key. |
| `test_the_opening_call_has_no_question_to_fall_back_to_and_still_fails` | conversation_history is [] on the first click: there is nothing to answer. |
| `test_a_history_with_no_user_turn_does_not_fabricate_a_question` | A history with no user turn does not fabricate a question. |
| `test_a_blank_user_turn_is_not_a_question` | A blank user turn is not a question. |
| `test_a_store_failure_carries_text_a_client_can_show` | So a dead end reads as "not right now" rather than as a broken page. |
| `test_the_presentable_message_is_not_called_answer` | It is never advice, so it must never land in a field rendered as advice. |
| `test_the_presentable_message_names_nothing_about_our_infrastructure` | The presentable message names nothing about our infrastructure. |
| `test_additional_info_answers_reach_the_model` | The join has run on every lookup since this endpoint was written. |
| `test_a_row_without_additional_info_leaves_the_description_untouched` | A row without additional info leaves the description untouched. |
| `test_malformed_additional_info_is_ignored_rather_than_raised` | It comes from another team's tables, so nothing about it is guaranteed. |
| `test_gender_and_age_are_passed_through_when_the_caller_sends_them` | The prompt builder has always accepted these; the handler never sent them. |
| `test_absent_gender_and_age_stay_absent` | Absent gender and age stay absent. |

> 47 test functions expand to 53 cases through parametrisation.

### `test_generate_answer_login.py`

*Contract · issue #169, #277 · 65 tests*

Generate Answer and the login: who can ask about a request that isn't theirs.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_steward_or_above_can_ask_about_anyones_request` | A steward or above can ask about anyones request. |
| `test_bearer_before_the_token_is_accepted` | Bearer before the token is accepted. |
| `test_their_follow_up_uses_the_request_too` | Without the login this answered from the conversation alone (#219). |
| `test_they_can_leave_out_user_id` | They can leave out user id. |
| `test_a_request_that_does_not_exist_is_still_not_found` | A request that does not exist is still not found. |
| `test_a_database_that_fails_on_the_second_lookup_is_an_outage` | The owner lookup finds nothing, then the store goes away. |
| `test_the_router_passes_the_login_on` | The router passes the login on. |
| `test_other_roles_get_the_answer_they_got_before` | Other roles get the answer they got before. |
| `test_the_people_on_the_request_are_answered_with_optional_cache_verification` | The people on the request are answered with optional cache verification. |
| `test_direct_request_text_needs_no_database_lookup` | Direct request text needs no database lookup. |
| `test_a_database_that_is_down_is_reported_without_checking_the_login` | A database that is down is reported without checking the login. |
| `test_a_call_with_no_login_is_unchanged` | How every call arrives until the API Gateway template passes the login on. |
| `test_a_role_written_into_the_request_opens_nothing` | A role counts only inside a login that passes the check. |
| `test_a_login_that_fails_the_check_opens_nothing` | A login that fails the check opens nothing. |
| `test_a_changed_or_forged_login_opens_nothing` | A changed or forged login opens nothing. |
| `test_until_the_settings_are_there_nothing_changes` | The template can go live before the two settings do. |
| `test_unreachable_sign_in_keys_change_nothing` | Unreachable sign in keys change nothing. |
| `test_a_broken_login_check_cannot_break_the_endpoint` | A broken login check cannot break the endpoint. |
| `test_the_login_check_does_not_load_the_search` | The search's word lists take over a second to load. |
| `test_the_log_names_the_role_and_nobody` | The log names the role and nobody. |
| `test_cache_identity_accepts_verified_caller` | Cache identity accepts verified caller. |
| `test_cache_identity_rejects_missing_subject` | Cache identity rejects missing subject. |
| `test_cache_identity_rejects_expired_token` | Cache identity rejects expired token. |
| `test_cache_identity_separates_verified_callers` | Cache identity separates verified callers. |
| `test_initial_answer_cache_reuses_answer` | Initial answer cache reuses answer. |
| `test_initial_answer_cache_isolates_callers` | Initial answer cache isolates callers. |
| `test_initial_answer_cache_bypasses_follow_up` | Initial answer cache bypasses follow up. |
| `test_initial_answer_cache_invalidates_changed_input` | Initial answer cache invalidates changed input. |
| `test_initial_answer_cache_does_not_store_failures` | Initial answer cache does not store failures. |
| `test_initial_answer_cache_bypasses_missing_login` | Initial answer cache bypasses missing login. |
| `test_initial_answer_cache_fetches_cold_signing_keys` | Initial answer cache fetches cold signing keys. |
| `test_initial_answer_cache_does_not_store_empty_answer` | Initial answer cache does not store empty answer. |
| `test_initial_answer_cache_bypasses_missing_request_id` | Initial answer cache bypasses missing request id. |
| `test_initial_answer_cache_expires` | Initial answer cache expires. |
| `test_initial_answer_cache_preserves_request_lookup` | Initial answer cache preserves request lookup. |
| `test_initial_answer_cache_lookup_failure_is_nonfatal` | Initial answer cache lookup failure is nonfatal. |
| `test_initial_answer_cache_write_failure_is_nonfatal` | Initial answer cache write failure is nonfatal. |
| `test_cache_identity_rejects_missing_token` | Cache identity rejects missing token. |
| `test_cache_identity_rejects_invalid_token` | Cache identity rejects invalid token. |
| `test_cache_identity_ignores_untrusted_body` | Cache identity ignores untrusted body. |
| `test_cache_identity_bypasses_when_verifier_unavailable` | Cache identity bypasses when verifier unavailable. |
| `test_initial_answer_cache_bypasses_session_memory` | Initial answer cache bypasses session memory. |
| `test_initial_answer_cache_reuses_direct_request` | Initial answer cache reuses direct request. |
| `test_initial_answer_cache_does_not_store_busy_response` | Initial answer cache does not store busy response. |
| `test_initial_answer_cache_bypasses_unavailable_signing_keys` | Initial answer cache bypasses unavailable signing keys. |
| `test_initial_answer_cache_respects_key_fetch_retry_cooldown` | Initial answer cache respects key fetch retry cooldown. |
| `test_initial_answer_cache_uses_normalized_history` | Initial answer cache uses normalized history. |
| `test_org_cache_accepts_verified_token` | Org cache accepts verified token. |
| `test_org_cache_isolates_verified_callers` | Org cache isolates verified callers. |
| `test_org_cache_uses_shared_scope_for_invalid_token` | Org cache uses shared scope for invalid token. |
| `test_org_cache_does_not_trust_body_identity` | Org cache does not trust body identity. |
| `test_org_cache_uses_shared_scope_during_signing_key_outage` | Org cache uses shared scope during signing key outage. |
| `test_org_cache_logs_do_not_expose_private_inputs` | Org cache logs do not expose private inputs. |

> 53 test functions expand to 65 cases through parametrisation.

### `test_grounded_orgs.py`

*Unit · issue #197 · 48 tests*

Tests for grounded organization retrieval - issue #197, stack 3.

| Test | Behaviour it protects |
| --- | --- |
| `test_fixture_records_are_all_servable` | The fixture itself must satisfy the rules, or the other tests prove nothing. |
| `test_a_record_nobody_verified_is_never_served` | No named verifier means no result, however well the record matches. |
| `test_a_claim_without_a_source_drops_the_whole_record` | A phone number nobody can trace is a claim; the record is not served. |
| `test_a_source_must_be_https` | A source must be https. |
| `test_blank_rating_and_size_make_no_claim_and_need_no_source` | Unknown is allowed. Inventing a rating or size to fill the column is not. |
| `test_load_records_keeps_only_servable_records` | Load records keeps only servable records. |
| `test_a_missing_default_dataset_returns_nothing_not_an_error` | A missing default dataset returns nothing not an error. |
| `test_the_shipped_dataset_follows_its_own_rules` | Every record committed to services/organizations.json must pass, so a bad commit fails the build instead of reaching a user. |
| `test_edges_come_from_the_dotted_ids` | Edges come from the dotted ids. |
| `test_the_general_category_key_is_a_root_not_a_child` | "0.0.0.0.0" contains dots but its would-be parent does not exist. |
| `test_ancestors_run_nearest_first_and_descendants_cover_the_subtree` | Ancestors run nearest first and descendants cover the subtree. |
| `test_resolve_accepts_an_id_or_a_category_name` | Resolve accepts an id or a category name. |
| `test_infer_picks_the_most_specific_category_from_free_text` | Infer picks the most specific category from free text. |
| `test_infer_is_conservative` | A wrong category is worse than none. |
| `test_the_default_taxonomy_is_the_classifiers_dictionary` | The default taxonomy is the classifiers dictionary. |
| `test_exact_beats_broader_and_the_graph_finds_what_a_flat_lookup_misses` | Plumbing: the plumbing org is exact, the housing org (3) is broader. A flat exact-match lookup would return only the first. |
| `test_a_narrower_organization_is_found_for_a_broad_request` | A narrower organization is found for a broad request. |
| `test_a_category_can_be_inferred_from_the_request_text` | A category can be inferred from the request text. |
| `test_keywords_catch_requests_no_category_name_matches` | Keywords catch requests no category name matches. |
| `test_nothing_matching_returns_nothing_not_something_plausible` | Nothing matching returns nothing not something plausible. |
| `test_location_filters_by_city_state_and_national` | Location filters by city state and national. |
| `test_ca_does_not_match_chicago` | Whole-word matching: a state code must not match inside another word. |
| `test_an_unspecified_location_returns_only_national_records` | The handler sends "United States" when the caller gave none. A city's records cannot help someone we cannot place, so only national ones answer. |
| `test_the_limit_is_respected` | Two records fit this request, so a limit of one must cut the list to one. |
| `test_the_same_request_always_gives_the_same_answer` | The same request always gives the same answer. |
| `test_every_row_carries_every_contract_field` | Every row carries every contract field. |
| `test_aggregator_and_tab_columns_are_present_and_filled` | Aggregator and tab columns are present and filled. |
| `test_the_envelope_the_aggregator_reads_keeps_body_an_object` | payload['body']['organizations'] must work: body is a dict, not a string. |
| `test_source_is_the_organizations_own_source_url` | Source is the organizations own source url. |
| `test_a_blank_location_or_cause_is_never_filled_in_from_the_request` | The model-output normalizer fills a blank location and causes from the request. Here that would present a claim no source supports. |
| `test_the_relevance_line_is_deterministic_text_not_model_output` | The relevance line is deterministic text not model output. |
| `test_the_grounding_block_names_the_source_of_every_field` | The grounding block names the source of every field. |
| `test_a_model_written_organization_with_no_record_is_unsupported` | A model written organization with no record is unsupported. |
| `test_an_organization_matching_its_record_is_supported` | An organization matching its record is supported. |
| `test_a_differing_field_is_reported_as_contradicted` | A differing field is reported as contradicted. |
| `test_formatting_differences_are_not_contradictions` | Formatting differences are not contradictions. |
| `test_a_blank_record_field_is_not_contradicted_but_is_reported_as_unsourced` | The record makes no rating or size claim, so a model that states both has contradicted nothing; the audit lists them as unverified instead. |
| `test_a_field_the_record_does_state_is_still_contradicted_when_it_differs` | Skipping blanks must not weaken the check on fields that have a value. |
| `test_a_models_short_location_agrees_when_the_service_area_covers_it` | The model says "San Jose, CA"; the record holds a full address. That is agreement. A different city is a contradiction. |
| `test_the_handler_can_serve_grounded_results` | Swap the model search for the grounded one behind the real handler and check the envelope the aggregator reads. |
| `test_proxy_records_are_labelled_so_nobody_mistakes_them_for_real` | Made-up records must say so in their name and may only cite reserved example domains, so they can never pass for a verified organization. |
| `test_a_shelter_request_gets_only_its_own_citys_record` | Housing in Chicago returns the Chicago shelter, not Houston's or Seattle's. |
| `test_a_narrower_housing_request_reaches_the_broader_record` | Looking for a rental (3.5) finds the shelter filed under Housing (3): the category graph at work, which a flat lookup would miss. |
| `test_a_category_nobody_covers_returns_nothing` | Tutoring has no proxy record, so the answer is empty, not invented. |
| `test_an_uncovered_city_gets_only_the_national_record` | Denver has no local record; only the nationwide helpline may answer. |
| `test_one_citys_record_never_leaks_into_another_city` | Housing in Houston returns Houston's shelter and never Chicago's: a record must not widen its own service area. |
| `test_the_demo_prints_matches_with_sources_and_says_when_nothing_matches` | The demo shows the main behaviours in plain text: a local match, a match through the category graph, a national fallback, and two empty answers. |
| `test_the_demo_flag_runs_the_demo_and_other_arguments_search` | ``--demo`` runs the demo; any other arguments run one search and print JSON. |

### `test_handler_result_log.py`

*Contract · issue #386 · 11 tests*

Every non proxy handler logs the status it really returned (#386).

| Test | Behaviour it protects |
| --- | --- |
| `test_each_handler_logs_one_line_with_its_status` | Each handler logs one line with its status. |
| `test_a_routed_request_is_logged_once` | A routed request is logged once. |
| `test_a_search_that_fails_on_every_provider_is_logged_as_502` | The failure that moved the live mean in #245, which logged no status. |
| `test_busy_and_degraded_answers_can_be_told_apart` | Busy and degraded answers can be told apart. |
| `test_the_line_never_carries_request_or_response_text` | The line never carries request or response text. |
| `test_a_handler_that_raises_is_logged_and_still_raises` | A handler that raises is logged and still raises. |
| `test_a_logging_problem_never_fails_the_request` | Telemetry must not turn an answered request into an error. |

> 7 test functions expand to 11 cases through parametrisation.

### `test_id_handling.py`

*- · issue #273 · 16 tests*

Id handling.

| Test | Behaviour it protects |
| --- | --- |
| `test_classify_tokens` | Classify tokens. |
| `test_own_request_opens_in_full` | Own request opens in full. |
| `test_managed_request_opens_for_volunteer_only` | Managed request opens for volunteer only. |
| `test_others_open_request_is_summary` | Others open request is summary. |
| `test_others_resolved_request_is_not_found_below_steward` | Others resolved request is not found below steward. |
| `test_deleted_never_shows` | Deleted never shows. |
| `test_unknown_id_is_not_found` | Unknown id is not found. |
| `test_sid_visibility_by_role` | Sid visibility by role. |
| `test_partial_id_beneficiary_only_own` | Partial id beneficiary only own. |
| `test_partial_id_volunteer_own_and_managed` | Partial id volunteer own and managed. |
| `test_partial_id_steward_all_requests_and_volunteer_sids` | Partial id steward all requests and volunteer sids. |
| `test_partial_id_admin_includes_all_sids` | Partial id admin includes all sids. |
| `test_partial_never_fuzzy` | Partial never fuzzy. |
| `test_deleted_excluded_from_partial` | Deleted excluded from partial. |
| `test_rate_limit_blocks_after_limit` | Rate limit blocks after limit. |
| `test_plain_words_do_not_use_rate_limit` | Plain words do not use rate limit. |

### `test_import_blast_radius.py`

*Integration · issue #169, #171 · 4 tests*

Cross-service blast radius at import time - issue #171.

| Test | Behaviour it protects |
| --- | --- |
| `test_importing_the_handler_module_does_not_import_the_database_driver` | psycopg2 must be imported lazily, inside the lookup that needs it. |
| `test_services_that_do_not_need_a_dependency_survive_it_being_broken` | Emergency Contacts must answer while the database driver is unusable. |
| `test_the_module_imports_without_any_api_key_configured` | No key is present in CI, and import must not depend on one. |

> 3 test functions expand to 4 cases through parametrisation.

### `test_induced_failure_drills.py`

*Unit · issue #195 · 32 tests*

Drill complete provider failure at the four GenAI Lambda entry points.

| Test | Behaviour it protects |
| --- | --- |
| `test_total_provider_failure_returns_service_error` | Provider outages must be distinguishable from successful responses. |
| `test_total_provider_failure_logs_each_model` | A provider warning identifies each model and its failure class. |

> 2 test functions expand to 32 cases through parametrisation.

### `test_lambda_session_memory.py`

*Integration · issue #197 · 11 tests*

Test the local session-memory integration in the Lambda handler.

| Test | Behaviour it protects |
| --- | --- |
| `test_memory_is_disabled_by_default` | Memory is disabled by default. |
| `test_lambda_restores_sqlite_session_memory` | Lambda restores sqlite session memory. |
| `test_different_session_does_not_inherit_memory` | Different session does not inherit memory. |
| `test_value_error_from_answer_generation_is_not_a_bad_request` | Value error from answer generation is not a bad request. |
| `test_invalid_session_id_is_still_a_bad_request` | Invalid session id is still a bad request. |
| `test_memory_config_error_answers_without_memory` | Memory config error answers without memory. |
| `test_version_conflict_answers_without_memory` | Version conflict answers without memory. |
| `test_deleted_session_is_gone_not_bad_request` | Deleted session is gone not bad request. |
| `test_memory_modules_are_not_imported_when_demo_is_off` | Production must not load, or depend on, the demo's memory code. |
| `test_oversized_history_answers_without_memory` | Past 500 messages the chat loses memory, not its answers. |
| `test_restarted_history_answers_without_the_old_memory` | A transcript restarted under the same session_id is still answered. |

### `test_lazy_provider_keys.py`

*Unit · issue #237 · 24 tests*

Provider keys load from SSM on first use, not at import (#237). Successful reads are cached; failed reads back off, then retry.

| Test | Behaviour it protects |
| --- | --- |
| `test_cold_start_and_emergency_contacts_never_create_an_ssm_client` | Cold start and emergency contacts never create an ssm client. |
| `test_emergency_contacts_does_not_load_provider_keys` | Emergency contacts does not load provider keys. |
| `test_a_successful_read_is_cached` | A successful read is cached. |
| `test_parameter_not_found_is_a_successful_read_and_is_cached` | Parameter not found is a successful read and is cached. |
| `test_a_failed_read_is_not_cached_and_the_next_call_retries` | A failed read is not cached and the next call retries. |
| `test_calls_inside_the_backoff_window_do_not_call_ssm` | Calls inside the backoff window do not call ssm. |
| `test_a_call_29_seconds_after_a_failure_does_not_reach_ssm` | A call 29s after a failure stays inside the 30s backoff window. |
| `test_a_retry_that_fails_again_starts_a_new_window` | A retry that fails again starts a new window. |
| `test_ssm_client_is_created_with_short_timeouts` | Ssm client is created with short timeouts. |
| `test_accessors_recover_once_keys_become_available` | Accessors recover once keys become available. |
| `test_default_parameter_names_are_used_when_env_vars_are_unset` | Default parameter names are used when env vars are unset. |
| `test_env_var_parameter_names_are_passed_to_ssm` | Env var parameter names are passed to ssm. |
| `test_a_missing_gemini_key_is_logged_and_groq_still_works` | A missing gemini key is logged and groq still works. |
| `test_access_denied_on_gemini_alone_still_loads_groq` | Access denied on gemini alone still loads groq. |
| `test_access_denied_on_both_keys_is_a_failure_and_backs_off` | Access denied on both keys is a failure and backs off. |
| `test_a_non_permission_error_during_per_key_reads_is_a_failure` | A non permission error during per key reads is a failure. |
| `test_access_denied_on_the_only_configured_key_is_one_call_and_backs_off` | Access denied on the only configured key is one call and backs off. |
| `test_key_found_lines_are_printed_once_per_container` | Key found lines are printed once per container. |
| `test_accessors_return_none_without_keys` | Accessors return none without keys. |
| `test_accessor_swallows_a_constructor_failure` | Accessor swallows a constructor failure. |
| `test_gemini_client_accessor_swallows_a_constructor_failure` | Gemini client accessor swallows a constructor failure. |
| `test_groq_llm_accessor_swallows_a_constructor_failure` | Groq llm accessor swallows a constructor failure. |
| `test_gemini_llm_accessor_swallows_a_constructor_failure` | Gemini llm accessor swallows a constructor failure. |

> 23 test functions expand to 24 cases through parametrisation.

### `test_memory_controls.py`

*Integration · issue #197 · 5 tests*

Tests for local session memory controls.

| Test | Behaviour it protects |
| --- | --- |
| `test_user_can_view_saved_memory` | User can view saved memory. |
| `test_deleting_memory_invalidates_session` | Deleting memory invalidates session. |
| `test_memory_controls_disabled_by_default` | Memory controls disabled by default. |
| `test_invalid_session_id_is_rejected` | Invalid session id is rejected. |
| `test_unusable_store_path_returns_503` | Unusable store path returns 503. |

### `test_memory_integration.py`

*Integration · issue #197 · 1 tests*

Offline integration test for SQLite-backed session memory.

| Test | Behaviour it protects |
| --- | --- |
| `test_complete_memory_pipeline_across_requests` | Verify rolling summary persistence across multiple requests. |

### `test_memory_summarizer.py`

*Unit · issue #197 · 5 tests*

Offline tests for the real memory summarization adapter.

| Test | Behaviour it protects |
| --- | --- |
| `test_summarizer_uses_conversation_facts` | Verify that real conversation data reaches the model adapter. |
| `test_summarizer_uses_existing_memory` | Verify that prior memory is included in the next summary request. |
| `test_empty_batch_does_not_call_model` | An empty batch should preserve memory without model usage. |
| `test_primary_failure_falls_back_to_the_next_model` | A primary model error should let the next Groq model produce the memory. |
| `test_overlong_summary_is_returned_not_rejected` | An overlong summary is capped by session_memory, not discarded here. |

### `test_memory_validation.py`

*Unit · issue #197 · 13 tests*

Tests for validating conversation memory inputs.

| Test | Behaviour it protects |
| --- | --- |
| `test_invalid_messages_are_removed` | Invalid messages are removed. |
| `test_non_string_content_is_kept_as_the_prompt_keeps_it` | Non string content is kept as the prompt keeps it. |
| `test_memory_and_prompt_normalizers_agree` | Both normalizers must keep the same messages, in the same order. |
| `test_long_messages_are_truncated` | Long messages are truncated. |
| `test_old_messages_are_not_discarded` | Old messages are not discarded. |
| `test_oversized_transcript_is_rejected` | Oversized transcript is rejected. |
| `test_session_memory_processes_normalized_history` | Verify invalid roles are excluded before summarization. |

> 7 test functions expand to 13 cases through parametrisation.

### `test_model_fallback.py`

*Unit · issue #193 · 96 tests*

Unit contract for the shared model fallback chain (issue #193).

| Test | Behaviour it protects |
| --- | --- |
| `test_checked_in_chain_is_groq_production_models_only` | No Gemini and no Groq Preview models for now (#277). |
| `test_a_groq_only_routing_configuration_loads` | A groq only routing configuration loads. |
| `test_gpt_oss_targets_request_low_reasoning_effort` | Gpt oss targets request low reasoning effort. |
| `test_primary_success_stops_the_chain` | Primary success stops the chain. |
| `test_primary_failure_tries_the_next_groq_model` | Primary failure tries the next groq model. |
| `test_all_groq_models_failing_reaches_gemini` | All groq models failing reaches gemini. |
| `test_empty_or_invalid_result_advances_the_chain` | Empty or invalid result advances the chain. |
| `test_every_target_is_attempted_once_in_configured_order` | Every target is attempted once in configured order. |
| `test_total_failure_raises_a_clear_error` | Total failure raises a clear error. |
| `test_warning_names_the_failed_model_and_reason` | Warning names the failed model and reason. |
| `test_an_invalid_routing_configuration_is_refused` | A bad model_routing.json fails the cold start, not a request later. |
| `test_a_missing_routing_configuration_is_refused` | A missing routing configuration is refused. |
| `test_a_duplicate_target_in_a_supplied_chain_is_tried_once` | The one-attempt-per-model bound also holds for a caller's own chain. |
| `test_a_validator_that_raises_advances_the_chain` | A result that crashes validation is a failed attempt, not an outage. |
| `test_groq_error_classification` | Groq error classification. |
| `test_groq_connection_errors` | Groq connection errors. |
| `test_google_client_error_classification` | Google client error classification. |
| `test_google_server_error_classification` | Google server error classification. |
| `test_langchain_google_error_classification` | Langchain google error classification. |
| `test_langchain_google_server_error_classification` | Langchain google server error classification. |
| `test_langchain_wrapped_error` | Langchain wrapped error. |
| `test_unknown_error` | Unknown error. |
| `test_model_failover_warning_has_correct_error_class` | Model failover warning has correct error class. |
| `test_all_failover_warnings_have_error_class` | All failover warnings have error class. |
| `test_a_chain_where_every_usable_model_is_busy_raises_busy` | A chain where every usable model is busy raises busy. |
| `test_a_chain_that_is_not_only_busy_stays_a_plain_failure` | A chain that is not only busy stays a plain failure. |
| `test_a_validator_that_raises_means_a_model_answered_so_not_busy` | A validator that raises means a model answered so not busy. |
| `test_busy_uses_the_soonest_retry_after_from_the_provider` | Busy uses the soonest retry after from the provider. |
| `test_busy_caps_a_long_retry_after` | Busy caps a long retry after. |
| `test_busy_reads_retry_after_through_a_wrapped_error` | Busy reads retry after through a wrapped error. |
| `test_cold_start_has_no_cooldowns_and_tries_every_model` | Cold start has no cooldowns and tries every model. |
| `test_a_rate_limited_model_is_skipped_on_the_next_request` | A rate limited model is skipped on the next request. |
| `test_a_model_is_tried_again_once_its_retry_after_has_passed` | A model is tried again once its retry after has passed. |
| `test_cooldown_uses_the_full_retry_after_not_the_60s_cap` | Cooldown uses the full retry after not the 60s cap. |
| `test_a_429_without_retry_after_cools_down_for_the_default` | A 429 without retry after cools down for the default. |
| `test_every_model_cooling_down_is_busy_without_calling_any` | Every model cooling down is busy without calling any. |
| `test_busy_response_hint_is_still_capped_while_the_skip_is_not` | Busy response hint is still capped while the skip is not. |
| `test_a_cooling_model_plus_a_real_failure_is_not_busy` | A cooling model plus a real failure is not busy. |
| `test_timeouts_are_not_cooled_down` | Timeouts are not cooled down. |
| `test_skipped_busy_model_is_logged_with_its_own_reason` | Skipped busy model is logged with its own reason. |
| `test_a_later_shorter_retry_after_does_not_shorten_the_cooldown` | A later shorter retry after does not shorten the cooldown. |
| `test_more_organizations_starts_on_120b_then_falls_back_to_20b` | More organizations starts on 120b then falls back to 20b. |
| `test_other_services_keep_starting_on_20b` | Other services keep starting on 20b. |
| `test_every_known_service_has_its_order_in_config` | Every known service has its order in config. |
| `test_an_operation_is_looked_up_by_the_part_before_the_first_dot` | An operation is looked up by the part before the first dot. |
| `test_an_unlisted_service_uses_the_default_chain` | An unlisted service uses the default chain. |
| `test_a_callers_own_targets_win_over_config` | A callers own targets win over config. |
| `test_models_a_service_does_not_list_stay_as_fallbacks` | Models a service does not list stay as fallbacks. |
| `test_a_config_without_service_order_still_loads` | A config without service order still loads. |
| `test_a_service_order_loads_in_the_order_given` | A service order loads in the order given. |
| `test_an_invalid_service_order_is_refused` | An invalid service order is refused. |

> 51 test functions expand to 96 cases through parametrisation.

### `test_navbar_search.py`

*Integration · issue #273 · 72 tests*

The navbar search (#273): roles from the login, what each role sees, IDs, fallback flags and the Lambda route. Uses an in-memory store; no database.

| Test | Behaviour it protects |
| --- | --- |
| `test_groups_in_any_format_api_gateway_sends` | Groups in any format api gateway sends. |
| `test_the_highest_group_wins_and_no_group_means_beneficiary` | The highest group wins and no group means beneficiary. |
| `test_caller_from_verified_claims` | Caller from verified claims. |
| `test_an_unverified_email_is_not_used_to_find_the_callers_records` | An unverified email is not used to find the callers records. |
| `test_text_outside_2_to_200_characters_is_refused` | Text outside 2 to 200 characters is refused. |
| `test_an_unknown_mode_is_refused` | An unknown mode is refused. |
| `test_suggest_mode_asks_for_three_results_per_type` | Suggest mode asks for three results per type. |
| `test_results_mode_asks_for_twenty` | Results mode asks for twenty. |
| `test_crisis_words_put_the_card_on_top_and_the_search_still_runs` | Crisis words put the card on top and the search still runs. |
| `test_no_crisis_card_for_ordinary_text` | No crisis card for ordinary text. |
| `test_a_full_request_id_the_role_can_see_opens_it` | A full request id the role can see opens it. |
| `test_a_full_request_id_the_role_cannot_see_is_not_found` | A full request id the role cannot see is not found. |
| `test_a_volunteer_opens_another_volunteers_public_profile` | A volunteer opens another volunteers public profile. |
| `test_a_partial_id_matches_only_inside_the_roles_scope` | A partial id matches only inside the roles scope. |
| `test_partial_ids_are_rate_limited_per_caller` | Partial ids are rate limited per caller. |
| `test_a_beneficiary_sees_requests_only` | A beneficiary sees requests only. |
| `test_a_beneficiary_sees_their_own_in_full_and_others_open_as_a_summary` | A beneficiary sees their own in full and others open as a summary. |
| `test_a_volunteer_also_sees_the_requests_they_manage_in_full` | A volunteer also sees the requests they manage in full. |
| `test_deleted_requests_never_show` | Deleted requests never show. |
| `test_statuses_go_by_the_databases_names_not_by_number` | The Request service counts from 1 where the database repo counts from 0. |
| `test_a_request_whose_status_has_no_name_stays_hidden` | A request whose status has no name stays hidden. |
| `test_help_requests_are_left_out_when_the_status_names_cannot_be_read` | Help requests are left out when the status names cannot be read. |
| `test_stewards_and_above_see_every_request_in_full` | Stewards and above see every request in full. |
| `test_a_volunteer_finds_other_volunteers_public_profiles_without_contact_details` | A volunteer finds other volunteers public profiles without contact details. |
| `test_a_steward_finds_volunteers_only` | A steward finds volunteers only. |
| `test_an_admin_finds_all_users` | An admin finds all users. |
| `test_organizations_for_every_role_but_beneficiary` | Organizations for every role but beneficiary. |
| `test_raw_database_fields_never_reach_the_response` | Raw database fields never reach the response. |
| `test_the_designs_worked_example_ranks_90_then_70` | The designs worked example ranks 90 then 70. |
| `test_a_question_flags_the_fallback` | A question flags the fallback. |
| `test_a_low_score_flags_the_fallback` | A low score flags the fallback. |
| `test_a_good_match_needs_no_fallback` | A good match needs no fallback. |
| `test_the_search_still_answers_when_the_database_is_down` | The search still answers when the database is down. |
| `test_a_slow_result_type_is_left_out` | A slow result type is left out. |
| `test_the_search_text_is_never_logged` | The search text is never logged. |
| `test_the_handler_answers_200_with_proxy_shape` | The handler answers 200 with proxy shape. |
| `test_the_token_is_read_from_the_authorization_header` | The token is read from the authorization header. |
| `test_the_handler_refuses_a_call_without_a_login` | The handler refuses a call without a login. |
| `test_a_token_that_fails_the_check_gets_401` | A token that fails the check gets 401. |
| `test_claims_written_into_the_event_are_ignored` | Through a non-proxy method the caller writes the whole event, requestContext included. |
| `test_a_forged_event_through_the_router_gets_nothing` | The passthrough shape, where the caller's JSON is the event. |
| `test_search_is_unavailable_until_the_sign_in_check_is_set_up` | Search is unavailable until the sign in check is set up. |
| `test_unreachable_sign_in_keys_give_503` | Unreachable sign in keys give 503. |
| `test_the_sign_in_check_is_built_once_from_the_functions_settings` | The sign in check is built once from the functions settings. |
| `test_the_handler_answers_400_for_bad_text` | The handler answers 400 for bad text. |
| `test_the_handler_reads_a_json_body_too` | The handler reads a json body too. |
| `test_the_handler_hides_unexpected_errors` | The handler hides unexpected errors. |
| `test_the_router_sends_navbar_search_to_its_handler` | The router sends navbar search to its handler. |
| `test_the_router_keeps_the_proxy_shape_when_routing_fails` | The router keeps the proxy shape when routing fails. |

> 49 test functions expand to 72 cases through parametrisation.

### `test_navbar_search_eval_set.py`

*Dataset · issue #273 · 92 tests*

The navbar search eval set itself (issue #273).

| Test | Behaviour it protects |
| --- | --- |
| `test_meta_lists_exactly_the_web_apps_languages` | Meta lists exactly the web apps languages. |
| `test_every_case_file_on_disk_is_listed_in_meta` | Every case file on disk is listed in meta. |
| `test_each_file_declares_its_own_language` | Each file declares its own language. |
| `test_every_case_sits_in_its_languages_file` | Every case sits in its languages file. |
| `test_every_accepted_id_is_a_real_category` | Every accepted id is a real category. |
| `test_no_case_expects_the_general_category` | No case expects the general category. |
| `test_accept_sets_have_no_duplicates` | Accept sets have no duplicates. |
| `test_every_leaf_category_is_the_answer_to_at_least_one_english_case` | A category nobody can reach in the set is a category the synonyms file is untested on. |
| `test_every_language_reaches_all_six_top_level_groups` | Every language reaches all six top level groups. |
| `test_english_has_the_full_set` | English has the full set. |
| `test_every_other_language_carries_the_core_searches` | Every other language carries the core searches. |
| `test_every_language_has_a_crisis_case` | Every language has a crisis case. |
| `test_non_english_trait_matches_the_language` | Non english trait matches the language. |
| `test_romanized_cases_are_tagged_latn` | Romanized cases are tagged latn. |
| `test_language_tags_are_known` | Language tags are known. |
| `test_native_review_is_tracked_for_every_other_language` | Native review is tracked for every other language. |
| `test_crisis_review_is_tracked` | Crisis review is tracked. |
| `test_roles_block_lists_exactly_the_five_roles` | Roles block lists exactly the five roles. |
| `test_access_levels_run_one_to_five` | Access levels run one to five. |
| `test_beneficiaries_get_no_people_or_organizations` | Beneficiaries get no people or organizations. |
| `test_every_case_has_a_known_role` | Every case has a known role. |
| `test_every_role_has_cases` | Every role has cases. |
| `test_people_and_org_searches_come_from_roles_that_can_see_them` | People and org searches come from roles that can see them. |
| `test_case_ids_are_unique` | Case ids are unique. |
| `test_role_and_query_pairs_are_unique` | Compared as typed: " a " and "a" are different inputs on purpose. |
| `test_every_trait_used_is_declared` | Every trait used is declared. |
| `test_each_required_trait_is_represented` | Each required trait is represented. |
| `test_ambiguous_cases_accept_more_than_one_category` | Ambiguous cases accept more than one category. |
| `test_unambiguous_scored_cases_accept_exactly_one` | Unambiguous scored cases accept exactly one. |
| `test_cases_that_need_a_reason_carry_a_note` | Cases that need a reason carry a note. |
| `test_no_match_cases_expect_no_category` | No match cases expect no category. |
| `test_crisis_cases_show_the_card_and_skip_category_scoring` | Crisis cases show the card and skip category scoring. |
| `test_only_crisis_cases_show_the_card` | Only crisis cases show the card. |
| `test_lookalikes_are_not_crisis_cases` | Lookalikes are not crisis cases. |
| `test_question_flag_follows_the_designs_rule` | Ends with '?', or for English, starts with a question word. |
| `test_length_check_runs_after_cleaning` | Length check runs after cleaning. |
| `test_length_edge_cases_sit_on_or_just_past_a_limit` | Length edge cases sit on or just past a limit. |
| `test_id_token_follows_the_designs_formats` | Id token follows the designs formats. |
| `test_full_id_cases_skip_category_scoring` | Full id cases skip category scoring. |
| `test_a_beneficiary_never_finds_a_sid` | Beneficiaries get no people in search, so every SID is not found. |

> 40 test functions expand to 92 cases through parametrisation.

### `test_normalize_apigateway_access_logs.py`

*- · issue #260 · 32 tests*

Hermetic REST/HTTP API Gateway access-log adapter tests for #260.

| Test | Behaviour it protects |
| --- | --- |
| `test_rest_access_log_has_only_whitelisted_output` | Rest access log has only whitelisted output. |
| `test_http_api_route_key_used` | Http api route key used. |
| `test_unknown_route_rejected_instead_of_dropping_request` | Unknown route rejected instead of dropping request. |
| `test_default_route_rejected_when_service_cannot_be_identified` | Default route rejected when service cannot be identified. |
| `test_malformed_epoch_rejected` | Malformed epoch rejected. |
| `test_http_429_requires_reviewed_origin` | Http 429 requires reviewed origin. |
| `test_route_map_rejects_default_endpoint` | Route map rejects default endpoint. |
| `test_normalizer_and_weekly_report_end_to_end` | Normalizer and weekly report end to end. |
| `test_fail_does_not_write_partial_output` | Fail does not write partial output. |
| `test_placeholder_extended_id_falls_back_to_request_id` | Placeholder extended id falls back to request id. |
| `test_missing_usable_request_id_fails_closed` | Missing usable request id fails closed. |
| `test_non_string_extended_id_is_a_validation_error` | Non string extended id is a validation error. |
| `test_two_apis_do_not_collapse_into_one_request` | Two apis do not collapse into one request. |
| `test_placeholder_ids_do_not_collapse_distinct_requests` | Placeholder ids do not collapse distinct requests. |
| `test_normalizer_cannot_overwrite_input_or_route_map` | Normalizer cannot overwrite input or route map. |
| `test_normalize_jsonl_direct_call_rejects_input_alias` | Normalize jsonl direct call rejects input alias. |

> 16 test functions expand to 32 cases through parametrisation.

### `test_org_search_cache.py`

*- · issue #277 · 53 tests*

Unit tests for More Organizations result caching (#277).

| Test | Behaviour it protects |
| --- | --- |
| `test_cache_miss` | Cache miss. |
| `test_cache_stores_result` | Cache stores result. |
| `test_cache_before_expiration` | Cache before expiration. |
| `test_cache_expires_at_ttl_boundary` | Cache expires at ttl boundary. |
| `test_read_does_not_extend_ttl` | Read does not extend ttl. |
| `test_cache_evicts_least_recently_used` | Cache evicts least recently used. |
| `test_cache_overwrites_existing_result` | Cache overwrites existing result. |
| `test_clear_removes_entries` | Clear removes entries. |
| `test_mutating_original_does_not_change_cache` | Mutating original does not change cache. |
| `test_mutating_cached_result_does_not_change_storage` | Mutating cached result does not change storage. |
| `test_invalid_results_are_not_cached` | Invalid results are not cached. |
| `test_non_serializable_result_is_not_cached` | Non serializable result is not cached. |
| `test_nonfinite_rating_is_not_cached` | Nonfinite rating is not cached. |
| `test_oversized_result_is_not_cached` | Oversized result is not cached. |
| `test_key_is_deterministic` | Key is deterministic. |
| `test_key_is_sha256` | Key is sha256. |
| `test_changed_input_changes_cache_key` | Changed input changes cache key. |
| `test_key_rejects_invalid_required_inputs` | Key rejects invalid required inputs. |
| `test_key_does_not_expose_raw_inputs` | Key does not expose raw inputs. |
| `test_key_supports_unicode` | Key supports unicode. |
| `test_optional_category_changes_key` | Optional category changes key. |

> 21 test functions expand to 53 cases through parametrisation.

### `test_org_search_cache_integration.py`

*- · issue #277 · 16 tests*

Handler integration tests for More Organizations caching (#277).

| Test | Behaviour it protects |
| --- | --- |
| `test_repeated_verified_search_uses_cache` | Repeated verified search uses cache. |
| `test_different_callers_do_not_share_cache` | Different callers do not share cache. |
| `test_changed_inputs_bypass_existing_entry` | Changed inputs bypass existing entry. |
| `test_unverified_requests_use_shared_cache` | Unverified requests use shared cache. |
| `test_unverified_caller_cannot_reuse_verified_entry` | Unverified caller cannot reuse verified entry. |
| `test_busy_response_is_not_cached` | Busy response is not cached. |
| `test_provider_failure_is_not_cached` | Provider failure is not cached. |
| `test_empty_result_is_not_cached` | Empty result is not cached. |
| `test_cache_lookup_failure_does_not_break_search` | Cache lookup failure does not break search. |
| `test_cache_storage_failure_does_not_break_search` | Cache storage failure does not break search. |
| `test_missing_description_is_rejected_before_cache_lookup` | Missing description is rejected before cache lookup. |
| `test_identity_verification_failure_bypasses_cache` | Identity verification failure bypasses cache. |

> 12 test functions expand to 16 cases through parametrisation.

### `test_org_search_contract.py`

*Contract · issue #170 · 25 tests*

Tests for More Organizations / the Organizations tab - issue #170.

| Test | Behaviour it protects |
| --- | --- |
| `test_body_stays_an_object_with_an_organizations_list` | Body stays an object with an organizations list. |
| `test_every_column_the_aggregator_selects_is_present_on_every_row` | Every column the aggregator selects is present on every row. |
| `test_every_column_the_organizations_tab_renders_is_present` | Every column the organizations tab renders is present. |
| `test_a_row_missing_fields_from_the_model_is_still_complete` | The model does not always return every key. The aggregator builds a DataFrame from these rows, so a ragged row becomes NaN columns in a different repository. |
| `test_direct_invoke_and_api_gateway_envelopes_agree` | Direct invoke and api gateway envelopes agree. |
| `test_charity_navigator_style_score_is_converted_to_the_five_point_scale` | Charity navigator style score is converted to the five point scale. |
| `test_rating_is_always_a_float_in_range` | Rating is always a float in range. |
| `test_rating_keeps_one_decimal_place` | Rating keeps one decimal place. |
| `test_size_is_one_of_the_three_values_or_empty` | Size is one of the three values or empty. |
| `test_org_type_is_normalised_to_nonprofit_or_for_profit` | Org type is normalised to nonprofit or for profit. |
| `test_a_bad_rating_from_the_model_does_not_reach_the_sortable_column` | A bad rating from the model does not reach the sortable column. |
| `test_missing_location_falls_back_to_the_requested_location` | Missing location falls back to the requested location. |
| `test_causes_is_seeded_from_the_category_when_the_model_omits_it` | Causes is seeded from the category when the model omits it. |
| `test_search_orgs_targets_are_120b_then_20b` | Search orgs targets are 120b then 20b. |
| `test_second_model_serves_when_first_model_fails` | Second model serves when first model fails. |
| `test_first_model_is_used_alone_when_it_succeeds` | First model is used alone when it succeeds. |
| `test_empty_result_falls_through_to_second_model` | Empty result falls through to second model. |
| `test_unavailable_first_model_does_not_prevent_fallback` | Unavailable first model does not prevent fallback. |
| `test_every_model_failing_raises_instead_of_returning_empty_success` | Every model failing raises instead of returning empty success. |
| `test_total_provider_failure_is_a_502_with_a_code_and_a_list` | Total provider failure is a 502 with a code and a list. |
| `test_description_is_required` | Description is required. |
| `test_missing_location_defaults_and_missing_subject_is_tolerated` | Missing location defaults and missing subject is tolerated. |
| `test_category_is_passed_through_to_the_search` | Category is passed through to the search. |
| `test_unified_router_reaches_search_orgs` | Unified router reaches search orgs. |
| `test_repeated_aggregator_search_invokes_model_once` | Repeated aggregator requests reuse the result without authentication. |

### `test_prompt_brand_name.py`

*- · issue #258 · 1 tests*

Prompt brand name.

| Test | Behaviour it protects |
| --- | --- |
| `test_prompts_use_correct_organization_name` | Prompts use correct organization name. |

### `test_prompt_config.py`

*- · issue #160 · 11 tests*

Prompt config.

| Test | Behaviour it protects |
| --- | --- |
| `test_category_prompt_count` | Ensure all 37 existing prompts are preserved. |
| `test_general_fallback_exists` | Ensure the default fallback prompt is available. |
| `test_category_prompt_keys_match` | Ensure both dictionaries support the same categories. |
| `test_category_prompt_formatting` | Ensure blank lines surround the base instruction. |
| `test_category_prompt_indentation` | Ensure prompt strings contain no unintended indentation. |
| `test_standard_prompt_import_consistency` | Ensure the standard prompt module uses the config. |
| `test_no_hallucination_prompt_import_consistency` | Ensure the no-hallucination module uses the config. |

> 7 test functions expand to 11 cases through parametrisation.

### `test_prompt_emergency_numbers.py`

*Unit · issue #258 · 17 tests*

No answer prompt may name an emergency number - issue #258, Task A.

| Test | Behaviour it protects |
| --- | --- |
| `test_detector_catches_the_numbers_the_prompts_used_to_carry` | Prove the check bites: the old wording must be flagged. |
| `test_detector_ignores_list_markers_limits_and_percentages` | Detector ignores list markers limits and percentages. |
| `test_dataset_numbers_are_loaded` | Dataset numbers are loaded. |
| `test_no_prompt_names_an_emergency_number` | No prompt names an emergency number. |
| `test_no_prompt_contains_any_phone_like_number` | No prompt contains any phone like number. |
| `test_every_category_is_rendered_on_both_paths` | Every category is rendered on both paths. |
| `test_no_category_template_names_an_emergency_number` | No category template names an emergency number. |
| `test_urgent_prompts_point_to_emergency_contacts` | Urgent prompts point to emergency contacts. |
| `test_urgent_categories_exist` | Urgent categories exist. |

> 9 test functions expand to 17 cases through parametrisation.

### `test_prompt_prefix.py`

*Unit · issue #277 · 3 tests*

Issue #277 (prompt caching): Groq caches the matching start of a prompt, and cached tokens don't count toward the rate limit. That only helps if the fixed text comes first and the user's text comes last, so two requests share the longest possible prefix. These tests pin that order for More Organizations.

| Test | Behaviour it protects |
| --- | --- |
| `test_org_system_message_is_the_same_for_every_location` | Org system message is the same for every location. |
| `test_org_request_is_at_the_end_of_the_user_message` | Org request is at the end of the user message. |
| `test_org_requests_share_everything_before_the_subject` | Org requests share everything before the subject. |

### `test_provider_key_settings.py`

*Unit · issue #252 · 3 tests*

Provider key names come from settings, so the test function can use its own key (#252).

| Test | Behaviour it protects |
| --- | --- |
| `test_the_deployed_functions_keep_the_default_names` | The deployed functions keep the default names. |
| `test_the_test_function_asks_only_for_its_own_groq_key` | The function asks only for its own groq key. |
| `test_no_names_means_no_request_and_no_keys` | No names means no request and no keys. |

### `test_question_words.py`

*- · issue #273 · 37 tests*

Question words per language for the navbar search's fallback rule (#273, step 9).

| Test | Behaviour it protects |
| --- | --- |
| `test_only_saayams_languages_are_listed` | Only saayams languages are listed. |
| `test_each_language_has_words_and_no_duplicates` | Each language has words and no duplicates. |
| `test_native_review_needs_a_reviewer` | Native review needs a reviewer. |
| `test_english_matches_the_eval_sets_rule` | The eval set keeps its own copy of the English list; the two must agree. |
| `test_no_question_word_appears_in_a_category_term` | Otherwise a plain category search would turn on the fallback. |
| `test_questions` | Questions. |
| `test_not_questions` | Not questions. |
| `test_the_file_is_read_once` | The file is read once. |

> 8 test functions expand to 37 cases through parametrisation.

### `test_request_db_schema.py`

*Unit · issue #169 · 56 tests*

The SQL this service runs must match the live database - issue #169.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_help_request_table_is_plural` | `request` was renamed to `requests` in the live database on 2026-08-17. |
| `test_the_joined_tables_keep_their_singular_names` | Only the request table was in the rename set. |
| `test_the_query_reads_no_table_that_is_not_declared_here` | The complete list of another team's tables that we depend on. |
| `test_the_request_row_is_looked_up_by_its_current_owner_columns` | `req_user_id` became `creator_id`, and this is the test that caught it. |
| `test_the_owner_predicate_is_never_dropped` | The only thing between a caller and somebody else's help request. |
| `test_a_request_is_read_by_its_id_alone_only_when_asked_to` | `any_owner` is for a Steward or above, whose login the handler checked. |
| `test_parameters_are_ordered_the_way_the_statement_names_them` | req_id first, then the user id once per owner column. |
| `test_the_table_name_can_be_corrected_without_a_release` | The DDL repository lags the live database, so this has to be operable. |
| `test_a_renamed_table_is_a_schema_mismatch_and_not_an_outage` | The distinction that would have caught this in a day instead of thirteen. |
| `test_a_renamed_column_is_also_a_schema_mismatch` | The announced `req_user_id -> creator_id` rename must land in this branch. |
| `test_a_database_that_is_down_is_still_a_retryable_outage` | The new branch must not swallow the case it was split out of. |
| `test_the_connection_is_released_when_the_statement_fails` | A mismatch fires on every single call, so a leak here exhausts the pool. |
| `test_the_live_layout_is_discovered_and_used` | The post-database#224 database: plural table, creator_id, beneficiary_id. |
| `test_any_owner_sends_only_the_request_id` | It is keyword-only, so it can't be switched on by a stray argument. |
| `test_a_rolled_back_database_still_works` | The exact failure of 2026-08-17 and database#224, in reverse. |
| `test_the_plural_table_wins_when_a_migration_leaves_both` | A rename done by hand can leave a backup of the old table behind. |
| `test_a_column_we_do_not_need_disappearing_costs_only_that_column` | `iscalamity` or `req_loc` going away must not fail the whole statement. |
| `test_losing_the_additional_info_tables_drops_the_join_not_the_answer` | Enrichment is enrichment. The request row alone still answers. |
| `test_no_request_table_at_all_is_a_schema_mismatch` | Neither name present: this is our statement being wrong, not an outage. |
| `test_a_table_with_no_owner_column_is_refused_rather_than_widened` | Never trade authorization for availability. |
| `test_losing_the_text_the_answer_is_built_from_is_a_schema_mismatch` | Without req_subj/req_desc there is nothing to answer, so say so. |
| `test_a_mismatch_is_not_cached_so_the_next_container_looks_again` | The database team applies DDL by hand; a mismatch is often minutes old. |
| `test_introspection_that_is_not_permitted_falls_back_to_the_known_names` | Our database grants are managed by another team. |
| `test_introspection_can_be_switched_off_without_a_release` | Introspection can be switched off without a release. |
| `test_the_resolved_schema_is_cached_for_the_life_of_the_container` | One introspection per cold start, not one per invocation. |
| `test_two_regions_do_not_share_one_resolved_layout` | Virginia is migrated; Ireland may not be. The cache is keyed by schema. |
| `test_an_operator_can_pin_the_table_during_an_incident` | The pin wins over both candidates - but it is looked up like them. |
| `test_a_pin_naming_a_table_that_is_not_there_degrades_to_what_is` | A pin set during an incident and forgotten must not become the next one. |
| `test_a_name_that_is_not_an_identifier_never_reaches_the_statement` | Table and column names cannot be bound as parameters, so they are checked. |
| `test_an_operator_can_pin_the_owner_columns` | Useful if the two ids ever stop meaning what we think they mean. |
| `test_a_stale_pin_degrades_to_what_exists_rather_than_breaking` | A pin set during an incident and forgotten must not become the next one. |
| `test_the_connection_is_released_after_a_successful_read` | The connection is released after a successful read. |
| `test_the_connection_is_released_when_introspection_refuses` | A mismatch fires on every call, so a leak here exhausts the pool. |
| `test_repeated_join_rows_are_grouped_into_one_entry_per_question` | The join repeats the request row once per answer; the caller wants one. |
| `test_a_request_with_no_additional_info_still_returns_the_row` | LEFT JOIN gives one row with every metadata column NULL. |
| `test_a_question_that_was_asked_but_not_answered_carries_no_answers` | Both answer columns NULL means the beneficiary skipped the field. |
| `test_the_list_answer_wins_over_the_free_text_column` | A list-backed field stores its label in list_item_metadata, not field_value. |
| `test_submission_date_is_stringified_and_a_missing_one_stays_none` | It is a timestamp on the way out of psycopg2 and JSON on the way to a client. |
| `test_introspection_reads_tuple_rows_as_well_as_dict_rows` | The cursor factory is the caller's choice, not this function's business. |
| `test_a_request_that_is_not_there_is_not_found_and_not_an_outage` | Zero rows after a healthy introspection means exactly one thing. |
| `test_the_aws_region_follows_the_saayam_region` | The aws region follows the saayam region. |
| `test_an_explicit_aws_region_wins` | An explicit aws region wins. |
| `test_db_settings_are_read_from_the_region_and_role_parameter` | Db settings are read from the region and role parameter. |
| `test_an_already_decoded_parameter_is_accepted` | An already decoded parameter is accepted. |
| `test_an_ssm_failure_says_what_to_fix` | An ssm failure says what to fix. |
| `test_an_empty_parameter_is_refused` | An empty parameter is refused. |
| `test_connection_fills_missing_settings_from_db_environment_variables` | Connection fills missing settings from db environment variables. |

> 47 test functions expand to 56 cases through parametrisation.

### `test_response_contract.py`

*Contract · issue #146, #169, #170 · 12 tests*

Pin the response contract the deployed web client depends on.

| Test | Behaviour it protects |
| --- | --- |
| `test_response_body_stays_an_object` | Response body stays an object. |
| `test_busy_response_shape_is_pinned` | #277: one busy shape for every service; the web client checks body.code. |
| `test_busy_response_falls_back_to_the_default_wait_and_keeps_extra_fields` | Busy response falls back to the default wait and keeps extra fields. |
| `test_predict_returns_ranked_objects_under_categories` | Predict returns ranked objects under categories. |
| `test_subject_is_readable_at_body_subject` | Subject is readable at body subject. |
| `test_emergency_uses_the_proxy_contract_instead` | Emergency Contacts is the one endpoint on PROXY integration. |
| `test_emergency_returns_indian_numbers_not_us_ones` | Emergency returns indian numbers not us ones. |
| `test_emergency_error_bodies_use_the_proxy_shape_too` | A proxy method rejects an object body, and the caller sees a bare 502. |
| `test_emergency_errors_through_the_router_use_the_proxy_shape` | Emergency errors through the router use the proxy shape. |
| `test_a_malformed_body_does_not_break_an_emergency_lookup` | The query string alone is enough; a stray body must not cause a 500. |
| `test_error_bodies_are_objects_too` | Error bodies are objects too. |
| `test_router_error_path_keeps_the_proxy_envelope` | The router can fail before the handler is ever reached. |

### `test_router.py`

*Integration · issue #171 · 36 tests*

Router-level regression tests - issue #171.

| Test | Behaviour it protects |
| --- | --- |
| `test_service_in_body_reaches_its_handler` | Service in body reaches its handler. |
| `test_service_in_query_string_reaches_its_handler` | Service in query string reaches its handler. |
| `test_service_name_is_case_and_whitespace_insensitive` | Service name is case and whitespace insensitive. |
| `test_query_string_wins_over_body` | An explicit query parameter is the more specific instruction. |
| `test_absent_service_defaults_to_predict_category` | Back-compat: the original single-service deployment had no `service`. |
| `test_unknown_service_returns_the_documented_shape` | Unknown service returns the documented shape. |
| `test_a_body_that_is_not_an_object_never_500s` | A malformed body is a client error, not a server error. |
| `test_malformed_body_is_reported_as_400` | Malformed body is reported as 400. |
| `test_malformed_body_still_routes_when_the_query_string_named_the_service` | The body is not the router's problem once the service is known. |
| `test_an_empty_event_does_not_crash` | An empty event does not crash. |
| `test_non_proxy_services_keep_an_object_body` | The mirror image: these clients read response.body.<field>. |
| `test_a_handler_raising_does_not_leak_internals` | An unexpected error must not put a stack trace or a key in the body. |
| `test_every_advertised_service_has_a_handler` | The router's error message lists the services it supports. |
| `test_emergency_routed_by_query_string_resolves_the_country` | `?service=emergency_contacts&country=IN` answers with India's numbers. |
| `test_emergency_routed_by_body_resolves_the_country` | Emergency routed by body resolves the country. |
| `test_routed_emergency_can_still_ask_for_one_service` | Routing in the query string leaves the body free to name the service. |

> 16 test functions expand to 36 cases through parametrisation.

### `test_search_categories.py`

*Dataset · issue #273 · 51 tests*

Help categories from navbar search text (#273, design step 5), scored against Kashish's eval set in docs/metrics/navbar_search_eval/.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_eval_set_is_loaded` | The eval set is loaded. |
| `test_only_the_known_synonyms_gaps_miss` | Only the known synonyms gaps miss. |
| `test_every_scored_case_in_each_other_language_lands` | Every scored case in each other language lands. |
| `test_a_festival_name_does_not_outrank_the_help_asked_for` | A festival listed on its own would score in full in any text that names it. |
| `test_question_detection_matches_every_label` | Question detection matches every label. |
| `test_the_designs_worked_example` | The designs worked example. |
| `test_tie_rules` | Tie rules. |
| `test_no_category_for_text_that_names_none` | No category for text that names none. |
| `test_every_category_returned_exists_and_general_is_never_returned` | Every category returned exists and general is never returned. |
| `test_scores_are_in_range_and_ordered` | Scores are in range and ordered. |
| `test_the_same_text_always_gives_the_same_plan` | The same text always gives the same plan. |
| `test_curated_spelling_fixes_always_apply` | Curated spelling fixes always apply. |
| `test_a_typo_one_edit_from_a_term_word_is_guessed` | A typo one edit from a term word is guessed. |
| `test_words_that_are_not_guessed` | Words that are not guessed. |
| `test_typos_are_guessed_only_when_the_text_as_typed_names_no_category` | Typos are guessed only when the text as typed names no category. |
| `test_light_stemming` | Light stemming. |
| `test_questions` | Questions. |
| `test_the_synonyms_are_read_on_first_use_not_at_import` | The synonyms are read on first use not at import. |

> 18 test functions expand to 51 cases through parametrisation.

### `test_search_ranking.py`

*Unit · issue #273 · 54 tests*

Ranking and the reason on each navbar search result (issue #273, step 7).

| Test | Behaviour it protects |
| --- | --- |
| `test_design_worked_example` | A Volunteer types "donat winter cloths" (Saayam Search Design). |

> 1 test functions expand to 54 cases through parametrisation.

### `test_search_service.py`

*Unit · issue #273 · 33 tests*

Query cleanup and the parallel result fetch for navbar search (issue #273).

| Test | Behaviour it protects |
| --- | --- |

> 0 test functions expand to 33 cases through parametrisation.

### `test_search_store.py`

*Unit · issue #273 · 39 tests*

The navbar search's database reads (#273), against a fake connection.

| Test | Behaviour it protects |
| --- | --- |
| `test_each_connection_is_read_only_with_a_statement_timeout_and_the_schema` | Each connection is read only with a statement timeout and the schema. |
| `test_an_unsafe_schema_name_is_refused` | An unsafe schema name is refused. |
| `test_the_schema_comes_from_the_same_setting_as_generate_answer` | The schema comes from the same setting as generate answer. |
| `test_a_connection_whose_setup_failed_is_closed` | A connection whose setup failed is closed. |
| `test_the_three_result_types_call_the_database_teams_functions` | The three result types call the database teams functions. |
| `test_every_statement_is_a_parameterised_read` | Every statement is a parameterised read. |
| `test_the_live_names_are_used_when_the_database_has_them` | The live names are used when the database has them. |
| `test_the_old_names_are_used_when_the_database_still_has_those` | The old names are used when the database still has those. |
| `test_the_names_are_read_once_per_container` | The names are read once per container. |
| `test_the_live_names_are_the_fallback_when_the_database_cannot_be_asked` | The live names are the fallback when the database cannot be asked. |
| `test_a_request_table_pinned_for_generate_answer_is_pinned_here_too` | A request table pinned for generate answer is pinned here too. |
| `test_turning_the_lookup_off_for_generate_answer_turns_it_off_here_too` | Turning the lookup off for generate answer turns it off here too. |
| `test_a_database_without_a_request_table_still_searches_the_rest` | A database without a request table still searches the rest. |
| `test_a_name_that_is_not_a_bare_identifier_is_refused` | A name that is not a bare identifier is refused. |
| `test_own_requests_take_one_parameter_however_many_owner_columns_there_are` | Own requests take one parameter however many owner columns there are. |
| `test_a_persons_level_is_the_highest_of_their_categories` | A persons level is the highest of their categories. |
| `test_status_names_are_the_databases_own_and_read_once` | Status names are the databases own and read once. |
| `test_connections_are_reused_between_searches` | Connections are reused between searches. |
| `test_a_connection_whose_statement_failed_is_closed_not_reused` | A connection whose statement failed is closed not reused. |
| `test_an_unreachable_database_is_not_retried_for_a_while` | An unreachable database is not retried for a while. |
| `test_the_caller_is_found_by_email` | The caller is found by email. |
| `test_a_request_record_carries_its_status_name` | A request record carries its status name. |
| `test_a_deleted_request_is_recognised_however_the_database_writes_it` | A deleted request is recognised however the database writes it. |
| `test_a_person_record_carries_the_role_of_their_access_level` | A person record carries the role of their access level. |
| `test_id_scopes_read_one_column_and_skip_the_query_without_a_user` | Id scopes read one column and skip the query without a user. |
| `test_category_levels_are_read_once` | Category levels are read once. |
| `test_importing_the_store_does_not_import_the_database_driver` | Importing the store does not import the database driver. |

> 27 test functions expand to 39 cases through parametrisation.

### `test_search_text.py`

*Unit · issue #273 · 24 tests*

Text folding shared by the navbar search's category and crisis checks (#273).

| Test | Behaviour it protects |
| --- | --- |
| `test_latin_and_cyrillic_folding` | Latin and cyrillic folding. |
| `test_marks_on_other_scripts_are_kept` | Marks on other scripts are kept. |
| `test_hindi_nukta_and_chandrabindu_variants_are_one_word` | Hindi nukta and chandrabindu variants are one word. |
| `test_arabic_and_urdu_letter_variants_are_one_word` | Arabic and urdu letter variants are one word. |
| `test_invisible_joiners_are_dropped` | Invisible joiners are dropped. |
| `test_cjk_detection` | Cjk detection. |
| `test_latin_word_detection` | Latin word detection. |
| `test_phrases_match_whole_words_only` | Phrases match whole words only. |
| `test_chinese_phrases_match_anywhere` | Chinese phrases match anywhere. |
| `test_word_pieces` | Word pieces. |

> 10 test functions expand to 24 cases through parametrisation.

### `test_session_memory_corrections.py`

*Integration · issue #197 · 1 tests*

Regression tests for changing facts in session memory.

| Test | Behaviour it protects |
| --- | --- |
| `test_corrected_schedule_survives_expiration` | Corrected schedule survives expiration. |

### `test_session_memory_privacy.py`

*Integration · issue #197 · 16 tests*

Privacy and deletion regression tests for session memory.

| Test | Behaviour it protects |
| --- | --- |
| `test_secret_not_sent_to_summarizer` | Sensitive values must not reach the memory summarizer. |
| `test_sqlite_does_not_store_raw_transcript` | SQLite should persist summaries, not the original conversation. |
| `test_deleted_session_cannot_be_recreated` | An old transcript must not recreate a deleted session. |
| `test_redaction_that_lengthens_summary_does_not_stick_session` | A summary inside the cap must not leave it once secrets are redacted. |
| `test_overlong_model_summary_is_capped_and_saved` | A 2100-char model summary is stored cut to the cap, so the cursor moves. |
| `test_redaction_keeps_ordinary_prose_and_postal_codes` | Redaction keeps ordinary prose and postal codes. |
| `test_redaction_removes_numeric_codes` | Redaction removes numeric codes. |
| `test_bare_pin_label_is_redacted_even_when_it_may_be_a_postal_code` | A six-digit UPI PIN and a postal code look identical after "PIN:". |

> 8 test functions expand to 16 cases through parametrisation.

### `test_session_sqlite.py`

*Integration · issue #197 · 21 tests*

Offline tests of SQLite-backed, session-scoped summarized memory.

| Test | Behaviour it protects |
| --- | --- |
| `test_summary_is_durable_but_raw_turns_are_not` | Summary is durable but raw turns are not. |
| `test_every_turn_is_in_the_summary_or_the_prompt_window` | Every turn is in the summary or the prompt window. |
| `test_new_session_starts_empty_and_delete_is_scoped` | New session starts empty and delete is scoped. |
| `test_redact_secrets_before_summarizer_and_db_write` | Redact secrets before summarizer and db write. |
| `test_editing_summarized_history_restarts_the_summary` | An edited transcript is a different conversation: summarize it afresh. |
| `test_trimmed_history_drops_the_stale_summary` | A transcript shorter than what was summarized must not reuse it. |
| `test_long_backlog_is_summarized_a_bounded_share_per_request` | 400 messages on a new session must not mean 76 model calls at once. |
| `test_each_batch_is_saved_before_the_next_runs` | A failure partway through keeps the batches already summarized. |
| `test_sqlite_optimistic_locking` | Sqlite optimistic locking. |
| `test_expiry_removes_access_to_old_summary` | Expiry removes access to old summary. |
| `test_deleted_session_cannot_recreate_memory` | Deleted session cannot recreate memory. |
| `test_deletion_does_not_affect_new_session` | Deletion does not affect new session. |

> 12 test functions expand to 21 cases through parametrisation.

### `test_skill_eval_dataset.py`

*Dataset · issue #216 · 28 tests*

The volunteer evaluation set itself (issue #216).

| Test | Behaviour it protects |
| --- | --- |
| `test_every_accepted_id_is_a_selectable_leaf` | The same guarantee the service makes about its own output. |
| `test_no_label_is_general_or_a_parent` | No label is general or a parent. |
| `test_accept_sets_are_non_empty_and_free_of_duplicates` | Accept sets are non empty and free of duplicates. |
| `test_a_skill_name_is_not_reused_within_a_case` | Two skills with the same name would be indistinguishable in the report. |
| `test_the_set_meets_the_minimum_size` | The set meets the minimum size. |
| `test_case_ids_are_unique` | Case ids are unique. |
| `test_each_required_trait_is_represented` | Each required trait is represented. |
| `test_at_least_two_non_english_languages_appear` | At least two non english languages appear. |
| `test_every_case_declares_a_language` | Every case declares a language. |
| `test_short_cases_are_actually_short` | Short cases are actually short. |
| `test_long_cases_are_actually_long` | Long cases are actually long. |
| `test_retired_cases_actually_say_retired_or_senior` | Retired cases actually say retired or senior. |
| `test_multi_area_cases_span_at_least_two_top_level_branches` | Three skills inside one branch is not the case volunteer mode exists for. |
| `test_no_match_cases_label_no_skills` | No match cases label no skills. |
| `test_unmatched_skill_cases_say_what_should_land_there` | Unmatched skill cases say what should land there. |
| `test_no_case_reuses_a_description_from_issue_216` | Paraphrasing the situations is fine; reusing the text is not. |
| `test_descriptions_fit_within_the_services_own_cap` | Over 2,000 characters the service truncates, and a label at the end of a longer description would be unreachable rather than missed. |
| `test_descriptions_are_unique` | Descriptions are unique. |
| `test_the_issue_cases_file_is_the_ten_cases_the_issue_publishes` | Same texts as ISSUE_216_CASES, and the 19 skills the issue's table counts. |
| `test_the_issue_cases_label_only_selectable_leaves` | The issue cases label only selectable leaves. |

> 20 test functions expand to 28 cases through parametrisation.

### `test_skill_eval_scoring.py`

*Unit · issue #216 · 36 tests*

How volunteer skill suggestions are scored (issue #216).

| Test | Behaviour it protects |
| --- | --- |
| `test_an_exact_single_match_is_one_true_positive` | An exact single match is one true positive. |
| `test_an_acceptable_alternative_counts_as_found` | 5.1.11 Other Medical Concern stands in for 5.1.1 General Consultation. |
| `test_one_prediction_cannot_satisfy_two_skills` | Otherwise a single 5.1.1 would score both labelled medical skills. |
| `test_pairing_does_not_depend_on_the_order_the_labels_were_written` | The case a greedy walk gets wrong. |
| `test_an_ambiguous_pairing_credits_the_confident_prediction` | Totals do not depend on this, but the report should be deterministic. |
| `test_leftover_predictions_are_false_positives` | Leftover predictions are false positives. |
| `test_unfound_skills_are_false_negatives` | Unfound skills are false negatives. |
| `test_predicting_nothing_on_a_labelled_case_is_all_misses` | Predicting nothing on a labelled case is all misses. |
| `test_a_no_match_case_with_suggestions_is_all_false_positives` | A no match case with suggestions is all false positives. |
| `test_a_correctly_empty_no_match_case_counts_nowhere` | A correctly empty no match case counts nowhere. |
| `test_false_suggestion_rate_isolates_the_invented_skills` | Recall cannot see this, and precision dilutes it across every case. |
| `test_a_provider_error_scores_every_labelled_skill_as_missed` | A run full of 429s must not read as perfect precision. |
| `test_errors_are_counted_in_the_aggregate` | Errors are counted in the aggregate. |
| `test_totals_are_micro_averaged_across_cases` | Worked by hand: 3 TP, 1 FP, 2 FN. |
| `test_a_run_that_answered_nothing_reports_undefined_not_zero` | 0% reads as "always wrong"; the model was never asked a question it answered. |
| `test_aggregating_no_cases_does_not_divide_by_zero` | Aggregating no cases does not divide by zero. |
| `test_trait_buckets_are_scored_independently` | Trait buckets are scored independently. |
| `test_expected_skills_are_read_from_the_eval_set_shape` | Expected skills are read from the eval set shape. |
| `test_predictions_are_read_from_the_service_response_shape` | Predictions are read from the service response shape. |
| `test_empty_inputs_read_as_empty_lists` | Empty inputs read as empty lists. |
| `test_a_missing_confidence_does_not_break_reading_a_prediction` | A missing confidence does not break reading a prediction. |
| `test_percentile_is_nearest_rank` | Percentile is nearest rank. |
| `test_percentile_of_nothing_is_none_not_zero` | Percentile of nothing is none not zero. |
| `test_percentile_rejects_a_fraction_outside_zero_to_one` | Percentile rejects a fraction outside zero to one. |
| `test_run_statistics_reports_mean_tokens_split_and_total` | Run statistics reports mean tokens split and total. |
| `test_run_statistics_counts_reliability_separately_from_accuracy` | Run statistics counts reliability separately from accuracy. |
| `test_without_a_primary_model_no_case_is_called_a_fallback` | Without a primary model no case is called a fallback. |
| `test_run_statistics_reports_explanation_shares_and_medical_drops` | Run statistics reports explanation shares and medical drops. |
| `test_run_statistics_of_rows_from_the_older_harness_does_not_guess` | Rows from before the token split have only `tokens` and `seconds`. |

> 29 test functions expand to 36 cases through parametrisation.

### `test_skill_suggestion.py`

*Unit · issue #216 · 78 tests*

Volunteer skill suggestions: predict_category_api with mode "volunteer_skills" (issue #216).

| Test | Behaviour it protects |
| --- | --- |
| `test_leaf_set_is_exactly_the_selectable_categories` | Every leaf, and nothing else: no General, no parent. |
| `test_prompt_offers_every_leaf_and_no_parent_or_general` | Prompt offers every leaf and no parent or general. |
| `test_category_list_is_a_fixed_system_message` | The category list never changes between requests, so it can be cached; only the user message carries the volunteer's text. |
| `test_skills_from_several_areas_are_all_returned` | The case the help-request walk cannot serve: one volunteer, three areas. |
| `test_general_parents_and_unknown_ids_are_dropped` | General parents and unknown ids are dropped. |
| `test_a_category_name_is_mapped_to_its_leaf_id` | A category name is mapped to its leaf id. |
| `test_duplicates_keep_the_highest_confidence` | Duplicates keep the highest confidence. |
| `test_confidence_is_clamped_and_unparseable_values_are_dropped` | Confidence is clamped and unparseable values are dropped. |
| `test_nan_confidence_is_treated_as_zero` | Nan confidence is treated as zero. |
| `test_threshold_is_inclusive_at_the_default` | Threshold is inclusive at the default. |
| `test_results_are_capped_at_six_highest_first` | Results are capped at six highest first. |
| `test_threshold_and_cap_are_configurable` | Threshold and cap are configurable. |
| `test_bad_configuration_falls_back_to_the_defaults` | Bad configuration falls back to the defaults. |
| `test_unmatched_skills_are_cleaned` | Unmatched skills are cleaned. |
| `test_missing_unmatched_skills_is_an_empty_list` | Missing unmatched skills is an empty list. |
| `test_description_is_capped_before_it_reaches_the_model` | Description is capped before it reaches the model. |
| `test_retired_volunteer_is_not_routed_to_elderly_care` | Retired volunteer is not routed to elderly care. |
| `test_no_match_is_a_valid_answer_and_does_not_fail_over` | No match is a valid answer and does not fail over. |
| `test_only_filtered_out_results_is_still_a_valid_answer` | General-only output is filtered to nothing; that is 'no match', not an outage. |
| `test_errors_and_malformed_output_fail_over_to_the_next_model` | Errors and malformed output fail over to the next model. |
| `test_all_groq_failures_reach_gemini_with_the_same_instructions` | All groq failures reach gemini with the same instructions. |
| `test_total_outage_is_a_502_through_the_handler` | Total outage is a 502 through the handler. |
| `test_volunteer_mode_response_envelope` | Volunteer mode response envelope. |
| `test_mode_value_is_matched_leniently` | Mode value is matched leniently. |
| `test_volunteer_mode_requires_a_description` | Volunteer mode requires a description. |
| `test_unknown_mode_is_rejected_rather_than_guessed` | Unknown mode is rejected rather than guessed. |
| `test_handler_trims_and_caps_the_description` | Handler trims and caps the description. |
| `test_unexpected_failure_is_a_generic_500` | Unexpected failure is a generic 500. |
| `test_router_reaches_suggest_skills_by_service_name` | Router reaches suggest skills by service name. |
| `test_suggest_skills_handler_rejects_a_malformed_body` | Suggest skills handler rejects a malformed body. |
| `test_request_without_mode_returns_exactly_what_it_did_before` | Create Help Request must not notice that volunteer mode exists. |
| `test_request_without_mode_still_reports_its_own_errors` | Request without mode still reports its own errors. |
| `test_description_and_evidence_are_not_logged_on_success` | Description and evidence are not logged on success. |
| `test_description_is_not_logged_when_models_fail` | Failover warnings quote the exception; ours must not quote the text. |
| `test_provider_error_text_quoting_the_output_is_not_logged` | Groq's json_validate_failed error carries the model's partial output. |
| `test_session_text_is_not_logged` | The session carries earlier descriptions; they are no more loggable. |
| `test_hints_name_only_selectable_leaves` | Hints name only selectable leaves. |
| `test_prompt_stays_within_its_size_budget` | The category list is most of every call's tokens, on every call. |
| `test_shared_paths_are_written_once_per_group` | Shared paths are written once per group. |
| `test_each_suggestion_says_what_was_written_what_matched_and_why` | Each suggestion says what was written what matched and why. |
| `test_a_quote_the_volunteer_did_not_write_is_not_shown` | A quote the volunteer did not write is not shown. |
| `test_quotes_match_across_case_spacing_and_punctuation` | Quotes match across case spacing and punctuation. |
| `test_medical_skill_is_suggested_with_its_quote` | Medical skill is suggested with its quote. |
| `test_medical_skill_without_a_real_quote_is_not_suggested` | Medical skill without a real quote is not suggested. |
| `test_wellbeing_skills_outside_medical_consultation_need_no_quote` | Wellbeing skills outside medical consultation need no quote. |
| `test_first_call_starts_a_session_holding_the_text` | First call starts a session holding the text. |
| `test_repeating_a_description_costs_no_tokens` | Repeating a description costs no tokens. |
| `test_only_the_new_text_is_sent_and_only_its_skills_come_back` | Only the new text is sent and only its skills come back. |
| `test_gardening_then_math_returns_math_only` | The Volunteer Wizard case: the web app keeps earlier ticks in its own list. |
| `test_an_earlier_description_does_not_change_this_ones_suggestions` | Even a more confident copy of the same skill from earlier text stays out. |
| `test_a_session_from_the_client_is_revalidated_not_trusted` | A session from the client is revalidated not trusted. |
| `test_a_missing_or_malformed_session_is_a_fresh_one` | A missing or malformed session is a fresh one. |
| `test_a_session_remembers_its_latest_entries_only` | A session remembers its laentries only. |
| `test_results_are_capped` | Results are capped. |
| `test_handler_round_trips_the_session` | Handler round trips the session. |
| `test_handler_returns_only_the_latest_descriptions_skills` | The same gardening-then-math sequence, through the route the web app calls. |
| `test_describe_something_new_then_go_back_to_the_first` | One volunteer's session: describe, describe something new, then go back. |

> 57 test functions expand to 78 cases through parametrisation.

### `test_smoke_tool.py`

*Unit · issue #252 · 26 tests*

The smoke test run after every deploy to `test` (#252), checked without AWS.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_samples_cover_every_routed_service` | The samples cover every routed service. |
| `test_every_sample_reaches_the_service_it_names` | Every sample reaches the service it names. |
| `test_the_service_goes_in_the_body_or_the_query` | The service goes in the body or the query. |
| `test_a_malformed_sample_is_named_with_its_problem` | A malformed sample is named with its problem. |
| `test_proxy_and_plain_responses_are_both_read` | Proxy and plain responses are both read. |
| `test_a_failing_response_says_why` | A failing response says why. |
| `test_a_passing_response_has_no_reasons_and_a_function_error_always_fails` | A passing response has no reasons and a function error always fails. |
| `test_the_run_reports_every_sample_and_fails_on_any_failure` | The run reports every sample and fails on any failure. |
| `test_a_call_that_raises_is_a_failure_not_a_crash` | A call that raises is a failure not a crash. |
| `test_main_exits_non_zero_only_when_a_sample_fails` | Main exits non zero only when a sample fails. |

> 10 test functions expand to 26 cases through parametrisation.

### `test_subject_generator.py`

*Unit · issue - · 29 tests*

Unit tests for the Generate Subject service.

| Test | Behaviour it protects |
| --- | --- |
| `test_clean_subject_strips_leading_label` | Clean subject strips leading label. |
| `test_clean_subject_strips_surrounding_quotes` | Clean subject strips surrounding quotes. |
| `test_clean_subject_strips_label_and_quotes_together` | Clean subject strips label and quotes together. |
| `test_clean_subject_empty_falls_back` | Clean subject empty falls back. |
| `test_truncate_enforces_max_length` | Truncate enforces max length. |
| `test_generate_cleans_label_and_quotes` | Generate cleans label and quotes. |
| `test_generate_enforces_max_length` | Generate enforces max length. |
| `test_generate_empty_description_returns_fallback` | Generate empty description returns fallback. |
| `test_generate_falls_back_to_description_when_no_llm` | Generate falls back to description when no llm. |
| `test_generate_never_asks_gemini_even_with_a_key` | #277: Generate Subject uses the shared Groq-only chain. |
| `test_prompt_keeps_concern_framing_rule` | Prompt keeps concern framing rule. |
| `test_prompt_keeps_no_status_word_rule` | Prompt keeps no status word rule. |
| `test_prompt_forbids_subject_label_in_output` | Prompt forbids subject label in output. |
| `test_prompt_includes_the_description` | Prompt includes the description. |
| `test_subject_primary_model_succeeds_without_fallback` | Subject primary model succeeds without fallback. |
| `test_subject_sends_the_configured_model_settings` | The raw SDK call carries what the LangChain model was built with (#322). |
| `test_subject_falls_back_to_secondary_model` | Subject falls back to secondary model. |
| `test_subject_all_models_busy` | Subject all models busy. |
| `test_subject_empty_primary_response_uses_fallback` | Subject empty primary response uses fallback. |
| `test_subject_no_configured_models_preserves_description` | Subject no configured models preserves description. |
| `test_each_request_logs_one_timing_line_without_user_text` | Each request logs one timing line without user text. |
| `test_timing_shows_no_answer_when_no_provider_is_configured` | Timing shows no answer when no provider is configured. |
| `test_timing_records_a_failed_model_call` | Timing records a failed model call. |
| `test_timing_follows_the_fallback_to_the_answering_model` | A request that falls back logs both attempts and names the one that answered. |
| `test_timing_does_not_credit_an_earlier_empty_answer` | Primary returns blank, secondary fails: nobody answered. |

> 25 test functions expand to 29 cases through parametrisation.

### `test_taxonomy_config.py`

*- · issue #160 · 6 tests*

Taxonomy config.

| Test | Behaviour it protects |
| --- | --- |
| `test_taxonomy_category_count` | Ensure the config contains all 80 existing categories. |
| `test_taxonomy_parent_ids` | Ensure every parent is null or references a valid category. |
| `test_help_categories_matches_config` | Ensure category ID-to-name mapping matches the config. |
| `test_taxonomy_descriptions_match_config` | Ensure category name-to-description mapping matches the config. |
| `test_top_level_categories_unchanged` | Ensure the seven existing top-level categories are preserved. |
| `test_new_category_from_config` | Ensure a new config category is recognized by the classifier. |

### `test_text_scrubber.py`

*Unit · issue #273 · 42 tests*

IDs and contact details are removed before navbar-search text reaches AI (issue #273).

| Test | Behaviour it protects |
| --- | --- |

> 0 test functions expand to 42 cases through parametrisation.

### `test_token_budget.py`

*Unit · issue #277 · 33 tests*

Groq token budget from rate-limit headers (#277, "Fall back without waiting").

| Test | Behaviour it protects |
| --- | --- |
| `test_groq_reset_durations_are_parsed` | Groq reset durations are parsed. |
| `test_unreadable_reset_durations_are_none` | Unreadable reset durations are none. |
| `test_hook_records_remaining_tokens_and_refill_time` | Hook records remaining tokens and refill time. |
| `test_hook_records_the_budget_on_a_429_too` | Hook records the budget on a 429 too. |
| `test_budgets_are_kept_per_model` | Budgets are kept per model. |
| `test_hook_ignores_what_it_cannot_read_and_never_fails_the_call` | Hook ignores what it cannot read and never fails the call. |
| `test_a_budget_expires_at_its_refill_time` | A budget expires at its refill time. |
| `test_a_budget_without_refill_time_is_trusted_for_a_minute_at_most` | A budget without refill time is trusted for a minute at most. |
| `test_a_newer_reading_replaces_the_older_one` | A newer reading replaces the older one. |
| `test_cold_start_knows_no_budget` | Cold start knows no budget. |
| `test_both_groq_clients_share_one_http_client_with_the_hook` | Both groq clients share one http client with the hook. |
| `test_shared_http_client_keeps_the_groq_sdk_defaults` | Shared http client keeps the groq sdk defaults. |
| `test_a_model_with_enough_budget_is_called` | A model with enough budget is called. |
| `test_a_model_clearly_short_of_tokens_is_skipped` | A model clearly short of tokens is skipped. |
| `test_a_stale_budget_never_causes_a_skip` | A stale budget never causes a skip. |
| `test_cold_start_with_no_budget_calls_every_model` | Cold start with no budget calls every model. |
| `test_without_an_estimate_budgets_are_ignored` | Without an estimate budgets are ignored. |
| `test_every_model_short_of_tokens_is_busy_without_calling_any` | Every model short of tokens is busy without calling any. |
| `test_a_token_skip_is_logged_with_its_own_reason` | A token skip is logged with its own reason. |
| `test_a_cooling_model_is_skipped_before_the_token_check` | A cooling model is skipped before the token check. |
| `test_prompt_estimate_is_on_the_low_side` | Prompt estimate is on the low side. |

> 21 test functions expand to 33 cases through parametrisation.

### `test_token_usage.py`

*- · issue #159 · 67 tests*

The shared token counter (issue #159).

| Test | Behaviour it protects |
| --- | --- |
| `test_groq_raw_sdk_shape` | Groq raw sdk shape. |
| `test_gemini_raw_sdk_shape` | Gemini raw sdk shape. |
| `test_langchain_message_shape` | Langchain message shape. |
| `test_langchain_falls_back_to_response_metadata` | Older LangChain versions populate only the provider-shaped dict. |
| `test_the_two_usage_metadata_shapes_do_not_collide` | A raw Gemini response and an AIMessage both have `.usage_metadata`. |
| `test_gemini_thinking_tokens_count_as_completion` | Gemini 2.5 bills thoughts as output but reports them apart. |
| `test_langchain_reasoning_tokens_count_as_completion` | Langchain reasoning tokens count as completion. |
| `test_langchain_reasoning_already_included_in_output_tokens_is_not_double_counted` | In standard LangChain, output_tokens already includes reasoning tokens. |
| `test_langchain_reasoning_edge_case_shapes` | Exercise LangChain reasoning token shapes and boundary conditions. |
| `test_unknown_shapes_return_zeros_rather_than_raising` | Unknown shapes return zeros rather than raising. |
| `test_a_provider_that_raises_on_attribute_access_returns_zeros` | A provider that raises on attribute access returns zeros. |
| `test_none_counts_do_not_poison_the_accumulator` | A provider that reports None used to raise TypeError inside `+=`. |
| `test_total_is_derived_when_the_provider_omits_it` | Total is derived when the provider omits it. |
| `test_recording_into_a_broken_accumulator_does_not_raise` | The caller's request succeeded; only the telemetry is lost. |
| `test_accumulator_sums_across_providers` | Accumulator sums across providers. |
| `test_labels_land_on_the_call_record` | Labels land on the call record. |
| `test_a_none_accumulator_makes_counting_opt_in` | A none accumulator makes counting opt in. |
| `test_new_accumulator_matches_the_shape_predict_category_returns` | `body.token_usage` is already in the browser's response. |
| `test_per_call_records_keep_the_published_field_names` | Per call records keep the published field names. |
| `test_log_usage_emits_one_parseable_line` | Log usage emits one parseable line. |
| `test_log_usage_is_silent_when_nothing_was_counted` | Log usage is silent when nothing was counted. |
| `test_log_usage_survives_an_unserialisable_label` | Log usage survives an unserialisable label. |
| `test_subject_generation_reports_its_usage` | Subject generation reports its usage. |
| `test_answer_generation_reports_its_usage` | Answer generation reports its usage. |
| `test_only_successful_model_responses_are_billed` | Only successful model responses contribute recorded token usage. |
| `test_empty_model_responses_are_billed` | Empty model responses still contribute recorded token usage. |
| `test_organization_search_reports_its_usage` | More Organizations reports usage through the shared model chain. |
| `test_classification_counts_every_call_in_its_walk` | Classification is a loop, and the loop is the cost. |
| `test_classification_usage_survives_having_no_provider` | No key configured must still return the published (results, usage) pair. |
| `test_classification_logs_as_well_as_returns` | Classification is the one service that does both. |
| `test_invoke_target_still_parses_the_model_response` | The target invocation parses and normalizes the model response. |
| `test_invoke_target_captures_usage_from_the_message` | The model response usage is recorded before parsing. |
| `test_invoke_target_works_without_an_accumulator` | Usage accumulation remains optional. |
| `test_every_subject_branch_records_usage` | Every subject branch records usage. |
| `test_a_subject_whose_answer_breaks_is_still_billed` | Groq answered, then failed to parse; its tokens still count. |
| `test_subject_with_no_provider_logs_nothing_spent` | Subject with no provider logs nothing spent. |
| `test_output_token_details_without_reasoning_changes_nothing` | The details dict is present on plenty of non-reasoning responses. |
| `test_log_usage_never_raises_on_a_hostile_accumulator` | Telemetry failing must not take down the request that succeeded. |
| `test_answer_generation_with_no_provider_at_all` | No configured provider succeeds, but the spend log is still emitted. |
| `test_a_failing_model_on_a_long_description_still_reports` | The long-description branch has its own model call (Groq only, #277). |
| `test_a_broken_extractor_is_logged_not_hidden` | A broken extractor is logged not hidden. |
| `test_an_unrecognised_response_warns` | A provider that stops reporting usage bills us exactly the same. |
| `test_recording_into_a_broken_accumulator_is_logged` | Recording into a broken accumulator is logged. |
| `test_an_unserialisable_record_degrades_to_totals_rather_than_vanishing` | Losing the labels is acceptable; losing the whole request is not. |
| `test_cached_tokens_from_the_raw_groq_sdk` | Cached tokens from the raw groq sdk. |
| `test_cached_tokens_from_the_raw_groq_sdk_as_a_dict` | Cached tokens from the raw groq sdk as a dict. |
| `test_cached_tokens_from_langchain` | Cached tokens from langchain. |
| `test_no_cache_information_means_zero` | No cache information means zero. |
| `test_record_adds_cached_tokens_to_the_call_and_the_total` | Record adds cached tokens to the call and the total. |
| `test_record_without_a_cache_hit_keeps_the_exact_old_shape` | Record without a cache hit keeps the exact old shape. |
| `test_log_usage_always_reports_cached_tokens` | Log usage always reports cached tokens. |

> 51 test functions expand to 67 cases through parametrisation.

### `test_webapp_chat_contract.py`

*Contract · issue #219 · 5 tests*

The exact payloads AI Chat sends, replayed against generate_answer - issue #219.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_first_answer_is_generated_from_the_owners_request` | Opening AI Chat sends the owner's id and an empty history. |
| `test_a_follow_up_without_user_id_is_answered` | The payload behind the empty bubble reported in #219. |
| `test_a_follow_up_with_the_owners_user_id_is_answered` | The payload the chat sends once the webapp fix lands. |
| `test_five_follow_ups_are_each_answered_with_the_earlier_turns` | Every question the chat allows gets an answer that can draw on the turns before it. |

> 4 test functions expand to 5 cases through parametrisation.
