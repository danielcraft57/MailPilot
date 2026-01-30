# Installation MailPilot sur Windows

Guide d'installation spécifique pour Windows avec solutions aux problèmes courants.

## Installation rapide

### Option 1 : Sans lxml (recommandé pour Windows)

```powershell
# Créer l'environnement virtuel
python -m venv venv
.\venv\Scripts\activate

# Installer les dépendances (sans lxml)
pip install Flask Flask-SocketIO python-socketio celery redis SQLAlchemy PyYAML loguru beautifulsoup4 requests email-validator python-dotenv

# Ou utiliser requirements-windows.txt (lxml commenté)
pip install -r requirements-windows.txt
```

BeautifulSoup fonctionnera avec le parser HTML natif de Python (`html.parser`), qui est un peu plus lent mais fonctionne sans compilation.

### Option 2 : Avec lxml (nécessite Visual C++ Build Tools)

Si tu veux utiliser `lxml` pour de meilleures performances :

1. **Installer Visual C++ Build Tools** :
   - Télécharger depuis : https://visualstudio.microsoft.com/visual-cpp-build-tools/
   - Installer "C++ build tools" avec les composants Windows SDK

2. **Installer lxml** :
```powershell
pip install lxml
```

3. **Ou utiliser une version précompilée** :
```powershell
pip install --only-binary=lxml lxml
```

## Problèmes courants

### Erreur : Microsoft Visual C++ 14.0 required

**Cause :** `lxml` ou `gevent` nécessitent une compilation C/C++.

**Solutions :**

1. **Ne pas installer lxml** (recommandé) :
   - BeautifulSoup fonctionne sans lxml
   - Utiliser `html.parser` natif

2. **Installer Visual C++ Build Tools** :
   - Télécharger : https://visualstudio.microsoft.com/visual-cpp-build-tools/
   - Installer les composants nécessaires

3. **Utiliser des wheels précompilés** :
```powershell
pip install --only-binary=:all: lxml
```

### Erreur : gevent compilation failed

**Cause :** `gevent` nécessite une compilation Cython complexe.

**Solution :** `gevent` n'est **pas nécessaire** sur Windows. Flask-SocketIO fonctionne en mode `threading` sans gevent.

### Erreur : email-validator yanked

**Cause :** La version 2.1.0 a été retirée de PyPI.

**Solution :** Utiliser une version plus récente :
```powershell
pip install "email-validator>=2.2.0"
```

## Configuration WSL pour OSINT

Si tu veux utiliser les outils OSINT via WSL :

1. **Vérifier WSL** :
```powershell
wsl --list
```

2. **Configurer dans config/config.dev.yaml** :
```yaml
osint:
  use_wsl: true
  wsl_distro: kali-linux  # Nom de ta distribution
  wsl_user: ""  # Utilisateur WSL (vide = par défaut)
```

3. **Installer les outils dans WSL** :
```bash
wsl -d kali-linux
sudo apt-get update
sudo apt-get install -y theharvester
pipx install sherlock maigret holehe
```

## Installation complète étape par étape

### 1. Prérequis

- Python 3.9+ (vérifier : `python --version`)
- Git (optionnel, pour cloner le repo)

### 2. Créer l'environnement virtuel

```powershell
cd mailpilot
python -m venv venv
.\venv\Scripts\activate
```

### 3. Mettre à jour pip

```powershell
python -m pip install --upgrade pip setuptools wheel
```

### 4. Installer les dépendances

**Sans lxml (recommandé)** :
```powershell
pip install Flask Flask-SocketIO python-socketio celery redis SQLAlchemy PyYAML loguru beautifulsoup4 requests email-validator python-dotenv
```

**Ou avec requirements-windows.txt** :
```powershell
pip install -r requirements-windows.txt
```

### 5. Configurer l'application

```powershell
# Copier la configuration dev
copy config\config.dev.yaml config\config.yaml

# Éditer avec tes identifiants
notepad config\config.yaml
```

### 6. Initialiser la base de données

```powershell
python -c "from app.models.email import Base; from app.models.response import Base as ResponseBase; from sqlalchemy import create_engine; import yaml; config = yaml.safe_load(open('config/config.yaml')); engine = create_engine(config['database']['url']); Base.metadata.create_all(engine); ResponseBase.metadata.create_all(engine)"
```

### 7. Démarrer Redis

**Option 1 : Via WSL** :
```powershell
wsl redis-server
```

**Option 2 : Via Docker** :
```powershell
docker run -d -p 6379:6379 redis
```

**Option 3 : Windows natif** :
- Télécharger Redis pour Windows
- Ou utiliser Memurai (compatible Redis)

### 8. Démarrer Celery

```powershell
.\scripts\start-celery.ps1
```

### 9. Démarrer l'application

```powershell
python app.py
```

## Vérification

### Tester l'installation

```powershell
# Vérifier Python
python --version

# Vérifier les dépendances
pip list

# Vérifier Redis
redis-cli ping
# Doit répondre : PONG

# Tester l'application
curl http://localhost:5000/api/health
```

### Tester BeautifulSoup sans lxml

```powershell
python -c "from bs4 import BeautifulSoup; soup = BeautifulSoup('<html><body>Test</body></html>', 'html.parser'); print('OK' if soup else 'FAIL')"
```

## Performance

### Avec html.parser (sans lxml)

- ✅ Fonctionne sans compilation
- ✅ Pas de dépendances externes
- ⚠️ Un peu plus lent pour les gros fichiers HTML

### Avec lxml

- ✅ Plus rapide
- ✅ Meilleure gestion des HTML malformés
- ❌ Nécessite Visual C++ Build Tools sur Windows

**Recommandation :** Commencer sans lxml, l'installer plus tard si nécessaire.

## Dépannage

### Problème : ModuleNotFoundError

```powershell
# Réinstaller toutes les dépendances
pip install --force-reinstall -r requirements-windows.txt
```

### Problème : Redis ne démarre pas

```powershell
# Vérifier que Redis est installé
where redis-server

# Ou utiliser Docker
docker run -d -p 6379:6379 --name redis redis
```

### Problème : Port déjà utilisé

```powershell
# Changer le port dans config.yaml
app:
  port: 5001  # Au lieu de 5000
```

## Support

Si tu rencontres d'autres problèmes :

1. Vérifier les logs : `logs\mailpilot-dev.log`
2. Consulter [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
3. Vérifier la version de Python : doit être 3.9+
