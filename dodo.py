"""Build Part A from public sources through validated data, exhibits and reports."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from pull_fomc_sources import fed_sources
from settings import config

DATA = config("DATA_DIR")
OUTPUT = config("OUTPUT_DIR")
CLEAN = DATA / "clean"
MANUAL = config("MANUAL_DATA_DIR")
PYTHON = sys.executable
DOIT_CONFIG = {
    "backend": "sqlite3",
    "dep_file": str(ROOT / ".doit-db.sqlite"),
    "default_tasks": ["part_a"],
}
SOURCE_FILES = [DATA / "raw" / name for name in fed_sources()]
CALENDAR_FILES = [
    CLEAN / f"{name}.{ext}"
    for name in ("fomc_meetings", "fomc_calendar_daily")
    for ext in ("csv", "parquet")
]
VALIDATION_FILES = [
    CLEAN / "author_calendar_reference.parquet",
    CLEAN / "calendar_reconciliation.parquet",
    *[
        OUTPUT / name
        for name in (
            "calendar_validation_by_year.csv",
            "calendar_validation_by_cycle_day.csv",
            "calendar_unmatched_dates.csv",
            "calendar_label_mismatches.csv",
            "calendar_excluded_dates.csv",
            "calendar_validation_summary.json",
        )
    ],
]
FIGURE_STEMS = [
    "figure2_fomc_meeting_timing",
    "figure2_fomc_meeting_timing_updated",
    "calendar_validation_by_cycle_day",
]
EXHIBIT_FILES = [
    OUTPUT / f"{stem}.{ext}"
    for stem in FIGURE_STEMS
    for ext in ("png", "pdf", "svg", "html")
]
EXHIBIT_FILES += [
    OUTPUT / name
    for name in (
        "calendar_validation_table.tex",
        "calendar_report_macros.tex",
        "calendar_captions.json",
    )
]


def script_action(script):
    """Use this interpreter, with argument boundaries preserved on every OS."""
    return [PYTHON, str(ROOT / "src" / script)]


def task_calendar_sources():
    """Download/cache official Fed sources; raw data stays out of Git."""
    return {
        "actions": [script_action("pull_fomc_sources.py")],
        "file_dep": [
            "dodo.py",
            "src/pull_fomc_sources.py",
            "src/atomic_io.py",
            "src/settings.py",
        ],
        "targets": [*SOURCE_FILES, DATA / "raw/source_manifest.json"],
    }


def task_calendar_clean():
    """Construct the shared calendar independently of the authors' dates."""
    return {
        "actions": [script_action("clean_fomc_calendar.py")],
        "task_dep": ["calendar_sources"],
        "file_dep": [
            "dodo.py",
            "src/atomic_io.py",
            *SOURCE_FILES,
            "src/clean_fomc_calendar.py",
            "src/pull_fomc_sources.py",
            "src/settings.py",
            "src/calendar_contract.py",
        ],
        "targets": CALENDAR_FILES,
        "clean": True,
    }


def task_calendar_validation():
    """Reconcile every original-sample date against the independent reference."""
    return {
        "actions": [script_action("validate_fomc_calendar.py")],
        "task_dep": ["calendar_clean"],
        "file_dep": [
            "dodo.py",
            *CALENDAR_FILES,
            "src/validate_fomc_calendar.py",
            "src/author_reference.py",
            "src/calendar_contract.py",
            "src/settings.py",
            MANUAL / "author_scheduled_meetings.csv",
            MANUAL / "author_reference_provenance.json",
        ],
        "targets": VALIDATION_FILES,
        "clean": True,
    }


def task_calendar_exhibits():
    """Create Figure 2, the update, validation table/figure and report inputs."""
    return {
        "actions": [script_action("plot_fomc_calendar.py")],
        "task_dep": ["calendar_validation"],
        "file_dep": [
            "dodo.py",
            *VALIDATION_FILES,
            *CALENDAR_FILES,
            "src/plot_fomc_calendar.py",
            "src/settings.py",
        ],
        "targets": EXHIBIT_FILES,
        "clean": True,
    }


