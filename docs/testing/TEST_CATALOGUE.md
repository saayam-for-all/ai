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
| [`tests/test_answer_conversation.py`](../../tests/test_answer_conversation.py) | Unit | #183 | `utils/__init__.py prompt assembly` | 21 |
| [`tests/test_area_simplification.py`](../../tests/test_area_simplification.py) | Unit | #191 | `services/area_simplification.py` | 47 |
| [`tests/test_classification_resilience.py`](../../tests/test_classification_resilience.py) | Unit | - | `services/classification_service.py` | 10 |
| [`tests/test_client_factory.py`](../../tests/test_client_factory.py) | Unit | #193 | `utils/client.py create_chat_model` | 12 |
| [`tests/test_client_imports.py`](../../tests/test_client_imports.py) | Integration | #154 | `utils/client.py` | 2 |
| [`tests/test_deadline.py`](../../tests/test_deadline.py) | Unit | #191 | `services/deadline.py` | 35 |
| [`tests/test_disaster_check.py`](../../tests/test_disaster_check.py) | Unit | #191 | `services/disaster_check.py` | 73 |
| [`tests/test_disaster_check_contract.py`](../../tests/test_disaster_check_contract.py) | Contract | #191 | `disaster_check_handler` | 74 |
| [`tests/test_disaster_cross_check.py`](../../tests/test_disaster_cross_check.py) | Unit | #191 | `services/disaster_cross_check.py` | 84 |
| [`tests/test_disaster_deadline_integration.py`](../../tests/test_disaster_deadline_integration.py) | Integration | #191 | `bounded geocoding and SSM I/O` | 2 |
| [`tests/test_disaster_geocoding.py`](../../tests/test_disaster_geocoding.py) | Unit | #191 | `services/disaster_geocoding.py` | 25 |
| [`tests/test_disaster_metrics.py`](../../tests/test_disaster_metrics.py) | Unit | #191 | `services/disaster_metrics.py` | 66 |
| [`tests/test_disaster_news.py`](../../tests/test_disaster_news.py) | Unit | #191 | `services/disaster_news.py extraction and USGS matching` | 55 |
| [`tests/test_disaster_news_contract.py`](../../tests/test_disaster_news_contract.py) | Contract | #191 | `news routing and provider response contracts` | 17 |
| [`tests/test_disaster_news_gdacs.py`](../../tests/test_disaster_news_gdacs.py) | Integration | #191 | `news matching against GDACS polygons and intervals` | 77 |
| [`tests/test_disaster_news_time.py`](../../tests/test_disaster_news_time.py) | Unit | #191 | `occurrence ranges and timezone policies` | 30 |
| [`tests/test_disaster_news_workflow.py`](../../tests/test_disaster_news_workflow.py) | Contract | #191 | `unified router Part 4 and Part 5 workflow` | 91 |
| [`tests/test_emergency_dataset.py`](../../tests/test_emergency_dataset.py) | Dataset | #146 | `services/emergency_numbers.json` | 17 |
| [`tests/test_emergency_locale.py`](../../tests/test_emergency_locale.py) | Unit | #146 | `services/emergency.py` | 67 |
| [`tests/test_emergency_s3_reader.py`](../../tests/test_emergency_s3_reader.py) | Unit | #334 | `services/emergency.py S3 reader` | 23 |
| [`tests/test_feed_cache.py`](../../tests/test_feed_cache.py) | Unit | #191 | `services/feed_cache.py` | 23 |
| [`tests/test_gdacs_floods.py`](../../tests/test_gdacs_floods.py) | Unit | #191 | `services/gdacs_floods.py` | 89 |
| [`tests/test_gdacs_wildfires.py`](../../tests/test_gdacs_wildfires.py) | Unit | #191 | `services/gdacs_wildfires.py` | 137 |
| [`tests/test_generate_answer.py`](../../tests/test_generate_answer.py) | Contract | #169 | `generate_answer_handler` | 50 |
| [`tests/test_geometry.py`](../../tests/test_geometry.py) | Unit | #191 | `services/geometry.py` | 11 |
| [`tests/test_import_blast_radius.py`](../../tests/test_import_blast_radius.py) | Integration | #169, #171 | `module-scope imports` | 4 |
| [`tests/test_model_fallback.py`](../../tests/test_model_fallback.py) | Unit | #193 | `utils/model_fallback.py` | 24 |
| [`tests/test_org_search_contract.py`](../../tests/test_org_search_contract.py) | Contract | #170 | `utils/search_orgs.py` | 24 |
| [`tests/test_request_db_schema.py`](../../tests/test_request_db_schema.py) | Unit | #169 | `utils/request_db.py` | 54 |
| [`tests/test_response_contract.py`](../../tests/test_response_contract.py) | Contract | #146, #169, #170 | `response envelopes` | 10 |
| [`tests/test_router.py`](../../tests/test_router.py) | Integration | #171 | `lambda_function.lambda_handler` | 36 |
| [`tests/test_subject_generator.py`](../../tests/test_subject_generator.py) | Unit | - | `utils/subject_generator.py` | 13 |
| [`tests/test_token_usage.py`](../../tests/test_token_usage.py) | - | #159 | `utils/token_usage.py` | 57 |
| [`tests/test_usgs_earthquakes.py`](../../tests/test_usgs_earthquakes.py) | Unit | #191 | `services/usgs_earthquakes.py` | 71 |
| | | | **Total** | **1431** |

## Every test

### `test_answer_conversation.py`

*Unit · issue #183 · 21 tests*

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
| `test_a_follow_up_still_falls_back_to_gemini_when_groq_is_down` | The provider fallback added in #150 must survive this change. |
| `test_a_missing_subject_or_description_does_not_break_the_context_block` | The degraded path in #169 answers with neither, and must still work. |
| `test_the_answer_is_returned_stripped` | The answer is returned stripped. |
| `test_location_gender_and_age_still_reach_the_system_prompt` | Location gender and age still reach the system prompt. |

> 17 test functions expand to 21 cases through parametrisation.

### `test_area_simplification.py`

*Unit · issue #191 · 47 tests*

Smaller copies of published areas - issue #191, part 8.

| Test | Behaviour it protects |
| --- | --- |
| `test_everyone_in_a_recorded_area_is_in_its_zone` | Everyone in a recorded area is in its zone. |
| `test_a_zone_reaches_no_more_than_the_tolerance_beyond_its_area` | Its own positions, and points along its edges. |
| `test_a_zone_meets_itself_nowhere_its_area_did_not` | A zone meets itself nowhere its area did not. |
| `test_the_india_flood_zone_is_a_third_of_the_size` | The india flood zone is a third of the size. |
| `test_a_zone_keeps_every_polygon_ring_and_direction` | A zone keeps every polygon ring and direction. |
| `test_a_round_outline_is_covered_from_outside_whichever_way_it_is_drawn` | A convex outline can only be shortened by corners outside it. |
| `test_a_hole_only_ever_shrinks` | Dry ground in a flood is outside it. The copy may take some of it in, never put flooded ground into the hole. |
| `test_a_bay_with_an_island_in_it_is_not_closed_over_the_island` | The bay is 450 m wide and 1.3 km deep, shallow enough at a 2 km tolerance for its mouth to be closed, if not for the island. Closing it would put the island inside the outline, and the even-odd rule would then read the island as a hole. |
| `test_the_same_bay_with_no_island_is_closed` | So the test above is about the island, not about a bay too deep to close. |
| `test_two_rings_side_by_side_are_not_drawn_across_each_other` | Two jagged strips 200 m apart, each with bulges that a 1 km tolerance would otherwise push into the other. |
| `test_a_ring_of_three_corners_is_kept_as_it_is` | A ring of three corners is kept as it is. |
| `test_a_ring_whose_direction_cannot_say_where_the_area_is_is_kept_as_it_is` | Too small to have anything worth removing once its loops are kept. |
| `test_a_ring_pinched_into_loops_that_agree_is_still_simplified` | A ring pinched into loops that agree is still simplified. |
| `test_a_hole_that_runs_out_and_back_is_not_made_larger` | A hole that runs out and back is not made larger. |
| `test_a_ring_with_a_small_loop_in_it_is_simplified_around_the_loop` | A twist of a few tens of metres, as in the recorded India area: the twist is kept, and the rest of the ring is simplified. |
| `test_a_ring_pinched_into_two_large_loops_running_opposite_ways_is_kept_whole` | Too large a loop to keep apart from the rest, so the whole ring is kept. |
| `test_a_ring_that_crosses_itself_between_large_loops_is_kept_whole` | A bow tie with 30 positions to a side: its two halves run opposite ways. |
| `test_a_figure_eight_with_no_area_is_kept_whole_however_small_its_loops` | Its two loops are mirror images running opposite ways, so it has no area and no direction to say which side is inside, even though each loop is small enough to keep on its own and has positions in line. Positions are in 64ths of a degree, so its area adds up to exactly 0. |
| `test_no_edge_the_zone_adds_is_longer_than_the_limit` | A square on the equator about 111 km a side, with a position every 1.1 km exactly on its straight sides. With no limit each side would be drawn as one edge of 111 km; with one, it is drawn in edges of 20 km or less, and still covers the square. |
| `test_a_spike_across_the_first_position_is_kept` | The ring runs out to a point and back just before it closes, so the loop to keep wraps round past its first position. |
| `test_a_hole_drawn_along_its_outline_is_kept_as_it_is` | With every position on the outline, it cannot be told to be inside. |
| `test_a_hole_outside_its_outline_is_kept_as_it_is` | A hole outside its outline is kept as it is. |
| `test_an_area_across_the_antimeridian_is_left_as_published` | An area across the antimeridian is left as published. |
| `test_a_corner_that_rounding_would_pull_inside_is_never_used` | Corners are written to 5 decimal places, after being moved 2 m farther out to allow for it. With no allowance, rounding pulls some of them back across the stretch they replace; those are checked again, in degrees, and left out, so the zone still covers the whole area. |
| `test_a_zone_is_valid_json_with_finite_numbers` | A zone is valid json with finite numbers. |
| `test_with_zone_returns_the_area_and_its_copy` | With zone returns the area and its copy. |
| `test_a_failure_to_simplify_sends_the_area_as_published` | Simplifying only makes the answer smaller. A bug in it must not cost a detection, so the adapter gets no zone and the area is sent instead. |

