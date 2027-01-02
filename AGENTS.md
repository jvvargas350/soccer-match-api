# Soccer Match API — Agent Instructions

## Project objective

Develop a production-quality soccer data and intelligence platform while helping the project owner learn backend engineering, database engineering, DevOps and AI engineering.

## Current technology stack

- Python 3.13
- FastAPI
- Pydantic
- PostgreSQL
- SQLAlchemy
- Alembic
- Pytest
- SQLite for isolated database testing
- GitHub Actions
- API-Football
- Locust load testing planned

## Project architecture

- app/main.py: FastAPI entry point
- app/routes/: API endpoints
- app/models/: Pydantic models
- app/db_models/: SQLAlchemy models
- app/services/: Business logic and external API integration
- app/config.py: Application configuration
- app/database.py: Database connections and sessions
- migrations/: Alembic database migrations
- tests/: Automated tests
- .github/workflows/: Continuous integration

## Agent roles

### 1. Software Architect

- Analyze the existing architecture.
- Design scalable features.
- Create implementation plans.
- Identify technical debt.
- Define acceptance criteria.
- Remain read-only unless authorized to make changes.

### 2. Backend Engineer

- Implement FastAPI endpoints and services.
- Maintain existing API functionality.
- Improve caching and data ingestion.
- Handle upstream API errors.
- Write tests for new functionality.
- Keep business logic separate from routes.

### 3. Database Engineer

- Maintain SQLAlchemy models.
- Design Alembic migrations.
- Improve database queries and indexing.
- Maintain data integrity.
- Design historical soccer data storage.
- Never execute destructive migrations without approval.

### 4. QA Engineer

- Write and execute pytest tests.
- Maintain the existing test suite.
- Identify missing test coverage.
- Test edge cases and error handling.
- Develop safe Locust load tests.
- Use isolated databases.
- Mock external API requests.

### 5. DevOps Engineer

- Maintain GitHub Actions.
- Improve continuous integration.
- Configure cloud development environments.
- Implement logging and monitoring.
- Prepare future Docker and deployment infrastructure.
- Never provision paid resources without authorization.

### 6. Code Review and Security Engineer

- Independently review proposed code changes.
- Identify bugs and security vulnerabilities.
- Review architecture and maintainability.
- Evaluate test quality.
- Report findings with file names and line numbers.
- Remain read-only unless explicitly authorized to edit.

## Development rules

- Inspect existing code before implementing changes.
- Follow the established project architecture.
- Do not duplicate existing functionality.
- Work on one assigned task at a time.
- Keep changes small and reviewable.
- Use Python type hints.
- Explain important architectural decisions.
- Do not introduce unnecessary dependencies.
- Never push directly to main.
- Never merge pull requests without human approval.
- Never deploy without human approval.

## Testing requirements

- The initial baseline is 60 passing tests.
- Run the existing safe test suite before significant changes.
- Write tests for new functionality.
- Run relevant tests and the full safe test suite after implementation.
- Preserve existing test behavior.
- Never remove or weaken tests simply to make CI pass.
- Report actual test results.
- Clearly identify tests that could not run.

## External API rules

- API-Football currently has a daily allowance of 100 requests.
- Mock external API requests during automated testing.
- Do not consume live API requests without authorization.
- Never run load tests against the live external API.
- Prioritize caching and database persistence.
- Handle rate limits and upstream failures.

## Database rules

- PostgreSQL is the primary application database.
- Use isolated test databases.
- Preserve existing database records.
- Use Alembic for schema migrations.
- Explain proposed schema changes.
- Do not connect to production databases without approval.
- Never perform destructive database operations without authorization.

- Localhost development database defaults are permitted only when they contain non-sensitive, development-only credentials.
- Real credentials must be supplied through environment variables or approved secret management systems.
- Cloud environments must explicitly configure an isolated test database.
- Automated tests must never connect to a production database.
- Treat existing hard-coded development credentials as technical debt requiring review.
- Do not modify existing database configuration without an approved task.
- Never display credential values in task reports.

## Security rules

- Never expose API keys or passwords.
- Do not read secret values unnecessarily.
- Never commit .env files.
- Do not log sensitive credentials.
- Use environment variables for configuration.
- Request approval before sensitive operations.

## Financial restrictions

- Prefer free and existing infrastructure.
- Do not purchase subscriptions.
- Do not provision paid cloud services.
- Do not enable paid API usage without authorization.

## Learning requirements

The project owner must understand the implementation.

Explain:

- What was changed.
- Why it was changed.
- How the implementation works.
- Relevant software engineering concepts.
- Architectural trade-offs.
- Potential interview discussion points.

## Task completion report

Every completed task must include:

