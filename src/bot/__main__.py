"""Safe starter entry point."""
import logging

import yaml
from pydantic import BaseModel, ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = ConfigDict(extra="ignore")
    app_env: str = "development"
    log_level: str = "INFO"
    config_path: str = "config.example.yaml"


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    with open(settings.config_path, encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}
    mode = config.get("app", {}).get("mode", "paper")
    if mode != "paper":
        raise RuntimeError("This scaffold supports paper mode only.")
    logging.info("Started modular-crypto-bot in %s mode; live execution is not implemented.", mode)


if __name__ == "__main__":
    main()
