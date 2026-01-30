"""
Modèles pour normaliser les identités (adresses email).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime

from .base import Base


class Identity(Base):
    """
    Identité email unique (adresse + nom d'affichage).

    Objectif:
    - éviter de répéter sender_email / recipient_email partout
    - permettre d'accrocher OSINT à une identité (et donc réutilisable entre emails)
    """

    __tablename__ = 'identities'

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    display_name = Column(String(255))

    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_date = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Identity(id={self.id}, email='{self.email}')>"

