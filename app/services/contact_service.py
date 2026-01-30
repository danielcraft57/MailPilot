"""
Service de gestion des contacts et export vCard (CardDAV).
"""

from typing import Optional, List, Dict, Any
from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.models.contact import Contact
from app.utils.datetime_utils import now_paris


def _vcard_escape(value: str) -> str:
    """Échappe les caractères spéciaux vCard (\, ;, \\n, \\r)."""
    if not value:
        return ''
    return value.replace('\\', '\\\\').replace(';', '\\;').replace('\n', '\\n').replace('\r', '\\r')


def _contact_to_vcard(contact: Contact) -> str:
    """Génère une vCard 3.0 à partir d'un Contact (CardDAV)."""
    lines = ['BEGIN:VCARD', 'VERSION:3.0']
    fn = contact.display_name or contact.email
    lines.append('FN:' + _vcard_escape(fn))
    last = (contact.last_name or '').strip()
    first = (contact.first_name or '').strip()
    lines.append('N:' + _vcard_escape(last) + ';' + _vcard_escape(first) + ';;;')
    lines.append('EMAIL:' + _vcard_escape(contact.email))
    if contact.phone:
        lines.append('TEL:' + _vcard_escape(contact.phone))
    if contact.company:
        lines.append('ORG:' + _vcard_escape(contact.company))
    if contact.notes:
        lines.append('NOTE:' + _vcard_escape(contact.notes))
    if contact.data:
        import json
        try:
            lines.append('X-MAILPILOT-DATA:' + _vcard_escape(json.dumps(contact.data, ensure_ascii=False)[:2000]))
        except Exception:
            pass
    lines.append('END:VCARD')
    return '\r\n'.join(lines)


class ContactService:
    """
    Service pour gérer les contacts et l'export vCard (CardDAV).
    """

    def __init__(self, db_session: Session):
        self.db = db_session

    def get_or_create_by_email(
        self,
        email: str,
        display_name: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        company: Optional[str] = None,
        phone: Optional[str] = None,
        notes: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> Contact:
        """
        Récupère ou crée un contact par email. Met à jour les champs fournis si le contact existe.

        Returns:
            Contact associé
        """
        email = (email or '').strip().lower()
        if not email:
            raise ValueError("email requis")
        contact = self.db.query(Contact).filter_by(email=email).first()
        now = now_paris()
        if contact:
            if display_name is not None:
                contact.display_name = display_name
            if first_name is not None:
                contact.first_name = first_name
            if last_name is not None:
                contact.last_name = last_name
            if company is not None:
                contact.company = company
            if phone is not None:
                contact.phone = phone
            if notes is not None:
                contact.notes = notes
            if data is not None and isinstance(data, dict):
                contact.data = (contact.data or {}) | data
            contact.updated_date = now
            self.db.commit()
            self.db.refresh(contact)
            return contact
        contact = Contact(
            email=email,
            display_name=display_name or email,
            first_name=first_name,
            last_name=last_name,
            company=company,
            phone=phone,
            notes=notes,
            data=data,
        )
        self.db.add(contact)
        self.db.commit()
        self.db.refresh(contact)
        logger.debug("Contact créé: %s", email)
        return contact

    def list_contacts(
        self,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Contact]:
        """Liste les contacts avec recherche optionnelle (email, display_name, company)."""
        q = self.db.query(Contact)
        if search and search.strip():
            term = '%' + search.strip().lower() + '%'
            q = q.filter(
                or_(
                    Contact.email.ilike(term),
                    Contact.display_name.ilike(term),
                    Contact.company.ilike(term),
                    Contact.first_name.ilike(term),
                    Contact.last_name.ilike(term),
                )
            )
        q = q.order_by(Contact.updated_date.desc()).limit(limit).offset(offset)
        return q.all()

    def get_by_id(self, contact_id: int) -> Optional[Contact]:
        """Récupère un contact par id."""
        return self.db.query(Contact).filter_by(id=contact_id).first()

    def get_by_email(self, email: str) -> Optional[Contact]:
        """Récupère un contact par email."""
        return self.db.query(Contact).filter_by(email=(email or '').strip().lower()).first()

    def update(
        self,
        contact_id: int,
        display_name: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        company: Optional[str] = None,
        phone: Optional[str] = None,
        notes: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> Optional[Contact]:
        """Met à jour un contact. Les champs non fournis sont inchangés."""
        contact = self.get_by_id(contact_id)
        if not contact:
            return None
        if display_name is not None:
            contact.display_name = display_name
        if first_name is not None:
            contact.first_name = first_name
        if last_name is not None:
            contact.last_name = last_name
        if company is not None:
            contact.company = company
        if phone is not None:
            contact.phone = phone
        if notes is not None:
            contact.notes = notes
        if data is not None:
            contact.data = data if isinstance(data, dict) else (contact.data or {}) | (data or {})
        contact.updated_date = now_paris()
        self.db.commit()
        self.db.refresh(contact)
        return contact

    def delete(self, contact_id: int) -> bool:
        """Supprime un contact. Retourne True si supprimé."""
        contact = self.get_by_id(contact_id)
        if not contact:
            return False
        self.db.delete(contact)
        self.db.commit()
        return True

    def export_vcf(self, contact_ids: Optional[List[int]] = None) -> str:
        """
        Exporte les contacts en vCard 3.0 (CardDAV). Si contact_ids est None, exporte tous les contacts.
        """
        if contact_ids is not None:
            contacts = self.db.query(Contact).filter(Contact.id.in_(contact_ids)).all()
        else:
            contacts = self.db.query(Contact).order_by(Contact.email).all()
        return '\r\n'.join(_contact_to_vcard(c) for c in contacts)
