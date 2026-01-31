"""
Routes API REST pour MailPilot
"""

from flask import Flask, jsonify, request, render_template
from sqlalchemy.orm import Session
from typing import Dict, Any
from loguru import logger
from flask import Response as FlaskResponse
from app.models.email import Email, Conversation
from app.models.response import Response
from app.models.email_classification import EmailClassification
from app.models.contact import Contact
from app.services.contact_service import ContactService
from pathlib import Path
import yaml


def register_routes(app: Flask, db_session_factory):
    """
    Enregistre les routes API
    
    Args:
        app: Instance Flask
        db_session_factory: Factory pour créer des sessions DB
    """
    
    @app.route('/', methods=['GET'])
    def index():
        """Page d'accueil UI (dashboard temps réel)"""
        return render_template('index.html')

    @app.route('/favicon.ico', methods=['GET'])
    def favicon():
        """Favicon (évite le 404 en console)."""
        return ('', 204)
    
    @app.route('/api/health', methods=['GET'])
    def health():
        """Endpoint de santé"""
        return jsonify({'status': 'ok', 'service': 'mailpilot'})
    
    @app.route('/api/emails', methods=['GET'])
    def get_emails():
        """Récupère la liste des emails (inbox / envoyés / corbeille)."""
        db = db_session_factory()
        try:
            limit = request.args.get('limit', 50, type=int)
            folder = request.args.get('folder', 'inbox')

            query = db.query(Email)
            if folder == 'sent':
                query = query.filter(Email.folder == 'sent')
            elif folder == 'spam':
                query = query.filter(Email.folder == 'spam')
            elif folder == 'trash':
                query = query.filter(Email.folder == 'trash')
            else:
                query = query.filter(Email.folder == 'inbox')

            emails = query.order_by(Email.received_date.desc()).limit(limit).all()
            
            return jsonify({
                'emails': [{
                    'id': e.id,
                    'message_id': e.message_id,
                    'subject': e.subject,
                    'conversation_id': e.conversation_id,
                    'sender_email': (e.sender_identity.email if e.sender_identity else ''),
                    'sender_name': (e.sender_identity.display_name if e.sender_identity else ''),
                    'body_text': e.body_text,
                    'received_date': e.received_date.isoformat() if e.received_date else None,
                    'is_replied': e.is_replied,
                    'is_processed': e.is_processed,
                    'is_read': e.is_read,
                    'classification': ({
                        'sender_type': e.conversation.classification.sender_type,
                        'is_commercial': e.conversation.classification.is_commercial,
                        'company_name': e.conversation.classification.company_name,
                        'company_domain': e.conversation.classification.company_domain,
                        'confidence': e.conversation.classification.confidence,
                    } if (e.conversation and e.conversation.classification) else None),
                } for e in emails]
            })
        finally:
            db.close()
    
    @app.route('/api/conversations', methods=['GET'])
    def get_conversations():
        """Récupère la liste des conversations"""
        db = db_session_factory()
        try:
            limit = request.args.get('limit', 20, type=int)
            conversations = db.query(Conversation).order_by(Conversation.updated_date.desc()).limit(limit).all()
            
            return jsonify({
                'conversations': [{
                    'id': c.id,
                    'thread_id': c.thread_id,
                    'subject': c.subject,
                    'sender_email': c.sender_email,
                    'sender_name': c.sender_name,
                    'email_count': c.email_count,
                    'reply_count': c.reply_count,
                    'last_email_date': c.last_email_date.isoformat() if c.last_email_date else None,
                    'updated_date': c.updated_date.isoformat() if c.updated_date else None,
                } for c in conversations]
            })
        finally:
            db.close()
    
    @app.route('/api/conversations/<int:conversation_id>', methods=['GET'])
    def get_conversation(conversation_id: int):
        """Récupère une conversation avec son historique complet."""
        db = db_session_factory()
        try:
            from app.services.conversation_service import ConversationService
            conversation_service = ConversationService(db)
            limit = request.args.get('limit', 50, type=int)
            history = conversation_service.get_conversation_history(conversation_id, limit=limit)
            return jsonify({
                'conversation_id': conversation_id,
                'history': history
            })
        finally:
            db.close()

    # --- Contacts ---
    @app.route('/api/contacts', methods=['GET'])
    def list_contacts():
        """Liste les contacts avec recherche optionnelle (email, display_name, company)."""
        db = db_session_factory()
        try:
            search = request.args.get('search', '').strip() or None
            limit = min(request.args.get('limit', 50, type=int), 200)
            offset = request.args.get('offset', 0, type=int)
            svc = ContactService(db)
            contacts = svc.list_contacts(search=search, limit=limit, offset=offset)
            return jsonify({
                'contacts': [{
                    'id': c.id,
                    'email': c.email,
                    'display_name': c.display_name,
                    'first_name': c.first_name,
                    'last_name': c.last_name,
                    'company': c.company,
                    'phone': c.phone,
                    'notes': c.notes,
                    'data': c.data,
                    'created_date': c.created_date.isoformat() if c.created_date else None,
                    'updated_date': c.updated_date.isoformat() if c.updated_date else None,
                } for c in contacts]
            })
        finally:
            db.close()

    @app.route('/api/contacts/export/vcf', methods=['GET'])
    def export_contacts_vcf():
        """Exporte tous les contacts en vCard 3.0 (CardDAV). Fichier .vcf téléchargeable."""
        db = db_session_factory()
        try:
            svc = ContactService(db)
            vcf = svc.export_vcf()
            resp = FlaskResponse(vcf, mimetype='text/vcard; charset=utf-8')
            resp.headers['Content-Disposition'] = 'attachment; filename="mailpilot-contacts.vcf"'
            return resp
        finally:
            db.close()

    @app.route('/api/contacts', methods=['POST'])
    def create_contact():
        """Crée un contact. Body JSON: email (requis), display_name?, first_name?, last_name?, company?, phone?, notes?, data?."""
        db = db_session_factory()
        try:
            payload = request.get_json(silent=True) or {}
            email = (payload.get('email') or '').strip().lower()
            if not email:
                return jsonify({'error': 'email manquant'}), 400
            svc = ContactService(db)
            contact = svc.get_or_create_by_email(
                email=email,
                display_name=payload.get('display_name'),
                first_name=payload.get('first_name'),
                last_name=payload.get('last_name'),
                company=payload.get('company'),
                phone=payload.get('phone'),
                notes=payload.get('notes'),
                data=payload.get('data'),
            )
            return jsonify({
                'id': contact.id,
                'email': contact.email,
                'display_name': contact.display_name,
                'first_name': contact.first_name,
                'last_name': contact.last_name,
                'company': contact.company,
                'phone': contact.phone,
                'notes': contact.notes,
                'data': contact.data,
                'created_date': contact.created_date.isoformat() if contact.created_date else None,
                'updated_date': contact.updated_date.isoformat() if contact.updated_date else None,
            }), 201
        finally:
            db.close()

    @app.route('/api/contacts/<int:contact_id>', methods=['GET'])
    def get_contact(contact_id: int):
        """Récupère un contact par id."""
        db = db_session_factory()
        try:
            svc = ContactService(db)
            contact = svc.get_by_id(contact_id)
            if not contact:
                return jsonify({'error': 'Contact not found'}), 404
            return jsonify({
                'id': contact.id,
                'email': contact.email,
                'display_name': contact.display_name,
                'first_name': contact.first_name,
                'last_name': contact.last_name,
                'company': contact.company,
                'phone': contact.phone,
                'notes': contact.notes,
                'data': contact.data,
                'created_date': contact.created_date.isoformat() if contact.created_date else None,
                'updated_date': contact.updated_date.isoformat() if contact.updated_date else None,
            })
        finally:
            db.close()

    @app.route('/api/contacts/<int:contact_id>', methods=['PATCH'])
    def update_contact(contact_id: int):
        """Met à jour un contact. Body JSON: champs à modifier (display_name, first_name, last_name, company, phone, notes, data)."""
        db = db_session_factory()
        try:
            payload = request.get_json(silent=True) or {}
            svc = ContactService(db)
            contact = svc.update(
                contact_id,
                display_name=payload.get('display_name'),
                first_name=payload.get('first_name'),
                last_name=payload.get('last_name'),
                company=payload.get('company'),
                phone=payload.get('phone'),
                notes=payload.get('notes'),
                data=payload.get('data'),
            )
            if not contact:
                return jsonify({'error': 'Contact not found'}), 404
            return jsonify({
                'id': contact.id,
                'email': contact.email,
                'display_name': contact.display_name,
                'first_name': contact.first_name,
                'last_name': contact.last_name,
                'company': contact.company,
                'phone': contact.phone,
                'notes': contact.notes,
                'data': contact.data,
                'created_date': contact.created_date.isoformat() if contact.created_date else None,
                'updated_date': contact.updated_date.isoformat() if contact.updated_date else None,
            })
        finally:
            db.close()

    @app.route('/api/contacts/<int:contact_id>', methods=['DELETE'])
    def delete_contact(contact_id: int):
        """Supprime un contact."""
        db = db_session_factory()
        try:
            svc = ContactService(db)
            if not svc.delete(contact_id):
                return jsonify({'error': 'Contact not found'}), 404
            return jsonify({'success': True}), 204
        finally:
            db.close()
    
    @app.route('/api/emails/<int:email_id>', methods=['GET'])
    def get_email(email_id: int):
        """Récupère un email spécifique"""
        db = db_session_factory()
        try:
            email = db.query(Email).filter_by(id=email_id).first()
            if not email:
                return jsonify({'error': 'Email not found'}), 404
            
            email_data = {
                'id': email.id,
                'message_id': email.message_id,
                'subject': email.subject,
                'conversation_id': email.conversation_id,
                'sender_email': (email.sender_identity.email if email.sender_identity else ''),
                'sender_name': (email.sender_identity.display_name if email.sender_identity else ''),
                'body_text': email.body_text,
                'body_html': email.body_html,
                'received_date': email.received_date.isoformat() if email.received_date else None,
                'is_replied': email.is_replied,
                'is_read': email.is_read,
                # Compat front: on renvoie encore osint_data + un bloc osint plus riche
                'osint_data': (email.sender_identity.osint.data if getattr(email.sender_identity, 'osint', None) and email.sender_identity.osint.data else None),
                'osint': ({
                    'status': (email.sender_identity.osint.status if getattr(email.sender_identity, 'osint', None) else 'pending'),
                    'data': (email.sender_identity.osint.data if getattr(email.sender_identity, 'osint', None) else None),
                    'updated_date': (email.sender_identity.osint.updated_date.isoformat() if getattr(email.sender_identity, 'osint', None) and email.sender_identity.osint.updated_date else None),
                }),
                'classification': ({
                    'sender_type': email.conversation.classification.sender_type,
                    'is_commercial': email.conversation.classification.is_commercial,
                    'company_name': email.conversation.classification.company_name,
                    'company_domain': email.conversation.classification.company_domain,
                    'confidence': email.conversation.classification.confidence,
                } if (email.conversation and email.conversation.classification) else None),
            }
            
            # Ajouter la réponse si elle existe (via la relation)
            response_obj = email.response
            # Compat: si le backref a été créé comme liste dans une ancienne version
            if isinstance(response_obj, list):
                response_obj = response_obj[0] if response_obj else None

            if response_obj:
                response = response_obj
                email_data['response'] = {
                    'id': response.id,
                    'subject': response.subject,
                    'body': response.body_text,
                    'is_sent': response.is_sent,
                    'sent_date': response.sent_date.isoformat() if response.sent_date else None,
                }
            
            return jsonify(email_data)
        finally:
            db.close()

    @app.route('/api/responses/pending', methods=['GET'])
    def get_pending_responses():
        """Liste les réponses générées en attente de validation"""
        db = db_session_factory()
        try:
            responses = (
                db.query(Response)
                .filter_by(is_sent=False, is_approved=False)
                .order_by(Response.created_date.desc())
                .limit(50)
                .all()
            )
            return jsonify({
                'responses': [{
                    'id': r.id,
                    'email_id': r.email_id,
                    'subject': r.subject,
                    'body': r.body_text,
                    'template_used': r.template_used,
                    'created_date': r.created_date.isoformat() if r.created_date else None,
                } for r in responses]
            })
        finally:
            db.close()

    @app.route('/api/responses/<int:response_id>/approve-send', methods=['POST'])
    def approve_and_send_response(response_id: int):
        """
        Approuve une réponse et l'envoie.

        Body JSON optionnel:
        - subject: str (override)
        - body: str (override)
        """
        db = db_session_factory()
        try:
            response = db.query(Response).filter_by(id=response_id).first()
            if not response:
                return jsonify({'error': 'Response not found'}), 404
            if response.is_sent:
                return jsonify({'error': 'Response already sent'}), 400

            email = db.query(Email).filter_by(id=response.email_id).first()
            if not email:
                return jsonify({'error': 'Email not found'}), 404

            payload = request.get_json(silent=True) or {}
            subject = payload.get('subject') or response.subject or f"Re: {email.subject or ''}"
            body = payload.get('body') or response.body_text

            # Charger la config pour instancier MailService
            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
            with open(config_path, 'r') as f:
                _ = yaml.safe_load(f)

            from app.services.mail_service import MailService
            mail_service = MailService(str(config_path))
            ok = mail_service.send_email(
                to_email=(email.sender_identity.email if email.sender_identity else ''),
                subject=subject,
                body=body,
                reply_to_message_id=email.message_id
            )
            if not ok:
                return jsonify({'error': "Échec de l'envoi"}), 500

            response.is_approved = True
            response.is_sent = True
            from app.utils.datetime_utils import now_paris
            response.sent_date = now_paris()
            response.subject = subject
            response.body_text = body
            db.commit()

            return jsonify({'success': True, 'response_id': response.id})
        finally:
            db.close()

    @app.route('/api/osint/email', methods=['POST'])
    def osint_email():
        """
        Analyse OSINT simple d'une adresse email.
        Utilise OSINTService de façon synchrone (dev).
        """
        payload = request.get_json(silent=True) or {}
        email_address = (payload.get('email') or '').strip()
        if not email_address:
            return jsonify({'error': 'email manquant'}), 400

        config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        from app.services.osint_service import OSINTService
        service = OSINTService(str(config_path))
        data = service.enrich_email_sender(email_address)
        return jsonify(data)

    @app.route('/api/emails/<int:email_id>/mark-read', methods=['POST'])
    def mark_email_read(email_id: int):
        """Marque un email comme lu / non lu."""
        payload = request.get_json(silent=True) or {}
        read = bool(payload.get('read', True))
        db = db_session_factory()
        try:
            email = db.query(Email).filter_by(id=email_id).first()
            if not email:
                return jsonify({'error': 'Email not found'}), 404
            # Essayer de propager côté IMAP (best-effort, mais ne bloque pas la BDD)
            try:
                config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
                from app.services.mail_service import MailService
                mail_service = MailService(str(config_path))
                if read:
                    mail_service.mark_as_read_by_message_id(email.message_id)
                else:
                    mail_service.mark_as_unread_by_message_id(email.message_id)
            except Exception as e:
                logger.error(f"Erreur sync IMAP mark_read pour email {email_id}: {e}")

            # Toujours mettre à jour la base, même si IMAP a échoué
            email.is_read = read
            db.commit()
            return jsonify({'success': True, 'is_read': email.is_read})
        finally:
            db.close()

    @app.route('/api/emails/<int:email_id>/archive', methods=['POST'])
    def archive_email(email_id: int):
        """Archive un email (flag simple via is_processed)."""
        db = db_session_factory()
        try:
            email = db.query(Email).filter_by(id=email_id).first()
            if not email:
                return jsonify({'error': 'Email not found'}), 404
            # 1) Déplacer côté IMAP vers le dossier "processed"
            try:
                config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
                from app.services.mail_service import MailService
                mail_service = MailService(str(config_path))
                folder = mail_service.processed_folder
                ok = mail_service.move_to_folder_by_message_id(email.message_id, folder)
                if not ok:
                    return jsonify({'error': 'Impossible d\'archiver sur le serveur IMAP'}), 502
            except Exception as e:
                logger.error(f"Erreur sync IMAP archive pour email {email_id}: {e}")
                return jsonify({'error': 'Erreur lors de la synchronisation IMAP'}), 502

            # 2) Marquer en base comme traité
            email.is_processed = True
            db.commit()
            return jsonify({'success': True})
        finally:
            db.close()

    @app.route('/api/emails/<int:email_id>', methods=['DELETE'])
    def delete_email(email_id: int):
        """
        Supprime un email : tentative sur IMAP puis suppression en base.
        Si IMAP échoue (connexion, auth, etc.), l'email est quand même supprimé en base
        pour ne pas bloquer l'UI ; la réponse indique deleted_on_imap: false.
        """
        db = db_session_factory()
        try:
            email = db.query(Email).filter_by(id=email_id).first()
            if not email:
                return jsonify({'error': 'Email not found'}), 404
            message_id = email.message_id
            deleted_on_imap = False
            # 1) Tentative de suppression côté IMAP (ne pas bloquer si échec)
            try:
                config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
                from app.services.mail_service import MailService
                mail_service = MailService(str(config_path))
                deleted_on_imap = mail_service.delete_by_message_id(message_id)
                if not deleted_on_imap:
                    logger.warning(f"Delete IMAP échoué ou message introuvable pour email {email_id}")
            except Exception as e:
                logger.error(f"Erreur sync IMAP delete pour email {email_id}: {e}")

            # 2) Toujours supprimer en base pour que l'UI se mette à jour
            db.delete(email)
            db.commit()
            return jsonify({'success': True, 'deleted_on_imap': deleted_on_imap})
        except Exception as e:
            logger.error(f"Erreur suppression email {email_id} en base: {e}")
            db.rollback()
            return jsonify({'error': 'Erreur lors de la suppression'}), 500
        finally:
            db.close()

    @app.route('/api/emails/<int:email_id>/suggest-replies', methods=['GET'])
    def suggest_replies(email_id: int):
        """
        Génère des suggestions de réponse courtes via IA (Ollama).
        Renvoie 2 à 4 suggestions rapides style "Smart Reply".
        """
        db = db_session_factory()
        try:
            email = db.query(Email).filter_by(id=email_id).first()
            if not email:
                return jsonify({'error': 'Email not found', 'suggestions': []}), 404

            # Contexte pour Ollama
            sender = email.sender_identity.display_name if email.sender_identity and email.sender_identity.display_name else (email.sender_identity.email if email.sender_identity else 'quelqu\'un')
            subject = email.subject or ''
            body = (email.body_text or '')[:800]  # Limite pour ne pas surcharger

            # Prompt pour générer des réponses courtes
            prompt = f"""Tu es un assistant qui génère des suggestions de réponse courtes pour des emails professionnels.
L'email reçu vient de "{sender}" avec le sujet "{subject}".
Contenu de l'email:
---
{body}
---

Génère exactement 3 réponses courtes et professionnelles (max 15 mots chacune) que l'utilisateur pourrait envoyer.
Ces réponses doivent être variées : une positive, une neutre, une qui demande plus d'infos.
Réponds UNIQUEMENT avec les 3 suggestions, une par ligne, sans numérotation ni tirets.
Exemple:
Merci pour votre message, je reviens vers vous rapidement.
C'est noté, je vous tiens au courant.
Pouvez-vous me donner plus de détails ?"""

            try:
                config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
                from app.services.ollama_service import OllamaService
                ollama = OllamaService(str(config_path))
                # Override temporaire du timeout pour les suggestions (plus rapide)
                original_timeout = ollama.timeout
                ollama.timeout = 15
                ollama.max_tokens = 150
                
                response_text = ollama.generate_response(prompt)
                ollama.timeout = original_timeout
                
                if response_text:
                    # Parser les lignes
                    lines = [l.strip() for l in response_text.strip().split('\n') if l.strip()]
                    # Nettoyer les lignes (retirer les numéros, tirets, etc.)
                    suggestions = []
                    for line in lines[:4]:
                        # Retirer les préfixes comme "1.", "- ", etc.
                        clean = line.lstrip('0123456789.-) ').strip()
                        if clean and len(clean) > 5:
                            suggestions.append(clean)
                    
                    if suggestions:
                        return jsonify({'suggestions': suggestions[:4]})
            except Exception as e:
                logger.warning(f"Erreur génération suggestions IA pour email {email_id}: {e}")

            # Suggestions par défaut si Ollama échoue
            default_suggestions = [
                "Merci pour votre message, je vous réponds très vite.",
                "Bien reçu, je reviens vers vous.",
                "Pourriez-vous préciser votre demande ?"
            ]
            return jsonify({'suggestions': default_suggestions})
        finally:
            db.close()

    @app.route('/api/emails/send', methods=['POST'])
    def send_new_email():
        """
        Envoie un nouveau message (pas une réponse).
        Body JSON: to (requis), cc?, bcc?, subject, body.
        L'email apparaîtra dans Envoyés après la prochaine sync IMAP du dossier Sent.
        """
        payload = request.get_json(silent=True) or {}
        to_email = (payload.get('to') or '').strip()
        cc = (payload.get('cc') or '').strip() or None
        bcc = (payload.get('bcc') or '').strip() or None
        subject = (payload.get('subject') or '').strip() or 'Sans objet'
        body = (payload.get('body') or '').strip()
        if not to_email:
            return jsonify({'error': 'Destinataire (to) manquant'}), 400
        if not body:
            return jsonify({'error': 'Corps du message manquant'}), 400
        config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        from app.services.mail_service import MailService
        mail_service = MailService(str(config_path))
        ok = mail_service.send_email(to_email=to_email, subject=subject, body=body, cc=cc, bcc=bcc)
        if not ok:
            return jsonify({'error': "Échec de l'envoi"}), 500
        # Créer ou mettre à jour les contacts pour to, cc, bcc (tâche Celery)
        try:
            from app.tasks.contact_tasks import upsert_contact_task
            addresses = [a.strip().lower() for a in to_email.split(',') if a.strip()]
            if cc:
                addresses.extend(a.strip().lower() for a in cc.split(',') if a.strip())
            if bcc:
                addresses.extend(a.strip().lower() for a in bcc.split(',') if a.strip())
            for addr in set(addresses):
                upsert_contact_task.delay(addr)
        except Exception:
            pass
        return jsonify({'success': True})

    @app.route('/api/emails/<int:email_id>/reply', methods=['POST'])
    def reply_to_email(email_id: int):
        """
        Envoie une réponse à un email (réponse inline depuis l'UI).
        Crée aussi un Email (folder=sent) dans la conversation pour que toutes
        les réponses s'affichent à la suite (plusieurs réponses = plusieurs messages).

        Body JSON:
        - body: str
        - subject: str (optionnel)
        """
        from app.utils.datetime_utils import now_paris
        from uuid import uuid4

        payload = request.get_json(silent=True) or {}
        body = (payload.get('body') or '').strip()
        subject_override = (payload.get('subject') or '').strip()
        if not body:
            return jsonify({'error': 'body manquant'}), 400

        db = db_session_factory()
        try:
            email = db.query(Email).filter_by(id=email_id).first()
            if not email:
                return jsonify({'error': 'Email not found'}), 404

            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
            from app.services.mail_service import MailService
            mail_service = MailService(str(config_path))

            subject = subject_override or (f"Re: {email.subject}" if email.subject else "Re:")
            ok = mail_service.send_email(
                to_email=(email.sender_identity.email if email.sender_identity else ''),
                subject=subject,
                body=body,
                reply_to_message_id=email.message_id,
            )
            if not ok:
                return jsonify({'error': "Échec de l'envoi"}), 500

            # Marquer l'email comme répondu/lu
            email.is_replied = True
            email.is_read = True

            # Stocker la réponse en base (one-to-one) pour compat
            response = db.query(Response).filter_by(email_id=email.id).first()
            if not response:
                response = Response(email_id=email.id)
                db.add(response)
            response.subject = subject
            response.body_text = body
            response.is_approved = True
            response.is_sent = True
            response.sent_date = now_paris()

            # Créer un Email (folder=sent) dans la conversation pour que la réponse
            # apparaisse dans l'historique avec les autres messages envoyés
            now = now_paris()
            sent_message_id = 'mailpilot-' + uuid4().hex
            sent_email = Email(
                message_id=sent_message_id,
                thread_id=email.thread_id or email.message_id,
                in_reply_to=email.message_id,
                folder='sent',
                sender_identity_id=email.recipient_identity_id,
                recipient_identity_id=email.sender_identity_id,
                subject=subject,
                body_text=body,
                received_date=now,
                conversation_id=email.conversation_id,
                headers={},
            )
            db.add(sent_email)

            if email.conversation_id:
                conv = db.query(Conversation).filter_by(id=email.conversation_id).first()
                if conv:
                    conv.email_count += 1
                    conv.updated_date = now
                    conv.last_email_date = now

            db.commit()

            return jsonify({'success': True})
        finally:
            db.close()
