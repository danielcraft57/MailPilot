"""
Service de gestion des templates d'emails marketing
"""

from pathlib import Path
from typing import Optional, Dict, Any
from loguru import logger
import yaml
from jinja2 import Environment, FileSystemLoader, Template


class TemplateService:
    """
    Service pour gérer et appliquer les templates d'emails
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialise le service de templates
        
        Args:
            config_path: Chemin vers le fichier de configuration
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            self.templates_config = config.get('templates', {})
        
        self.templates_path = Path(self.templates_config.get('templates_path', 'app/email_templates'))
        self.default_template = self.templates_config.get('default_template', 'commercial_response')
        
        # Initialiser Jinja2
        self.env = Environment(
            loader=FileSystemLoader(str(self.templates_path)),
            autoescape=True
        )
        
        # Charger les templates disponibles
        self._load_templates()
    
    def _load_templates(self):
        """Charge les templates disponibles"""
        if not self.templates_path.exists():
            logger.warning(f"Répertoire templates introuvable: {self.templates_path}")
            # Créer le répertoire et les templates par défaut
            self._create_default_templates()
            return
        
        logger.info(f"Templates chargés depuis {self.templates_path}")
    
    def _create_default_templates(self):
        """Crée les templates par défaut"""
        self.templates_path.mkdir(parents=True, exist_ok=True)
        
        # Template de réponse commerciale
        commercial_template = """Bonjour {{ sender_name|default('') }},

Merci pour votre message concernant {{ email_subject|default('votre demande') }}.

{{ response_body }}

N'hésitez pas à me contacter si vous avez des questions.

Cordialement,
Loïc DANIEL
Développeur Full-Stack TypeScript
danielcraft.fr
"""
        
        template_path = self.templates_path / 'commercial_response.txt'
        template_path.write_text(commercial_template, encoding='utf-8')
        
        logger.info("Templates par défaut créés")
    
    def render_template(self, template_name: str, variables: Dict[str, Any]) -> Optional[str]:
        """
        Rend un template avec les variables fournies
        
        Args:
            template_name: Nom du template
            variables: Variables à injecter dans le template
        
        Returns:
            Texte rendu ou None en cas d'erreur
        """
        try:
            template_file = f"{template_name}.txt"
            template = self.env.get_template(template_file)
            return template.render(**variables)
        except Exception as e:
            logger.error(f"Erreur lors du rendu du template {template_name}: {e}")
            return None
    
    def apply_template_to_response(self, response_body: str, template_name: Optional[str] = None,
                                   variables: Optional[Dict[str, Any]] = None) -> str:
        """
        Applique un template à une réponse générée
        
        Args:
            response_body: Corps de la réponse générée
            template_name: Nom du template à utiliser (défaut: default_template)
            variables: Variables additionnelles
        
        Returns:
            Réponse formatée avec le template
        """
        template_name = template_name or self.default_template
        variables = variables or {}
        
        # Ajouter la réponse générée aux variables
        variables['response_body'] = response_body
        
        # Rendre le template
        formatted_response = self.render_template(template_name, variables)
        
        if formatted_response:
            return formatted_response
        
        # Fallback: retourner la réponse brute avec signature
        return f"{response_body}\n\nCordialement,\nLoïc DANIEL\nDéveloppeur Full-Stack TypeScript\ndanielcraft.fr"
