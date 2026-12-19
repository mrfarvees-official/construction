import os

from pathlib import Path

APP_NAME = "Construction ERP"

def get_app_data_dir() -> Path:
    """Get the application data directory based on the operating system."""
    if os.name == "nt":  # Windows
        base = Path(os.getenv("APPDATA", Path.home()))
        
    elif os.name == "posix":  # macOS and Linux
        base = Path(
            os.getenv(
                "XDG_DATA_HOME",
                Path.home() / ".local" / "share",
            )
        )
        
    else:
        base = Path.home()

    return base / APP_NAME

APP_DATA_DIR = get_app_data_dir()

CONFIG_DIR = APP_DATA_DIR / "config"

DATABASE_PATH = CONFIG_DIR / "database" / "construction_config.db"

LOG_DIR = APP_DATA_DIR / "logs"

BACKUP_DIR = APP_DATA_DIR / "backups"
