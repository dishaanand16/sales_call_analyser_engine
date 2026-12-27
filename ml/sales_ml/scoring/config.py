from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

CONFIG = Path(__file__).parent / "config" / "weights_v1.yaml"


@lru_cache
def load() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    return data
