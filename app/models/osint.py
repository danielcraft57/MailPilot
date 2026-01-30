"""
Modèle pour stocker les enrichissements OSINT.

On accroche l'OSINT à une Identity (adresse email), pas à un Email,
pour éviter de relancer les mêmes outils à chaque nouveau message.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship, backref

from .base import Base


class OsintEnrichment(Base):
    """
    Enrichissement OSINT associé à une identité (adresse email).

    Statuts:
    - pending: pas encore traité
    - running: en cours (sert de verrou)
    - done: terminé
    - error: erreur (on garde last_error)
    """

    __tablename__ = 'osint_enrichments'

    id = Column(Integer, primary_key=True)
    identity_id = Column(
        Integer,
        ForeignKey('identities.id', ondelete='CASCADE'),
        nullable=False,
        unique=True,
        index=True,
    )

    status = Column(String(20), nullable=False, default='pending', index=True)
    data = Column(JSON)
    last_error = Column(Text)

    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_date = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    identity = relationship(
        'Identity',
        backref=backref('osint', uselist=False, cascade='all, delete-orphan'),
        passive_deletes=True,
    )

    def __repr__(self):
        return f"<OsintEnrichment(id={self.id}, identity_id={self.identity_id}, status='{self.status}')>"

