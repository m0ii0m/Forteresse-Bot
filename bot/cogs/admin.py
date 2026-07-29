"""Configuration du bot et gestion des admins."""

from __future__ import annotations

import logging
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord
from discord import app_commands
from discord.ext import commands

from ..crapi import ClashRoyaleError, parse_user_tag
from ..permissions import Level, is_bot_admin, requires
from ._common import require_guild_config

log = logging.getLogger(__name__)

TIME_RE = re.compile(r"^(?P<h>\d{1,2})\s*[:hH]?\s*(?P<m>\d{2})?$")


def parse_time(raw: str) -> tuple[int, int]:
    match = TIME_RE.match(raw.strip())
    if not match:
        raise ClashRoyaleError("Heure invalide. Formats acceptés : `20:00`, `20h30`, `9`.")
    hour = int(match.group("h"))
    minute = int(match.group("m") or 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ClashRoyaleError("Heure invalide : il faut 00:00 → 23:59.")
    return hour, minute


class Admin(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    config_group = app_commands.Group(
        name="config",
        description="Configurer le bot pour ce serveur",
        guild_only=True,
    )
    admin_group = app_commands.Group(
        name="admin",
        description="Gérer les admins du bot",
        guild_only=True,
    )

    # ── /config ─────────────────────────────────────────────────────────────
    @config_group.command(name="voir", description="Afficher la configuration actuelle")
    @requires(Level.ADMIN)
    async def config_voir(self, interaction: discord.Interaction) -> None:
        config = await require_guild_config(interaction)
        channel = (
            f"<#{config.reminder_channel_id}>" if config.reminder_channel_id else "*non défini*"
        )
        admins = await self.bot.db.list_admins(interaction.guild_id)  # type: ignore[attr-defined]
        links = await self.bot.db.get_links(interaction.guild_id)  # type: ignore[attr-defined]

        embed = discord.Embed(title="⚙️ Configuration — Forteresse", colour=discord.Colour.blurple())
        embed.add_field(name="Clan", value=f"`{config.clan_tag or 'non défini'}`", inline=True)
        embed.add_field(name="Combats/jour", value=str(config.max_decks), inline=True)
        embed.add_field(name="Liaisons", value=str(len(links)), inline=True)
        embed.add_field(
            name="Rappel auto",
            value="🟢 activé" if config.reminder_enabled else "🔴 désactivé",
            inline=True,
        )
        embed.add_field(name="Heure", value=config.reminder_time_label, inline=True)
        embed.add_field(name="Fuseau", value=config.timezone, inline=True)
        embed.add_field(name="Salon des rappels", value=channel, inline=True)
        embed.add_field(
            name="Jours d'entraînement",
            value="ignorés" if config.skip_training else "inclus",
            inline=True,
        )
        embed.add_field(
            name="Admins en base",
            value=(", ".join(f"<@{a}>" for a in admins) if admins else "*aucun*"),
            inline=False,
        )
        embed.set_footer(
            text="Le proprio du serveur et les rôles « Administrateur » sont toujours admins."
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @config_group.command(name="clan", description="Définir le tag du clan à surveiller")
    @app_commands.describe(tag="Tag du clan, ex. #ABC123XY")
    @requires(Level.ADMIN)
    async def config_clan(self, interaction: discord.Interaction, tag: str) -> None:
        await interaction.response.defer(ephemeral=True)
        clan_tag = parse_user_tag(tag)
        clan = await self.bot.api.get_clan(clan_tag)  # type: ignore[attr-defined]
        await self.bot.db.update_config(interaction.guild_id, clan_tag=clan_tag)  # type: ignore[attr-defined]
        await interaction.followup.send(
            f"✅ Clan surveillé : **{clan.get('name')}** (`{clan_tag}`), "
            f"{clan.get('members', '?')} membres.",
            ephemeral=True,
        )

    @config_group.command(name="salon", description="Salon où poster les rappels automatiques")
    @app_commands.describe(salon="Salon textuel")
    @requires(Level.ADMIN)
    async def config_salon(
        self, interaction: discord.Interaction, salon: discord.TextChannel
    ) -> None:
        me = interaction.guild.me if interaction.guild else None
        if me is not None:
            perms = salon.permissions_for(me)
            if not (perms.view_channel and perms.send_messages):
                raise ClashRoyaleError(
                    f"Je ne peux pas écrire dans {salon.mention}. Ajoute-moi les permissions "
                    "« Voir le salon » et « Envoyer des messages »."
                )
        await self.bot.db.update_config(interaction.guild_id, reminder_channel_id=salon.id)  # type: ignore[attr-defined]
        await interaction.response.send_message(
            f"✅ Les rappels automatiques seront postés dans {salon.mention}.", ephemeral=True
        )

    @config_group.command(name="heure", description="Heure du rappel automatique")
    @app_commands.describe(heure="Format 20:00, 20h30 ou 9")
    @requires(Level.ADMIN)
    async def config_heure(self, interaction: discord.Interaction, heure: str) -> None:
        hour, minute = parse_time(heure)
        await self.bot.db.update_config(  # type: ignore[attr-defined]
            interaction.guild_id, reminder_hour=hour, reminder_minute=minute
        )
        config = await require_guild_config(interaction)
        await interaction.response.send_message(
            f"✅ Rappel automatique à **{hour:02d}:{minute:02d}** ({config.timezone}).",
            ephemeral=True,
        )

    @config_group.command(name="fuseau", description="Fuseau horaire utilisé pour l'heure du rappel")
    @app_commands.describe(fuseau="Nom IANA, ex. Europe/Paris")
    @requires(Level.ADMIN)
    async def config_fuseau(self, interaction: discord.Interaction, fuseau: str) -> None:
        try:
            ZoneInfo(fuseau)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ClashRoyaleError(
                f"Fuseau `{fuseau}` inconnu. Exemples : `Europe/Paris`, `America/Montreal`, `UTC`."
            ) from exc
        await self.bot.db.update_config(interaction.guild_id, timezone=fuseau)  # type: ignore[attr-defined]
        await interaction.response.send_message(f"✅ Fuseau horaire : **{fuseau}**.", ephemeral=True)

    @config_group.command(name="rappel-auto", description="Activer ou désactiver le rappel quotidien")
    @app_commands.describe(actif="true pour activer, false pour désactiver")
    @requires(Level.ADMIN)
    async def config_rappel_auto(self, interaction: discord.Interaction, actif: bool) -> None:
        config = await require_guild_config(interaction)
        if actif:
            missing = []
            if not config.clan_tag:
                missing.append("`/config clan`")
            if not config.reminder_channel_id:
                missing.append("`/config salon`")
            if missing:
                raise ClashRoyaleError(
                    "Impossible d'activer le rappel automatique : il manque "
                    + " et ".join(missing)
                    + "."
                )

        await self.bot.db.update_config(interaction.guild_id, reminder_enabled=actif)  # type: ignore[attr-defined]
        if actif:
            await interaction.response.send_message(
                f"🟢 Rappel automatique **activé** : chaque jour à "
                f"**{config.reminder_time_label}** ({config.timezone}) dans "
                f"<#{config.reminder_channel_id}>.",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                "🔴 Rappel automatique **désactivé**. `/rappel` reste disponible.", ephemeral=True
            )

    @config_group.command(name="combats", description="Nombre de combats attendus par jour")
    @app_commands.describe(nombre="En GdC classique : 4")
    @requires(Level.ADMIN)
    async def config_combats(
        self, interaction: discord.Interaction, nombre: app_commands.Range[int, 1, 4]
    ) -> None:
        await self.bot.db.update_config(interaction.guild_id, max_decks=int(nombre))  # type: ignore[attr-defined]
        await interaction.response.send_message(
            f"✅ Objectif quotidien : **{nombre}** combat(s) par joueur.", ephemeral=True
        )

    @config_group.command(
        name="entrainement", description="Envoyer aussi les rappels les jours d'entraînement"
    )
    @app_commands.describe(inclure="true = rappels aussi les jours d'entraînement")
    @requires(Level.ADMIN)
    async def config_entrainement(self, interaction: discord.Interaction, inclure: bool) -> None:
        await self.bot.db.update_config(interaction.guild_id, skip_training=not inclure)  # type: ignore[attr-defined]
        await interaction.response.send_message(
            "✅ Les jours d'entraînement sont "
            + ("**inclus**" if inclure else "**ignorés**")
            + " par le rappel automatique.",
            ephemeral=True,
        )

    @config_group.command(name="tester", description="Vérifier l'accès à l'API Clash Royale")
    @requires(Level.ADMIN)
    async def config_tester(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        config = await require_guild_config(interaction)
        base_url = self.bot.api.base_url  # type: ignore[attr-defined]
        if not config.clan_tag:
            raise ClashRoyaleError("Définis d'abord le clan avec `/config clan`.")

        clan = await self.bot.api.get_clan(config.clan_tag)  # type: ignore[attr-defined]
        race = await self.bot.api.get_current_river_race(config.clan_tag)  # type: ignore[attr-defined]
        await interaction.followup.send(
            f"✅ API joignable via `{base_url}`\n"
            f"Clan : **{clan.get('name')}** (`{config.clan_tag}`), {clan.get('members')} membres\n"
            f"Course en cours : période `{race.get('periodType')}` "
            f"(index {race.get('periodIndex')}), section {race.get('sectionIndex')}",
            ephemeral=True,
        )

    # ── /admin ──────────────────────────────────────────────────────────────
    @admin_group.command(name="ajouter", description="Donner l'accès aux commandes du bot")
    @app_commands.describe(membre="Membre Discord à promouvoir")
    @requires(Level.ADMIN)
    async def admin_ajouter(self, interaction: discord.Interaction, membre: discord.Member) -> None:
        if membre.bot:
            raise ClashRoyaleError("Un bot ne peut pas être admin.")
        added = await self.bot.db.add_admin(interaction.guild_id, membre.id, interaction.user.id)  # type: ignore[attr-defined]
        await interaction.response.send_message(
            f"✅ {membre.mention} est admin du bot." if added else f"{membre.mention} l'était déjà.",
            ephemeral=True,
        )

    @admin_group.command(name="retirer", description="Retirer l'accès aux commandes du bot")
    @app_commands.describe(membre="Membre Discord à rétrograder")
    @requires(Level.ADMIN)
    async def admin_retirer(self, interaction: discord.Interaction, membre: discord.Member) -> None:
        removed = await self.bot.db.remove_admin(interaction.guild_id, membre.id)  # type: ignore[attr-defined]
        note = ""
        if removed and await is_bot_admin_for(interaction, membre):
            note = (
                "\n-# Il reste admin via ses permissions Discord (propriétaire du serveur, "
                "rôle Administrateur, ou BOOTSTRAP_ADMIN_IDS)."
            )
        await interaction.response.send_message(
            (
                f"✅ {membre.mention} retiré des admins du bot.{note}"
                if removed
                else f"{membre.mention} n'était pas dans la liste."
            ),
            ephemeral=True,
        )

    @admin_group.command(name="liste", description="Lister les admins du bot")
    @requires(Level.ADMIN)
    async def admin_liste(self, interaction: discord.Interaction) -> None:
        ids = await self.bot.db.list_admins(interaction.guild_id)  # type: ignore[attr-defined]
        env_ids = self.bot.settings.bootstrap_admin_ids  # type: ignore[attr-defined]
        owner = f"<@{interaction.guild.owner_id}>" if interaction.guild else "?"

        embed = discord.Embed(title="🛡️ Admins du bot", colour=discord.Colour.blurple())
        embed.add_field(name="Propriétaire du serveur", value=owner, inline=False)
        embed.add_field(
            name="Ajoutés avec /admin ajouter",
            value=(", ".join(f"<@{i}>" for i in ids) if ids else "*aucun*"),
            inline=False,
        )
        embed.add_field(
            name="BOOTSTRAP_ADMIN_IDS (.env)",
            value=(", ".join(f"<@{i}>" for i in sorted(env_ids)) if env_ids else "*aucun*"),
            inline=False,
        )
        embed.set_footer(text="Les membres avec la permission Administrateur ont aussi accès.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /aide ───────────────────────────────────────────────────────────────
    @app_commands.command(name="aide", description="Liste des commandes du bot")
    @app_commands.guild_only()
    @requires(Level.USER)
    async def aide(self, interaction: discord.Interaction) -> None:
        admin = await is_bot_admin(interaction)
        embed = discord.Embed(
            title="📖 Forteresse — commandes",
            colour=discord.Colour.blurple(),
            description=(
                "Rappels de combats de Guerre de Clans pour Clash Royale."
                if admin
                else "Tu n'as pas les droits admin : les commandes ci-dessous te seront refusées."
            ),
        )
        embed.add_field(
            name="Guerre de clans",
            value=(
                "`/gdc` — récap des combats du jour (sans ping)\n"
                "`/rappel` — mentionne ceux qui n'ont pas fini\n"
                "`/joueur` — détail des comptes d'un membre"
            ),
            inline=False,
        )
        embed.add_field(
            name="Liaisons",
            value=(
                "`/lier` — associer un tag CR à un membre Discord\n"
                "`/delier` — supprimer une liaison\n"
                "`/liens` — liste des liaisons\n"
                "`/nonlies` — membres du clan sans compte Discord"
            ),
            inline=False,
        )
        embed.add_field(
            name="Configuration",
            value=(
                "`/config voir` · `/config clan` · `/config salon` · `/config heure`\n"
                "`/config rappel-auto` · `/config fuseau` · `/config combats`\n"
                "`/config entrainement` · `/config tester`\n"
                "`/admin ajouter` · `/admin retirer` · `/admin liste`"
            ),
            inline=False,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def is_bot_admin_for(interaction: discord.Interaction, member: discord.Member) -> bool:
    """Est-ce que ce membre garde l'accès admin par un autre moyen que la table `admins` ?"""
    if interaction.guild and member.id == interaction.guild.owner_id:
        return True
    if member.guild_permissions.administrator:
        return True
    return member.id in interaction.client.settings.bootstrap_admin_ids  # type: ignore[attr-defined]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Admin(bot))
