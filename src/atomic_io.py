"""Publish complete cached bytes and calendar-format generations safely."""

import os
from shutil import copy2
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from filelock import FileLock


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

    Restore the prior formats if a replacement raises.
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
        publish_staged_files(staging, directory, [target.name for target in sorted(targets, key=lambda path: path.suffix == ".csv")])


def publish_staged_files(staging, directory, names):
    """Serialize publishers and restore the previous files on replacement failure."""
    directory.mkdir(parents=True, exist_ok=True)
    with FileLock(str(directory / ".publish.lock")):
        with TemporaryDirectory(dir=directory, prefix=".publish-backup-") as temporary:
            backup = Path(temporary)
            for name in names:
                if (directory / name).exists():
                    copy2(directory / name, backup / name)
            published = []
            try:
                for name in names:
                    (staging / name).replace(directory / name)
                    published.append(name)
            except BaseException:
                for name in reversed(published):
                    previous = backup / name
                    if previous.exists():
                        previous.replace(directory / name)
                    else:
                        (directory / name).unlink()
                raise