> 27 test functions expand to 47 cases through parametrisation.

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
| `test_all_groq_failures_reach_the_configured_gemini_model` | All groq failures reach the configured gemini model. |
| `test_total_chain_failure_is_a_clear_502` | Total chain failure is a clear 502. |

> 9 test functions expand to 10 cases through parametrisation.

### `test_client_factory.py`

*Unit · issue #193 · 12 tests*

Unit tests for target-aware LangChain client construction.

| Test | Behaviour it protects |
| --- | --- |
| `test_groq_factory_uses_the_target_model_temperature_and_credentials` | Groq factory uses the target model temperature and credentials. |
| `test_groq_factory_omits_unconfigured_reasoning_effort` | Groq factory omits unconfigured reasoning effort. |
| `test_gemini_factory_uses_the_target_model_temperature_and_credentials` | Gemini factory uses the target model temperature and credentials. |
| `test_factory_rejects_a_target_whose_provider_has_no_key` | Factory rejects a target whose provider has no key. |
| `test_factory_rejects_an_unsupported_provider` | Factory rejects an unsupported provider. |
| `test_constructor_failure_can_fall_through_to_another_provider` | Constructor failure can fall through to another provider. |
| `test_legacy_groq_defaults_include_low_reasoning_effort` | Legacy groq defaults include low reasoning effort. |
| `test_shared_groq_model_is_built_with_low_reasoning_effort` | groq_llm serves subject and answer generation; it must request low effort. |
| `test_groq_factory_passes_a_requested_time_limit_and_retry_count` | Groq factory passes a requested time limit and retry count. |
| `test_gemini_factory_passes_a_requested_time_limit_and_retry_count` | Gemini factory passes a requested time limit and retry count. |
| `test_zero_retries_is_passed_not_dropped` | 0 is a real choice, not "unset". |

> 11 test functions expand to 12 cases through parametrisation.

### `test_client_imports.py`

*Integration · issue #154 · 2 tests*

Guard against the utils/client.py import regression that broke dev.

| Test | Behaviour it protects |
| --- | --- |
| `test_client_exports_all_required_names` | Client exports all required names. |
| `test_core_modules_import` | Core modules import. |

### `test_deadline.py`

*Unit · issue #191 · 35 tests*

The time limit for a whole request - issue #191, part 7.

| Test | Behaviour it protects |
| --- | --- |
| `test_an_answer_is_returned_with_its_status` | An answer is returned with its status. |
| `test_a_failure_is_raised_as_it_was_to_the_caller_who_asked` | Not swallowed in the thread that met it, and not changed on the way. |
| `test_the_timeout_covers_the_whole_answer` | urlopen's own timeout covers neither a name lookup nor a trickle. |
| `test_an_attempt_is_cut_off_when_the_request_runs_out_of_time` | An attempt is cut off when the request runs out of time. |
| `test_a_feed_that_had_its_full_time_failed_by_itself` | With time to spare the feed is to blame, so its own timeout is raised. |
| `test_a_feed_is_not_asked_when_there_is_no_time_left` | A feed is not asked when there is no time left. |
| `test_a_feed_is_asked_while_there_is_just_enough_time` | A feed is asked while there is just enough time. |
| `test_running_out_of_time_is_unreachable_but_not_a_network_error` | Unreachable, so the cache may use an older answer. Not an OSError, or the adapters would turn it into a failure of the feed's and pause it. |
| `test_a_feed_cut_off_by_the_limit_is_asked_again_next_time` | A feed cut off by the limit is asked again next time. |
| `test_a_feed_that_trickles_past_its_own_timeout_is_unreachable_and_paused` | A feed that trickles past its own timeout is unreachable and paused. |
| `test_without_a_limit_there_is_no_time_remaining_to_report` | Without a limit there is no time remaining to report. |
| `test_the_time_remaining_counts_down_and_stops_at_zero` | The time remaining counts down and stops at zero. |
| `test_a_limit_inside_another_can_only_shorten_it` | A limit inside another can only shorten it. |
| `test_a_request_that_fails_leaves_no_limit_behind` | A warm Lambda would otherwise start its next request out of time. |
| `test_a_request_ends_before_the_function_is_killed` | A request ends before the function is killed. |
| `test_without_a_usable_lambda_context_the_full_limit_applies` | Without a usable lambda context the full limit applies. |
| `test_the_limit_fits_under_the_gateway_and_over_two_timeouts` | Under API Gateway's 29 s with time for an area to be simplified, and long enough that two feeds can time out, and be paused, in one request. |

> 17 test functions expand to 35 cases through parametrisation.

### `test_disaster_check.py`

*Unit · issue #191 · 73 tests*

Which events reach a location, and the zone drawn around each - issue #191.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_location_inside_the_impact_zone_is_detected` | A location inside the impact zone is detected. |
| `test_an_epicentre_beyond_the_callers_radius_still_reaches_them` | The false all-clear this service exists to avoid. |
| `test_the_feed_is_searched_past_the_callers_radius` | Asking the feed only about the caller's circle would hide that event. |
| `test_an_event_whose_zone_stops_short_is_not_detected` | An event whose zone stops short is not detected. |
| `test_distance_is_measured_across_the_antimeridian` | Fiji sits on it: 179.9 and -179.9 are about 22 km apart, not a world. |
| `test_the_most_severe_event_comes_first` | The most severe event comes first. |
| `test_confidence_is_that_of_the_most_severe_event` | A reviewed aftershock must not vouch for an unreviewed mainshock. |
| `test_a_negative_answer_says_what_it_covers` | `false` from an earthquake feed says nothing about floods. |
| `test_no_feed_answering_is_an_error_not_an_all_clear` | No feed answering is an error not an all clear. |
| `test_a_bug_in_an_adapter_also_fails_closed` | Any exception from a feed is an unanswered question. |
| `test_one_feed_down_does_not_hide_what_another_feed_found` | A detection stands on the feed that made it; the dead feed is named. |
| `test_one_feed_down_is_never_a_negative_answer` | `false` needs every feed to have answered. |
| `test_two_feeds_from_one_source_are_told_apart_by_event_type` | GDACS serves floods and wildfires as two feeds. With one of them down, the log and the error say which. |
| `test_every_real_feed_has_what_the_check_relies_on` | The four names, an answer shared across every window a caller may ask for, and event types no other feed also answers for. |
| `test_each_feed_reports_when_it_actually_answered` | A cached answer is older than the request, and says so. |
| `test_an_event_carries_the_time_its_own_feed_answered` | An event carries the time its own feed answered. |
| `test_a_stale_answer_never_backs_a_negative_answer` | Raised in the review of part 6. A feed that could not be reached, standing in with an older answer, may be missing an event it has published since - and a client that reads only `disaster_detected` would never see the `stale` beside it. So nothing found is a 502, not `false`. |
| `test_a_stale_answer_still_reports_what_it_lists` | What the older answer does list is still there, so it is reported, named as stale, with the time the feed gave it. |
| `test_another_feeds_detection_still_stands_beside_a_stale_one` | Another feeds detection still stands beside a stale one. |
| `test_a_stale_answer_does_not_cover_for_a_feed_that_is_down` | A stale answer does not cover for a feed that is down. |
| `test_an_unknown_severity_takes_down_only_its_own_feed` | CAP's fifth value, "Unknown", is not on the scale events are ranked by. |
| `test_an_unknown_severity_far_away_still_counts_against_its_feed` | Checked on every event the feed returns, not only the ones that reach the caller, so a feed with an unmapped scale is caught on its first answer. |
| `test_the_logged_error_names_the_event_that_could_not_be_used` | Raised in the review of part 6: one event anywhere can take a feed down for every caller, so the log has to lead to it. |
| `test_an_event_that_is_not_a_record_is_still_reported_as_unusable` | An event that is not a record is still reported as unusable. |
| `test_an_event_with_a_published_area_is_judged_by_the_area` | An event with a published area is judged by the area. |
| `test_a_published_area_is_rendered_as_it_was_published` | A published area is rendered as it was published. |
| `test_a_published_area_is_sent_as_its_smaller_copy_when_there_is_one` | A published area is sent as its smaller copy when there is one. |
| `test_the_area_not_its_copy_decides_who_an_event_reaches` | The copy can reach up to 0.5 km beyond the area. Someone in that margin, here 330 m south of the strip, is not in the flood. |
| `test_an_area_the_check_cannot_read_takes_down_only_its_own_feed` | An area the check cannot read takes down only its own feed. |
| `test_earthquakes_and_floods_are_ranked_together` | Earthquakes and floods are ranked together. |
| `test_the_rendered_event_carries_its_evidence_and_its_zone` | The rendered event carries its evidence and its zone. |
| `test_one_degree_of_latitude_is_about_111_km` | One degree of latitude is about 111 km. |
| `test_distance_to_the_same_point_is_zero` | Distance to the same point is zero. |
| `test_the_zone_is_a_closed_counterclockwise_ring` | The zone is a closed counterclockwise ring. |
| `test_the_zone_covers_the_whole_modelled_circle` | Nobody the radius includes may fall outside the polygon. |
| `test_a_zone_reaching_a_pole_still_returns_a_ring` | Rounding at the pole must not turn a finding into a 500. |
| `test_a_zone_across_the_antimeridian_does_not_jump_to_the_far_side` | Wrapping longitudes into +/-180 would draw the ring around the world. |
| `test_defaults_are_applied` | Defaults are applied. |
| `test_numeric_strings_and_zero_coordinates_are_accepted` | 0, 0 is a real place; a falsy check would reject it as missing. |
| `test_an_unusable_query_is_refused_with_a_reason` | An unusable query is refused with a reason. |

