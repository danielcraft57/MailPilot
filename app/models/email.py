"""
Modèles pour la gestion des emails et conversations
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship

from .base import Base


class Email(Base):
    """
    Modèle représentant un email reçu ou envoyé
    """
    __tablename__ = 'emails'
    
    id = Column(Integer, primary_key=True)
    message_id = Column(String(255), unique=True, nullable=False, index=True)
    thread_id = Column(String(255), index=True)  # Pour grouper les conversations
    in_reply_to = Column(String(255))  # Message-ID de l'email auquel on répond
    # Dossier logique normalisé: inbox | sent | spam | trash
    folder = Column(String(20), nullable=False, default='inbox', index=True)
    
    # Identités expéditeur/destinataire (normalisation)
    sender_identity_id = Column(
        Integer,
        ForeignKey('identities.id', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    recipient_identity_id = Column(
        Integer,
        ForeignKey('identities.id', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    sender_identity = relationship('Identity', foreign_keys=[sender_identity_id])
    recipient_identity = relationship('Identity', foreign_keys=[recipient_identity_id])
    
    # Contenu
    subject = Column(String(500))
    body_text = Column(Text)
    body_html = Column(Text)
    
    # Métadonnées
    received_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    sent_date = Column(DateTime)
    is_read = Column(Boolean, default=False)
    is_replied = Column(Boolean, default=False)
    is_processed = Column(Boolean, default=False)
    
    # L'OSINT est stocké sur Identity (table osint_enrichments)
    
    # Réponse générée (relation one-to-one via Response.email_id)
    # Pas de FK ici pour éviter la relation circulaire
    # La relation est gérée depuis Response.email_id
    
    # Conversation
    conversation_id = Column(
        Integer,
        ForeignKey('conversations.id', ondelete='CASCADE'),
        nullable=True,
    )
    conversation = relationship(
        'Conversation',
        back_populates='emails',
        passive_deletes=True,
    )
    
    # Métadonnées supplémentaires
    headers = Column(JSON)  # Headers email complets
    attachments = Column(JSON)  # Liste des pièces jointes
    
    def __repr__(self):
        sender = self.sender_identity.email if self.sender_identity else '?'
        return f"<Email(id={self.id}, subject='{self.subject}', sender='{sender}')>"


class Conversation(Base):
    """
    Modèle représentant une conversation (thread d'emails)
    """
    __tablename__ = 'conversations'
    
    id = Column(Integer, primary_key=True)
    thread_id = Column(String(255), unique=True, nullable=False, index=True)
    
    # Participants
    sender_email = Column(String(255), nullable=False, index=True)
    sender_name = Column(String(255))
    recipient_email = Column(String(255), nullable=False)
    
    # Sujet de la conversation
    subject = Column(String(500))
    
    # Dates
    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_date = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_email_date = Column(DateTime)
    
    # Statut
    is_active = Column(Boolean, default=True)
    is_closed = Column(Boolean, default=False)
    
    # Compteurs
    email_count = Column(Integer, default=0)
    reply_count = Column(Integer, default=0)
    
    # Enrichissement
    osint_data = Column(JSON)  # Données OSINT sur l'expéditeur
    
    # Relations
    emails = relationship(
        'Email',
        back_populates='conversation',
        order_by='Email.received_date',
        cascade='all, delete-orphan',
        passive_deletes=True,
    )
    
    def __repr__(self):
        return f"<Conversation(id={self.id}, thread_id='{self.thread_id}', subject='{self.subject}')>"


class EmailThread(Base):
    """
    Modèle pour gérer les threads d'emails (relation parent-enfant)
    """
    __tablename__ = 'email_threads'
    
    id = Column(Integer, primary_key=True)
    parent_email_id = Column(
        Integer,
        ForeignKey('emails.id', ondelete='CASCADE'),
        nullable=True,
    )
    child_email_id = Column(
        Integer,
        ForeignKey('emails.id', ondelete='CASCADE'),
        nullable=False,
    )
    
    # Relation
    parent_email = relationship('Email', foreign_keys=[parent_email_id])
    child_email = relationship('Email', foreign_keys=[child_email_id])
    
    def __repr__(self):
        return f"<EmailThread(parent={self.parent_email_id}, child={self.child_email_id})>"
