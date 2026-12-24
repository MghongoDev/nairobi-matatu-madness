"""Process-wide settings loaded from the environment.

Every value has a default that is safe for the local Compose stack. Production
overrides the database URL, the admin token and the CloudFront origin secret.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    database_url: str
    kafka_bootstrap: str
    admin_token: str
    origin_verify: str
    contracts_dir: Path
    routes_config: Path
    api_base_url: str
    metrics_port: int

    @classmethod
    def from_env(cls) -> "Settings":
        root = Path(__file__).resolve().parent.parent
        return cls(
            database_url=_env(
                "DATABASE_URL",
                "postgresql://matatu:matatu_local_only@localhost:5432/matatu",
            ),
            kafka_bootstrap=_env("KAFKA_BOOTSTRAP", "localhost:9092"),
            admin_token=_env("ADMIN_TOKEN", "dev-admin-token"),
            origin_verify=_env("ORIGIN_VERIFY", ""),
            contracts_dir=root / "contracts",
            routes_config=root / "config" / "routes.json",
            api_base_url=_env("API_BASE_URL", "http://localhost:8000"),
            metrics_port=int(_env("METRICS_PORT", "9102")),
        )


settings = Settings.from_env()