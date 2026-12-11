GO ?= go
DE_PORT ?= 8033
FG_PORT ?= 8080
.PHONY: bootstrap init-de dev-api dev-api-de dev-de dev-ui fg-de-smoke check check-de check-abc-seed check-abc-composition check-r14-continuation check-host-compile check-host-session check-host-session-live validate-fg-ae-status build-cognara-server

bootstrap:
	python3 scripts/import-source.py

init-de:
	cd ontoexec && python3 -m app.init_db

# Host-free Cognara F/G entry (#432). Requires COGNARA_FORMAL_ENABLED + AuthKit; no WeKnora cmd/server.
# cognara_standalone omits WeKnora AgentEngine (Phase 3) and uses the Cognara-native tool loop (Phase 3b).
build-cognara-server: bootstrap
	cd backend/platform && $(GO) build -tags=nomsgpack,cognara_standalone -o .devdata/cognara-server ./cmd/cognara-server

dev-api: bootstrap init-de
	cd backend/platform && $(GO) run ./cmd/cognara-dev --demo

# 终端 B：F/G API，认知后端指向本机 D/E（fg_api）。需与 dev-de 共用 COGNARA_SERVICE_TOKEN。
dev-api-de: bootstrap
	@test -n "$$COGNARA_SERVICE_TOKEN" || (echo 'Set COGNARA_SERVICE_TOKEN (same value as dev-de)' >&2; exit 1)
	cd backend/platform && DE_FG_URL=http://127.0.0.1:$(FG_PORT) $(GO) run ./cmd/cognara-dev --demo --port=$(FG_PORT) --cognitive-url=http://127.0.0.1:$(DE_PORT)

# 终端 A：D/E 兼容入口（公开 D/E 契约 + F/G internal 契约，无 mock 路由）。
dev-de: init-de
	@test -n "$$COGNARA_SERVICE_TOKEN" || (echo 'Set COGNARA_SERVICE_TOKEN' >&2; exit 1)
	@test -n "$$DE_FG_URL" || (echo 'Set DE_FG_URL=http://127.0.0.1:$(FG_PORT) when F/G is on dev-api-de' >&2; exit 1)
	cd ontoexec && python3 -m pip install -q -r requirements.txt && python3 -m uvicorn app.compat_api:app --host 127.0.0.1 --port $(DE_PORT)

fg-de-smoke: bootstrap build-dev
	python3 -m pip install -q -r ontoexec/requirements.txt httpx
	@test -n "$$COGNARA_SERVICE_TOKEN" || (echo 'Set COGNARA_SERVICE_TOKEN' >&2; exit 1)
	python3 ontoexec/scripts/fg_de_smoke.py

.PHONY: fg-de-smoke-integrated
fg-de-smoke-integrated: bootstrap build-dev
	python3 -m pip install -q -r ontoexec/requirements.txt httpx
	@test -n "$$COGNARA_SERVICE_TOKEN" || (echo 'Set COGNARA_SERVICE_TOKEN' >&2; exit 1)
	FG_DE_SMOKE_INTEGRATED=1 python3 ontoexec/scripts/fg_de_smoke.py

