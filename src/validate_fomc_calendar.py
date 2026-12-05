"""Reconcile Fed-built labels with the independent author calendar date by date.

All 6,000 original-sample weekdays are reconciled before excluding the paper's
three long-cycle days. Missing dates are reported separately from label errors.
Acceptance criteria come from calendar_contract.py, fixed before comparison.
"""

import json

import pandas as pd

from author_reference import load_author_reference
from calendar_contract import (
    EXPECTED_REPLICATION_ANALYSIS_DAYS,
    EXPECTED_REPLICATION_MEETINGS,
    MAX_LABEL_MISMATCHES,
    MAX_UNMATCHED_COMPARABLE_DATES,
)
from settings import REPLICATION_END_DATE, REPLICATION_START_DATE, config


def same_with_missing(left, right):
    """Treat two missing week labels as equal, and only one missing as unequal."""
    return left.eq(right).fillna(False) | (left.isna() & right.isna())


def reconcile_calendar(calendar, reference):
    """Outer-join both original-sample date grids, with no date or label shifts."""

    def original(frame):
        return frame.loc[
            frame["date"].between(REPLICATION_START_DATE, REPLICATION_END_DATE)
        ].copy()

    ours, theirs = original(calendar), original(reference)
    if ours["date"].duplicated().any() or theirs["date"].duplicated().any():
        raise ValueError("Date keys must be unique on both sides of reconciliation")
    audit = ours.merge(
        theirs, on="date", how="outer", validate="one_to_one", indicator=True
    )
    audit["comparable"] = audit["_merge"].eq("both")
    audit["cycle_day_mismatch"] = audit["comparable"] & ~same_with_missing(
        audit["cycle_day"], audit["author_cycle_day"]
    )
    audit["cycle_week_mismatch"] = audit["comparable"] & ~same_with_missing(
        audit["cycle_week"], audit["author_cycle_week"]
    )
    audit["anchor_mismatch"] = audit["comparable"] & ~same_with_missing(
        audit["is_scheduled_meeting_day"], audit["author_fomc"]
    )
    audit["any_mismatch"] = audit[
        ["cycle_day_mismatch", "cycle_week_mismatch", "anchor_mismatch"]
    ].any(axis=1)
    return audit.sort_values("date").reset_index(drop=True)


def acceptance_errors(summary):
    """Return every failed predeclared acceptance criterion."""
    checks = {
        "cycle_day_mismatches": MAX_LABEL_MISMATCHES,
        "cycle_week_mismatches": MAX_LABEL_MISMATCHES,
        "anchor_mismatches": MAX_LABEL_MISMATCHES,
        "calendar_only_dates": MAX_UNMATCHED_COMPARABLE_DATES,
        "author_only_dates": MAX_UNMATCHED_COMPARABLE_DATES,
    }
    errors = [
        f"{key}: {summary[key]} > {limit}"
        for key, limit in checks.items()
        if summary[key] > limit
    ]
    for key, expected in [
        ("replication_meetings", EXPECTED_REPLICATION_MEETINGS),
        ("replication_analysis_days", EXPECTED_REPLICATION_ANALYSIS_DAYS),
    ]:
        if summary[key] != expected:
            errors.append(f"{key}: {summary[key]} != {expected}")
    return errors


