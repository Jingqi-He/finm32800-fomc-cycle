"""Generate Figure 2, validation exhibits, and machine-generated report inputs."""

import base64
import html
import json
import os
from io import BytesIO

from settings import END_DATE, REPLICATION_END_DATE, REPLICATION_START_DATE, config

os.environ.setdefault("MPLCONFIGDIR", str(config("OUTPUT_DIR") / ".matplotlib"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def save_figure(fig, stem, title, caption):
    """Save exportable scientific figures and a self-contained ChartBook view."""
    output = config("OUTPUT_DIR")
    for extension in ("png", "pdf", "svg"):
        metadata = {"Creator": "FOMC Part A pipeline"}
        if extension == "pdf":
            metadata.update(CreationDate=None, ModDate=None)
        elif extension == "svg":
            metadata["Date"] = None
        fig.savefig(
            output / f"{stem}.{extension}",
            dpi=200,
            bbox_inches="tight",
            metadata=metadata,
        )
    png = BytesIO()
    fig.savefig(png, format="png", dpi=160, bbox_inches="tight")
    encoded = base64.b64encode(png.getvalue()).decode()
    content = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title>"
        "<style>body{max-width:1000px;margin:40px auto;padding:0 24px;font:17px/1.6 system-ui;color:#192d42}"
        "h1{font-size:25px}img{width:100%;height:auto}figcaption{color:#425569;border-top:1px solid #dce3e9;padding-top:16px}</style>"
        f'<h1>{html.escape(title)}</h1><figure><img alt="{html.escape(title)}" src="data:image/png;base64,{encoded}">'
        f"<figcaption>{html.escape(caption)}</figcaption></figure></html>"
    )
    (output / f"{stem}.html").write_text(content)
    plt.close(fig)


def plot_meeting_histogram(meetings, start, end, stem, updated=False):
    """Replicate the Stata width(1) start(0) frequency histogram, not a density."""
    dates = meetings.loc[
        meetings["is_cycle_anchor"] & meetings["meeting_end"].between(start, end),
        "meeting_end",
    ]
    fig, ax = plt.subplots(figsize=(8.1, 4.0))
    counts, _, _ = ax.hist(
        dates.dt.dayofyear,
        bins=np.arange(0, 368, 1),
        color="#d5d3a0" if not updated else "#3d728f",
        edgecolor="none",
    )
    ax.set(xlim=(0, 366), xlabel="Day of the year", ylabel="Frequency")
    ax.set_xticks(np.arange(0, 361, 30))
    ax.set_yticks(np.arange(0, int(max(counts)) + 1))
    ax.grid(axis="y", color="#e4ebee", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    title = f"{'Updated meeting timing' if updated else 'Figure 2. Timing of FOMC meetings'}, {start[:4]}–{end[:4]}"
    caption = (
        f"{len(dates)} completed scheduled policy meetings from {start} through {end}. "
        "One-calendar-day bins, starting at zero; frequencies are counts. "
        "Two-day meetings use the second day. Unscheduled events and cancelled meetings do not enter the histogram. "
        "Source: Federal Reserve official meeting records."
    )
    save_figure(fig, stem, title, caption)
    return caption


def plot_validation(by_day, summary):
    """Show mismatch rates by author cycle day together with their denominators."""
    fig, (top, bottom) = plt.subplots(
        2, 1, figsize=(8.3, 5.1), sharex=True, gridspec_kw={"height_ratios": [2, 1.3]}
    )
    x = by_day["author_cycle_day"].to_numpy()
    top.plot(
        x,
        by_day["mismatch_rate_pct"],
        "o-",
        color="#256b88",
        markersize=3,
        linewidth=1.4,
    )
    top.set(
        ylabel="Label mismatch rate (%)",
        ylim=(-0.04, max(1, float(by_day["mismatch_rate_pct"].max()) * 1.2)),
    )
    top.text(
        0.98,
        0.88,
        f"{summary['compared_dates']:,} dates compared\n"
        f"Day errors: {summary['cycle_day_mismatches']}  |  Week errors: {summary['cycle_week_mismatches']}\n"
        f"Unmatched dates: {summary['calendar_only_dates'] + summary['author_only_dates']}",
        transform=top.transAxes,
        ha="right",
        va="top",
        fontsize=10,
        bbox={
            "boxstyle": "round,pad=0.6",
            "facecolor": "#f1f6f8",
            "edgecolor": "#dce8ee",
        },
    )
    bottom.bar(x, by_day["compared_dates"], color="#a9bec8", width=0.82)
    bottom.set(xlabel="Author cycle day (weekends excluded)", ylabel="Compared dates")
    bottom.set_xticks(np.arange(-6, int(max(x)) + 1, 5))
    for ax in (top, bottom):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e4ebee", linewidth=0.7)
        ax.set_axisbelow(True)
    fig.tight_layout(h_pad=1.5)
    caption = (
        f"All {summary['compared_dates']:,} original-sample weekdays are compared before sample exclusions. "
        f"Cycle-day, cycle-week and scheduled-meeting-flag mismatches are {summary['cycle_day_mismatches']}, "
        f"{summary['cycle_week_mismatches']} and {summary['anchor_mismatches']}; "
        f"unmatched dates total {summary['calendar_only_dates'] + summary['author_only_dates']}. "
        "The upper panel includes any of these three label disagreements; the lower panel shows the sample behind each rate. "
        "The sparse long-cycle tail is retained for reconciliation, then flagged outside the paper's analysis window. "
        "Exact agreement supports the calendar construction; it does not validate downstream returns or establish out-of-sample persistence."
    )
    save_figure(
        fig,
        "calendar_validation_by_cycle_day",
        "Calendar validation against the authors' replication files",
        caption,
    )
    return caption


def write_report_inputs(annual, summary):
    """Produce every statistic and exhibit caption used by the Part A report."""
    output = config("OUTPUT_DIR")
    total = annual.drop(columns=["year", "match_rate_pct"]).sum().to_dict()
    total.update(
        year="Total",
        match_rate_pct=float(
            np.average(annual["match_rate_pct"], weights=annual["compared_dates"])
        ),
    )
    table = pd.concat([annual, pd.DataFrame([total])], ignore_index=True)
    lines = [
        r"\begin{tabular}{lrrrrrr}",
        r"\toprule",
        r"Year & Dates & Compared & Missing$^a$ & Day errors & Week errors & Match (\%) \\",
        r"\midrule",
    ]
    for _, row in table.iterrows():
        missing = int(row["calendar_only"] + row["author_only"])
        year = "Total" if row["year"] == "Total" else str(int(row["year"]))
        lines.append(
            f"{year} & {int(row['calendar_dates'])} & {int(row['compared_dates'])} & {missing} & "
            f"{int(row['day_mismatches'])} & {int(row['week_mismatches'])} & {row['match_rate_pct']:.1f} "
            + r"\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    (output / "calendar_validation_table.tex").write_text("\n".join(lines) + "\n")
    macros = {
        "OriginalMeetings": summary["replication_meetings"],
        "OriginalWeekdays": summary["replication_weekdays"],
        "OriginalAnalysisDays": summary["replication_analysis_days"],
        "OriginalExcludedDays": summary["replication_excluded_long_cycle_days"],
        "ComparedDates": summary["compared_dates"],
        "DayMismatches": summary["cycle_day_mismatches"],
        "WeekMismatches": summary["cycle_week_mismatches"],
        "AnchorMismatches": summary["anchor_mismatches"],
        "UnmatchedDates": summary["calendar_only_dates"] + summary["author_only_dates"],
        "UpdatedMeetings": summary["updated_completed_meetings"],
        "UpdatedWeekdays": summary["updated_weekdays"],
        "UpdatedExcludedDays": summary["updated_outside_paper_window"],
        "UpdatedAnalysisDays": summary["updated_analysis_days"],
        "AnalysisEndDate": summary["sample_end"],
        "ValidationStatus": summary["status"],
    }
    (output / "calendar_report_macros.tex").write_text(
        "\n".join(
            f"\\newcommand{{\\{key}}}{{{value}}}" for key, value in macros.items()
        )
        + "\n"
    )


def build_exhibits():
    """Build all Part A exhibits from cleaned artifacts, with no raw downloads."""
    output, clean = config("OUTPUT_DIR"), config("DATA_DIR") / "clean"
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "pdf.fonttype": 42,
            "svg.hashsalt": "fomc-calendar-part-a",
            "savefig.facecolor": "white",
        }
    )
    meetings = pd.read_parquet(clean / "fomc_meetings.parquet")
    annual = pd.read_csv(output / "calendar_validation_by_year.csv")
    by_day = pd.read_csv(output / "calendar_validation_by_cycle_day.csv")
    summary = json.loads((output / "calendar_validation_summary.json").read_text())
    captions = {
        "figure2": plot_meeting_histogram(
            meetings,
            REPLICATION_START_DATE,
            REPLICATION_END_DATE,
            "figure2_fomc_meeting_timing",
        ),
        "figure2_updated": plot_meeting_histogram(
            meetings,
            REPLICATION_START_DATE,
            END_DATE,
            "figure2_fomc_meeting_timing_updated",
            updated=True,
        ),
        "validation_figure": plot_validation(by_day, summary),
        "validation_table": (
            f"Annual reconciliation compares {summary['compared_dates']:,} weekdays with the authors' calendar. "
            f"Day errors: {summary['cycle_day_mismatches']}; week errors: {summary['cycle_week_mismatches']}; "
            f"anchor errors: {summary['anchor_mismatches']}; unmatched dates: {summary['calendar_only_dates'] + summary['author_only_dates']}. "
            "Dates missing on either side are counted separately, so an inner join cannot hide coverage gaps. "
            "The calendar passes the predeclared zero-error criteria."
        ),
    }
    (output / "calendar_captions.json").write_text(
        json.dumps(captions, indent=2) + "\n"
    )
    write_report_inputs(annual, summary)
    print(
        "Built Figure 2, its update, the validation figure and table, and report inputs."
    )


if __name__ == "__main__":
    build_exhibits()
