"""
Application Flask principale MailPilot
"""

from flask import Flask, request, render_template
from flask_socketio import SocketIO
import ipaddress
import os
import sys
import atexit
import signal
import threading
import time
from pathlib import Path
import yaml
from loguru import logger

# Ajouter le répertoire au path
sys.path.insert(0, str(Path(__file__).parent))

from celery_app import make_celery
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Déterminer l'environnement
env = os.getenv('MAILPILOT_ENV', 'dev').lower()
if env not in ['dev', 'prod']:
    env = 'dev'

# Charger la configuration selon l'environnement
config_file = f'config.{env}.yaml'
config_path = Path(__file__).parent / 'config' / config_file

# Fallback sur config.yaml si le fichier d'environnement n'existe pas
if not config_path.exists():
    config_path = Path(__file__).parent / 'config' / 'config.yaml'

with open(config_path, 'r') as f:
    config = yaml.safe_load(f)

# Logging fichier en prod (optionnel)
log_cfg = config.get('logging') or {}
log_file = log_cfg.get('file')
if log_file:
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_file,
        rotation=log_cfg.get('max_bytes', 10 * 1024 * 1024),
        retention=log_cfg.get('backup_count', 10),
        level=log_cfg.get('level', 'INFO'),
    )

# Chemins pour l'interface Web
BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / 'app' / 'templates'
STATIC_DIR = BASE_DIR / 'app' / 'static'

# Créer l'application Flask (templates + static)
app = Flask(
    __name__,
    template_folder=str(TEMPLATES_DIR),
    static_folder=str(STATIC_DIR),
)
app.config['SECRET_KEY'] = config.get('app', {}).get('secret_key', os.urandom(24).hex())

# Configuration base de données
db_url = config.get('database', {}).get('url', 'sqlite:///mailpilot.db')
engine = create_engine(db_url)

# Importer la Base unique et tous les modèles
from app.models.base import Base
# Importer les modèles pour qu'ils soient enregistrés dans Base.metadata
from app.models import Email, Conversation, EmailThread, Response, ResponseTemplate, EmailClassification, Contact

# Créer toutes les tables (SQLAlchemy gère automatiquement l'ordre des dépendances)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)

# Initialiser Celery
celery = make_celery(app)

# Initialiser SocketIO
# Mode 'threading' fonctionne sur Windows sans gevent/eventlet
# Pour utiliser eventlet (Linux/Mac) : async_mode='eventlet' et installer eventlet
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode='threading',  # Compatible Windows sans dépendances supplémentaires
    logger=False,
    engineio_logger=False,
    allow_unsafe_werkzeug=True
)

# Enregistrer les routes
from app.api.routes import register_routes
from app.api.websocket import register_websocket_handlers

register_routes(app, SessionLocal)
register_websocket_handlers(socketio, app, SessionLocal)

# Restriction accès réseau local (192.168.x.x) si activée en config
def _client_ip_allowed():
    """Retourne True si la restriction est désactivée ou si l'IP client est autorisée (192.168.x.x ou localhost)."""
    try:
        if not config.get('app', {}).get('restrict_to_local_network', False):
            return True
        raw = request.headers.get('X-Forwarded-For') or request.headers.get('X-Real-IP') or (request.remote_addr if request.remote_addr else '')
        if not raw:
            return False
        ip_str = raw.split(',')[0].strip()
        ip = ipaddress.ip_address(ip_str)
        return ip in ipaddress.ip_network('192.168.0.0/16') or ip in ipaddress.ip_network('127.0.0.0/8')
    except Exception as e:
        logger.warning(f"Restriction IP: erreur vérification ({e}), accès autorisé")
        return True  # fail open pour ne pas bloquer le site


@app.before_request
def restrict_to_local_network():
    """Bloque l'accès si l'IP n'est pas dans le réseau local (192.168) et renvoie la page Accès restreint."""
    try:
        if _client_ip_allowed():
            return None
        return render_template('restricted.html'), 403
    except Exception as e:
        logger.error(f"Restriction IP: erreur before_request ({e}), accès autorisé")
        return None  # fail open


# Initialiser le monitoring IMAP
from app.services.imap_monitor import IMAPMonitor
from app.services.mail_service import MailService
from app.services.conversation_service import ConversationService

