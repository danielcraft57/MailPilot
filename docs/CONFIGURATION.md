# Guide de configuration MailPilot

## Fichier de configuration

Le fichier principal de configuration est `config/config.yaml`. Copier `config/config.example.yaml` vers `config/config.yaml` et adapter les valeurs.

## Sections de configuration

### Mail (IMAP/SMTP)

Configuration de la connexion au serveur mail sur node12.lan :

```yaml
mail:
  imap_host: node12.lan
  imap_port: 993
  imap_ssl: true
  smtp_host: node12.lan
  smtp_port: 587
  smtp_tls: true
  username: contact@danielcraft.fr
  password: "ton_mot_de_passe"
  inbox_folder: INBOX
  sent_folder: Sent
  processed_folder: Processed
```

**Paramètres importants :**
- `username` : Adresse email complète
- `password` : Mot de passe de la boîte mail
- `imap_ssl` : Utiliser SSL pour IMAP (recommandé)
- `smtp_tls` : Utiliser TLS pour SMTP (recommandé)

### Ollama

Configuration de la connexion à Ollama sur node15.lan :

```yaml
ollama:
  base_url: http://node15.lan:11434
  model: gemma-2b-chat
  timeout: 60
  max_tokens: 1000
  temperature: 0.7
```

**Modèles disponibles :**
- `gemma-2b-chat` : Modèle rapide, recommandé
- `llama2` : Modèle plus puissant mais plus lent
- `mistral` : Alternative performante

**Paramètres :**
- `temperature` : Créativité (0.0 = factuel, 1.0 = créatif)
- `max_tokens` : Longueur maximale de la réponse
- `timeout` : Timeout en secondes pour les requêtes

### OSINT

Configuration des outils OSINT :

```yaml
osint:
  enabled: true
  tools_path: /usr/local/bin
  tools:
    - theharvester
    - sherlock
    - maigret
    - holehe
    - socialscan
  timeout: 30
```

**Paramètres :**
- `enabled` : Activer/désactiver l'enrichissement OSINT
- `tools_path` : Chemin vers les outils OSINT
- `timeout` : Timeout en secondes pour chaque outil

### Danielcraft Content

Configuration pour utiliser le contenu de danielcraft.fr :

```yaml
danielcraft:
  enabled: true
  base_url: https://danielcraft.fr
  pages:
    - index
    - processus
  sections:
    - services
    - portfolio
    - about
  timeout: 10
  cache_ttl: 3600
```

**Paramètres :**
- `base_url` : URL de base du site danielcraft.fr
- `timeout` : Timeout pour les requêtes HTTP
- `cache_ttl` : Durée de vie du cache en secondes
- `pages` : Pages HTML à utiliser comme contexte
- `sections` : Sections à extraire de chaque page

### Templates

Configuration des templates d'emails :

```yaml
templates:
  default_template: commercial_response
  templates_path: app/email_templates
  available:
    - commercial_response
    - devis_request
    - follow_up
    - thank_you
```

**Templates disponibles :**
- `commercial_response` : Réponse commerciale générique
- `devis_request` : Réponse pour demande de devis
- `follow_up` : Suivi de conversation
- `thank_you` : Remerciement

### Application

Configuration de l'application Flask :

```yaml
app:
  host: 0.0.0.0
  port: 5000
  debug: false
  secret_key: ""  # Générer avec: python -c "import secrets; print(secrets.token_hex(16))"
  restrict_to_local_network: true  # En prod : accès réservé au réseau 192.168.x.x ; les autres voient la page "Accès restreint"
  tracking_base_url: "https://mailpilot.danielcraft.fr"
```

**Restriction réseau local :** Si `restrict_to_local_network: true`, seules les IP du réseau 192.168.0.0/16 et localhost (127.0.0.0/8) peuvent accéder à l'application. Les autres reçoivent une page "Accès restreint" (HTTP 403). En dev, laisser à `false`.

**Tracking des emails :** `tracking_base_url` doit pointer vers l'URL publique de l'instance (ex. domaine derrière Nginx). C'est cette URL qui est utilisée pour générer les liens `/track/pixel/...` et `/track/click/...` injectés dans les emails (réponses et nouveaux messages). En dev, utiliser typiquement `http://localhost:5000`.

**Génération de secret_key :**
```bash
python -c "import secrets; print(secrets.token_hex(16))"
```

### Celery

Configuration de Celery pour les tâches asynchrones :

```yaml
celery:
  broker_url: redis://localhost:6379/0
  result_backend: redis://localhost:6379/0
  task_serializer: json
  result_serializer: json
  accept_content: ["json"]
  timezone: Europe/Paris
  enable_utc: true
```

**Paramètres :**
- `broker_url` : URL Redis pour le broker
- `result_backend` : URL Redis pour les résultats
- `timezone` : Fuseau horaire pour les tâches (recommandé : Europe/Paris)

**Fuseau horaire application :** Les dates créées par l'application (réponses envoyées, conversations, etc.) utilisent Europe/Paris via `app.utils.datetime_utils.now_paris()`, afin que l'affichage côté client soit cohérent (heure de Paris).

### Base de données

Configuration de la base de données :

```yaml
database:
  url: sqlite:///mailpilot.db
```

**Pour PostgreSQL en production :**
```yaml
database:
  url: postgresql://user:password@localhost/mailpilot
```

### Logging

Configuration des logs :

```yaml
logging:
  level: INFO
  file: logs/mailpilot.log
  max_bytes: 10485760  # 10MB
  backup_count: 5
```

**Niveaux disponibles :**
- `DEBUG` : Détails (par email, par conversation, connexions WebSocket, etc.)
- `INFO` : Démarrage, monitoring, erreurs (recommandé pour éviter le bruit)
- `WARNING` : Avertissements uniquement
- `ERROR` : Erreurs uniquement

### Règles de traitement

Configuration des règles de traitement automatique :

```yaml
rules:
  auto_reply:
    enabled: true
    domains:
      - danielcraft.fr
    subject_patterns:
      - ".*devis.*"
      - ".*contact.*"
      - ".*projet.*"
    ignore_senders:
      - noreply@
      - no-reply@
  reply_delay: 60
  max_auto_replies_per_thread: 3
```

**Paramètres :**
- `enabled` : Activer les réponses automatiques
- `domains` : Domaines à traiter automatiquement
- `subject_patterns` : Patterns regex pour les sujets
- `ignore_senders` : Expéditeurs à ignorer
- `reply_delay` : Délai avant réponse (secondes)
- `max_auto_replies_per_thread` : Nombre max de réponses par thread

## Variables d'environnement (optionnel)

Au lieu de mettre les mots de passe dans `config.yaml`, tu peux utiliser des variables d'environnement :

```bash
export MAILPILOT_MAIL_PASSWORD="ton_mot_de_passe"
export MAILPILOT_SECRET_KEY="ta_secret_key"
```

Et modifier le code pour les lire depuis `os.getenv()`.

## Validation de la configuration

Pour valider la configuration :

```bash
python -c "import yaml; yaml.safe_load(open('config/config.yaml'))"
```

## Sécurité

⚠️ **Important :**
- Ne jamais commiter `config/config.yaml` (déjà dans `.gitignore`)
- Utiliser des mots de passe forts
- Limiter l'accès au fichier de configuration : `chmod 600 config/config.yaml`
- En production, utiliser des variables d'environnement ou un gestionnaire de secrets
