from pathlib import Path
import os

import uvicorn
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


def load_environment() -> None:
    # Keep explicit shell/system variables authoritative, but fill missing
    # local development settings from the repository .env file.
    load_dotenv(BASE_DIR / ".env", override=False)


if __name__ == "__main__":
    load_environment()
    runtime_dir = BASE_DIR / ".runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "backend.pid").write_text(str(os.getpid()), encoding="utf-8")
    try:
        uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
    finally:
        try:
            (runtime_dir / "backend.pid").unlink(missing_ok=True)
        except Exception:
            pass
