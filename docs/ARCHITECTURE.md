# Architecture MailPilot

## Vue d'ensemble

MailPilot est un système de gestion et réponse automatique aux emails avec IA, enrichissement OSINT et contexte marketing commercial.

## Architecture générale

```
┌─────────────────┐
│  node12.lan     │
│  (Serveur Mail) │
└────────┬────────┘
         │ IMAP IDLE
         ↓
┌─────────────────┐
│  MailPilot      │
│  (node15.lan)   │
└────────┬────────┘
         │
         ├──→ Enrichissement OSINT (theharvester, sherlock, etc.)
         ├──→ Génération réponse (Ollama node15.lan:11434)
         ├──→ Application template marketing
         └──→ Envoi réponse (SMTP node12.lan)
```

## Composants principaux

### 1. Service Mail (mail_service.py)

Gère la connexion IMAP/SMTP avec node12.lan :
- Lecture des emails via IMAP
- Envoi des réponses via SMTP
- Parsing des emails (sujet, corps, headers, threading)

### 2. Utilitaires date/heure (app/utils/datetime_utils.py)

Toutes les dates créées par l'application (réponses envoyées, conversations, sync Envoyés) utilisent `now_paris()` (Europe/Paris, naive) pour un affichage cohérent côté client. Voir `config/celery.timezone` et CONFIGURATION.md.

### 3. IMAP Monitor (imap_monitor.py)

Surveillance temps réel avec IMAP IDLE :
- Mode IDLE pour notifications push
- Détection immédiate des nouveaux emails
- Callback vers le système de traitement

### 4. Service Ollama (ollama_service.py)

Génération de réponses via Ollama :
- Connexion à node15.lan:11434
- Génération avec contexte (danielcraft.fr + OSINT)
- Gestion de l'historique de conversation

### 4. Service Classification (email_classification_service.py)

