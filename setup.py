"""Install the local runtime and its Chromium browser."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--with-system-deps", action="store_true",
        help="also install Chromium's OS packages on Playwright-supported Linux distributions",
    )
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.error("Python 3.12 or newer is required")
    if args.with_system_deps and not sys.platform.startswith("linux"):
        parser.error("--with-system-deps is only available on Linux")

    root = Path(__file__).resolve().parent
    environment = root / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    try:
        if not python.is_file():
            venv.EnvBuilder(with_pip=True).create(environment)
        subprocess.run(
            [python, "-m", "pip", "install", "-r", "requirements.txt"],
            cwd=root, check=True,
        )
        browser = [python, "-m", "playwright", "install", "--only-shell"]
        if args.with_system_deps:
            browser.append("--with-deps")
        subprocess.run([*browser, "chromium"], cwd=root, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Setup failed: {error}", file=sys.stderr)
        return 1

    command = r".\.venv\Scripts\python.exe" if os.name == "nt" else ".venv/bin/python"
    print(f"Installed. From the project folder, run {command} -m webwork_bot --simulate --once")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
