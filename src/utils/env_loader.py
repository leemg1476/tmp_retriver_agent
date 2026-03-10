"""Load local environment files for all services."""

from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_CANDIDATES = (
    ROOT_DIR / ".env.dev",
    ROOT_DIR / ".env.local",
    ROOT_DIR / ".env",
)

for env_path in ENV_CANDIDATES:
    if env_path.exists():
        load_dotenv(env_path, override=False)
