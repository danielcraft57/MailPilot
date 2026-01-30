"""
Service de gestion des conversations et threading des emails
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from loguru import logger
from app.utils.datetime_utils import now_paris
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.email import Email, Conversation, EmailThread
from app.models.response import Response
from app.models.identity import Identity
from app.services.email_classification_service import EmailClassificationService


class ConversationService:
    """
    Service pour gérer les conversations et le threading des emails
    """
    
    def __init__(self, db_session: Session):
        """
        Initialise le service de conversations
        
        Args:
            db_session: Session SQLAlchemy
        """
        self.db = db_session
    
    def get_or_create_conversation(self, email_data: Dict[str, Any]) -> Conversation:
        """
        Récupère ou crée une conversation pour un email
        
        Args:
            email_data: Données de l'email
        
        Returns:
            Conversation associée
        """
        message_id = email_data.get('message_id')
        in_reply_to = email_data.get('in_reply_to')
        thread_id = email_data.get('thread_id')
        
        # Si c'est une réponse, trouver la conversation parente
        if in_reply_to:
            parent_email = self.db.query(Email).filter_by(message_id=in_reply_to).first()
            if parent_email and parent_email.conversation_id:
                conversation = self.db.query(Conversation).filter_by(id=parent_email.conversation_id).first()
                if conversation:
                    return conversation
        
        # Si un thread_id existe, chercher la conversation
        if thread_id:
            conversation = self.db.query(Conversation).filter_by(thread_id=thread_id).first()
            if conversation:
                return conversation
        
        # Créer une nouvelle conversation
        # Gérer la race condition : si deux threads créent la même conversation simultanément
        conversation = Conversation(
            thread_id=thread_id or message_id,
            sender_email=email_data.get('sender_email', ''),
            sender_name=email_data.get('sender_name'),
            recipient_email=email_data.get('recipient_email', ''),
            subject=email_data.get('subject', ''),
            created_date=now_paris(),
            updated_date=now_paris(),
            last_email_date=email_data.get('received_date', now_paris()),
            email_count=1,
        )
        
        self.db.add(conversation)
        try:
            self.db.commit()
            self.db.refresh(conversation)
            logger.debug(f"Nouvelle conversation créée: {conversation.thread_id}")
            return conversation
        except Exception as e:
            # Race condition : la conversation a été créée entre-temps par un autre thread
            self.db.rollback()
            # Réessayer de récupérer la conversation existante
            existing_conversation = self.db.query(Conversation).filter_by(
                thread_id=thread_id or message_id
            ).first()
            if existing_conversation:
                logger.debug(f"Conversation existante récupérée (race condition): {existing_conversation.thread_id}")
                return existing_conversation
            # Si toujours pas trouvée, relancer l'erreur
            raise
    
    def add_email_to_conversation(self, conversation: Conversation, email_data: Dict[str, Any]) -> Email:
        """
        Ajoute un email à une conversation
        
        Args:
            conversation: Conversation à laquelle ajouter l'email
            email_data: Données de l'email
        
        Returns:
            Email créé
        """
        # Vérifier si l'email existe déjà
        message_id = email_data.get('message_id')
        existing_email = self.db.query(Email).filter_by(message_id=message_id).first()
        if existing_email:
            return existing_email

        sender = self._get_or_create_identity(
            email_data.get('sender_email', ''),
            email_data.get('sender_name'),
        )
        recipient = self._get_or_create_identity(
            email_data.get('recipient_email', ''),
            email_data.get('recipient_name'),
        )
        
        # Créer l'email
        folder = (email_data.get('folder') or 'inbox').lower()
        email = Email(
            message_id=message_id,
            thread_id=conversation.thread_id,
            in_reply_to=email_data.get('in_reply_to'),
            sender_identity_id=sender.id,
            recipient_identity_id=recipient.id,
            subject=email_data.get('subject', ''),
            body_text=email_data.get('body_text', ''),
            body_html=email_data.get('body_html'),
            received_date=email_data.get('received_date', now_paris()),
            folder=folder,
            headers=email_data.get('headers', {}),
            conversation_id=conversation.id,
        )
        
        self.db.add(email)
        
        # Mettre à jour la conversation
        conversation.email_count += 1
        conversation.updated_date = now_paris()
        conversation.last_email_date = email_data.get('received_date', now_paris())
        
        self.db.commit()
        self.db.refresh(email)

        # La classification sera lancée en tâche Celery parallèle (pas ici pour ne pas bloquer)
        # Voir classify_email_task dans app/tasks/email_tasks.py

        logger.debug(f"Email ajouté à la conversation {conversation.thread_id}")
        return email

    def _get_or_create_identity(self, email_address: str, display_name: Optional[str] = None) -> Identity:
        """
        Récupère ou crée une identité email.
        Gère les doubles créations (race condition).
        """
        value = (email_address or '').strip().lower()
        if not value:
            value = 'unknown@local'

        ident = self.db.query(Identity).filter_by(email=value).first()
        if ident:
            # Mise à jour soft du nom si on a mieux
            if display_name and not ident.display_name:
                ident.display_name = display_name
                self.db.commit()
            return ident

        ident = Identity(email=value, display_name=display_name)
        self.db.add(ident)
        try:
            self.db.commit()
            self.db.refresh(ident)
            return ident
        except IntegrityError:
            self.db.rollback()
            ident = self.db.query(Identity).filter_by(email=value).first()
            if ident:
                return ident
            raise
    
    def get_conversation_history(self, conversation_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Récupère l'historique d'une conversation
        
        Args:
            conversation_id: ID de la conversation
            limit: Nombre maximum d'emails à récupérer
        
        Returns:
            Liste des emails de la conversation
        """
        conversation = self.db.query(Conversation).filter_by(id=conversation_id).first()
        if not conversation:
            return []
        
        # Tous les emails de la conversation (inbox + sent) pour avoir toutes les réponses
        emails = self.db.query(Email).filter_by(conversation_id=conversation_id)\
            .order_by(Email.received_date.desc())\
            .limit(limit)\
            .all()
        
        history = []
        for email in reversed(emails):  # Ordre chronologique (du plus ancien au plus récent)
            sender_email = email.sender_identity.email if email.sender_identity else ''
            sender_name = email.sender_identity.display_name if email.sender_identity else ''
            email_dict = {
                'id': email.id,
                'message_id': email.message_id,
                'subject': email.subject,
                'sender_email': sender_email,
                'sender_name': sender_name,
                'body_text': email.body_text,
                'received_date': email.received_date.isoformat() if email.received_date else None,
                'is_replied': email.is_replied,
                'folder': (email.folder or 'inbox').lower(),
            }
            
            # Ajouter la réponse si elle existe (via la relation)
            if email.response:
                response = email.response
                email_dict['response'] = {
                    'body': response.body_text,
                    'is_sent': response.is_sent,
                    'sent_date': response.sent_date.isoformat() if response.sent_date else None,
                }
            
            history.append(email_dict)
        
        return history
    
    def mark_email_as_replied(self, email_id: int, response_id: int):
        """
        Marque un email comme ayant reçu une réponse
        
        Args:
            email_id: ID de l'email
            response_id: ID de la réponse
        """
        email = self.db.query(Email).filter_by(id=email_id).first()
        if email:
            email.is_replied = True
            # La relation est gérée via Response.email_id, pas besoin de mettre à jour email.response_id
            self.db.commit()
            
            # Mettre à jour le compteur de réponses de la conversation
            if email.conversation_id:
                conversation = self.db.query(Conversation).filter_by(id=email.conversation_id).first()
                if conversation:
                    conversation.reply_count += 1
                    self.db.commit()
