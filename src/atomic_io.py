"""Publish complete cached bytes and calendar-format generations safely."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


def atomic_write_bytes(path, content):
    """Use a unique sibling temporary file so concurrent writers cannot collide."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def publish_calendar_frames(frames, directory):
    """Stage every format and replace each file without removing its old path.

    Publish CSVs after Parquet so CSV readers can keep using the old snapshot
    while Parquet files are being published.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    targets = [
        directory / f"{name}.{ext}" for name in frames for ext in ("csv", "parquet")
    ]
    with TemporaryDirectory(dir=directory, prefix=".calendar-stage-") as temporary:
        staging = Path(temporary)
        for name, frame in frames.items():
            frame.to_csv(
                staging / f"{name}.csv",
                index=False,
                date_format="%Y-%m-%d",
                lineterminator="\n",
            )
            frame.to_parquet(staging / f"{name}.parquet", index=False)
        for target in sorted(targets, key=lambda path: path.suffix == ".csv"):
            (staging / target.name).replace(target)
