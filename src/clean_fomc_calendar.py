"""Clean Fed meeting records and construct the shared weekday FOMC calendar.

The clock counts Monday-Friday, including market holidays. The last six weekdays
before the next scheduled decision are relabelled -6,...,-1. Week 0 is -1,...,3.
Cancelled meetings and unscheduled events are retained in the event inventory
but never reset the clock. This module computes no returns or regressions.
"""

import calendar
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
from bs4 import BeautifulSoup

from calendar_contract import EVEN_WEEKS, MAX_PAPER_CYCLE_DAY
from pull_fomc_sources import FED_BASE
from settings import END_DATE, START_DATE, config

MONTHS = {name[:3].lower(): i for i, name in enumerate(calendar.month_name) if i}
SPAN_PATTERN = re.compile(
    r"([A-Za-z]+)(?:/([A-Za-z]+))?\s+(\d{1,2})"
    r"(?:\s*[-\u2013]\s*(?:([A-Za-z]+)\s+)?(\d{1,2}))?"
)


def parse_date_span(text, year):
    """Parse one-day, two-day, and cross-month Fed date labels; fail closed."""
    clean = re.sub(r"\s+-\s+\d{4}\s*$", "", text)
    clean = re.sub(r"\([^)]*\)", "", clean).replace("*", "").strip()
    match = SPAN_PATTERN.match(clean)
    if not match:
        raise ValueError(f"Unrecognised meeting date: {text!r}")
    first_month, slash_month, first_day, range_month, last_day = match.groups()
    m1 = MONTHS[first_month[:3].lower()]
    m2 = MONTHS[(range_month or slash_month or first_month)[:3].lower()]
    start = pd.Timestamp(year=year, month=m1, day=int(first_day))
    end = pd.Timestamp(
        year=year + int(m2 < m1), month=m2, day=int(last_day or first_day)
    )
    if start > end:
        raise ValueError(f"Reversed meeting dates: {text!r}")
    return start, end


def event_record(label, year, source_url):
    """Classify an event by the official label, preserving special events."""
    start, end = parse_date_span(label, year)
    lower = label.lower()
    cancelled = "cancelled" in lower or "canceled" in lower
    if "conference call" in lower:
        kind = "conference_call"
    elif "notation vote" in lower:
        kind = "notation_vote"
    elif "unscheduled" in lower:
        kind = "unscheduled_meeting"
    else:
        kind = "scheduled_meeting"
    note = ""
    # The September 15 session reviewed communications practices, not a policy
    # decision. Its official agenda and September 16 policy statement establish
    # the distinction independently of the authors' cycle-time labels.
    if end == pd.Timestamp("2003-09-15"):
        kind = "special_session"
        note = "Communications-practices session; policy meeting on September 16."
    return {
        "meeting_start": start,
        "meeting_end": end,
        "event_type": kind,
        "is_scheduled": kind == "scheduled_meeting",
        "is_cancelled": cancelled,
        "is_cycle_anchor": kind == "scheduled_meeting" and not cancelled,
        "source_label": label,
        "source_url": source_url,
        "classification_note": note,
    }


def parse_historical_page(html, year):
    """Read all event headings, including non-policy and cancelled meetings."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for heading in soup.select("h5"):
        label = heading.get_text(" ", strip=True)
        if re.search(rf"-\s*{year}\s*$", label):
            rows.append(
                event_record(label, year, f"{FED_BASE}fomchistorical{year}.htm")
            )
    if not rows:
        raise ValueError(f"No events found on Fed historical page for {year}")
    return rows


def parse_modern_page(html, first_year=2021, last_year=None):
    """Read current calendars, including cross-month dates and future context."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for heading in soup.select("h4"):
        match = re.search(r"(\d{4}) FOMC Meetings", heading.get_text())
        if not match:
            continue
        year = int(match[1])
        if year < first_year or (last_year is not None and year > last_year):
            continue
        panel = heading.find_parent(class_="panel")
        if panel is None:
            raise ValueError(f"Missing calendar panel for {year}")
        for meeting in panel.select(".fomc-meeting"):
            month = meeting.select_one(".fomc-meeting__month")
            days = meeting.select_one(".fomc-meeting__date")
            if month is None or days is None:
                raise ValueError("Missing month or day in Fed calendar")
            label = (
                f"{month.get_text(' ', strip=True)} {days.get_text(' ', strip=True)}"
            )
            rows.append(event_record(label, year, f"{FED_BASE}fomccalendars.htm"))
    if not rows:
        raise ValueError("No modern calendar events found")
    return rows