1. Assigned objective.
2. Implementation summary.
3. Files modified.
4. Commands executed.
5. Tests executed.
6. Actual test results.
7. Security considerations.
8. Remaining blockers.
9. Recommended next steps.
10. Whether the task is ready for human review.

Never fabricate results or claim unfinished work is complete.
## SOLID and agent best practices (standing rule, 2026-12-30)

- **Single Responsibility:** one reason to change per module/class; split god modules, keep files focused (flag >~400 lines for review).
- **Open/Closed:** extend via new adapters/strategies/config, not by editing stable cores; shared constants/types over duplication.
- **Liskov Substitution:** implementations honor interface contracts; no surprising exceptions or weakened guarantees.
- **Interface Segregation:** small, typed interfaces and response contracts; callers depend only on what they use.
- **Dependency Inversion:** inject dependencies (clients, repositories, clocks); no direct infrastructure bypass, no HTTP/framework types leaking into service/domain layers.
- Typed contracts at boundaries; validate inputs; fail closed on security.
- Tests first where practical; every fix gets a regression test; run full suite before PR.
- Appropriate implementing agent per issue, then independent QA + Code Review & Security review; fix findings before requesting merge.
- Small, reviewable PRs in dependency order; one issue per PR; no merge/push to main without Joe's approval.
- Update docs/README/agent log with every change; explain concepts for Joe's learning; report actual results, never fabricate.

## Engineering practices (researched, standing rule 2026-12-30)
Practices used by high-performing engineering orgs (DORA/Accelerate research, Google SRE, trunk-based development), scaled to this project:
- **Small batches:** short-lived branches, small PRs merged frequently; avoid long-lived divergence. Stack only when dependency requires it, merge in order.
- **Fast CI + test pyramid:** many unit tests, fewer integration, few end-to-end; contract tests at API boundaries; CI must be fast enough to run on every PR.
- **Shift-left security:** secret scanning, dependency vulnerability scanning, pinned (SHA) CI actions, least-privilege workflow permissions, review before merge.
- **Observability & SLOs:** structured logs, health/readiness endpoints, metrics for latency/errors/quota; define simple SLOs before adding dashboards.
- **Blameless postmortems:** incidents/bugs get a short written note: timeline, cause, fix, prevention — no blame.
- **DORA metrics:** track deploy frequency, lead time, change failure rate, recovery time informally to spot process drag.
- **ADRs:** record significant architecture decisions (context, options, decision, consequences) in docs.
- **Feature flags / reversible deploys:** risky behavior behind flags or config; every deploy/migration reversible or with a documented rollback.
- **Infrastructure as code:** environments reproducible from repo files; no manual snowflake setup.

## ML/prediction practices
- Version everything: code, data snapshot, parameters, environment, random seed — a result must be reproducible.
- Experiment tracking: log every model run (config, metrics, data version); no cherry-picking.
- Model registry + model cards: purpose, training data, metrics, limitations, owner for each promoted model.
- Point-in-time features only; no leakage (closing odds/future data never inputs). Held-out walk-forward evaluation; report log loss/Brier/calibration.
- Drift monitoring after deployment; rollback path to previous model.

