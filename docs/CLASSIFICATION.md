# Classification Intelligente des Emails

## Vue d'ensemble

MailPilot intègre un système de classification automatique qui analyse les emails entrants pour déterminer leur nature et optimiser le traitement. La classification est effectuée sur le **premier email de la conversation** (celui qui définit la nature de la conversation) et permet d'optimiser les ressources en évitant l'enrichissement OSINT inutile pour les robots.

## Fonctionnalités

### 1. Détection Humain/Robot

Le système analyse plusieurs indicateurs pour déterminer si l'expéditeur est un humain ou un robot :

**Indicateurs de robot :**
- Patterns dans l'adresse email : `noreply`, `no-reply`, `notification`, `mailer-daemon`, `postmaster`, `bounce`, `robot`, `bot`, `automated`, `system`, `service`
- Headers automatiques :
  - `Auto-Submitted` (différent de `no` ou `none`)
  - `List-Id` présent
  - `Precedence: bulk|list|junk`
  - `X-Autorespond` ou `X-Auto-Response-Suppress`
- Headers X-Mailer : détection de clients automatiques (Mailchimp, SendGrid, Mandrill, Postmark, Mailgun, SES, Campaign)
- Contenu du message :
  - Messages d'erreur système (`mail delivery failed`, `delivery failure`, `undeliverable`, `bounce`)
  - Messages de confirmation automatiques (`this is an automated message`, `ne pas répondre`, `do not reply`, `automatic reply`, `out of office`)
- Nombre de pièces jointes : beaucoup de PJ (>3) peut indiquer du marketing/robot

**Score de confiance :** 0-100 (seuil à 50 pour considérer comme robot)

### 2. Détection Commercial/Marketing

Le système identifie les emails à caractère commercial ou marketing :

**Indicateurs commerciaux :**
- Headers marketing :
  - `List-Unsubscribe` ou `List-Id` présents
  - `Precedence: bulk|list`
  - `X-Campaign-Id` ou `X-Campaign`
- Mots-clés dans le sujet :
  - Français : `offre`, `promotion`, `promo`, `soldes`, `newsletter`, `abonnement`, `remise`, `réduction`, `code promo`, `livraison gratuite`
  - Anglais : `deal`, `sale`, `black friday`, `cyber monday`, `discount`, `promo code`, `free shipping`
- Mots-clés dans le corps :
  - `cliquez ici`, `click here`, `acheter maintenant`, `buy now`, `commander`, `order now`, `boutique en ligne`, `online store`, `paiement`, `payment`, `panier`, `cart`, `checkout`, `livraison`, `delivery`, `abonnez-vous`, `subscribe`, `désabonnement`, `unsubscribe`
- Images marketing : beaucoup d'images dans le HTML (>3)
- Liens vers réseaux sociaux : Facebook, Twitter, Instagram, LinkedIn, YouTube
- Pièces jointes marketing : PDF, images avec noms contenant `catalogue`, `catalog`, `brochure`, `flyer`, `promo`
- Domaine professionnel : domaines non gratuits (pas Gmail, Yahoo, Outlook, etc.) ont un léger bonus commercial

**Score de confiance :** 0-100 (seuil à 50 pour considérer comme commercial)

### 3. Identification Entreprise

Le système tente d'identifier l'entreprise associée à l'email :

**Sources d'identification :**
1. **Domaine email** : extraction du domaine de l'adresse expéditeur
2. **Headers** : `Organization`, `X-Company`, `X-Organization`
3. **Corps du message** : recherche de patterns copyright dans les signatures/footers
   - `© 2024 Company Name`
   - `Company Name - All rights reserved`
   - `Company Name Tous droits réservés`

Le nom de l'entreprise est nettoyé (remplacement des séparateurs `-` et `_` par des espaces) et mis en Title Case.

## Architecture

### Modèle de données

La classification est stockée dans la table `email_classifications` liée à `Conversation` (relation 1-1) :

```python
class EmailClassification(Base):
    conversation_id = Column(Integer, ForeignKey('conversations.id', ondelete='CASCADE'), unique=True)
    sender_type = Column(String(20), default='unknown')  # 'human' | 'robot' | 'unknown'
    is_commercial = Column(Boolean, default=False)
    company_domain = Column(String(255))
    company_name = Column(String(255))
    confidence = Column(Integer)  # 0-100
```

**Important :** La classification est sur la **conversation**, pas sur chaque email individuel. Elle est basée sur l'analyse du **premier email** de la conversation (le plus ancien).

### Service de classification

Le service `EmailClassificationService` analyse le premier email de la conversation :

```python
class EmailClassificationService:
    def classify_conversation(self, conversation: Conversation) -> EmailClassification:
        # Récupère le premier email (le plus ancien)
        first_email = db.query(Email).filter_by(conversation_id=conversation.id)\
            .order_by(Email.received_date.asc()).first()
        
        # Analyse complète : headers, corps (text + HTML), pièces jointes
        # Retourne EmailClassification avec sender_type, is_commercial, company_name, etc.
```

### Tâche Celery

La classification est effectuée en tâche Celery parallèle (`classify_conversation_task`) :

