# Scripts MailPilot

Scripts utilitaires pour le développement et le déploiement de MailPilot.

## Scripts disponibles

### Développement

#### `start-dev.ps1` (Windows PowerShell)

Démarre l'environnement de développement complet.

**Usage :**
```powershell
.\scripts\start-dev.ps1
```

**Actions :**
- Active l'environnement virtuel
- Vérifie Redis
- Démarre Celery Worker dans un nouveau terminal
- Démarre l'application Flask
- Gère le nettoyage à l'arrêt (Ctrl+C)

**Prérequis :**
- Environnement virtuel configuré (via `setup-dev.ps1`)
- Redis démarré (WSL, Docker ou Windows natif)

#### `setup-dev.ps1` (Windows PowerShell)

Configure l'environnement de développement.

**Usage :**
```powershell
.\scripts\setup-dev.ps1
```

**Actions :**
- Crée l'environnement virtuel Python
- Installe les dépendances
- Copie la configuration dev
- Vérifie WSL et Redis
- Initialise la base de données SQLite

#### `start-celery.ps1` (Windows PowerShell)

Démarre le worker Celery.

**Usage :**
```powershell
.\scripts\start-celery.ps1
```

**Prérequis :**
- Redis doit être démarré
- Environnement virtuel configuré

### Outils OSINT

#### `setup-osint-wsl.ps1` (Windows PowerShell)

Installe theHarvester, sherlock, maigret, holehe et socialscan dans WSL (kali-linux). Utilise un script interne `setup-osint-wsl-inner.sh` pour éviter les problèmes d’encodage et de multiligne.

**Usage :**
```powershell
.\scripts\setup-osint-wsl.ps1
```

**Prérequis :** WSL avec la distribution `kali-linux` installée.

**Note :** En cas de mojibake dans la console, enregistrer le script en UTF-8 sans BOM.

#### `setup-osint-raspbian.sh` (Raspbian Trixie / Debian 13)

À exécuter **sur le Raspberry Pi** (Raspbian Trixie) pour installer les mêmes outils en natif. Pas de WSL.

**Usage sur le Pi :**
```bash
chmod +x setup-osint-raspbian.sh
sudo ./setup-osint-raspbian.sh
```

**Note :** Ce script peut échouer à cause de PEP 668 (externally-managed-environment). Dans ce cas, installer manuellement dans un venv :

```bash
# Sur node15.lan
python3 -m venv /home/pi/osint-venv
/home/pi/osint-venv/bin/pip install --upgrade pip
/home/pi/osint-venv/bin/pip install sherlock-project maigret holehe socialscan

# Config MailPilot : utiliser les binaires du venv
# osint.use_wsl: false
# osint.tools_path: /home/pi/osint-venv/bin
```

**Config MailPilot sur le Pi :** 
- `osint.use_wsl: false`
- `osint.tools_path: /usr/local/bin` (si installation système) ou `/home/pi/osint-venv/bin` (si venv)

### Déploiement

#### `deploy.ps1` (Windows PowerShell)

Déploie MailPilot sur le serveur de production.

**Usage :**
```powershell
.\scripts\deploy.ps1 -Environment <dev|prod> [-Server <host>] [-User <user>] [-RemotePath <chemin>]
```

**Exemples :**
```powershell
# Déploiement en production (obligatoire : Server, User, RemotePath)
.\scripts\deploy.ps1 -Environment prod -Server node11.lan -User pi -RemotePath /opt/mailpilot

# Déploiement en dev
.\scripts\deploy.ps1 -Environment dev
```

**Actions :**
- Prépare les fichiers de déploiement
- Crée une archive (ignorée par Git via `mailpilot-*.tar.gz` dans `.gitignore`)
- Copie l'archive sur le serveur (SCP) puis extraction, venv et dépendances côté serveur
- En cas de modifications non commitées, le script continue sans demander confirmation (mode non interactif)

**Note :** Sur Windows, les heredocs SSH dans le script peuvent poser problème (fins de ligne, variables). En cas d'échec après la copie de l'archive, terminer à la main sur le serveur : extraction de l'archive, `pip install -r requirements.txt`, `python scripts/update-config-dbpass.py`, `sudo systemctl restart mailpilot mailpilot-celery`.

