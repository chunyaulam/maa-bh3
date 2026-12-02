from pathlib import Path
from typing import Any
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"
RESOURCE_PATH = PROJECT_ROOT / "assets" / "resource"


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load configuration from YAML file."""
    if not path.exists():
        raise FileNotFoundError(
            f"Config file not found: {path}. Copy config.yaml.example to config.yaml first."
        )
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def save_config(data: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    """Persist configuration to YAML file."""
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
