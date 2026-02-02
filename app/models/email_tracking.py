"""
Modèle pour les événements de tracking des emails envoyés (ouvertures, clics).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship

from .base import Base


class EmailTrackingEvent(Base):
    """
    Un événement de tracking (ouverture, clic, temps de lecture) lié à une réponse envoyée.
    """
    __tablename__ = 'email_tracking_events'

    id = Column(Integer, primary_key=True)
    response_id = Column(
        Integer,
        ForeignKey('responses.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    tracking_token = Column(String(64), nullable=False, index=True)
    event_type = Column(String(32), nullable=False, index=True)  # 'open', 'click', 'read_time'
    event_data = Column(JSON)  # ex: {"url": "..."} pour click, {"read_time": 42} pour read_time
    ip_address = Column(String(45))
    user_agent = Column(Text)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    response = relationship('Response', backref='tracking_events')

    def __repr__(self):
        return f"<EmailTrackingEvent(id={self.id}, response_id={self.response_id}, type={self.event_type})>"