#### `deploy.sh` (Linux/Mac Bash)

Version Bash du script de déploiement.

**Usage :**
```bash
./scripts/deploy.sh [dev|prod] [serveur] [utilisateur] [chemin]
```

**Exemples :**
```bash
# Déploiement en production (cibles dans scripts/deploy.targets)
./scripts/deploy.sh prod

# Déploiement en dev
./scripts/deploy.sh dev
```

#### Scripts prod (mot de passe BDD)

- **`update-config-dbpass.py`** : à exécuter sur le serveur (dans `/opt/mailpilot`) après un déploiement ou un SCP de `config.prod.yaml`. Lit le mot de passe dans `.dbpass` et met à jour `database.url` dans `config.prod.yaml` et `config.yaml`. Usage : `python scripts/update-config-dbpass.py` (venv activé).
- **`fix-dbpass-on-server.py`** : one-shot, même logique que ci-dessus. À copier sur le serveur (ex. `/tmp/fix-dbpass.py`) et exécuter avec `python3 /tmp/fix-dbpass.py` quand le dossier `scripts/` est absent sur le serveur (déploiement partiel).

## Déploiement production (serveur app + serveur web)

- **Serveur applicatif** : Flask, Celery, PostgreSQL, Redis, OSINT. L'app écoute sur le port 5000.
- **Serveur web** : Nginx en reverse proxy avec SSL pour le domaine public, proxy vers le serveur applicatif:5000.

Pour ne pas committer les cibles (serveur, utilisateur), créer `scripts/deploy.targets` à partir de `scripts/deploy.targets.example`. Voir `docs/DEPLOIEMENT.md`.

### Option A : Installation complète sur le serveur applicatif (recommandé la première fois)

1. Déployer depuis la machine de dev (`scripts/deploy.targets` configuré ou arguments) :
   ```bash
   ./scripts/deploy.sh prod
   ```

2. Sur le serveur applicatif, exécuter l’installation (Redis, PostgreSQL user+base+tuning, OSINT, venv, systemd) :
   ```bash
   ssh USER@SERVER   # USER et SERVER comme dans deploy.targets
   cd /opt/mailpilot
   sudo ./scripts/install-node11.sh
   ```

3. Éditer la config et démarrer les services :
   ```bash
   nano /opt/mailpilot/config/config.yaml   # database.url (mot de passe), app.secret_key, mail.password
   sudo systemctl start mailpilot mailpilot-celery
   ```

4. Sur le serveur web (Nginx), activer le vhost :
   ```bash
   # Copier config/nginx-mailpilot.danielcraft.fr.conf sur node12 puis :
   sudo cp nginx-mailpilot.danielcraft.fr.conf /etc/nginx/sites-available/
   sudo ln -sf /etc/nginx/sites-available/mailpilot.danielcraft.fr.conf /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```
   Ou depuis le repo sur le serveur web : `sudo bash scripts/install-nginx-node12.sh`

5. Vérifier que le domaine public pointe vers le serveur web (DNS ou /etc/hosts).

### Option B : Sans install-node11.sh (PostgreSQL et Redis déjà en place)

Suivre « Configuration avant déploiement » et « Après le déploiement » ci-dessous, en utilisant `scripts/systemd/mailpilot.service` et `scripts/systemd/mailpilot-celery.service` (à copier dans `/etc/systemd/system/`).

---

## Configuration avant déploiement

### 1. Configurer les identifiants

Éditer `config/config.prod.yaml` avec les identifiants réels :
- Mot de passe email
- Secret key
- Identifiants PostgreSQL

### 2. Préparer le serveur

Sur le serveur de production :

```bash
# Créer le répertoire (remplacer <user> par l'utilisateur sous lequel tourne l'app)
sudo mkdir -p /opt/mailpilot
sudo chown <user>:<user> /opt/mailpilot

# Installer PostgreSQL si nécessaire
sudo apt-get install postgresql postgresql-contrib

# Créer la base de données
sudo -u postgres createuser -P mailpilot
sudo -u postgres createdb -O mailpilot mailpilot
```

