# Test Coverage: Model and Stream

Every functional requirement and success criterion in [spec.md](spec.md) maps to at least one automated test or a documented manual check (FR-028, NFR-MNT-001). Test paths are under `backend/tests/`; manual checks are sections of [quickstart.md](quickstart.md). Every automated test uses the `fake` provider: no network, no key, no cost.

Run the automated tests with `docker compose run --rm app pytest` (278 tests, about 25 seconds).

## Functional requirements

| FR | Automated tests (file :: test) | Manual check |
|----|--------------------------------|--------------|
| FR-001 | `unit/test_config.py` :: `test_llm_provider_defaults_to_ollama`, `test_llm_provider_is_accepted_in_any_letter_case`; `unit/test_model_config.py` :: `test_repository_file_is_valid_for_every_provider`, `test_selected_entry_is_returned`; `unit/test_providers.py` :: `test_ollama_is_built_with_the_entrys_settings`, `test_openai_is_built_without_retries_and_with_a_timeout`, `test_anthropic_is_built_without_retries_and_with_a_timeout`, `test_fake_is_built_with_the_default_script` | Quickstart 2 |
| FR-002 | `unit/test_model_config.py` :: `test_repository_file_defaults_to_qwen_on_ollama`, `test_ollama_base_url_setting_overrides_the_file`; `unit/test_config.py` :: `test_empty_ollama_base_url_means_use_the_file`, `test_ollama_base_url_is_kept_as_given`, `test_ollama_base_url_must_be_http` | Quickstart 2 and 3 (a real answer from `qwen3.5:4b` reached at `host.docker.internal`) |
| FR-003 | `unit/test_config.py` :: `test_unknown_llm_provider_lists_the_allowed_values`; `unit/test_model_config.py` :: `test_missing_file_is_reported`, `test_unknown_key_is_reported`, `test_missing_field_is_reported`, `test_wrong_type_names_the_rule_but_not_the_value`, `test_no_entry_for_the_selected_provider`, `test_empty_api_key_is_reported_without_any_value`; `unit/test_startup.py` :: `test_bad_model_configuration_stops_before_anything_else` | Quickstart 2 steps 3 and 4 |
| FR-004 | `unit/test_layers.py` :: `test_only_llm_imports_provider_packages`, `test_db_never_imports_llm`; `unit/test_providers.py` :: `test_classify_error` | |
| FR-005 | `unit/test_fake_model.py` (all); `integration/test_chat_stream.py` :: `test_a_fake_model_never_needs_the_network` | |
| FR-006 | `unit/test_config.py` :: `test_tracing_is_refused_in_production`, `test_tracing_needs_its_api_key`, `test_tracing_is_allowed_in_development_and_its_key_is_a_secret`, `test_tracing_is_off_by_default`; `unit/test_tracing.py` (all) | Quickstart 2 step 6 |
| FR-007 | Retired 2026-10-27: `.env.example` removed (constitution v1.1.0); the new keys are documented in [contracts/configuration.md](contracts/configuration.md) | |
| FR-008 | `integration/test_chat_stream.py` :: `test_a_message_streams_run_started_deltas_and_done` | Quickstart 3 |
| FR-009 | `integration/test_chat_stream.py` :: `test_a_message_streams_run_started_deltas_and_done`, `test_an_empty_answer_still_ends_with_done`, `test_a_model_failure_mid_stream_ends_with_one_error_event`; `unit/test_sse_format.py` (all) | Quickstart 3 |
| FR-010 | `unit/test_stream_answer.py` :: `test_a_rate_limit_is_not_retried`, `test_a_general_failure_is_not_retried`; `integration/test_chat_stream.py` :: `test_a_model_failure_mid_stream_ends_with_one_error_event`, `test_a_rate_limit_has_its_own_category`, `test_an_unexpected_failure_in_our_code_is_an_internal_error`; `unit/test_sse_format.py` :: `test_done_and_error_payloads_match_the_contract` | Quickstart 3 (Ollama not running) |
| FR-011 | `unit/test_chat_request.py` (all); `unit/test_body_limit.py` (all); `integration/test_chat_stream.py` :: `test_invalid_requests_are_rejected_and_nothing_is_saved` | Quickstart 3 (8,001 characters, whitespace only) |
| FR-012 | `unit/test_chat_request.py` :: `test_invalid_request_is_a_422_without_the_text`; `unit/test_errors.py` :: `test_api_error_uses_the_error_shape_without_details`, `test_api_error_with_details_adds_them`; `integration/test_duplicates.py`; `integration/test_run_rules.py` | Quickstart 3, 4 |
| FR-013 | `integration/test_chat_stream.py` :: `test_stream_headers_stop_buffering` | Quickstart 3 (`curl -N` shows events as they arrive) |
| FR-014 | `integration/test_stream_timing.py` :: `test_run_started_arrives_within_500_ms`, `test_each_delta_follows_its_chunk_within_150_ms` | |
| FR-015 | `unit/test_stream_answer.py` :: `test_two_transient_failures_are_retried_then_the_answer_streams`, `test_a_third_transient_failure_becomes_a_model_error`, `test_no_retry_once_text_has_been_streamed`; `unit/test_providers.py` (60-second timeouts, no SDK retries); `integration/test_chat_stream.py` :: `test_the_run_limit_ends_the_run_and_keeps_the_partial_text`, `test_an_unreachable_provider_is_retried_then_reported` | Quickstart 3 (Ollama not running) |
| FR-016 | `unit/test_model_input.py` (all); `integration/test_chat_stream.py` :: `test_the_model_receives_the_earlier_turns` | |
| FR-017 | `integration/test_chat_saving.py` :: `test_a_send_saves_the_thread_and_both_messages`, `test_a_thread_that_is_not_the_users_is_not_found`, `test_saved_rows_are_found_by_their_owner_only`; `integration/test_queries.py` :: `test_get_thread_returns_none_for_missing_and_other_users_threads`, `test_list_thread_messages_keeps_turns_in_order_and_hides_other_users` | Quickstart 4 |
| FR-018 | `integration/test_chat_saving.py` :: `test_a_send_saves_the_thread_and_both_messages`, `test_a_send_to_an_existing_thread_moves_its_last_activity`; `integration/test_queries.py` :: `test_add_turn_saves_both_messages_with_the_given_ids`, `test_touch_thread_moves_last_activity_forward` | Quickstart 4 |
| FR-019 | `integration/test_chat_saving.py` :: `test_the_answer_is_saved_as_it_grows`, `test_a_send_saves_the_thread_and_both_messages`; `integration/test_queries.py` :: `test_save_and_finish_change_only_a_streaming_message` | Quickstart 4 |
| FR-020 | `integration/test_duplicates.py` (all); `integration/test_schema_rules.py` :: `test_same_client_message_id_is_rejected_across_threads_of_one_owner`, `test_two_owners_may_use_the_same_client_message_id`; `integration/test_queries.py` :: `test_add_turn_with_a_used_client_id_raises_duplicate`; `integration/test_migrations.py` :: `test_revision_0002_fills_owner_and_seq_for_existing_rows` | Quickstart 4 |
| FR-021 | `integration/test_stop.py` (all) | Quickstart 5 steps 1 and 2 |
| FR-022 | `integration/test_run_rules.py` (all); `integration/test_duplicates.py` :: `test_a_repeat_while_the_first_run_streams_is_run_active` | Quickstart 5 steps 3 and 6 |
| FR-023 | `integration/test_disconnect.py` :: `test_closing_the_connection_cancels_the_run` (ASGI 2.3 and 2.4) | Quickstart 5 step 4 |
| FR-024 | `integration/test_restart_repair.py` (all); `unit/test_startup.py` :: `test_startup_repairs_interrupted_runs_after_migrations`, `test_a_failing_repair_stops_startup` | Quickstart 5 step 5 |
| FR-025 | `integration/test_stop.py` :: `test_stop_racing_normal_completion_gives_exactly_one_final_status`; `integration/test_disconnect.py` :: `test_disconnect_racing_completion_gives_exactly_one_final_status`; `integration/test_queries.py` :: `test_save_and_finish_change_only_a_streaming_message` | |
| FR-026 | `integration/test_run_logging.py` (all); `unit/test_stream_answer.py` :: `test_two_transient_failures_are_retried_then_the_answer_streams` | Quickstart 6 |
| FR-027 | `unit/test_route_docs.py` (all) | Code review of `backend/app/api/chat.py` |
| FR-028 | This file | |

