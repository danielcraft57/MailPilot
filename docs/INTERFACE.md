# Interface utilisateur MailPilot

Description des pages et composants de l'interface web.

## Navigation

- **Barre latérale** : Liens vers Boîte de réception, Envoyés, Spams, Corbeille, Statistiques, Contacts, OSINT email, Paramètres.
- **Nouveau message** : Bouton principal ouvrant la modale de composition.
- **Mode clair / Mode sombre** : Bascule de thème (sauvegardé en local).
- **Connecté** : Indicateur de connexion WebSocket.

## Header commun

Toutes les pages utilisent un bloc header homogène (`page-header-block`) :

- **Titre** : `page-title-large` (20px, gras), aligné en haut du bloc.
- **Barre d'outils** (optionnelle) : Une rangée sous le titre (recherche, boutons), avec marge au-dessus du contenu.

Style : padding 16px 24px 20px, bordure basse, fond clair (ou sombre en mode dark).

## Pages

### Boîte de réception

- **Titre** : « Boîte de réception ».
- **Barre d'outils** : Case à cocher « tout sélectionner », actions groupées (marquer lu/non lu, archiver, supprimer), barre de recherche (filtre côté client), bouton Recharger.
- **Contenu** : Liste des emails (sujet, expéditeur, date, indicateurs). Clic sur un email pour afficher le détail et le fil de conversation ; réponses inline.

### Envoyés

- Même structure que la Boîte de réception : titre « Envoyés », barre (sélection, actions, recherche envoyés, Recharger), liste des emails envoyés.

### Spams

- Titre « Spams », barre d’outils (sélection, actions, recherche spams, Recharger), liste des emails du dossier Spam.

### Corbeille

- Titre « Corbeille », barre d’outils (sélection, actions, recherche corbeille, Recharger), liste des emails supprimés.

### Statistiques

- **Titre** : « Statistiques ».
- **Contenu** : Cartes (emails totaux, conversations actives, réponses en attente de validation). Pas de barre d’outils.

### Contacts

- **Titre** : « Contacts ».
- **Barre** : Champ de recherche (filtre en temps réel sur email, nom, entreprise, notes) et bouton « Exporter .vcf » (téléchargement vCard 3.0).
- **Contenu** : Grille de cartes contact.
  - **Carte** : Avatar initiales, nom / email, badges classification (Humain/Robot, Commercial, entreprise), badges OSINT (sources, profils, fuites), boutons Modifier et Supprimer.
  - **Recherche** : Tous les contacts sont chargés une fois (limit 500), puis filtrés côté client.
  - **Modale d’édition** : Formulaire (email en lecture seule, nom d’affichage, prénom, nom, entreprise, téléphone, notes).
  - **Suppression** : Confirmation avant suppression.

Les contacts sont créés ou mis à jour automatiquement à la réception/envoi d’emails et après classification/OSINT.

### OSINT email

- **Titre** : « OSINT email ».
- **Barre** : Formulaire dans le header : champ email (style barre de recherche, icône enveloppe) et bouton « Analyser ». Soumission lance une analyse OSINT manuelle (Kali/WSL).
- **Contenu** : Zone de résultat (texte brut) sous le header.

### Paramètres

- **Titre** : « Paramètres ».
- **Contenu** : Sections en cartes (formulaires) :
  - **Apparence** : Thème (texte d’aide + affichage du thème actuel : Mode clair / Mode sombre).
  - **Règles d’auto-réponse** : Fichier de configuration (`config/config.yaml`), options (mode, reply_delay, etc.) en lecture seule.
  - **OSINT** : Environnement (section `osint` dans `config.yaml`, WSL Kali ou Raspbian) en lecture seule.

Chaque section a un titre (18px, bordure basse), labels, textes d’aide et champs en lecture seule pour les chemins de configuration.

## Modales

### Nouveau message

- **Champs** : À (requis), Cc, Bcc (dépliables), Objet, Message (requis).
- **Actions** : Annuler, Envoyer.
- Envoi via `POST /api/emails/send`. En cas d’erreur, la modale reste ouverte avec le texte saisi.

### Édition contact

- **Champs** : Email (lecture seule), Nom d’affichage, Prénom, Nom, Entreprise, Téléphone, Notes.
- **Actions** : Annuler, Enregistrer.
- Mise à jour via `PATCH /api/contacts/<id>`.

## Fichiers frontend

- **app/templates/index.html** : Structure HTML (sections, headers, modales).
- **app/static/css/main.css** : Styles (thème clair/sombre, headers, cartes, formulaires, badges).
- **app/static/js/app.js** : Navigation, chargement des données, recherche, CRUD contacts, envoi de messages, OSINT, affichage du thème dans Paramètres.

## Thème

- **Clair** : Fond #fafafa, bordures #e5e7eb, texte #111827.
- **Sombre** : Classe `theme-dark` sur `body` ; fonds #0f172a / #1e293b, bordures rgba(255,255,255,0.1), texte #e5e7eb.
- Le choix est stocké dans `localStorage` (clé `mailpilot-theme`).
