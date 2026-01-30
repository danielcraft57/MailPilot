"""
Modèles de données MailPilot
"""

from .base import Base
from .identity import Identity
from .email import Email, Conversation, EmailThread
from .email_classification import EmailClassification
from .osint import OsintEnrichment
from .response import Response, ResponseTemplate
from .contact import Contact

__all__ = [
    'Base',
    'Identity',
    'Email',
    'Conversation',
    'EmailThread',
    'EmailClassification',
    'OsintEnrichment',
    'Response',
    'ResponseTemplate',
    'Contact',
]
