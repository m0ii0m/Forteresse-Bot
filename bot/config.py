"""Chargement et validation de la configuration (variables d'environnement)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

from .crapi import InvalidTag, parse_user_tag

PROXY_BASE_URL = "https://proxy.royaleapi.dev/v1"
OFFICIAL_BASE_URL = "https://api.clashroyale.com/v1"


class ConfigError(RuntimeError):
    """Configuration manquante ou invalide."""


@dataclass(frozen=True, slots=True)
class Settings:
    discord_token: str
    cr_api_token: str
    cr_base_url: str
    guild_id: int | None
    default_clan_tag: str | None
    bootstrap_admin_ids: frozenset[int]
    db_path: str
    log_level: str
    heartbeat_path: str


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on", "oui"}


def _int_env(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} doit être un identifiant numérique (reçu: {raw!r})") from exc


def _id_list_env(name: str) -> frozenset[int]:
    raw = os.getenv(name, "")
    ids: set[int] = set()
    for chunk in raw.replace(";", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            ids.add(int(chunk))
        except ValueError as exc:
            raise ConfigError(f"{name}: {chunk!r} n'est pas un identifiant Discord valide") from exc
    return frozenset(ids)


def load_settings() -> Settings:
    load_dotenv()

    discord_token = os.getenv("DISCORD_TOKEN", "").strip()
    if not discord_token:
        raise ConfigError("DISCORD_TOKEN est obligatoire (token du bot Discord).")

    cr_api_token = os.getenv("CR_API_TOKEN", "").strip()
    if not cr_api_token:
        raise ConfigError("CR_API_TOKEN est obligatoire (clé API developer.clashroyale.com).")

    base_url = os.getenv("CR_BASE_URL", "").strip()
    if not base_url:
        base_url = PROXY_BASE_URL if _bool_env("CR_USE_PROXY", True) else OFFICIAL_BASE_URL

    clan_tag = os.getenv("CLAN_TAG", "").strip() or None
    if clan_tag:
        try:
            clan_tag = parse_user_tag(clan_tag)
        except InvalidTag as exc:
            raise ConfigError(f"CLAN_TAG : {exc}") from exc

    return Settings(
        discord_token=discord_token,
        cr_api_token=cr_api_token,
        cr_base_url=base_url.rstrip("/"),
        guild_id=_int_env("DISCORD_GUILD_ID"),
        default_clan_tag=clan_tag,
        bootstrap_admin_ids=_id_list_env("BOOTSTRAP_ADMIN_IDS"),
        db_path=os.getenv("FORTERESSE_DB_PATH", "").strip() or "data/forteresse.sqlite3",
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        heartbeat_path=os.getenv("FORTERESSE_HEARTBEAT", "").strip()
        or "/tmp/forteresse.alive",
    )
