import json
import os
import logging
from typing import Optional, Dict
from cryptography.fernet import Fernet

logger = logging.getLogger("VintedUpdater.Security")

class SessionManager:
    """
    Gerencia a criptografia e persistência da sessão do navegador.
    Gera uma chave local para criptografar o arquivo de cookies.
    """
    
    KEY_FILE = "session_key.key"
    SESSION_FILE = "user_session.enc"
    
    def __init__(self):
        self.key = self._load_or_generate_key()
        self.cipher = Fernet(self.key)
        
    def _load_or_generate_key(self) -> bytes:
        """Carrega a chave existente ou gera uma nova."""
        if os.path.exists(self.KEY_FILE):
            try:
                with open(self.KEY_FILE, "rb") as f:
                    return f.read()
            except Exception as e:
                logger.warning(f"Erro ao ler chave, gerando nova: {e}")
        
        # Gera nova chave
        key = Fernet.generate_key()
        try:
            with open(self.KEY_FILE, "wb") as f:
                f.write(key)
        except Exception as e:
            logger.error(f"Erro ao salvar chave de criptografia: {e}")
            
        return key
        
    def save_session(self, storage_state: Dict) -> bool:
        """
        Criptografa e salva o estado da sessão (cookies/localStorage).
        
        Args:
            storage_state: Dicionário contendo o estado da sessão do Playwright.
        """
        try:
            json_data = json.dumps(storage_state)
            encrypted_data = self.cipher.encrypt(json_data.encode('utf-8'))
            
            with open(self.SESSION_FILE, "wb") as f:
                f.write(encrypted_data)
            
            logger.info("Sessão salva e criptografada com sucesso.")
            return True
        except Exception as e:
            logger.error(f"Erro ao salvar sessão: {e}")
            return False
            
    def load_session(self) -> Optional[Dict]:
        """
        Carrega e descriptografa a sessão salva.
        
        Returns:
            Dict com estado da sessão ou None se inválido/inexistente.
        """
        if not os.path.exists(self.SESSION_FILE):
            return None
            
        try:
            with open(self.SESSION_FILE, "rb") as f:
                encrypted_data = f.read()
                
            decrypted_data = self.cipher.decrypt(encrypted_data)
            return json.loads(decrypted_data.decode('utf-8'))
            
        except Exception as e:
            logger.warning(f"Não foi possível carregar a sessão anterior (pode estar expirada ou corrompida): {e}")
            return None
            
    def clear_session(self):
        """Remove o arquivo de sessão."""
        if os.path.exists(self.SESSION_FILE):
            try:
                os.remove(self.SESSION_FILE)
                logger.info("Sessão anterior removida.")
            except Exception as e:
                logger.error(f"Erro ao remover sessão: {e}")
