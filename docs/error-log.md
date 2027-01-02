# Error analysis log

Fix the class, not the instance. Every escaped defect or review-caught
failure class: what happened, class, root cause, guard added, date.
QA (role 4) owns this log; the fixing PR adds its entry.

| Date | Failure | Class | Root cause | Guard added |
|---|---|---|---|---|
| 2026-12-30 | Linux CI red while local tests passed | Environment drift | Docker test image copied only `app/ tests/ pytest.ini`; new tests read `alembic.ini`, `migrations/`, `.env.example` | Image copy list fixed; CI is authoritative, local pass is not proof (issue #19) |
| 2026-12-31 | Combined PR #15+#16 tree broke 2 security caplog tests | Cross-change interaction | Alembic `fileConfig` disabled existing app loggers | `disable_existing_loggers=False`; retest combined tree after every retarget/merge |
| 2026-12-31 | Immutable predictions v1 allowed backdating / future grading (Validator FAIL) | Temporal integrity | Live vs backtest origin not distinguished; settlement time unchecked | Origin field, server-clock checks, anti-backdating + grading-window tests |
| 2026-12-31 | Migration adoption trusted pre-existing schema/triggers (Security REQUEST CHANGES) | Trust boundary | `create_all` adoption path skipped validation | Schema/trigger validation on adoption; idempotent replay/conflict tests |

## Agent evaluation results
Record seeded-fault catch-rate checks here (date, fault, roles tested, caught/missed, brief changes).