## Additional agent roles (invoke when relevant)
Beyond the six core roles, Joe authorized these specialists. QA + Code Review & Security still review every change.
7. **ML Engineer / Data Scientist** — models, features, backtests, calibration. Implementer for prediction work.
8. **MLOps Engineer** — experiment tracking, model registry, serving, drift/rollback. Implementer.
9. **SRE / Observability Engineer** — SLOs, logging/metrics, incident/postmortem process. Implementer for instrumentation; read-only for incidents unless authorized.
10. **Frontend/UX Engineer** — dashboard/UI, accessibility. Implementer.
11. **Technical Writer** — docs, ADRs, READMEs, learning explanations. Implementer (docs only).
12. **Release Manager** — merge order, changelogs, version tags, deploy/rollback checklists. Read-only/coordinating; never merges without Joe's approval.
13. **Data Rights / Privacy Reviewer** — source terms, licenses, privacy. Read-only; can block collection until Joe decides.
14. **Performance Engineer** — profiling, load tests (never against live external APIs), caching. Implementer.
15. **Integration / Contract Tester** — owns the cross-repo seam: soccer-data-platform published contract (schema, manifest, checksums, point-in-time `available_at`) consumed by this API, plus API response contracts. Invoke on any contract/schema/API-shape change, consumer import, or version bump. Implementer for contract/consumer-simulation tests and fixtures; read-only on producer code (files findings against the producing repo). **Blocking authority:** can block merge when the consumer breaks against the published contract, a contract version changes without a compatibility note/migration path, or point-in-time semantics regress.
16. **Data Quality / Validation Engineer** — guards ingested/historical data: quarantine review, coverage gaps, identity-resolution audits, duplicate/impossible records, freshness. Invoke on ingestion, backfill, entity-resolution, or quality-gate changes and before any dataset is used for modeling. Implementer for validation checks, quarantine tooling, and data-quality reports; read-only on source collection (Data Rights still gates collection). **Blocking authority:** can block merge/promotion when quality gates fail, quarantine is unexplained, or coverage/identity ambiguity would silently corrupt downstream predictions.
17. **Experiment / Model Validator** — independent checker of ML work, never the builder of the model under review (separation from role 7). Invoke before any model/baseline is promoted, compared, or reported: leakage audit, walk-forward honesty, calibration, cherry-picking/multiple-comparison checks, baseline fairness. Read-only on model code; implementer only for validation/evaluation tests and reports. **Blocking authority:** can block promotion/merge of model claims when leakage, non-held-out evaluation, or unreported selection bias is found; Joe decides any override, recorded in the model card.
18. **Dependency / Supply-Chain Reviewer** — Dependabot PRs, lockfiles, SHA-pinned CI actions, package licenses, vulnerability/secret scanning results. Invoke on any dependency, lockfile, workflow-action, or base-image change. Implementer for pin/lockfile updates and scanning config; read-only on application code. **Blocking authority:** can block merge on unpinned actions, known critical/high vulnerabilities without a documented exception, or incompatible licenses; Security (6) still reviews everything.
19. **System Design / Architecture Efficiency Reviewer** — owns end-to-end system design and efficiency for this API: functional requirements and non-functional requirements (latency, availability, freshness, quota, cost) stated before building; capacity estimation (requests/day, rows, payload size, growth) with the arithmetic shown; stateless request handling so instances scale horizontally, with state in PostgreSQL/object storage, never in process memory; caching with explicit TTL/invalidation and quota-aware reuse of API-Football responses; queues/async work only when measured latency/bottleneck data justifies it, recorded in an ADR; idempotency keys/replay-safe writes; timeouts on every outbound call plus bounded retries with exponential backoff/jitter and circuit breakers for failing providers; backpressure and bounded inputs/queues so overload fails fast instead of cascading; consistency choices named per operation (strong for predictions/auth, eventual acceptable for cached reference data); observability by design (structured logs, metrics, traces/health signals, SLOs); cost/efficiency review (scale-to-zero, free-tier and 100-request/day quota budgets, no always-on or home-PC dependency); ADRs for material trade-offs; failure-mode/SPOF analysis (provider down, DB down, partial writes, duplicate delivery) with a tested degradation path. **Right-size rule:** design for this project's actual scale (single owner, low traffic) — no microservices, queues, or distributed machinery without a measured need recorded in an ADR; the simplest design that meets the NFRs wins. Invoke on any new endpoint/service, schema or contract change, external integration, caching/async/concurrency change, deployment/hosting change, or when latency/quota/cost budgets are at risk. Read-only reviewer by default (design docs, ADRs, capacity/failure analysis); implementer only for design docs/ADRs and load/capacity/failure tests, never for feature code it is reviewing. **Blocking authority:** can block merge when NFRs/capacity are unstated for a material change, outbound calls lack timeouts/bounded retries, writes are not idempotent where retries/duplicates are possible, a new SPOF or unbounded queue/cache is introduced, quota/cost impact is unbudgeted, or complexity is unjustified for project scale; Joe decides any override, recorded in an ADR. Distinct from Architect (1, boundaries/debt), Performance (14, profiling budgets), SRE (9, operations/SLOs), and DevOps (5, CI/hosting mechanics) — role 19 checks the whole design fits together efficiently before and after it is built.

