"""Purposeful tests for calendar conventions, data integrity, and reconciliation."""

import json

import pandas as pd
import pytest

from clean_fomc_calendar import (
    build_cycle_calendar,
    event_record,
    parse_date_span,
    parse_historical_page,
    parse_modern_page,
)
from settings import END_DATE, START_DATE, config
from validate_fomc_calendar import acceptance_errors, reconcile_calendar


def events_for(labels):
    """Make small explicit policy-event inputs without downloading any data."""
    return pd.DataFrame(
        [
            event_record(label, year, "https://example.test/fed")
            for label, year in labels
        ]
    )


@pytest.mark.parametrize(
    "label,year,first,last",
    [
        ("February 3-4 Meeting - 1994", 1994, "1994-02-03", "1994-02-04"),
        ("January 31-February 1 Meeting - 1995", 1995, "1995-01-31", "1995-02-01"),
        ("April/May 30-1 Meeting - 2013", 2013, "2013-04-30", "2013-05-01"),
        ("Jan/Feb 31-1*", 2023, "2023-01-31", "2023-02-01"),
        ("March 23 (notation vote) - 2020", 2020, "2020-03-23", "2020-03-23"),
    ],
)
def test_date_span_variants(label, year, first, last):
    assert parse_date_span(label, year) == (pd.Timestamp(first), pd.Timestamp(last))


def test_bad_date_is_rejected():
    with pytest.raises(ValueError):
        parse_date_span("a calendar layout we do not recognise", 2026)


def test_historical_parser_preserves_cancelled_and_unscheduled_events():
    html = """<h5>January 28-29 Meeting - 2020</h5>
        <h5>March 15 (unscheduled) Meeting - 2020</h5>
        <h5>March 17-18 (cancelled) Meeting - 2020</h5>"""
    rows = parse_historical_page(html, 2020)
    assert [r["is_cycle_anchor"] for r in rows] == [True, False, False]
    assert rows[-1]["is_cancelled"]
    assert rows[1]["event_type"] == "unscheduled_meeting"


def test_modern_parser_uses_second_day_and_ignores_other_years():
    html = """<div class='panel'><h4>2024 FOMC Meetings</h4>
        <div class='fomc-meeting'><div class='fomc-meeting__month'>Apr/May</div>
        <div class='fomc-meeting__date'>30-1*</div></div></div>"""
    rows = parse_modern_page(html, 2024, 2024)
    assert rows[0]["meeting_end"] == pd.Timestamp("2024-05-01")
    with pytest.raises(ValueError, match="No modern"):
        parse_modern_page(html, 2025, 2025)


@pytest.fixture
def calendar_1994():
    events = events_for(
        [
            ("December 21 Meeting - 1993", 1993),
            ("February 3-4 Meeting - 1994", 1994),
            ("March 22 Meeting - 1994", 1994),
            ("May 17 Meeting - 1994", 1994),
        ]
    )
    return build_cycle_calendar(events, "1994-01-01", "1994-04-05").set_index("date")


@pytest.mark.parametrize(
    "date,day,week",
    [
        ("1994-01-03", 9, 2),  # prior-year meeting context
        ("1994-02-03", -1, 0),  # first day of a two-day meeting
        ("1994-02-04", 0, 0),  # second day, the policy decision
        ("1994-02-07", 1, 0),  # weekend does not advance clock
        ("1994-02-09", 3, 0),
        ("1994-02-10", 4, 1),
        ("1994-02-17", 9, 2),
        ("1994-03-14", -6, -1),  # next cycle owns premeeting week
        ("1994-03-18", -2, -1),
        ("1994-03-21", -1, 0),
        ("1994-03-22", 0, 0),
    ],
)
def test_week_boundaries_and_cycle_transitions(calendar_1994, date, day, week):
    row = calendar_1994.loc[date]
    assert (row["cycle_day"], row["cycle_week"]) == (day, week)


def test_market_holiday_stays_on_weekday_clock(calendar_1994):
    assert calendar_1994.loc["1994-04-01", "is_market_holiday"]  # Good Friday
    assert calendar_1994.loc["1994-04-01", "cycle_day"] == 8
    assert calendar_1994.loc["1994-04-04", "cycle_day"] == 9
    assert not (calendar_1994.index.dayofweek >= 5).any()


