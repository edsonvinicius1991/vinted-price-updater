import unittest
from unittest.mock import MagicMock
import asyncio
from src.core.updater import VintedPriceUpdater

class TestVintedPriceUpdaterInit(unittest.TestCase):
    def setUp(self):
        self.mock_logger = MagicMock()
        self.email = "test@example.com"
        self.password = "password123"

    def test_init_defaults(self):
        updater = VintedPriceUpdater(self.email, self.password, self.mock_logger)
        self.assertEqual(updater.browser_type, "chromium")
        self.assertIsNone(updater.executable_path)

    def test_init_custom_browser(self):
        updater = VintedPriceUpdater(
            self.email, 
            self.password, 
            self.mock_logger, 
            browser_type="Firefox", 
            executable_path="/path/to/firefox"
        )
        self.assertEqual(updater.browser_type, "firefox") # deve converter para lower
        self.assertEqual(updater.executable_path, "/path/to/firefox")

if __name__ == '__main__':
    unittest.main()