check-de:
	python3 scripts/validate-fg-execution-profile.py
	python3 scripts/validate-fg-contract-freeze.py
	python3 scripts/validate-fg-ae-implementation-status.py
	python3 -m pip install -q -r ontoexec/requirements.txt pytest
	DE_STARTUP_BOOTSTRAP=1 python3 -m pytest -q ontoexec/tests/test_compat_api.py ontoexec/tests/test_fg_contract_freeze.py ontoexec/tests/test_fg_boundary.py ontoexec/tests/test_fg_asset_context_contract.py ontoexec/tests/test_fg_internal_routes.py ontoexec/tests/test_fg_validation_fixtures.py ontoexec/tests/test_fg_events.py ontoexec/tests/test_fg_event_receipts.py ontoexec/tests/test_fg_completion_event_identity.py ontoexec/tests/test_fg_completion_event_pair.py ontoexec/tests/test_fg_completion_event_recovery.py ontoexec/tests/test_fg_direct_completion_events.py ontoexec/tests/test_fg_post_enqueue_failure.py ontoexec/tests/test_fg_outbox_metrics.py ontoexec/tests/test_fg_outbox_inspect.py ontoexec/tests/test_fg_event_worker.py ontoexec/tests/test_fg_event_credentials.py ontoexec/tests/test_fg_event_batches.py ontoexec/tests/test_fg_outbox_concurrency.py ontoexec/tests/test_fg_callback_unreachable.py ontoexec/tests/test_fg_execution_lookup.py ontoexec/tests/test_fg_execution_cancel.py ontoexec/tests/test_fg_execution_cancel_completed.py ontoexec/tests/test_fg_execution_cancel_inflight.py ontoexec/tests/test_fg_cancel_idempotent.py ontoexec/tests/test_fg_cancel_intent_lookup.py ontoexec/tests/test_fg_cancel_intent_unknown.py ontoexec/tests/test_fg_async_abort.py ontoexec/tests/test_fg_async_tasks.py ontoexec/tests/test_fg_async_tasks_e2e.py ontoexec/tests/test_fg_async_tasks_idempotent.py ontoexec/tests/test_fg_async_task_lookup.py ontoexec/tests/test_fg_async_task_idempotency_lookup.py ontoexec/tests/test_fg_async_task_lookup_failed.py ontoexec/tests/test_fg_validate_delay.py ontoexec/tests/test_fg_service_correlation.py
	DE_STARTUP_BOOTSTRAP=1 python3 -m pytest -q ontoexec/tests/test_fg_async_task_security.py ontoexec/tests/test_fg_async_fixture_isolation.py ontoexec/tests/test_fg_recovery_security.py ontoexec/tests/test_fg_cancel_security.py ontoexec/tests/test_fg_async_restart.py ontoexec/tests/test_fg_sync_restart.py ontoexec/tests/test_fg_direct_journal.py ontoexec/tests/test_fg_direct_restart_http.py
	python3 scripts/validate-r02-de-fg-api-matrix.py
	python3 scripts/validate-r02-r18-doc-sync.py
	@if [ "$${FG_DE_CHECK_INTEGRATED_ORDERS:-0}" = "1" ]; then \
		python3 ontoexec/scripts/check_fg_integrated_orders.py; \
	fi

check-r14-continuation: bootstrap
	cd backend/platform && $(GO) test -tags=nomsgpack -count=1 ./internal/platform/adapters/runtime -run '^TestContinuation'
	cd backend/platform && $(GO) test -tags=nomsgpack -count=1 ./internal/platform/api -run '^TestModelContinuation' -timeout=5m

check-abc-seed:
	python3 scripts/validate-abc-seed-sql.py
	python3 -m pytest -q modules/ontologymodel/backend/tests/unit/test_abc_seed_sql.py

check-abc-composition:
	PYTHONPATH=modules/ontologymodel:modules/ontologymodel/backend/src python3 -m pytest -q modules/ontologymodel/backend/tests/contract/test_abc_composition.py

validate-fg-ae-status:
	python3 scripts/validate-fg-ae-implementation-status.py

# Compile-only compatibility gate for the pinned upstream host. It does not start
# production containers or claim Session/runtime wiring is complete.
check-host-compile: bootstrap
	cd backend/platform && $(GO) test -tags=nomsgpack -run '^$$' ./internal/container ./internal/handler/session ./cmd/server

# Exercise the pinned upstream Session handler and SessionService without
# starting the production server or requiring a production database.
check-host-session: bootstrap
	cd backend/platform && $(GO) test -tags=nomsgpack -count=1 ./internal/handler/session
	cd backend/platform && $(GO) test -tags=nomsgpack -count=1 -run 'Session' ./internal/application/service

# Exercise the actual pinned cmd/server over HTTP with temporary SQLite. This
# remains an optional local gate until CI has the full CGO host dependency set.
check-host-session-live: bootstrap
	@test -n "$$COGNARA_HOST_BINARY" || (echo 'Set COGNARA_HOST_BINARY to a built cmd/server binary' >&2; exit 1)
	python3 scripts/check-weknora-host-session.py "$$COGNARA_HOST_BINARY"

.PHONY: check-host-session-live-fg check-host-formal-live
check-host-session-live-fg: bootstrap
	mkdir -p backend/platform/.devdata
	cd backend/platform && $(GO) test -tags=nomsgpack -c -o .devdata/r15-weknora-host-fixture ./cmd/server
	python3 scripts/check-weknora-host-session.py --fg-fixture backend/platform/.devdata/r15-weknora-host-fixture

