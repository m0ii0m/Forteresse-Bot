"""Commandes GdC : récap et rappel manuel."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ..crapi import ClashRoyaleError
from ..formatting import build_recap_embed
from ..permissions import Level, requires
from ..reminders import compute_status, send_reminder
from ._common import require_clan_tag

log = logging.getLogger(__name__)


class War(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="gdc", description="Récap des combats de la journée (sans mentionner personne)"
    )
    @app_commands.describe(discret="Réponse visible seulement par toi (défaut : non)")
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def gdc(self, interaction: discord.Interaction, discret: bool = False) -> None:
        await interaction.response.defer(ephemeral=discret)
        config, clan_tag = await require_clan_tag(interaction)
        status = await compute_status(self.bot.api, self.bot.db, config, clan_tag)  # type: ignore[attr-defined]
        await interaction.followup.send(
            embed=build_recap_embed(status, timezone_name=config.timezone), ephemeral=discret
        )

    @app_commands.command(
        name="rappel", description="Mentionner les joueurs qui n'ont pas fait leurs combats"
    )
    @app_commands.describe(salon="Salon où poster le rappel (défaut : le salon courant)")
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def rappel(
        self,
        interaction: discord.Interaction,
        salon: discord.TextChannel | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        config, clan_tag = await require_clan_tag(interaction)

        target = salon or interaction.channel
        if not isinstance(target, discord.abc.Messageable):
            raise ClashRoyaleError("Impossible de poster dans ce salon.")

        permissions = (
            target.permissions_for(interaction.guild.me)
            if isinstance(target, discord.TextChannel) and interaction.guild
            else None
        )
        if permissions is not None and not (permissions.send_messages and permissions.view_channel):
            raise ClashRoyaleError(f"Je n'ai pas le droit d'écrire dans {target.mention}.")

        status = await compute_status(self.bot.api, self.bot.db, config, clan_tag)  # type: ignore[attr-defined]
        missing = await send_reminder(target, status, config, triggered_by=interaction.user)

        await interaction.followup.send(
            f"✅ Rappel envoyé ({missing} combat(s) manquant(s)).", ephemeral=True
        )

    @app_commands.command(name="joueur", description="Détail des combats d'un membre du clan")
    @app_commands.describe(membre="Membre Discord (ses comptes liés)")
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def joueur(self, interaction: discord.Interaction, membre: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True)
        config, clan_tag = await require_clan_tag(interaction)
        links = await self.bot.db.get_links_for_member(interaction.guild_id, membre.id)  # type: ignore[attr-defined]
        if not links:
            await interaction.followup.send(
                f"{membre.mention} n'a aucun compte lié. Utilise `/lier`.", ephemeral=True
            )
            return

        status = await compute_status(self.bot.api, self.bot.db, config, clan_tag)  # type: ignore[attr-defined]
        by_tag = {player.tag: player for player in status.players}

        lines = []
        for link in links:
            player = by_tag.get(link.player_tag)
            if player is None:
                lines.append(
                    f"`{link.player_tag}` **{link.player_name or '?'}** — plus dans le clan"
                )
            else:
                state = "✅" if player.missing == 0 else f"❌ {player.missing} restant(s)"
                lines.append(
                    f"`{player.tag}` **{player.name}** — {player.decks_used}/{player.max_decks} "
                    f"combats · {player.fame} points de gloire · {state}"
                )

        embed = discord.Embed(
            title=f"⚔️ {membre.display_name}",
            description="\n".join(lines)[:4000],
            colour=discord.Colour.blurple(),
        )
        embed.set_footer(text=status.day_label)
        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(War(bot))
