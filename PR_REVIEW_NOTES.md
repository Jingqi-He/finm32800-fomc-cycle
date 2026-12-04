# PR 1 review follow-up

The original PR page shows successful push and pull-request calendar CI jobs.
The failing check is the Sourcery security review. The review's findings were
checked against the code and targeted regression cases before making changes.

| Finding | Assessment and resulting change |
|---|---|
| Clean builds skip prerequisite tasks | Not reproduced: doit infers task dependencies from matching file dependencies and targets, and the original cold build passed. Explicit task dependencies now make the intended producer chain visible. |
| Polars is not declared | The pinned ChartBook already requires Polars transitively. Polars is now pinned directly because the retained misc-tools module imports it directly. |
| Environment BASE_DIR leaves stale path defaults | Confirmed. Resolve the effective root before deriving defaults and relative overrides. Added isolated configuration regressions. |
| Next-year scheduled context is missing | Confirmed boundary weakness. Source loading now includes both adjacent years. A synthetic early-January meeting verifies negative labels at the preceding year-end. |
| Concurrent refreshes share one temporary path | Confirmed. Source and manifest writes now use unique sibling temporary files and atomic replacement. A synchronized two-writer test verifies this. |
| dodo.py edits do not invalidate artifacts | Confirmed. All producer tasks now include dodo.py in their file dependencies. |
| An interrupted write can mix CSV and Parquet generations | Confirmed. Stage all formats before publication. Staging failure preserves the old formats; publication failure removes incomplete outputs. Fault-injection tests cover both paths. |
| A later configured start retains surplus modern years | Confirmed in the event loader. Pass both lower and upper bounds derived from the configured sample and its adjacent-year context. |
| Dynamic subprocess command in the site builder | No shell injection path was identified: the previous code used an argument list without a shell and an interpreter-local executable, not external input. It is now replaced with the pinned ChartBook Python entry point and literal arguments, removing the executable-selection surface entirely. |

The subprocess assessment follows the [Python security guidance](https://docs.python.org/3/library/subprocess.html#security-considerations).
Do not apply shell quoting to list arguments as a substitute for analysing data flow.

These changes preserve the original acceptance thresholds: zero label errors and
zero unmatched dates. The default original sample still reconciles all 6,000
weekdays exactly and retains 5,997 analysis days. Validation remains specifically
for the full 1994-2016 replication window; narrower downstream analysis samples
should filter the shared calendar after that validation.

Run `python -m doit part_a_data` to build and test data/exhibits; run `python -m
doit` for the report, executed notebook and ChartBook site as well. Local results
are recorded in the generated test XML and validation summary. Remote checks and
the teammate review must run again after this follow-up is pushed to the same PR.
