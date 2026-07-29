"""Niveaux de permission des commandes.

Aujourd'hui tout est en ADMIN. Pour ouvrir une commande à tout le monde plus tard,
il suffit de remplacer son décorateur par `@requires(Level.USER)`.
"""

from __future__ import annotations

from enum import IntEnum

import discord
from discord import app_commands


class Level(IntEnum):
    USER = 0  # tout le monde
    ADMIN = 10  # état-major du clan


class MissingLevel(app_commands.CheckFailure):
    def __init__(self, level: Level) -> None:
        self.level = level
        super().__init__(f"Niveau requis : {level.name}")


async def is_bot_admin(interaction: discord.Interaction) -> bool:
    """Admin = proprio du serveur, permission Administrateur, liste .env, ou table `admins`."""
    guild = interaction.guild
    if guild is None:
        return False

    user = interaction.user
    if user.id == guild.owner_id:
        return True
    if isinstance(user, discord.Member) and user.guild_permissions.administrator:
        return True

    bot = interaction.client
    if user.id in getattr(bot, "settings").bootstrap_admin_ids:
        return True
    return await getattr(bot, "db").is_admin(guild.id, user.id)


def requires(level: Level):
    async def predicate(interaction: discord.Interaction) -> bool:
        if level <= Level.USER:
            return True
        if await is_bot_admin(interaction):
            return True
        raise MissingLevel(level)

    return app_commands.check(predicate)
