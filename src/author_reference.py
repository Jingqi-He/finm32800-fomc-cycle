"""Reconstruct the authors' published Stata calendar from calendar-only facts.

The committed reference contains only 275 scheduled meeting dates projected from
fomc_data_base.dta. Its provenance records the original archive/member hashes.
No market returns or other vendor columns are copied into the repository.
This reference implementation intentionally does not import the Fed builder.
"""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from settings import config


def load_author_reference(manual_dir=None):
    """Literally transcribe the Stata lag/lead rules on the authors' date grid."""
    manual = Path(manual_dir) if manual_dir is not None else config("MANUAL_DATA_DIR")
    path = manual / "author_scheduled_meetings.csv"
    meta = json.loads((manual / "author_reference_provenance.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta["projection_sha256"]:
        raise ValueError("Author calendar reference has changed; verify its provenance")
    meetings = pd.read_csv(path, parse_dates=["meeting_date"])["meeting_date"]
    dates = pd.bdate_range(meta["author_first_date"], meta["author_last_date"])
    if (
        len(dates) != meta["author_weekday_rows"]
        or len(meetings) != meta["author_meeting_count"]
    ):
        raise ValueError("Author reference coverage differs from the original archive")
    flag = pd.Series(dates.isin(meetings))
    cycle = pd.Series(np.nan, index=flag.index)
    cycle.loc[flag] = 0
    for lag in range(1, 61):
        cycle.loc[cycle.isna() & flag.shift(lag, fill_value=False)] = lag
    for lead in range(1, 7):
        cycle.loc[flag.shift(-lead, fill_value=False)] = -lead
    block = pd.Series(np.nan, index=flag.index)
    for week, lo, hi in [
        (-1, -6, -2),
        (0, -1, 3),
        (1, 4, 8),
        (2, 9, 13),
        (3, 14, 18),
        (4, 19, 23),
        (5, 24, 28),
        (6, 29, 33),
    ]:
        block.loc[cycle.between(lo, hi)] = week
    return pd.DataFrame(
        {
            "date": dates,
            "author_fomc": flag.to_numpy(),
            "author_cycle_day": pd.array(cycle, dtype="Int64"),
            "author_cycle_week": pd.array(block, dtype="Int64"),
        }
    )


def verify_original_archive(archive, manual_dir=None):
    """Verify the compact reference against a downloaded original supplement."""
    manual = Path(manual_dir) if manual_dir is not None else config("MANUAL_DATA_DIR")
    meta = json.loads((manual / "author_reference_provenance.json").read_text())
    archive = Path(archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != meta["archive_sha256"]:
        raise ValueError("The replication archive is not the recorded version")
    with ZipFile(archive) as zip_file:
        body = zip_file.read(meta["input_member"])
        code = zip_file.read(meta["code_member"])
    if hashlib.sha256(body).hexdigest() != meta["input_sha256"]:
        raise ValueError("Stata input hash mismatch")
    if hashlib.sha256(code).hexdigest() != meta["code_sha256"]:
        raise ValueError("Stata code hash mismatch")
    frame = pd.read_stata(BytesIO(body), columns=["year", "month", "day", "fomc"])
    frame["date"] = pd.to_datetime(frame[["year", "month", "day"]].astype(int))
    expected_dates = pd.bdate_range(meta["author_first_date"], meta["author_last_date"])
    if frame["date"].tolist() != expected_dates.tolist():
        raise ValueError("The original Stata weekday grid has unexpected gaps")
    projected = frame.loc[frame["fomc"].eq(1), ["date"]].rename(
        columns={"date": "meeting_date"}
    )
    committed = pd.read_csv(
        manual / "author_scheduled_meetings.csv", parse_dates=["meeting_date"]
    )
    pd.testing.assert_frame_equal(projected.reset_index(drop=True), committed)
    print(
        "Original archive, calendar projection, code hashes, and full date grid verified."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-archive", type=Path, required=True)
    verify_original_archive(parser.parse_args().verify_archive)
