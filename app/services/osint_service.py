"""
Service d'enrichissement OSINT utilisant les outils installés sur node15.lan
"""

import subprocess
import json
import re
import os
import platform
from typing import Dict, Optional, Any, List
from loguru import logger
import yaml
from pathlib import Path


_GLOBAL_OSINT_TOOLS_CACHE: Dict[str, Dict[str, Any]] = {}


class OSINTService:
    """
    Service pour enrichir les emails avec des données OSINT
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialise le service OSINT
        
        Args:
            config_path: Chemin vers le fichier de configuration
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / 'config' / 'config.yaml'
        
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)['osint']
        
        self.enabled = self.config.get('enabled', True)
        self.use_wsl = self.config.get('use_wsl', False)
        self.wsl_distro = self.config.get('wsl_distro', 'kali-linux')
        self.wsl_user = self.config.get('wsl_user', '')
        self.tools_path = self.config.get('tools_path', '/usr/local/bin')
        self.timeout = self.config.get('timeout', 30)
        self.tools_check_timeout = self.config.get('tools_check_timeout', 5)
        self.available_tools: Dict[str, Dict[str, Any]] = {}
        
        # Détecter si on est sur Windows
        self.is_windows = platform.system() == 'Windows'
        
        # Vérifier les outils disponibles (avec cache global pour éviter les répétitions)
        if self.enabled:
            global _GLOBAL_OSINT_TOOLS_CACHE
            if _GLOBAL_OSINT_TOOLS_CACHE:
                # Réutiliser le cache déjà calculé
                self.available_tools = dict(_GLOBAL_OSINT_TOOLS_CACHE)
            else:
                self._check_available_tools()
                _GLOBAL_OSINT_TOOLS_CACHE = dict(self.available_tools)
    
    def _check_available_tools(self):
        """Vérifie quels outils OSINT sont disponibles"""
        tools_to_check = self.config.get('tools', [])
        
        for tool in tools_to_check:
            try:
                if self.is_windows and self.use_wsl:
                    # Vérifier via WSL
                    wsl_cmd = ['wsl', '-d', self.wsl_distro]
                    if self.wsl_user:
                        wsl_cmd.extend(['-u', self.wsl_user])
                    wsl_cmd.extend(['which', tool])
                    
                    result = subprocess.run(
                        wsl_cmd,
                        capture_output=True,
                        timeout=self.tools_check_timeout,
                        text=True,
                        encoding='utf-8',
                        errors='ignore',
                    )
                    if result.returncode == 0:
                        self.available_tools[tool] = {
                            'path': result.stdout.strip(),
                            'via_wsl': True,
                            'wsl_distro': self.wsl_distro
                        }
                        logger.debug(f"Outil OSINT disponible via WSL: {tool}")
                else:
                    # Vérifier directement (Linux ou Windows sans WSL)
                    result = subprocess.run(
                        ['which', tool],
                        capture_output=True,
                        timeout=self.tools_check_timeout,
                        text=True,
                        encoding='utf-8',
                        errors='ignore',
                    )
                    if result.returncode == 0:
                        self.available_tools[tool] = {
                            'path': result.stdout.strip(),
                            'via_wsl': False
                        }
                        logger.debug(f"Outil OSINT disponible: {tool}")
                    else:
                        # Essayer dans tools_path
                        tool_path = Path(self.tools_path) / tool
                        if tool_path.exists():
                            self.available_tools[tool] = {
                                'path': str(tool_path),
                                'via_wsl': False
                            }
                            logger.debug(f"Outil OSINT trouvé: {tool_path}")
            except Exception as e:
                logger.debug(f"Outil {tool} non disponible: {e}")
        
        logger.debug(f"Outils OSINT disponibles: {list(self.available_tools.keys())}")
    
    def enrich_email_sender(self, email_address: str, sender_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Enrichit les informations sur l'expéditeur d'un email
        
        Args:
            email_address: Adresse email de l'expéditeur
            sender_name: Nom de l'expéditeur (optionnel)
        
        Returns:
            Dictionnaire avec les données OSINT enrichies
        """
        if not self.enabled:
            return {}
        
        result = {
            'email': email_address,
            'name': sender_name,
            'sources': [],
            'social_profiles': {},
            'domain_info': {},
            'breach_data': {},
        }
        
        # Extraire le domaine de l'email
        domain = email_address.split('@')[1] if '@' in email_address else None
        
        # 1. Recherche avec theharvester
        if 'theharvester' in self.available_tools:
            try:
                harvester_data = self._run_theharvester(email_address, domain, sender_name)
                if harvester_data:
                    result['sources'].append('theharvester')
                    result.update(harvester_data)
            except Exception as e:
                logger.warning(f"Erreur theharvester: {e}")
        
        # 2. Recherche de profils sociaux avec sherlock
        if 'sherlock' in self.available_tools:
            try:
                sherlock_data = self._run_sherlock(email_address, sender_name)
                if sherlock_data:
                    result['sources'].append('sherlock')
                    result['social_profiles'].update(sherlock_data)
            except Exception as e:
                logger.warning(f"Erreur sherlock: {e}")
        
        # 3. Recherche avec maigret
        if 'maigret' in self.available_tools:
            try:
                maigret_data = self._run_maigret(email_address, sender_name)
                if maigret_data:
                    result['sources'].append('maigret')
                    result['social_profiles'].update(maigret_data)
            except Exception as e:
                logger.warning(f"Erreur maigret: {e}")
        
        # 4. Recherche avec holehe
        if 'holehe' in self.available_tools:
            try:
                holehe_data = self._run_holehe(email_address)
                if holehe_data:
                    result['sources'].append('holehe')
                    result['breach_data'].update(holehe_data)
            except Exception as e:
                logger.warning(f"Erreur holehe: {e}")
        
        logger.debug(f"Enrichissement OSINT terminé pour {email_address} ({len(result['sources'])} sources)")
        return result
    
    def _build_command(self, tool_name: str, args: List[str]) -> List[str]:
        """
        Construit la commande pour exécuter un outil OSINT
        
        Args:
            tool_name: Nom de l'outil
            args: Arguments à passer à l'outil
        
        Returns:
            Liste de commande complète
        """
        tool_info = self.available_tools.get(tool_name)
        if not tool_info:
            return []
        
        if tool_info.get('via_wsl'):
            # Commande via WSL
            cmd = ['wsl', '-d', tool_info['wsl_distro']]
            if self.wsl_user:
                cmd.extend(['-u', self.wsl_user])
            cmd.append(tool_info['path'])
            cmd.extend(args)
        else:
            # Commande directe
            cmd = [tool_info['path']]
            cmd.extend(args)
        
        return cmd
    
    def _run_theharvester(self, email: str, domain: str, name: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Exécute theharvester avec domaine et optionnellement le nom"""
        if not domain:
            return None
        
        try:
            # Recherche par domaine (principal)
            cmd = self._build_command('theharvester', ['-d', domain, '-b', 'all', '-l', '100'])
            if not cmd:
                return None
            
            maigret_timeout = max(self.timeout * 2, self.timeout + 30)
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=maigret_timeout,
                text=True,
                encoding='utf-8',
                errors='ignore',
            )
            
            stdout = result.stdout or ''

            data = {
                'emails_found': [],
                'hosts_found': [],
            }
            
            # Parser la sortie (simplifié)
            for line in stdout.split('\n'):
                if '@' in line and email.lower() in line.lower():
                    data['emails_found'].append(line.strip())
                elif domain in line:
                    data['hosts_found'].append(line.strip())
            
            # Si on a un nom, on peut aussi chercher avec le nom comme domaine/terme
            # (theHarvester peut chercher des personnes avec -n ou -d sur un nom)
            if name and name.strip():
                try:
                    # Essayer une recherche par nom (si theHarvester le supporte)
                    name_cmd = self._build_command('theharvester', ['-d', name.strip(), '-b', 'all', '-l', '20'])
                    if name_cmd:
                        name_result = subprocess.run(
                            name_cmd,
                            capture_output=True,
                            timeout=30,
                            text=True,
                            encoding='utf-8',
                            errors='ignore',
                        )
                        name_stdout = name_result.stdout or ''
                        for line in name_stdout.split('\n'):
                            if '@' in line and email.lower() in line.lower():
                                if line.strip() not in data['emails_found']:
                                    data['emails_found'].append(line.strip())
                except Exception:
                    pass  # Ignorer les erreurs sur la recherche par nom
            
            return data if data['emails_found'] or data['hosts_found'] else None
        except subprocess.TimeoutExpired:
            logger.warning(f"theharvester timeout pour {domain}")
            return None
        except Exception as e:
            logger.error(f"Erreur theharvester: {e}")
            return None
    
    def _run_sherlock(self, email: str, name: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Exécute sherlock pour trouver des profils sociaux"""
        username = email.split('@')[0] if '@' in email else email
        
        try:
            cmd = self._build_command('sherlock', [username, '--no-color', '--print-found'])
            if not cmd:
                return None
            
            # Sherlock peut être long; on lui laisse un peu plus de marge que le timeout global
            sherlock_timeout = max(self.timeout * 2, self.timeout + 30)
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=sherlock_timeout,
                text=True,
                encoding='utf-8',
                errors='ignore',
            )
            
            stdout = result.stdout or ''

            profiles = {}
            for line in stdout.split('\n'):
                # Format typique: "[+] SiteName: https://url..."
                m = re.match(r'^\[\+\]\s+([^:]+):\s+(.+)$', line.strip())
                if m:
                    platform = m.group(1).strip()
                    url = m.group(2).strip()
                    profiles[platform] = url
            
            return profiles if profiles else None
        except subprocess.TimeoutExpired:
            logger.warning(f"sherlock timeout pour {username}")
            return None
        except Exception as e:
            logger.error(f"Erreur sherlock: {e}")
            return None
    
    def _run_maigret(self, email: str, name: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Exécute maigret pour trouver des profils sociaux (username et optionnellement display_name)"""
        username = email.split('@')[0] if '@' in email else email
        profiles = {}
        
        # 1. Recherche avec le username (email)
        try:
            cmd = self._build_command('maigret', [username, '--no-progressbar'])
            if cmd:
                maigret_timeout = max(self.timeout * 2, self.timeout + 30)
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    timeout=maigret_timeout,
                    text=True,
                    encoding='utf-8',
                    errors='ignore',
                )
                
                stdout = result.stdout or ''
                for line in stdout.split('\n'):
                    # Parser les URLs trouvées
                    if 'http' in line or 'https://' in line:
                        # Format maigret: peut être "SiteName: https://url" ou juste l'URL
                        parts = line.split()
                        for part in parts:
                            if 'http' in part:
                                url = part.strip().rstrip(',')
                                # Extraire le nom de la plateforme depuis l'URL
                                try:
                                    domain = url.split('/')[2] if '/' in url else url
                                    profiles[domain] = url
                                except:
                                    pass
        except subprocess.TimeoutExpired:
            logger.warning(f"maigret timeout pour {username}")
        except Exception as e:
            logger.debug(f"Erreur maigret pour {username}: {e}")
        
        # 2. Si on a un display_name, essayer aussi avec (maigret peut chercher par nom réel)
        if name and name.strip() and name.strip() != username:
            try:
                # Nettoyer le nom (enlever espaces multiples, caractères spéciaux)
                clean_name = ' '.join(name.strip().split())
                name_cmd = self._build_command('maigret', [clean_name, '--no-progressbar'])
                if name_cmd:
                    maigret_timeout = max(self.timeout * 2, self.timeout + 30)
                    name_result = subprocess.run(
                        name_cmd,
                        capture_output=True,
                        timeout=maigret_timeout,
                        text=True,
                        encoding='utf-8',
                        errors='ignore',
                    )
                    
                    name_stdout = name_result.stdout or ''
                    for line in name_stdout.split('\n'):
                        if 'http' in line or 'https://' in line:
                            parts = line.split()
                            for part in parts:
                                if 'http' in part:
                                    url = part.strip().rstrip(',')
                                    try:
                                        domain = url.split('/')[2] if '/' in url else url
                                        # Ne pas écraser si on a déjà trouvé avec username
                                        if domain not in profiles:
                                            profiles[domain] = url
                                    except:
                                        pass
            except Exception:
                pass  # Ignorer les erreurs sur la recherche par nom
        
        return profiles if profiles else None
    
    def _run_holehe(self, email: str) -> Optional[Dict[str, Any]]:
        """Exécute holehe pour vérifier les fuites de données"""
        try:
            cmd = self._build_command('holehe', [email])
            if not cmd:
                return None
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=self.timeout,
                text=True,
                encoding='utf-8',
                errors='ignore',
            )
            
            stdout = result.stdout or ''

            breaches = []
            for line in stdout.split('\n'):
                if '[' in line and ']' in line:
                    # Parser la sortie de holehe
                    match = re.search(r'\[([^\]]+)\]\s+(.+)', line)
                    if match:
                        status = match.group(1).strip()  # '+', '-', 'x', ou texte
                        service = match.group(2).strip()
                        # Légende holehe:
                        # [+] Email used, [-] not used, [x] rate limit
                        if '+' in status or 'OK' in status or 'EXISTS' in status:
                            breaches.append(service)
            
            return {'breaches': breaches} if breaches else None
        except subprocess.TimeoutExpired:
            logger.warning(f"holehe timeout pour {email}")
            return None
        except Exception as e:
            logger.error(f"Erreur holehe: {e}")
            return None
