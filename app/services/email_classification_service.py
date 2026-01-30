"""
Service de classification des emails (humain/robot, commercial, entreprise).
"""

from __future__ import annotations

from typing import Dict, Any, Optional

from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.email import Email, Conversation
from app.models.email_classification import EmailClassification


class EmailClassificationService:
    """
    Service métier chargé de classifier une conversation (basée sur le premier email).

    Règles principales (heuristiques simples pour commencer):
    - Déterminer si l'expéditeur est probablement un humain ou un robot
      (en-têtes Auto-Submitted, List-Id, Precedence, pattern noreply, etc.).
    - Déterminer si le message est commercial/marketing
      (List-Unsubscribe, Precedence: bulk, List-Id, mots-clés de sujet...).
    - Déduire l'entreprise à partir du domaine de l'adresse email.
    
    Note: La classification est faite sur le premier email de la conversation.
    """

    def __init__(self, db_session: Session):
        """
        Initialise le service de classification.

        :param db_session: session SQLAlchemy à utiliser pour les accès BDD.
        """
        self.db = db_session

    def classify_conversation(self, conversation: Conversation) -> EmailClassification:
        """
        Calcule (et persiste) la classification pour une conversation.
        Analyse le PREMIER email de la conversation (celui qui définit la nature de la conversation).
        Analyse TOUT : headers, corps (text + HTML), pièces jointes, sujet, expéditeur.

        :param conversation: instance de Conversation à classifier (doit avoir id et au moins un email).
        :returns: instance EmailClassification associée.

        Exemple d'utilisation:
            service = EmailClassificationService(db)
            classification = service.classify_conversation(conversation)
        """
        if not conversation.id:
            raise ValueError("La conversation doit être persistée (id non nul) pour être classifiée.")

        # Récupérer le premier email de la conversation (le plus ancien)
        first_email = (
            self.db.query(Email)
            .filter_by(conversation_id=conversation.id)
            .order_by(Email.received_date.asc())
            .first()
        )

        if not first_email:
            raise ValueError(f"Conversation {conversation.id} n'a aucun email associé.")

        headers: Dict[str, Any] = first_email.headers or {}
        subject: str = (first_email.subject or "").strip()
        body_text: str = (first_email.body_text or "").strip()
        body_html: str = (first_email.body_html or "").strip()
        attachments: list = (first_email.attachments or []) if hasattr(first_email, 'attachments') else []
        sender_email: str = (
            (first_email.sender_identity.email if first_email.sender_identity else "") or ""
        ).lower()

        domain = ""
        if "@" in sender_email:
            domain = sender_email.split("@", 1)[1]

        # Heuristiques de type d'expéditeur (analyse complète)
        is_robot, robot_score = self._is_probable_robot(
            headers, sender_email, subject, body_text, body_html, attachments
        )
        is_commercial, commercial_score = self._is_probable_commercial(
            headers, subject, domain, body_text, body_html, attachments
        )

        sender_type = "robot" if is_robot else "human"

        company_domain, company_name = self._guess_company(domain, headers, body_text, body_html)

        # Confiance globale très simple: moyenne des deux scores.
        scores = [robot_score, commercial_score]
        confidence = int(sum(scores) / len(scores)) if scores else None

        # Upsert robuste (race condition possible: plusieurs tâches sur la même conversation)
        row: Optional[EmailClassification] = (
            self.db.query(EmailClassification)
            .filter_by(conversation_id=conversation.id)
            .first()
        )
        if not row:
            row = EmailClassification(conversation_id=conversation.id)
            self.db.add(row)
            try:
                self.db.commit()
                self.db.refresh(row)
            except IntegrityError:
                # Une autre tâche a créé la ligne entre temps
                self.db.rollback()
                row = (
                    self.db.query(EmailClassification)
                    .filter_by(conversation_id=conversation.id)
                    .first()
                )
                if not row:
                    raise

        row.sender_type = sender_type
        row.is_commercial = is_commercial
        row.company_domain = company_domain
        row.company_name = company_name
        row.confidence = confidence

        try:
            self.db.commit()
            self.db.refresh(row)
        except IntegrityError:
            # Très rare, mais on reste safe
            self.db.rollback()
            row = (
                self.db.query(EmailClassification)
                .filter_by(conversation_id=conversation.id)
                .first()
            )
            if not row:
                raise
            row.sender_type = sender_type
            row.is_commercial = is_commercial
            row.company_domain = company_domain
            row.company_name = company_name
            row.confidence = confidence
            self.db.commit()
            self.db.refresh(row)

        logger.debug(
            "Conversation classifiée: id={}, sender_type={}, commercial={}, company={}, domain={}",
            conversation.id,
            row.sender_type,
            row.is_commercial,
            row.company_name,
            row.company_domain,
        )
        return row

    # --- Heuristiques internes -------------------------------------------------

    def _is_probable_robot(
        self,
        headers: Dict[str, Any],
        sender_email: str,
        subject: str = "",
        body_text: str = "",
        body_html: str = "",
        attachments: list = None,
    ) -> tuple[bool, int]:
        """
        Détermine si l'email est probablement envoyé par un robot.
        Analyse headers, expéditeur, sujet, corps, pièces jointes.

        :returns: (is_robot, score_de_confiance 0-100)
        """
        score = 0
        h = {k.lower(): str(v).lower() for k, v in (headers or {}).items()}
        subject_lower = subject.lower()
        body_text_lower = body_text.lower()
        body_html_lower = body_html.lower()
        attachments = attachments or []

        # Patterns typiques de robots / noreply dans l'adresse
        local_part = sender_email.split("@", 1)[0] if "@" in sender_email else sender_email
        robot_keywords = [
            "noreply",
            "no-reply",
            "no_reply",
            "notification",
            "notifications",
            "mailer-daemon",
            "postmaster",
            "bounce",
            "do-not-reply",
            "donotreply",
            "robot",
            "bot",
            "automated",
            "system",
            "service",
        ]
        if any(kw in local_part for kw in robot_keywords):
            score += 40

        # En-têtes automatiques
        auto_submitted = h.get("auto-submitted", "")
        if auto_submitted and auto_submitted not in ("no", "none"):
            score += 40

        if "list-id" in h:
            score += 30

        precedence = h.get("precedence", "")
        if precedence in ("bulk", "list", "junk"):
            score += 30

        x_autorespond = h.get("x-autorespond", "") or h.get("x-auto-response-suppress", "")
        if x_autorespond:
            score += 20

        # Headers X-Mailer, X-Mailer-Name, User-Agent (clients automatiques)
        x_mailer = h.get("x-mailer", "") or h.get("x-mailer-name", "")
        if x_mailer:
            mailer_lower = x_mailer.lower()
            if any(kw in mailer_lower for kw in ["mailchimp", "sendgrid", "mandrill", "postmark", "mailgun", "ses", "campaign"]):
                score += 30
            elif any(kw in mailer_lower for kw in ["outlook", "thunderbird", "apple mail", "gmail"]):
                score -= 10  # Client email classique = plutôt humain

        # Analyse du corps : patterns robotiques
        body_combined = f"{body_text_lower} {body_html_lower}"
        
        # Messages d'erreur système
        if any(phrase in body_combined for phrase in [
            "mail delivery failed",
            "delivery failure",
            "message not delivered",
            "undeliverable",
            "bounce",
            "mailer-daemon",
        ]):
            score += 50

        # Messages de confirmation automatiques
        if any(phrase in body_combined for phrase in [
            "this is an automated message",
            "ne pas répondre",
            "do not reply",
            "automatic reply",
            "out of office",
            "absence du bureau",
        ]):
            score += 30

        # Pièces jointes : beaucoup de PJ = souvent marketing/robot
        if len(attachments) > 3:
            score += 15

        # Clamp score
        score = max(0, min(100, score))
        return score >= 50, score

    def _is_probable_commercial(
        self,
        headers: Dict[str, Any],
        subject: str,
        domain: str,
        body_text: str = "",
        body_html: str = "",
        attachments: list = None,
    ) -> tuple[bool, int]:
        """
        Détermine si le message est probablement commercial/marketing.
        Analyse headers, sujet, corps, pièces jointes.

        :returns: (is_commercial, score_de_confiance 0-100)
        """
        score = 0
        h = {k.lower(): str(v).lower() for k, v in (headers or {}).items()}
        subject_lower = subject.lower()
        body_text_lower = body_text.lower()
        body_html_lower = body_html.lower()
        body_combined = f"{body_text_lower} {body_html_lower}"
        attachments = attachments or []

        # List-Unsubscribe / List-Id -> souvent newsletters ou campagnes
        if "list-unsubscribe" in h or "list-id" in h:
            score += 40

        precedence = h.get("precedence", "")
        if precedence in ("bulk", "list"):
            score += 30

        # Headers marketing typiques
        if "x-campaign-id" in h or "x-campaign" in h:
            score += 30

        # Mots-clés de sujet typiquement commerciaux (fr/en)
        commercial_keywords_subject = [
            "offre",
            "promotion",
            "promo",
            "soldes",
            "newsletter",
            "abonnement",
            "remise",
            "deal",
            "sale",
            "black friday",
            "cyber monday",
            "discount",
            "réduction",
            "code promo",
            "promo code",
            "livraison gratuite",
            "free shipping",
        ]
        if any(kw in subject_lower for kw in commercial_keywords_subject):
            score += 30

        # Mots-clés dans le corps (marketing)
        commercial_keywords_body = [
            "cliquez ici",
            "click here",
            "acheter maintenant",
            "buy now",
            "commander",
            "order now",
            "boutique en ligne",
            "online store",
            "paiement",
            "payment",
            "panier",
            "cart",
            "checkout",
            "livraison",
            "delivery",
            "satisfait ou remboursé",
            "money back",
            "garantie",
            "warranty",
            "abonnez-vous",
            "subscribe",
            "désabonnement",
            "unsubscribe",
        ]
        body_matches = sum(1 for kw in commercial_keywords_body if kw in body_combined)
        if body_matches > 0:
            score += min(30, body_matches * 5)  # Max 30 points pour plusieurs matches

        # Images marketing dans HTML (beaucoup d'images = souvent commercial)
        if body_html:
            img_count = body_html_lower.count("<img")
            if img_count > 3:
                score += 15

        # Liens vers réseaux sociaux (typique marketing)
        social_domains = ["facebook.com", "twitter.com", "instagram.com", "linkedin.com", "youtube.com"]
        if any(domain_social in body_combined for domain_social in social_domains):
            score += 10

        # Pièces jointes : PDF marketing, catalogues
        for att in attachments:
            att_name = (att.get("filename", "") or "").lower()
            if any(ext in att_name for ext in [".pdf", ".jpg", ".png"]):
                if any(kw in att_name for kw in ["catalogue", "catalog", "brochure", "flyer", "promo"]):
                    score += 20

        # Domaines gratuits: plutôt perso que commercial
        free_domains = {
            "gmail.com",
            "yahoo.com",
            "yahoo.fr",
            "hotmail.com",
            "outlook.com",
            "live.com",
            "live.fr",
            "icloud.com",
            "protonmail.com",
        }
        if domain and domain not in free_domains:
            # Domaine pro -> légère pénalité vers "commercial"
            score += 10

        score = max(0, min(100, score))
        return score >= 50, score

    def _guess_company(
        self,
        domain: str,
        headers: Dict[str, Any] = None,
        body_text: str = "",
        body_html: str = "",
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Devine l'entreprise à partir du domaine d'email, headers, et contenu.

        Exemple:
            "contact@danielcraft.fr" -> ("danielcraft.fr", "Danielcraft")
        """
        headers = headers or {}
        h = {k.lower(): str(v).lower() for k, v in headers.items()}
        body_combined = f"{body_text} {body_html}".lower()

        # 1. Essayer depuis le domaine
        company_domain = None
        company_name = None

        if domain:
            company_domain = domain
            # Extraire un nom lisible à partir du SLD
            base = domain.split(".", 1)[0]
            if base:
                cleaned = base.replace("-", " ").replace("_", " ").strip()
                if cleaned:
                    company_name = cleaned.title()

        # 2. Chercher dans les headers (From, Reply-To, Organization, X-Company)
        org_header = (
            h.get("organization", "")
            or h.get("x-company", "")
            or h.get("x-organization", "")
        )
        if org_header:
            company_name = org_header.strip().title()

        # 3. Chercher dans le corps (signature, footer)
        # Patterns typiques: "© 2024 Company Name", "Company Name - All rights reserved"
        import re
        copyright_patterns = [
            r"©\s*\d{4}\s+([A-Za-z0-9\s&-]+)",
            r"([A-Za-z0-9\s&-]+)\s*-\s*All rights reserved",
            r"([A-Za-z0-9\s&-]+)\s*Tous droits réservés",
        ]
        for pattern in copyright_patterns:
            match = re.search(pattern, body_combined, re.IGNORECASE)
            if match:
                potential_name = match.group(1).strip()
                if len(potential_name) > 3 and len(potential_name) < 50:
                    company_name = potential_name.title()
                    break

        return company_domain, company_name