Classification intelligente des conversations :
- **Analyse du premier email** de la conversation (celui qui définit la nature de la conversation)
- **Analyse complète** : Headers, corps (text + HTML), pièces jointes, sujet, expéditeur
- **Détection humain/robot** : 
  - Patterns dans l'adresse email (noreply, notification, mailer-daemon, robot, bot, etc.)
  - Headers automatiques (Auto-Submitted, List-Id, Precedence, X-Autorespond)
  - Headers X-Mailer (détection clients automatiques : Mailchimp, SendGrid, etc.)
  - Contenu du message (messages d'erreur système, confirmations automatiques)
  - Nombre de pièces jointes
- **Détection commercial** : 
  - Headers marketing (List-Unsubscribe, List-Id, X-Campaign-Id)
  - Mots-clés dans sujet et corps (offre, promotion, newsletter, etc.)
  - Images marketing dans HTML
  - Liens vers réseaux sociaux
  - Pièces jointes marketing (PDF catalogues, brochures)
- **Identification entreprise** : 
  - Domaine email
  - Headers Organization/X-Company/X-Organization
  - Patterns copyright dans le corps (signatures, footers)
- **Optimisation OSINT** : Si classification = robot, OSINT n'est PAS lancé (inutile)

**Voir [CLASSIFICATION.md](CLASSIFICATION.md) pour plus de détails.**

### 6. Service OSINT (osint_service.py)

Enrichissement avec outils OSINT (uniquement pour les humains) :
- **theharvester** : recherche d'informations sur le domaine (et optionnellement sur le display_name)
- **sherlock** : recherche de profils sociaux par username (extrait de l'email)
- **maigret** : recherche de profils sociaux alternatifs par username ET display_name (double recherche)
- **holehe** : vérification de fuites de données par adresse email
- **socialscan** : vérification de disponibilité sur réseaux sociaux (username + email)

**Utilisation de display_name :**
- Les outils OSINT utilisent maintenant l'email ET le display_name (si disponible) pour améliorer les résultats
- Maigret effectue deux recherches : une sur le username et une sur le display_name
- TheHarvester peut aussi chercher avec le display_name comme terme

**Note** : OSINT est lancé automatiquement par `classify_conversation_task` seulement si `sender_type != 'robot'`.

**Installation :** Les outils OSINT sont installés sur node15.lan dans un venv Python (`/home/pi/osint-venv`) pour éviter les problèmes PEP 668 (externally-managed-environment).

### 7. Service Danielcraft Content (danielcraft_content_service.py)

Extraction du contenu marketing depuis danielcraft.fr :
- Récupération HTTP des pages depuis danielcraft.fr
- Parsing HTML avec BeautifulSoup
- Extraction des sections pertinentes (services, portfolio, about)
- Génération de contexte marketing avec cache

### 8. Service Templates (template_service.py)

Gestion des templates d'emails :
- Templates Jinja2
- Application de formatage
- Variables dynamiques

### 9. Service Conversations (conversation_service.py)

Gestion du threading et historique :
- Regroupement par thread/conversation
- Suivi de l'historique
- Gestion des réponses

### 10. Service Contacts (contact_service.py)

Carnet d'adresses intégré :
- **get_or_create_by_email** : Récupère ou crée un contact par email (fusion des champs et de `data`)
- **list_contacts** : Liste avec recherche (email, nom, entreprise, notes) et pagination
- **get_by_id**, **get_by_email**, **update**, **delete**
- **export_vcf** : Export vCard 3.0 (CardDAV)
- Le champ JSON `data` stocke les résultats OSINT et la classification (affichés en badges dans l'interface)
- Les contacts sont créés/mis à jour automatiquement par les tâches Celery (réception, envoi, classification, OSINT)

## Flux de traitement

### Réception d'un email

1. **IMAP IDLE détecte** → Notification immédiate
2. **WebSocket émet** `email_received` → Interface mise à jour
3. **Email sauvegardé** en base de données (via `ConversationService`)
4. **Tâche Celery lancée** → `classify_conversation_task` (AVANT OSINT)

### Traitement asynchrone

1. **Classification de la conversation** (10%)
   - Analyse du premier email (headers, corps, pièces jointes)
   - Détection humain/robot, commercial, entreprise
   - Si robot → OSINT ignoré (log + skip)
   - Si humain → OSINT lancé automatiquement

2. **Enrichissement OSINT** (30%) - **Uniquement si humain**
   - Recherche avec outils OSINT (theharvester, sherlock, maigret, holehe, socialscan)
   - Utilise email + display_name pour meilleurs résultats
   - WebSocket émet `email_processing` (step: osint)

3. **Récupération contexte danielcraft** (50%)
   - Extraction contenu marketing depuis danielcraft.fr
   - WebSocket émet `email_processing` (step: danielcraft_context)

4. **Génération réponse** (70%)
   - Appel Ollama avec contexte (OSINT + danielcraft.fr)
   - WebSocket émet `email_processing` (step: generation)

5. **Application template** (80%)
   - Formatage avec template marketing
   - WebSocket émet `email_processing` (step: template)

6. **Envoi réponse** (90%)
   - Envoi via SMTP
   - WebSocket émet `email_processing` (step: sending)

7. **Terminé** (100%)
   - Email marqué comme répondu
   - WebSocket émet `email_processing` (step: complete)

### Tâches Contacts (contact_tasks.py)

**upsert_contact_task** : Crée ou met à jour un contact par email (fusion des champs et de `data`). Appelée :
- À la réception d'un nouvel email (expéditeur)
- Après envoi d'un message depuis l'interface (tous les destinataires : À, Cc, Bcc)
- Après synchronisation du dossier Envoyés (expéditeur et destinataires)
- Après classification d'une conversation (mise à jour de `data.classification`)
- Après enrichissement OSINT d'une identité (mise à jour de `data.osint`)
- Lors de l'import initial des emails (expéditeurs)

## Base de données

### Modèles principaux

- **Email** : Emails reçus/envoyés
- **Conversation** : Threads de conversation
- **EmailClassification** : Classification métier (humain/robot, commercial, entreprise) - **lié à Conversation**
- **Identity** : Identités normalisées (adresse email + display_name)
- **OsintEnrichment** : Enrichissement OSINT - **lié à Identity** (réutilisable entre emails)
- **Contact** : Carnet d'adresses (email unique, display_name, first_name, last_name, company, phone, notes, data JSON pour OSINT/classification)
- **Response** : Réponses générées
- **ResponseTemplate** : Templates de réponses

### Relations

- Email → Conversation (many-to-one)
- Email → Identity (sender_identity_id, recipient_identity_id)
- Conversation → EmailClassification (one-to-one)
- Conversation → Emails (one-to-many)
- Identity → OsintEnrichment (one-to-one)
- Email → Response (one-to-one)
- Contact : indépendant ; mis à jour par tâches (upsert_contact_task) lors de réception, envoi, classification, OSINT

### Normalisation

- **Identités** : Les adresses email sont normalisées dans la table `identities` pour éviter la duplication
- **OSINT par identité** : L'enrichissement OSINT est stocké sur `Identity`, pas sur `Email` (réutilisable)
- **Classification par conversation** : La classification est sur `Conversation` (basée sur le premier email)

## Interface utilisateur

L'interface (templates + static/css, static/js) offre des pages à header unifié :

- **Bloc header** : `page-header-block` avec titre `page-title-large`, puis éventuellement une barre d'outils (recherche, actions).
- **Boîte de réception, Envoyés, Spams, Corbeille** : Titre + barre (sélection globale, actions groupées, recherche, recharger).
- **Contacts** : Titre + recherche + bouton Exporter .vcf ; cartes contact avec avatar initiales, badges classification/OSINT, CRUD (modale édition, suppression).
- **OSINT email** : Titre + formulaire dans le header (champ email + bouton Analyser) ; résultat en dessous.
- **Statistiques** : Titre seul ; cartes (emails totaux, conversations, réponses en attente).
- **Paramètres** : Titre seul ; sections formulaires (Apparence, Règles d'auto-réponse, OSINT) avec champs en lecture seule et affichage du thème.
- **Nouveau message** : Bouton dans la barre latérale ; modale (À, Cc, Bcc, Objet, corps) ; envoi via `POST /api/emails/send`.

Détails : voir [INTERFACE.md](INTERFACE.md).

## WebSocket Events

### Client → Serveur

- `monitor_task` : Démarrer le monitoring d'une tâche
- `get_conversations` : Récupérer les conversations

### Serveur → Client

- `email_received` : Nouvel email reçu
- `email_processing` : Progression du traitement
- `email_error` : Erreur lors du traitement
- `task_complete` : Tâche terminée
- `task_error` : Erreur de tâche

## Configuration

Fichier `config/config.yaml` :

- **mail** : Configuration IMAP/SMTP
- **ollama** : Configuration Ollama
- **osint** : Configuration outils OSINT
- **v6** : Configuration contenu V6
- **templates** : Configuration templates
- **celery** : Configuration Celery
- **database** : Configuration base de données

## Déploiement

### Prérequis

- Python 3.9+
- Redis (pour Celery)
- Accès IMAP/SMTP à node12.lan
- Ollama sur node15.lan:11434
- Outils OSINT installés

### Services à démarrer

1. Redis : `redis-server`
2. Celery Worker : `celery -A celery_app worker --pool=threads --concurrency=4`
3. Application Flask : `python app.py`

## Sécurité

- Mots de passe dans `config.yaml` (non versionné)
- Connexions IMAP/SMTP sécurisées (SSL/TLS)
- Validation des entrées utilisateur
- Gestion des erreurs et timeouts

## Performance

- Traitement asynchrone avec Celery
- Monitoring temps réel avec WebSocket
- Cache du contenu danielcraft.fr
- Timeouts configurables pour OSINT
- **Optimisation OSINT** : OSINT non lancé pour les robots (classification préalable) → Économie de temps et ressources
- **Classification parallèle** : Classification lancée en tâche Celery séparée (non bloquante)
- **Normalisation BDD** : Identités et OSINT réutilisables entre emails
- **Classification sur conversation** : Analyse du premier email uniquement (pas tous les emails)
- **Verrous atomiques** : Prévention des analyses OSINT en double via `OsintEnrichment.status`