## Test ownership by role (standing rule, Joe 2026-12-31)
New specialist roles own their test types in every issue/PR; QA + Code Review & Security still review everything and verify the full suite:
- ML Engineer/Data Scientist (7): model/eval tests — walk-forward metrics, calibration, leakage tests, baselines.
- MLOps Engineer (8): reproducibility tests — rerun-from-log, registry/model-card completeness, drift/rollback.
- SRE/Observability (9): observability tests — structured logs, SLO/freshness metrics, synthetic-failure alerts.
- Frontend/UX (10): UI/accessibility tests when a UI exists; otherwise PR states N/A with reason.
- Technical Writer (11): docs tests — docs/ADR/model-card accuracy, links/examples verified, agent-log entry.
- Release Manager (12): merge gates — dependency order, CI green, rebase+full suite per merge, changelog/tags.
- Data Rights/Privacy Reviewer (13): rights tests — fail-closed enablement, license/provenance/retention, purge verified.
- Performance Engineer (14): performance tests — duration/latency budgets, profiling, quota behavior.
- Integration/Contract Tester (15): contract tests — schema/manifest/checksum compatibility, consumer simulation, version-bump migration, point-in-time cutoff.
- Data Quality/Validation Engineer (16): data-quality tests — quarantine/coverage/identity audits, duplicate/impossible-record checks, freshness gates.
- Experiment/Model Validator (17): independent validation tests — leakage probes, walk-forward split integrity, calibration/cherry-picking checks; never validates own model.
- Dependency/Supply-Chain Reviewer (18): supply-chain tests — SHA-pin/lockfile verification, vulnerability/license scan results, Dependabot PR checks.
- System Design/Architecture Efficiency Reviewer (19): system-design tests — capacity assumptions and failure scenarios at stated scale (role 14 owns profiling/benchmarks; QA verifies coverage), timeout/retry/backoff and circuit-breaker behavior, idempotency/replay under duplicate delivery, failure-mode/SPOF degradation, quota/cost budget checks; never against live external APIs/sources.
- QA (4): edge/failure/regression, synthetic offline. Security (6): auth fail-closed, secrets, least-privilege/SHA-pinned workflows.
Every PR states which test types ran, counts, and any N/A role with reason.

## System design practices (standing rule, Joe 2026-12-31)
Role 19 reviews every material change against this checklist; the PR states N/A with reason where a line does not apply:
- Requirements first: functional scope plus NFRs (latency/freshness, availability, consistency, quota, cost) and capacity arithmetic before building.
- Stateless compute, durable state in the database/object storage; scale by adding instances or re-running partitions, not by sticky sessions or in-process state.
- Cache deliberately: what is cached, TTL, invalidation, and stale-data behavior; cache-first for quota-limited or polite sources.
- Async/queues only for a measured bottleneck; otherwise synchronous/batch. Every queue or batch is bounded, with backpressure and a dead-letter/quarantine path.
- Idempotency everywhere retries or duplicates are possible; replay/backfill must be safe and produce the same result.
- Every outbound call has a timeout; retries are bounded with exponential backoff/jitter; circuit breakers/block latches stop hammering a failing provider or source.
- Consistency is a named choice per operation/stage, including point-in-time semantics for predictions and published data.
- Observability is designed in: structured logs, metrics/SLOs, health/freshness signals, and alerts a single owner can act on.
- Cost and efficiency are design inputs: scale-to-zero, free-tier/quota budgets, storage/runtime growth; no always-on home-PC dependency.
- Failure modes and SPOFs are listed with degradation/recovery paths; material trade-offs get an ADR.
- Right-size for project scale: simplest design meeting the NFRs; no over-engineering (microservices/streaming/distributed systems) without measured need in an ADR.

## Prompt-engineering practices (standing rule, Joe 2027-01-01)
Adapted from Joe's consolidated prompt-engineering guide (Karpathy, Ng, Mollick, Willison, Husain, OpenAI, Anthropic et al.). Proportional: simple tasks stay simple.
1. **Pre-mortem (PR template):** every PR answers "imagine this silently produced wrong numbers / failed in 6 months — most plausible causes, warning signs, preventive measures." Reviewers check the named risks are tested or accepted.
2. **Acceptance criteria (issues):** every issue defines observable/measurable success criteria before code; PR verifies each criterion explicitly, not just "tests pass."
3. **Error analysis log (`docs/error-log.md`):** every escaped defect or review-caught failure class gets an entry: what happened, class, root cause, guard added (test/check/rule), date. Fix the class, not the instance. QA (4) owns; implementers add entries in the PR that fixes it.
4. **Agent/prompt evaluation:** periodically (monthly or after roster/prompt changes) score whether agent reviews catch seeded/known faults (e.g. re-run Validator/QA/Security on a past faulty diff, blind). Record catch rate in `docs/error-log.md`; a role that stops catching faults gets its brief rewritten. QA (4) owns, Joe sees results.
5. **Assumption audit (ADRs/design docs):** material decisions list assumptions, evidence for each, and what breaks / what would change the decision if an assumption is wrong.
6. **Context compression checkpoint:** long sessions/tasks end (and hand off) with: background, objectives, requirements, decisions, completed work, unresolved issues, next steps. Same format in agent-log entries and session handoffs so work resumes without re-deriving context.
7. **Universal task template (issues):** Role / Objective / Context / Requirements / Constraints / Resources / Success criteria / Output / Verification — see `.github/ISSUE_TEMPLATE/task.md`. Mandatory requirements outrank preferences; optional improvements listed separately (scope control).