# Build and exercise the real production cmd/server binary in both default
# fail-closed mode and COGNARA_FORMAL_ENABLED=true formal DI wiring mode.
check-host-formal-live: bootstrap
	mkdir -p backend/platform/.devdata
	cd backend/platform && $(GO) build -tags=nomsgpack -o .devdata/r15-weknora-server ./cmd/server
	cd backend/platform && $(GO) build -tags=nomsgpack -o .devdata/r15-cognara-migrate-revocations ./cmd/cognara-migrate-revocations
	python3 scripts/check-weknora-host-session.py backend/platform/.devdata/r15-weknora-server
	python3 scripts/check-weknora-host-session.py --formal-env --revocation-migrator backend/platform/.devdata/r15-cognara-migrate-revocations backend/platform/.devdata/r15-weknora-server

.PHONY: check-r14-hard-exit check-r19-dual-process
check-r14-hard-exit: bootstrap
	cd backend/platform && COGNARA_REQUIRE_FG_DE_TESTS=1 $(GO) test -tags=nomsgpack -count=1 -timeout=15m -v \
		-run '^Test(PreparedModelAnswerSIGKILLRecoveryWithRealDE|ModelContinuationSIGKILLBeforeFinalAnswerWithRealDE|ResumeLeaseSIGKILLWaitsForExpiryBeforeReclaim|PredispatchSIGKILLRecoveryWithRealDE|TurnSIGKILLRecoveryAgainstRealDE)$$' ./internal/platform/api

check-r19-dual-process: bootstrap
	cd backend/platform && COGNARA_REQUIRE_FG_DE_TESTS=1 $(GO) test -tags=nomsgpack -race -count=1 -timeout=10m -v \
		-run '^TestR19DualProcess' ./internal/platform/api

dev-ui: bootstrap
	cd frontend && npm ci && npm run dev

check: bootstrap check-de
	cd backend/platform && GOGC=30 GOMAXPROCS=2 $(GO) test -tags=nomsgpack -p 1 -race ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications ./cmd/cognara-migrate-revocations
	cd frontend && npm run test:cognara && npx vue-tsc --noEmit -p tsconfig.cognara.json && npm run build

.PHONY: check-postgres check-mysql-outbox-e2e build-dev verify-runtime verify-postgres rehearse-mysql-pitr rehearse-prometheus-scrape rehearse-alertmanager-notification
check-mysql-outbox-e2e: bootstrap
	@test -n "$${COGNARA_TEST_MYSQL_DSN}" || (echo 'Set COGNARA_TEST_MYSQL_DSN for schema9 outbox worker e2e' >&2; exit 1)
	bash scripts/outbox-mysql-co-commit-worker-harness.sh

.PHONY: outbox-mysql-dev-smoke
outbox-mysql-dev-smoke: bootstrap
	@test -n "$${COGNARA_MYSQL_DSN}" || (echo 'Set COGNARA_MYSQL_DSN for cognara-dev mysql outbox smoke' >&2; exit 1)
	python3 scripts/outbox_mysql_dev_smoke.py
check-postgres: bootstrap
	@test -n "$${COGNARA_TEST_POSTGRES_DSN}" || (echo 'Set a dedicated COGNARA_TEST_POSTGRES_DSN' >&2; exit 1)
	cd backend/platform && COGNARA_REQUIRE_POSTGRES_TESTS=1 GOGC=30 GOMAXPROCS=2 $(GO) test -tags=nomsgpack -p 1 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications ./cmd/cognara-migrate-revocations

build-dev: bootstrap
	mkdir -p backend/platform/.devdata
	cd backend/platform && $(GO) build -tags=nomsgpack -o .devdata/cognara-dev ./cmd/cognara-dev

verify-runtime: build-dev
	python3 scripts/verify-runtime.py --binary backend/platform/.devdata/cognara-dev --storage json
	python3 scripts/verify-runtime.py --binary backend/platform/.devdata/cognara-dev --storage sqlite

verify-postgres: build-dev
	@test -n "$${COGNARA_TEST_POSTGRES_DSN}" || (echo 'Set a dedicated COGNARA_TEST_POSTGRES_DSN' >&2; exit 1)
	COGNARA_POSTGRES_DSN="$${COGNARA_TEST_POSTGRES_DSN}" python3 scripts/verify-runtime.py --binary backend/platform/.devdata/cognara-dev --storage postgres

# Isolated full-backup plus binlog PITR rehearsal. Does not define production RPO/RTO.
rehearse-mysql-pitr:
	python3 scripts/rehearse-mysql-pitr.py

# Real Prometheus 3.16 scrape of the local read-only OpenMetrics mock.
rehearse-prometheus-scrape:
	python3 scripts/rehearse-prometheus-scrape.py

# Prometheus firing alert -> pinned local Alertmanager -> local webhook.
rehearse-alertmanager-notification:
	python3 scripts/rehearse-alertmanager-notification.py
