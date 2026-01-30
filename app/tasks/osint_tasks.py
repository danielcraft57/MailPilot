"""
Tâches Celery pour l'enrichissement OSINT
"""

from celery import Task
from typing import Dict, Any, Optional
from loguru import logger
from pathlib import Path

from app.services.osint_service import OSINTService
from celery_app import celery


@celery.task
def run_osint_enrichment_task(email_address: str, sender_name: Optional[str] = None) -> Dict[str, Any]:
    """
    Tâche pour exécuter l'enrichissement OSINT
    
    Args:
        email_address: Adresse email à enrichir
        sender_name: Nom de l'expéditeur (optionnel)
    
    Returns:
        Données OSINT enrichies
    """
    config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
    osint_service = OSINTService(config_path)
    
    logger.debug(f"Début enrichissement OSINT pour {email_address}")
    result = osint_service.enrich_email_sender(email_address, sender_name)
    logger.debug(f"Enrichissement OSINT terminé pour {email_address}")
    
    return result
