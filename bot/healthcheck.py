"""Sonde du HEALTHCHECK Docker : le bot est-il connecté et vivant ?

La boucle de fond touche un fichier toutes les 30 s, mais seulement après
`wait_until_ready()`. Un fichier récent prouve donc que la connexion à la
passerelle Discord est établie, pas juste que le processus Python tourne.

    python -m bot.healthcheck   → code 0 si sain, 1 sinon
"""

from __future__ import annotations

import os
import sys
import time

DEFAULT_PATH = "/tmp/forteresse.alive"
DEFAULT_MAX_AGE = 120.0


def main() -> int:
    path = os.getenv("FORTERESSE_HEARTBEAT", DEFAULT_PATH)
    try:
        max_age = float(os.getenv("FORTERESSE_HEARTBEAT_MAX_AGE", str(DEFAULT_MAX_AGE)))
    except ValueError:
        max_age = DEFAULT_MAX_AGE

    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        print(f"aucun battement de coeur ({path}) : bot pas encore connecté ?")
        return 1

    if age > max_age:
        print(f"dernier battement il y a {age:.0f} s (limite {max_age:.0f} s)")
        return 1

    print(f"sain, dernier battement il y a {age:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
