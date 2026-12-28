"""Start the interactive offline label editor from the project root."""
import os
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    result = subprocess.run([str(root / ".venv/Scripts/python.exe"), "-B", "-m",
                             "media_engine.corrections", *sys.argv[1:]],
                            cwd=root, env=dict(os.environ, PYTHONPATH=str(root / "src")))
    raise SystemExit(result.returncode)
