"""Logique métier GdC : qui a encore des combats à faire aujourd'hui."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .crapi import ClashRoyaleAPI, normalize_tag

# Les decks se rechargent chaque jour à 10:00 UTC.
DAILY_RESET_UTC = time(hour=10, minute=0)

PERIOD_LABELS = {
    "training": "Jour d'entraînement",
    "warDay": "Jour de bataille",
    "colosseum": "Colisée",
}


@dataclass(slots=True)
class PlayerStatus:
    tag: str
    name: str
    role: str
    decks_used: int
    max_decks: int
    fame: int = 0
    discord_id: int | None = None

    @property
    def missing(self) -> int:
        return max(0, self.max_decks - self.decks_used)


@dataclass(slots=True)
class WarStatus:
    clan_tag: str
    clan_name: str
    period_type: str
    period_index: int | None
    section_index: int | None
    max_decks: int
    players: list[PlayerStatus] = field(default_factory=list)

    @property
    def is_training(self) -> bool:
        return self.period_type == "training"

    @property
    def period_label(self) -> str:
        return PERIOD_LABELS.get(self.period_type, self.period_type or "Période inconnue")

    @property
    def day_label(self) -> str:
        """« Jour de bataille 2/4 » quand l'info est disponible."""
        if self.period_index is None:
            return self.period_label
        if self.period_type == "training":
            return f"{self.period_label} {min(self.period_index + 1, 3)}/3"
        if self.period_type == "warDay":
            return f"{self.period_label} {max(1, self.period_index - 2)}/4"
        return self.period_label

    @property
    def slackers(self) -> list[PlayerStatus]:
        """Joueurs avec au moins un combat non fait, les plus en retard d'abord."""
        return sorted(
            (p for p in self.players if p.missing > 0),
            key=lambda p: (-p.missing, p.name.casefold()),
        )

    @property
    def total_missing(self) -> int:
        return sum(p.missing for p in self.players)

    @property
    def total_possible(self) -> int:
        return len(self.players) * self.max_decks


def next_reset(now: datetime | None = None, tz: str = "Europe/Paris") -> datetime:
    """Prochain rechargement des decks, exprimé dans le fuseau demandé."""
    now = now or datetime.now(timezone.utc)
    now_utc = now.astimezone(timezone.utc)
    candidate = now_utc.replace(
        hour=DAILY_RESET_UTC.hour, minute=DAILY_RESET_UTC.minute, second=0, microsecond=0
    )
    if candidate <= now_utc:
        candidate += timedelta(days=1)
    return candidate.astimezone(ZoneInfo(tz))


async def fetch_war_status(
    api: ClashRoyaleAPI,
    clan_tag: str,
    *,
    max_decks: int = 4,
    link_map: dict[str, int] | None = None,
) -> WarStatus:
    """Croise les membres actuels du clan et les participants de la course.

    On part de la liste des membres : un joueur qui vient d'arriver n'apparaît pas
    encore dans les participants (0 combat) et doit quand même être rappelé, tandis
    qu'un joueur parti garde ses points dans la course mais ne doit plus être ping.
    """
    tag = normalize_tag(clan_tag)
    members = await api.get_members(tag)
    race = await api.get_current_river_race(tag)

    clan_block = race.get("clan") or {}
    participants = {
        normalize_tag(p["tag"]): p for p in clan_block.get("participants", []) if p.get("tag")
    }

    players: list[PlayerStatus] = []
    for member in members:
        member_tag = normalize_tag(member["tag"])
        entry = participants.get(member_tag, {})
        players.append(
            PlayerStatus(
                tag=member_tag,
                name=member.get("name") or entry.get("name") or member_tag,
                role=member.get("role", ""),
                decks_used=int(entry.get("decksUsedToday", 0) or 0),
                max_decks=max_decks,
                fame=int(entry.get("fame", 0) or 0),
                discord_id=(link_map or {}).get(member_tag),
            )
        )

    return WarStatus(
        clan_tag=tag,
        clan_name=clan_block.get("name") or tag,
        period_type=race.get("periodType", ""),
        period_index=race.get("periodIndex"),
        section_index=race.get("sectionIndex"),
        max_decks=max_decks,
        players=sorted(players, key=lambda p: p.name.casefold()),
    )
