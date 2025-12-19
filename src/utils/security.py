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
    
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = base_dir
        self.key_path = self._resolve_path(self.KEY_FILE)
        self.session_path = self._resolve_path(self.SESSION_FILE)
        self.key = self._load_or_generate_key()
        self.cipher = Fernet(self.key)
    
    def _resolve_path(self, filename: str) -> str:
        base = (self.base_dir or "").strip()
        if not base:
            return filename
        os.makedirs(base, exist_ok=True)
        return os.path.join(base, filename)
        
    def _load_or_generate_key(self) -> bytes:
        """Carrega a chave existente ou gera uma nova."""
        if os.path.exists(self.key_path):
            try:
                with open(self.key_path, "rb") as f:
                    return f.read()
            except Exception as e:
                logger.warning(f"Erro ao ler chave, gerando nova: {e}")
        
        # Gera nova chave
        key = Fernet.generate_key()
        try:
            with open(self.key_path, "wb") as f:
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
            
            with open(self.session_path, "wb") as f:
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
        if not os.path.exists(self.session_path):
            return None
            
        try:
            with open(self.session_path, "rb") as f:
                encrypted_data = f.read()
                
            decrypted_data = self.cipher.decrypt(encrypted_data)
            return json.loads(decrypted_data.decode('utf-8'))
            
        except Exception as e:
            logger.warning(f"Não foi possível carregar a sessão anterior (pode estar expirada ou corrompida): {e}")
            return None
            
    def clear_session(self):
        """Remove o arquivo de sessão."""
        if os.path.exists(self.session_path):
            try:
                os.remove(self.session_path)
                logger.info("Sessão anterior removida.")
            except Exception as e:
                logger.error(f"Erro ao remover sessão: {e}")
    
    def clear_key(self):
        if os.path.exists(self.key_path):
            try:
                os.remove(self.key_path)
            except Exception:
                pass
