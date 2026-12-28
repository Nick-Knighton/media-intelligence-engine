"""Start the installed local-only model server. No model downloads or inference."""
import os
from pathlib import Path
import subprocess
import tomllib


def main():
    root = Path(__file__).resolve().parent
    config = tomllib.loads((root / "config.toml").read_text(encoding="utf-8-sig"))["vision"]
    executable = Path(config["ollama"])
    models = Path(config["models"])
    if not executable.is_absolute() or executable.name.lower() != "ollama.exe" or not executable.is_file():
        raise ValueError("Configure the installed Ollama executable")
    if not models.is_absolute() or not models.is_dir():
        raise ValueError("Configure the existing local model folder")
    env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11440", OLLAMA_NO_CLOUD="1",
               OLLAMA_MODELS=str(models), OLLAMA_DEBUG_LOG_REQUESTS="false")
    return subprocess.call([str(executable), "serve"], env=env, cwd=root)


if __name__ == "__main__":
    raise SystemExit(main())
