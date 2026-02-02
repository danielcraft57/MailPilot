"""
Service de tracking des emails envoyés.

Gère le tracking des ouvertures (pixel), des clics sur les liens
et permet d'enregistrer un temps de lecture (read_time) via l'API.
"""

import re
import secrets
from html import escape
from typing import Optional
from urllib.parse import quote


class EmailTracker:
    """
    Service pour tracker les emails envoyés (ouvertures, clics).
    """

    def __init__(self, base_url: str = 'http://localhost:5000'):
        """
        Initialise le tracker.

        Args:
            base_url: URL de base de l'application (pour les liens de tracking).
        """
        self.base_url = base_url.rstrip('/')

    def generate_tracking_token(self) -> str:
        """
        Génère un token de tracking unique.

        Returns:
            Token unique (URL-safe).
        """
        return secrets.token_urlsafe(32)

    def inject_tracking_pixel(self, html_content: str, tracking_token: str) -> str:
        """
        Injecte un pixel de tracking invisible dans le HTML.

        Args:
            html_content: Contenu HTML de l'email.
            tracking_token: Token de tracking unique.

        Returns:
            HTML modifié avec le pixel de tracking.
        """
        tracking_url = f'{self.base_url}/track/pixel/{tracking_token}'
        tracking_pixel = f'<img src="{tracking_url}" width="1" height="1" style="display:none;" alt="" />'
        if '</body>' in html_content.lower():
            html_content = re.sub(
                r'</body>',
                f'{tracking_pixel}</body>',
                html_content,
                flags=re.IGNORECASE
            )
        else:
            html_content += tracking_pixel
        return html_content

    def track_links(self, html_content: str, tracking_token: str) -> str:
        """
        Modifie tous les liens dans le HTML pour ajouter le tracking.

        Args:
            html_content: Contenu HTML de l'email.
            tracking_token: Token de tracking unique.

        Returns:
            HTML modifié avec les liens trackés (redirection via /track/click/...).
        """
        def replace_link(match):
            full_tag = match.group(0)
            href = match.group(1)
            if any(href.lower().startswith(p) for p in ('mailto:', 'tel:', 'javascript:', '#')):
                return full_tag
            tracking_url = f'{self.base_url}/track/click/{tracking_token}'
            encoded_url = quote(href, safe='')
            new_href = f'{tracking_url}?url={encoded_url}'
            return full_tag.replace(f'href="{href}"', f'href="{new_href}"')

        link_pattern = r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>'
        return re.sub(link_pattern, replace_link, html_content, flags=re.IGNORECASE)

    def process_email_content(self, html_content: str, tracking_token: str) -> str:
        """
        Traite le contenu HTML pour ajouter le tracking complet (liens + pixel).

        Args:
            html_content: Contenu HTML de l'email.
            tracking_token: Token de tracking unique.

        Returns:
            HTML modifié avec tracking.
        """
        html_content = self.track_links(html_content, tracking_token)
        html_content = self.inject_tracking_pixel(html_content, tracking_token)
        return html_content

    def text_to_html(self, text_content: str) -> str:
        """
        Convertit un texte brut en HTML (pour pouvoir y injecter le tracking).

        Args:
            text_content: Contenu texte brut.

        Returns:
            Contenu HTML (échappé, <br>, URLs en liens).
        """
        html = escape(text_content)
        html = html.replace('\n', '<br>\n')
        url_pattern = r'(https?://[^\s<>"]+)'
        html = re.sub(url_pattern, r'<a href="\1">\1</a>', html)
        return f'<html><body>{html}</body></html>'
