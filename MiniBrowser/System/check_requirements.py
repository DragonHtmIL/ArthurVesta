"""Check MiniBrowser's Python dependencies and offer to install them."""
from __future__ import annotations

import importlib.metadata
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS_FILE = ROOT / "requirements.txt"
PYTHON_DOWNLOAD_URL = "https://www.python.org/downloads/windows/"
REQUIREMENT_PATTERN = re.compile(
    r"^\s*PySide6\s*>=\s*([0-9]+(?:\.[0-9]+)*)\s*$",
    re.IGNORECASE,
)


def version_parts(version: str) -> tuple[int, ...]:
    match = re.match(r"^([0-9]+(?:\.[0-9]+)*)", version)
    if not match:
        raise ValueError(f"Unrecognized version: {version}")
    return tuple(int(part) for part in match.group(1).split("."))


def version_at_least(installed: str, required: str) -> bool:
    installed_parts = version_parts(installed)
    required_parts = version_parts(required)
    width = max(len(installed_parts), len(required_parts))
    return installed_parts + (0,) * (width - len(installed_parts)) >= (
        required_parts + (0,) * (width - len(required_parts))
    )


def required_pyside_version(path: Path = REQUIREMENTS_FILE) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = REQUIREMENT_PATTERN.fullmatch(line)
        if match:
            return match.group(1)
    raise ValueError(f"Could not find a PySide6>= version in {path}")


def installed_pyside_version() -> str | None:
    try:
        return importlib.metadata.version("PySide6")
    except importlib.metadata.PackageNotFoundError:
        return None


def main() -> int:
    if sys.version_info < (3, 10):
        print("MiniBrowser requires Python 3.10 or later.")
        print(f"Download Python for Windows: {PYTHON_DOWNLOAD_URL}")
        return 1

    try:
        required_version = required_pyside_version()
    except (OSError, ValueError) as exc:
        print(f"Could not read the dependency requirements: {exc}")
        return 1

    installed_version = installed_pyside_version()
    if installed_version and version_at_least(installed_version, required_version):
        print(f"PySide6 {installed_version} is installed; requirement is >= {required_version}.")
        return 0

    if installed_version:
        print(f"PySide6 {installed_version} is installed, but version {required_version} or later is required.")
    else:
        print(f"PySide6 {required_version} or later is not installed.")

    answer = input("Install the required dependencies now? [y/N]: ").strip().lower()
    if answer not in ("y", "yes"):
        print("Installation skipped. MiniBrowser was not started.")
        return 1

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-r",
            str(REQUIREMENTS_FILE),
        ],
        check=False,
    )
    if result.returncode != 0:
        print("Dependency installation failed. Check the pip output above and try again.")
        return result.returncode or 1

    installed_version = installed_pyside_version()
    if not installed_version or not version_at_least(installed_version, required_version):
        print(f"PySide6 {required_version} or later is still unavailable after installation.")
        return 1

    print(f"PySide6 {installed_version} is ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