## Success criteria

| SC | Automated tests | Manual check |
|----|-----------------|--------------|
| SC-001 | `unit/test_model_config.py` :: `test_repository_file_is_valid_for_every_provider`; `unit/test_startup.py` :: `test_startup_logs_the_provider_and_models` | Quickstart 2 |
| SC-002 | `integration/test_stream_timing.py` :: `test_run_started_arrives_within_500_ms`; `integration/test_chat_stream.py` :: `test_a_message_streams_run_started_deltas_and_done` | Quickstart 3 |
| SC-003 | Every stream test in `integration/test_chat_stream.py`, `test_stop.py`, `test_run_rules.py` checks the single final event | |
| SC-004 | `integration/test_duplicates.py` :: `test_ten_repeats_leave_exactly_one_user_message`; `integration/test_chat_saving.py` :: `test_a_send_saves_the_thread_and_both_messages` | Quickstart 4 |
| SC-005 | `integration/test_stop.py` :: `test_stop_ends_the_stream_within_a_second_and_keeps_the_text` | Quickstart 5 step 1 |
| SC-006 | `integration/test_run_rules.py` :: `test_a_second_send_during_a_run_is_refused_and_the_first_continues` | Quickstart 5 step 3 |
| SC-007 | `integration/test_disconnect.py`; `integration/test_restart_repair.py` | Quickstart 5 steps 4 and 5 |
| SC-008 | `integration/test_run_logging.py` :: `test_info_lines_never_hold_content`, `test_debug_lines_hold_the_prompt_and_the_answer`, `test_a_provider_key_is_masked_in_every_line` | Quickstart 6 |
| SC-009 | The whole suite: offline, `fake` only, about 25 seconds | |

