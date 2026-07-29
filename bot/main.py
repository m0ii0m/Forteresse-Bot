"""Point d'entrée du bot Forteresse."""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from .config import Settings, load_settings
from .crapi import ClashRoyaleAPI, ClashRoyaleError
from .db import Database
from .permissions import MissingLevel

log = logging.getLogger("forteresse")

EXTENSIONS = (
    "bot.cogs.admin",
    "bot.cogs.links",
    "bot.cogs.war",
    "bot.cogs.scheduler",
)


class ForteresseBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        # Intents par défaut : aucun intent privilégié à activer côté portail Discord.
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=discord.Intents.default(),
            help_command=None,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, roles=False, users=True, replied_user=True
            ),
        )
        self.settings = settings
        self.db = Database(settings.db_path)
        self.api = ClashRoyaleAPI(settings.cr_api_token, settings.cr_base_url)

    async def setup_hook(self) -> None:
        await self.db.connect()
        await self.api.start()
        self.tree.on_error = self.on_tree_error

        for extension in EXTENSIONS:
            await self.load_extension(extension)
            log.info("Extension chargée : %s", extension)

        if self.settings.guild_id:
            guild = discord.Object(id=self.settings.guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("%d commandes synchronisées sur le serveur %s", len(synced), self.settings.guild_id)
        else:
            synced = await self.tree.sync()
            log.info("%d commandes synchronisées globalement (propagation ~1 h)", len(synced))

    async def on_ready(self) -> None:
        log.info("Connecté en tant que %s (%s)", self.user, getattr(self.user, "id", "?"))
        # Pré-remplit le tag de clan des serveurs qui n'en ont pas encore.
        if self.settings.default_clan_tag:
            for guild in self.guilds:
                config = await self.db.get_config(guild.id)
                if not config.clan_tag:
                    await self.db.update_config(
                        guild.id, clan_tag=self.settings.default_clan_tag
                    )
                    log.info("Tag de clan par défaut appliqué à %s", guild.name)
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="la GdC ⚔️")
        )

    async def on_guild_join(self, guild: discord.Guild) -> None:
        if self.settings.default_clan_tag:
            config = await self.db.get_config(guild.id)
            if not config.clan_tag:
                await self.db.update_config(guild.id, clan_tag=self.settings.default_clan_tag)

    async def on_tree_error(
        self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError
    ) -> None:
        if isinstance(error, MissingLevel):
            message = "⛔ Commande réservée à l'état-major. Demande à un admin de t'ajouter avec `/admin ajouter`."
        elif isinstance(error, discord.app_commands.NoPrivateMessage):
            message = "Cette commande ne fonctionne que dans un serveur."
        elif isinstance(error, discord.app_commands.CommandOnCooldown):
            message = f"⏳ Doucement : réessaie dans {error.retry_after:.0f} s."
        elif isinstance(error.__cause__, ClashRoyaleError) or isinstance(error, ClashRoyaleError):
            message = f"❌ {error.__cause__ if error.__cause__ else error}"
        else:
            log.exception("Erreur non gérée sur une commande", exc_info=error)
            message = "💥 Une erreur inattendue est survenue. Regarde les logs du conteneur."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            log.warning("Impossible de renvoyer le message d'erreur à l'utilisateur.")

    async def close(self) -> None:
        await self.api.close()
        await self.db.close()
        await super().close()


class _NoVoiceWarning(logging.Filter):
    """Le bot ne fait pas de vocal : ces avertissements de discord.py sont du bruit."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "voice will NOT be supported" not in record.getMessage()


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("discord").setLevel(logging.WARNING)
    logging.getLogger("discord.http").setLevel(logging.WARNING)
    logging.getLogger("discord.client").addFilter(_NoVoiceWarning())


async def run() -> None:
    settings = load_settings()
    setup_logging(settings.log_level)
    log.info("API Clash Royale : %s", settings.cr_base_url)
    bot = ForteresseBot(settings)
    async with bot:
        await bot.start(settings.discord_token)
