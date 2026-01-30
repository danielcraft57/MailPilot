"""
Handlers WebSocket pour MailPilot
"""

from flask_socketio import SocketIO, emit
from flask import Flask, request
from sqlalchemy.orm import Session
from loguru import logger
from celery.result import AsyncResult
from celery_app import celery


socketio = None


def register_websocket_handlers(socketio_instance: SocketIO, app: Flask, db_session_factory):
    """
    Enregistre les handlers WebSocket
    
    Args:
        socketio_instance: Instance SocketIO
        app: Instance Flask
        db_session_factory: Factory pour créer des sessions DB
    """
    global socketio
    socketio = socketio_instance
    
    @socketio.on('connect')
    def handle_connect(auth=None):
        """Gère la connexion WebSocket"""
        logger.debug(f"Client WebSocket connecté: {request.sid}")
        emit('connected', {'status': 'ok'})
    
    @socketio.on('disconnect')
    def handle_disconnect():
        """Gère la déconnexion WebSocket"""
        logger.debug(f"Client WebSocket déconnecté: {request.sid}")
    
    @socketio.on('monitor_task')
    def handle_monitor_task(data):
        """
        Démarre le monitoring d'une tâche Celery
        
        Args:
            data: {task_id}
        """
        task_id = data.get('task_id')
        if not task_id:
            emit('task_error', {'error': 'Task ID manquant'})
            return
        
        def monitor():
            """Boucle de monitoring"""
            task = AsyncResult(task_id, app=celery)
            while True:
                try:
                    state = task.state
                    info = task.info
                    
                    if state == 'PROGRESS':
                        emit('task_progress', {
                            'task_id': task_id,
                            'state': state,
                            'progress': info.get('progress', 0),
                            'step': info.get('step', ''),
                        })
                    elif state == 'SUCCESS':
                        emit('task_complete', {
                            'task_id': task_id,
                            'state': state,
                            'result': info,
                        })
                        break
                    elif state == 'FAILURE':
                        emit('task_error', {
                            'task_id': task_id,
                            'state': state,
                            'error': str(info),
                        })
                        break
                    
                    import time
                    time.sleep(1)
                except Exception as e:
                    logger.error(f"Erreur monitoring tâche: {e}")
                    break
        
        # Lancer le monitoring dans un thread
        import threading
        thread = threading.Thread(target=monitor, daemon=True)
        thread.start()
    
    @socketio.on('get_conversations')
    def handle_get_conversations():
        """Récupère les conversations en temps réel"""
        db = db_session_factory()
        try:
            from app.models.email import Conversation
            conversations = db.query(Conversation).order_by(Conversation.updated_date.desc()).limit(20).all()
            
            emit('conversations', {
                'conversations': [{
                    'id': c.id,
                    'thread_id': c.thread_id,
                    'subject': c.subject,
                    'sender_email': c.sender_email,
                    'email_count': c.email_count,
                    'reply_count': c.reply_count,
                } for c in conversations]
            })
        finally:
            db.close()
