# Configuration Redis pour MailPilot

MailPilot utilise Redis comme broker et backend pour Celery. Redis peut être configuré en local ou sur un serveur distant.

## Configuration

Dans `config/config.yaml` :

```yaml
celery:
  broker_url: redis://node13.lan:6379/4
  result_backend: redis://node13.lan:6379/4
```

### Format de l'URL Redis

```
redis://[host]:[port]/[database]
```

**Exemples :**
- `redis://localhost:6379/0` : Redis local, base 0
- `redis://node13.lan:6379/4` : Redis distant sur node13.lan, base 4
- `redis://127.0.0.1:6379/0` : Redis local (IP)

## Scénarios d'utilisation

### Redis local (développement)

**Configuration :**
```yaml
celery:
  broker_url: redis://localhost:6379/0
  result_backend: redis://localhost:6379/0
```

**Démarrage :**
- Via WSL : `wsl redis-server`
- Via Docker : `docker run -d -p 6379:6379 redis`
- Windows natif : Installer Redis pour Windows

### Redis distant (développement/production)

**Configuration :**
```yaml
celery:
  broker_url: redis://node13.lan:6379/4
  result_backend: redis://node13.lan:6379/4
```

**Avantages :**
- Redis partagé entre plusieurs instances
- Pas besoin de démarrer Redis localement
- Base de données séparée (DB 4) pour éviter les conflits

**Prérequis :**
- Accès réseau à node13.lan:6379
- Redis configuré pour accepter les connexions distantes
- Firewall ouvert si nécessaire

## Vérification de la connexion

### Test manuel

**Redis local :**
```powershell
redis-cli ping
# Doit répondre : PONG
```

**Redis distant :**
```powershell
# Test de connexion TCP
Test-NetConnection node13.lan -Port 6379

# Ou avec redis-cli si configuré
redis-cli -h node13.lan -p 6379 -n 4 ping
```

### Test depuis Python

```python
import redis
r = redis.Redis(host='node13.lan', port=6379, db=4)
r.ping()  # Doit retourner True
```

## Configuration Redis pour connexions distantes

Si Redis est sur un serveur distant (node13.lan), il doit être configuré pour accepter les connexions :

**Fichier `/etc/redis/redis.conf` :**
```conf
# Écouter sur toutes les interfaces
bind 0.0.0.0

# Ou spécifiquement sur l'interface réseau
# bind 192.168.1.13

# Port
port 6379

# Protection par mot de passe (optionnel mais recommandé)
requirepass ton_mot_de_passe
```

**Si mot de passe configuré :**
```yaml
celery:
  broker_url: redis://:password@node13.lan:6379/4
  result_backend: redis://:password@node13.lan:6379/4
```

## Bases de données Redis

Redis utilise des bases de données numérotées (0-15 par défaut). Il est recommandé d'utiliser des bases différentes pour différents environnements :

- **DB 0** : Production principale
- **DB 1** : Production secondaire
- **DB 4** : Développement (comme dans config.dev.yaml)
- **DB 15** : Tests

## Dépannage

### Erreur : Connection refused

**Cause :** Redis n'est pas accessible sur le serveur distant.

**Solutions :**
1. Vérifier que Redis tourne : `ssh node13.lan "systemctl status redis"`
2. Vérifier le bind dans redis.conf
3. Vérifier le firewall : `sudo ufw allow 6379/tcp`
4. Tester la connexion : `telnet node13.lan 6379`

### Erreur : NOAUTH Authentication required

**Cause :** Redis nécessite un mot de passe.

**Solution :** Ajouter le mot de passe dans l'URL :
```yaml
broker_url: redis://:password@node13.lan:6379/4
```

### Erreur : MOVED

**Cause :** Redis Cluster activé (non supporté par Celery par défaut).

**Solution :** Utiliser Redis standalone, pas Redis Cluster.

## Performance

### Redis local vs distant

**Local :**
- ✅ Latence minimale
- ✅ Pas de dépendance réseau
- ❌ Ressources partagées avec la machine locale

**Distant :**
- ✅ Ressources dédiées
- ✅ Partageable entre plusieurs instances
- ⚠️ Latence réseau (généralement négligeable sur LAN)
- ⚠️ Dépendance réseau

Pour le développement, Redis local est généralement suffisant. Pour la production ou le développement partagé, Redis distant est recommandé.
