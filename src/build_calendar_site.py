"""Stage configured artifacts and build the local ChartBook catalog."""

import os
import shutil
import sys
import tomllib
from contextlib import chdir, contextmanager
from pathlib import Path

from settings import config


@contextmanager
def chartbook_environment():
    """Scope build-only locale, trust and executable search paths to this call."""
    updates = {
        "CHARTBOOK_TRUST": "all",
        "LC_ALL": "C",
        "PATH": str(Path(sys.executable).parent)
        + os.pathsep
        + os.environ.get("PATH", ""),
    }
    previous = {key: os.environ.get(key) for key in updates}
    os.environ.update(updates)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def build_site():
    """Support external machine-specific data/output paths without editing TOML."""
    root = config("BASE_DIR")
    manifest = tomllib.loads((root / "chartbook.toml").read_text())
    for section in ("dataframes", "charts", "notebooks", "files"):
        for asset in manifest.get(section, {}).values():
            target = Path(asset["path"])
            if target.parts[0] not in ("_data", "_output"):
                continue
            source_root = config(
                "DATA_DIR" if target.parts[0] == "_data" else "OUTPUT_DIR"
            )
            source = source_root.joinpath(*target.parts[1:])
            destination = root / target
            if source.resolve() == destination.resolve():
                continue
            if "*" in source.name:
                destination.parent.mkdir(parents=True, exist_ok=True)
                for file in source.parent.glob(source.name):
                    shutil.copy2(file, destination.parent / file.name)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
    # This is the installed console script's entry point, with literal arguments.
    # No dynamically selected executable and no shell interpolation are involved.
    with chdir(root), chartbook_environment():
        from chartbook.cli import main

        main(["docs", "build", "-f", "--strict"], standalone_mode=False)


if __name__ == "__main__":
    build_site()
