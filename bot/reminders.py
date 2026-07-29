"""Envoi des rappels GdC — partagé entre la commande manuelle et la tâche planifiée."""

from __future__ import annotations

import logging

import discord

from .crapi import ClashRoyaleAPI
from .db import Database, GuildConfig
from .formatting import build_reminder_messages
from .war import WarStatus, fetch_war_status

log = logging.getLogger(__name__)


async def compute_status(
    api: ClashRoyaleAPI, db: Database, config: GuildConfig, clan_tag: str
) -> WarStatus:
    link_map = await db.get_link_map(config.guild_id)
    status = await fetch_war_status(api, clan_tag, max_decks=config.max_decks, link_map=link_map)

    # Profite du passage pour rafraîchir les pseudos qui ont changé en jeu.
    for player in status.players:
        if player.discord_id is not None:
            await db.refresh_player_name(config.guild_id, player.tag, player.name)

    return status


async def send_reminder(
    channel: discord.abc.Messageable,
    status: WarStatus,
    config: GuildConfig,
    *,
    triggered_by: discord.abc.User | None = None,
) -> int:
    """Poste le rappel (découpé si besoin). Retourne le nombre de combats manquants."""
    messages = build_reminder_messages(
        status,
        timezone_name=config.timezone,
        mention=True,
        triggered_by=triggered_by,
    )
    for content in messages:
        await channel.send(
            content,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, roles=False, users=True
            ),
        )
    return status.total_missing
