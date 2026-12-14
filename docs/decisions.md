did yo# Decisions and Trade-offs

## Dedupe and identity

- A normalized, syntactically valid email is the person key.
- For duplicate emails, the row with the greatest populated-field completeness wins. The lowest lead ID breaks ties.
- Duplicate lead rows are quarantined; their source IDs are mapped to the canonical lead ID for child records.
- Missing or invalid emails are quarantined because the available data has no sufficiently reliable person key.

## Cleaning

- Countries are normalized to United States, India, United Kingdom, Germany and United Arab Emirates.
- Placeholder phones and phone values with fewer than seven digits are null.
- Currency values remove `$` and thousands separators.
- Dates accept ISO, `DD/MM/YYYY`, `DD-Mon-YYYY` and a two-digit-year variant.
- Future-dated activity is retained in the warehouse but contributes no lead score.
- Duplicate activity IDs are retained once.

## Scoring

The default weights are:

| Activity | Points |
|---|---:|
| demo_request | 25 |
| meeting | 20 |
| form_submit | 15 |
| call | 10 |
| email_open | 3 |
| web_visit | 1 |

Each duplicate activity ID is counted once. Future and undated activities contribute zero.

## Operations

- The pipeline parameterizes `as_of`; the default is `2026-11-16`.
- Source and current-state tables are rebuilt on every run. Rerunning the same date and rule version produces the same current-state rows.
- `routing_snapshots` preserves each lead's stage/team/priority/reason by run ID and rule version. A different rule configuration must use a new version.
- `rule_versions` records the SQL and MQL thresholds and rejects reuse of a version with different threshold values.
- Reject primary keys combine source file, source ID and reason.
- Orphaned child records are quarantined rather than silently attached.
- The default maximum reject ratio is 10% of all source rows; the default minimum clean lead count is one. Both can be configured at invocation.
- The pipeline fails with a non-zero exit and a clear error if inputs are missing, quality thresholds fail, or routing does not produce exactly one result per clean lead.
- `routing_snapshots` uses an as-of date and rule version as its run identity. Replaying the same version/date is idempotent; a changed threshold requires a new version.

## Production run and bad-run response

Schedule `python -m src.run_pipeline` nightly with Task Scheduler, cron, or an orchestrator. Pin the run date in production rather than relying on the machine clock, and capture standard output and exit status in the scheduler's run log.

The pipeline records raw and clean row counts per source, rejects, and routed leads in `pipeline_stats`. It also checks the configured reject ratio, minimum clean-lead count, and one-route-per-clean-lead invariant before loading. A missing input, exceeded threshold, or load error fails the job. The scheduler should alert on a non-zero exit; operators should compare `pipeline_stats` with recent runs and inspect `output/rejects.csv` before rerunning.

For a rule change, select a new `--rule-version` and pass the revised threshold options. For example:

```powershell
python -m src.run_pipeline --rule-version v2 --sql-threshold 70 --mql-threshold 30
```

The current `lead_routing` table is refreshed for downstream queue consumers, while `routing_snapshots` retains the old v1 decisions and the new v2 decisions. Do not edit a saved rule version; use a new version for each changed configuration.

## More time

With more time, I would add:

- incremental loading and change detection
- fully externalized scoring weights and routing rules
- data-quality dashboard checks
- alert delivery integration