> 40 test functions expand to 73 cases through parametrisation.

### `test_disaster_check_contract.py`

*Contract · issue #191 · 74 tests*

The disaster_check contract: the Lambda event in, the envelope out - issue #191.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_location_inside_a_known_earthquake_is_detected` | A location inside a known earthquake is detected. |
| `test_every_event_carries_every_field_of_the_contract` | Every event carries every field of the contract. |
| `test_every_detection_is_backed_by_an_authoritative_source` | No event may reach a caller without the record that confirms it. |
| `test_every_earthquake_zone_says_it_is_modelled` | Every earthquake zone says it is modelled. |
| `test_small_aftershocks_far_from_the_caller_are_left_out` | The feed is searched widely; only zones that reach the caller count. |
| `test_the_response_survives_json_serialisation` | API Gateway serialises the envelope; a datetime in it would be a 500. |
| `test_a_location_inside_a_known_flood_is_detected` | Chennai is 265 km from the centre GDACS gives, and inside the flood. |
| `test_a_flood_zone_is_the_area_gdacs_publishes` | A flood zone is the area gdacs publishes. |
| `test_every_flood_detection_is_backed_by_its_gdacs_report` | Every flood detection is backed by its gdacs report. |
| `test_a_flood_counts_when_it_comes_within_the_callers_radius` | Bengaluru is 26 km from the edge of the affected area. |
| `test_the_published_area_decides_not_the_circle_around_it` | Kochi is 300 km from the centre, well inside the 384 km fallback circle, but 74 km from any water. It is not in this flood. |
| `test_dry_ground_inside_a_flood_is_not_in_it` | A hole in the affected area is outside it, until the radius reaches the water. |
| `test_a_flood_that_ended_before_the_window_is_not_fetched` | On 12 October the default 72-hour window starts on the 9th; the flood ended on the 7th and GDACS no longer marks it as running. |
| `test_a_running_flood_is_reported_with_no_expiry` | While GDACS marks a flood as running, its end date is only the date of its last update, which can be days old. The flood stays in, open-ended. |
| `test_a_flood_that_has_eased_to_green_is_not_reported` | As recorded, the India flood's latest grade is Green. Its own grade, Orange, is only the highest it ever reached. |
| `test_a_flood_response_survives_json_serialisation` | A flood response survives json serialisation. |
| `test_a_location_inside_a_known_wildfire_is_detected` | A location inside a known wildfire is detected. |
| `test_at_the_default_radius_both_los_angeles_fires_are_found` | Eaton's burned area is 36 km from the Palisades point, inside 50 km. |
| `test_a_wildfire_zone_is_the_burned_area_gdacs_publishes` | A wildfire zone is the burned area gdacs publishes. |
| `test_every_wildfire_detection_is_backed_by_its_gdacs_report` | Every wildfire detection is backed by its gdacs report. |
| `test_a_wildfire_counts_when_it_comes_within_the_callers_radius` | Santa Monica is 3.9 km from the edge of the Palisades burned area. |
| `test_the_burned_area_decides_not_the_circle_around_it` | Santa Monica is 9.9 km from the centre GDACS gives the fire, inside the 10.5 km fallback circle, but 3.9 km from any burned ground. |
| `test_a_wildfire_that_ended_before_the_window_is_not_fetched` | On 20 January the default 72-hour window starts on the 17th. Both fires were last dated 12 January, and GDACS no longer marks them as burning. |
| `test_a_wildfire_response_survives_json_serialisation` | A wildfire response survives json serialisation. |
| `test_one_worldwide_answer_serves_callers_in_different_places` | Asked about Tibet, then about the Aeolian Islands, USGS is asked once. |
| `test_a_repeated_request_asks_no_feed_at_all` | A repeated request asks no feed at all. |
| `test_a_cached_answer_reports_when_the_feed_actually_answered` | Raised in the review of part 1: a cached answer must not look current. |
| `test_while_gdacs_is_down_its_last_answer_stands_in_marked_stale` | GDACS publishes its list about once a day; for up to 6 hours an earlier answer stands in, with the time GDACS gave it. |
| `test_a_quiet_location_while_gdacs_is_down_is_an_error_not_an_all_clear` | Raised in the review of part 6. A list standing in may be missing a flood or fire GDACS has raised to Orange since, and a client reading only `disaster_detected` would never see that it was stale. With nothing found, the answer is a 502 rather than a `false` resting on it. |
| `test_a_request_made_as_midnight_passed_asks_each_feed_once` | Found while reviewing part 3. The request reads the clock at 23:59:58, and the feeds are asked a few seconds later, on the next day. Each shared answer still covers the request's whole seven-day window, so none is fetched twice. |
| `test_an_earthquake_answer_never_stands_in_once_usgs_is_down` | An earthquake answer never stands in once usgs is down. |
| `test_a_quiet_location_is_a_first_class_negative_answer` | A quiet location is a first class negative answer. |
| `test_each_gdacs_list_is_asked_for_its_own_event_type` | Each gdacs list is asked for its own event type. |
| `test_a_negative_answer_names_what_it_covers` | `false` covers earthquakes, floods and wildfires, and nothing else. |
| `test_any_feed_outage_with_nothing_found_is_an_error_not_an_all_clear` | Any feed outage with nothing found is an error not an all clear. |
| `test_an_earthquake_is_still_reported_while_gdacs_is_down` | A detection stands on its own feed; the dead one is named. |
| `test_a_flood_is_still_reported_while_the_wildfire_feed_is_down` | A flood is still reported while the wildfire feed is down. |
| `test_a_wildfire_is_still_reported_while_the_flood_feed_is_down` | A wildfire is still reported while the flood feed is down. |
| `test_a_nearby_flood_without_its_area_is_an_outage` | No area, no way to tell who is in the flood - so no `false` either. |
| `test_a_nearby_wildfire_without_its_burned_area_is_an_outage` | No burned area, no way to tell who is in the fire - so no `false` either. |
| `test_an_unreadable_feed_answer_is_an_outage_too` | An unreadable feed answer is an outage too. |
| `test_an_outage_does_not_leak_the_feed_error` | An outage does not leak the feed error. |
| `test_an_unexpected_failure_is_a_500_without_internals` | Nothing escapes the handler: a direct invoke has no router to catch it. |
| `test_a_request_that_runs_out_of_time_is_an_error_not_an_all_clear` | The feeds it did ask listed nothing. The one it did not might have. |
| `test_what_was_found_before_time_ran_out_is_still_reported` | What was found before time ran out is still reported. |
| `test_the_retry_finishes_what_the_first_request_started` | The answer that came in time is cached, and the feeds that were never asked are not paused - so `retryable` is true at once, not in a minute. |
| `test_a_cached_answer_needs_no_time` | A cached answer needs no time. |
| `test_a_nearby_flood_whose_area_did_not_come_in_time_is_an_error` | A nearby flood whose area did not come in time is an error. |
| `test_a_hung_feed_is_answered_before_the_function_is_killed` | On the real clock: the function has 1.7 s left, and USGS hangs. |
| `test_a_news_snippet_with_coordinates_is_rejected_without_touching_the_feeds` | Part 4 requires one mode; neither input may be silently ignored. |
| `test_an_unusable_query_is_a_400_that_says_why` | An unusable query is a 400 that says why. |
| `test_a_body_that_is_not_an_object_is_a_400` | A body that is not an object is a 400. |
| `test_the_router_reaches_the_real_handler` | `"service": "disaster_check"` in the body, as the issue specifies. |
| `test_a_direct_invoke_where_the_event_is_the_payload` | Another Lambda invoking this one sends no `body` wrapper. |
| `test_blank_optional_news_uses_actual_coordinate_feeds_through_unified_router` | Blank optional news uses actual coordinate feeds through unified router. |

> 55 test functions expand to 74 cases through parametrisation.

### `test_disaster_cross_check.py`

*Unit · issue #191 · 84 tests*

