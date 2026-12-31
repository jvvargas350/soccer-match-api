# ADR 0003: Immutable predictions storage

Status: accepted (2026-12-31, issue #31)

## Context

Dixon-Coles/Elo models in soccer-data-platform now produce forecasts worth
storing. Historical matches have canonical IDs but often no API-Football
fixture ID, and `matches.api_fixture_id` is NOT NULL/unique. Forecasts must
be provably unedited after results are known.

## Options considered

- Reuse `matches` with synthetic fixture IDs: pollutes provider identity,
  rejected by Joe's standing rule.
- App-level "never update" convention: unenforceable, unauditable.
- Separate append-only tables keyed by `(source, canonical_match_id)` with
  content hashes and database triggers rejecting UPDATE/DELETE.

## Decision

Separate `predictions` + `prediction_settlements` tables, hash-sealed,
trigger-enforced insert-only, idempotent create/grade endpoints behind the
shared API key. Point-in-time constraint
`available_at <= prediction_cutoff < kickoff`.

## Consequences

- Corrections require new records/review, never edits — by design.
- Trigger DDL is dialect-specific (SQLite/PostgreSQL); migration guards
  adoption and is reversible.
- Grading metrics are frozen at settlement time.
