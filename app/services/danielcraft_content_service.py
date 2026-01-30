"""
Service pour extraire et utiliser le contenu de danielcraft.fr comme contexte
"""

from pathlib import Path
from typing import Optional, Dict, Any, List
from loguru import logger
import yaml
import requests
from urllib.parse import urljoin, urlparse

# BeautifulSoup avec parser natif (pas besoin de lxml)
try:
    from bs4 import BeautifulSoup
    # Essayer d'utiliser lxml si disponible, sinon html.parser natif
    try:
        from lxml import etree
        HTML_PARSER = 'lxml'
    except ImportError:
        HTML_PARSER = 'html.parser'
        logger.info("lxml non disponible, utilisation du parser HTML natif")
except ImportError:
    BeautifulSoup = None
    HTML_PARSER = None
    logger.warning("BeautifulSoup non disponible, certaines fonctionnalités seront limitées")


class DanielcraftContentService:
    """
    Service pour extraire le contenu marketing depuis danielcraft.fr
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialise le service danielcraft
        
        Args:
            config_path: Chemin vers le fichier de configuration
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            self.danielcraft_config = config.get('danielcraft', {})
        
        self.enabled = self.danielcraft_config.get('enabled', True)
        self.base_url = self.danielcraft_config.get('base_url', 'https://danielcraft.fr')
        self.pages = self.danielcraft_config.get('pages', ['index', 'processus'])
        self.sections = self.danielcraft_config.get('sections', ['services', 'portfolio', 'about'])
        self.timeout = self.danielcraft_config.get('timeout', 10)
        self.cache_ttl = self.danielcraft_config.get('cache_ttl', 3600)  # 1 heure par défaut
        
        self.content_cache = {}
        self.cache_timestamps = {}
        
        if self.enabled:
            self._load_content()
    
    def _load_content(self):
        """Charge le contenu depuis danielcraft.fr"""
        if BeautifulSoup is None:
            logger.warning("BeautifulSoup non disponible, impossible de charger le contenu")
            return
        
        for page in self.pages:
            try:
                # Construire l'URL complète
                if page == 'index':
                    url = f"{self.base_url}/"
                else:
                    url = f"{self.base_url}/{page}"
                
                content = self._fetch_and_extract_content(url)
                if content:
                    self.content_cache[page] = content
                    self.cache_timestamps[page] = self._get_current_timestamp()
                    logger.info(f"Contenu chargé depuis {url}")
                else:
                    logger.warning(f"Impossible de charger le contenu depuis {url}")
            except Exception as e:
                logger.error(f"Erreur lors du chargement de {page}: {e}")
    
    def _get_current_timestamp(self) -> float:
        """Retourne le timestamp actuel"""
        import time
        return time.time()
    
    def _is_cache_valid(self, page: str) -> bool:
        """Vérifie si le cache est encore valide"""
        if page not in self.cache_timestamps:
            return False
        
        elapsed = self._get_current_timestamp() - self.cache_timestamps[page]
        return elapsed < self.cache_ttl
    
    def _fetch_and_extract_content(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Récupère et extrait le contenu depuis une URL
        
        Args:
            url: URL à récupérer
        
        Returns:
            Dictionnaire avec le contenu extrait ou None
        """
        try:
            # Récupérer la page
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            response = requests.get(url, timeout=self.timeout, headers=headers)
            response.raise_for_status()
            
            # Parser le HTML
            soup = BeautifulSoup(response.text, HTML_PARSER or 'html.parser')
            return self._extract_content_from_soup(soup)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Erreur lors de la récupération de {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Erreur lors de l'extraction du contenu de {url}: {e}")
            return None
    
    def _extract_content_from_soup(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extrait le contenu pertinent depuis un objet BeautifulSoup
        
        Args:
            soup: Objet BeautifulSoup parsé
        
        Returns:
            Dictionnaire avec le contenu extrait
        """
        content = {
            'title': '',
            'description': '',
            'services': [],
            'portfolio': [],
            'about': '',
            'contact': {},
            'hero': '',
        }
        
        # Extraire le titre
        title_tag = soup.find('title')
        if title_tag:
            content['title'] = title_tag.get_text().strip()
        
        # Extraire la meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc:
            content['description'] = meta_desc.get('content', '').strip()
        
        # Extraire le hero (section principale)
        hero_section = soup.find('section', class_=lambda x: x and 'hero' in x.lower()) or \
                      soup.find('div', class_=lambda x: x and 'hero' in x.lower()) or \
                      soup.find('h1')
        if hero_section:
            hero_text = hero_section.get_text(separator=' ', strip=True)
            content['hero'] = hero_text[:500]  # Limiter à 500 caractères
        
        # Extraire les sections selon la configuration
        for section in self.sections:
            section_content = self._extract_section(soup, section)
            if section_content:
                content[section] = section_content
        
        return content
    
    def _extract_section(self, soup: BeautifulSoup, section_name: str) -> Any:
        """
        Extrait une section spécifique du HTML
        
        Args:
            soup: BeautifulSoup object
            section_name: Nom de la section à extraire
        
        Returns:
            Contenu de la section
        """
        # Rechercher par ID
        section = soup.find(id=section_name)
        
        # Rechercher par classe (plusieurs variantes possibles)
        if not section:
            for class_name in [section_name, f'section-{section_name}', f'{section_name}-section']:
                section = soup.find(class_=lambda x: x and class_name.lower() in ' '.join(x).lower())
                if section:
                    break
        
        # Rechercher par texte du titre (h2, h3)
        if not section:
            headings = soup.find_all(['h2', 'h3'])
            for heading in headings:
                heading_text = heading.get_text().lower()
                if section_name.lower() in heading_text or \
                   any(keyword in heading_text for keyword in ['service', 'portfolio', 'projet', 'à propos', 'about'] if section_name in ['services', 'portfolio', 'about']):
                    # Prendre le parent ou le suivant
                    parent = heading.find_parent(['section', 'div'])
                    if parent:
                        section = parent
                    else:
                        section = heading.find_next_sibling(['section', 'div'])
                    break
        
        if section:
            # Extraire le texte, enlever les balises HTML mais garder la structure
            text = section.get_text(separator='\n', strip=True)
            # Nettoyer les espaces multiples
            lines = [line.strip() for line in text.split('\n') if line.strip()]
            text = '\n'.join(lines)
            return text[:2000]  # Limiter à 2000 caractères
        
        return None
    
    def get_marketing_context(self, max_length: int = 2000, force_refresh: bool = False) -> str:
        """
        Récupère le contexte marketing à utiliser pour les réponses
        
        Args:
            max_length: Longueur maximale du contexte
            force_refresh: Forcer le rafraîchissement du cache
        
        Returns:
            Texte de contexte marketing
        """
        if not self.enabled:
            return ""
        
        # Rafraîchir le cache si nécessaire
        if force_refresh or not self.content_cache:
            self._load_content()
        else:
            # Vérifier si le cache est expiré
            for page in self.pages:
                if not self._is_cache_valid(page):
                    logger.info(f"Cache expiré pour {page}, rafraîchissement...")
                    self._load_content()
                    break
        
        if not self.content_cache:
            return ""
        
        context_parts = []
        
        # Extraire les informations principales depuis la page index
        index_content = self.content_cache.get('index') or self.content_cache.get(list(self.content_cache.keys())[0] if self.content_cache else None)
        
        if index_content and isinstance(index_content, dict):
            # Hero / Description principale
            if index_content.get('hero'):
                context_parts.append(f"Présentation: {index_content['hero']}")
            elif index_content.get('description'):
                context_parts.append(f"Description: {index_content['description']}")
            
            # Services
            if index_content.get('services'):
                services_text = str(index_content['services'])
                if len(services_text) < 500:
                    context_parts.append(f"Services proposés: {services_text}")
            
            # À propos
            if index_content.get('about'):
                about_text = str(index_content['about'])
                if len(about_text) < 500:
                    context_parts.append(f"À propos: {about_text}")
        
        context = "\n\n".join(context_parts)
        
        # Limiter la longueur
        if len(context) > max_length:
            context = context[:max_length] + "..."
        
        return context
    
    def get_service_info(self, service_name: Optional[str] = None) -> Optional[str]:
        """
        Récupère les informations sur un service spécifique
        
        Args:
            service_name: Nom du service (optionnel)
        
        Returns:
            Informations sur le service ou None
        """
        if not self.content_cache:
            return None
        
        # Chercher dans toutes les pages
        for page_content in self.content_cache.values():
            if isinstance(page_content, dict) and page_content.get('services'):
                services = page_content['services']
                if isinstance(services, list):
                    for service in services:
                        if service_name and service_name.lower() in str(service).lower():
                            return str(service)
                elif service_name and service_name.lower() in str(services).lower():
                    return str(services)
        
        return None
