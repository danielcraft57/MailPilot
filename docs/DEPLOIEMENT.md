# Mise en production MailPilot

Récapitulatif de ce qui a été mis en place depuis la mise en production et comment maintenir le déploiement sans exposer de données sensibles.

## Architecture actuelle

- **Serveur applicatif** : application Flask, Celery, PostgreSQL, Redis, outils OSINT. L’app écoute sur le port 5000.
- **Serveur web** : Nginx en reverse proxy avec SSL (Let’s Encrypt) pour le domaine public. Proxy vers le serveur applicatif sur le port 5000.

Les noms d’hôtes et l’utilisateur de déploiement ne doivent pas être commités avec des valeurs réelles : utiliser `scripts/deploy.targets` (fichier ignoré par Git) en s’inspirant de `scripts/deploy.targets.example`.

## Ce qui a été fait côté serveur applicatif

1. **Application** : fichiers dans `/opt/mailpilot`, venv Python, dépendances (`requirements.txt`), config copiée depuis `config.prod.yaml` vers `config/config.yaml`.
2. **PostgreSQL** : utilisateur et base dédiés, mot de passe stocké dans `/opt/mailpilot/.dbpass` (fichier non versionné). Tuning optionnel pour Raspberry Pi.
3. **Redis** : installé et activé pour Celery.
4. **OSINT** : installation des outils (theHarvester, Sherlock, maigret, holehe, socialscan) via `scripts/setup-osint-raspbian-bullseye.sh`.
5. **Systemd** : services `mailpilot.service` (Flask) et `mailpilot-celery.service` (Celery), logs Celery dans `/var/log/mailpilot/celery.log`.
6. **Configuration** : `config/config.yaml` sur le serveur contient les vrais identifiants (BDD, `app.secret_key`, `mail.password`). Ne pas committer ce fichier ni les variantes contenant des secrets.

## Ce qui a été fait côté serveur web

1. **Nginx** : vhost pour le sous-domaine (fichier dans `config/` du repo), proxy vers le serveur applicatif:5000.
2. **SSL** : certificat Let’s Encrypt via `certbot --nginx`, redirection HTTP vers HTTPS.
3. **DNS** : le domaine public doit pointer vers le serveur web (Nginx).

## Corrections appliquées après mise en prod

- **Monitoring IMAP** : arrêt propre du moniteur via `atexit` et signaux SIGTERM/SIGINT au lieu de `teardown_appcontext`, pour éviter l’arrêt intempestif.
- **Suppression d’emails (502)** : en cas d’échec de la suppression IMAP (connexion, auth, etc.), l’email est quand même supprimé en base et l’API renvoie 200 pour ne pas bloquer l’UI ; la réponse indique `deleted_on_imap: true/false`.
- **Werkzeug en prod** : `socketio.run(..., allow_unsafe_werkzeug=True)` pour éviter l’erreur "not designed to run in production" avec le serveur actuel.
- **Logging** : logs applicatifs vers un fichier en prod (chemin configurable dans la config).
- **PostgreSQL** : correction d’une config préexistante (`wal_keep_segments` -> `wal_keep_size`), création utilisateur/base et injection du mot de passe dans la config via script dédié.

- **Restriction accès réseau** : option `app.restrict_to_local_network` (prod : `true`) ; seules les IP 192.168.x.x et localhost peuvent accéder à l'app. Les autres voient la page « Accès restreint » (403). En cas d'erreur dans la vérification IP, l'accès est autorisé (fail open) pour éviter un 502.

## Données sensibles – ne pas committer

- **`scripts/deploy.targets`** : contient les cibles de déploiement (serveur, utilisateur SSH, chemin distant). Créer ce fichier à partir de `scripts/deploy.targets.example` et ne jamais le committer.
- **`.dbpass`** et **`*.dbpass`** : mots de passe PostgreSQL générés sur le serveur (ex. `/opt/mailpilot/.dbpass`). Déjà dans `.gitignore`.
- **`config/config.yaml`** : en local ou sur le serveur, peut contenir des secrets ; déjà ignoré.
- **`config/config.prod.yaml`** : si tu y mets des mots de passe ou clés réels, ne pas le committer ; garder en repo une version template avec des placeholders (voir `config.config.example.yaml` ou variante prod sans secrets).

## Déploiement sans exposer les cibles

1. Copier `scripts/deploy.targets.example` vers `scripts/deploy.targets`.
2. Renseigner dans `scripts/deploy.targets` les valeurs réelles (serveur, utilisateur, chemin). Ce fichier est listé dans `.gitignore`.
3. Lancer le déploiement : `./scripts/deploy.sh prod` (Linux/Mac). Sous Windows PowerShell : `.\scripts\deploy.ps1 -Environment prod -Server <host> -User <user> -RemotePath /opt/mailpilot` (ex. `-Server node11.lan -User pi`) ; en cas de modifications non commitées, le script continue sans confirmation. Le script Bash charge `deploy.targets` s’il existe.

**Après un SCP de config.prod.yaml sur le serveur** : le fichier copié contient un placeholder pour la BDD. Réinjecter le mot de passe depuis `.dbpass` puis redémarrer.

- Si le dossier `scripts/` est présent sur le serveur : `cd /opt/mailpilot && source venv/bin/activate && python scripts/update-config-dbpass.py && sudo systemctl restart mailpilot`
- Si `scripts/` est absent (déploiement partiel) : copier depuis ta machine le script `scripts/fix-dbpass-on-server.py` vers le serveur (ex. `/tmp/fix-dbpass.py`), puis sur le serveur : `cd /opt/mailpilot && source venv/bin/activate && python3 /tmp/fix-dbpass.py && sudo systemctl restart mailpilot`

## Migrations base de données (PostgreSQL)

Lors d'une mise à jour qui ajoute des colonnes ou tables, appliquer les migrations sur le serveur. Exemple pour la colonne de tracking des emails :

- **Colonne `responses.tracking_token`** (requise pour le tracking et l'endpoint `/api/stats`) : sur le serveur, avec le venv activé et depuis `/opt/mailpilot`, exécuter une fois :
  ```bash
  python3 -c "
  import yaml
  from sqlalchemy import create_engine, text
  with open('config/config.yaml') as f:
      c = yaml.safe_load(f)
  e = create_engine(c['database']['url'])
  with e.connect() as conn:
      conn.execute(text('ALTER TABLE responses ADD COLUMN IF NOT EXISTS tracking_token VARCHAR(64)'))
      conn.commit()
  print('Colonne tracking_token ajoutée')
  "
  ```
  Puis : `sudo systemctl restart mailpilot mailpilot-celery`.

Voir aussi `docs/TROUBLESHOOTING.md` (section 502 Bad Gateway / mot de passe PostgreSQL, et 500 sur /api/stats) et `scripts/README.md` pour les options complètes de `deploy.sh` / `deploy.ps1` et l’installation initiale sur le serveur applicatif (Redis, PostgreSQL, OSINT, systemd).
