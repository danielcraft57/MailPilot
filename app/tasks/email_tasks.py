"""
Tâches Celery pour le traitement des emails
"""

from celery import Task
from typing import Dict, Any, Optional
from loguru import logger
from datetime import datetime
from pathlib import Path
from app.utils.datetime_utils import now_paris
import time
import yaml

from sqlalchemy import create_engine
from sqlalchemy import update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError

from app.services.mail_service import MailService
from app.services.ollama_service import OllamaService
from app.services.osint_service import OSINTService
from app.services.template_service import TemplateService
from app.services.danielcraft_content_service import DanielcraftContentService
from app.services.conversation_service import ConversationService
from app.services.email_classification_service import EmailClassificationService
from app.models.email import Email, Conversation
from app.models.identity import Identity
from app.models.osint import OsintEnrichment
from app.models.email_classification import EmailClassification
from app.models.response import Response

# Import Celery depuis celery_app (sera défini dans celery_app.py)
from celery_app import celery


class CallbackTask(Task):
    """Task avec callback pour mise à jour WebSocket"""
    def on_success(self, retval, task_id, args, kwargs):
        """Appelé quand la tâche réussit"""
        # Émettre un événement WebSocket si disponible
        try:
            from app.api.websocket import socketio
            if socketio:
                socketio.emit('task_complete', {
                    'task_id': task_id,
                    'status': 'success',
                    'result': retval
                })
        except:
            pass
    
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Appelé quand la tâche échoue"""
        try:
            from app.api.websocket import socketio
            if socketio:
                socketio.emit('task_error', {
                    'task_id': task_id,
                    'status': 'error',
                    'error': str(exc)
                })
        except:
            pass


@celery.task(bind=True, base=CallbackTask)
def process_email_task(self, email_data: Dict[str, Any]):
    """
    Tâche principale pour traiter un email
    
    Args:
        email_data: Données de l'email reçu
    
    Returns:
        Résultat du traitement
    """
    task_id = self.request.id
    logger.debug(f"Début traitement email {email_data.get('message_id')} (task: {task_id})")
    
    try:
        # Émettre progression
        self.update_state(state='PROGRESS', meta={'step': 'initialization', 'progress': 10})
        _emit_websocket('email_processing', {
            'task_id': task_id,
            'email_id': email_data.get('message_id'),
            'step': 'initialization',
            'progress': 10
        })
        
        # Charger les services
        config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        
        # 1. Enrichissement OSINT
        self.update_state(state='PROGRESS', meta={'step': 'osint', 'progress': 30})
        _emit_websocket('email_processing', {
            'task_id': task_id,
            'step': 'osint',
            'progress': 30
        })
        
        osint_service = OSINTService(config_path)
        osint_data = osint_service.enrich_email_sender(
            email_data.get('sender_email', ''),
            email_data.get('sender_name')
        )
        
        # 2. Récupération contexte danielcraft
        self.update_state(state='PROGRESS', meta={'step': 'danielcraft_context', 'progress': 50})
        _emit_websocket('email_processing', {
            'task_id': task_id,
            'step': 'danielcraft_context',
            'progress': 50
        })
        
        danielcraft_service = DanielcraftContentService(config_path)
        danielcraft_content = danielcraft_service.get_marketing_context()
        
        # 3. Génération de la réponse
        self.update_state(state='PROGRESS', meta={'step': 'generation', 'progress': 70})
        _emit_websocket('email_processing', {
            'task_id': task_id,
            'step': 'generation',
            'progress': 70
        })
        
        ollama_service = OllamaService(config_path)
        response_data = ollama_service.generate_email_response(
            email_subject=email_data.get('subject', ''),
            email_body=email_data.get('body_text', ''),
            sender_info={'email': email_data.get('sender_email'), 'name': email_data.get('sender_name')},
            v6_content=danielcraft_content,
            osint_data=osint_data
        )
        if not response_data:
            logger.warning("Première tentative Ollama échouée (timeout ou erreur), retry dans 5s")
            time.sleep(5)
            response_data = ollama_service.generate_email_response(
                email_subject=email_data.get('subject', ''),
                email_body=email_data.get('body_text', ''),
                sender_info={'email': email_data.get('sender_email'), 'name': email_data.get('sender_name')},
                v6_content=danielcraft_content,
                osint_data=osint_data
            )
        if not response_data:
            raise Exception("Échec de la génération de la réponse (Ollama timeout ou erreur après 2 tentatives)")
        
        # 4. Application du template
        template_service = TemplateService(config_path)
        template_name = _choose_template_name(email_data, config_path)
        formatted_response = template_service.apply_template_to_response(
            response_data['body'],
            template_name=template_name,
            variables={
                'sender_name': email_data.get('sender_name', ''),
                'sender_email': email_data.get('sender_email', ''),
                'email_subject': email_data.get('subject', ''),
            }
        )

        # 5. Mode validation (par défaut) + auto filtré
        with open(config_path, 'r') as f:
            full_config = yaml.safe_load(f)
        rules = (full_config.get('rules') or {})
        auto_rules = (rules.get('auto_reply') or {})
        mode = (rules.get('mode') or 'validation').lower()
        reply_delay = int(rules.get('reply_delay', 60))

        auto_send_allowed = _is_auto_send_allowed(email_data, auto_rules)

        # Sauvegarder la réponse en base (toujours), puis envoyer seulement si autorisé
        db = _get_db_session(full_config)
        try:
            message_id = email_data.get('message_id')
            email_row = db.query(Email).filter_by(message_id=message_id).first() if message_id else None
            if not email_row:
                raise Exception("Email introuvable en base (message_id manquant ou non enregistré)")

            response_row = db.query(Response).filter_by(email_id=email_row.id).first()
            if not response_row:
                response_row = Response(email_id=email_row.id)
                db.add(response_row)

            response_row.subject = response_data.get('subject', f"Re: {email_data.get('subject', '')}")
            response_row.body_text = formatted_response
            response_row.template_used = template_name
            response_row.ollama_model = full_config.get('ollama', {}).get('model')
            response_row.v6_content_used = bool(danielcraft_content)
            response_row.osint_data_used = bool(osint_data)
            response_row.is_sent = False
            response_row.sent_date = None

            # Validation: on n'approuve pas par défaut.
            # Auto: on approuve seulement si le filtre "safe" passe.
            response_row.is_approved = bool(auto_send_allowed and auto_rules.get('enabled', True))
            db.commit()
            db.refresh(response_row)

            email_row.is_processed = True
            db.commit()

            # Ne pas relancer la classification si la conversation est déjà classifiée
            _schedule_conversation_classification_if_needed(db, getattr(email_row, 'conversation_id', None))

            _emit_websocket('response_generated', {
                'task_id': task_id,
                'email_id': email_row.id,
                'response_id': response_row.id,
                'is_approved': response_row.is_approved,
                'is_sent': response_row.is_sent,
                'template_used': template_name,
            })

            should_send_now = False
            if mode == 'automatique':
                should_send_now = response_row.is_approved
            else:
                # mode validation: envoi auto uniquement si safe
                should_send_now = response_row.is_approved

            if should_send_now:
                # Délai "anti-robot" avant envoi
                if reply_delay > 0:
                    time.sleep(reply_delay)

                self.update_state(state='PROGRESS', meta={'step': 'sending', 'progress': 90})
                _emit_websocket('email_processing', {
                    'task_id': task_id,
                    'step': 'sending',
                    'progress': 90
                })

                mail_service = MailService(config_path)
                success = mail_service.send_email(
                    to_email=email_data.get('sender_email', ''),
                    subject=response_row.subject,
                    body=response_row.body_text,
                    reply_to_message_id=email_data.get('message_id')
                )
                if not success:
                    raise Exception("Échec de l'envoi de l'email")

                response_row.is_sent = True
                response_row.sent_date = now_paris()
                db.commit()

                _emit_websocket('response_sent', {
                    'task_id': task_id,
                    'email_id': email_row.id,
                    'response_id': response_row.id,
                })
        finally:
            db.close()

        # Terminé
        self.update_state(state='PROGRESS', meta={'step': 'complete', 'progress': 100})
        _emit_websocket('email_processing', {
            'task_id': task_id,
            'step': 'complete',
            'progress': 100
        })
        
        result = {
            'success': True,
            'email_id': email_data.get('message_id'),
            'response_sent': bool(auto_send_allowed),
            'osint_enriched': bool(osint_data),
            'danielcraft_content_used': bool(danielcraft_content),
        }
        
        logger.debug(f"Traitement email terminé avec succès (task: {task_id})")
        return result
        
    except Exception as e:
        logger.error(f"Erreur lors du traitement de l'email: {e}")
        _emit_websocket('email_error', {
            'task_id': task_id,
            'error': str(e)
        })
        raise


@celery.task
def initial_mailbox_load_task() -> None:
    """
    Tâche de synchronisation initiale:
    - Récupère les messages existants (INBOX, envoyés, spam, corbeille)
    - Les insère / met à jour dans la base.
    S'exécute typiquement une fois au démarrage de l'application.
    """
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    with open(config_path, 'r') as f:
        full_config = yaml.safe_load(f)

    db = _get_db_session(full_config)
    try:
        mail_service = MailService(str(config_path))
        if not mail_service.connect_imap():
            logger.warning("Chargement initial (Celery): impossible de se connecter à IMAP")
            return

        conversation_service = ConversationService(db)

        def _import_folder(folder_name: str, label: str, mark_sent: bool = False):
            try:
                emails_data = mail_service.fetch_emails(
                    folder=folder_name,
                    limit=300,
                    unread_only=False,
                )
                if not emails_data:
                    return
                logger.info(f"Chargement initial (Celery): {len(emails_data)} emails depuis {label}")
                for data in emails_data:
                    msg_id = data.get('message_id')
                    if not msg_id:
                        continue
                    existing = db.query(Email).filter_by(message_id=msg_id).first()
                    if existing:
                        # L'email existe déjà (probablement import temps réel).
                        # On met simplement à jour les flags éventuels.
                        updated = False
                        if mark_sent:
                            if not existing.is_replied:
                                existing.is_replied = True
                                updated = True
                            if not existing.sent_date:
                                existing.sent_date = data.get('received_date')
                                updated = True
                        if label == 'Corbeille':
                            if not existing.is_processed:
                                existing.is_processed = True
                                updated = True
                        if updated:
                            db.commit()
                        # Ne pas relancer la classification si la conversation est déjà classifiée
                        _schedule_conversation_classification_if_needed(db, existing.conversation_id)
                        continue

                    if mark_sent:
                        data['is_replied'] = True
                        data['sent_date'] = data.get('received_date')
                    if label == 'Corbeille':
                        # Les emails importés depuis la corbeille sont marqués comme "traités"
                        data['is_processed'] = True

                    try:
                        conv = conversation_service.get_or_create_conversation(data)
                        email_row = conversation_service.add_email_to_conversation(conv, data)
                        db.commit()
                        # Créer ou mettre à jour le contact expéditeur (tâche Celery)
                        try:
                            from app.tasks.contact_tasks import upsert_contact_task
                            upsert_contact_task.delay(
                                data.get('sender_email', ''),
                                display_name=data.get('sender_name'),
                            )
                        except Exception:
                            pass
                    except IntegrityError:
                        # Conflit de message_id (race avec une autre insertion).
                        db.rollback()
                        existing = db.query(Email).filter_by(message_id=msg_id).first()
                        if existing:
                            updated = False
                            if mark_sent:
                                if not existing.is_replied:
                                    existing.is_replied = True
                                    updated = True
                                if not existing.sent_date:
                                    existing.sent_date = data.get('received_date')
                                    updated = True
                            if label == 'Corbeille' and not existing.is_processed:
                                existing.is_processed = True
                                updated = True
                            if updated:
                                db.commit()
                            email_row = existing
                        else:
                            logger.error(f"Impossible de récupérer l'email après IntegrityError (message_id={msg_id})")
                            continue

                    # Ne pas relancer la classification si la conversation est déjà classifiée
                    _schedule_conversation_classification_if_needed(db, getattr(email_row, 'conversation_id', None))
            except Exception as e:
                logger.error(f"Erreur lors de l'import initial (Celery) du dossier {label}: {e}")

        # INBOX (réception)
        _import_folder(mail_service.inbox_folder, 'INBOX', mark_sent=False)
        # Envoyés
        _import_folder(mail_service.sent_folder, 'Envoyés', mark_sent=True)
        # Spam (si configuré / présent)
        spam_folder = getattr(mail_service, 'spam_folder', None)
        if spam_folder:
            _import_folder(spam_folder, 'Spam', mark_sent=False)
        # Corbeille (si configuré / présent)
        trash_folder = getattr(mail_service, 'trash_folder', None)
        if trash_folder:
            _import_folder(trash_folder, 'Corbeille', mark_sent=False)

        logger.debug("Chargement initial de la boîte aux lettres terminé (Celery)")
    finally:
        db.close()


def _get_db_session(full_config: Dict[str, Any]):
    """
    Crée une session SQLAlchemy pour les tâches Celery.

    Args:
        full_config: Configuration complète chargée depuis config.yaml

    Returns:
        Session SQLAlchemy
    """
    db_url = (full_config.get('database') or {}).get('url', 'sqlite:///mailpilot.db')
    engine = create_engine(db_url)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _schedule_conversation_classification_if_needed(db, conversation_id: Optional[int]) -> None:
    """
    Planifie la classification d'une conversation uniquement si nécessaire.

    Objectif:
    - éviter de relancer la classification quand la conversation est déjà enregistrée/classifiée
    - limiter le spam de tâches pendant l'import initial
    """
    try:
        if not conversation_id:
            return
        existing = db.query(EmailClassification).filter_by(conversation_id=conversation_id).first()
        if existing:
            return
        classify_conversation_task.delay(conversation_id)
    except Exception:
        # Best-effort: ne jamais casser l'import pour ça
        return


def _is_auto_send_allowed(email_data: Dict[str, Any], auto_rules: Dict[str, Any]) -> bool:
    """
    Détermine si l'email peut être envoyé automatiquement (filtre "safe").

    Critères:
    - expéditeur non interdit (noreply, mailer-daemon, etc.)
    - headers anti-boucle / anti-listes / anti-spam
    - sujet match une règle explicitement autorisée

    Args:
        email_data: Données email parsées (incluant headers)
        auto_rules: Sous-config rules.auto_reply

    Returns:
        True si auto-envoi autorisé
    """
    sender_email = (email_data.get('sender_email') or '').lower()
    ignore_senders = [s.lower() for s in (auto_rules.get('ignore_senders') or [])]
    if any(pat in sender_email for pat in ignore_senders):
        return False

    headers = email_data.get('headers') or {}

    # Headers "présents"
    for h in (auto_rules.get('ignore_if_headers_present') or []):
        if h in headers:
            return False

    # Headers "valeur"
    ignore_if_header_matches = auto_rules.get('ignore_if_header_matches') or {}
    for header_name, blocked_values in ignore_if_header_matches.items():
        val = headers.get(header_name)
        if val is None:
            continue
        v = str(val).strip().lower()
        for b in (blocked_values or []):
            if v == str(b).strip().lower():
                return False

    # Sujet autorisé pour auto-send
    import re
    subject = email_data.get('subject') or ''
    for pat in (auto_rules.get('auto_send_subject_patterns') or []):
        try:
            if re.match(pat, subject, flags=re.IGNORECASE):
                return True
        except Exception:
            continue

    return False


def _choose_template_name(email_data: Dict[str, Any], config_path: Path) -> Optional[str]:
    """
    Choisit le template en fonction du sujet (routing simple).

    Args:
        email_data: Données email parsées
        config_path: Chemin vers config.yaml

    Returns:
        Nom du template (sans extension) ou None (=> default_template)
    """
    try:
        with open(config_path, 'r') as f:
            full_config = yaml.safe_load(f)
        routing = ((full_config.get('rules') or {}).get('auto_reply') or {}).get('template_routing') or []
        subject = email_data.get('subject') or ''
        import re
        for item in routing:
            pat = item.get('pattern')
            tpl = item.get('template')
            if not pat or not tpl:
                continue
            if re.match(pat, subject, flags=re.IGNORECASE):
                return tpl
    except Exception:
        pass
    return None


@celery.task
def classify_conversation_task(conversation_id: int) -> Dict[str, Any]:
    """
    Tâche Celery pour classifier une conversation (humain/robot, commercial, entreprise).
    Analyse le premier email de la conversation (headers, corps, pièces jointes).
    
    IMPORTANT: Cette tâche doit être lancée AVANT enrich_identity_osint_task.
    Si sender_type == 'robot', on ne lance PAS OSINT (inutile).
    """
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    with open(config_path, 'r') as f:
        full_config = yaml.safe_load(f)

    db = _get_db_session(full_config)
    try:
        conversation = db.query(Conversation).filter_by(id=conversation_id).first()
        if not conversation:
            logger.warning(f"Conversation {conversation_id} introuvable pour classification")
            return {}

        # Vérifier si la classification existe déjà (évite les relances inutiles et race conditions)
        existing = db.query(EmailClassification).filter_by(conversation_id=conversation_id).first()
        if existing and existing.sender_type in ('human', 'robot'):
            # Classification déjà faite, on peut juste retourner les infos
            logger.debug(f"Classification déjà existante pour conversation {conversation_id}: {existing.sender_type}")
            # Mettre à jour le contact avec la classification existante (page Contacts)
            try:
                from app.tasks.contact_tasks import upsert_contact_task
                sender_email = (conversation.sender_email or '').strip().lower()
                if sender_email:
                    upsert_contact_task.delay(
                        sender_email,
                        display_name=conversation.sender_name,
                        data={
                            'classification': {
                                'conversation_id': conversation_id,
                                'sender_type': existing.sender_type,
                                'is_commercial': existing.is_commercial,
                                'company_domain': existing.company_domain,
                                'company_name': existing.company_name,
                                'confidence': existing.confidence,
                            },
                        },
                    )
            except Exception:
                pass
            # Si c'est un humain et qu'on n'a pas encore lancé OSINT, on le lance
            if existing.sender_type == 'human':
                first_email = (
                    db.query(Email).filter_by(conversation_id=conversation_id)
                    .order_by(Email.received_date.asc())
                    .first()
                )
                if first_email and first_email.sender_identity_id:
                    try:
                        enrich_identity_osint_task.delay(first_email.sender_identity_id)
                    except Exception as e:
                        logger.warning(f"Impossible de lancer OSINT pour identity {first_email.sender_identity_id}: {e}")
            return {
                'conversation_id': conversation_id,
                'sender_type': existing.sender_type,
                'is_commercial': existing.is_commercial,
                'company_domain': existing.company_domain,
                'company_name': existing.company_name,
                'confidence': existing.confidence,
            }

        classifier = EmailClassificationService(db)
        classification = classifier.classify_conversation(conversation)
        
        result = {
            'conversation_id': conversation_id,
            'sender_type': classification.sender_type,
            'is_commercial': classification.is_commercial,
            'company_domain': classification.company_domain,
            'company_name': classification.company_name,
            'confidence': classification.confidence,
        }

        # Mettre à jour le contact avec la classification (pour affichage dans la page Contacts)
        try:
            from app.tasks.contact_tasks import upsert_contact_task
            sender_email = (conversation.sender_email or '').strip().lower()
            if sender_email:
                upsert_contact_task.delay(
                    sender_email,
                    display_name=conversation.sender_name,
                    data={'classification': result},
                )
        except Exception as e:
            logger.debug("Planification upsert_contact_task après classification: %s", e)

        # Si c'est un robot, on ne lance PAS OSINT (inutile)
        if classification.sender_type == 'robot':
            logger.debug(f"Conversation {conversation_id} classifiée comme robot, OSINT ignoré")
        else:
            # C'est un humain, on peut lancer OSINT si pas encore fait
            first_email = (
                db.query(Email)
                .filter_by(conversation_id=conversation_id)
                .order_by(Email.received_date.asc())
                .first()
            )
            if first_email and first_email.sender_identity_id:
                try:
                    enrich_identity_osint_task.delay(first_email.sender_identity_id)
                except Exception as e:
                    logger.warning(f"Impossible de lancer OSINT pour identity {first_email.sender_identity_id}: {e}")

        return result
    except Exception as e:
        logger.error(f"Erreur classify_conversation_task pour conversation {conversation_id}: {e}")
        return {}
    finally:
        db.close()


@celery.task
def enrich_identity_osint_task(identity_id: int) -> Dict[str, Any]:
    """
    Tâche OSINT normalisée:
    - l'OSINT est stocké sur Identity (adresse email), pas sur Email
    - unique + verrou en base via OsintEnrichment.status
    """
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    with open(config_path, 'r') as f:
        full_config = yaml.safe_load(f)

    db = _get_db_session(full_config)
    try:
        ident = db.query(Identity).filter_by(id=identity_id).first()
        if not ident:
            return {}

        row = db.query(OsintEnrichment).filter_by(identity_id=identity_id).first()
        if row and row.status in ['running', 'done']:
            return row.data or {}

        if not row:
            row = OsintEnrichment(identity_id=identity_id, status='pending')
            db.add(row)
            try:
                db.commit()
                db.refresh(row)
            except IntegrityError:
                db.rollback()
                row = db.query(OsintEnrichment).filter_by(identity_id=identity_id).first()
                if not row:
                    return {}

        # Lock atomique
        now = now_paris()
        res = db.execute(
            update(OsintEnrichment)
            .where(OsintEnrichment.id == row.id)
            .where(OsintEnrichment.status != 'running')
            .where(OsintEnrichment.status != 'done')
            .values(status='running', last_error=None, updated_date=now)
        )
        db.commit()
        if getattr(res, 'rowcount', 0) == 0:
            return {}

        osint_service = OSINTService(config_path)
        data = osint_service.enrich_email_sender(ident.email, ident.display_name)

        row = db.query(OsintEnrichment).filter_by(identity_id=identity_id).first()
        if not row:
            return data or {}
        row.data = data
        row.status = 'done'
        row.updated_date = now_paris()
        db.commit()
        # Mettre à jour le contact avec les données OSINT (CardDAV / vCard)
        try:
            from app.tasks.contact_tasks import upsert_contact_task
            upsert_contact_task.delay(
                ident.email,
                display_name=ident.display_name,
                data=data,
            )
        except Exception as e:
            logger.debug("Planification upsert_contact_task après OSINT: %s", e)
        return data or {}
    except Exception as e:
        logger.error(f"Erreur enrich_identity_osint_task pour identity {identity_id}: {e}")
        try:
            row = db.query(OsintEnrichment).filter_by(identity_id=identity_id).first()
            if row:
                row.status = 'error'
                row.last_error = str(e)
                row.updated_date = now_paris()
                db.commit()
        except Exception:
            pass
        return {}
    finally:
        db.close()


@celery.task
def generate_response_task(email_data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Tâche pour générer une réponse"""
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    ollama_service = OllamaService(config_path)
    
    return ollama_service.generate_email_response(
        email_subject=email_data.get('subject', ''),
        email_body=email_data.get('body_text', ''),
        sender_info={'email': email_data.get('sender_email'), 'name': email_data.get('sender_name')},
        v6_content=context.get('v6_content') if context else None,
        osint_data=context.get('osint_data') if context else None,
    )


@celery.task
def send_response_task(to_email: str, subject: str, body: str, reply_to_message_id: Optional[str] = None) -> bool:
    """Tâche pour envoyer une réponse"""
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    mail_service = MailService(config_path)
    return mail_service.send_email(to_email, subject, body, reply_to_message_id=reply_to_message_id)


def _emit_websocket(event: str, data: Dict[str, Any]):
    """Émet un événement WebSocket"""
    try:
        from app.api.websocket import socketio
        if socketio:
            socketio.emit(event, data)
    except:
        pass