Disaster check part 5: the LLM cross-check - issue #191.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_hoax_with_no_feed_record_is_returned_unchanged_and_stays_unverified` | A hoax with no feed record is returned unchanged and stays unverified. |
| `test_an_unresolved_report_costs_no_model_call` | The issue: a non-detection must be cheap. Nothing for a model to compare against. |
| `test_a_matched_answer_with_no_events_is_not_cross_checked` | A matched answer with no events is not cross checked. |
| `test_an_unexpected_result_never_raises_and_costs_no_call` | Without status "matched", nothing was matched, whatever else is there. |
| `test_agreement_keeps_the_feed_grade` | Agreement keeps the feed grade. |
| `test_disagreement_drops_the_grade_one_step` | Disagreement drops the grade one step. |
| `test_disagreement_is_reported_not_resolved_silently` | The event stays - a feed listed it - and the conflict is visible. |
| `test_unsure_is_not_disagreement` | Unsure is not disagreement. |
| `test_a_later_event_disagreeing_does_not_move_the_top_grade_but_is_reported` | A later event disagreeing does not move the top grade but is reported. |
| `test_the_model_cannot_raise_a_grade` | The model cannot raise a grade. |
| `test_the_model_cannot_add_remove_or_edit_events` | The model cannot add remove or edit events. |
| `test_a_snippet_that_tries_to_instruct_the_model_cannot_make_a_detection` | Prompt injection is bounded: with no feed record, no model is even asked. |
| `test_an_injected_agreement_cannot_raise_a_grade` | Even when the model is fooled into "same", the feed's grade is the ceiling. |
| `test_the_snippet_cannot_close_its_own_data_block` | The snippet cannot close its own data block. |
| `test_a_long_snippet_is_bounded_in_the_prompt` | A long snippet is bounded in the prompt. |
| `test_model_notes_are_bounded` | Model notes are bounded. |
| `test_gemini_failing_falls_back_to_groq` | Gemini failing falls back to groq. |
| `test_an_unusable_reply_is_a_failed_attempt_and_the_next_model_is_asked` | An unusable reply is a failed attempt and the next model is asked. |
| `test_every_model_down_keeps_the_detection_and_the_feed_grade` | Every model down keeps the detection and the feed grade. |
| `test_a_provider_error_message_is_not_put_in_the_response` | Provider errors can quote keys and hosts; they belong in the log only. |
| `test_a_fenced_json_reply_is_accepted` | A fenced json reply is accepted. |
| `test_a_langchain_message_object_is_accepted` | A langchain message object is accepted. |
| `test_cross_check_never_raises_even_with_no_targets_configured` | Cross check never raises even with no targets configured. |
| `test_only_the_first_events_are_cross_checked` | Only the first events are cross checked. |
| `test_the_prompt_carries_the_record_and_the_claim` | The prompt carries the record and the claim. |
| `test_the_prompt_uses_part_4_field_names` | Part 4 calls the place reported_location and keeps the magnitude. |
| `test_the_model_sees_what_part_4_extracted` | The model sees what part 4 extracted. |
| `test_a_claim_missing_fields_still_builds_a_prompt` | A claim missing fields still builds a prompt. |
| `test_grade` | Grade. |
| `test_cross_check_over_a_recorded_usgs_answer` | Gaziantep on 6 February 2023, through check_location, then part 5. |
| `test_the_default_chain_is_gemini_then_groq` | The default chain is gemini then groq. |
| `test_the_default_model_call_uses_the_shared_factory_with_a_time_limit` | Review of #254: library defaults are no timeout and six retries for Gemini. |
| `test_the_default_model_call_passes_a_shorter_limit_through` | The default model call passes a shorter limit through. |
| `test_the_limits_keep_the_cross_check_well_inside_api_gateways_29_s` | The limits keep the cross check well inside api gateways 29 s. |
| `test_each_call_is_given_a_per_attempt_limit_that_fits_the_budget` | Each call is given a per attempt limit that fits the budget. |
| `test_a_slow_gemini_leaves_groq_only_the_time_that_is_left` | A slow gemini leaves groq only the time that is left. |
| `test_no_new_call_starts_once_the_budget_is_spent` | No new call starts once the budget is spent. |
| `test_running_out_of_time_keeps_the_detection_and_the_feed_grade` | Running out of time keeps the detection and the feed grade. |
| `test_every_event_in_an_answer_shares_one_budget` | Every event in an answer shares one budget. |
| `test_a_cross_check_on_its_own_gets_a_budget_of_its_own` | A cross check on its own gets a budget of its own. |
| `test_without_keys_the_default_path_reports_unavailable_not_an_error` | Locally, and in CI, there are no provider keys: the factory refuses. |
| `test_parse_verdict_rejects_anything_but_a_known_verdict_object` | Parse verdict rejects anything but a known verdict object. |
| `test_parse_verdict_normalises_case_and_whitespace` | Parse verdict normalises case and whitespace. |
| `test_without_time_left_the_cross_check_keeps_its_own_budget` | Without time left the cross check keeps its own budget. |
| `test_a_request_with_little_time_left_shortens_the_budget` | On top of a full 20 s request limit, 12 s more would pass 29 s. |
| `test_more_time_left_than_the_budget_does_not_lengthen_it` | More time left than the budget does not lengthen it. |
| `test_the_shorter_limit_also_stops_the_fallback` | The shorter limit also stops the fallback. |
| `test_too_little_time_left_calls_no_model_and_keeps_the_detection` | Too little time left calls no model and keeps the detection. |
| `test_an_unusable_time_left_counts_as_none_left_and_never_raises` | An unusable time left counts as none left and never raises. |
| `test_an_unresolved_answer_ignores_time_left` | An unresolved answer ignores time left. |
| `test_budget` | Budget. |

> 51 test functions expand to 84 cases through parametrisation.

### `test_disaster_deadline_integration.py`

*Integration · issue #191 · 2 tests*

No late I/O may populate a cache or turn deadline exhaustion into safety.

| Test | Behaviour it protects |
| --- | --- |
| `test_slow_ssm_lookup_respects_request_deadline_and_does_not_cache_late_key` | Slow ssm lookup respects request deadline and does not cache late key. |
| `test_geocoder_whole_body_timeout_is_sanitized_and_does_not_retry` | Geocoder whole body timeout is sanitized and does not retry. |

### `test_disaster_geocoding.py`

*Unit · issue #191 · 25 tests*

Geocoding transport, ambiguity and credential isolation.

| Test | Behaviour it protects |
| --- | --- |
| `test_unique_place_and_bounded_encoded_request` | Unique place and bounded encoded request. |
| `test_unknown_or_ambiguous_place_never_selects_first_result` | Unknown or ambiguous place never selects first result. |
| `test_malformed_geocoding_is_an_outage_not_unknown_location` | Malformed geocoding is an outage not unknown location. |
| `test_network_failures_are_sanitized_and_not_retried` | Network failures are sanitized and not retried. |
| `test_unreadable_json_is_unavailable` | Unreadable json is unavailable. |
| `test_credentials_unavailable_does_not_send_http_request` | Credentials unavailable does not send http request. |
| `test_key_is_loaded_lazily_from_parameter_store_and_cached` | Key is loaded lazily from parameter store and cached. |
| `test_missing_ssm_key_is_unavailable` | Missing ssm key is unavailable. |
| `test_ssm_errors_do_not_leak_credentials` | Ssm errors do not leak credentials. |

> 9 test functions expand to 25 cases through parametrisation.

### `test_disaster_metrics.py`

*Unit · issue #191 · 66 tests*

Monitoring for the disaster check - issue #191, part 10.

| Test | Behaviour it protects |
| --- | --- |
| `test_each_kind_of_answer_gets_its_own_outcome` | Each kind of answer gets its own outcome. |
| `test_the_path_says_which_query_was_made` | The path says which query was made. |
| `test_the_line_is_valid_cloudwatch_emf` | The line is valid cloudwatch emf. |
| `test_dimensions_stay_low_cardinality` | Each distinct dimension value is a separate, billed CloudWatch metric. |
| `test_duration_is_measured_around_the_handler` | Duration is measured around the handler. |
| `test_unavailable_and_stale_feeds_are_counted` | Unavailable and stale feeds are counted. |
| `test_cross_check_disagreements_and_outages_are_counted` | Cross check disagreements and outages are counted. |
| `test_a_coordinate_answer_has_no_cross_check_counts` | A coordinate answer has no cross check counts. |
| `test_detail_fields_are_recorded_for_logs_insights` | Detail fields are recorded for logs insights. |
| `test_the_error_code_is_recorded` | The error code is recorded. |
| `test_event_types_are_listed_once_each` | Event types are listed once each. |
| `test_no_location_snippet_or_extracted_text_is_logged` | No location snippet or extracted text is logged. |
| `test_request_coordinates_are_not_logged` | Request coordinates are not logged. |
| `test_the_response_is_returned_unchanged` | The response is returned unchanged. |
| `test_a_broken_record_never_breaks_the_request` | A broken record never breaks the request. |
| `test_a_broken_print_never_breaks_the_request` | A broken print never breaks the request. |
| `test_odd_responses_are_recorded_not_raised` | Odd responses are recorded not raised. |
| `test_a_handler_that_raises_is_counted_as_an_error_and_still_raises` | A handler that raises is counted as an error and still raises. |
| `test_the_decorator_keeps_the_handlers_name` | The decorator keeps the handlers name. |
| `test_a_real_detection_leaves_one_line` | A real detection leaves one line. |
| `test_a_real_feed_outage_is_counted_as_unavailable` | A real feed outage is counted as unavailable. |
| `test_the_router_leaves_exactly_one_line_too` | The router leaves exactly one line too. |
| `test_a_bad_request_is_counted` | A bad request is counted. |
| `test_a_non_text_snippet_is_a_news_request` | The handler sends these to the news path, where they fail with a 400. |
| `test_a_missing_or_blank_snippet_is_a_coordinate_request` | A missing or blank snippet is a coordinate request. |
| `test_path_agrees_with_the_handler` | Whichever path the real handler takes, the line names the same one. |
| `test_the_reviewers_example` | The reviewers example. |
| `test_checked_events_are_counted_so_the_alarm_has_a_denominator` | Checked events are counted so the alarm has a denominator. |
| `test_cross_check_checked_is_a_published_metric` | Cross check checked is a published metric. |

