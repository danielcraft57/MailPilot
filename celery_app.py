"""
Configuration Celery pour MailPilot
"""

from celery import Celery
from celery.signals import setup_logging
import sys
from pathlib import Path
import yaml

# Charger la configuration
config_path = Path(__file__).parent / 'config' / 'config.yaml'
with open(config_path, 'r') as f:
    config = yaml.safe_load(f)['celery']

# Créer l'instance Celery
celery = Celery(
    'mailpilot',
    broker=config['broker_url'],
    backend=config['result_backend']
)

# Configuration Celery
celery.conf.update(
    task_serializer=config['task_serializer'],
    result_serializer=config['result_serializer'],
    accept_content=config['accept_content'],
    timezone=config['timezone'],
    enable_utc=config['enable_utc'],
    task_track_started=True,
    task_time_limit=300,  # 5 minutes max par tâche
    task_soft_time_limit=240,  # 4 minutes soft limit
    worker_pool='solo' if sys.platform == 'win32' else 'threads',
    broker_connection_retry_on_startup=True,
    imports=(
        'app.tasks.email_tasks',
        'app.tasks.osint_tasks',
        'app.tasks.contact_tasks',
    ),
)


@setup_logging.connect
def config_celery_logging(*args, **kwargs):
    """Configure les logs Celery"""
    pass


def make_celery(app):
    """
    Configure Celery pour utiliser le contexte Flask
    
    Args:
        app: Instance de l'application Flask
    
    Returns:
        Instance Celery configurée
    """
    class ContextTask(celery.Task):
        """Permet à Celery d'accéder au contexte Flask"""
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    
    celery.Task = ContextTask
    return celery
