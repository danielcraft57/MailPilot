# Configuration des environnements MailPilot

MailPilot supporte deux environnements : **développement** et **production**, avec des configurations adaptées à chaque contexte.

## Environnements disponibles

### Développement (dev)

- **Fichier de config** : `config/config.dev.yaml`
- **Base de données** : SQLite (`mailpilot-dev.db`)
- **OSINT** : Via WSL (Windows) ou Linux natif
- **Debug** : Activé
- **Logs** : Niveau DEBUG
- **Host** : 127.0.0.1 (localhost uniquement)

### Production (prod)

- **Fichier de config** : `config/config.prod.yaml`
- **Base de données** : PostgreSQL
- **OSINT** : Linux natif (pas de WSL)
- **Debug** : Désactivé
- **Logs** : Niveau INFO
- **Host** : 0.0.0.0 (toutes les interfaces)

## Configuration de l'environnement

### Variable d'environnement

Définir la variable `MAILPILOT_ENV` pour choisir l'environnement :

```bash
# Windows PowerShell
$env:MAILPILOT_ENV = "dev"
python app.py

# Linux/Mac
export MAILPILOT_ENV=prod
python app.py
```

Par défaut, si la variable n'est pas définie, l'environnement **dev** est utilisé.

### Fichiers de configuration

Les fichiers de configuration sont :
- `config/config.dev.yaml` : Configuration développement
- `config/config.prod.yaml` : Configuration production
- `config/config.yaml` : Configuration active (copiée depuis dev ou prod)

## Base de données

### SQLite (Développement)

En développement, SQLite est utilisé par défaut :

```yaml
database:
  url: sqlite:///mailpilot-dev.db
```

**Avantages :**
- Simple à configurer
- Pas besoin de serveur séparé
- Parfait pour le développement local

**Limitations :**
- Pas adapté à la concurrence élevée
- Pas de transactions complexes

### PostgreSQL (Production)

En production, PostgreSQL est recommandé :

```yaml
database:
  url: postgresql://mailpilot:password@localhost:5432/mailpilot
```

**Configuration PostgreSQL :**

```bash
# Créer l'utilisateur
sudo -u postgres createuser -P mailpilot

# Créer la base de données
sudo -u postgres createdb -O mailpilot mailpilot

# Vérifier la connexion
psql -U mailpilot -d mailpilot -h localhost
```

**Avantages :**
- Performances élevées
- Support de la concurrence
- Transactions ACID
- Sauvegardes intégrées

## OSINT avec WSL (Développement Windows)

En développement sur Windows, les outils OSINT peuvent être exécutés via WSL.

### Configuration WSL

Dans `config/config.dev.yaml` :

```yaml
osint:
  enabled: true
  use_wsl: true
  wsl_distro: kali-linux  # Nom de ta distribution WSL
  wsl_user: ""  # Utilisateur WSL (vide = utilisateur par défaut)
  tools_path: /usr/local/bin
```

### Installation des outils OSINT dans WSL

1. Ouvrir WSL :
```bash
wsl -d kali-linux
```

2. Installer les outils (voir `prospectlab/scripts/linux/install_osint_tools_trixie.sh`) :
```bash
sudo apt-get update
sudo apt-get install -y theharvester dnsrecon
pipx install sherlock maigret holehe socialscan
```

3. Vérifier l'installation :
```bash
which theharvester
which sherlock
```

### Utilisation sans WSL

Si tu préfères utiliser les outils directement (Linux ou Windows natif), désactiver WSL :

```yaml
osint:
  use_wsl: false
  tools_path: /usr/local/bin  # Chemin Linux natif
```

## Migration SQLite → PostgreSQL

### 1. Exporter les données SQLite

```bash
sqlite3 mailpilot-dev.db .dump > backup.sql
```

### 2. Créer la base PostgreSQL

```bash
sudo -u postgres createdb -O mailpilot mailpilot
```

### 3. Importer les données

```bash
psql -U mailpilot -d mailpilot < backup.sql
```

### 4. Mettre à jour la configuration

Modifier `config/config.prod.yaml` :

```yaml
database:
  url: postgresql://mailpilot:password@localhost:5432/mailpilot
```

## Scripts de configuration

### Développement

```powershell
# Windows PowerShell
.\scripts\setup-dev.ps1
```

Ce script :
- Crée l'environnement virtuel
- Installe les dépendances
- Copie la configuration dev
- Initialise la base de données SQLite
- Vérifie WSL et Redis

### Production

Sur le serveur de production :

```bash
# Créer la configuration
cp config/config.prod.yaml config/config.yaml

# Éditer avec les identifiants réels
nano config/config.yaml

# Initialiser PostgreSQL
sudo -u postgres createuser -P mailpilot
sudo -u postgres createdb -O mailpilot mailpilot
```

## Vérification de l'environnement

Pour vérifier quel environnement est actif :

```python
import os
import yaml
from pathlib import Path

env = os.getenv('MAILPILOT_ENV', 'dev')
config_path = Path('config') / f'config.{env}.yaml'

with open(config_path, 'r') as f:
    config = yaml.safe_load(f)

print(f"Environnement: {config.get('environment', 'unknown')}")
print(f"Base de données: {config.get('database', {}).get('url', 'unknown')}")
print(f"Debug: {config.get('app', {}).get('debug', False)}")
```

## Bonnes pratiques

1. **Ne jamais commiter** `config/config.yaml` (déjà dans `.gitignore`)
2. **Utiliser des mots de passe forts** en production
3. **Limiter l'accès** au fichier de configuration : `chmod 600 config/config.yaml`
4. **Sauvegarder régulièrement** la base de données en production
5. **Tester en dev** avant de déployer en prod

## Dépannage

### Erreur "Environment not found"

Vérifier que le fichier `config/config.{env}.yaml` existe.

### Erreur de connexion PostgreSQL

- Vérifier que PostgreSQL est démarré : `sudo systemctl status postgresql`
- Vérifier les identifiants dans `config.yaml`
- Vérifier les permissions : `sudo -u postgres psql -c "\du"`

### Outils OSINT non trouvés (WSL)

- Vérifier que WSL est installé : `wsl --list`
- Vérifier le nom de la distribution dans `config.yaml`
- Tester manuellement : `wsl -d kali-linux which theharvester`
