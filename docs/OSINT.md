# Enrichissement OSINT

## Vue d'ensemble

MailPilot intègre un système d'enrichissement OSINT (Open Source Intelligence) qui collecte des informations publiques sur les expéditeurs d'emails. L'enrichissement OSINT est **automatiquement optimisé** : il n'est lancé que pour les humains (pas pour les robots), grâce à la classification préalable.

## Outils OSINT intégrés

### 1. theHarvester

Recherche d'informations sur le domaine de l'expéditeur.

**Utilisation :**
- Recherche par domaine (extrait de l'adresse email)
- Recherche optionnelle par display_name (si disponible)

**Résultats :**
- Emails trouvés sur le domaine
- Hôtes/IPs associés au domaine

### 2. Sherlock

Recherche de profils sociaux par username.

**Utilisation :**
- Username extrait de l'adresse email (partie avant @)
- Recherche sur plusieurs centaines de plateformes

**Résultats :**
- Profils sociaux trouvés avec URLs (Twitter, GitHub, LinkedIn, etc.)

### 3. Maigret

Recherche de profils sociaux alternatifs.

**Utilisation :**
- **Double recherche** : une sur le username ET une sur le display_name (si disponible)
- Recherche sur plusieurs centaines de plateformes

**Résultats :**
- Profils sociaux trouvés avec URLs et métadonnées (followers, bio, etc.)

**Note :** Maigret utilise le display_name pour améliorer les résultats, ce qui permet de trouver des profils même si le username ne correspond pas exactement.

### 4. Holehe

Vérification de fuites de données (data breaches).

**Utilisation :**
- Adresse email complète
- Vérification sur 121+ services

**Résultats :**
- Services où l'email est utilisé (`[+] Email used`)
- Services où l'email n'est pas utilisé (`[-] Email not used`)
- Services avec rate limit (`[x] Rate limit`)

### 5. Socialscan

Vérification de disponibilité sur réseaux sociaux majeurs.

**Utilisation :**
- Username ET adresse email
- Vérification sur GitHub, Instagram, Reddit, Tumblr, Twitter, etc.

**Résultats :**
- Statut de disponibilité (Available, Taken/Reserved, Invalid, Error)
- URLs des profils trouvés

## Architecture

### Modèle de données

L'enrichissement OSINT est stocké dans la table `osint_enrichments` liée à `Identity` (relation 1-1) :

```python
class OsintEnrichment(Base):
    identity_id = Column(Integer, ForeignKey('identities.id', ondelete='CASCADE'), unique=True)
    status = Column(String(20), default='pending')  # 'pending' | 'running' | 'done' | 'error'
    data = Column(JSON)  # Résultats OSINT
    last_error = Column(Text)
```

**Important :** L'OSINT est stocké sur **Identity** (adresse email), pas sur Email. Cela permet de réutiliser les résultats entre plusieurs emails de la même personne.

### Service OSINT

Le service `OSINTService` utilise les outils installés sur node15.lan :

```python
class OSINTService:
    def enrich_email_sender(self, email_address: str, sender_name: Optional[str] = None):
        # Utilise email + display_name pour meilleurs résultats
        # Lance les outils OSINT (theharvester, sherlock, maigret, holehe, socialscan)
        # Retourne un dictionnaire avec social_profiles, breach_data, etc.
```

### Utilisation du display_name

Les outils OSINT utilisent maintenant l'email **ET** le display_name pour améliorer les résultats :

- **Sherlock** : Recherche sur le username (extrait de l'email)
- **Maigret** : Recherche sur le username ET sur le display_name (double recherche)
- **TheHarvester** : Recherche optionnelle sur le display_name comme terme de recherche
- **Holehe** : Utilise uniquement l'email (pas de display_name nécessaire)
- **Socialscan** : Utilise username ET email

**Exemple :**
- Email : `loic5488@gmail.com`
- Display name : `Loïc Daniel`
- Maigret cherchera sur `loic5488` ET sur `Loïc Daniel` → Plus de résultats !

### Tâche Celery

L'enrichissement OSINT est effectué en tâche Celery (`enrich_identity_osint_task`) :

```python
@celery.task
def enrich_identity_osint_task(identity_id: int):
    # 1. Vérifie si OSINT déjà fait (lock atomique)
    # 2. Lance les outils OSINT avec email + display_name
    # 3. Stocke les résultats dans OsintEnrichment.data
```

**Verrou atomique :** Utilise `OsintEnrichment.status` pour éviter les analyses en double :
- `pending` → `running` → `done` (ou `error`)
- Si déjà `running` ou `done`, skip

## Flux de traitement

### Ordre d'exécution

1. **Email reçu** → Email sauvegardé en base
2. **Classification lancée** → `classify_conversation_task`
3. **Classification terminée** :
   - Si `sender_type == 'robot'` → **OSINT ignoré** (log + skip)
   - Si `sender_type == 'human'` → **OSINT lancé automatiquement**

### Lancement automatique

OSINT est lancé automatiquement par `classify_conversation_task` si ce n'est pas un robot :

```python
if classification.sender_type == 'robot':
    logger.info("Conversation classifiée comme robot, OSINT ignoré")
else:
    # C'est un humain, on peut lancer OSINT
    enrich_identity_osint_task.delay(first_email.sender_identity_id)
```

## Installation des outils

### Sur node15.lan (Raspbian Trixie)

Les outils OSINT sont installés dans un venv Python pour éviter les problèmes PEP 668 :

```bash
# Créer le venv
python3 -m venv /home/pi/osint-venv

# Installer les outils
/home/pi/osint-venv/bin/pip install --upgrade pip
/home/pi/osint-venv/bin/pip install sherlock-project maigret holehe socialscan

# TheHarvester peut être installé via apt ou pip
sudo apt-get install theharvester
# ou
/home/pi/osint-venv/bin/pip install theHarvester
```

**Configuration MailPilot :**
```yaml
osint:
  enabled: true
  use_wsl: false
  tools_path: /home/pi/osint-venv/bin  # Chemin vers les binaires du venv
  timeout: 45
```

### Sur WSL (Kali Linux) - Développement

Pour le développement sur Windows avec WSL :

```powershell
# Exécuter le script d'installation
.\scripts\setup-osint-wsl.ps1
```

**Configuration MailPilot :**
```yaml
osint:
  enabled: true
  use_wsl: true
  wsl_distro: kali-linux
  tools_path: /usr/local/bin
  timeout: 45
```

## Résultats OSINT

### Structure des données

Les résultats OSINT sont stockés dans `OsintEnrichment.data` :

```json
{
  "email": "loic5488@gmail.com",
  "name": "Loïc Daniel",
  "sources": ["sherlock", "maigret", "holehe", "socialscan"],
  "social_profiles": {
    "Twitter": "https://twitter.com/loic5488",
    "GitHub": "https://github.com/loic5488",
    "YouTube": "https://www.youtube.com/@loic5488",
    "Freelancer": "https://www.freelancer.com/u/loic5488"
  },
  "breach_data": {
    "breaches": [
      {
        "service": "amazon.com",
        "status": "Email used"
      },
      {
        "service": "twitter.com",
        "status": "Email used"
      }
    ]
  },
  "domain_info": {
    "emails_found": [],
    "hosts_found": []
  }
}
```

### Affichage dans l'interface

Les résultats OSINT sont affichés dans un bandeau au-dessus du corps de l'email :

```
┌─────────────────────────────────────┐
│ 🔒 Profil OSINT         3 source(s) │
│ 7 profils trouvés · 2 services     │
│ compromis                           │
└─────────────────────────────────────┘
```

## Optimisation

### Pourquoi cette optimisation ?

L'enrichissement OSINT prend du temps et des ressources :
- Appels à plusieurs outils externes (5 outils différents)
- Timeouts configurables (par défaut 45 secondes par outil)
- Utilisation de ressources système (WSL ou node15.lan)

Pour les robots (notifications automatiques, newsletters, erreurs système), l'enrichissement OSINT est **inutile** car :
- Pas de profil social à trouver
- Pas d'identité réelle à enrichir
- Pas de contexte utile pour la réponse

### Résultat

- **Robots** : Classification rapide, OSINT ignoré → **Gain de temps et ressources**
- **Humains** : Classification rapide, OSINT lancé automatiquement → Enrichissement complet

### Cache et réutilisation

- **OSINT par identité** : Les résultats sont stockés sur `Identity`, pas sur `Email`
- **Réutilisable** : Si plusieurs emails viennent de la même personne, OSINT n'est fait qu'une fois
- **Verrou atomique** : Prévention des analyses en double via `OsintEnrichment.status`

## Timeouts

Les timeouts sont configurables dans `config.yaml` :

```yaml
osint:
  timeout: 45  # Timeout global (secondes)
  tools_check_timeout: 10  # Timeout pour vérifier la disponibilité des outils
```

**Timeouts spécifiques :**
- **Sherlock** : `timeout * 2` ou `timeout + 30` (peut être long)
- **Maigret** : `timeout * 2` ou `timeout + 30` (peut être long)
- **TheHarvester** : `timeout * 2` ou `timeout + 30`
- **Holehe** : `timeout` (généralement rapide)
- **Socialscan** : `timeout` (généralement rapide)

## Gestion des erreurs

### Erreurs courantes

- **Timeout** : Outil trop lent → Log warning, continue avec les autres outils
- **Outil non disponible** : Outil non installé ou chemin incorrect → Log debug, skip cet outil
- **Erreur d'encodage** : Caractères spéciaux dans la sortie → Gestion avec `errors='ignore'`
- **Rate limit** : Trop de requêtes → Log warning, résultats partiels

### Logs

Les erreurs sont loggées mais n'interrompent pas le processus :

```
WARNING: sherlock timeout pour loic5488
WARNING: maigret timeout pour loic5488
INFO: Enrichissement OSINT terminé pour loic5488@gmail.com (2 sources)
```

## Tests

### Tester manuellement sur node15.lan

```bash
# Sherlock
/home/pi/osint-venv/bin/sherlock loic5488 --no-color

# Maigret
/home/pi/osint-venv/bin/maigret loic5488 --no-progressbar
/home/pi/osint-venv/bin/maigret "Loïc Daniel" --no-progressbar

# Holehe
/home/pi/osint-venv/bin/holehe loic5488@gmail.com

# Socialscan
/home/pi/osint-venv/bin/socialscan loic5488 loic5488@gmail.com --show-urls
```

### Script de test

Un script de test est disponible : `scripts/test-osint-node15.sh`

```bash
chmod +x scripts/test-osint-node15.sh
./scripts/test-osint-node15.sh
```

## Configuration

### Exemple de configuration complète

```yaml
osint:
  enabled: true
  use_wsl: false  # false pour node15.lan, true pour WSL
  wsl_distro: kali-linux  # Si use_wsl: true
  wsl_user: ""  # Utilisateur WSL (vide = défaut)
  tools_path: /home/pi/osint-venv/bin  # Chemin vers les binaires
  tools_check_timeout: 10  # Timeout pour vérifier la disponibilité
  timeout: 45  # Timeout global pour les outils
  tools:
    - theharvester
    - sherlock
    - maigret
    - holehe
    - socialscan
```

## Performance

- **Traitement parallèle** : Les outils OSINT sont lancés séquentiellement mais la tâche Celery est parallèle
- **Cache global** : Disponibilité des outils mise en cache pour éviter les vérifications répétées
- **Optimisation classification** : OSINT non lancé pour les robots → Économie de temps et ressources
- **Réutilisation** : OSINT stocké sur Identity → Réutilisable entre emails

## Améliorations futures

- Parallélisation des outils OSINT (lancer plusieurs outils en même temps)
- Cache des résultats OSINT avec TTL
- Intégration d'autres outils OSINT (Snusbase, etc.)
- Analyse des résultats OSINT pour détecter des patterns (influenceur, développeur, etc.)
- Export des résultats OSINT en format structuré (JSON, CSV)