imap_monitor = None
mailbox_sync = None


class MailboxSyncThread:
    """
    Thread périodique qui synchronise l'état des emails avec le serveur IMAP
    (lecture, réponse, archive/suppression faites depuis un autre client)
    et notifie le front via Socket.IO.
    """

    def __init__(self, session_factory, socketio_instance: SocketIO):
        """
        Initialise le thread de sync.

        Args:
            session_factory: Factory SQLAlchemy pour ouvrir des sessions
            socketio_instance: Instance Socket.IO pour émettre les mises à jour
        """
        self.session_factory = session_factory
        self.socketio = socketio_instance
        self.mail_service = MailService()
        self.is_running = False
        self.thread = None

    def start(self):
        """Démarre la boucle de synchronisation."""
        if self.is_running:
            return
        self.is_running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        logger.info("Thread de synchronisation IMAP lancé")

    def stop(self):
        """Arrête la boucle."""
        self.is_running = False

    def _run(self):
        """Boucle principale: toutes les 60s, synchronise les derniers emails."""
        from app.models.email import Email
        from app.services.conversation_service import ConversationService
        from sqlalchemy.exc import IntegrityError

        while self.is_running:
            db = self.session_factory()
            try:
                # Connexion IMAP
                if not self.mail_service.connect_imap():
                    logger.debug("Sync IMAP: impossible de se connecter, nouvelle tentative plus tard")
                    time.sleep(60)
                    continue

                # Sync dossier Envoyés: importer les réponses envoyées depuis Gmail (ou autre client)
                # pour les rattacher à la même conversation
                try:
                    sent_data_list = self.mail_service.fetch_emails(
                        folder=self.mail_service.sent_folder,
                        limit=50,
                        unread_only=False,
                    )
                    if sent_data_list:
                        conv_service = ConversationService(db)
                        for data in sent_data_list:
                            msg_id = data.get('message_id')
                            if not msg_id:
                                continue
                            if db.query(Email).filter_by(message_id=msg_id).first():
                                continue
                            data['folder'] = 'sent'
                            data['is_replied'] = True
                            data['sent_date'] = data.get('received_date')
                            try:
                                conv = conv_service.get_or_create_conversation(data)
                                # Si on a déjà créé un Email "mailpilot-xxx" pour ce envoi (depuis l'UI),
                                # mettre à jour son message_id au lieu de dupliquer
                                from datetime import timedelta
                                from app.utils.datetime_utils import now_paris
                                cutoff = now_paris() - timedelta(minutes=5)
                                existing = (
                                    db.query(Email)
                                    .filter(
                                        Email.conversation_id == conv.id,
                                        Email.message_id.like('mailpilot-%'),
                                        Email.received_date >= cutoff,
                                    )
                                    .order_by(Email.received_date.desc())
                                    .first()
                                )
                                if existing:
                                    existing.message_id = msg_id
                                    db.commit()
                                    conv_id = conv.id
                                else:
                                    conv_service.add_email_to_conversation(conv, data)
                                    db.commit()
                                    conv_id = getattr(conv, 'id', None)
                                    # Créer ou mettre à jour les contacts expéditeur / destinataire (tâche Celery)
                                    try:
                                        from app.tasks.contact_tasks import upsert_contact_task
                                        if data.get('sender_email'):
                                            upsert_contact_task.delay(data.get('sender_email'), display_name=data.get('sender_name'))
                                        if data.get('recipient_email'):
                                            upsert_contact_task.delay(data.get('recipient_email'), display_name=data.get('recipient_name'))
                                    except Exception:
                                        pass
                                if conv_id:
                                    try:
                                        self.socketio.emit('conversation_updated', {'conversation_id': conv_id})
                                    except Exception:
                                        pass
                            except IntegrityError:
                                db.rollback()
                except Exception as e:
                    logger.debug(f"Sync dossier Envoyés: {e}")

                # On ne prend que les derniers emails pour limiter la charge
                emails = (
                    db.query(Email)
                    .order_by(Email.received_date.desc())
                    .limit(200)
                    .all()
                )
                if not emails:
                    time.sleep(60)
                    continue

                # Pour chaque email, chercher le Message-ID dans la boîte
                for email_obj in emails:
                    msg_id = email_obj.message_id
                    if not msg_id:
                        continue
                    try:
                        ids = self.mail_service._find_ids_by_message_id(msg_id)
                    except Exception as e:
                        logger.debug(f"Sync IMAP: erreur recherche Message-ID {msg_id}: {e}")
                        continue

                    if not ids:
                        # Plus présent dans INBOX: probablement archivé/supprimé ailleurs
                        if not email_obj.is_processed:
                            email_obj.is_processed = True
                            db.commit()
                            try:
                                self.socketio.emit('email_removed', {'id': email_obj.id})
                            except Exception:
                                pass
                        continue

                    # Prendre le dernier ID correspondant
                    eid = ids[-1]
                    try:
                        status, data = self.mail_service.imap_connection.fetch(eid, '(FLAGS)')
                        if status != 'OK' or not data or not isinstance(data[0], tuple):
                            continue
                        flags_line = data[0][0].decode('utf-8', errors='ignore')
                        is_seen = '\\Seen' in flags_line
                        is_answered = '\\Answered' in flags_line

                        changed = False
                        if email_obj.is_read != is_seen:
                            email_obj.is_read = is_seen
                            changed = True
                        if not email_obj.is_replied and is_answered:
                            email_obj.is_replied = True
                            changed = True

                        if changed:
                            db.commit()
                            payload = {
                                'id': email_obj.id,
                                'is_read': email_obj.is_read,
                                'is_replied': email_obj.is_replied,
                                'is_processed': email_obj.is_processed,
                            }
                            try:
                                self.socketio.emit('email_updated', payload)
                            except Exception:
                                pass
                    except Exception as e:
                        logger.debug(f"Sync IMAP: erreur flags pour {eid}: {e}")

            except Exception as e:
                logger.error(f"Erreur dans le thread de synchronisation IMAP: {e}")
            finally:
                db.close()

            time.sleep(60)


