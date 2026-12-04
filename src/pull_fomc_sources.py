"""Download public Fed calendar pages and the published replication supplement.

Raw downloads stay in the git-ignored data directory. Cached files are reused;
--refresh explicitly requests fresh copies. Network requests never run on import.
"""

import argparse
import hashlib
import json
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from atomic_io import atomic_write_bytes
from settings import END_DATE, START_DATE, config

FED_BASE = "https://www.federalreserve.gov/monetarypolicy/"
AUTHOR_URL = (
    "https://onlinelibrary.wiley.com/action/downloadSupplement?"
    "doi=10.1111%2Fjofi.12818&file=jofi12818-sup-0002-ReplicationCode.zip"
)


def fed_sources():
    """Include both adjacent years to resolve sample-boundary cycle labels."""
    start_year, end_year = int(START_DATE[:4]) - 1, int(END_DATE[:4]) + 1
    sources = {
        f"fed/{year}.html": f"{FED_BASE}fomchistorical{year}.htm"
        for year in range(start_year, min(end_year, 2020) + 1)
    }
    if end_year >= 2021:
        sources["fed/calendars.html"] = f"{FED_BASE}fomccalendars.htm"
    return sources


def download(url, path, refresh=False):
    """Atomically cache one public source; reject HTTP errors and empty bodies."""
    path = Path(path)
    if path.exists() and path.stat().st_size and not refresh:
        return
    with requests.Session() as session:
        session.mount(
            "https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1))
        )
        response = session.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        response.raise_for_status()
    if not response.content:
        raise ValueError(f"Empty download from {url}")
    if path.suffix == ".zip" and not response.content.startswith(b"PK"):
        raise ValueError(f"Expected a ZIP, received another file from {url}")
    atomic_write_bytes(path, response.content)


def pull_sources(refresh=False, include_authors=False):
    """Download sources and record URLs and content hashes without credentials."""
    raw = config("DATA_DIR") / "raw"
    sources = fed_sources()
    if include_authors:
        sources["authors/replication.zip"] = AUTHOR_URL
    for name, url in sources.items():
        download(url, raw / name, refresh)
    manifest = [
        {
            "path": name,
            "url": url,
            "sha256": hashlib.sha256((raw / name).read_bytes()).hexdigest(),
        }
        for name, url in sources.items()
    ]
    atomic_write_bytes(
        raw / "source_manifest.json", (json.dumps(manifest, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--include-authors", action="store_true")
    args = parser.parse_args()
    pull_sources(args.refresh, args.include_authors)