> 29 test functions expand to 66 cases through parametrisation.

### `test_disaster_news.py`

*Unit · issue #191 · 55 tests*

Part 4: extraction, conservative matching and Lambda integration.

| Test | Behaviour it protects |
| --- | --- |
| `test_precise_report_matches_one_record_from_recorded_usgs_response` | Precise report matches one record from recorded usgs response. |
| `test_worldwide_cache_is_filtered_by_epicentral_distance_and_report_time` | Worldwide cache is filtered by epicentral distance and report time. |
| `test_missing_or_ambiguous_time_is_unresolved_without_network` | Missing or ambiguous time is unresolved without network. |
| `test_publication_time_is_not_invented_as_the_event_time` | Publication time is not invented as the event time. |
| `test_unsupported_or_unsafe_prose_never_confirms_a_nearby_event` | Unsupported or unsafe prose never confirms a nearby event. |
| `test_unknown_or_ambiguous_place_is_unresolved` | Unknown or ambiguous place is unresolved. |
| `test_unusable_report_details_do_not_call_providers` | Unusable report details do not call providers. |
| `test_invalid_snippet_is_a_validation_error` | Invalid snippet is a validation error. |
| `test_invalid_publication_time_is_a_validation_error` | Invalid publication time is a validation error. |
| `test_occurrence_after_publication_is_inconsistent` | Occurrence after publication is inconsistent. |
| `test_timezone_offset_is_normalized` | Timezone offset is normalized. |
| `test_no_match_is_not_an_all_clear` | No match is not an all clear. |
| `test_nearby_unrelated_or_expired_events_cannot_confirm_the_report` | Nearby unrelated or expired events cannot confirm the report. |
| `test_multiple_matching_records_are_unresolved` | Multiple matching records are unresolved. |

> 14 test functions expand to 55 cases through parametrisation.

### `test_disaster_news_contract.py`

*Contract · issue #191 · 17 tests*

News-snippet routing, validation and provider failure response contracts.

| Test | Behaviour it protects |
| --- | --- |
| `test_provider_outage_preserves_502_without_all_clear_or_secrets` | Provider outage preserves 502 without all clear or secrets. |
| `test_unified_router_forwards_snippet_and_returns_object_body` | Unified router forwards snippet and returns object body. |
| `test_mixed_query_is_rejected_before_provider_calls` | Mixed query is rejected before provider calls. |
| `test_empty_optional_snippet_routes_to_coordinates_without_news_or_model` | Empty optional snippet routes to coordinates without news or model. |
| `test_invalid_non_string_snippets_with_coordinates_do_not_bypass_validation` | Invalid non string snippets with coordinates do not bypass validation. |

> 5 test functions expand to 17 cases through parametrisation.

### `test_disaster_news_gdacs.py`

*Integration · issue #191 · 77 tests*

Part 4 GDACS integration: recorded areas, safe uncertainty and API errors.

| Test | Behaviour it protects |
| --- | --- |
| `test_recorded_geometry_confirms_only_one_typed_active_record` | Recorded geometry confirms only one typed active record. |
| `test_iso_occurrence_point_matches_without_calendar_timezone` | Iso occurrence point matches without calendar timezone. |
| `test_non_unique_conflicting_or_inactive_records_do_not_confirm` | Non unique conflicting or inactive records do not confirm. |
| `test_center_circle_is_never_substituted_for_the_published_polygon` | Center circle is never substituted for the published polygon. |
| `test_recorded_green_flood_cannot_be_promoted_from_snippet_severity` | Recorded green flood cannot be promoted from snippet severity. |
| `test_unknown_or_ambiguous_geocoding_does_not_query_feeds` | Unknown or ambiguous geocoding does not query feeds. |
| `test_unusable_occurrence_time_never_calls_providers` | Unusable occurrence time never calls providers. |
| `test_required_provider_errors_are_502_with_no_all_clear_or_secrets` | Required provider errors are 502 with no all clear or secrets. |
| `test_only_required_feed_is_called_and_fetch_timestamp_is_honest` | Only required feed is called and fetch timestamp is honest. |
| `test_unified_router_preserves_object_body_and_gdacs_evidence` | Unified router preserves object body and gdacs evidence. |
| `test_relative_range_matches_active_polygon_only_with_trusted_metadata` | Relative range matches active polygon only with trusted metadata. |
| `test_publication_is_kept_separate_from_relative_reference` | Publication is kept separate from relative reference. |
| `test_expired_report_time_never_queries_feed` | Expired report time never queries feed. |
| `test_occurrence_after_publication_is_unresolved` | Occurrence after publication is unresolved. |
| `test_negation_and_conditional_area_reports_do_not_call_providers` | Negation and conditional area reports do not call providers. |
| `test_conflicting_types_and_extra_clauses_do_not_confirm` | Conflicting types and extra clauses do not confirm. |
| `test_flood_list_cannot_mislabel_a_wildfire_record` | Flood list cannot mislabel a wildfire record. |
| `test_flood_geometry_cannot_belong_to_a_different_disaster_type` | Flood geometry cannot belong to a different disaster type. |
| `test_ambiguous_location_names_do_not_select_first_place` | Ambiguous location names do not select first place. |

> 19 test functions expand to 77 cases through parametrisation.

### `test_disaster_news_time.py`

*Unit · issue #191 · 30 tests*

Deterministic occurrence ranges, explicit caller timezone and reference clock.

| Test | Behaviour it protects |
| --- | --- |
| `test_relative_phrase_produces_uncertainty_range_not_invented_instant` | Relative phrase produces uncertainty range not invented instant. |
| `test_ongoing_morning_is_capped_at_reference_and_not_wall_clock` | Ongoing morning is capped at reference and not wall clock. |
| `test_last_night_is_capped_when_reference_is_before_dawn` | Last night is capped when reference is before dawn. |
| `test_yesterday_uses_local_calendar_and_preserves_25_hour_dst_day` | Yesterday uses local calendar and preserves 25 hour dst day. |
| `test_calendar_date_preserves_23_hour_dst_day` | Calendar date preserves 23 hour dst day. |
| `test_relative_times_require_both_reference_and_timezone` | Relative times require both reference and timezone. |
| `test_invalid_or_future_reference_and_invalid_timezone_are_400_errors` | Invalid or future reference and invalid timezone are 400 errors. |
| `test_quake_range_requires_authoritative_match_not_invented_instant` | Quake range requires authoritative match not invented instant. |
| `test_requested_examples_extract_date_location_and_type` | Requested examples extract date location and type. |
| `test_extreme_old_reference_is_unresolved_without_datetime_overflow` | Extreme old reference is unresolved without datetime overflow. |

> 10 test functions expand to 30 cases through parametrisation.

### `test_disaster_news_workflow.py`

*Contract · issue #191 · 91 tests*

Complete Part 4 -> Part 5 contract through the real unified Lambda router.

| Test | Behaviour it protects |
| --- | --- |
| `test_actual_router_matches_then_uses_established_model_verdict_policy` | Actual router matches then uses established model verdict policy. |
| `test_gemini_failure_falls_back_to_groq_without_changing_authoritative_event` | Gemini failure falls back to groq without changing authoritative event. |
| `test_model_receives_resolved_range_and_timezone_instead_of_only_relative_text` | Model receives resolved range and timezone instead of only relative text. |
| `test_no_official_match_skips_model_and_retains_null_semantics` | No official match skips model and retains null semantics. |
| `test_multiple_official_candidates_do_not_select_first_or_ask_model` | Multiple official candidates do not select first or ask model. |
| `test_ambiguous_or_unknown_location_does_not_invoke_a_feed_or_model` | Ambiguous or unknown location does not invoke a feed or model. |
| `test_required_provider_error_stays_502_and_never_calls_model` | Required provider error stays 502 and never calls model. |
| `test_invalid_snippet_is_400_before_any_provider_or_model` | Invalid snippet is 400 before any provider or model. |
| `test_unsupported_missing_location_or_missing_time_remains_unverified` | Unsupported missing location or missing time remains unverified. |
| `test_coordinate_path_still_queries_all_feeds_and_never_calls_model` | Coordinate path still queries all feeds and never calls model. |
| `test_feed_phase_can_leave_too_little_model_time_without_losing_match` | Feed phase can leave too little model time without losing match. |
| `test_small_lambda_budget_reaches_model_as_remaining_per_attempt_time` | Small lambda budget reaches model as remaining per attempt time. |
| `test_exhausted_request_with_uncached_feed_returns_retryable_502` | Exhausted request with uncached feed returns retryable 502. |
| `test_explicit_timestamp_still_matches_without_reference_metadata` | Explicit timestamp still matches without reference metadata. |
| `test_published_time_alone_does_not_supply_missing_relative_context` | Published time alone does not supply missing relative context. |
| `test_conflicting_severity_does_not_reach_model` | Conflicting severity does not reach model. |
| `test_quake_range_start_is_inclusive_and_end_exclusive` | Quake range start is inclusive and end exclusive. |
| `test_quake_tolerance_does_not_match_an_event_after_publication` | Quake tolerance does not match an event after publication. |

> 18 test functions expand to 91 cases through parametrisation.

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

### `test_feed_cache.py`

*Unit · issue #191 · 23 tests*

