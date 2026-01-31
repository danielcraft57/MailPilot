# Guide d'installation MailPilot

## Prérequis

### Système

- Python 3.9 ou supérieur
- Redis (pour Celery)
- Accès réseau à node12.lan (IMAP/SMTP)
- Accès réseau à node15.lan (Ollama)
- Outils OSINT installés (via install_osint_tools_trixie.sh)

### Serveurs

- **node12.lan** : Serveur mail avec IMAP/SMTP configurés
- **node15.lan** : Serveur avec Ollama et outils OSINT

## Installation

### 1. Cloner ou créer le projet

```bash
cd /opt
git clone <repository-url> mailpilot
# ou créer le répertoire manuellement
mkdir mailpilot
cd mailpilot
```

### 2. Créer l'environnement virtuel

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Installer les dépendances

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configuration

```bash
# Copier le fichier de configuration
cp config/config.example.yaml config/config.yaml

# Éditer la configuration
nano config/config.yaml
```

Configurer au minimum :
- **mail** : Identifiants IMAP/SMTP
- **ollama** : URL et modèle
- **danielcraft** : Configuration pour récupérer le contenu depuis danielcraft.fr

### 5. Initialiser la base de données

L'application crée automatiquement toutes les tables au démarrage (`Base.metadata.create_all` dans `app.py`). Il suffit de lancer une première fois avec le bon `config/config.yaml` (ou `config.prod.yaml` en prod).

Pour initialiser la BDD sans démarrer l'app (optionnel) :

```bash
python -c "
import yaml
from sqlalchemy import create_engine
from app.models.base import Base
from app.models import Email, Conversation, Contact, Response
config = yaml.safe_load(open('config/config.yaml'))
engine = create_engine(config['database']['url'])
Base.metadata.create_all(engine)
print('Tables creees.')
"
```

En production avec PostgreSQL : créer l'utilisateur et la base (voir [ENVIRONNEMENTS.md](ENVIRONNEMENTS.md)), puis lancer l'app une fois ; les tables sont créées au démarrage.

### 6. Vérifier les outils OSINT

```bash
# Vérifier que les outils sont disponibles
which theharvester
which sherlock
which maigret
which holehe
```

Si les outils ne sont pas dans le PATH, mettre à jour `config.yaml` avec le bon chemin dans `osint.tools_path`.

## Démarrage

### 1. Démarrer Redis

```bash
redis-server
```

### 2. Démarrer Celery Worker

Dans un terminal séparé :

```bash
cd /opt/mailpilot
source venv/bin/activate
celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4
```

### 3. Démarrer l'application Flask

Dans un autre terminal :

```bash
cd /opt/mailpilot
source venv/bin/activate
python app.py
```

L'application sera accessible sur `http://localhost:5000` (ou l'IP de node15.lan:5000).

## Vérification

### Tester la connexion IMAP

```bash
python -c "from app.services.mail_service import MailService; ms = MailService(); print('IMAP OK' if ms.connect_imap() else 'IMAP FAILED')"
```

### Tester Ollama

```bash
curl http://node15.lan:11434/api/tags
```

### Tester l'application

Ouvrir `http://node15.lan:5000` dans un navigateur.

## Service systemd (optionnel)

Créer `/etc/systemd/system/mailpilot.service` :

```ini
[Unit]
Description=MailPilot Email Assistant
After=network.target redis.service

[Service]
Type=simple
User=pi
WorkingDirectory=/opt/mailpilot
Environment="PATH=/opt/mailpilot/venv/bin"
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

## Dépannage

### Erreur de connexion IMAP

- Vérifier les identifiants dans `config.yaml`
- Vérifier que node12.lan est accessible
- Vérifier le port IMAP (993 pour SSL)

### Erreur Ollama

- Vérifier que Ollama tourne sur node15.lan:11434
- Vérifier le modèle configuré existe
- Vérifier les timeouts

### Erreur OSINT

- Vérifier que les outils sont installés
- Vérifier le chemin dans `config.yaml`
- Vérifier les permissions d'exécution

### Erreur base de données

- Vérifier les permissions sur le fichier DB
- Vérifier que SQLite est disponible
- Vérifier la configuration dans `config.yaml`

## Logs

Les logs sont dans `logs/mailpilot.log` (configurable dans `config.yaml`).

Voir les logs en temps réel :

```bash
tail -f logs/mailpilot.log
```
