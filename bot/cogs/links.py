"""Liaison entre un compte Clash Royale et un membre Discord."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ..crapi import normalize_tag, parse_user_tag
from ..formatting import build_links_embed
from ..permissions import Level, requires
from ._common import require_clan_tag, require_guild_config

log = logging.getLogger(__name__)


class Links(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ── autocomplétion ──────────────────────────────────────────────────────
    async def _unlinked_members(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """Membres du clan pas encore liés, filtrés par la saisie en cours."""
        try:
            _config, clan_tag = await require_clan_tag(interaction)
            members = await self.bot.api.get_members(clan_tag)  # type: ignore[attr-defined]
            linked = await self.bot.db.get_link_map(interaction.guild_id)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - l'autocomplétion ne doit jamais planter
            return []

        needle = current.casefold().lstrip("#")
        choices: list[app_commands.Choice[str]] = []
        for member in members:
            tag = normalize_tag(member["tag"])
            name = member.get("name", tag)
            if tag in linked:
                continue
            if needle and needle not in name.casefold() and needle not in tag.casefold():
                continue
            choices.append(app_commands.Choice(name=f"{name} ({tag})"[:100], value=tag))
            if len(choices) == 25:
                break
        return choices

    async def _linked_players(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        try:
            links = await self.bot.db.get_links(interaction.guild_id)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            return []
        needle = current.casefold().lstrip("#")
        choices = []
        for link in links:
            label = f"{link.player_name or '?'} ({link.player_tag})"
            if needle and needle not in label.casefold():
                continue
            choices.append(app_commands.Choice(name=label[:100], value=link.player_tag))
            if len(choices) == 25:
                break
        return choices

    # ── commandes ───────────────────────────────────────────────────────────
    @app_commands.command(
        name="lier", description="Lier un compte Clash Royale à un membre Discord"
    )
    @app_commands.describe(
        joueur="Tag Clash Royale (ex. #ABC123) ou choix dans la liste du clan",
        membre="Le membre Discord à mentionner pour ce compte",
    )
    @app_commands.autocomplete(joueur=_unlinked_members)
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def lier(
        self, interaction: discord.Interaction, joueur: str, membre: discord.Member
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        tag = parse_user_tag(joueur)

        # Vérifie que le tag existe et récupère le pseudo réel.
        player = await self.bot.api.get_player(tag)  # type: ignore[attr-defined]
        name = player.get("name", "?")
        clan = (player.get("clan") or {}).get("name")

        config = await require_guild_config(interaction)
        existing = await self.bot.db.get_link_map(interaction.guild_id)  # type: ignore[attr-defined]
        previous = existing.get(tag)

        await self.bot.db.set_link(  # type: ignore[attr-defined]
            interaction.guild_id, tag, membre.id, name, interaction.user.id
        )

        note = ""
        if previous and previous != membre.id:
            note = f"\n-# Remplace la liaison précédente vers <@{previous}>."
        if config.clan_tag and clan is None:
            note += "\n-# ⚠️ Ce joueur n'est dans aucun clan actuellement."

        await interaction.followup.send(
            f"🔗 **{name}** (`{tag}`) est maintenant lié à {membre.mention}."
            f"{f' Clan : {clan}.' if clan else ''}{note}",
            ephemeral=True,
        )

    @app_commands.command(name="delier", description="Supprimer une liaison")
    @app_commands.describe(
        joueur="Le compte Clash Royale à délier",
        membre="Ou : supprimer toutes les liaisons de ce membre Discord",
    )
    @app_commands.autocomplete(joueur=_linked_players)
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def delier(
        self,
        interaction: discord.Interaction,
        joueur: str | None = None,
        membre: discord.Member | None = None,
    ) -> None:
        if not joueur and not membre:
            await interaction.response.send_message(
                "Précise un `joueur` (tag) ou un `membre` Discord.", ephemeral=True
            )
            return

        if joueur:
            tag = parse_user_tag(joueur)
            removed = await self.bot.db.delete_link(interaction.guild_id, tag)  # type: ignore[attr-defined]
            message = (
                f"🔓 Liaison de `{tag}` supprimée."
                if removed
                else f"Aucune liaison enregistrée pour `{tag}`."
            )
        else:
            assert membre is not None
            count = await self.bot.db.delete_links_for_member(interaction.guild_id, membre.id)  # type: ignore[attr-defined]
            message = (
                f"🔓 {count} liaison(s) supprimée(s) pour {membre.mention}."
                if count
                else f"{membre.mention} n'a aucune liaison."
            )

        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="liens", description="Lister les comptes liés")
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def liens(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        links = await self.bot.db.get_links(interaction.guild_id)  # type: ignore[attr-defined]
        rows = [(link.player_tag, link.player_name, link.discord_id) for link in links]
        await interaction.followup.send(
            embed=build_links_embed(rows, interaction.guild), ephemeral=True
        )

    @app_commands.command(
        name="nonlies", description="Membres du clan qui n'ont pas encore de compte Discord lié"
    )
    @app_commands.guild_only()
    @requires(Level.ADMIN)
    async def nonlies(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        _config, clan_tag = await require_clan_tag(interaction)
        members = await self.bot.api.get_members(clan_tag)  # type: ignore[attr-defined]
        linked = await self.bot.db.get_link_map(interaction.guild_id)  # type: ignore[attr-defined]

        missing = [
            f"`{normalize_tag(m['tag'])}` **{m.get('name', '?')}**"
            for m in members
            if normalize_tag(m["tag"]) not in linked
        ]
        if not missing:
            await interaction.followup.send(
                f"✅ Les {len(members)} membres du clan sont tous liés.", ephemeral=True
            )
            return

        embed = discord.Embed(
            title=f"⚠️ {len(missing)} membre(s) non lié(s)",
            description="\n".join(missing)[:4000],
            colour=discord.Colour.orange(),
        )
        embed.set_footer(text="Utilise /lier pour les associer à un compte Discord.")
        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Links(bot))