The feed cache - issue #191, part 6.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_fresh_answer_is_reused_without_asking_again` | A fresh answer is reused without asking again. |
| `test_an_answer_past_its_fresh_time_is_fetched_again` | An answer past its fresh time is fetched again. |
| `test_answers_are_kept_by_key` | Answers are kept by key. |
| `test_a_failed_answer_is_never_stored` | A failed answer is never stored. |
| `test_after_a_failure_the_feed_is_not_asked_again_for_a_while` | Every caller in the pause is answered at once, not after a timeout. |
| `test_the_pause_after_a_failure_is_per_key` | The pause after a failure is per key. |
| `test_a_request_that_ran_out_of_time_does_not_pause_the_feed` | The feed never had its full time, so the next caller asks it. |
| `test_an_older_answer_stands_in_when_the_feed_fails` | Marked stale, with the time the feed actually answered. |
| `test_an_older_answer_stands_in_when_the_request_runs_out_of_time` | Marked stale, so it can report an event but never back a `false`. |
| `test_during_the_pause_an_older_answer_stands_in_at_once` | During the pause an older answer stands in at once. |
| `test_an_answer_past_the_stale_limit_does_not_stand_in` | An answer past the stale limit does not stand in. |
| `test_with_no_stale_limit_an_old_answer_never_stands_in` | The earthquake setting: an earthquake can happen at any minute. |
| `test_an_answer_that_came_back_unreadable_never_lets_an_older_one_stand_in` | The feed answered, so it may be saying something new - a flood the older answer does not have. Only a feed that could not be reached is stood in for. |
| `test_an_answer_is_stamped_when_it_arrived` | An answer is stamped when it arrived. |
| `test_a_stale_answer_leaves_the_stored_one_unmarked` | Once the feed answers again, nothing stale lingers. |
| `test_when_the_clock_goes_backwards_nothing_cached_is_trusted` | When the clock goes backwards nothing cached is trusted. |
| `test_when_the_clock_goes_backwards_an_old_answer_does_not_stand_in` | When the clock goes backwards an old answer does not stand in. |
| `test_the_least_recently_used_answer_is_dropped_first` | The least recently used answer is dropped first. |
| `test_clear_all_empties_every_cache` | Clear all empties every cache. |
| `test_earthquakes_are_cached_for_a_minute_and_never_served_stale` | Earthquakes are cached for a minute and never served stale. |
| `test_floods_are_cached_for_15_minutes_and_served_stale_up_to_6_hours` | Floods are cached for 15 minutes and served stale up to 6 hours. |
| `test_wildfires_are_cached_like_floods` | One shared list, and burned areas kept by fire and update. |
| `test_every_test_starts_with_every_cache_empty` | tests/conftest.py empties the caches around every test, whatever order the tests run in. This fails if that fixture stops applying to every test. |

### `test_gdacs_floods.py`

*Unit · issue #191 · 89 tests*

The GDACS flood adapter, replayed from recorded responses - issue #191, part 2.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_list_query_asks_for_floods_that_reached_orange_or_red` | From ten days before the longest window - seven days, so 6 October asks from 19 September - so a flood still running is not dropped for an end date that has not caught up with it, and one list serves every window. |
| `test_the_area_is_requested_by_id_and_only_the_affected_part` | The listing carries a geometry URL; it is not followed, and the full geometry (1.4 MB for this flood, against 200 KB) is not asked for. |
| `test_a_recorded_flood_becomes_a_feed_neutral_event` | A recorded flood becomes a feed neutral event. |
| `test_a_flood_that_has_eased_to_green_is_not_reported` | As recorded: both floods once reached Orange, and both are now Green. |
| `test_the_latest_grade_maps_onto_the_shared_severity_scale` | The lagrade maps onto the shared severity scale. |
| `test_a_running_flood_counts_whatever_its_end_date_says` | GDACS updates a running flood every one to nine days, and its end date is the date of the last update until then. A running flood is open-ended. |
| `test_an_area_published_as_a_single_polygon_is_read_too` | China's affected area is one Polygon, where India's is a MultiPolygon. |
| `test_positions_are_reduced_to_longitude_and_latitude` | An altitude is dropped rather than passed through: an unchecked NaN in it would make the whole response invalid JSON. |
| `test_the_evidence_link_is_built_from_the_ids_not_taken_from_the_payload` | The evidence link is built from the ids not taken from the payload. |
| `test_no_content_means_no_floods` | GDACS answers an empty search with 204 and no body. |
| `test_a_flood_that_ended_before_the_window_is_skipped` | A flood that ended before the window is skipped. |
| `test_a_nearby_flood_that_ended_before_the_window_is_not_fetched` | China, asked about from near China after it ended on 27 September. |
| `test_a_flood_too_far_away_is_not_fetched` | A flood too far away is not fetched. |
| `test_an_unreachable_list_raises` | An unreachable list raises. |
| `test_an_unreachable_area_raises` | An unreachable area raises. |
| `test_a_full_page_is_not_trusted` | GDACS pages at 100. A full page may have left a flood on the next. |
| `test_an_unreadable_list_raises_rather_than_reporting_nothing` | An unreadable list raises rather than reporting nothing. |
| `test_a_flood_that_cannot_be_trusted_fails_the_whole_answer` | A flood is not skipped for being unreadable: it might be the one covering the caller. |
| `test_an_area_that_cannot_be_trusted_fails_the_whole_answer` | GDACS answers a request for an unknown ID with another event's geometry, and a flood with no area cannot be placed - so neither is passed over quietly. |
| `test_an_area_answered_with_nothing_usable_fails` | An area answered with nothing usable fails. |
| `test_the_error_names_the_flood_that_could_not_be_read` | The error names the flood that could not be read. |
| `test_a_flood_without_an_id_is_still_named_in_the_error` | A flood without an id is still named in the error. |
| `test_the_error_names_the_flood_whose_area_could_not_be_read` | The error names the flood whose area could not be read. |
| `test_the_error_names_the_request_that_failed` | The error names the request that failed. |
| `test_the_flood_list_and_areas_are_reused_for_15_minutes` | The flood list and areas are reused for 15 minutes. |
| `test_after_15_minutes_the_list_is_fetched_again_but_the_area_is_not` | An affected area belongs to one update of one flood and never changes. |
| `test_no_floods_is_reused_too` | No floods is reused too. |
| `test_while_gdacs_is_down_the_last_list_stands_in_marked_stale` | While gdacs is down the last list stands in marked stale. |
| `test_during_the_pause_after_a_failure_gdacs_is_not_asked_again` | During the pause after a failure gdacs is not asked again. |
| `test_a_list_older_than_6_hours_does_not_stand_in` | A list older than 6 hours does not stand in. |
| `test_a_stale_list_cannot_place_a_flood_whose_area_was_never_fetched` | The list stands in, but the area of a flood nobody nearby has asked about yet cannot be fetched - so there is no answer, not a `false`. |
| `test_an_unreadable_list_is_not_cached` | An unreadable list is not cached. |
| `test_one_list_serves_every_window` | One list serves every window. |
| `test_a_request_that_read_the_clock_before_midnight_is_still_covered` | Found while reviewing part 3: a request reads the clock, and the list is fetched seconds later, after USGS has answered. Read at 23:59:58 and fetched at 00:00:03 the next day, a seven-day window must still fit inside the shared list, or the list is fetched a second time. |
| `test_the_last_list_stands_in_across_midnight` | The list fetched at 23:30 still stands in at 00:05 the next day. |
| `test_an_answer_that_came_back_unreadable_never_lets_the_old_list_stand_in` | GDACS answered, so it may be listing a flood the old list does not have. Reported as unavailable, not as the old list's "nothing". |
| `test_an_affected_area_stands_in_for_up_to_7_days` | An area belongs to one update of one flood and never changes. |
| `test_a_window_reaching_back_past_the_shared_list_is_asked_for_on_its_own` | A window reaching back past the shared list is asked for on its own. |
| `test_only_a_gdacs_that_could_not_be_reached_counts_as_unreachable` | Only a gdacs that could not be reached counts as unreachable. |

> 39 test functions expand to 89 cases through parametrisation.

### `test_gdacs_wildfires.py`

*Unit · issue #191 · 137 tests*

