import unittest
from unittest.mock import MagicMock
import asyncio
import inspect
from src.core.updater import VintedPriceUpdater
from src.core.models import VintedItem

class TestVintedPriceUpdaterInit(unittest.TestCase):
    def setUp(self):
        self.mock_logger = MagicMock()
        self.email = "test@example.com"
        self.password = "password123"

    def test_init_defaults(self):
        updater = VintedPriceUpdater(self.email, self.password, self.mock_logger)
        self.assertEqual(updater.browser_type, "chromium")
        self.assertIsNone(updater.executable_path)
        self.assertIn("audit", updater.results)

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

    def test_slice_items_by_range(self):
        updater = VintedPriceUpdater(self.email, self.password, self.mock_logger)
        items = [
            VintedItem(item_id=str(i), title=f"Item {i}", current_price=1.0, url=f"https://example.com/{i}")
            for i in range(1, 6)
        ]
        selected = updater._slice_items_by_range(items, 2, 4)
        self.assertEqual([it.item_id for it in selected], ["2", "3", "4"])

    def test_slice_items_by_range_invalid(self):
        updater = VintedPriceUpdater(self.email, self.password, self.mock_logger)
        items = [
            VintedItem(item_id=str(i), title=f"Item {i}", current_price=1.0, url=f"https://example.com/{i}")
            for i in range(1, 4)
        ]
        with self.assertRaises(ValueError):
            updater._slice_items_by_range(items, 3, 2)
        with self.assertRaises(IndexError):
            updater._slice_items_by_range(items, 1, 10)

    def test_handle_initial_modals_exists(self):
        updater = VintedPriceUpdater(self.email, self.password, self.mock_logger)
        self.assertTrue(hasattr(updater, "handle_initial_modals"))
        self.assertTrue(inspect.iscoroutinefunction(updater.handle_initial_modals))

    def test_parse_price_to_float(self):
        updater = VintedPriceUpdater(self.email, self.password, self.mock_logger)
        self.assertEqual(updater._parse_price_to_float("10,00"), 10.0)
        self.assertEqual(updater._parse_price_to_float("€ 9,5"), 9.5)
        self.assertEqual(updater._parse_price_to_float("9.99 €"), 9.99)
        self.assertIsNone(updater._parse_price_to_float(""))
        self.assertIsNone(updater._parse_price_to_float("abc"))

if __name__ == '__main__':
    unittest.main()
