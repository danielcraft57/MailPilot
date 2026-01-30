"""
Service de gestion des emails (IMAP/SMTP)
"""

import imaplib
import smtplib
import email
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import decode_header
from typing import List, Dict, Optional, Any
from datetime import datetime
from app.utils.datetime_utils import now_paris
from loguru import logger
import yaml
from pathlib import Path


class MailService:
    """
    Service pour la gestion des emails via IMAP et SMTP
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialise le service mail
        
        Args:
            config_path: Chemin vers le fichier de configuration
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)['mail']
        
        self.imap_host = self.config['imap_host']
        self.imap_port = self.config['imap_port']
        self.imap_ssl = self.config.get('imap_ssl', True)
        self.smtp_host = self.config['smtp_host']
        self.smtp_port = self.config['smtp_port']
        self.smtp_tls = self.config.get('smtp_tls', True)
        self.username = self.config['username']
        self.password = self.config['password']
        self.inbox_folder = self.config.get('inbox_folder', 'INBOX')
        self.sent_folder = self.config.get('sent_folder', 'Sent')
        self.processed_folder = self.config.get('processed_folder', 'Processed')
        self.spam_folder = self.config.get('spam_folder', 'Spam')
        self.trash_folder = self.config.get('trash_folder', 'Trash')
        
        self.imap_connection = None
        self.smtp_connection = None
    
    def connect_imap(self) -> bool:
        """
        Se connecte au serveur IMAP
        
        Returns:
            True si la connexion réussit
        """
        try:
            if self.imap_ssl:
                self.imap_connection = imaplib.IMAP4_SSL(self.imap_host, self.imap_port)
            else:
                self.imap_connection = imaplib.IMAP4(self.imap_host, self.imap_port)
            
            self.imap_connection.login(self.username, self.password)
            logger.debug(f"Connexion IMAP réussie à {self.imap_host}:{self.imap_port}")
            return True
        except Exception as e:
            logger.error(f"Erreur connexion IMAP: {e}")
            return False
    
    def connect_smtp(self) -> bool:
        """
        Se connecte au serveur SMTP
        
        Returns:
            True si la connexion réussit
        """
        try:
            self.smtp_connection = smtplib.SMTP(self.smtp_host, self.smtp_port)
            if self.smtp_tls:
                self.smtp_connection.starttls()
            self.smtp_connection.login(self.username, self.password)
            logger.debug(f"Connexion SMTP: {self.smtp_host}:{self.smtp_port}")
            return True
        except Exception as e:
            logger.error(f"Erreur connexion SMTP: {e}")
            return False
    
    def disconnect_imap(self):
        """Ferme la connexion IMAP"""
        if self.imap_connection:
            try:
                self.imap_connection.close()
                self.imap_connection.logout()
            except:
                pass
            self.imap_connection = None
    
    def disconnect_smtp(self):
        """Ferme la connexion SMTP"""
        if self.smtp_connection:
            try:
                self.smtp_connection.quit()
            except:
                pass
            self.smtp_connection = None
    
    def fetch_emails(self, folder: str = None, limit: int = 10, unread_only: bool = True) -> List[Dict[str, Any]]:
        """
        Récupère les emails depuis le serveur
        
        Args:
            folder: Dossier à lire (défaut: inbox_folder)
            limit: Nombre maximum d'emails à récupérer
            unread_only: Récupérer uniquement les non lus
        
        Returns:
            Liste des emails avec leurs métadonnées
        """
        if not self.imap_connection:
            if not self.connect_imap():
                return []
        
        folder = folder or self.inbox_folder
        normalized_folder = self._normalize_folder_name(folder)
        emails = []
        
        try:
            self.imap_connection.select(folder)
            
            # Rechercher les emails
            if unread_only:
                status, messages = self.imap_connection.search(None, 'UNSEEN')
            else:
                status, messages = self.imap_connection.search(None, 'ALL')
            
            if status != 'OK':
                logger.warning("Aucun email trouvé")
                return []
            
            email_ids = messages[0].split()
            email_ids = email_ids[-limit:] if len(email_ids) > limit else email_ids
            
            for email_id in email_ids:
                try:
                    status, msg_data = self.imap_connection.fetch(email_id, '(RFC822)')
                    if status != 'OK':
                        continue
                    
                    raw_email = msg_data[0][1]
                    email_message = email.message_from_bytes(raw_email)
                    
                    email_data = self._parse_email(email_message, email_id.decode())
                    email_data['folder'] = normalized_folder
                    emails.append(email_data)
                except Exception as e:
                    logger.error(f"Erreur lors du parsing de l'email {email_id}: {e}")
                    continue
            
            return emails
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des emails: {e}")
            return []

    def _normalize_folder_name(self, folder: str) -> str:
        """
        Normalise un nom de dossier IMAP vers inbox|sent|spam|trash.
        """
        if not folder:
            return 'inbox'
        name = folder.lower()
        sent = (self.sent_folder or '').lower()
        spam = (getattr(self, 'spam_folder', '') or '').lower()
        trash = (getattr(self, 'trash_folder', '') or '').lower()

        if sent and name.startswith(sent) or 'sent' in name or 'envoy' in name:
            return 'sent'
        if spam and name.startswith(spam) or 'spam' in name or 'junk' in name:
            return 'spam'
        if trash and name.startswith(trash) or 'trash' in name or 'corbeille' in name or 'deleted' in name:
            return 'trash'
        return 'inbox'
    
    def _parse_email(self, email_message: email.message.Message, email_id: str) -> Dict[str, Any]:
        """
        Parse un email et extrait les informations
        
        Args:
            email_message: Message email parsé
            email_id: ID de l'email sur le serveur
        
        Returns:
            Dictionnaire avec les données de l'email
        """
        # Décoder le sujet
        subject = self._decode_header(email_message.get('Subject', ''))
        
        # Décoder l'expéditeur (nom potentiellement encodé MIME)
        sender = email.utils.parseaddr(email_message.get('From', ''))
        sender_name_raw = sender[0] if sender[0] else ''
        sender_name = self._decode_header(sender_name_raw) if sender_name_raw else ''
        sender_email = sender[1] if sender[1] else ''
        
        # Décoder le destinataire (nom potentiellement encodé MIME)
        recipient = email.utils.parseaddr(email_message.get('To', ''))
        recipient_name_raw = recipient[0] if recipient[0] else ''
        recipient_name = self._decode_header(recipient_name_raw) if recipient_name_raw else ''
        recipient_email = recipient[1] if recipient[1] else ''
        
        # Message-ID et threading
        message_id = email_message.get('Message-ID', '').strip('<>')
        in_reply_to = email_message.get('In-Reply-To', '').strip('<>')
        references = email_message.get('References', '')

        # Thread-ID (fallback simple)
        # Objectif: grouper les réponses dans une conversation stable.
        # - Si l'email répond à un message, on utilise In-Reply-To
        # - Sinon, si References contient des Message-ID, on prend le premier
        # - Sinon, on tombe sur le Message-ID courant
        thread_id = ''
        try:
            if in_reply_to:
                thread_id = in_reply_to
            elif references:
                # References est souvent une liste de <msgid> séparés par des espaces
                ref = references.replace('\r', ' ').replace('\n', ' ').strip()
                ref = ref.replace('<', '').replace('>', ' ')
                first = ref.split()[0] if ref.split() else ''
                thread_id = first
        except Exception:
            thread_id = ''
        if not thread_id:
            thread_id = message_id
        
        # Date
        date_str = email_message.get('Date', '')
        received_date = None
        if date_str:
            try:
                received_date = email.utils.parsedate_to_datetime(date_str)
            except Exception:
                received_date = now_paris()
        else:
            received_date = now_paris()
        
        # Corps de l'email
        body_text = ''
        body_html = ''
        
        if email_message.is_multipart():
            for part in email_message.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get('Content-Disposition', ''))
                
                if 'attachment' not in content_disposition:
                    if content_type == 'text/plain':
                        body_text = self._get_body(part)
                    elif content_type == 'text/html':
                        body_html = self._get_body(part)
        else:
            content_type = email_message.get_content_type()
            if content_type == 'text/plain':
                body_text = self._get_body(email_message)
            elif content_type == 'text/html':
                body_html = self._get_body(email_message)
        
        # Headers complets
        headers = {}
        for key, value in email_message.items():
            headers[key] = value
        
        return {
            'email_id': email_id.decode() if isinstance(email_id, bytes) else email_id,
            'message_id': message_id,
            'thread_id': thread_id,
            'in_reply_to': in_reply_to,
            'references': references,
            'subject': subject,
            'sender_email': sender_email,
            'sender_name': sender_name,
            'recipient_email': recipient_email,
            'recipient_name': recipient_name,
            'body_text': body_text,
            'body_html': body_html,
            'received_date': received_date,
            'headers': headers,
        }
    
    def _decode_header(self, header: str) -> str:
        """Décode un header email"""
        decoded_parts = decode_header(header)
        decoded_string = ''
        for part, encoding in decoded_parts:
            if isinstance(part, bytes):
                decoded_string += part.decode(encoding or 'utf-8', errors='ignore')
            else:
                decoded_string += part
        return decoded_string
    
    def _get_body(self, part: email.message.Message) -> str:
        """Extrait le corps d'un message"""
        try:
            payload = part.get_payload(decode=True)
            charset = part.get_content_charset() or 'utf-8'
            return payload.decode(charset, errors='ignore')
        except:
            return ''
    
    def send_email(self, to_email: str, subject: str, body: str, body_html: Optional[str] = None,
                   reply_to_message_id: Optional[str] = None,
                   cc: Optional[str] = None, bcc: Optional[str] = None) -> bool:
        """
        Envoie un email.

        Args:
            to_email: Adresse(s) destinataire(s), séparées par des virgules
            subject: Sujet de l'email
            body: Corps texte de l'email
            body_html: Corps HTML (optionnel)
            reply_to_message_id: Message-ID si réponse
            cc: Adresses en copie, séparées par des virgules (optionnel)
            bcc: Adresses en copie cachée, séparées par des virgules (optionnel)

        Returns:
            True si l'envoi réussit
        """
        if not self.smtp_connection:
            if not self.connect_smtp():
                return False

        to_email = (to_email or '').strip()
        if not to_email:
            return False

        try:
            msg = MIMEMultipart('alternative')
            msg['From'] = self.username
            msg['To'] = to_email
            msg['Subject'] = subject
            if cc and cc.strip():
                msg['Cc'] = cc.strip()
            if bcc and bcc.strip():
                msg['Bcc'] = bcc.strip()

            if reply_to_message_id:
                msg['In-Reply-To'] = reply_to_message_id
                msg['References'] = reply_to_message_id

            part_text = MIMEText(body, 'plain', 'utf-8')
            msg.attach(part_text)
            if body_html:
                part_html = MIMEText(body_html, 'html', 'utf-8')
                msg.attach(part_html)

            self.smtp_connection.send_message(msg)
            logger.debug(f"Email envoyé à {to_email} avec le sujet '{subject}'")
            return True
        except Exception as e:
            logger.error(f"Erreur lors de l'envoi de l'email: {e}")
            return False
    
    def mark_as_read(self, email_id: str) -> bool:
        """
        Marque un email comme lu
        
        Args:
            email_id: ID de l'email sur le serveur
        
        Returns:
            True si l'opération réussit
        """
        if not self.imap_connection:
            return False
        
        try:
            self.imap_connection.store(email_id, '+FLAGS', '\\Seen')
            return True
        except Exception as e:
            logger.error(f"Erreur lors du marquage comme lu: {e}")
            return False
    
    def move_to_folder(self, email_id: str, folder: str) -> bool:
        """
        Déplace un email vers un dossier
        
        Args:
            email_id: ID de l'email sur le serveur
            folder: Nom du dossier de destination
        
        Returns:
            True si l'opération réussit
        """
        if not self.imap_connection:
            return False
        
        try:
            # Créer le dossier s'il n'existe pas
            self.imap_connection.create(folder)
        except:
            pass  # Le dossier existe déjà
        
        try:
            self.imap_connection.copy(email_id, folder)
            self.imap_connection.store(email_id, '+FLAGS', '\\Deleted')
            self.imap_connection.expunge()
            return True
        except Exception as e:
            logger.error(f"Erreur lors du déplacement: {e}")
            return False

    def _ensure_imap_selected(self, folder: Optional[str] = None) -> bool:
        """
        Sélectionne un dossier IMAP (INBOX par défaut) en s'assurant que la connexion est ouverte.
        
        Args:
            folder: Dossier à sélectionner (défaut: inbox_folder)
        
        Returns:
            True si la sélection réussit
        """
        if not self.imap_connection:
            if not self.connect_imap():
                return False
        try:
            self.imap_connection.select(folder or self.inbox_folder)
            return True
        except Exception as e:
            logger.error(f"Erreur sélection dossier IMAP: {e}")
            return False

    def _find_ids_by_message_id(self, message_id: str) -> list[str]:
        """
        Cherche les IDs IMAP correspondant à un Message-ID.
        
        Args:
            message_id: Header Message-ID sans chevrons.
        
        Returns:
            Liste d'IDs IMAP (peut être vide)
        """
        if not message_id:
            return []
        if not self._ensure_imap_selected(self.inbox_folder):
            return []
        try:
            # Rechercher sur le header Message-ID
            status, data = self.imap_connection.search(
                None, 'HEADER', 'Message-ID', f'"{message_id}"'
            )
            if status != 'OK' or not data or not data[0]:
                return []
            return data[0].split()
        except Exception as e:
            logger.error(f"Erreur recherche Message-ID {message_id}: {e}")
            return []

    def mark_as_read_by_message_id(self, message_id: str) -> bool:
        """
        Marque comme lu tous les emails correspondant à un Message-ID.
        """
        ids = self._find_ids_by_message_id(message_id)
        if not ids:
            return False
        ok = True
        for eid in ids:
            try:
                self.imap_connection.store(eid, '+FLAGS', '\\Seen')
            except Exception as e:
                ok = False
                logger.error(f"Erreur mark-as-read IMAP pour {eid}: {e}")
        return ok

    def mark_as_unread_by_message_id(self, message_id: str) -> bool:
        """
        Marque comme non lu tous les emails correspondant à un Message-ID.
        """
        ids = self._find_ids_by_message_id(message_id)
        if not ids:
            return False
        ok = True
        for eid in ids:
            try:
                self.imap_connection.store(eid, '-FLAGS', '\\Seen')
            except Exception as e:
                ok = False
                logger.error(f"Erreur mark-as-unread IMAP pour {eid}: {e}")
        return ok

    def delete_by_message_id(self, message_id: str) -> bool:
        """
        Supprime sur le serveur IMAP tous les emails correspondant à un Message-ID.
        """
        ids = self._find_ids_by_message_id(message_id)
        if not ids:
            return False
        ok = True
        for eid in ids:
            try:
                self.imap_connection.store(eid, '+FLAGS', '\\Deleted')
            except Exception as e:
                ok = False
                logger.error(f"Erreur suppression IMAP pour {eid}: {e}")
        try:
            self.imap_connection.expunge()
        except Exception:
            pass
        return ok

    def move_to_folder_by_message_id(self, message_id: str, folder: str) -> bool:
        """
        Déplace sur le serveur IMAP les emails correspondant à un Message-ID.
        
        Args:
            message_id: Header Message-ID
            folder: Dossier de destination
        """
        ids = self._find_ids_by_message_id(message_id)
        if not ids:
            return False
        ok = True
        # S'assurer que le dossier existe
        try:
            if self._ensure_imap_selected(self.inbox_folder):
                try:
                    self.imap_connection.create(folder)
                except Exception:
                    pass
        except Exception:
            return False
        for eid in ids:
            try:
                self.imap_connection.copy(eid, folder)
                self.imap_connection.store(eid, '+FLAGS', '\\Deleted')
            except Exception as e:
                ok = False
                logger.error(f"Erreur déplacement IMAP pour {eid}: {e}")
        try:
            self.imap_connection.expunge()
        except Exception:
            pass
        return ok
