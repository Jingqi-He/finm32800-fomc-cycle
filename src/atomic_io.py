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
    """Stage every CSV/Parquet pair before replacing any existing generation.

    A failed staging step leaves the old generation intact. Before publication,
    remove the old formats; a stopped publication can expose missing new files,
    but cannot leave an old Parquet beside a new CSV. A raised publication error
    removes the incomplete generation so doit rebuilds its missing targets.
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
        try:
            for target in targets:
                target.unlink(missing_ok=True)
            for target in targets:
                (staging / target.name).replace(target)
        except BaseException:
            for target in targets:
                target.unlink(missing_ok=True)
            raise