The GDACS wildfire adapter, replayed from recorded responses - issue #191, part 3.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_recorded_list_is_every_orange_and_red_fire_since_27_december_2024` | Pinned, so a re-recording that changes what the tests stand on fails here first. |
| `test_the_list_query_asks_for_wildfires_that_reached_orange_or_red` | From seven days before the longest window: on 10 January the window can reach back to the 3rd, so the list is asked from 27 December. |
| `test_only_the_fires_near_the_caller_have_their_burned_area_fetched` | Of 29 fires, the two in Los Angeles. Each area is asked for by ID, with `polygontype=area`: `Affected`, as floods are asked, returns only the centre. |
| `test_a_recorded_fire_becomes_a_feed_neutral_event` | A recorded fire becomes a feed neutral event. |
| `test_the_centre_gdacs_gives_can_lie_outside_the_burned_area` | It is 28 m outside here. The centre only decides which areas are fetched; the area decides who is in the fire. |
| `test_holes_in_a_burned_area_are_filled` | Unburned ground surrounded by fire is in the fire zone. |
| `test_a_burned_area_in_several_parts_keeps_every_part` | A burned area in several parts keeps every part. |
| `test_a_red_fire_as_recorded` | France, July 2026: 47,910 ha in two parts, one with 24 holes. |
| `test_a_fire_that_has_stopped_with_its_latest_grade_green_is_not_reported` | The fire's own grade is the highest it reached. Once it has stopped, its latest update's grade decides. |
| `test_a_burning_fire_that_eased_to_green_is_still_reported_at_its_own_grade` | Raised in the review of part 3. GDACS filters the list on a fire's own grade, so one that eased to Green at its latest update is still listed, and while it burns, people in its burned area are still in a fire. |
| `test_the_latest_grade_maps_onto_the_shared_severity_scale` | The lagrade maps onto the shared severity scale. |
| `test_a_burning_fire_counts_whatever_its_end_date_says` | While a fire burns, its end date trails real time by one to three days. A burning fire is open-ended. |
| `test_a_fire_burns_until_the_end_of_its_last_day` | Both Los Angeles fires were last dated 12 January. A window opening late that day still finds them; one opening after it does not, and their areas are not fetched. |
| `test_a_date_written_with_a_zone_ends_when_that_zones_day_ends` | GDACS writes dates without a zone today. If one comes with a zone, the day ends at that zone's midnight: 08:00 UTC for Los Angeles. |
| `test_a_fire_too_far_away_is_not_fetched` | A fire too far away is not fetched. |
| `test_positions_are_reduced_to_longitude_and_latitude` | An altitude is dropped rather than passed through: an unchecked NaN in it would make the whole response invalid JSON. |
| `test_the_evidence_link_is_built_from_the_ids_not_taken_from_the_payload` | The evidence link is built from the ids not taken from the payload. |
| `test_no_content_means_no_fires` | GDACS answers an empty search with 204 and no body. |
| `test_an_unreachable_list_raises` | An unreachable list raises. |
| `test_an_unreachable_burned_area_raises` | An unreachable burned area raises. |
| `test_a_full_page_is_not_trusted` | GDACS pages at 100. A full page may have left a fire on the next. |
| `test_an_unreadable_list_raises_rather_than_reporting_nothing` | An unreadable list raises rather than reporting nothing. |
| `test_a_fire_that_cannot_be_trusted_fails_the_whole_answer` | A fire is not skipped for being unreadable: it might be the one covering the caller. |
| `test_the_error_names_the_fire_that_could_not_be_read` | The error names the fire that could not be read. |
| `test_a_fire_without_an_id_is_still_named_in_the_error` | A fire without an id is still named in the error. |
| `test_the_error_names_the_fire_whose_burned_area_could_not_be_read` | The error names the fire whose burned area could not be read. |
| `test_the_error_names_the_request_that_failed` | The error names the request that failed. |
| `test_a_burned_area_that_cannot_be_trusted_fails_the_whole_answer` | Geometry for another event, or a fire with no area, cannot place the fire - so neither is passed over quietly. Holes are checked too, though they are filled. A later ring that is not inside the first is not a hole, and dropping it would drop burned ground. |
| `test_the_patch_beside_the_outline_is_inside_its_bounds` | So the test above proves more than a check on bounds alone could. |
| `test_inside_follows_the_even_odd_rule` | Inside follows the even odd rule. |
| `test_inside_agrees_with_the_distance_to_each_recorded_outline` | Across a grid over each outline, inside exactly where geometry.distance_to_area_km says the distance is zero. The grid points are the centres of its cells, so none lies on the outline itself, where either answer would do. |
| `test_every_recorded_hole_lies_inside_its_outline` | Every recorded hole lies inside its outline. |
| `test_a_burned_area_answered_with_nothing_usable_fails` | A burned area answered with nothing usable fails. |
| `test_the_fire_list_and_areas_are_reused_for_15_minutes` | The fire list and areas are reused for 15 minutes. |
| `test_after_15_minutes_the_list_is_fetched_again_but_the_areas_are_not` | A burned area belongs to one update of one fire and never changes. |
| `test_a_new_update_of_a_fire_fetches_its_own_burned_area` | A new update of a fire fetches its own burned area. |
| `test_a_new_update_without_its_burned_area_is_an_outage_not_the_older_area` | The older area is smaller: ground burned since would read as clear. |
| `test_no_fires_is_reused_too` | No fires is reused too. |
| `test_while_gdacs_is_down_the_last_list_stands_in_marked_stale` | While gdacs is down the last list stands in marked stale. |
| `test_during_the_pause_after_a_failure_gdacs_is_not_asked_again` | During the pause after a failure gdacs is not asked again. |
| `test_a_list_older_than_6_hours_does_not_stand_in` | A list older than 6 hours does not stand in. |
| `test_a_stale_list_cannot_place_a_fire_whose_burned_area_was_never_fetched` | The list stands in, but the area of a fire nobody nearby has asked about yet cannot be fetched - so there is no answer, not a `false`. |
| `test_an_unreadable_list_is_not_cached` | An unreadable list is not cached. |
| `test_one_list_serves_every_window` | One list serves every window. |
| `test_a_request_that_read_the_clock_before_midnight_is_still_covered` | A request reads the clock, then USGS and the flood list are fetched before this list. If midnight passes in between, the shared list must still reach back to the start of the longest window. |
| `test_the_last_list_stands_in_across_midnight` | The list fetched at 23:30 still stands in at 00:05 the next day. |
| `test_an_answer_that_came_back_unreadable_never_lets_the_old_list_stand_in` | GDACS answered, so it may be listing a fire the old list does not have. Reported as unavailable, not as the old list's "nothing". |
| `test_a_burned_area_stands_in_for_up_to_7_days` | An area belongs to one update of one fire and never changes. |
| `test_a_window_reaching_back_past_the_shared_list_is_asked_for_on_its_own` | A window reaching back past the shared list is asked for on its own. |
| `test_only_a_gdacs_that_could_not_be_reached_counts_as_unreachable` | Only a gdacs that could not be reached counts as unreachable. |

> 50 test functions expand to 137 cases through parametrisation.

### `test_generate_answer.py`

*Contract · issue #169 · 50 tests*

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
| `test_a_follow_up_question_is_answered_when_the_schema_has_moved` | The failure this issue is about. It must not reach the beneficiary. |
| `test_degrading_still_logs_the_failure_it_degraded_around` | A fallback that hides the outage from CloudWatch is how #169 lasted 13 days. |
| `test_the_degraded_flag_is_absent_on_a_healthy_call` | Nothing that does not care about degradation has to learn a new key. |
| `test_the_opening_call_has_no_question_to_fall_back_to_and_still_fails` | conversation_history is [] on the first click: there is nothing to answer. |
| `test_a_history_with_no_user_turn_does_not_fabricate_a_question` | A history with no user turn does not fabricate a question. |
| `test_a_blank_user_turn_is_not_a_question` | A blank user turn is not a question. |
| `test_a_request_that_does_not_exist_is_never_answered_from_the_history` | The owner check is what makes 404 a 404. Degrading past it is a leak. |
| `test_a_store_failure_carries_text_a_client_can_show` | So a dead end reads as "not right now" rather than as a broken page. |
| `test_the_presentable_message_is_not_called_answer` | It is never advice, so it must never land in a field rendered as advice. |
| `test_the_presentable_message_names_nothing_about_our_infrastructure` | The presentable message names nothing about our infrastructure. |
| `test_additional_info_answers_reach_the_model` | The join has run on every lookup since this endpoint was written. |
| `test_a_row_without_additional_info_leaves_the_description_untouched` | A row without additional info leaves the description untouched. |
| `test_malformed_additional_info_is_ignored_rather_than_raised` | It comes from another team's tables, so nothing about it is guaranteed. |
| `test_gender_and_age_are_passed_through_when_the_caller_sends_them` | The prompt builder has always accepted these; the handler never sent them. |
| `test_absent_gender_and_age_stay_absent` | Absent gender and age stay absent. |

> 44 test functions expand to 50 cases through parametrisation.

### `test_geometry.py`

*Unit · issue #191 · 11 tests*

Distances to published areas - issue #191, part 2.

| Test | Behaviour it protects |
| --- | --- |
| `test_a_point_inside_an_area_is_at_distance_zero` | A point inside an area is at distance zero. |
| `test_a_point_outside_is_at_the_distance_of_the_nearest_edge` | A point outside is at the distance of the nearest edge. |
| `test_a_point_beyond_a_corner_is_measured_to_the_corner` | A point beyond a corner is measured to the corner. |
| `test_a_point_in_a_hole_is_outside_and_measured_to_the_hole_edge` | Dry ground in the middle of a flood is not in the flood. |
| `test_a_multipolygon_is_measured_to_its_nearest_part` | A multipolygon is measured to its nearest part. |
| `test_a_ring_that_does_not_repeat_its_first_position_is_still_closed` | A ring that does not repeat its first position is still closed. |
| `test_an_area_across_the_antimeridian_is_measured_the_short_way` | Fiji's floods sit on the line: 179.9 and -179.9 are 22 km apart. |
| `test_positions_with_an_altitude_are_accepted` | Positions with an altitude are accepted. |
| `test_the_farthest_vertex_sets_the_covering_radius` | The farthest vertex sets the covering radius. |
| `test_anything_but_a_polygon_is_not_an_area` | Anything but a polygon is not an area. |
| `test_the_recorded_flood_agrees_with_measuring_every_vertex` | Against 11,568 real vertices: the edge distance can only be shorter than the nearest vertex, and with vertices this dense, barely. |

### `test_import_blast_radius.py`

*Integration · issue #169, #171 · 4 tests*

Cross-service blast radius at import time - issue #171.

| Test | Behaviour it protects |
| --- | --- |
| `test_importing_the_handler_module_does_not_import_the_database_driver` | psycopg2 must be imported lazily, inside the lookup that needs it. |
| `test_services_that_do_not_need_a_dependency_survive_it_being_broken` | Emergency Contacts must answer while the database driver is unusable. |
| `test_the_module_imports_without_any_api_key_configured` | No key is present in CI, and import must not depend on one. |

> 3 test functions expand to 4 cases through parametrisation.

### `test_model_fallback.py`

*Unit · issue #193 · 24 tests*

