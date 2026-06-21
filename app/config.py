from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class AppSettings:
    openai_api_key_set: bool
    model: str

    @property
    def agent_mode(self) -> str:
        return "llm" if self.openai_api_key_set else "rule_based"


def load_settings(*, env_file: Path = Path(".env")) -> AppSettings:
    if env_file.exists():
        load_dotenv(env_file, override=False)
    return AppSettings(
        openai_api_key_set=bool(os.getenv("OPENAI_API_KEY")),
        model=os.getenv("DATA_AGENT_MODEL", "gpt-4.1-mini"),
    )

