# ADR 0002: Shared API key access control

Status: accepted (2026-12-30, implemented in PR #16 for issue #6)

## Context

The API proxies a quota-limited provider (API-Football, 100 requests/day)
and writes to the database. It is a private, single-owner app today, but
unauthenticated access would let anyone exhaust the quota or write records.

## Options considered

- No auth (status quo): simplest, unsafe beyond loopback.
- Shared API key (`X-API-Key` header): no new dependencies, fits one owner.
- Per-client auth / OAuth: right for public or multi-user release, overkill now.

## Decision

Shared key via `APP_API_KEY`, compared with `hmac.compare_digest`, enforced
as a router-level dependency on all data routers before validation, provider
calls, or DB work. `/` and `/health` stay public; docs endpoints are public
only in explicit development mode. Any non-`development` `APP_ENV` uses
production rules and fails closed (503) when the key is missing or short.

## Consequences

- Every key holder has full read/write access; no per-client limits yet.
- Before any public release: per-client permissions, rate limiting, and a
  review of the development-mode anonymous default are required.
- Key rotation is manual (distribute, update secret, restart workers).
