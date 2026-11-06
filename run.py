from pathlib import Path

import uvicorn
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


def load_environment() -> None:
    # Keep explicit shell/system variables authoritative, but fill missing
    # local development settings from the repository .env file.
    load_dotenv(BASE_DIR / ".env", override=False)


if __name__ == "__main__":
    load_environment()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
