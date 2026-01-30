"""
Service d'intégration avec Ollama pour génération de réponses
"""

import requests
import time
from typing import Optional, Dict, Any, List
from loguru import logger
import yaml
from pathlib import Path


class OllamaService:
    """
    Service pour générer des réponses via Ollama
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialise le service Ollama
        
        Args:
            config_path: Chemin vers le fichier de configuration
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)['ollama']
        
        self.base_url = self.config['base_url'].rstrip('/')
        self.model = self.config['model']
        self.timeout = self.config.get('timeout', 60)
        self.max_tokens = self.config.get('max_tokens', 1000)
        self.temperature = self.config.get('temperature', 0.7)
    
    def generate_response(self, prompt: str, context: Optional[Dict[str, Any]] = None,
                          conversation_history: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
        """
        Génère une réponse à partir d'un prompt
        
        Args:
            prompt: Prompt pour la génération
            context: Contexte additionnel (OSINT, V6, etc.)
            conversation_history: Historique de la conversation
        
        Returns:
            Réponse générée ou None en cas d'erreur
        """
        url = f"{self.base_url}/api/chat"
        
        # Construire les messages
        messages = []
        
        # Ajouter l'historique de conversation
        if conversation_history:
            messages.extend(conversation_history)
        
        # Construire le prompt avec contexte
        enhanced_prompt = self._build_prompt(prompt, context)
        
        # Ajouter le nouveau message
        messages.append({
            "role": "user",
            "content": enhanced_prompt
        })
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            }
        }
        
        try:
            start_time = time.time()
            logger.debug(f"Envoi de la requête à Ollama (modèle: {self.model})")
            
            response = requests.post(url, json=payload, timeout=self.timeout)
            response.raise_for_status()
            
            data = response.json()
            generated_text = data.get("message", {}).get("content", "")
            
            generation_time = int((time.time() - start_time) * 1000)
            logger.info(f"Réponse générée en {generation_time}ms ({len(generated_text)} caractères)")
            
            return generated_text
            
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout ({self.timeout}s) lors de la requête Ollama")
            return None
        except requests.exceptions.RequestException as e:
            logger.error(f"Erreur lors de la requête Ollama: {e}")
            return None
        except Exception as e:
            logger.exception(f"Erreur inattendue avec Ollama: {e}")
            return None
    
    def _build_prompt(self, base_prompt: str, context: Optional[Dict[str, Any]] = None) -> str:
        """
        Construit un prompt enrichi avec le contexte
        
        Args:
            base_prompt: Prompt de base
            context: Contexte additionnel
        
        Returns:
            Prompt enrichi
        """
        prompt_parts = []
        
        # Instructions système
        system_instructions = """Tu es un assistant commercial professionnel pour Loïc DANIEL, développeur Full-Stack freelance.
Tu dois répondre aux emails de manière professionnelle, amicale et efficace.
Utilise le contexte fourni pour personnaliser tes réponses."""
        
        prompt_parts.append(system_instructions)
        
        # Ajouter le contexte danielcraft si disponible
        if context and context.get('v6_content'):
            prompt_parts.append("\n## Informations sur les services:")
            prompt_parts.append(context['v6_content'])
        
        # Ajouter les données OSINT si disponibles
        if context and context.get('osint_data'):
            prompt_parts.append("\n## Informations sur l'expéditeur:")
            prompt_parts.append(str(context['osint_data']))
        
        # Ajouter le prompt principal
        prompt_parts.append(f"\n## Email à répondre:")
        prompt_parts.append(base_prompt)
        
        # Instructions finales
        prompt_parts.append("\nGénère une réponse professionnelle et adaptée à cet email.")
        
        return "\n".join(prompt_parts)
    
    def generate_email_response(self, email_subject: str, email_body: str,
                                sender_info: Optional[Dict[str, Any]] = None,
                                v6_content: Optional[str] = None,
                                osint_data: Optional[Dict[str, Any]] = None,
                                conversation_history: Optional[List[Dict[str, str]]] = None) -> Optional[Dict[str, Any]]:
        """
        Génère une réponse complète pour un email
        
        Args:
            email_subject: Sujet de l'email reçu
            email_body: Corps de l'email reçu
            sender_info: Informations sur l'expéditeur
            v6_content: Contenu V6 à utiliser comme contexte
            osint_data: Données OSINT sur l'expéditeur
            conversation_history: Historique de la conversation
        
        Returns:
            Dictionnaire avec subject et body de la réponse, ou None
        """
        # Construire le prompt
        prompt = f"Sujet: {email_subject}\n\nMessage:\n{email_body}"
        
        # Construire le contexte
        context = {}
        if v6_content:
            context['v6_content'] = v6_content
        if osint_data:
            context['osint_data'] = osint_data
        
        # Générer la réponse
        response_text = self.generate_response(prompt, context, conversation_history)
        
        if not response_text:
            return None
        
        # Extraire le sujet et le corps (si formaté)
        # Pour l'instant, on génère juste le corps
        # Le sujet peut être généré séparément ou extrait du template
        
        return {
            'body': response_text,
            'subject': f"Re: {email_subject}"  # Par défaut, on répond avec Re:
        }
