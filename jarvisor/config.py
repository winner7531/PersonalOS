"""Configuration loading for Jarvisor."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from . import __version__


@dataclass
class Config:
    model: str = "qwen35-uncensored-q4:latest"
    url: str = "http://localhost:11434/api/chat"
    request_timeout: int = 600
    num_ctx: int = 8192
    num_gpu: int = 20
    log_level: str = "INFO"
    version: str = __version__


def default_config_path() -> Path:
    configured = os.environ.get("JARVISOR_CONFIG")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".config" / "jarvisor" / "config.json"


def load_config(path: Path | None = None) -> Config:
    config_path = path or default_config_path()
    values: dict = {}
    if config_path.exists():
        try:
            values = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            values = {}

    config = Config(
        model=str(values.get("model", Config.model)),
        url=str(values.get("url", Config.url)),
        request_timeout=int(values.get("request_timeout", Config.request_timeout)),
        num_ctx=int(values.get("num_ctx", Config.num_ctx)),
        num_gpu=int(values.get("num_gpu", Config.num_gpu)),
        log_level=str(values.get("log_level", Config.log_level)).upper(),
    )
    if os.environ.get("JARVISOR_MODEL"):
        config.model = os.environ["JARVISOR_MODEL"]
    if os.environ.get("JARVISOR_URL"):
        config.url = os.environ["JARVISOR_URL"]
    return config


def save_config(config: Config, path: Path | None = None) -> Path:
    config_path = path or default_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(
            {
                "model": config.model,
                "url": config.url,
                "request_timeout": config.request_timeout,
                "num_ctx": config.num_ctx,
                "num_gpu": config.num_gpu,
                "log_level": config.log_level,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return config_path