def on_new_email(email_data):
    """Callback appelé lorsqu'un nouvel email arrive"""
    message_id = email_data.get('message_id')
    if not message_id:
        logger.warning("Email reçu sans message_id, ignoré")
        return

    # Filtre anti-boucle / anti-list / anti-spam (le plus tôt possible)
    if _should_ignore_incoming_email(email_data, config):
        logger.info(f"Email ignoré par les règles (message_id={message_id})")
        return
    
    # Créer une session DB pour vérifier si l'email existe déjà
    db = SessionLocal()
    try:
        # Vérifier si l'email a déjà été traité
        from app.models.email import Email
        existing_email = db.query(Email).filter_by(message_id=message_id).first()
        if existing_email:
            logger.debug(f"Email {message_id} déjà traité, ignoré")
            return
        
        logger.debug(f"Nouvel email reçu: {email_data.get('subject')}")
        
        # Émettre via WebSocket
        socketio.emit('email_received', {
            'message_id': message_id,
            'subject': email_data.get('subject'),
            'sender_email': email_data.get('sender_email'),
            'sender_name': email_data.get('sender_name'),
            'received_date': email_data.get('received_date').isoformat() if email_data.get('received_date') else None,
        })
        
        # Ajouter l'email à la base de données
        conversation_service = ConversationService(db)
        conversation = conversation_service.get_or_create_conversation(email_data)
        email = conversation_service.add_email_to_conversation(conversation, email_data)
        
        # Créer ou mettre à jour le contact expéditeur (tâche Celery)
        try:
            from app.tasks.contact_tasks import upsert_contact_task
            upsert_contact_task.delay(
                email_data.get('sender_email', ''),
                display_name=email_data.get('sender_name'),
            )
        except Exception as e:
            logger.debug("Planification upsert_contact_task: %s", e)
        
        # Lancer le traitement asynchrone (réponse, etc.)
        from app.tasks.email_tasks import process_email_task
        task = process_email_task.delay(email_data)

        # Lancer la classification AVANT OSINT, uniquement si la conversation n'est pas déjà classifiée
        try:
            from app.models.email_classification import EmailClassification
            from app.tasks.email_tasks import classify_conversation_task
            conv_id = getattr(email, 'conversation_id', None)
            if conv_id:
                exists = db.query(EmailClassification).filter_by(conversation_id=conv_id).first()
                if not exists:
                    classify_conversation_task.delay(conv_id)
        except Exception as e:
            logger.error(f"Impossible de planifier classify_conversation_task pour {message_id}: {e}")
        
        logger.debug(f"Tâches de traitement lancées (process + classification) pour {message_id}: {task.id}")
    except Exception as e:
        logger.error(f"Erreur lors du traitement de l'email {message_id}: {e}")
    finally:
        db.close()


