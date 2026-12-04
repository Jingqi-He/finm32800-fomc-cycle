# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.7
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # Part A: the shared FOMC calendar
#
# The Fed-built calendar is the common date key for Parts B, C, D and the size
# extension. This notebook loads the pipeline's artifacts; it does not maintain
# a competing calendar. A weekday holiday stays on the clock. US return scripts
# must explicitly assign zero returns on market closures when matching the paper.

# %%
import json

import pandas as pd
from IPython.display import Image, display

from settings import config

clean = config("DATA_DIR") / "clean"
output = config("OUTPUT_DIR")
calendar = pd.read_parquet(clean / "fomc_calendar_daily.parquet")
meetings = pd.read_parquet(clean / "fomc_meetings.parquet")
summary = json.loads((output / "calendar_validation_summary.json").read_text())
summary

# %% [markdown]
# ## The data contract
#
# `date` is unique and contains every Monday-Friday date, including full market
# closures. The clock counts weekdays, with day 0 on the final day of a scheduled
# meeting. The six weekdays before the next meeting are days -6 to -1. Thus week
# 0 starts on day -1, and `cycle_week = floor((cycle_day + 1) / 5)` within -6 to 33.
# `cycle_week` is missing outside that window; `cycle_week_unbounded` retains the
# extended count for diagnosis. Do not classify these missing weeks as odd weeks.

# %%
columns = ["date", "cycle_meeting_date", "cycle_day", "cycle_week", "is_even_week", "is_market_holiday"]
calendar.loc[calendar.date.between("1994-01-31", "1994-02-10"), columns]

# %% [markdown]
# ## Edge cases
#
# A two-day meeting is anchored on its second day. Weekends are omitted, while
# weekday market closures advance the clock. The cancelled March 2020 scheduled
# meeting and the emergency meeting are kept in the event inventory; neither
# resets the clock. Long cycles are retained in the shared file and explicitly
# flagged for exclusion when reproducing the paper's analysis.

# %%
calendar.loc[calendar.date.between("1994-03-30", "1994-04-05"), columns]

# %%
meetings.loc[meetings.meeting_end.between("2020-03-01", "2020-03-31"),
             ["meeting_start", "meeting_end", "event_type", "is_cancelled", "is_cycle_anchor"]]

# %% [markdown]
# ## Figure 2 and the update
#
# The original exhibit counts scheduled meeting end dates by calendar day of year,
# using one-day bins. The update uses completed meetings through the committed
# sample end. Its distribution describes the calendar; it makes no claim about
# whether equity returns still show the even-week pattern.

# %%
display(Image(filename=str(output / "figure2_fomc_meeting_timing.png")))
display(Image(filename=str(output / "figure2_fomc_meeting_timing_updated.png")))

# %% [markdown]
# ## Independent data validation
#
# The reference uses only scheduled dates from the authors' published Stata input,
# and a separate literal implementation of their lag/lead algorithm. No labels
# from our Fed builder feed that reference. Every original-sample weekday is
# outer-joined before any exclusions. Tolerances were fixed at zero mismatched
# labels and zero unmatched dates. Coverage failures are reported separately.

# %%
pd.read_csv(output / "calendar_validation_by_year.csv")

# %%
display(Image(filename=str(output / "calendar_validation_by_cycle_day.png")))

# %% [markdown]
# ## Join the calendar to a return series
#
# Other parts should use a left join from the calendar when reproducing the US
# weekday grid, with `validate="one_to_one"`. Check unmatched market-open dates
# before filling missing values; a download gap on an open day is not a holiday.
# For the size extension, first select `in_paper_window`, then use `is_even_week`.
# For its robustness comparison, exclude `is_week_zero`. International return
# date shifts are the responsibility of Part C and should not change this calendar.

# %%
analysis_dates = calendar.loc[calendar.in_paper_window].copy()
robustness_dates = analysis_dates.loc[~analysis_dates.is_week_zero]
analysis_dates.groupby("cycle_week").size().rename("weekdays")
