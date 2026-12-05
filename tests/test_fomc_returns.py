"""Check the return calculation and Figure 1 sample filters."""

import pandas as pd
import pytest

from clean_fama_french import read_daily_factors
from plot_fomc_returns import cycle_profile, five_day_returns


def test_forward_return_includes_holiday_and_starts_on_current_day(tmp_path):
    source = tmp_path / "daily.csv"
    source.write_text(
        "Release notes\n\n,Mkt-RF,SMB,HML,RF\n"
        "20240112,1,0,0,0.1\n20240116,2,0,0,0.1\n"
        "20240117,3,0,0,0.1\n20240118,4,0,0,0.1\nCopyright\n"
    )
    calendar = pd.DataFrame({
        "date": pd.bdate_range("2024-01-12", "2024-01-18"),
        "is_market_holiday": [False, True, False, False, False],
    })
    result = five_day_returns(read_daily_factors(source), calendar)
    expected = 1.011 * 1.021 * 1.031 * 1.041 - 1.001**4
    assert result["forward_excess_return"].iloc[0] == pytest.approx(expected)
    assert result["forward_excess_return"].iloc[1:].isna().all()


def test_profile_filters_nearby_meetings_and_incomplete_sample_windows():
    dates = pd.bdate_range("2024-01-01", periods=8)
    daily = pd.DataFrame({
        "cycle_day": [-6, 15, 16, 34, 3, 4, 5, 6],
        "days_to_next_scheduled_meeting": [6, 6, 7, 15, 15, 15, 15, 15],
        "forward_excess_return": [0.01] * 8,
    }, index=dates)
    result = cycle_profile(daily, dates[0], dates[-1])
    assert result.index.tolist() == [-6, 16]
