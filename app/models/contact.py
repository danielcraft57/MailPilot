"""
Modèle Contact : annuaire des adresses (réception, envoi, OSINT).
Une entrée par email, avec données enrichies (OSINT, vCard/CardDAV).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, JSON

from .base import Base


class Contact(Base):
    """
    Contact unique par adresse email.
    Alimenté à la réception / envoi de messages et par les tâches OSINT.
    Données exportables en vCard (CardDAV).
    """

    __tablename__ = 'contacts'

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    display_name = Column(String(255), index=True)
    first_name = Column(String(128))
    last_name = Column(String(128))
    company = Column(String(255))
    phone = Column(String(64))
    notes = Column(Text)
    data = Column(JSON)
    created_date = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_date = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Contact(id={self.id}, email='{self.email}')>"
