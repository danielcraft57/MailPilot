"""
Modèle pour la classification des emails (humain/robot, commercial, entreprise).
"""

from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
)
from sqlalchemy.orm import relationship, backref

from .base import Base


class EmailClassification(Base):
    """
    Classification métier d'une conversation (basée sur le premier email).

    Objectif:
    - savoir si la conversation vient d'un humain ou d'un robot
    - identifier s'il s'agit d'un message commercial/marketing
    - deviner l'entreprise associée (à partir du domaine d'email, des en-têtes, etc.)
    
    Note: La classification est sur la conversation (pas sur chaque email individuel),
    car c'est le premier message qui détermine la nature de la conversation.
    """

    __tablename__ = "email_classifications"

    id = Column(Integer, primary_key=True)

    # Lien 1-1 avec Conversation (pas Email)
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # Type d'expéditeur: human | robot | unknown
    sender_type = Column(String(20), nullable=False, default="unknown", index=True)

    # Email à caractère commercial / marketing ?
    is_commercial = Column(Boolean, nullable=False, default=False, index=True)

    # Entreprise devinée (domaine + nom lisible)
    company_domain = Column(String(255), index=True)
    company_name = Column(String(255), index=True)

    # Niveau de confiance global (0-100) sur la classification
    confidence = Column(Integer, nullable=True)

    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_date = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    conversation = relationship(
        "Conversation",
        backref=backref(
            "classification",
            uselist=False,
            cascade="all, delete-orphan",
        ),
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return (
            f"<EmailClassification(conversation_id={self.conversation_id}, "
            f"sender_type='{self.sender_type}', "
            f"is_commercial={self.is_commercial}, "
            f"company='{self.company_name}')>"
        )

