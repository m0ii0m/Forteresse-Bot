"""Persistance SQLite : liaisons joueur↔Discord, admins du bot, config par serveur."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    guild_id     INTEGER NOT NULL,
    player_tag   TEXT    NOT NULL,
    discord_id   INTEGER NOT NULL,
    player_name  TEXT,
    created_at   TEXT    NOT NULL,
    created_by   INTEGER,
    PRIMARY KEY (guild_id, player_tag)
);

CREATE INDEX IF NOT EXISTS idx_links_discord ON links (guild_id, discord_id);

CREATE TABLE IF NOT EXISTS admins (
    guild_id   INTEGER NOT NULL,
    discord_id INTEGER NOT NULL,
    added_at   TEXT    NOT NULL,
    added_by   INTEGER,
    PRIMARY KEY (guild_id, discord_id)
);

CREATE TABLE IF NOT EXISTS guild_config (
    guild_id            INTEGER PRIMARY KEY,
    clan_tag            TEXT,
    reminder_enabled    INTEGER NOT NULL DEFAULT 0,
    reminder_channel_id INTEGER,
    reminder_hour       INTEGER NOT NULL DEFAULT 20,
    reminder_minute     INTEGER NOT NULL DEFAULT 0,
    timezone            TEXT    NOT NULL DEFAULT 'Europe/Paris',
    max_decks           INTEGER NOT NULL DEFAULT 4,
    skip_training       INTEGER NOT NULL DEFAULT 0,
    last_reminder_date  TEXT
);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(slots=True)
class GuildConfig:
    guild_id: int
    clan_tag: str | None = None
    reminder_enabled: bool = False
    reminder_channel_id: int | None = None
    reminder_hour: int = 20
    reminder_minute: int = 0
    timezone: str = "Europe/Paris"
    max_decks: int = 4
    skip_training: bool = False
    last_reminder_date: str | None = None

    @property
    def reminder_time_label(self) -> str:
        return f"{self.reminder_hour:02d}:{self.reminder_minute:02d}"


@dataclass(slots=True)
class Link:
    player_tag: str
    discord_id: int
    player_name: str | None
    created_at: str


class Database:
    """Petit wrapper async autour d'aiosqlite. Une seule connexion, suffisant ici."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._conn: aiosqlite.Connection | None = None

    # ── cycle de vie ────────────────────────────────────────────────────────
    async def connect(self) -> None:
        parent = Path(self.path).expanduser().parent
        if str(parent) not in ("", "."):
            os.makedirs(parent, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA foreign_keys=ON")
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Base de données non connectée (appelle connect() d'abord).")
        return self._conn

    # ── liaisons joueur ↔ Discord ───────────────────────────────────────────
    async def set_link(
        self,
        guild_id: int,
        player_tag: str,
        discord_id: int,
        player_name: str | None,
        created_by: int | None,
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO links (guild_id, player_tag, discord_id, player_name, created_at, created_by)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, player_tag) DO UPDATE SET
                discord_id  = excluded.discord_id,
                player_name = COALESCE(excluded.player_name, links.player_name),
                created_at  = excluded.created_at,
                created_by  = excluded.created_by
            """,
            (guild_id, player_tag, discord_id, player_name, _utc_now_iso(), created_by),
        )
        await self.conn.commit()

    async def delete_link(self, guild_id: int, player_tag: str) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM links WHERE guild_id = ? AND player_tag = ?", (guild_id, player_tag)
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def delete_links_for_member(self, guild_id: int, discord_id: int) -> int:
        cur = await self.conn.execute(
            "DELETE FROM links WHERE guild_id = ? AND discord_id = ?", (guild_id, discord_id)
        )
        await self.conn.commit()
        return cur.rowcount

    async def get_links(self, guild_id: int) -> list[Link]:
        rows = await self.conn.execute_fetchall(
            """
            SELECT player_tag, discord_id, player_name, created_at
            FROM links WHERE guild_id = ?
            ORDER BY COALESCE(player_name, player_tag) COLLATE NOCASE
            """,
            (guild_id,),
        )
        return [
            Link(r["player_tag"], r["discord_id"], r["player_name"], r["created_at"]) for r in rows
        ]

    async def get_link_map(self, guild_id: int) -> dict[str, int]:
        """{tag joueur → id Discord} pour un serveur."""
        rows = await self.conn.execute_fetchall(
            "SELECT player_tag, discord_id FROM links WHERE guild_id = ?", (guild_id,)
        )
        return {r["player_tag"]: r["discord_id"] for r in rows}

    async def get_links_for_member(self, guild_id: int, discord_id: int) -> list[Link]:
        rows = await self.conn.execute_fetchall(
            """
            SELECT player_tag, discord_id, player_name, created_at
            FROM links WHERE guild_id = ? AND discord_id = ?
            ORDER BY COALESCE(player_name, player_tag) COLLATE NOCASE
            """,
            (guild_id, discord_id),
        )
        return [
            Link(r["player_tag"], r["discord_id"], r["player_name"], r["created_at"]) for r in rows
        ]

    async def refresh_player_name(self, guild_id: int, player_tag: str, name: str) -> None:
        await self.conn.execute(
            "UPDATE links SET player_name = ? WHERE guild_id = ? AND player_tag = ?",
            (name, guild_id, player_tag),
        )
        await self.conn.commit()

    # ── admins du bot ───────────────────────────────────────────────────────
    async def add_admin(self, guild_id: int, discord_id: int, added_by: int | None) -> bool:
        cur = await self.conn.execute(
            """
            INSERT INTO admins (guild_id, discord_id, added_at, added_by)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(guild_id, discord_id) DO NOTHING
            """,
            (guild_id, discord_id, _utc_now_iso(), added_by),
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def remove_admin(self, guild_id: int, discord_id: int) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM admins WHERE guild_id = ? AND discord_id = ?", (guild_id, discord_id)
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def is_admin(self, guild_id: int, discord_id: int) -> bool:
        async with self.conn.execute(
            "SELECT 1 FROM admins WHERE guild_id = ? AND discord_id = ?", (guild_id, discord_id)
        ) as cur:
            return await cur.fetchone() is not None

    async def list_admins(self, guild_id: int) -> list[int]:
        rows = await self.conn.execute_fetchall(
            "SELECT discord_id FROM admins WHERE guild_id = ? ORDER BY added_at", (guild_id,)
        )
        return [r["discord_id"] for r in rows]

    # ── configuration par serveur ───────────────────────────────────────────
    async def get_config(self, guild_id: int) -> GuildConfig:
        async with self.conn.execute(
            "SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return GuildConfig(guild_id=guild_id)
        return GuildConfig(
            guild_id=row["guild_id"],
            clan_tag=row["clan_tag"],
            reminder_enabled=bool(row["reminder_enabled"]),
            reminder_channel_id=row["reminder_channel_id"],
            reminder_hour=row["reminder_hour"],
            reminder_minute=row["reminder_minute"],
            timezone=row["timezone"],
            max_decks=row["max_decks"],
            skip_training=bool(row["skip_training"]),
            last_reminder_date=row["last_reminder_date"],
        )

    async def update_config(self, guild_id: int, **fields: object) -> None:
        allowed = {
            "clan_tag",
            "reminder_enabled",
            "reminder_channel_id",
            "reminder_hour",
            "reminder_minute",
            "timezone",
            "max_decks",
            "skip_training",
            "last_reminder_date",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"Champs de configuration inconnus: {sorted(unknown)}")
        if not fields:
            return

        await self.conn.execute(
            "INSERT INTO guild_config (guild_id) VALUES (?) ON CONFLICT(guild_id) DO NOTHING",
            (guild_id,),
        )
        assignments = ", ".join(f"{key} = ?" for key in fields)
        values = [int(v) if isinstance(v, bool) else v for v in fields.values()]
        await self.conn.execute(
            f"UPDATE guild_config SET {assignments} WHERE guild_id = ?", (*values, guild_id)
        )
        await self.conn.commit()

    async def guilds_with_reminders(self) -> list[GuildConfig]:
        rows = await self.conn.execute_fetchall(
            "SELECT guild_id FROM guild_config WHERE reminder_enabled = 1"
        )
        return [await self.get_config(r["guild_id"]) for r in rows]
