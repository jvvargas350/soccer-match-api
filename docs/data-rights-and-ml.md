# Data rights gate and ML practices

Owner roles: Data Rights / Privacy Reviewer (role 13) can block new data
collection until Joe decides; ML Engineer (7) and MLOps Engineer (8) own
model work. No ML model, training pipeline, or experiment tracking exists in
this repo yet, so this file is the gate that future work must pass, not a
claim that it already has.

## Data-source register (fill in before collecting from any source)

| Source | Terms/license checked (date, link) | Collection allowed? | Storage/retention | Redistribution / display (incl. logos, photos) | Owner decision |
| --- | --- | --- | --- | --- | --- |
| API-Football | Not yet recorded | In use for live reads + saved records | Saved records in PostgreSQL | Not yet recorded | Pending review |
| StatsBomb Open Data | Not yet recorded | Not collected | n/a | n/a | Pending (issue #12) |
| openfootball | Not yet recorded | Not collected | n/a | n/a | Pending (issue #12) |

## Gate checklist for any new source or new field

- [ ] Terms/license read and linked above; collection, storage, retention,
      redistribution, and image (logo/photo) use each explicitly allowed.
- [ ] Personal data inventory: player names, ages, physical attributes, and
      photos are personal data; record purpose, retention, and deletion path.
- [ ] Rate limits and quota respected; caching/retention only as permitted
      (coordinate with issue #8).
- [ ] Provenance recorded per record (source, fetched-at, source version) so
      datasets are reproducible and deletable.
- [ ] Data Rights / Privacy Reviewer sign-off, or Joe's explicit decision,
      recorded in the issue before implementation starts.

## ML reproducibility and leakage controls (before any model work)

- Version everything: code commit, data snapshot ID, parameters, environment
  (pinned `requirements.txt`), and random seed. A result that cannot be
  rerun bit-for-bit from recorded inputs does not count.
- Log every experiment run (config, metrics, data version); no cherry-picking
  runs. Keep the log with the code or in the tracking issue.
- Point-in-time features only: features must use data available before
  kickoff. Closing odds, final lineups after the prediction time, and any
  future data are leakage and are never inputs.
- Evaluate with held-out walk-forward splits (train on past, test on future);
  report log loss, Brier score, and calibration, not accuracy alone.
- Drift monitoring after deployment, with a rollback path to the previous
  model version.

## Model card template (required before promoting any model)

```text
Model name / version / owner role:
Purpose and intended use (and non-uses):
Training data (source, snapshot ID, date range, rights sign-off):
Features (point-in-time guarantee):
Evaluation (walk-forward window, log loss, Brier, calibration):
Limitations and known failure modes:
Serving / rollback procedure:
```
