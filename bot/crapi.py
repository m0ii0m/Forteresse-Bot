"""Client minimal de l'API Clash Royale (compatible proxy RoyaleAPI)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
from urllib.parse import quote

import aiohttp

log = logging.getLogger(__name__)

# Alphabet officiel des tags Supercell : pas de O, I, S, B, 1, 3...
TAG_ALPHABET = frozenset("0289PYLQGRJCUV")


class ClashRoyaleError(Exception):
    """Erreur remontée à l'utilisateur telle quelle (message en français)."""


class InvalidTag(ClashRoyaleError):
    pass


def normalize_tag(raw: str) -> str:
    """Normalisation cosmétique : ' py9-lq0 ' → '#PY9LQ0'.

    Sans validation : sert de clé unique pour les tags qui viennent de l'API,
    dont on sait qu'ils sont déjà corrects.
    """
    tag = raw.strip().upper().replace("#", "").replace(" ", "").replace("-", "")
    if not tag:
        raise InvalidTag("Tag vide.")
    return f"#{tag}"


def parse_user_tag(raw: str) -> str:
    """Comme normalize_tag, mais pour une saisie humaine : corrige et valide.

    Les tags Supercell sont encodés en base 14 sur l'alphabet 0289PYLQGRJCUV :
    un O saisi est donc forcément un 0, un B un 8.
    """
    tag = normalize_tag(raw)[1:]
    tag = tag.replace("O", "0").replace("B", "8")
    if not 3 <= len(tag) <= 15:
        raise InvalidTag(f"Tag `#{tag}` : longueur invalide (3 à 15 caractères).")
    invalid = sorted(set(tag) - TAG_ALPHABET)
    if invalid:
        raise InvalidTag(
            f"Tag `#{tag}` : caractère(s) impossible(s) : {' '.join(invalid)}. "
            "Les tags Clash Royale n'utilisent que 0 2 8 9 P Y L Q G R J C U V."
        )
    return f"#{tag}"


class ClashRoyaleAPI:
    """Requêtes GET avec cache mémoire court, pour rester loin des quotas."""

    def __init__(self, token: str, base_url: str, *, cache_ttl: float = 60.0) -> None:
        self._token = token
        self._base_url = base_url.rstrip("/")
        self._cache_ttl = cache_ttl
        self._cache: dict[str, tuple[float, Any]] = {}
        self._session: aiohttp.ClientSession | None = None
        self._lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        return self._base_url

    async def start(self) -> None:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Accept": "application/json",
                },
                timeout=aiohttp.ClientTimeout(total=20),
            )

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def _get(self, path: str, *, use_cache: bool = True) -> Any:
        now = time.monotonic()
        if use_cache:
            cached = self._cache.get(path)
            if cached is not None and cached[0] > now:
                return cached[1]

        await self.start()
        assert self._session is not None
        url = f"{self._base_url}{path}"

        try:
            async with self._session.get(url) as resp:
                text = await resp.text()
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    self._cache[path] = (now + self._cache_ttl, data)
                    return data
                raise ClashRoyaleError(self._error_message(resp.status, text))
        except aiohttp.ClientError as exc:
            raise ClashRoyaleError(f"Impossible de joindre l'API Clash Royale : {exc}") from exc
        except asyncio.TimeoutError as exc:
            raise ClashRoyaleError("L'API Clash Royale ne répond pas (délai dépassé).") from exc

    @staticmethod
    def _error_message(status: int, body: str) -> str:
        if status == 400:
            return "Requête invalide côté API Clash Royale (tag mal formé ?)."
        if status == 403:
            return (
                "API Clash Royale : accès refusé (403). La clé est invalide, expirée, "
                "ou l'IP autorisée ne correspond pas. Avec le proxy RoyaleAPI, la clé doit "
                "être créée pour l'IP `45.79.218.79`."
            )
        if status == 404:
            return "Introuvable côté API Clash Royale : vérifie le tag."
        if status == 429:
            return "API Clash Royale : trop de requêtes (429). Réessaie dans un instant."
        if status == 503:
            return "API Clash Royale en maintenance (503). Réessaie plus tard."
        log.warning("Réponse inattendue de l'API CR (%s): %s", status, body[:500])
        return f"API Clash Royale : erreur inattendue ({status})."

    # ── endpoints ───────────────────────────────────────────────────────────
    async def get_clan(self, clan_tag: str) -> dict[str, Any]:
        tag = quote(normalize_tag(clan_tag), safe="")
        return await self._get(f"/clans/{tag}")

    async def get_members(self, clan_tag: str) -> list[dict[str, Any]]:
        tag = quote(normalize_tag(clan_tag), safe="")
        data = await self._get(f"/clans/{tag}/members")
        return data.get("items", [])

    async def get_current_river_race(self, clan_tag: str) -> dict[str, Any]:
        tag = quote(normalize_tag(clan_tag), safe="")
        return await self._get(f"/clans/{tag}/currentriverrace")

    async def get_player(self, player_tag: str) -> dict[str, Any]:
        tag = quote(normalize_tag(player_tag), safe="")
        return await self._get(f"/players/{tag}")
