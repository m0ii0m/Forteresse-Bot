from __future__ import annotations

import asyncio
import sys

import discord

from .config import ConfigError
from .main import run


def main() -> int:
    try:
        asyncio.run(run())
    except ConfigError as exc:
        print(f"Configuration invalide : {exc}", file=sys.stderr)
        return 2
    except discord.LoginFailure:
        print(
            "DISCORD_TOKEN refusé par Discord. Régénère-le dans l'onglet Bot de "
            "https://discord.com/developers/applications puis relance le conteneur.",
            file=sys.stderr,
        )
        return 2
    except discord.PrivilegedIntentsRequired:
        print(
            "Discord exige des intents privilégiés que ce bot ne devrait pas demander. "
            "Vérifie que le code n'a pas été modifié pour activer members/message_content.",
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
