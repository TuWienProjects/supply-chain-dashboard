"""
build_exe.py - Builds the stand-alone dashboard executable with PyInstaller.

Run this ON WINDOWS to get the .exe (PyInstaller can only build
for the operating system it runs on):

    python app/data_loader.py      # once, creates data/processed/clean_data.pkl
    python build_exe.py            # creates dist/SupplyChainDashboard.exe

The executable contains Python, all packages, the data cache and app/assets/
(CSS, the Inter font and the world map shapes), so it works without internet.
pyarrow is excluded on purpose: the app does not need it, and it is the largest package.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "SupplyChainDashboard"
CACHE = ROOT / "data" / "processed" / "clean_data.pkl"
ASSETS = ROOT / "app" / "assets"

EXCLUDE = (
    # NOT excluded: pydantic / pydantic_core (Dash 4 needs them), jinja2 (Flask needs it).
    "pyarrow", "scipy", "sklearn", "skimage", "matplotlib", "PIL", "lxml", "cryptography", "yaml", "zmq", "IPython", "jedi", "notebook", "jupyterlab", "jupyter_server", "ipykernel",
    "nbformat", "nbconvert", "tkinter", "pytest", "PyQt5", "PySide6", "sqlalchemy", "openpyxl", "xlrd",
    "python_calamine", "odf", "pyxlsb", "tables", "h5py", "numexpr", "bottleneck", "numba", "fsspec",
    "s3fs", "gcsfs", "botocore", "boto3", "sympy", "bokeh", "statsmodels", "seaborn", "psycopg2", "pymysql",
    "html5lib", "bs4", "tabulate", "xarray", "kaleido", "playwright",
)


def build() -> Path:
    if not CACHE.exists():
        print("clean_data.pkl not found - building it from the raw CSV first ...")
        subprocess.run([sys.executable, str(ROOT / "app" / "data_loader.py")], check=True)

    sep = os.pathsep  # ";" on Windows, ":" on macOS/Linux
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        f"--name={NAME}",
        f"--add-data={CACHE}{sep}data/processed",
        f"--add-data={ASSETS}{sep}app/assets",
        # Dash and Plotly load JavaScript/JSON files at runtime -> bundle their package data.
        "--collect-data=dash",
        "--collect-data=plotly",
        # Needed by setuptools' pkg_resources runtime hook in recent setuptools versions.
        "--hidden-import=platformdirs",
        # Not used by the app. pandas imports many optional packages if they happen to be
        # installed; excluding them keeps the .exe small no matter what else is on the PC.
        *[f"--exclude-module={m}" for m in EXCLUDE],
        str(ROOT / "app" / "main.py"),
    ]
    print(" ".join(cmd), "\n")
    subprocess.run(cmd, check=True, cwd=ROOT)

    exe = ROOT / "dist" / (NAME + (".exe" if os.name == "nt" else ""))
    print(f"\nBuilt {exe} ({exe.stat().st_size / 1e6:.0f} MB)")
    print("Test it on a PC without Python before you share it.")
    return exe


if __name__ == "__main__":
    build()
