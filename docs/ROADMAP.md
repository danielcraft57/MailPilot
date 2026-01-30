# Roadmap MailPilot

## Version 0.1.0 - MVP (Actuel)

### Fonctionnalités de base
- [x] Structure du projet
- [x] Service IMAP/SMTP
- [x] Monitoring IMAP IDLE
- [x] Intégration Ollama
- [x] Service OSINT
- [x] Service Danielcraft Content
- [x] Service Templates
- [x] Gestion conversations
- [x] Tâches Celery
- [x] API REST
- [x] WebSocket temps réel
- [x] Interface web basique

### Documentation
- [x] README principal
- [x] Architecture
- [x] Roadmap
- [x] Documentation API (contacts, envoi email, OSINT)
- [x] Documentation interface (INTERFACE.md)
- [ ] Guide d'installation détaillé
- [ ] Guide de configuration

## Version 0.2.0 - Améliorations

### Interface utilisateur
- [x] Headers de page unifiés (titre + barre d'outils sur toutes les vues)
- [x] Page Contacts (recherche, cartes, CRUD, export vCard)
- [x] Page OSINT avec barre de recherche dans le header
- [x] Page Paramètres en sections formulaires (Apparence, Auto-réponse, OSINT)
- [x] Modale Nouveau message (À, Cc, Bcc, Objet, corps)
- [x] Dashboard statistiques (emails totaux, conversations, réponses en attente)
- [ ] Vue détaillée des conversations (amélioration)
- [ ] Éditeur de templates
- [ ] Prévisualisation des réponses avant envoi
- [ ] Gestion des règles de traitement

### Fonctionnalités
- [x] Carnet de contacts (CRUD, export vCard, enrichissement OSINT/classification)
- [x] Envoi d'emails depuis l'interface (création/mise à jour contacts destinataires)
- [ ] Validation manuelle des réponses (optionnelle)
- [ ] Personnalisation des templates par type d'email
- [ ] Détection de l'intention (devis, contact, support)
- [ ] Gestion des pièces jointes
- [ ] Export des conversations

### OSINT
- [x] Analyse OSINT manuelle (page dédiée)
- [ ] Intégration d'autres outils OSINT
- [ ] Cache des résultats OSINT
- [ ] Amélioration du parsing des résultats

## Version 0.3.0 - Intelligence avancée

### IA
- [ ] Support de plusieurs modèles Ollama
- [ ] Fine-tuning du prompt selon le contexte
- [ ] Apprentissage des réponses validées
- [ ] Détection du ton approprié

### Personnalisation
- [ ] Profils de réponse par expéditeur
- [ ] Règles personnalisées par domaine
- [ ] Templates dynamiques selon le contexte OSINT
- [ ] Adaptation du style selon l'historique

### Analytics
- [ ] Statistiques de réponses
- [ ] Taux de réponse automatique
- [ ] Temps de traitement moyen
- [ ] Qualité des réponses (feedback)

## Version 0.4.0 - Intégrations

### Intégrations externes
- [ ] API CRM (si applicable)
- [ ] Intégration calendrier (prise de rendez-vous)
- [ ] Webhooks pour notifications
- [ ] Export vers autres systèmes

### Multi-comptes
- [ ] Support de plusieurs boîtes mail
- [ ] Gestion de plusieurs domaines
- [ ] Configuration par compte

## Version 0.5.0 - Production

### Performance
- [ ] Optimisation des requêtes DB
- [ ] Cache Redis pour données fréquentes
- [ ] Mise en queue intelligente
- [ ] Monitoring et alertes

### Sécurité
- [ ] Authentification API
- [ ] Chiffrement des données sensibles
- [ ] Audit log
- [ ] Gestion des permissions

### Scalabilité
- [ ] Support PostgreSQL
- [ ] Workers Celery multiples
- [ ] Load balancing
- [ ] Haute disponibilité

## Version 1.0.0 - Release stable

### Fonctionnalités complètes
- [ ] Toutes les fonctionnalités précédentes
- [ ] Documentation complète
- [ ] Tests automatisés
- [ ] Guide de migration
- [ ] Support utilisateur

### Qualité
- [ ] Code review complet
- [ ] Tests de charge
- [ ] Sécurité auditée
- [ ] Performance optimisée

## Futures idées

### Fonctionnalités avancées
- [ ] Analyse de sentiment des emails entrants
- [ ] Suggestions de réponses multiples
- [ ] Traduction automatique
- [ ] Détection de spam améliorée
- [ ] Intégration avec assistants vocaux

### Améliorations UX
- [ ] Application mobile
- [ ] Notifications push
- [ ] Mode sombre
- [ ] Personnalisation de l'interface

### Business
- [ ] Analytics avancés
- [ ] Rapports automatiques
- [ ] Intégration facturation
- [ ] Gestion de projets clients
