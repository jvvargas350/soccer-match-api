# ADR 0001: Record architecture decisions

Status: accepted (2026-12-30)

## Context

Significant decisions (access-control policy, migration repair strategy,
provider-client boundaries) were recorded only in PR descriptions and agent
reports, which are hard to find later.

## Decision

Record significant architecture decisions as numbered ADRs in `docs/adr/`,
using `template.md`. An ADR states context, options considered, the decision,
and consequences. Superseded ADRs are marked superseded, not deleted.

## Consequences

- Decisions stay reviewable in the same PR that implements them.
- Small, reversible choices do not need an ADR; use judgment.
