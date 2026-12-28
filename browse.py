"""Launch the local library using the project virtual environment."""
import os
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    python = root / ".venv" / "Scripts" / "python.exe"
    env = dict(os.environ, PYTHONPATH=str(root / "src"), STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    args = [str(python), "-B", "-m", "streamlit", "run", "src/media_engine/browser.py",
            "--server.address=127.0.0.1", "--server.port=8501",
            "--server.headless=true", "--server.fileWatcherType=none",
            "--browser.gatherUsageStats=false", "--theme.base=dark",
            "--theme.primaryColor=#73DFBD", "--theme.backgroundColor=#10151C",
            "--theme.secondaryBackgroundColor=#19212C", "--client.toolbarMode=minimal"]
    sys.exit(subprocess.call(args, cwd=root, env=env))