## Manual checks

Run on 2026-10-26 (T074) against a separate container built from this branch (port 8091, a throwaway database), not the developer's running stack:

| Quickstart section | Result |
|--------------------|--------|
| 2. Configuration | `fake` and `ollama` reported at startup; `LLM_PROVIDER=gemini`, an empty `OPENAI_API_KEY`, and tracing in production each stopped startup with exit code 1 and the documented message, no value shown |
| 3. Stream (`fake`) | First byte after 56 ms; 75 `text_delta` events 0.1 s apart; `done complete`; the no-buffering headers and the sent `X-Request-ID` returned. 8,001 characters: 422; unknown thread: 404 |
| 3. Stream (`ollama`, `qwen3.5:4b`) | "The capital of France is Paris." in 7 deltas, then `done complete`. First text 10.5 s on a cold model, 0.8 s once loaded. Ollama unreachable (wrong port): 2 retries logged as `ConnectError`, then `error model_error` after 1.6 s; `/readyz` still ready |
| 4. Saving | Repeating the first request: `409 duplicate_message` with the first send's thread and message IDs |
| 5. Stop and run rules | Stop mid-stream: `{"stopped": true}`, the stream ended with `done stopped`, saved text equal to the streamed text (64 characters); stop again: `{"stopped": false}`. Disconnect after 1 s: saved `error` with partial text, `end_reason` `disconnect`. Container restarted mid-run: `interrupted runs repaired` with count 1, the message `error` with its partial text, no message left `streaming` |
