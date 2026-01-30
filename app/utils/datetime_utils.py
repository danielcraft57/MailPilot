"""
Utilitaires de date/heure pour MailPilot.
Toutes les dates créées par l'application utilisent le fuseau Europe/Paris.
"""

from datetime import datetime
from zoneinfo import ZoneInfo


def now_paris() -> datetime:
    """
    Heure courante en Europe/Paris (naive pour stockage DB).
    Utilisé pour les dates créées par l'app (réponses envoyées, conversations, etc.)
    afin que l'affichage côté client soit correct (heure de Paris).

    Returns:
        datetime: Date/heure Paris sans tzinfo (naive), pour stockage SQLAlchemy.
    """
    return datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