### 3. Installer Redis

```bash
sudo apt-get install redis-server
sudo systemctl enable redis-server
sudo systemctl start redis-server
```

## Après le déploiement

### 1. Configurer l'application

```bash
cd /opt/mailpilot
nano config/config.yaml
# Éditer avec les identifiants réels
```

### 2. Démarrer les services

**Option 1 : Manuel**

```bash
# Terminal 1 : Celery Worker
cd /opt/mailpilot
source venv/bin/activate
celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4

# Terminal 2 : Application Flask
cd /opt/mailpilot
source venv/bin/activate
python app.py
```

**Option 2 : Services systemd**

Créer `/etc/systemd/system/mailpilot.service` :

```ini
[Unit]
Description=MailPilot Email Assistant
After=network.target redis.service postgresql.service

[Service]
Type=simple
User=<utilisateur_serveur>
WorkingDirectory=/opt/mailpilot
Environment="PATH=/opt/mailpilot/venv/bin"
Environment="MAILPILOT_ENV=prod"
ExecStart=/opt/mailpilot/venv/bin/python /opt/mailpilot/app.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Créer `/etc/systemd/system/mailpilot-celery.service` :

```ini
[Unit]
Description=MailPilot Celery Worker
After=network.target redis.service

[Service]
Type=simple
User=<utilisateur_serveur>
WorkingDirectory=/opt/mailpilot
Environment="PATH=/opt/mailpilot/venv/bin"
Environment="MAILPILOT_ENV=prod"
ExecStart=/opt/mailpilot/venv/bin/celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4
Restart=always

[Install]
WantedBy=multi-user.target
```

Activer les services :

```bash
sudo systemctl enable mailpilot
sudo systemctl enable mailpilot-celery
sudo systemctl start mailpilot
sudo systemctl start mailpilot-celery
```

## Vérification

### Vérifier que l'application fonctionne

```bash
# Vérifier les services
sudo systemctl status mailpilot
sudo systemctl status mailpilot-celery

# Vérifier les logs
tail -f /var/log/mailpilot/mailpilot.log
tail -f /var/log/mailpilot/celery.log
journalctl -u mailpilot -f
journalctl -u mailpilot-celery -f

# Tester l'API
curl http://localhost:5000/api/health
```

### Vérifier Celery

```bash
# Vérifier les workers
celery -A celery_app inspect active

# Vérifier les tâches
celery -A celery_app inspect stats
```

## Dépannage

### Erreur de connexion SSH

- Vérifier que SSH est configuré : `ssh USER@SERVER` (valeurs dans `scripts/deploy.targets` ou passées en arguments).
- Vérifier les clés SSH : `ssh-copy-id USER@SERVER`

### Erreur de déploiement

- Vérifier les permissions : `ls -la /opt/mailpilot`
- Vérifier l'espace disque : `df -h`
- Vérifier les logs : `tail -f deploy.log`

### Erreur PostgreSQL

- Vérifier que PostgreSQL est démarré : `sudo systemctl status postgresql`
- Vérifier les identifiants dans `config.yaml`
- Tester la connexion : `psql -U mailpilot -d mailpilot -h localhost`

### 502 Bad Gateway ou service mailpilot en boucle (mot de passe BDD)

Après un SCP de `config.prod.yaml` sur le serveur, le mot de passe PostgreSQL dans la config est écrasé par le placeholder. Réinjecter le mot de passe depuis `/opt/mailpilot/.dbpass` :

- Sur le serveur, si `scripts/` est présent : `cd /opt/mailpilot && source venv/bin/activate && python scripts/update-config-dbpass.py && sudo systemctl restart mailpilot`
- Si `scripts/` est absent : copier `scripts/fix-dbpass-on-server.py` vers le serveur (ex. `/tmp/fix-dbpass.py`), puis sur le serveur : `cd /opt/mailpilot && source venv/bin/activate && python3 /tmp/fix-dbpass.py && sudo systemctl restart mailpilot`

Voir `docs/TROUBLESHOOTING.md` (section Problèmes en production).
