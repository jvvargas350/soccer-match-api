# Operations: SLOs, releases, rollback, DORA

Owner role: SRE / Observability Engineer (role 9), with Release Manager
(role 12) coordinating merges. This records the current baseline from the
2026-12-30 engineering-practices audit; it does not claim capabilities that
do not exist yet.

## Current state (verified 2026-12-30)

- `GET`/`HEAD /health` is a static liveness check (`app/main.py`). There is
  no database-aware readiness endpoint, structured request logging, or
  latency/error/quota metrics yet; that work is tracked in issue #10.
- No production deployment exists, so there is no deploy pipeline, feature
  flag system, or measured error budget. Do not expose the app publicly
  until the access-control and quota follow-ups are resolved.

## Proposed SLOs (adopt when first deployed; measure before alerting)

| Signal | Proposed objective | Notes |
| --- | --- | --- |
| Availability | 99% of requests succeed (non-5xx) over 30 days | Excludes provider outages only if reported separately |
| Latency | p95 < 500 ms for saved-data reads; provider reads tracked separately | Provider latency is not under our control |
| Provider quota | Stay within the API-Football daily allowance (100 requests/day) | Track attempts, cache hits, and remaining budget (issue #8) |
| Data correctness | Zero silent partial writes | Atomic ingestion is issue #18 / #7 |

Define the measurement (structured logs/metrics, issue #10) before treating
any of these as enforceable.

## Release and merge checklist (Release Manager)

1. Merge in dependency order; stacked PRs merge base-first, then rebase the
   next branch onto `main` (rebase only its own commits if squash-merged).
2. Small, single-issue PRs; short-lived branches. Flag PRs over roughly
   400 changed lines of non-test code for splitting.
3. Full test suite green locally and in CI; contract tests updated for any
   API-boundary change. Never weaken tests to make CI pass.
4. Docs/README/ADR updated in the same PR; rollback path stated in the PR.
5. No merge, push to `main`, or deploy without Joe's approval.

## Rollback

- Application: redeploy/revert to the previous known-good commit; config-only
  changes (for example `APP_ENV`, `APP_API_KEY`) roll back by restoring the
  prior value and restarting workers.
- Database: follow the migration downgrade/recovery policy in the README
  (Alembic section). Never run destructive downgrades without approval and a
  verified backup.
- Risky behavior changes ship behind config/feature flags with a documented
  off-switch; provider ingestion needs a kill switch before it is automated
  (tracked with quota work in issue #8).

## DORA baseline (informal, update monthly)

| Metric | Baseline 2026-12-30 |
| --- | --- |
| Deployment frequency | No production deploys yet |
| Lead time for changes | PRs #15-#17 opened and reviewed within a day; merge pending Joe |
| Change failure rate | Not measurable until deploys exist |
| Recovery time | Not measurable until deploys exist |

Track these from GitHub PR/deploy history once deploying; the point is
spotting process drag (for example long-lived branches or red CI), not
hitting a vanity target.

## Blameless postmortem template

Copy for any incident or escaped bug; keep it short and factual.

```text
Title / date:
Impact (who/what, duration):
Timeline (detection, mitigation, resolution):
Root cause:
What went well / what went poorly:
Fix shipped (PR/commit):
Prevention (test, guardrail, or process change; owner role):
```
