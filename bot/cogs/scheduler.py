"""Tâche de fond : rappel automatique quotidien, activable par /config rappel-auto."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord
from discord.ext import commands, tasks

from ..db import GuildConfig
from ..reminders import compute_status, send_reminder

log = logging.getLogger(__name__)

# Fenêtre de rattrapage : si le bot redémarre juste après l'heure prévue, il envoie
# quand même le rappel. Au-delà, on laisse tomber jusqu'au lendemain.
CATCHUP = timedelta(minutes=30)
RETRY_AFTER_ERROR = timedelta(minutes=5)


class Scheduler(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._last_attempt: dict[int, datetime] = {}

    async def cog_load(self) -> None:
        self.tick.start()

    async def cog_unload(self) -> None:
        self.tick.cancel()

    @tasks.loop(seconds=30)
    async def tick(self) -> None:
        self._beat()
        try:
            configs = await self.bot.db.guilds_with_reminders()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            log.exception("Lecture des configurations de rappel impossible")
            return

        for config in configs:
            try:
                await self._maybe_remind(config)
            except Exception:  # noqa: BLE001
                log.exception("Rappel automatique en échec pour le serveur %s", config.guild_id)

    @tick.before_loop
    async def before_tick(self) -> None:
        await self.bot.wait_until_ready()

    def _beat(self) -> None:
        """Battement de cœur lu par le HEALTHCHECK Docker (voir bot/healthcheck.py).

        La boucle ne démarre qu'après wait_until_ready() : un fichier récent
        signifie donc que la connexion à Discord est bien établie.
        """
        path = self.bot.settings.heartbeat_path  # type: ignore[attr-defined]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(datetime.now(timezone.utc).isoformat(timespec="seconds"))
        except OSError as exc:
            log.warning("Impossible d'écrire le battement de cœur %s : %s", path, exc)

    async def _maybe_remind(self, config: GuildConfig) -> None:
        if not config.clan_tag or not config.reminder_channel_id:
            return

        guild = self.bot.get_guild(config.guild_id)
        if guild is None:
            return

        try:
            tz = ZoneInfo(config.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            log.warning(
                "Fuseau %r invalide pour le serveur %s, repli sur UTC",
                config.timezone,
                config.guild_id,
            )
            tz = timezone.utc

        now = datetime.now(tz)
        today = now.date().isoformat()
        if config.last_reminder_date == today:
            return

        target = now.replace(
            hour=config.reminder_hour, minute=config.reminder_minute, second=0, microsecond=0
        )
        if now < target or now - target > CATCHUP:
            return

        last_attempt = self._last_attempt.get(config.guild_id)
        if last_attempt is not None and datetime.now(timezone.utc) - last_attempt < RETRY_AFTER_ERROR:
            return
        self._last_attempt[config.guild_id] = datetime.now(timezone.utc)

        channel = guild.get_channel(config.reminder_channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            log.warning(
                "Salon de rappel %s introuvable sur %s", config.reminder_channel_id, guild.name
            )
            return

        status = await compute_status(self.bot.api, self.bot.db, config, config.clan_tag)  # type: ignore[attr-defined]

        if config.skip_training and status.is_training:
            log.info("%s : jour d'entraînement, rappel ignoré", guild.name)
            await self.bot.db.update_config(config.guild_id, last_reminder_date=today)  # type: ignore[attr-defined]
            return

        missing = await send_reminder(channel, status, config)
        await self.bot.db.update_config(config.guild_id, last_reminder_date=today)  # type: ignore[attr-defined]
        log.info(
            "Rappel automatique envoyé sur %s (#%s) — %d combat(s) manquant(s)",
            guild.name,
            getattr(channel, "name", "?"),
            missing,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Scheduler(bot))
