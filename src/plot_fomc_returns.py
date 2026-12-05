"""Replicate Figure 1 and compare the FOMC-cycle profile with newer data."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib.pyplot as plt
import pandas as pd

from atomic_io import publish_staged_files
from clean_fama_french import read_daily_factors
from settings import END_DATE, FIGURE1_UPDATE_END_DATE, REPLICATION_END_DATE, REPLICATION_START_DATE, config


def five_day_returns(factors, calendar):
    """Compound market and T-bill returns separately on the weekday grid."""
    daily = calendar.set_index("date", verify_integrity=True).sort_index()
    expected = pd.bdate_range(daily.index.min(), daily.index.max())
    if not daily.index.equals(expected):
        raise ValueError("Part A must supply a continuous Monday–Friday date grid")
    daily = daily.loc[factors.index.min() : factors.index.max()].join(factors)
    if daily[["market_excess", "risk_free"]].isna().any(axis=1).where(
        ~daily["is_market_holiday"], False
    ).any():
        raise ValueError("Missing Fama–French returns on a trading day")
    daily.loc[daily["is_market_holiday"], ["market_excess", "risk_free"]] = 0.0
    market = daily["market_excess"] + daily["risk_free"]
    daily["forward_excess_return"] = (
        (1 + market).rolling(5).apply(lambda values: values.prod(), raw=True)
        - (1 + daily["risk_free"]).rolling(5).apply(lambda values: values.prod(), raw=True)
    ).shift(-4)
    return daily


def cycle_profile(daily, start, end):
    """Average complete five-weekday windows by their starting cycle day."""
    sample = daily.loc[start:end].iloc[:-4]
    eligible = sample["cycle_day"].between(-6, 33) & (
        sample["cycle_day"].lt(0) | sample["days_to_next_scheduled_meeting"].gt(6)
    )
    profile = sample.loc[eligible].groupby("cycle_day")["forward_excess_return"].agg(
        mean_return="mean", observations="count"
    )
    return profile.loc[profile["observations"].gt(0)]


# Figure 1 discussion in the paper, expressed as decimal returns.
PAPER_RETURNS = {-1: 0.0057, 9: 0.0033, 19: 0.0046, 29: 0.0060}
# One basis point allows for published rounding and factor-data revisions.
REPLICATION_TOLERANCE = 0.0001


def validate_paper_profile(profile):
    """Check coverage and the four published even-week start estimates."""
    if set(profile.index) != set(range(-6, 34)):
        raise ValueError("Figure 1 replication must cover all 40 cycle days")
    reference = pd.Series(PAPER_RETURNS)
    differences = (profile["mean_return"].reindex(reference.index) - reference).abs()
    failures = differences[~differences.le(REPLICATION_TOLERANCE)]
    if not failures.empty:
        raise ValueError(f"Figure 1 replication exceeds 1 bp at cycle days {failures.index.tolist()}")


def build_figures(factors_path, calendar_path, output):
    """Write the original and updated profiles and their plotted data."""
    factors = read_daily_factors(factors_path)
    calendar = (
        pd.read_parquet(calendar_path) if calendar_path.suffix == ".parquet"
        else pd.read_csv(calendar_path, parse_dates=["date"])
    )
    daily = five_day_returns(factors, calendar)
    output.mkdir(parents=True, exist_ok=True)
    update_start = (pd.Timestamp(REPLICATION_END_DATE) + pd.Timedelta(days=1)).date()
    end = min(pd.Timestamp(END_DATE), pd.Timestamp(FIGURE1_UPDATE_END_DATE), daily.index.max()).date()
    original = cycle_profile(daily, REPLICATION_START_DATE, REPLICATION_END_DATE)
    updated = cycle_profile(daily, REPLICATION_START_DATE, end)
    out_of_sample = cycle_profile(daily, update_start, end)
    if original.empty or out_of_sample.empty:
        raise ValueError("The inputs must cover the replication and update periods")

    validate_paper_profile(original)
    with TemporaryDirectory(dir=output, prefix=".figure1-") as temporary:
        staging = Path(temporary)
        write_figure_artifacts(staging, original, updated, out_of_sample, end)
        publish_staged_files(staging, output / "figure1", sorted(p.name for p in staging.iterdir()))


def write_figure_artifacts(staging, original, updated, out_of_sample, end):
    """Render all six artifacts before publication."""
    for stem, series in (
        ("figure1_fomc_stock_returns", {"1994–2016": original}),
        ("figure1_fomc_stock_returns_updated", {
            "1994–2016": original,
            f"1994 through {end}": updated,
            f"2017 through {end}": out_of_sample,
        }),
    ):
        pd.concat(series, names=["sample", "cycle_day"]).to_csv(staging / f"{stem}.csv")
        fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
        for label, profile in series.items():
            for left, right in ((-6, -1), (0, 33)):
                section = profile.reindex(range(left, right + 1))
                ax.plot(section.index, 100 * section["mean_return"], marker=".",
                        label=label if left < 0 else None,
                        color=f"C{list(series).index(label)}")
        ax.axhline(0, color="0.65", linewidth=0.8)
        ax.set(xlabel="FOMC cycle day (weekends excluded)",
               ylabel="Mean five-day equity excess return (%)")
        ax.legend(frameon=False)
        fig.savefig(staging / f"{stem}.png", dpi=150)
        fig.savefig(staging / f"{stem}.pdf")
        plt.close(fig)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--factors", type=Path, required=True)
    parser.add_argument("--calendar", type=Path, default=config("DATA_DIR") / "clean/fomc_calendar_daily.parquet")
    parser.add_argument("--output", type=Path, default=config("OUTPUT_DIR"))
    args = parser.parse_args()
    build_figures(args.factors, args.calendar, args.output)
