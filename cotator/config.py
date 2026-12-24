"""Configuração lida do ambiente ou do arquivo .env na raiz do projeto."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REDIRECT = "https://xbetex.github.io/cotator/callback.html"


@dataclass
class Config:
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = DEFAULT_REDIRECT
    data_dir: Path = ROOT / "data"
    port: int = 8765
    api_url: str = "https://api.mercadolibre.com"
    auth_url: str = "https://auth.mercadolivre.com.br/authorization"

    @property
    def configured(self):
        return bool(self.client_id and self.client_secret)


def load(env_file=ROOT / ".env"):
    values = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    values.update({k: v for k, v in os.environ.items() if k.startswith("ML_")})
    return Config(
        client_id=values.get("ML_CLIENT_ID", ""),
        client_secret=values.get("ML_CLIENT_SECRET", ""),
        redirect_uri=values.get("ML_REDIRECT_URI") or DEFAULT_REDIRECT,
    )
