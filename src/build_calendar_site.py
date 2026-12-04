"""Stage configured artifacts and build the local ChartBook catalog."""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from settings import config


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
    env = os.environ.copy()
    # Scope trust to this reviewed project's build subprocess, not global settings.
    env["CHARTBOOK_TRUST"] = "all"
    env["LC_ALL"] = "C"
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    executable = Path(sys.executable).parent / (
        "chartbook.exe" if os.name == "nt" else "chartbook"
    )
    subprocess.run(
        [str(executable), "docs", "build", "-f", "--strict"],
        cwd=root,
        env=env,
        check=True,
    )


if __name__ == "__main__":
    build_site()
