# Immutable predictions (issue #31)

Forecasts are only trustworthy if they cannot be edited after the result is
known. This feature stores each prediction once, proves what was stored with
a content hash, and grades it in a separate table.

## Design

- `predictions` is append-only. A row is keyed by the soccer-data-platform
  contract identity `(source, canonical_match_id)` — a lowercase SHA-256 hex
  digest — plus `model_name`, `model_version`, `data_snapshot_batch_id`, and
  `prediction_cutoff`. Historical matches without an API-Football fixture ID
  fit naturally; `matches.api_fixture_id` stays NOT NULL/unique and no
  synthetic provider IDs are invented.
- Point-in-time rule, enforced in Pydantic and by database checks:
  `available_at <= prediction_cutoff < kickoff`. Data must have been
  available by the cutoff, and the cutoff must precede kickoff, so a stored
  forecast cannot have used the result.
- Probabilities are 1X2 (`prob_home`, `prob_draw`, `prob_away`), each in
  (0, 1), summing to 1 within 1e-6.
- `content_hash` is SHA-256 over canonical JSON (sorted keys, UTC ISO
  timestamps, `repr` floats) of the immutable fields. Recomputing it detects
  any tampering with a stored row.
- Immutability is enforced in the database, not just the app: migration
  `c83e7ad219bf` installs triggers rejecting `UPDATE` and `DELETE` on both
  tables (SQLite `RAISE(ABORT)`, PostgreSQL plpgsql exception). The
  migration is additive, guarded for `create_all` adoption, and reversible.
- `prediction_settlements` grades a prediction separately (one per
  prediction): outcome H/D/A derived from the final score, `log_loss`
  (-ln of the outcome probability) and multiclass `brier_score`. Grading
  before kickoff is rejected. Settlements are insert-only too, so a grade
  cannot be quietly revised; a corrected result needs a new model/version
  record and an explicit review, not an edit.

## API (behind the shared `X-API-Key`, like every data router)

- `POST /predictions` — 201 created; 200 if the identical prediction
  already exists (idempotent retry/replay); 409 if the same natural key
  carries different content; 422 on validation failure.
- `GET /predictions?canonical_match_id=&model_name=&limit=&offset=` —
  bounded list (limit 1-100, offset 0-100000, or `after_id` cursor).
- `GET /predictions/{id}` — prediction plus its settlement, if graded.
- `POST /predictions/{id}/settlement` — 201/200 idempotent, 409 on a
  conflicting grade, 404 for an unknown prediction.

Idempotency matters because producers retry: the unique natural key plus
hash comparison makes a replay return the original row instead of creating
a duplicate or overwriting history.

## Capacity and right-sizing (role 19)

Single owner, low traffic. Even 100 matches/day across 3 model versions is
~110k predictions/year and at most as many settlements — trivial for indexed
PostgreSQL/SQLite reads with bounded pages. No cache, queue, or extra
service is justified; strong consistency is the named choice because a
prediction must be durable and unchangeable once accepted. Failure modes:
duplicate delivery (idempotent), conflicting content (409, human review),
database down (fail closed, no partial write — single-row insert).

## Learning notes

- Append-only + hash = a simple tamper-evident ledger without blockchain
  machinery; the database trigger is the enforcement, the hash is the audit.
- Separating prediction from settlement keeps "what we forecast" and "what
  happened" independently immutable, which is what makes log loss/Brier
  honest over time.
- Interview angle: idempotency keys, point-in-time correctness/leakage,
  and why natural keys beat surrogate-only identity for replay safety.

## Live vs backtest, clocks, and limits

- `origin` is `live` (default) or `backtest`. A live prediction is checked
  against the server clock: cutoff must be within the last 24 hours (5-minute future skew) and
  kickoff in the future, so a live forecast cannot be backdated after the
  result. Historical imports must declare `backtest` and can never masquerade
  as live; `origin` is part of the content hash. `created_at` is the server
  receipt time.
- Settlement `graded_at` must be at/after kickoff and not in the future
  (5-minute clock-skew allowance).
- PostgreSQL also gets `BEFORE TRUNCATE` triggers. SQLite limitation:
  `INSERT OR REPLACE` by a direct database-file writer can bypass delete
  triggers when recursive triggers are off; the API never uses REPLACE, and
  direct file access is owner-trusted. The content hash still detects edits.
- Downgrading the migration drops both tables and their data. Back up first;
  rollback is a schema operation, not a data-preserving one.