```python
@celery.task
def classify_conversation_task(conversation_id: int):
    # 1. Classifie la conversation
    classification = classifier.classify_conversation(conversation)
    
    # 2. Si robot → OSINT ignoré (log + skip)
    if classification.sender_type == 'robot':
        logger.info("Conversation classifiée comme robot, OSINT ignoré")
    else:
        # 3. Si humain → OSINT lancé automatiquement
        enrich_identity_osint_task.delay(first_email.sender_identity_id)
```

## Flux de traitement

### Ordre d'exécution

1. **Réception email** → Email sauvegardé en base
2. **Classification lancée** → `classify_conversation_task.delay(conversation_id)`
3. **Analyse du premier email** → Headers, corps, pièces jointes analysés
4. **Décision OSINT** :
   - Si `sender_type == 'robot'` → OSINT **ignoré** (log + skip)
   - Si `sender_type == 'human'` → OSINT **lancé automatiquement**

### Points d'entrée

La classification est lancée depuis :
- `on_new_email()` : Nouveaux emails temps réel (callback IMAP)
- `initial_mailbox_load_task()` : Import initial de la boîte aux lettres
- `process_email_task()` : Traitement asynchrone des emails

**Important :** La classification est **toujours** lancée avant OSINT pour optimiser les ressources.

## Optimisation OSINT

### Pourquoi cette optimisation ?

L'enrichissement OSINT prend du temps et des ressources :
- Appels à plusieurs outils externes (theharvester, sherlock, maigret, holehe, socialscan)
- Timeouts configurables (par défaut 45 secondes)
- Utilisation de ressources système (WSL ou node15.lan)

Pour les robots (notifications automatiques, newsletters, erreurs système), l'enrichissement OSINT est **inutile** car :
- Pas de profil social à trouver
- Pas d'identité réelle à enrichir
- Pas de contexte utile pour la réponse

### Résultat

- **Robots** : Classification rapide, OSINT ignoré → Gain de temps et ressources
- **Humains** : Classification rapide, OSINT lancé automatiquement → Enrichissement complet

## Interface utilisateur

### Labels de classification

Les labels de classification sont affichés dans l'interface à gauche dans l'en-tête de chaque email :

- **Robot** (rouge) : Email détecté comme robot
- **Humain** (bleu) : Email détecté comme humain
- **Commercial** (jaune) : Email détecté comme commercial/marketing
- **Entreprise** (violet) : Nom de l'entreprise identifiée

Les labels sont basés sur la classification de la conversation et s'affichent pour tous les emails de la même conversation.

### Affichage

```html
<div class="email-classification-labels">
    <span class="classification-badge badge-human">
        <i class="fa-solid fa-user"></i> Humain
    </span>
    <span class="classification-badge badge-commercial">
        <i class="fa-solid fa-tag"></i> Commercial
    </span>
    <span class="classification-badge badge-company">
        <i class="fa-solid fa-building"></i> Example Corp
    </span>
</div>
```

## API

### Endpoint GET /api/emails

Retourne la classification pour chaque email :

```json
{
  "emails": [
    {
      "id": 1,
      "classification": {
        "sender_type": "human",
        "is_commercial": false,
        "company_name": "Example",
        "company_domain": "example.com",
        "confidence": 75
      }
    }
  ]
}
```

**Note :** `classification` est `null` si la classification n'a pas encore été effectuée.

### Endpoint GET /api/emails/<id>

Retourne aussi la classification dans les détails de l'email.

## Configuration

Aucune configuration spécifique n'est nécessaire pour la classification. Elle fonctionne automatiquement avec les paramètres par défaut.

Les heuristiques peuvent être ajustées dans `app/services/email_classification_service.py` si nécessaire.

## Logs

La classification génère des logs pour le débogage :

```
DEBUG: Conversation classifiée: id=123, sender_type=human, commercial=False, company=Example, domain=example.com
INFO: Conversation 123 classifiée comme robot, OSINT ignoré
```

## Performance

- **Classification rapide** : Analyse du premier email uniquement (pas tous les emails de la conversation)
- **Tâche parallèle** : Classification en Celery (non bloquante)
- **Optimisation OSINT** : Économie de temps et ressources pour les robots
- **Cache implicite** : Classification stockée en base (pas de re-analyse)

## Exemples

### Email robot (notification automatique)

```
From: noreply@example.com
Auto-Submitted: auto-generated
Subject: Confirmation de commande

→ Classification: sender_type='robot', is_commercial=False
→ OSINT: Ignoré
```

### Email commercial (newsletter)

```
From: newsletter@shop.com
List-Unsubscribe: <mailto:unsubscribe@shop.com>
Subject: Offre spéciale - 50% de réduction

→ Classification: sender_type='human', is_commercial=True, company_name='Shop'
→ OSINT: Lancé (si pas déjà fait)
```

### Email humain (contact réel)

```
From: jean.dupont@company.fr
Subject: Demande de devis

→ Classification: sender_type='human', is_commercial=False, company_name='Company'
→ OSINT: Lancé avec email + display_name
```

## Améliorations futures

- Apprentissage automatique pour améliorer la précision
- Analyse du contenu avec NLP pour détecter le ton (formel/informel)
- Détection de spam plus avancée
- Intégration avec des bases de données de réputation d'entreprises
- Classification multi-labels (plusieurs catégories simultanées)
