# Stock Returns over the FOMC Cycle

FINM 32800 Project 11: replication and extension of Cieslak, Morse and
Vissing-Jorgensen (2019), *Journal of Finance*, 74(5), 2201-2248.
[Paper and published replication supplement](https://doi.org/10.1111/jofi.12818).

The current implementation completes **Part A: FOMC Calendar and Data Validation**.
It builds the shared calendar from official Fed records, reproduces Figure 2,
updates the calendar through a committed cutoff, and independently checks every
original-sample date against the authors' replication materials. This repository
was scaffolded with the cookiecutter ChartBook template; `.cruft.json` records it.

## Run from a clean clone

Use Python **3.12** and a TeX Live/MacTeX installation providing `latexmk` and
`pdflatex`. Run all commands from the repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-part-a.txt
doit
```

Windows: use `py -3.12 -m venv .venv`, then `.venv\Scripts\Activate.ps1`.
The full build downloads public Fed pages, cleans and validates the data, creates
exhibits, executes the walkthrough, compiles the report, builds the ChartBook site
and runs tests. No API key or WRDS login is required for Part A.

Without LaTeX, the data/exhibit/test build is:

```bash
doit part_a_data
```

Principal outputs:

| Output | Path |
|---|---|
| Shared daily calendar, CSV and Parquet | `_data/clean/fomc_calendar_daily.*` |
| Meeting/event inventory, CSV and Parquet | `_data/clean/fomc_meetings.*` |
| Independent date-by-date audit | `_data/clean/calendar_reconciliation.parquet` |
| Figure 2 | `_output/figure2_fomc_meeting_timing.{pdf,png,svg,html}` |
| Updated Figure 2 | `_output/figure2_fomc_meeting_timing_updated.{pdf,png,svg,html}` |
| Validation table and underlying counts | `_output/calendar_validation_by_year.csv`, `_output/calendar_validation_table.tex` |
| Validation figure | `_output/calendar_validation_by_cycle_day.{pdf,png,svg,html}` |
| Missing-date and label-error audit files | `_output/calendar_unmatched_dates.csv`, `_output/calendar_label_mismatches.csv` |
| Explicitly excluded long-cycle dates | `_output/calendar_excluded_dates.csv` |
| Validation result and captions | `_output/calendar_validation_summary.json`, `_output/calendar_captions.json` |
| Executed walkthrough notebook | `_output/02_fomc_calendar.ipynb` |
| Part A report | `_output/part_a_report.pdf` |
| Local ChartBook site | `docs/index.html` |

To view the site, run `python -m http.server 8000 --directory docs` and open
<http://localhost:8000>. The build prepares a local site; GitHub Pages deployment
is a separate team publishing step.

## Samples and configuration

`src/settings.py` commits `START_DATE = "1994-01-01"`,
`END_DATE = "2026-12-03"` and the original 1994-2016 replication window.
These dates ignore environment and command-line overrides. To update the sample,
edit and commit the constants, refresh source pages, and run `doit` again.
Every affected downstream stage depends directly or transitively on settings.
Data availability for return analyses is handled by Parts B-D and the extension;
the calendar cutoff does not imply that a return provider has data through it.

Optional `.env` variables are `DATA_DIR`, `OUTPUT_DIR`, `MANUAL_DATA_DIR` and
`BASE_DIR`; relative paths are resolved against the project root. Defaults work
without a `.env`. See `.env.example`. Generated data and outputs are ignored by
Git. The site builder stages declared assets at their manifest paths when the
machine-specific data/output directories are elsewhere. Analysis uses the
configured paths throughout.

Cached source pages are reused. To request fresh copies explicitly:

```bash
python src/pull_fomc_sources.py --refresh
doit
```

## Calendar conventions and shared interface

The shared file has one row per **Monday-Friday date**, including exchange
holidays and extraordinary closures. The original paper retains those weekdays
and assigns zero stock and bill returns on market closures. Parts using US returns
must distinguish closure dates from unexplained gaps on market-open dates.

- Day 0 is the final day of a scheduled policy meeting, including the second day
  of a two-day meeting.
- Weekends do not advance the clock. Weekday holidays do.
- The six weekdays before the next scheduled meeting are days -6 through -1,
  overriding positive labels from the previous meeting.
- Week -1 is days -6 to -2; week 0 is -1 to 3; week 1 is 4 to 8; week 2 is 9 to 13;
  weeks 3-6 continue in five-weekday blocks. Even weeks are 0, 2, 4, 6.
- Unscheduled meetings, conference calls and notation votes remain in the event
  inventory but do not reset the clock. Cancelled scheduled meetings do not reset it.
- The September 15, 2003 communications-practices session is distinguished from
  the September 16 policy decision using the official agenda.
- The cancelled March 17-18, 2020 meeting is retained with a cancellation flag.
  The March 15 emergency meeting is unscheduled; neither resets the baseline
  clock. This produces a long cycle, explicitly flagged in the daily output.
- Dates beyond day 33 retain their day count and `cycle_week_unbounded`, but
  `cycle_week` is missing and `in_paper_window` is false. Filter this flag before
  comparing even with odd weeks.
- Both adjacent years are loaded to resolve the sample's boundary cycles. Upcoming scheduled meetings provide known premeeting context. Future meetings
  are excluded from completed-meeting histograms.

Full column definitions and join guidance are in
[the shared calendar contract](docs_src/dataframes/fomc_calendar_daily.md).
Use `date` as a one-to-one join key. `cycle_id` is the associated decision date
and switches at day -6; the unmodified distance columns support event windows.

```python
import pandas as pd
from settings import config  # scripts under src/; otherwise set PYTHONPATH=src

calendar = pd.read_parquet(config("DATA_DIR") / "clean/fomc_calendar_daily.parquet")
analysis_dates = calendar.loc[calendar["in_paper_window"]]
# returns must have unique datetime64 date keys.
joined = analysis_dates.merge(returns, on="date", how="left", validate="one_to_one")
```

The NYSE holiday/session indicator comes from the pinned
`pandas-market-calendars` package. International-market date shifts belong in
Part C; they do not change the shared US cycle labels.

## Independent data validation

The baseline calendar is constructed **only from Federal Reserve pages**:
[historical records](https://www.federalreserve.gov/monetarypolicy/fomc_historical.htm)
and [current calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm).
Raw pages, their URLs and SHA-256 hashes are cached in `_data/raw/`.

The authors' published supplement contains `fomc_data_base.dta` and
`process_final_post_01.do`. The input contains meeting flags; the Stata program
constructs cycle-day and week labels. The small committed file
`data_manual/author_scheduled_meetings.csv` projects **only the 275 factual meeting
dates** from that input. `author_reference_provenance.json` records the source,
archive/input/code/projection hashes and full original weekday-grid coverage.
No return data, vendor series, full Stata input or third-party code is committed.
This calendar-only reference lets a clean clone validate without depending on
Wiley's download client compatibility.

`src/author_reference.py` independently implements the Stata lag/lead rules on the
authors' complete weekday grid. It does not import or call the Fed calendar builder.
To verify the compact reference against the original full supplement, optionally
download the journal's **ReplicationCode.zip** to `_data/raw/authors/replication.zip`:

```bash
python src/author_reference.py --verify-archive _data/raw/authors/replication.zip
```

The optional `python src/pull_fomc_sources.py --include-authors` attempts that
public download automatically. Wiley returns HTTP 403 for some automated clients;
the full build uses the versioned calendar-only reference and does not need this
optional archive download.

Acceptance thresholds in `src/calendar_contract.py` were fixed before inspecting
the reconciliation: **zero day/week/meeting-flag errors and zero unmatched dates**.
The expected original sample has 184 meetings, 6,000 weekdays and 5,997 analysis
days after excluding three days beyond day 33. The pipeline outer-joins all
6,000 dates before exclusions and reports missing dates on each side separately.
The validation table and figure show both errors and coverage. Exact calendar
agreement does not validate returns or establish that the return effect persists.

## Pipeline and tests

```text
Fed HTML -> clean event inventory -> shared weekday calendar
                                      |
author meeting-date facts -> independent Stata-rule reference
                                      |
                         outer-join validation + exact checks
                                      |
                    figures/table -> notebook + report + site
```

`dodo.py` declares explicit producer task chains, source-file dependencies and
generated targets for each stage. Each producer also depends on `dodo.py`, so
changes to orchestration invalidate existing outputs.
Cleaning and date labeling live in `src/clean_fomc_calendar.py`; validation is in
`src/validate_fomc_calendar.py`; exhibit generation is separate.

```bash
doit list
pytest -q
```

The tests cover two-day/cross-month meetings, prior-year context, cycle/week
boundaries, holiday counting, unscheduled and cancelled meetings, the 2003 special
session, invalid anchors, duplicate/missing dates and fixed sample configuration.
Tests on built real data skip only if data has not yet been built. The required
pipeline and GitHub Actions first build the public sources, then run all tests,
including real-data validation. There are no credential-dependent Part A tests.

PR-review regressions also cover environment-root overrides, next-year cycle
context, concurrent source refreshes, failed calendar-format publication, and
ChartBook's in-process entry point. Downloads use unique temporary files. Both
calendar formats are staged before publication; a failed staging operation keeps
the old generation, while failed publication removes incomplete calendar outputs.
The site builder calls the pinned ChartBook Python entry point with literal
arguments and restores its temporary working-directory/environment changes.

## Extension (team-supplied pitch)

**Question:** Does the FOMC even-minus-odd return spread differ between small and
large caps after accounting for market beta?

The team plans to use the smallest and largest value-weighted US size-decile
portfolios from the Kenneth French Data Library. The extension will report each
portfolio's even- and odd-week excess returns, raw and beta-adjusted differences,
and Newey-West 95% confidence intervals for 1994-2016 and 2017 through the latest
common available date. A small-minus-large return regression will include an
even-week indicator, market excess return and their interaction, allowing beta to
differ by cycle-week type. A robustness version excludes week 0 and compares
weeks 2, 4, 6 with the same odd-week observations.

The intended user can supply two documented daily return series and rerun this
comparison. Acceptance depends on reproducible estimates, confidence intervals
and observation counts regardless of the estimates' signs or significance.
Part A supplies the shared `is_even_week`, `is_week_zero`,
`is_even_week_ex_week_zero` and `in_paper_window` fields and independent validation;
the portfolio-return analysis is not implemented in this Part A contribution.

## Team integration and contribution credit

Parts B-D should consume the shared calendar rather than maintaining new copies.
Part A report content and generated exhibit inputs can be included in the final
single group report. The current ChartBook catalog registers Part A's source,
clean, reference, audit and exhibit data and can be extended with the other parts.
The original template's unrelated examples remain available but do not run in the
Part A build.

Submit this contribution through a PR reviewed by a teammate, and review a
teammate's PR, to preserve the rubric's individual-contribution evidence. The
local implementation does not itself create, review or merge a GitHub PR.

### Part B — Figure 1

Place the [daily Fama/French 3 Factors CSV](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip)
in `_data/raw/F-F_Research_Data_Factors_daily.csv` (or the corresponding
directory under your configured `DATA_DIR`). Record the data vintage when
reporting your results. Run `doit figure1` to build the shared calendar and
generate the original and updated figures and their underlying CSVs in
`_output/figure1/`.

Returns are compounded separately for equities and Treasury bills over five
weekdays starting on the plotted day. Market holidays carry zero returns.
Post-meeting start dates within six weekdays of the next scheduled meeting are
excluded from the post-meeting profile. The update shows both the full available
sample and the separate 2017-onward profile, both capped at September 30, 2026. The build checks that all 40 original
cycle days are present and compares the four published even-week starting
returns to a fixed tolerance of 1 basis point. The shared Parquet calendar
is the default input for both Figure 1 and the ChartBook daily calendar.
