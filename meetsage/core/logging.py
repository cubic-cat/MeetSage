from __future__ import annotations

import logging
import logging.config
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency fallback
    yaml = None


def setup_logging(config_path: Path) -> None:
    if not config_path.exists() or yaml is None:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )
        return

    with config_path.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}
    logging.config.dictConfig(config)
