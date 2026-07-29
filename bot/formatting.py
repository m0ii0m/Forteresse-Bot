"""Mise en forme des messages Discord."""

from __future__ import annotations

import discord

from .war import PlayerStatus, WarStatus, next_reset

MAX_MESSAGE = 1900  # marge sous la limite Discord de 2000 caractères

ROLE_LABELS = {
    "leader": "Chef",
    "coLeader": "Adjoint",
    "coleader": "Adjoint",
    "elder": "Ancien",
    "member": "Membre",
}


def _combat_word(n: int) -> str:
    return "combat" if n == 1 else "combats"


def _player_label(player: PlayerStatus, *, mention: bool) -> str:
    if mention and player.discord_id:
        return f"<@{player.discord_id}> ({player.name})"
    if player.discord_id:
        return f"**{player.name}**"
    return f"**{player.name}** ⚠️ non lié"


def reset_hint(tz: str) -> str:
    reset = next_reset(tz=tz)
    return f"Rechargement des decks <t:{int(reset.timestamp())}:R> (<t:{int(reset.timestamp())}:t>)."


def build_reminder_messages(
    status: WarStatus,
    *,
    timezone_name: str = "Europe/Paris",
    mention: bool = True,
    triggered_by: discord.abc.User | None = None,
) -> list[str]:
    """Message(s) de rappel. Les mentions doivent être dans le contenu, pas dans un embed."""
    slackers = status.slackers
    header = f"⚔️ **Rappel GdC — {status.clan_name}** · {status.day_label}"

    if not slackers:
        body = (
            f"\n\n✅ Tout le monde a fait ses **{status.max_decks}** combats. "
            f"{len(status.players)} membres, rien à signaler. Beau boulot !"
        )
        return [header + body]

    intro = (
        f"\n{reset_hint(timezone_name)}\n"
        f"**{status.total_missing}** {_combat_word(status.total_missing)} encore à jouer "
        f"({len(slackers)} joueur·se·s concerné·e·s) :\n"
    )
    if triggered_by is not None:
        intro += f"-# Rappel demandé par {triggered_by.display_name}\n"

    lines = [
        f"• **{p.missing}** {_combat_word(p.missing)} — {_player_label(p, mention=mention)}"
        for p in slackers
    ]
    if any(p.discord_id is None for p in slackers):
        lines.append("-# ⚠️ = compte non lié, utilise `/lier` pour qu'il soit mentionné.")

    return _chunk(header + intro, lines)


def _chunk(header: str, lines: list[str]) -> list[str]:
    messages: list[str] = []
    current = header
    for line in lines:
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > MAX_MESSAGE:
            messages.append(current)
            current = line
        else:
            current = candidate
    if current:
        messages.append(current)
    return messages


def build_recap_embed(status: WarStatus, *, timezone_name: str = "Europe/Paris") -> discord.Embed:
    """Récap complet sans mention (personne n'est ping depuis un embed)."""
    done = [p for p in status.players if p.missing == 0]
    played = status.total_possible - status.total_missing

    embed = discord.Embed(
        title=f"⚔️ GdC — {status.clan_name}",
        description=(
            f"**{status.day_label}**\n"
            f"{reset_hint(timezone_name)}\n"
            f"Combats joués aujourd'hui : **{played}/{status.total_possible}**"
        ),
        colour=discord.Colour.green() if status.total_missing == 0 else discord.Colour.orange(),
    )

    if status.slackers:
        chunks = _chunk(
            "",
            [
                f"`{p.missing}` **{p.name}**"
                + (f" · <@{p.discord_id}>" if p.discord_id else " · *non lié*")
                for p in status.slackers
            ],
        )
        for index, chunk in enumerate(chunks[:3]):
            embed.add_field(
                name=(
                    f"❌ Combats restants ({status.total_missing})"
                    if index == 0
                    else "❌ (suite)"
                ),
                value=chunk[:1024],
                inline=False,
            )
    else:
        embed.add_field(name="✅ Complet", value="Tous les combats sont faits.", inline=False)

    if done:
        embed.add_field(
            name=f"✅ À jour ({len(done)})",
            value=(", ".join(p.name for p in done))[:1024],
            inline=False,
        )

    embed.set_footer(text=f"Clan {status.clan_tag} · {len(status.players)} membres")
    return embed


def build_links_embed(
    rows: list[tuple[str, str | None, int]], guild: discord.Guild | None
) -> discord.Embed:
    """rows = [(tag joueur, nom joueur, id Discord)]"""
    embed = discord.Embed(
        title="🔗 Comptes liés",
        colour=discord.Colour.blurple(),
        description=f"{len(rows)} liaison(s) enregistrée(s)." if rows else "Aucune liaison.",
    )
    lines = []
    for tag, name, discord_id in rows:
        member = guild.get_member(discord_id) if guild else None
        who = member.mention if member else f"<@{discord_id}> *(hors serveur ?)*"
        lines.append(f"`{tag}` **{name or '?'}** → {who}")
    for index, chunk in enumerate(_chunk("", lines)[:5]):
        embed.add_field(
            name="​" if index else "Liaisons", value=chunk[:1024], inline=False
        )
    return embed