def validation_outputs(calendar, meetings, reference):
    """Create the complete audit, annual validation table, and chart-ready counts."""
    audit = reconcile_calendar(calendar, reference)
    rows = []
    for year, group in audit.groupby(audit["date"].dt.year):
        count = int(group["comparable"].sum())
        rows.append(
            {
                "year": int(year),
                "calendar_dates": int(group["_merge"].ne("right_only").sum()),
                "author_dates": int(group["_merge"].ne("left_only").sum()),
                "compared_dates": count,
                "calendar_only": int(group["_merge"].eq("left_only").sum()),
                "author_only": int(group["_merge"].eq("right_only").sum()),
                "day_mismatches": int(group["cycle_day_mismatch"].sum()),
                "week_mismatches": int(group["cycle_week_mismatch"].sum()),
                "anchor_mismatches": int(group["anchor_mismatch"].sum()),
                "match_rate_pct": 100 * (1 - group["any_mismatch"].sum() / count)
                if count
                else None,
            }
        )
    annual = pd.DataFrame(rows)
    by_day = (
        audit.loc[audit["comparable"]]
        .groupby("author_cycle_day", dropna=False)
        .agg(
            compared_dates=("date", "size"),
            mismatch_dates=("any_mismatch", "sum"),
        )
        .reset_index()
    )
    by_day["mismatch_rate_pct"] = (
        100 * by_day["mismatch_dates"] / by_day["compared_dates"]
    )
    orig = calendar.loc[
        calendar["date"].between(REPLICATION_START_DATE, REPLICATION_END_DATE)
    ]
    orig_meetings = (
        meetings["meeting_end"].between(REPLICATION_START_DATE, REPLICATION_END_DATE)
        & meetings["is_cycle_anchor"]
    )
    summary = {
        "replication_meetings": int(orig_meetings.sum()),
        "replication_weekdays": len(orig),
        "replication_analysis_days": int(orig["in_paper_window"].sum()),
        "replication_excluded_long_cycle_days": int(orig["outside_paper_window"].sum()),
        "compared_dates": int(audit["comparable"].sum()),
        "calendar_only_dates": int(audit["_merge"].eq("left_only").sum()),
        "author_only_dates": int(audit["_merge"].eq("right_only").sum()),
        "cycle_day_mismatches": int(audit["cycle_day_mismatch"].sum()),
        "cycle_week_mismatches": int(audit["cycle_week_mismatch"].sum()),
        "anchor_mismatches": int(audit["anchor_mismatch"].sum()),
        "updated_weekdays": len(calendar),
        "updated_analysis_days": int(calendar["in_paper_window"].sum()),
        "updated_outside_paper_window": int(calendar["outside_paper_window"].sum()),
        "updated_completed_meetings": int(
            (
                meetings["is_cycle_anchor"]
                & ~meetings["is_future"]
                & meetings["meeting_end"].ge(calendar["date"].min())
            ).sum()
        ),
        "sample_end": calendar["date"].max().strftime("%Y-%m-%d"),
        "tolerances": {
            "label_mismatches": MAX_LABEL_MISMATCHES,
            "unmatched_dates": MAX_UNMATCHED_COMPARABLE_DATES,
        },
        "week_counts_original": {
            str(int(k)): int(v)
            for k, v in orig["cycle_week"].value_counts().sort_index().items()
        },
    }
    summary["acceptance_errors"] = acceptance_errors(summary)
    summary["status"] = "PASS" if not summary["acceptance_errors"] else "FAIL"
    return audit, annual, by_day, summary


def validate_calendar():
    """Save audit artifacts even on failure, then enforce exact agreement."""
    clean, output = config("DATA_DIR") / "clean", config("OUTPUT_DIR")
    output.mkdir(parents=True, exist_ok=True)
    daily = pd.read_parquet(clean / "fomc_calendar_daily.parquet")
    meetings = pd.read_parquet(clean / "fomc_meetings.parquet")
    reference = load_author_reference()
    reference.to_parquet(clean / "author_calendar_reference.parquet", index=False)
    audit, annual, by_day, summary = validation_outputs(daily, meetings, reference)
    audit.to_parquet(clean / "calendar_reconciliation.parquet", index=False)
    annual.to_csv(output / "calendar_validation_by_year.csv", index=False)
    by_day.to_csv(output / "calendar_validation_by_cycle_day.csv", index=False)
    audit.loc[~audit["comparable"]].to_csv(
        output / "calendar_unmatched_dates.csv", index=False
    )
    audit.loc[audit["any_mismatch"]].to_csv(
        output / "calendar_label_mismatches.csv", index=False
    )
    daily.loc[daily["outside_paper_window"]].to_csv(
        output / "calendar_excluded_dates.csv", index=False
    )
    (output / "calendar_validation_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n"
    )
    if summary["acceptance_errors"]:
        raise ValueError(
            "Calendar validation failed: " + "; ".join(summary["acceptance_errors"])
        )
    print(
        f"PASS: exact agreement on {summary['compared_dates']:,} dates; no unmatched dates."
    )


if __name__ == "__main__":
    validate_calendar()
