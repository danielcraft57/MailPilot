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
.\scripts\deploy.ps1 [dev|prod] [serveur] [utilisateur] [chemin]
```

**Exemples :**
```powershell
# Déploiement en production sur node15.lan
.\scripts\deploy.ps1 prod node15.lan pi /opt/mailpilot

# Déploiement en dev
.\scripts\deploy.ps1 dev
```

**Actions :**
- Prépare les fichiers de déploiement
- Crée une archive
- Déploie sur le serveur distant
- Configure l'environnement virtuel
- Installe les dépendances
- Initialise la base de données

#### `deploy.sh` (Linux/Mac Bash)

Version Bash du script de déploiement.

**Usage :**
```bash
./scripts/deploy.sh [dev|prod] [serveur] [utilisateur] [chemin]
```

**Exemples :**
```bash
# Déploiement en production
./scripts/deploy.sh prod node15.lan pi /opt/mailpilot

# Déploiement en dev
./scripts/deploy.sh dev
```

## Configuration avant déploiement

### 1. Configurer les identifiants

Éditer `config/config.prod.yaml` avec les identifiants réels :
- Mot de passe email
- Secret key
- Identifiants PostgreSQL

### 2. Préparer le serveur

Sur le serveur de production :

```bash
# Créer le répertoire
sudo mkdir -p /opt/mailpilot
sudo chown pi:pi /opt/mailpilot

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
User=pi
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
User=pi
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
journalctl -u mailpilot -f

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

- Vérifier que SSH est configuré : `ssh pi@node15.lan`
- Vérifier les clés SSH : `ssh-copy-id pi@node15.lan`

### Erreur de déploiement

- Vérifier les permissions : `ls -la /opt/mailpilot`
- Vérifier l'espace disque : `df -h`
- Vérifier les logs : `tail -f deploy.log`

### Erreur PostgreSQL

- Vérifier que PostgreSQL est démarré : `sudo systemctl status postgresql`
- Vérifier les identifiants dans `config.yaml`
- Tester la connexion : `psql -U mailpilot -d mailpilot -h localhost`
