"""Run before every release. Never target the workstation database."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    if len((ROOT / "app.py").read_text(encoding="utf-8").splitlines()) >= 200:
        raise SystemExit("app.py must stay below 200 lines")
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            **os.environ,
            "HOSE_DB": str(Path(tmp) / "check.sqlite3"),
            "OPENROUTER_API_KEY": "",
            "HOSE_OFFLINE_TEST": "1",
        }
        for step in [
            ["ruff", "check", "."],
            ["no_comments"],
            ["ruff", "format", "--check", "."],
            ["mypy", "."],
            ["pytest", "-q"],
        ]:
            print("python -m " + " ".join(step), flush=True)
            subprocess.run([sys.executable, "-m", *step], env=env, cwd=ROOT, check=True)
    print("PASS")


if __name__ == "__main__":
    main()
