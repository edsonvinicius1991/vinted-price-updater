import unittest
import json
import os
import logging
from src.utils.security import SessionManager

# Configura logger nulo para testes
logging.getLogger("VintedUpdater.Security").addHandler(logging.NullHandler())

class TestSessionManager(unittest.TestCase):
    
    def setUp(self):
        self.manager = SessionManager()
        # Garante ambiente limpo
        if os.path.exists(self.manager.SESSION_FILE):
            os.remove(self.manager.SESSION_FILE)
            
    def tearDown(self):
        # Limpa arquivos criados
        if os.path.exists(self.manager.SESSION_FILE):
            os.remove(self.manager.SESSION_FILE)
        # Não removemos a KEY_FILE para não afetar o uso real se rodar localmente,
        # mas em CI idealmente usaríamos arquivos temporários.

    def test_save_and_load_session(self):
        """Testa se o ciclo de salvar e carregar funciona e mantém integridade."""
        fake_state = {"cookies": [{"name": "test", "value": "123"}], "origins": []}
        
        # Salva
        saved = self.manager.save_session(fake_state)
        self.assertTrue(saved)
        self.assertTrue(os.path.exists(self.manager.SESSION_FILE))
        
        # Carrega
        loaded_state = self.manager.load_session()
        self.assertEqual(loaded_state, fake_state)
        
    def test_encryption(self):
        """Testa se o arquivo salvo não é um JSON plano (está criptografado)."""
        fake_state = {"secret": "my_secret_token"}
        self.manager.save_session(fake_state)
        
        with open(self.manager.SESSION_FILE, "rb") as f:
            content = f.read()
            
        # Tenta parsear como JSON direto (deve falhar se estiver criptografado)
        with self.assertRaises(Exception):
            json.loads(content)
            
    def test_invalid_session_file(self):
        """Testa comportamento com arquivo de sessão corrompido."""
        with open(self.manager.SESSION_FILE, "wb") as f:
            f.write(b"lixo_nao_criptografado")
            
        loaded = self.manager.load_session()
        self.assertIsNone(loaded)

    def test_clear_session(self):
        """Testa remoção da sessão."""
        self.manager.save_session({})
        self.assertTrue(os.path.exists(self.manager.SESSION_FILE))
        
        self.manager.clear_session()
        self.assertFalse(os.path.exists(self.manager.SESSION_FILE))

if __name__ == '__main__':
    unittest.main()
