# Agent log

## 2026-12-31 — Issue #31 immutable predictions

- Roles: Database Engineer (3) + Backend Engineer (2) implementers via
  Codex (ChatGPT sign-in); Validator (17), MLOps (8), System Design (19),
  Integration/Contract (15), QA (4), Security (6) review.
- Outcome: append-only `predictions`/`prediction_settlements` tables keyed
  by canonical match ID, content hash, DB triggers rejecting update/delete,
  idempotent API-key endpoints, grading with log loss/Brier.
- Tests: `tests/test_predictions.py` 23 passed; migration tests updated for
  new head `c83e7ad219bf`. Full local suite: 291 passed, 6 pre-existing
  provider-mock failures also present on clean main in this environment
  (CI is the authority).
- No merge without Joe's approval.

## 2027-01-01 — Issue #32 documentation checkpoint (README)

- Roles: Technical Writer (11) implementer; QA (4) + Code Review & Security
  (6) review for accuracy. Google Docs checkpoint handled separately.
- Outcome: README feature list now names immutable predictions (linking
  `docs/predictions.md` and ADR 0003) and summarizes the shared `X-API-Key`
  behavior (production fail-closed; development without a configured key
  permits anonymous access, bind only to loopback;
  full detail already in the Access controls section); Project docs now note
  the 19-role roster in `AGENTS.md` and this prompt log. Docs only, no code.
- Tests: docs tests — links/paths verified against main (`docs/predictions.md`,
  `docs/adr/0003-immutable-predictions.md`, `docs/agent-log.md` exist; 19 roles
  counted in `AGENTS.md`); no code changed, so no test suite run for this PR
  beyond CI.
- No merge without Joe's approval.

## 2027-01-01 — Prompt-engineering practices (Joe approved)
- Roles: Technical Writer (11) implementer; QA (4) + Security (6) review.
- Added 7 practices to AGENTS.md: pre-mortem PR section, acceptance criteria,
  error analysis log (`docs/error-log.md`, seeded with real past failures),
  agent/prompt evaluation, assumption audit in ADRs, context compression
  checkpoint format, universal task issue template.
- Docs/templates only; no code or tests changed (0 tests run, docs-only).
- Verdicts: QA (4) PASS, Security (6) APPROVE (1 low finding fixed: this entry's verdicts/test status). PR opened for Joe's approval; not merged.