Unit contract for the shared model fallback chain (issue #193).

| Test | Behaviour it protects |
| --- | --- |
| `test_checked_in_chain_is_bounded_groq_then_gemini` | Checked in chain is bounded groq then gemini. |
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

> 13 test functions expand to 24 cases through parametrisation.

### `test_org_search_contract.py`

*Contract · issue #170 · 24 tests*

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
| `test_the_real_provider_list_is_groq_then_gemini` | The loop above is patched, so pin the production list separately. |
| `test_gemini_serves_the_request_when_groq_fails` | A Groq outage used to take the whole Organizations tab down. |
| `test_groq_is_used_alone_when_it_succeeds` | Groq is used alone when it succeeds. |
| `test_a_provider_returning_no_organizations_falls_through_to_the_next` | A provider returning no organizations falls through to the next. |
| `test_an_unconfigured_provider_is_skipped_not_fatal` | An unconfigured provider is skipped not fatal. |
| `test_every_provider_failing_raises_rather_than_returning_an_empty_success` | Every provider failing raises rather than returning an empty success. |
| `test_total_provider_failure_is_a_502_with_a_code_and_a_list` | Total provider failure is a 502 with a code and a list. |
| `test_description_is_required` | Description is required. |
| `test_missing_location_defaults_and_missing_subject_is_tolerated` | Missing location defaults and missing subject is tolerated. |
| `test_category_is_passed_through_to_the_search` | Category is passed through to the search. |
| `test_unified_router_reaches_search_orgs` | Unified router reaches search orgs. |

### `test_request_db_schema.py`

*Unit · issue #169 · 54 tests*

The SQL this service runs must match the live database - issue #169.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_help_request_table_is_plural` | `request` was renamed to `requests` in the live database on 2026-08-17. |
| `test_the_joined_tables_keep_their_singular_names` | Only the request table was in the rename set. |
| `test_the_query_reads_no_table_that_is_not_declared_here` | The complete list of another team's tables that we depend on. |
| `test_the_request_row_is_looked_up_by_its_current_owner_columns` | `req_user_id` became `creator_id`, and this is the test that caught it. |
| `test_the_owner_predicate_is_never_dropped` | The only thing between a caller and somebody else's help request. |
| `test_parameters_are_ordered_the_way_the_statement_names_them` | req_id first, then the user id once per owner column. |
| `test_the_table_name_can_be_corrected_without_a_release` | The DDL repository lags the live database, so this has to be operable. |
| `test_a_renamed_table_is_a_schema_mismatch_and_not_an_outage` | The distinction that would have caught this in a day instead of thirteen. |
| `test_a_renamed_column_is_also_a_schema_mismatch` | The announced `req_user_id -> creator_id` rename must land in this branch. |
| `test_a_database_that_is_down_is_still_a_retryable_outage` | The new branch must not swallow the case it was split out of. |
| `test_the_connection_is_released_when_the_statement_fails` | A mismatch fires on every single call, so a leak here exhausts the pool. |
| `test_the_live_layout_is_discovered_and_used` | The post-database#224 database: plural table, creator_id, beneficiary_id. |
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

> 45 test functions expand to 54 cases through parametrisation.

### `test_response_contract.py`

*Contract · issue #146, #169, #170 · 10 tests*

Pin the response contract the deployed web client depends on.

| Test | Behaviour it protects |
| --- | --- |
| `test_response_body_stays_an_object` | Response body stays an object. |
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

### `test_subject_generator.py`

*Unit · issue - · 13 tests*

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
| `test_prompt_keeps_concern_framing_rule` | Prompt keeps concern framing rule. |
| `test_prompt_keeps_no_status_word_rule` | Prompt keeps no status word rule. |
| `test_prompt_forbids_subject_label_in_output` | Prompt forbids subject label in output. |
| `test_prompt_includes_the_description` | Prompt includes the description. |

### `test_token_usage.py`

*- · issue #159 · 57 tests*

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
| `test_a_groq_failure_still_bills_the_gemini_retry` | The fallback path spends twice on one request. |
| `test_organization_search_reports_its_usage` | The service that could not report usage at all before #159. |
| `test_classification_counts_every_call_in_its_walk` | Classification is a loop, and the loop is the cost. |
| `test_classification_usage_survives_having_no_provider` | No key configured must still return the published (results, usage) pair. |
| `test_classification_logs_as_well_as_returns` | Classification is the one service that does both. |
| `test_invoke_provider_still_parses_after_the_chain_split` | The two-step form must return exactly what `| parser` used to. |
| `test_invoke_provider_captures_usage_from_the_message` | The whole point of the split: the AIMessage is no longer discarded. |
| `test_invoke_provider_works_without_an_accumulator` | Counting is opt-in; the default call path must not require it. |
| `test_model_name_falls_back_when_the_model_has_no_id` | A usage record with a blank model column is not worth logging. |
| `test_every_subject_branch_records_usage` | Every subject branch records usage. |
| `test_a_subject_falls_back_to_gemini_and_bills_both` | Groq answered, then failed to parse; Gemini was asked the same thing. |
| `test_subject_with_no_provider_logs_nothing_spent` | Subject with no provider logs nothing spent. |
| `test_output_token_details_without_reasoning_changes_nothing` | The details dict is present on plenty of non-reasoning responses. |
| `test_log_usage_never_raises_on_a_hostile_accumulator` | Telemetry failing must not take down the request that succeeded. |
| `test_answer_generation_with_no_provider_at_all` | No keys configured: Gemini raises, and the spend log is still emitted. |
| `test_both_providers_failing_on_a_long_description_still_reports` | The long-description branch has its own fallback pair. |
| `test_a_broken_extractor_is_logged_not_hidden` | A broken extractor is logged not hidden. |
| `test_an_unrecognised_response_warns` | A provider that stops reporting usage bills us exactly the same. |
| `test_recording_into_a_broken_accumulator_is_logged` | Recording into a broken accumulator is logged. |
| `test_an_unserialisable_record_degrades_to_totals_rather_than_vanishing` | Losing the labels is acceptable; losing the whole request is not. |

> 44 test functions expand to 57 cases through parametrisation.

### `test_usgs_earthquakes.py`

*Unit · issue #191 · 71 tests*

The USGS earthquake adapter, replayed from recorded responses - issue #191.

| Test | Behaviour it protects |
| --- | --- |
| `test_the_query_asks_usgs_for_every_earthquake_worldwide_in_the_longest_window` | No location is sent, and the answer reaches back seven days and an hour, the longest window allowed and a margin: one answer serves every caller. |
| `test_the_start_is_rounded_down_to_the_hour_in_utc` | USGS reads UTC, whatever zone the clock here is in. |
| `test_a_request_that_read_the_clock_before_the_hour_turned_is_still_covered` | Found while reviewing part 3: a request reads the clock, and the shared answer is fetched a moment later. Read at 11:59:59 and fetched at 12:00:01, a seven-day window must still fit inside that answer, or the request fetches a second one of its own. |
| `test_a_window_reaching_back_past_the_shared_answer_is_asked_for_on_its_own` | Not reachable through the service, whose longest window is the one the shared answer covers - but never answered from too short an answer. |
| `test_a_recorded_earthquake_becomes_a_feed_neutral_event` | A recorded earthquake becomes a feed neutral event. |
| `test_no_events_is_an_empty_answer_not_a_failure` | No events is an empty answer not a failure. |
| `test_events_before_the_window_are_left_out` | The query starts at the top of the hour; the window may start later. |
| `test_only_a_reviewed_solution_is_graded_high` | USGS publishes automatic solutions within minutes and revises them. |
| `test_a_review_status_written_in_capitals_still_counts` | The Pacific Tsunami Warning Center writes REVIEWED, as recorded on 20 October 2026. |
| `test_impact_radius_follows_the_documented_model` | Impact radius follows the documented model. |
| `test_impact_radius_is_capped` | The cap is also the search margin, so no event may exceed it. |
| `test_severity_bands` | Severity bands. |
| `test_a_second_request_within_a_minute_is_answered_from_the_cache` | A second request within a minute is answered from the cache. |
| `test_every_window_shares_one_answer_and_keeps_its_own_edge` | Every window shares one answer and keeps its own edge. |
| `test_the_pause_after_a_failure_covers_every_window` | A caller with another window does not wait out the timeout again. |
| `test_network_failures_count_as_unreachable` | Network failures count as unreachable. |
| `test_an_answer_that_came_back_unreadable_is_not_unreachable` | An answer that came back unreadable is not unreachable. |
| `test_after_a_minute_usgs_is_asked_again` | After a minute usgs is asked again. |
| `test_an_old_answer_never_stands_in_for_usgs` | An earthquake can happen at any minute, so no earthquake answer is ever reused once USGS stops answering. |
| `test_an_unreachable_feed_raises_rather_than_reporting_nothing` | An unreachable feed raises rather than reporting nothing. |
| `test_an_unreadable_answer_raises_rather_than_reporting_nothing` | An unreadable answer raises rather than reporting nothing. |
| `test_an_event_that_cannot_be_trusted_fails_the_whole_answer` | A feature that cannot be read is not skipped. |
| `test_the_error_names_the_earthquake_that_could_not_be_read` | Raised in the review of part 6: the answer is worldwide, so one unreadable event fails the feed for every caller, and the logged error has to lead to it. |
| `test_an_event_without_an_id_is_still_named_in_the_error` | An event without an id is still named in the error. |
| `test_an_answer_that_failed_is_not_cached` | An answer that failed is not cached. |

> 25 test functions expand to 71 cases through parametrisation.
