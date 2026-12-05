"""Execute the Part A walkthrough with this environment's Python kernel."""

import os
import sys

import jupytext
import nbformat
from nbclient import NotebookClient

from settings import config


def build_notebook():
    """Execute from the project root and remove volatile execution timing."""
    root = config("BASE_DIR")
    notebook = jupytext.read(root / "src/02_fomc_calendar.ipynb.py")
    client = NotebookClient(
        notebook,
        timeout=120,
        kernel_name="python3",
        shutdown_kernel="immediate",
        resources={"metadata": {"path": str(root)}},
    )
    manager = client.create_kernel_manager()
    manager.kernel_spec.argv[0] = sys.executable
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    for key, folder in [
        ("IPYTHONDIR", ".ipython"),
        ("JUPYTER_RUNTIME_DIR", ".jupyter_runtime"),
    ]:
        path = config("OUTPUT_DIR") / folder
        path.mkdir(parents=True, exist_ok=True)
        env[key] = str(path)
    client.execute(env=env)
    for cell in notebook.cells:
        cell.metadata.pop("execution", None)
    nbformat.write(notebook, config("OUTPUT_DIR") / "02_fomc_calendar.ipynb")
    print("Executed the Part A walkthrough notebook.")


if __name__ == "__main__":
    build_notebook()
