# Forteresse ⚔️

Bot Discord de rappels de **Guerre de Clans (GdC)** pour un clan Clash Royale.
Il lit la course de rivière en cours via l'API officielle Supercell, repère qui n'a
pas fait ses 4 combats du jour, et **mentionne les joueurs concernés avec leur pseudo
Discord** grâce à une table de liaison `tag Clash Royale -> membre Discord`.

- Rappel **manuel** : `/rappel`
- Rappel **automatique** quotidien, activable/désactivable : `/config rappel-auto actif:true`
- Récap sans mentionner personne : `/gdc`
- Liste d'**admins** gérée en base, pour ouvrir les commandes à l'état-major du clan
- Livré en **image Docker**, prévu pour tourner sur un serveur Debian

---

## 1. Prérequis

### Docker sur Debian

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl && sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null && sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

### Application Discord

1. Va sur https://discord.com/developers/applications -> **New Application**.
2. Onglet **Bot** -> **Reset Token** -> copie le token (c'est `DISCORD_TOKEN`).
3. Aucun *privileged intent* à activer : le bot n'a besoin ni de « Server Members »
   ni de « Message Content ».
4. Invite le bot sur ton serveur avec cette URL (remplace `TON_CLIENT_ID`, visible
   dans l'onglet **OAuth2**) :

   ```
   https://discord.com/api/oauth2/authorize?client_id=TON_CLIENT_ID&permissions=84992&scope=bot%20applications.commands
   ```

   Permissions demandées : voir les salons, envoyer des messages, intégrer des liens,
   lire l'historique.

### Clé API Clash Royale

1. Crée un compte sur https://developer.clashroyale.com/#/account.
2. **Create New Key**.
3. Dans le champ **Allowed IP Addresses**, mets **`45.79.218.79`** — c'est l'IP du
   proxy RoyaleAPI que le bot utilise par défaut. Avantage : ça marche même si l'IP
   publique de ton serveur change (IP dynamique, changement de VPS…).
   *Si tu préfères taper l'API en direct*, mets l'IP publique de ton serveur
   (`curl -4 ifconfig.me`) et passe `CR_USE_PROXY=false` dans le `.env`.
4. Copie la clé générée (c'est `CR_API_TOKEN`).

### Ton tag de clan

Dans le jeu : profil du clan -> le tag sous le nom, par exemple `#PY9LQ0`.
Les tags Clash Royale n'utilisent que les caractères `0 2 8 9 P Y L Q G R J C U V`.

---

## 2. Installation en local (développement)

En local, la configuration vient d'un fichier `.env`. **En production, tu n'as pas de
`.env` à écrire à la main** : GitHub Actions le génère sur le serveur à partir des
secrets du dépôt — voir le [§9](#9-développement-local-vs-production).

```bash
git clone <ton-depot> forteresse && cd forteresse
cp .env.example .env && nano .env
```

Remplis au minimum `DISCORD_TOKEN`, `CR_API_TOKEN`, `DISCORD_GUILD_ID` et `CLAN_TAG`.

> `DISCORD_GUILD_ID` : active le mode développeur dans Discord
> (Paramètres -> Avancés), puis clic droit sur ton serveur -> **Copier l'identifiant**.
> Sans lui les commandes sont enregistrées globalement et peuvent mettre jusqu'à
> une heure à apparaître.
>
> `BOOTSTRAP_ADMIN_IDS` : ton propre ID Discord, pour être sûr d'avoir accès aux
> commandes dès le départ (clic droit sur ton pseudo -> Copier l'identifiant).

Puis :

```bash
docker compose up -d --build
```

Vérifie les logs :

```bash
docker compose logs -f
```

Tu dois voir `Connecté en tant que Forteresse#1234` et `N commandes synchronisées`.


La base SQLite (liaisons, admins, config) est persistée dans le volume Docker
`forteresse-data` — c'est la seule chose à sauvegarder, avec le `.env`.

> Le conteneur tourne en utilisateur non privilégié (uid 10001). Un volume nommé
> hérite des droits du dossier `/data` de l'image, donc ça fonctionne sans rien
> ajuster. Si tu préfères un dossier visible sur l'hôte, remplace la ligne du volume
> par `- ./data:/data` dans `docker-compose.yml` et lance une fois
> `sudo mkdir -p data && sudo chown -R 10001:10001 data`, sinon l'écriture sera refusée.

---

## 3. Première configuration dans Discord

```
/config clan tag:#PY9LQ0        -> clan surveillé (déjà rempli si CLAN_TAG est défini)
/config tester                  -> vérifie que l'API répond et que la clé est bonne
/config salon salon:#gdc        -> salon des rappels automatiques
/config heure heure:20:00       -> heure du rappel automatique
/config rappel-auto actif:true  -> active le rappel quotidien
```

Puis lie les joueurs. Le champ `joueur` propose en autocomplétion les membres du
clan pas encore liés, tu n'as pas à taper les tags :

```
/lier joueur:Kévin (#PY9LQ0) membre:@kevin
/nonlies                        -> qui reste à lier
/liens                          -> liste des liaisons
```

Test immédiat :

```
/gdc        -> récap, sans mentionner personne
/rappel     -> mentionne ceux qui n'ont pas fini
```

---

## 4. Toutes les commandes

| Commande | Rôle |
|---|---|
| `/aide` | Liste des commandes |
| `/gdc [discret]` | Récap des combats du jour, **sans mention** |
| `/rappel [salon]` | Mentionne les joueurs avec des combats restants |
| `/joueur membre:@x` | Détail des comptes liés d'un membre (combats, gloire) |
| `/lier joueur:<tag> membre:@x` | Lie un compte Clash Royale à un membre Discord |
| `/delier [joueur] [membre]` | Supprime une liaison (par tag, ou toutes celles d'un membre) |
| `/liens` | Liste des liaisons enregistrées |
| `/nonlies` | Membres du clan sans compte Discord lié |
| `/config voir` | Affiche toute la configuration |
| `/config clan tag:` | Tag du clan surveillé |
| `/config salon salon:` | Salon des rappels automatiques |
| `/config heure heure:` | Heure du rappel (`20:00`, `20h30`, `9`) |
| `/config fuseau fuseau:` | Fuseau horaire (défaut `Europe/Paris`) |
| `/config rappel-auto actif:` | Active / désactive le rappel quotidien |
| `/config combats nombre:` | Combats attendus par joueur et par jour (défaut 4) |
| `/config entrainement inclure:` | Rappeler aussi les jours d'entraînement |
| `/config tester` | Diagnostic de l'accès à l'API Clash Royale |
| `/admin ajouter membre:@x` | Donne accès aux commandes du bot |
| `/admin retirer membre:@x` | Retire l'accès |
| `/admin liste` | Qui est admin, et par quel biais |

### Qui peut lancer les commandes ?

Toutes les commandes sont pour l'instant réservées aux admins. Sont admins :

1. le **propriétaire du serveur** Discord ;
2. tout membre ayant la permission Discord **Administrateur** ;
3. les IDs listés dans `BOOTSTRAP_ADMIN_IDS` (`.env`) ;
4. les membres ajoutés avec `/admin ajouter` (stockés en base, par serveur).

**Pour ouvrir une commande à tout le monde plus tard**, il suffit de changer son
décorateur dans le cog correspondant :

```python
@requires(Level.ADMIN)   # avant
@requires(Level.USER)    # après : accessible à tous
```

Les niveaux sont définis dans [bot/permissions.py](bot/permissions.py) — ajoute un
palier intermédiaire (`ELDER = 5` par exemple) si tu veux plus de granularité.

---

## 5. Comment ça marche

- **Source des données** : `GET /clans/{tag}/currentriverrace` donne pour chaque
  participant le champ `decksUsedToday`, et `GET /clans/{tag}/members` la composition
  actuelle du clan.
- **Croisement des deux listes** : on part des membres actuels. Un joueur qui vient
  d'arriver n'apparaît pas encore dans les participants -> il compte comme 0 combat
  joué et sera rappelé. Un joueur parti garde ses points dans la course -> il est
  ignoré, pas de ping inutile.
- **Reset quotidien** : les decks se rechargent à **10:00 UTC** (12 h à Paris en été,
  11 h en hiver). Le bot affiche l'échéance en horodatage Discord, donc à l'heure
  locale de chaque lecteur. Programme le rappel *avant* le reset, typiquement 20 h.
- **Jours d'entraînement** : les combats comptent aussi, mais ils sont moins critiques.
  `/config entrainement inclure:false` fait sauter le rappel automatique ces jours-là
  (`/rappel` reste manuel et fonctionne toujours).
- **Anti-doublon** : le rappel automatique note la date d'envoi en base. Si le
  conteneur redémarre, il ne renvoie pas le rappel deux fois. Si le bot était éteint
  à l'heure prévue, il rattrape le rappel dans les 30 minutes qui suivent, sinon il
  attend le lendemain.
- **Mentions** : Discord n'envoie pas de notification pour une mention placée dans un
  *embed*. Les rappels sont donc du texte brut, découpé en plusieurs messages si le
  clan est grand. `@everyone` et les mentions de rôle sont bloquées côté bot.
- **Quotas API** : les réponses sont mises en cache 60 secondes, largement sous les
  limites de l'API Supercell.
- **État de santé** : la boucle de fond écrit un horodatage dans
  `/tmp/forteresse.alive` toutes les 30 secondes, mais uniquement après la connexion
  à la passerelle Discord. Le `HEALTHCHECK` de l'image lit ce fichier, donc
  `docker compose ps` distingue « le processus tourne » de « le bot est réellement
  connecté ». C'est ce signal qu'attend le déploiement automatique.

---

## 6. Exploitation

En production, ces commandes se lancent depuis `/opt/forteresse` (le dossier de
déploiement) :

```bash
docker compose ps                   # état + santé du conteneur
docker compose logs -f              # suivre les logs
docker compose restart              # redémarrer
docker compose down                 # arrêter
docker compose up -d --build        # appliquer une modification du code
```

Sauvegarde de la base + du `.env` :

```bash
docker run --rm -v forteresse-data:/data -v "$PWD":/backup alpine tar czf /backup/forteresse-$(date +%F).tar.gz -C /data . && cp .env "env-$(date +%F).bak"
```

Restauration :

```bash
docker run --rm -v forteresse-data:/data -v "$PWD":/backup alpine tar xzf /backup/forteresse-AAAA-MM-JJ.tar.gz -C /data
```

Mise à jour des dépendances : `docker compose build --pull --no-cache`.

---

## 7. Dépannage

| Symptôme | Cause probable |
|---|---|
| `API Clash Royale : accès refusé (403)` | La clé n'est pas créée pour la bonne IP. Avec le proxy (défaut), il faut `45.79.218.79`. Sans proxy, l'IP publique du serveur. |
| Les commandes n'apparaissent pas | `DISCORD_GUILD_ID` non renseigné (propagation globale ~1 h), ou le bot a été invité sans le scope `applications.commands`. Réinvite-le avec l'URL du §1. |
| `Aucun clan configuré` | Lance `/config clan tag:#TONCLAN`. |
| Le rappel auto ne part pas | `/config voir` : il faut un clan **et** un salon, `rappel-auto` activé, et l'heure passée pour aujourd'hui. Vérifie aussi les permissions du bot sur le salon. |
| Un joueur n'est pas mentionné | Son compte n'est pas lié : `/nonlies` puis `/lier`. |
| `Configuration invalide : ...` au démarrage | Une variable du `.env` manque ou est mal formée ; le message dit laquelle. En prod, corrige le secret ou la variable GitHub puis relance le workflow. |
| Décalage d'heure | `/config fuseau fuseau:Europe/Paris`. Le conteneur travaille en UTC, la conversion est faite par le bot. |
| `docker compose ps` affiche `unhealthy` | Le bot n'arrive pas à se connecter à Discord (token, réseau, coupure d'API). `docker compose logs --tail=50` donne la raison. |
| Le déploiement échoue sur « n'est pas devenu sain » | Le conteneur démarre mais ne se connecte pas : les journaux sont affichés automatiquement en fin de workflow. Le plus souvent un `DISCORD_TOKEN` périmé. |
| Le workflow de déploiement ne part pas | Il ne se déclenche que sur un `push` vers `main` (ou à la main via **Actions -> Déploiement -> Run workflow**), et il ignore les modifications de `README.md` seul. |
| `rsync: command not found` sur le runner | `sudo apt-get install -y rsync` sur le Debian. |

---

## 8. Structure du projet

```
bot/
├── __main__.py        point d'entrée (python -m bot)
├── main.py            classe du bot, chargement des cogs, gestion des erreurs
├── config.py          variables d'environnement
├── db.py              SQLite : liaisons, admins, config par serveur
├── crapi.py           client API Clash Royale (+ validation des tags)
├── war.py             logique GdC : croisement membres × participants
├── formatting.py      messages et embeds Discord
├── permissions.py     niveaux de permission des commandes
├── reminders.py       envoi des rappels (partagé commande / tâche planifiée)
├── healthcheck.py     sonde du HEALTHCHECK Docker (battement de cœur)
└── cogs/
    ├── links.py       /lier /delier /liens /nonlies
    ├── war.py         /gdc /rappel /joueur
    ├── admin.py       /config /admin /aide
    └── scheduler.py   rappel automatique quotidien + battement de cœur
tests/
└── smoke_test.py      test hors ligne (API simulée) : DB, logique GdC, cogs, formatage
.github/workflows/
├── ci.yml             runners GitHub : build + tests (push et pull requests)
└── deploy.yml         runner self-hosted : déploiement sur le Debian (push sur main)
```

---

## 9. Développement local vs production

| | Développement (ta machine) | Production (le Debian) |
|---|---|---|
| Source de la config | `.env`, créé à la main depuis `.env.example` | Secrets et variables GitHub |
| Comment le conteneur la reçoit | `env_file: .env` dans `docker-compose.yml` | Le workflow **génère** `/opt/forteresse/.env` avant de lancer Compose |
| Déclencheur | `docker compose up -d --build` | `git push` sur `main` |
| Le `.env` est-il dans git ? | Non, ignoré par `.gitignore` | Non, il n'existe que sur le serveur |

Le fichier `.env` reste donc le seul mécanisme de configuration du bot — c'est juste
son **origine** qui change. Aucune duplication de logique, et rien à modifier dans le
code entre les deux environnements.

### Ce qu'il faut créer sur GitHub

**Settings -> Secrets and variables -> Actions.** Seuls les deux tokens sont des
secrets ; le reste n'a rien de confidentiel et gagne à rester lisible dans
l'interface (onglet *Variables*), où tu peux le corriger sans tout retaper.

| Onglet | Nom | Exemple | Obligatoire |
|---|---|---|---|
| **Secrets** | `DISCORD_TOKEN` | `MTIz…` | oui |
| **Secrets** | `CR_API_TOKEN` | `eyJ0eXAi…` | oui |
| **Variables** | `DISCORD_GUILD_ID` | `123456789012345678` | recommandé |
| **Variables** | `CLAN_TAG` | `#PY9LQ0` | recommandé |
| **Variables** | `BOOTSTRAP_ADMIN_IDS` | `123456789012345678` | recommandé |
| **Variables** | `CR_USE_PROXY` | `true` (défaut) | non |
| **Variables** | `LOG_LEVEL` | `INFO` (défaut) | non |
| **Variables** | `DEPLOY_DIR` | `/opt/forteresse` (défaut) | non |

Rotation d'un token : tu modifies le secret dans GitHub puis tu relances le workflow
(**Actions -> Déploiement -> Run workflow**). Rien à faire en SSH.

### Installer le runner self-hosted sur le Debian

```bash
sudo useradd -m -s /bin/bash gh-runner
sudo usermod -aG docker gh-runner
sudo apt-get install -y rsync
sudo mkdir -p /opt/forteresse && sudo chown gh-runner:gh-runner /opt/forteresse
```

Puis, dans **Settings -> Actions -> Runners -> New self-hosted runner**, GitHub affiche
les commandes de téléchargement et de configuration avec un token à usage unique.
Exécute-les **en tant que `gh-runner`** (`sudo -iu gh-runner`), garde les labels
proposés (`self-hosted`, `linux`), et installe-le en service pour qu'il survive aux
redémarrages :

```bash
sudo ./svc.sh install gh-runner && sudo ./svc.sh start && sudo ./svc.sh status
```

Le premier `git push` sur `main` déclenche alors le déploiement complet.
