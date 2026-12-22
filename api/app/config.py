import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
# Database, photos and backups. The installed Windows app points this at %LOCALAPPDATA%\\Rebuilt.
DATA = Path(os.environ.get("REBUILT_DATA") or ROOT / "var")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", DATA / ".env"), extra="ignore",
                                      protected_namespaces=())

    database_url: str = ""
    redis_url: str = ""  # empty: detection runs on one background thread
    s3_endpoint: str = ""  # empty: files are stored under var/files
    s3_bucket: str = "rebuilt"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    files_dir: Path = DATA / "files"
    cookie_secure: bool = False  # set true behind HTTPS
    session_hours: int = 12
    detector: str = ""  # empty: rfdetr when the model file exists, otherwise none (mark by hand)
    model_path: Path | None = None  # empty: model.onnx in the data folder, then the bundled one
    score_min: float = 0.4  # calibration: raise for fewer false alarms, lower to miss less

    signup_enabled: bool = True
    rate_per_minute: int = 600  # per signed-in user
    address_rate_per_minute: int = 3000  # flood guard; see DEVELOPMENT.md on proxies
    local_app: bool = False  # set by dev.py: allows backups from the app and taking photos with a phone
    phone_port: int = 47802
    metrics_token: str = ""  # empty: /metrics is off
    web_url: str = "http://localhost:3000"
    billing: str = "off"  # off | simulated | stripe (dev.py defaults to simulated)
    stripe_secret_key: str = ""  # test-mode keys only
    stripe_webhook_secret: str = ""
    stripe_price_pro: str = ""
    stripe_price_business: str = ""

    # Calibration knobs for the photo quality checks.
    blur_min: float = 60.0  # variance of the Laplacian; lower is blurrier
    dark_max: float = 50.0  # mean brightness 0-255
    bright_min: float = 215.0
    min_side: int = 640


@lru_cache
def settings() -> Settings:
    return Settings()
