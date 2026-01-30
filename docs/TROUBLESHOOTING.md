# Dépannage MailPilot

## Problèmes d'installation

### Erreur de compilation gevent sur Windows

**Symptôme :**
```
error: subprocess-exited-with-error
× Getting requirements to build wheel did not run successfully.
Cython.Compiler.Errors.CompileError: src/gevent/libev/corecext.pyx
```

**Solution :**

`gevent` n'est pas nécessaire sur Windows. Flask-SocketIO fonctionne en mode `threading` sans gevent.

1. Utiliser `requirements-windows.txt` :
```powershell
pip install -r requirements-windows.txt
```

2. Ou installer sans gevent :
```powershell
pip install Flask Flask-SocketIO python-socketio celery redis SQLAlchemy PyYAML loguru beautifulsoup4 lxml requests email-validator python-dotenv
```

### Erreur lxml sur Windows

**Symptôme :**
```
error: Microsoft Visual C++ 14.0 or greater is required
```

**Solution :**

Installer les outils de build Visual C++ ou utiliser une version précompilée :

```powershell
# Option 1 : Installer Visual C++ Build Tools
# Télécharger depuis : https://visualstudio.microsoft.com/visual-cpp-build-tools/

# Option 2 : Utiliser une version précompilée
pip install --only-binary=lxml lxml
```

### Erreur PyYAML sur Windows

**Symptôme :**
```
error: Microsoft Visual C++ 14.0 or greater is required
```

**Solution :**

```powershell
pip install --upgrade pip setuptools wheel
pip install PyYAML
```

## Problèmes de connexion

### Erreur de connexion IMAP

**Symptôme :**
```
[ERROR] Erreur connexion IMAP: [Errno 11001] getaddrinfo failed
```

**Solutions :**

1. Vérifier que node12.lan est accessible :
```powershell
ping node12.lan
```

2. Vérifier les identifiants dans `config/config.yaml`

3. Vérifier le port IMAP (993 pour SSL)

### Erreur de connexion Ollama

**Symptôme :**
```
[ERROR] Erreur lors de la requête Ollama: Connection refused
```

**Solutions :**

1. Vérifier que Ollama tourne sur node15.lan:11434 :
```powershell
curl http://node15.lan:11434/api/tags
```

2. Vérifier la configuration dans `config/config.yaml` :
```yaml
ollama:
  base_url: http://node15.lan:11434
```

### Erreur Redis

**Symptôme :**
```
[ERROR] Error 111 connecting to localhost:6379. Connection refused.
```

**Solutions :**

1. Démarrer Redis via WSL :
```powershell
wsl redis-server
```

2. Ou utiliser Docker :
```powershell
docker run -d -p 6379:6379 redis
```

3. Vérifier que Redis répond :
```powershell
redis-cli ping
# Doit répondre : PONG
```

## Problèmes OSINT

### Outils OSINT non trouvés (WSL)

**Symptôme :**
```
[WARNING] Outil theharvester non disponible
```

**Solutions :**

1. Vérifier que WSL est installé :
```powershell
wsl --list
```

2. Vérifier la distribution dans `config/config.yaml` :
```yaml
osint:
  use_wsl: true
  wsl_distro: kali-linux  # Nom exact de ta distribution
```

3. Installer les outils dans WSL :
```bash
wsl -d kali-linux
sudo apt-get update
sudo apt-get install -y theharvester
pipx install sherlock maigret holehe
```

### Erreur d'exécution OSINT via WSL

**Symptôme :**
```
[ERROR] Erreur lors de l'exécution de theharvester via WSL
```

**Solutions :**

1. Vérifier les permissions WSL :
```powershell
wsl -d kali-linux whoami
```

2. Tester manuellement :
```powershell
wsl -d kali-linux which theharvester
```

3. Désactiver WSL si nécessaire :
```yaml
osint:
  use_wsl: false
```

## Problèmes de base de données

### Erreur SQLite

**Symptôme :**
```
[ERROR] (sqlite3.OperationalError) unable to open database file
```

**Solutions :**

1. Vérifier les permissions du répertoire
2. Vérifier le chemin dans `config/config.yaml` :
```yaml
database:
  url: sqlite:///mailpilot-dev.db  # Chemin relatif
```

### Erreur PostgreSQL

**Symptôme :**
```
[ERROR] (psycopg2.OperationalError) connection to server failed
```

**Solutions :**

1. Vérifier que PostgreSQL est démarré :
```bash
sudo systemctl status postgresql
```

2. Vérifier les identifiants dans `config/config.yaml`

3. Tester la connexion :
```bash
psql -U mailpilot -d mailpilot -h localhost
```

## Problèmes Celery

### Worker Celery ne démarre pas

**Symptôme :**
```
[ERROR] No module named 'celery_app'
```

**Solutions :**

1. Vérifier que tu es dans le bon répertoire
2. Vérifier que l'environnement virtuel est activé
3. Vérifier que celery_app.py existe

### Tâches Celery en attente

**Symptôme :**
Les tâches restent en état PENDING

**Solutions :**

1. Vérifier que le worker Celery est démarré
2. Vérifier Redis :
```powershell
redis-cli ping
```

3. Vérifier les logs Celery pour les erreurs

## Problèmes WebSocket

### Connexion WebSocket échoue

**Symptôme :**
```
WebSocket connection failed
```

**Solutions :**

1. Vérifier que Flask-SocketIO est bien installé
2. Vérifier que le mode async est correct dans `app.py` :
```python
socketio = SocketIO(app, async_mode='threading')
```

3. Vérifier les CORS si nécessaire

## Problèmes de déploiement

### Erreur SSH lors du déploiement

**Symptôme :**
```
Permission denied (publickey)
```

**Solutions :**

1. Configurer les clés SSH :
```powershell
ssh-copy-id pi@node15.lan
```

2. Tester la connexion :
```powershell
ssh pi@node15.lan
```

### Erreur de permissions sur le serveur

**Symptôme :**
```
Permission denied: /opt/mailpilot
```

**Solutions :**

1. Vérifier les permissions :
```bash
sudo chown -R pi:pi /opt/mailpilot
```

2. Vérifier les permissions d'écriture pour les logs

## Logs et débogage

### Activer les logs détaillés

Dans `config/config.yaml` :
```yaml
logging:
  level: DEBUG  # Au lieu de INFO
```

### Vérifier les logs

**Windows :**
```powershell
Get-Content logs\mailpilot-dev.log -Tail 50 -Wait
```

**Linux :**
```bash
tail -f logs/mailpilot.log
```

### Logs Celery

```bash
celery -A celery_app worker --loglevel=debug
```

## Support

Si le problème persiste :

1. Vérifier la version de Python : `python --version` (doit être 3.9+)
2. Vérifier les dépendances : `pip list`
3. Consulter les logs détaillés
4. Vérifier la configuration dans `config/config.yaml`
