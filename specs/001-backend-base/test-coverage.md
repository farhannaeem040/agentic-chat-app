# Test Coverage: Backend Base

Every functional requirement in [spec.md](spec.md) maps to at least one automated test or a documented manual check (FR-028, NFR-MNT-001). Test paths are under `backend/tests/`; manual checks are sections of [quickstart.md](quickstart.md).

Run the automated tests with `docker compose run --rm app pytest`.

| FR | Automated tests (file :: test) | Manual check |
|----|--------------------------------|--------------|
| FR-001 | `unit/test_config.py` :: `test_missing_required_key_names_the_key`, `test_invalid_value_names_the_key_and_rule_but_not_the_value`; `unit/test_startup.py` :: `test_unreachable_database_stops_startup` | Quickstart 3 |
| FR-002 | Retired 2026-10-27: `.env.example` removed (constitution v1.1.0); keys documented in [contracts/configuration.md](contracts/configuration.md) | Quickstart 3 (`git check-ignore .env`) |
| FR-003 | `unit/test_health_without_database.py` :: `test_liveness_answers_without_database`; `integration/test_health.py` :: `test_liveness` | Quickstart 1, 2 |
| FR-004 | `unit/test_health_without_database.py` :: `test_readiness_reports_not_ready_quickly`; `integration/test_health.py` :: `test_readiness_when_database_is_up` | Quickstart 2 |
| FR-005 | Both health test files, parametrized over `/healthz`, `/readyz`, `/api/v1/healthz`, `/api/v1/readyz` | Quickstart 1 |
| FR-006 | `unit/test_request_context.py` :: `test_every_response_has_id_and_security_headers`, `test_preflight_has_id_and_security_headers` | Quickstart 1 |
| FR-007 | `unit/test_request_context.py` :: `test_preflight_from_the_app_origin_is_allowed`, `test_preflight_from_another_origin_is_refused`; `unit/test_config.py` (`APP_ORIGIN` rule) | |
| FR-008 | `unit/test_layers.py` :: `test_api_and_services_never_import_sqlalchemy`, `test_api_imports_db_only_for_the_readiness_ping` | |
| FR-009 | `unit/test_log_format.py` :: `test_every_line_has_the_required_fields`, `test_extra_data_is_merged_at_top_level_and_masked` | Quickstart 4 |
| FR-010 | `unit/test_log_files.py` :: `test_development_writes_a_rotating_file`, `test_old_log_files_are_deleted_at_setup`, `test_production_writes_no_file` | Quickstart 4 (`logs/backend.log`) |
| FR-011 | `unit/test_config.py` :: `test_lower_case_log_level_is_accepted_in_development`, `test_defaults_match_the_contract`, invalid `LOG_LEVEL` case | |
| FR-012 | `unit/test_request_context.py` :: `test_valid_request_id_is_echoed`, `test_invalid_request_id_is_replaced`, `test_not_found_and_method_not_allowed_use_the_error_shape`, `test_readiness_failure_carries_the_request_id`; `unit/test_errors.py` (all) | Quickstart 4 |
| FR-013 | `unit/test_request_context.py` :: `test_info_request_line_has_sizes_but_no_body`, `test_health_checks_are_logged_at_info` | Quickstart 4 |
| FR-014 | `unit/test_request_context.py` :: `test_info_request_line_has_sizes_but_no_body`, `test_debug_detail_line_masks_secret_headers`, `test_debug_detail_line_cuts_large_bodies` | Quickstart 4 |
| FR-015 | `unit/test_config.py` :: `test_debug_is_refused_in_production`, `test_debug_is_refused_when_app_env_is_absent`; `unit/test_log_files.py` :: `test_debug_startup_warning`, `test_no_warning_at_info` | Quickstart 3, 4 |
| FR-016 | `unit/test_masking.py` (all); `unit/test_log_format.py` :: `test_secret_in_message_is_masked`, `test_exception_has_traceback_and_is_masked`; `unit/test_request_context.py` :: `test_debug_detail_line_masks_secret_headers` | Quickstart 4 |
| FR-017 | `unit/test_request_context.py` :: `test_unhandled_error_is_logged_and_answered_generically` | |
| FR-018 | `unit/test_log_format.py` :: `test_security_logger_lines_are_tagged` | |
| FR-019 | Every integration test runs through the Compose stack | Quickstart 1 |
| FR-020 | | Quickstart 1 (`db` healthy before `app` starts) |
| FR-021 | | Quickstart 1 (`docker compose port db 5432` shows `127.0.0.1:5434` and nothing on `0.0.0.0`) |
| FR-022 | | Quickstart 5 (`down` and `up --build` keep rows) |
| FR-023 | `integration/test_migrations.py` :: `test_running_migrations_again_changes_nothing`, `test_models_match_the_migrated_database`, `test_failing_revision_leaves_nothing_behind`; `unit/test_startup.py` :: `test_failing_migration_stops_startup` | Quickstart 5 |
| FR-024 | `integration/test_migrations.py` :: `test_first_migration_creates_the_tables` | Quickstart 5 |
| FR-025 | `integration/test_schema_rules.py` :: `test_deleting_a_thread_deletes_its_messages`, `test_message_needs_an_existing_thread`, `test_client_message_id_is_unique_within_a_thread`, `test_same_client_message_id_is_rejected_across_threads_of_one_owner` (renamed and reversed by feature 002, [002 test-coverage](../002-model-and-stream/test-coverage.md)), `test_messages_without_client_id_never_collide` | |
| FR-026 | `integration/test_migrations.py` :: `test_first_migration_inserts_the_development_user`, `test_running_migrations_again_changes_nothing`; `integration/test_schema_rules.py` :: `test_thread_needs_an_owner`, `test_thread_owner_must_exist`, `test_login_identifier_is_unique_regardless_of_case` | Quickstart 5 |
| FR-027 | `integration/test_test_database.py` (all); `unit/test_no_keys_needed.py` :: `test_app_starts_without_any_provider_key` | Quickstart 6 (offline, development rows unchanged) |
| FR-028 | This file | |
