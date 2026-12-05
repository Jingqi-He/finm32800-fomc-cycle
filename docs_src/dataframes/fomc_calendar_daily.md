# Shared calendar contract

One row per Monday-Friday date, including holidays and extraordinary NYSE closures.
`date` is unique, timezone-free, and stored as an ISO date in CSV. CSV and Parquet
versions are generated in `_data/clean/`. Weekends have no rows.

| Field | Meaning |
|---|---|
| `date` | Join key; all weekdays within the committed sample |
| `cycle_id`, `cycle_meeting_date` | ISO meeting-date identifier and typed date of the scheduled policy decision |
| `cycle_day` | Weekdays from that decision; the six premeeting weekdays are -6 to -1 |
| `cycle_week` | `floor((cycle_day+1)/5)` on days -6 through 33; missing outside this range |
| `cycle_week_unbounded` | Same formula without the paper-window restriction; diagnostic use |
| `in_paper_window` | Select before reproducing the paper's analysis |
| `is_even_week` | True only for paper weeks 0, 2, 4, 6 |
| `is_week_zero` | True on cycle days -1 through 3 |
| `is_even_week_ex_week_zero` | True only in paper weeks 2, 4, 6 |
| `days_since_scheduled_meeting` | Unmodified weekday distance from the most recent anchor |
| `days_to_next_scheduled_meeting` | Weekday distance to the next anchor, even in the premeeting region |
| `is_scheduled_meeting_day` | Scheduled, non-cancelled policy decision date |
| `has_unscheduled_event` | Unscheduled call, meeting, notation vote, or special session occurs that date |
| `has_cancelled_scheduled_meeting` | A cancelled scheduled meeting would have ended that date |
| `is_trading_day` | NYSE session according to pandas-market-calendars |
| `is_market_holiday` | Weekday without a NYSE session, including exceptional closures |
| `outside_paper_window` | Retained for audit, excluded under the paper's window rule |

Week 0 is days -1 through 3, week 1 is 4 through 8, week 2 is 9 through 13,
and so on. The next cycle owns days -6 through -1. `cycle_id` therefore switches
six weekdays before the scheduled meeting. Grouping by this identifier differs
from measuring returns strictly between two decisions. Use the explicit distance
columns when Parts B or D build event windows.

Two-day meetings use the last day. Weekday holidays advance the clock; return
calculations must assign the paper's zero returns on full market closures. Before
filling returns, check for unexplained missing observations on market-open dates.
For international returns, retain this US clock and apply the intended market-time-zone
shift in Part C.

Long cycles retain their day count. Always select `in_paper_window` before comparing
even and odd weeks. For the size-extension robustness test, then exclude
`is_week_zero`. Select the latest common date available in both return series
without changing calendar labels.

Source lineage: official Fed HTML -> event inventory -> shared daily calendar.
The author reference is separate and used only for reconciliation.
