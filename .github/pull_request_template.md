## Summary

<!-- What changed and why. Link the issue (Refs #N). One issue per PR. -->

Owner role: <!-- implementing agent role from AGENTS.md -->

## Verification

- [ ] Full test suite run locally; actual result:
- [ ] New/changed behavior has tests (contract tests for API boundaries)
- [ ] QA + Code Review & Security review done; findings fixed
- [ ] No live provider requests or production DB access during testing

## Risk and rollback

- [ ] Rollback path stated (revert commit / config restore / migration policy)
- [ ] Risky behavior behind config or a flag with an off-switch, if applicable
- [ ] Docs/README/ADR updated in this PR
- [ ] New data source or field: data-rights gate in
      `docs/data-rights-and-ml.md` signed off
- [ ] No secrets committed; no merge without Joe's approval

## Pre-mortem
<!-- Imagine this silently produced wrong numbers / failed in 6 months.
     Most plausible causes, warning signs, preventive measures.
     Reviewers: are the named risks tested or explicitly accepted? -->

## Acceptance criteria check
<!-- Verify each issue criterion explicitly, with evidence. -->
- [ ]
