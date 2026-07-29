"""Petits utilitaires partagés par les cogs."""

from __future__ import annotations

import discord

from ..crapi import ClashRoyaleError
from ..db import GuildConfig


async def require_guild_config(interaction: discord.Interaction) -> GuildConfig:
    assert interaction.guild is not None  # garanti par @app_commands.guild_only()
    return await interaction.client.db.get_config(interaction.guild.id)  # type: ignore[attr-defined]


async def require_clan_tag(interaction: discord.Interaction) -> tuple[GuildConfig, str]:
    config = await require_guild_config(interaction)
    if not config.clan_tag:
        raise ClashRoyaleError(
            "Aucun clan configuré. Un admin doit lancer `/config clan tag:#TONCLAN`."
        )
    return config, config.clan_tag
