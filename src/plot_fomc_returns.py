"""Replicate Figure 1 and compare the FOMC-cycle profile with newer data."""

from argparse import ArgumentParser
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp

import matplotlib.pyplot as plt
import pandas as pd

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


def build_figures(factors_path, calendar_path, output):
    """Write the original and updated profiles and their plotted data."""
    factors = read_daily_factors(factors_path)
    calendar = pd.read_csv(calendar_path, parse_dates=["date"])
    daily = five_day_returns(factors, calendar)
    output.mkdir(parents=True, exist_ok=True)
    update_start = (pd.Timestamp(REPLICATION_END_DATE) + pd.Timedelta(days=1)).date()
    end = min(pd.Timestamp(END_DATE), pd.Timestamp(FIGURE1_UPDATE_END_DATE), daily.index.max()).date()
    original = cycle_profile(daily, REPLICATION_START_DATE, REPLICATION_END_DATE)
    updated = cycle_profile(daily, REPLICATION_START_DATE, end)
    out_of_sample = cycle_profile(daily, update_start, end)
    if original.empty or out_of_sample.empty:
        raise ValueError("The inputs must cover the replication and update periods")

    generation = Path(mkdtemp(dir=output, prefix=".figure1-"))
    staged_link = generation / "publish"
    try:
        write_figure_artifacts(generation, original, updated, out_of_sample, end)
        staged_link.symlink_to(generation.name, target_is_directory=True)
        staged_link.replace(output / "figure1")
    except Exception:
        rmtree(generation)
        raise


def write_figure_artifacts(staging, original, updated, out_of_sample, end):
    """Render all six artifacts before switching the published directory."""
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
    parser.add_argument("--calendar", type=Path, default=config("DATA_DIR") / "clean/fomc_calendar_daily.csv")
    parser.add_argument("--output", type=Path, default=config("OUTPUT_DIR"))
    args = parser.parse_args()
    build_figures(args.factors, args.calendar, args.output)
