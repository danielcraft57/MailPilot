"""
Tâches Celery pour la gestion des contacts.
Création / mise à jour des contacts lors de la réception, de l'envoi et de l'enrichissement OSINT.
"""

from pathlib import Path
from typing import Optional, Dict, Any
from loguru import logger

from celery_app import celery
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.contact import Contact
from app.services.contact_service import ContactService


def _get_db_session():
    """Session DB pour les tâches Celery (même config que app.py)."""
    import yaml
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    db_url = config.get('database', {}).get('url', 'sqlite:///mailpilot.db')
    engine = create_engine(db_url)
    Session = sessionmaker(bind=engine)
    return Session()


@celery.task(name='contact_tasks.upsert_contact_task')
def upsert_contact_task(
    email: str,
    display_name: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    company: Optional[str] = None,
    phone: Optional[str] = None,
    notes: Optional[str] = None,
    data: Optional[Dict[str, Any]] = None,
):
    """
    Crée ou met à jour un contact par email.
    Appelé lors de la réception d'email, de l'envoi de nouveau message, ou après enrichissement OSINT.

    Args:
        email: Adresse email (requis)
        display_name: Nom d'affichage
        first_name, last_name, company, phone, notes: Champs vCard
        data: Données additionnelles (ex. OSINT) fusionnées avec l'existant
    """
    if not email or not str(email).strip():
        return
    email = str(email).strip().lower()
    session = _get_db_session()
    try:
        svc = ContactService(session)
        svc.get_or_create_by_email(
            email=email,
            display_name=display_name,
            first_name=first_name,
            last_name=last_name,
            company=company,
            phone=phone,
            notes=notes,
            data=data,
        )
        logger.debug("Contact upsert: %s", email)
    except Exception as e:
        logger.error("Erreur upsert_contact_task pour %s: %s", email, e)
    finally:
        session.close()