def task_calendar_notebook():
    """Execute the version-controlled Jupytext walkthrough."""
    return {
        "actions": [script_action("build_calendar_notebook.py")],
        "task_dep": ["calendar_exhibits"],
        "file_dep": [
            "dodo.py",
            *EXHIBIT_FILES,
            *VALIDATION_FILES,
            *CALENDAR_FILES,
            "src/02_fomc_calendar.ipynb.py",
            "src/build_calendar_notebook.py",
            "src/settings.py",
        ],
        "targets": [OUTPUT / "02_fomc_calendar.ipynb"],
        "clean": True,
    }


def compile_report():
    """Compile the generated Part A report using the configured output path."""
    if shutil.which("latexmk") is None:
        raise RuntimeError(
            "Install TeX Live/MacTeX with latexmk, or run doit part_a_data for the data-only build."
        )
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    env["TEXINPUTS"] = str(OUTPUT) + os.pathsep + env.get("TEXINPUTS", "") + os.pathsep
    result = subprocess.run(
        [
            "latexmk",
            "-pdf",
            "-halt-on-error",
            "-interaction=nonstopmode",
            "-cd",
            f"-outdir={OUTPUT}",
            str(ROOT / "reports/part_a_report.tex"),
        ],
        check=False,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (OUTPUT / "part_a_report_build.log").write_text(result.stdout)
    if result.returncode:
        raise RuntimeError(
            "LaTeX build failed; see _output/part_a_report_build.log\n"
            + result.stdout[-3000:]
        )
    print(f"Compiled {OUTPUT / 'part_a_report.pdf'}")


def task_calendar_report():
    """Compile one report containing all Part A exhibits and generated numbers."""
    return {
        "actions": [compile_report],
        "task_dep": ["calendar_exhibits"],
        "file_dep": ["dodo.py", *EXHIBIT_FILES, "reports/part_a_report.tex"],
        "targets": [OUTPUT / "part_a_report.pdf"],
        "clean": True,
    }


def task_build_chartbook_site():
    """Build the registered Part A data/chart catalog and walkthrough locally."""
    return {
        "actions": [script_action("build_calendar_site.py")],
        "task_dep": ["calendar_notebook"],
        "file_dep": [
            "dodo.py",
            *EXHIBIT_FILES,
            *VALIDATION_FILES,
            *CALENDAR_FILES,
            OUTPUT / "02_fomc_calendar.ipynb",
            "chartbook.toml",
            "README.md",
            "src/build_calendar_site.py",
            *list((ROOT / "docs_src").rglob("*.md")),
        ],
        "targets": [ROOT / "docs/index.html", ROOT / "docs/index.json"],
        "clean": True,
    }


def task_run_pytest():
    """Run all unit tests plus validation on the actual built data."""
    return {
        "task_dep": ["calendar_validation"],
        "actions": [
            [
                PYTHON,
                "-m",
                "pytest",
                "-q",
                f"--junitxml={OUTPUT / 'pytest_results.xml'}",
            ]
        ],
        "file_dep": [
            "dodo.py",
            *CALENDAR_FILES,
            *VALIDATION_FILES,
            "pytest.ini",
            "requirements-part-a.txt",
            *list((ROOT / "src").glob("*.py")),
            *list((ROOT / "tests").glob("*.py")),
        ],
        "targets": [OUTPUT / "pytest_results.xml"],
        "clean": True,
    }


def task_part_a_data():
    """Build and validate all Part A data/exhibits without requiring LaTeX."""
    return {"actions": [], "task_dep": ["calendar_exhibits", "run_pytest"]}


def task_part_a():
    """Complete Part A: validated data, exhibits, notebook, report and site."""
    return {
        "actions": [],
        "task_dep": [
            "part_a_data",
            "calendar_notebook",
            "calendar_report",
            "build_chartbook_site",
        ],
    }


def task_figure1():
    """Build the original and updated U.S. equity return profiles."""
    factors = DATA / "raw/F-F_Research_Data_Factors_daily.csv"
    return {
        "actions": [[*script_action("plot_fomc_returns.py"), "--factors", str(factors)]],
        "task_dep": ["calendar_clean"],
        "file_dep": [
            "dodo.py",
            factors,
            CLEAN / "fomc_calendar_daily.parquet",
            "src/atomic_io.py",
            "src/clean_fama_french.py",
            "src/plot_fomc_returns.py",
            "src/settings.py",
        ],
        "targets": [
            OUTPUT / "figure1" / f"figure1_fomc_stock_returns{suffix}.{ext}"
            for suffix in ("", "_updated")
            for ext in ("csv", "png", "pdf")
        ],
        "clean": True,
    }
