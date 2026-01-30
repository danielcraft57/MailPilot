"""
Service de monitoring IMAP IDLE pour réception temps réel.

En cas d'échec du mode IDLE (non supporté ou refusé par le serveur),
bascule automatiquement en polling périodique.
"""

import imaplib
import email
import threading
import time
from typing import Callable
from loguru import logger
from .mail_service import MailService

# Intervalle de polling en secondes quand IDLE n'est pas utilisable
POLL_INTERVAL = 60
# Délai entre deux tentatives IDLE avant de considérer le fallback
IDLE_RETRY_BEFORE_POLL = 3
# Ne pas re-logger "Impossible d'entrer en mode IDLE" plus d'une fois par période (secondes)
IDLE_FAIL_LOG_THROTTLE = 300


class IMAPMonitor:
    """
    Monitor IMAP IDLE pour détecter les nouveaux emails en temps réel.
    Fallback en polling si le serveur ne supporte pas ou refuse IDLE.
    """

    def __init__(self, mail_service: MailService, callback: Callable):
        """
        Initialise le monitor IMAP.

        Args:
            mail_service: Instance du service mail
            callback: Fonction appelée lorsqu'un nouvel email arrive
        """
        self.mail_service = mail_service
        self.callback = callback
        self.is_running = False
        self.monitor_thread = None
        self.imap_connection = None
        self._use_polling = False
        self._idle_fail_count = 0
        self._last_idle_fail_log = 0.0

    def start(self):
        """Démarre le monitoring."""
        if self.is_running:
            logger.warning("Le monitoring est déjà en cours")
            return

        self.is_running = True
        self._use_polling = False
        self._idle_fail_count = 0
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        logger.info("Monitoring IMAP démarré")

    def stop(self):
        """Arrête le monitoring."""
        self.is_running = False
        if self.imap_connection:
            try:
                self.imap_connection.send(b'DONE\r\n')
                self.imap_connection.close()
                self.imap_connection.logout()
            except Exception:
                pass
            self.imap_connection = None
        logger.info("Monitoring IMAP arrêté")

    def _try_enter_idle(self) -> bool:
        """
        Envoie une commande IDLE correctement taguée et lit la continuation "+ idling".
        RFC 2177 impose un tag pour chaque commande client.

        Returns:
            True si le serveur a répondu "+ idling", False sinon.
        """
        try:
            tag = self.imap_connection._new_tag()
            self.imap_connection.send(tag + b' IDLE\r\n')
            if getattr(self.imap_connection, 'sock', None):
                self.imap_connection.sock.settimeout(15)
            # Lire jusqu'à obtenir la continuation "+ idling" (ou une ligne vide puis idling)
            deadline = time.time() + 15
            while time.time() < deadline:
                line = self.imap_connection.readline()
                if not line:
                    continue
                low = line.lower().strip()
                if b'+' in low and b'idling' in low:
                    return True
                if line.strip().startswith(tag):
                    return False
            return False
        except Exception:
            return False

    def _try_exit_idle_and_read_ok(self) -> None:
        """Envoie DONE puis lit la réponse taguée du serveur (obligatoire après DONE)."""
        try:
            self.imap_connection.send(b'DONE\r\n')
            self.imap_connection.readline()
        except Exception:
            pass

    def _monitor_loop(self):
        """Boucle principale : IDLE si possible, sinon polling."""
        while self.is_running:
            try:
                if not self.mail_service.connect_imap():
                    logger.error("Impossible de se connecter à IMAP, nouvelle tentative dans 30s")
                    time.sleep(30)
                    continue

                self.imap_connection = self.mail_service.imap_connection
                self.imap_connection.select(self.mail_service.inbox_folder)

                # Vérifier CAPABILITY une fois pour décider IDLE vs polling
                if not self._use_polling:
                    try:
                        typ, data = self.imap_connection.capability()
                        caps = (data[0].decode('ascii', errors='ignore').upper() if data else '') or ''
                        if 'IDLE' not in caps:
                            logger.info("Serveur IMAP sans IDLE, utilisation du polling")
                            self._use_polling = True
                    except Exception:
                        pass

                if self._use_polling:
                    self._poll_loop()
                    continue

                # Tentative d'entrée en mode IDLE (commande taguée)
                if not self._try_enter_idle():
                    self._idle_fail_count += 1
                    now = time.time()
                    if now - self._last_idle_fail_log >= IDLE_FAIL_LOG_THROTTLE:
                        logger.warning(
                            "Impossible d'entrer en mode IDLE (tentative %d), "
                            "basculage en polling dans 10s",
                            self._idle_fail_count,
                        )
                        self._last_idle_fail_log = now
                    if self._idle_fail_count >= IDLE_RETRY_BEFORE_POLL:
                        logger.info("Passage en mode polling (intervalle %ds)", POLL_INTERVAL)
                        self._use_polling = True
                    time.sleep(10)
                    continue

                self._idle_fail_count = 0
                logger.debug("Mode IDLE actif, attente de nouveaux emails...")

                # Attente des notifications IDLE
                while self.is_running:
                    try:
                        self.imap_connection.sock.settimeout(30)
                        response = self.imap_connection.readline()
                        if not response:
                            continue
                        if b'exists' in response.lower():
                            logger.debug("Nouvel email détecté (IDLE)")
                            self._try_exit_idle_and_read_ok()
                            self._process_new_emails()
                            if not self.is_running:
                                break
                            if not self._try_enter_idle():
                                break
                    except imaplib.IMAP4.abort:
                        logger.warning("Connexion IMAP interrompue, reconnexion...")
                        break
                    except Exception as e:
                        if self.is_running:
                            logger.debug(f"Sortie boucle IDLE: {e}")
                        break

            except Exception as e:
                logger.error("Erreur dans le monitoring: %s", e)
                if self.is_running:
                    time.sleep(30)

    def _poll_loop(self):
        """Boucle de polling quand IDLE n'est pas disponible."""
        last_seen: bytes = b''
        while self.is_running:
            try:
                if not self.mail_service.connect_imap():
                    time.sleep(30)
                    continue
                self.imap_connection = self.mail_service.imap_connection
                self.imap_connection.select(self.mail_service.inbox_folder)
                status, messages = self.imap_connection.search(None, 'UNSEEN')
                if status != 'OK' or not messages or not messages[0].strip():
                    time.sleep(POLL_INTERVAL)
                    continue
                current = messages[0].strip()
                if current != last_seen:
                    last_seen = current
                    self._process_new_emails()
            except Exception as e:
                logger.debug("Polling IMAP: %s", e)
            time.sleep(POLL_INTERVAL)
    
    def _process_new_emails(self):
        """Traite les nouveaux emails détectés"""
        try:
            # Rechercher les emails non lus
            status, messages = self.imap_connection.search(None, 'UNSEEN')
            if status != 'OK':
                return
            
            email_ids = messages[0].split()
            if not email_ids:
                return
            
            logger.debug(f"{len(email_ids)} nouveau(x) email(s) détecté(s)")
            
            # Récupérer chaque email
            for email_id in email_ids:
                try:
                    status, msg_data = self.imap_connection.fetch(email_id, '(RFC822)')
                    if status != 'OK':
                        continue
                    
                    raw_email = msg_data[0][1]
                    email_message = email.message_from_bytes(raw_email)
                    
                    # Parser l'email
                    email_data = self.mail_service._parse_email(email_message, email_id.decode())
                    # Les notifications temps réel ne concernent que la boîte de réception
                    email_data['folder'] = 'inbox'
                    
                    # Appeler le callback
                    self.callback(email_data)
                    
                except Exception as e:
                    logger.error(f"Erreur lors du traitement de l'email {email_id}: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"Erreur lors du traitement des nouveaux emails: {e}")
