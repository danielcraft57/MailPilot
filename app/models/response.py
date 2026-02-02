"""
Modèles pour les réponses générées
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship, backref

from .base import Base


class Response(Base):
    """
    Modèle représentant une réponse générée automatiquement
    """
    __tablename__ = 'responses'
    
    id = Column(Integer, primary_key=True)
    email_id = Column(
        Integer,
        ForeignKey('emails.id', ondelete='CASCADE'),
        nullable=False,
        unique=True,
    )
    
    # Contenu de la réponse
    subject = Column(String(500))
    body_text = Column(Text, nullable=False)
    body_html = Column(Text)
    
    # Métadonnées de génération
    template_used = Column(String(100))  # Template utilisé
    ollama_model = Column(String(100))  # Modèle Ollama utilisé
    generation_time = Column(Integer)  # Temps de génération en ms
    
    # Contexte utilisé
    v6_content_used = Column(Boolean, default=False)
    osint_data_used = Column(Boolean, default=False)
    context_summary = Column(Text)  # Résumé du contexte utilisé
    
    # Statut
    is_sent = Column(Boolean, default=False)
    sent_date = Column(DateTime)
    is_approved = Column(Boolean, default=False)  # Pour validation manuelle si besoin

    # Tracking (ouvertures, clics, temps de lecture)
    tracking_token = Column(String(64), unique=True, nullable=True, index=True)

    # Dates
    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    
    # Métadonnées de génération
    generation_metadata = Column(JSON)  # Prompt utilisé, tokens, etc.
    
    # Relation vers Email (one-to-one)
    email = relationship(
        'Email',
        backref=backref('response', uselist=False, cascade='all, delete-orphan'),
        passive_deletes=True,
    )
    
    def __repr__(self):
        return f"<Response(id={self.id}, email_id={self.email_id}, is_sent={self.is_sent})>"


class ResponseTemplate(Base):
    """
    Modèle pour les templates de réponses
    """
    __tablename__ = 'response_templates'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text)
    
    # Contenu du template
    subject_template = Column(String(500))
    body_template = Column(Text, nullable=False)
    
    # Variables disponibles dans le template
    variables = Column(JSON)  # Liste des variables disponibles
    
    # Configuration
    is_active = Column(Boolean, default=True)
    category = Column(String(50))  # commercial_response, devis_request, etc.
    
    # Dates
    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_date = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<ResponseTemplate(id={self.id}, name='{self.name}', category='{self.category}')>"