def load_meeting_events(raw_dir):
    """Combine historical sources with current-year calendar records."""
    raw_dir = Path(raw_dir)
    rows = []
    for year in range(int(START_DATE[:4]) - 1, min(int(END_DATE[:4]), 2020) + 1):
        rows.extend(
            parse_historical_page((raw_dir / "fed" / f"{year}.html").read_bytes(), year)
        )
    if int(END_DATE[:4]) >= 2021:
        rows.extend(
            parse_modern_page(
                (raw_dir / "fed/calendars.html").read_bytes(),
                last_year=int(END_DATE[:4]),
            )
        )
    events = (
        pd.DataFrame(rows)
        .sort_values(["meeting_end", "event_type"])
        .reset_index(drop=True)
    )
    expected_years = set(range(int(START_DATE[:4]) - 1, int(END_DATE[:4]) + 1))
    if set(events["meeting_end"].dt.year) != expected_years:
        raise ValueError("Official sources do not cover every requested calendar year")
    if events.duplicated(["meeting_end", "event_type"]).any():
        raise ValueError("Duplicate Fed event records")
    events["is_future"] = events["meeting_end"] > pd.Timestamp(END_DATE)
    return events


def build_cycle_calendar(events, start=START_DATE, end=END_DATE):
    """Assign one auditable cycle label per weekday; retain long-cycle flags.

    Unscheduled/cancelled events do not become cycle anchors. Two independent
    distances are exposed for downstream forward windows and event analysis.
    The next six weekdays belong to the upcoming cycle even before its day 0.
    """
    dates = pd.bdate_range(start, end)
    anchors = pd.DatetimeIndex(
        events.loc[events["is_cycle_anchor"], "meeting_end"]
    ).sort_values()
    if anchors.has_duplicates or not len(anchors):
        raise ValueError("Cycle anchors must be nonempty and unique")
    if (anchors.dayofweek >= 5).any():
        raise ValueError("Scheduled cycle anchors must be weekdays")
    adays = anchors.values.astype("datetime64[D]")
    ddays = dates.values.astype("datetime64[D]")
    prev_idx = np.searchsorted(adays, ddays, side="right") - 1
    next_idx = prev_idx + 1
    has_prev, has_next = prev_idx >= 0, next_idx < len(anchors)
    since = np.full(len(dates), np.nan)
    until = np.full(len(dates), np.nan)
    since[has_prev] = np.busday_count(adays[prev_idx[has_prev]], ddays[has_prev])
    until[has_next] = np.busday_count(ddays[has_next], adays[next_idx[has_next]])
    premeeting = (until >= 1) & (until <= 6)
    cycle_day = np.where(premeeting, -until, since)
    reference = np.where(premeeting, next_idx, prev_idx)
    reference_dates = np.full(
        len(dates), np.datetime64("NaT", "ns"), dtype="datetime64[ns]"
    )
    known = np.isfinite(cycle_day)
    reference_dates[known] = anchors.values[reference[known]]
    result = pd.DataFrame({"date": dates})
    result["cycle_id"] = pd.DatetimeIndex(reference_dates).strftime("%Y-%m-%d")
    result["cycle_meeting_date"] = reference_dates
    result["cycle_day"] = pd.array(cycle_day, dtype="Int64")
    result["in_paper_window"] = (
        result["cycle_day"].between(-6, MAX_PAPER_CYCLE_DAY).fillna(False)
    )
    result["cycle_week_unbounded"] = (result["cycle_day"] + 1) // 5
    result["cycle_week"] = result["cycle_week_unbounded"].where(
        result["in_paper_window"]
    )
    result["is_even_week"] = (
        result["cycle_week"].isin(EVEN_WEEKS) & result["in_paper_window"]
    )
    result["is_week_zero"] = result["cycle_week"].eq(0).fillna(False)
    result["is_even_week_ex_week_zero"] = (
        result["cycle_week"].isin((2, 4, 6)) & result["in_paper_window"]
    )
    result["days_since_scheduled_meeting"] = pd.array(since, dtype="Int64")
    result["days_to_next_scheduled_meeting"] = pd.array(until, dtype="Int64")
    result["is_scheduled_meeting_day"] = dates.isin(anchors)
    unscheduled = events.loc[~events["is_scheduled"], "meeting_end"]
    result["has_unscheduled_event"] = dates.isin(unscheduled)
    result["has_cancelled_scheduled_meeting"] = dates.isin(
        events.loc[events["is_cancelled"], "meeting_end"]
    )
    sessions = (
        mcal.get_calendar("NYSE")
        .valid_days(start_date=start, end_date=end)
        .tz_localize(None)
    )
    result["is_trading_day"] = dates.isin(sessions)
    result["is_market_holiday"] = ~result["is_trading_day"]
    result["outside_paper_window"] = ~result["in_paper_window"]
    return result


def clean_calendar():
    """Write shared, format-neutral CSV and typed Parquet artifacts."""
    data_dir, output = config("DATA_DIR"), config("OUTPUT_DIR")
    clean = data_dir / "clean"
    clean.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    events = load_meeting_events(data_dir / "raw")
    daily = build_cycle_calendar(events)
    for name, frame in [("fomc_meetings", events), ("fomc_calendar_daily", daily)]:
        frame.to_csv(clean / f"{name}.csv", index=False, date_format="%Y-%m-%d")
        frame.to_parquet(clean / f"{name}.parquet", index=False)
    print(f"Wrote {len(events)} events and {len(daily)} labelled weekdays.")


if __name__ == "__main__":
    clean_calendar()
