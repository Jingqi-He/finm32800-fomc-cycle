# Project overview

Part A builds the shared FOMC calendar from Federal Reserve meeting records,
replicates Figure 2, extends the calendar through the committed sample end, and
reconciles cycle-day, week and meeting labels against the authors' published
replication materials.

Start with **Part A calendar walkthrough** under Notebooks. The Pipeline Dataframes
catalog traces the official event inventory to the shared calendar, and the
independent author reference to the date-by-date reconciliation. The chart catalog
contains Figure 2, its update and the validation figure. Each exhibit's caption
reports the check, its outcome and what it establishes.

The local PDF report is generated at `_output/part_a_report.pdf`. The repository's
README explains the one-command build and shared data contract. Parts B-D and the
small-versus-large-cap extension can build on this calendar.

```{toctree}
:maxdepth: 1
project_overview/data_sources
project_overview/goals
project_overview/methodology
```