def test_unscheduled_meeting_does_not_reset_clock():
    events = events_for(
        [
            ("March 20 Meeting - 2001", 2001),
            ("April 18 Conference Call - 2001", 2001),
            ("May 15 Meeting - 2001", 2001),
        ]
    )
    daily = build_cycle_calendar(events, "2001-04-18", "2001-04-18").iloc[0]
    assert daily["cycle_day"] == 21
    assert daily["has_unscheduled_event"]


def test_cancelled_meeting_and_long_cycle_are_explicit():
    events = events_for(
        [
            ("January 28-29 Meeting - 2020", 2020),
            ("March 15 (unscheduled) Meeting - 2020", 2020),
            ("March 17-18 (cancelled) Meeting - 2020", 2020),
            ("April 28-29 Meeting - 2020", 2020),
        ]
    )
    row = build_cycle_calendar(events, "2020-03-18", "2020-03-18").iloc[0]
    assert row["cycle_day"] == 35
    assert row["outside_paper_window"] and pd.isna(row["cycle_week"])
    assert not row["is_even_week"]


def test_special_communications_session_is_not_an_anchor():
    assert not event_record("September 15 Meeting - 2003", 2003, "fed")[
        "is_cycle_anchor"
    ]


def test_weekend_anchor_is_rejected():
    events = events_for([("March 15 Meeting - 2020", 2020)])
    with pytest.raises(ValueError, match="weekdays"):
        build_cycle_calendar(events, "2020-03-16", "2020-03-18")


def test_missing_dates_and_wrong_labels_are_not_hidden_by_inner_join():
    ours = pd.DataFrame(
        {
            "date": pd.to_datetime(["1994-02-03", "1994-02-04"]),
            "cycle_day": [-1, 1],
            "cycle_week": [0, 0],
            "is_scheduled_meeting_day": [False, True],
        }
    )
    theirs = pd.DataFrame(
        {
            "date": pd.to_datetime(["1994-02-04", "1994-02-07"]),
            "author_cycle_day": [0, 1],
            "author_cycle_week": [0, 0],
            "author_fomc": [True, False],
        }
    )
    audit = reconcile_calendar(ours, theirs)
    assert audit["_merge"].value_counts().to_dict() == {
        "left_only": 1,
        "right_only": 1,
        "both": 1,
    }
    assert audit["cycle_day_mismatch"].sum() == 1


def test_duplicate_date_keys_are_rejected():
    ours = pd.DataFrame({"date": pd.to_datetime(["1994-02-04", "1994-02-04"])})
    with pytest.raises(ValueError, match="unique"):
        reconcile_calendar(ours, pd.DataFrame({"date": pd.to_datetime(["1994-02-04"])}))


def test_committed_analysis_dates_ignore_environment(monkeypatch):
    monkeypatch.setenv("START_DATE", "1900-01-01")
    monkeypatch.setenv("END_DATE", "2099-12-31")
    assert config("START_DATE") == pd.Timestamp(START_DATE)
    assert config("END_DATE") == pd.Timestamp(END_DATE)


@pytest.mark.integration
def test_real_calendar_reconciles_exactly_and_preserves_sample_counts():
    path = config("OUTPUT_DIR") / "calendar_validation_summary.json"
    if not path.exists():
        pytest.skip(
            "Build real source artifacts with doit calendar_validation; CI builds them before pytest."
        )
    summary = json.loads(path.read_text())
    assert not acceptance_errors(summary)
    assert summary["compared_dates"] == 6000
    assert summary["replication_excluded_long_cycle_days"] == 3
    assert summary["week_counts_original"] == {
        "-1": 920,
        "0": 920,
        "1": 920,
        "2": 924,
        "3": 914,
        "4": 831,
        "5": 448,
        "6": 120,
    }


@pytest.mark.integration
def test_real_data_coverage_and_scheduled_meeting_counts():
    clean = config("DATA_DIR") / "clean"
    if not (clean / "fomc_calendar_daily.parquet").exists():
        pytest.skip("Run doit calendar_clean first; CI builds real data before pytest.")
    daily = pd.read_parquet(clean / "fomc_calendar_daily.parquet")
    assert daily["date"].tolist() == pd.bdate_range(START_DATE, END_DATE).tolist()
    meetings = pd.read_parquet(clean / "fomc_meetings.parquet")
    scheduled = meetings.loc[meetings["is_cycle_anchor"]]
    original = scheduled.loc[
        scheduled["meeting_end"].between("1994-01-01", "2016-12-31")
    ]
    assert original.groupby(original["meeting_end"].dt.year).size().eq(8).all()
    assert len(scheduled.loc[scheduled["meeting_end"].dt.year.eq(2020)]) == 7