def _should_ignore_incoming_email(email_data: dict, full_config: dict) -> bool:
    """
    Détermine si un email doit être ignoré (anti-boucle / anti-list / anti-spam).

    Règles:
    - Auto-Submitted présent (auto-replied / auto-generated)
    - List-Id présent (mailing list)
    - Precedence: bulk|list|junk
    - X-Spam-Flag: YES
    - expéditeur match ignore_senders (noreply, mailer-daemon, bounce, etc.)
    """
    try:
        rules = full_config.get('rules') or {}
        auto_rules = rules.get('auto_reply') or {}

        sender_email = (email_data.get('sender_email') or '').lower()
        ignore_senders = [s.lower() for s in (auto_rules.get('ignore_senders') or [])]
        if any(pat in sender_email for pat in ignore_senders):
            return True

        headers = email_data.get('headers') or {}

        for h in (auto_rules.get('ignore_if_headers_present') or []):
            if h in headers:
                return True

        ignore_if_header_matches = auto_rules.get('ignore_if_header_matches') or {}
        for header_name, blocked_values in ignore_if_header_matches.items():
            val = headers.get(header_name)
            if val is None:
                continue
            v = str(val).strip().lower()
            for b in (blocked_values or []):
                if v == str(b).strip().lower():
                    return True

        return False
    except Exception:
        # En cas de doute, on n'ignore pas (mais on évite de crasher)
        return False


def initialize_services():
    """Initialise les services au démarrage"""
    global imap_monitor, mailbox_sync
    
    try:
        mail_service = MailService()

        # Chargement initial (historique) via une tâche Celery dédiée
        try:
            from app.tasks.email_tasks import initial_mailbox_load_task
            initial_mailbox_load_task.delay()
            logger.info("Tâche Celery de chargement initial planifiée")
        except Exception as e:
            logger.error(f"Impossible de planifier la tâche initial_mailbox_load_task: {e}")

        # Monitoring temps réel
        imap_monitor = IMAPMonitor(mail_service, on_new_email)
        imap_monitor.start()
        logger.info("Monitoring IMAP démarré")

        mailbox_sync = MailboxSyncThread(SessionLocal, socketio)
        mailbox_sync.start()
    except Exception as e:
        logger.error(f"Erreur lors de l'initialisation du monitoring IMAP: {e}")

def shutdown_services(*_args, **_kwargs):
    """
    Arrête proprement les services (threads) au shutdown du process.

    Important: ne pas brancher ça sur teardown_appcontext (appelé après chaque requête),
    sinon on coupe le monitoring IMAP en permanence.
    """
    global imap_monitor, mailbox_sync
    try:
        if imap_monitor:
            imap_monitor.stop()
    except Exception:
        pass
    try:
        if mailbox_sync:
            mailbox_sync.stop()
    except Exception:
        pass


# Hook de shutdown process (systemd / Ctrl+C)
atexit.register(shutdown_services)
try:
    signal.signal(signal.SIGTERM, shutdown_services)
    signal.signal(signal.SIGINT, shutdown_services)
except Exception:
    # Certains environnements ne permettent pas toujours de définir les signaux
    pass


if __name__ == '__main__':
    """
    Point d'entrée principal de l'application
    
    Pour démarrer:
        python app.py
    
    Pour démarrer Celery (dans un terminal séparé):
        celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4
    """
    # Initialiser les services avant de démarrer le serveur (Flask 3.x n'a plus before_first_request)
    initialize_services()
    
    app_host = config.get('app', {}).get('host', '0.0.0.0')
    app_port = config.get('app', {}).get('port', 5000)
    app_debug = config.get('app', {}).get('debug', False)
    
    logger.info(f"Démarrage MailPilot sur {app_host}:{app_port}")
    socketio.run(app, host=app_host, port=app_port, debug=app_debug, allow_unsafe_werkzeug=True)
