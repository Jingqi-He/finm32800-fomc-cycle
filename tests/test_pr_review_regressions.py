"""Regression coverage for the independently verified PR review findings."""

import importlib.util
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pandas as pd
import pytest

import clean_fomc_calendar
import pull_fomc_sources
import settings
from atomic_io import publish_calendar_frames
from build_calendar_site import build_site


def load_settings_copy():
    """Evaluate settings in isolation after configuring this test's environment."""
    spec = importlib.util.spec_from_file_location(
        "review_settings_case", settings.__file__
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_environment_root_precedes_default_and_relative_data_paths(
    tmp_path, monkeypatch
):
    root = tmp_path / "alternate project root"
    monkeypatch.setenv("BASE_DIR", str(root))
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.delenv("MANUAL_DATA_DIR", raising=False)
    monkeypatch.setenv("OUTPUT_DIR", "derived results")
    configured = load_settings_copy()
    assert configured.config("BASE_DIR") == root
    assert configured.config("DATA_DIR") == root / "_data"
    assert configured.config("MANUAL_DATA_DIR") == root / "data_manual"
    assert configured.config("OUTPUT_DIR") == root / "derived results"


def test_relative_base_directory_is_resolved_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BASE_DIR", "relative-root")
    configured = load_settings_copy()
    assert configured.config("BASE_DIR") == tmp_path / "relative-root"
    assert configured.defaults["DATA_DIR"] == tmp_path / "relative-root/_data"


def modern_fixture():
    """Include surplus early years and an early-January next-year anchor."""
    spans = {
        2021: ("January", "27"),
        2022: ("January", "26"),
        2023: ("January", "25"),
        2024: ("January", "3"),
    }
    return "".join(
        f"<div class='panel'><h4>{year} FOMC Meetings</h4>"
        f"<div class='fomc-meeting'><div class='fomc-meeting__month'>{month}</div>"
        f"<div class='fomc-meeting__date'>{day}</div></div></div>"
        for year, (month, day) in spans.items()
    )


def test_modern_start_window_and_next_year_context(tmp_path, monkeypatch):
    monkeypatch.setattr(clean_fomc_calendar, "START_DATE", "2023-01-01")
    monkeypatch.setattr(clean_fomc_calendar, "END_DATE", "2023-12-29")
    (tmp_path / "fed").mkdir()
    (tmp_path / "fed/calendars.html").write_text(modern_fixture())
    meetings = clean_fomc_calendar.load_meeting_events(tmp_path)
    assert set(meetings.meeting_end.dt.year) == {2022, 2023, 2024}
    row = clean_fomc_calendar.build_cycle_calendar(
        meetings, "2023-12-29", "2023-12-29"
    ).iloc[0]
    assert row["cycle_day"] == -3
    assert row["cycle_meeting_date"] == pd.Timestamp("2024-01-03")


def test_historical_download_plan_includes_next_year(monkeypatch):
    monkeypatch.setattr(pull_fomc_sources, "START_DATE", "1994-01-01")
    monkeypatch.setattr(pull_fomc_sources, "END_DATE", "2016-12-31")
    sources = pull_fomc_sources.fed_sources()
    assert "fed/1993.html" in sources
    assert "fed/2017.html" in sources


def test_concurrent_refreshes_publish_complete_files(tmp_path, monkeypatch):
    target = tmp_path / "calendar.html"
    target.write_bytes(b"old complete version")
    content = b"new complete calendar version"
    barrier = Barrier(2)

    class Response:
        def __init__(self):
            self.content = content

        def raise_for_status(self):
            pass

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def mount(self, *args):
            pass

        def get(self, *args, **kwargs):
            return Response()

    original_replace = Path.replace

    def simultaneous_replace(source, destination):
        if Path(destination) == target:
            barrier.wait(timeout=5)
        return original_replace(source, destination)

    monkeypatch.setattr(pull_fomc_sources.requests, "Session", Session)
    monkeypatch.setattr(Path, "replace", simultaneous_replace)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [
            pool.submit(
                pull_fomc_sources.download,
                "https://example.test/calendar",
                target,
                True,
            )
            for _ in range(2)
        ]
        for future in pending:
            future.result(timeout=10)
    assert target.read_bytes() == content
    assert list(tmp_path.glob(".*.tmp")) == []


def test_staging_failure_keeps_both_old_calendar_formats(tmp_path, monkeypatch):
    old = pd.DataFrame({"value": [1]})
    old.to_csv(tmp_path / "calendar.csv", index=False)
    old.to_parquet(tmp_path / "calendar.parquet", index=False)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}

    def broken_parquet(*args, **kwargs):
        raise OSError("simulated disk failure while staging")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", broken_parquet)
    with pytest.raises(OSError, match="simulated"):
        publish_calendar_frames({"calendar": pd.DataFrame({"value": [2]})}, tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_publication_failure_keeps_existing_calendar_readable(
    tmp_path, monkeypatch
):
    old = pd.DataFrame({"value": [1]})
    publish_calendar_frames({"calendar": old}, tmp_path)
    original_replace = Path.replace

    def broken_replace(source, destination):
        if Path(destination).name == "calendar.csv" and Path(source).parent.name.startswith(".calendar-stage-"):
            raise OSError("simulated publication failure")
        return original_replace(source, destination)

    monkeypatch.setattr(Path, "replace", broken_replace)
    with pytest.raises(OSError, match="simulated"):
        publish_calendar_frames({"calendar": pd.DataFrame({"value": [2]})}, tmp_path)
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "calendar.csv"), old)
    pd.testing.assert_frame_equal(pd.read_parquet(tmp_path / "calendar.parquet"), old)


def test_site_stages_external_paths_and_uses_in_process_entrypoint(
    tmp_path, monkeypatch
):
    import chartbook.cli

    import build_calendar_site

    root = tmp_path / "site root ; literal path"
    root.mkdir()
    source_data, source_output = (
        tmp_path / "external data",
        tmp_path / "external output",
    )
    (source_data / "clean").mkdir(parents=True)
    source_output.mkdir()
    (source_data / "clean/calendar.csv").write_text("date\n2026-12-03\n")
    (source_output / "figure.html").write_text("<html>complete chart</html>")
    (root / "chartbook.toml").write_text(
        '[dataframes.calendar]\npath="_data/clean/calendar.csv"\n'
        '[charts.figure]\npath="_output/figure.html"\n'
    )
    directories = {
        "BASE_DIR": root,
        "DATA_DIR": source_data,
        "OUTPUT_DIR": source_output,
    }
    monkeypatch.setattr(build_calendar_site, "config", directories.__getitem__)
    monkeypatch.setenv("LC_ALL", "original-test-locale")
    previous_directory = Path.cwd()
    calls = []

    def entrypoint(arguments, **kwargs):
        calls.append((arguments, kwargs, Path.cwd(), os.environ["LC_ALL"]))

    monkeypatch.setattr(chartbook.cli, "main", entrypoint)
    build_site()
    assert calls == [
        (["docs", "build", "-f", "--strict"], {"standalone_mode": False}, root, "C")
    ]
    assert (root / "_data/clean/calendar.csv").read_bytes() == (
        source_data / "clean/calendar.csv"
    ).read_bytes()
    assert (root / "_output/figure.html").read_bytes() == (
        source_output / "figure.html"
    ).read_bytes()
    assert Path.cwd() == previous_directory
    assert os.environ["LC_ALL"] == "original-test-locale"
