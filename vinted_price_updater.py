# vinted_price_updater.py
"""
Script para atualizar preços de anúncios no Vinted.
Utiliza Playwright para automação web.
Escalável para atualizar todos os anúncios.
"""

import asyncio
import logging
from typing import List, Dict, Optional
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from dataclasses import dataclass
from datetime import datetime
import json

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('vinted_updater.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


@dataclass
class VintedItem:
    """Representa um item do Vinted"""
    item_id: str
    title: str
    current_price: float
    url: str
    new_price: Optional[float] = None


class VintedPriceUpdater:
    """
    Classe para atualizar preços de anúncios no Vinted.
    Suporta atualização de múltiplos itens.
    """
    
    def __init__(
        self,
        email: str,
        password: str,
        headless: bool = True,
        price_decrease: float = 0.10
    ):
        """
        Inicializa o updater.
        
        Args:
            email: Email da conta Vinted
            password: Senha da conta Vinted
            headless: Se True, executa sem interface gráfica
            price_decrease: Redução de preço em euros (padrão: 0.10)
        """
        self.email = email
        self.password = password
        self.headless = headless
        self.price_decrease = price_decrease
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.items: List[VintedItem] = []
        self.results = {
            'success': [],
            'failed': [],
            'skipped': []
        }
    
    async def init_browser(self):
        """Inicializa o navegador Playwright"""
        try:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=self.headless
            )
            self.context = await self.browser.new_context()
            self.page = await self.context.new_page()
            logger.info("Navegador inicializado com sucesso")
        except Exception as e:
            logger.error(f"Erro ao inicializar navegador: {e}")
            raise
    
    async def close_browser(self):
        """Fecha o navegador"""
        if self.page:
            await self.page.close()
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        logger.info("Navegador fechado")
    
    async def login(self):
        """Realiza login na conta Vinted"""
        try:
            logger.info("Iniciando login...")
            await self.page.goto("https://www.vinted.fr/", wait_until="networkidle")
            
            # Clica no ícone de menu
            await self.page.click("button[id='user-menu-button']")
            await self.page.wait_for_timeout(500)
            
            # Clica em "Connexion" (Login)
            login_button = await self.page.query_selector("a[href*='/login']")
            if login_button:
                await login_button.click()
            
            # Espera a página de login
            await self.page.wait_for_url("**/login", wait_until="networkidle")
            
            # Preenche email
            await self.page.fill("input[name='email']", self.email)
            await self.page.wait_for_timeout(300)
            
            # Preenche password
            await self.page.fill("input[name='password']", self.password)
            await self.page.wait_for_timeout(300)
            
            # Clica em "Connexion"
            await self.page.click("button[type='submit']")
            
            # Aguarda redirecionamento
            await self.page.wait_for_url("**/member/**", wait_until="networkidle")
            logger.info("Login realizado com sucesso")
            return True
        
        except Exception as e:
            logger.error(f"Erro ao fazer login: {e}")
            return False
    
    async def fetch_items(self, limit: int = 10) -> List[VintedItem]:
        """
        Busca os últimos itens do vendedor.
        
        Args:
            limit: Número máximo de itens a buscar (padrão: 10)
        
        Returns:
            Lista de VintedItem
        """
        try:
            logger.info(f"Buscando {limit} últimos anúncios...")
            
            # Navega para o perfil do usuário
            await self.page.goto(
                "https://www.vinted.fr/member/general",
                wait_until="networkidle"
            )
            
            # Scroll para carregar mais itens se necessário
            for _ in range(3):
                await self.page.evaluate(
                    "window.scrollBy(0, window.innerHeight)"
                )
                await self.page.wait_for_timeout(500)
            
            # Extrai informações dos itens
            items_data = await self.page.evaluate("""
                () => {
                    const items = document.querySelectorAll('[data-item-id]');
                    return Array.from(items).map(item => ({
                        itemId: item.getAttribute('data-item-id'),
                        title: item.querySelector('h2')?.textContent || '',
                        price: item.querySelector('[data-price]')?.textContent || '',
                        url: item.querySelector('a')?.href || ''
                    }));
                }
            """)
            
            # Converte para objetos VintedItem
            for data in items_data[:limit]:
                try:
                    price_text = data['price'].replace('€', '').strip()
                    price = float(price_text.replace(',', '.'))
                    
                    item = VintedItem(
                        item_id=data['itemId'],
                        title=data['title'],
                        current_price=price,
                        url=data['url'],
                        new_price=round(price - self.price_decrease, 2)
                    )
                    self.items.append(item)
                    logger.info(f"Item encontrado: {item.title} - €{item.current_price}")
                
                except (ValueError, AttributeError) as e:
                    logger.warning(f"Erro ao processar item: {e}")
                    continue
            
            logger.info(f"Total de {len(self.items)} itens encontrados")
            return self.items
        
        except Exception as e:
            logger.error(f"Erro ao buscar itens: {e}")
            return []
    
    async def update_item_price(self, item: VintedItem) -> bool:
        """
        Atualiza o preço de um item específico.
        
        Args:
            item: VintedItem com os dados do item
        
        Returns:
            True se bem-sucedido, False caso contrário
        """
        try:
            logger.info(f"Atualizando preço de: {item.title}")
            
            # Navega para a página de edição do item
            edit_url = item.url.replace('/items/', '/items/').replace(
                item.item_id,
                f"{item.item_id}/edit"
            )
            
            # Tenta acessar a página de edição via URL direta
            await self.page.goto(
                f"https://www.vinted.fr/items/{item.item_id}/edit",
                wait_until="networkidle"
            )
            
            # Aguarda o campo de preço
            await self.page.wait_for_selector("input[id='price']", timeout=5000)
            
            # Limpa e preenche o novo preço
            price_input = await self.page.query_selector("input[id='price']")
            await price_input.click()
            await price_input.triple_click()
            await price_input.type(str(item.new_price))
            
            logger.info(
                f"Preço atualizado: €{item.current_price} → €{item.new_price}"
            )
            
            # Clica no botão "Valider"
            await self.page.click("button:has-text('Valider')")
            
            # Aguarda confirmação (redirecionamento)
            await self.page.wait_for_url("**/member/**", wait_until="networkidle")
            
            self.results['success'].append({
                'item_id': item.item_id,
                'title': item.title,
                'old_price': item.current_price,
                'new_price': item.new_price
            })
            
            logger.info(f"✓ Preço de '{item.title}' atualizado com sucesso")
            return True
        
        except Exception as e:
            logger.error(f"Erro ao atualizar preço de {item.title}: {e}")
            self.results['failed'].append({
                'item_id': item.item_id,
                'title': item.title,
                'error': str(e)
            })
            return False
    
    async def update_all_items(self, items: Optional[List[VintedItem]] = None):
        """
        Atualiza preços de todos os itens.
        
        Args:
            items: Lista de items a atualizar. Se None, usa self.items
        """
        items_to_update = items or self.items
        
        if not items_to_update:
            logger.warning("Nenhum item para atualizar")
            return
        
        logger.info(f"Iniciando atualização de {len(items_to_update)} itens")
        
        for i, item in enumerate(items_to_update, 1):
            logger.info(f"[{i}/{len(items_to_update)}] Processando: {item.title}")
            
            success = await self.update_item_price(item)
            
            # Aguarda entre requisições para evitar throttling
            if i < len(items_to_update):
                await self.page.wait_for_timeout(2000)
        
        self._print_summary()
    
    def _print_summary(self):
        """Imprime resumo das operações"""
        total = (
            len(self.results['success']) +
            len(self.results['failed']) +
            len(self.results['skipped'])
        )
        
        logger.info("\n" + "="*60)
        logger.info("RESUMO DA OPERAÇÃO")
        logger.info("="*60)
        logger.info(f"Total processado: {total}")
        logger.info(f"✓ Sucesso: {len(self.results['success'])}")
        logger.info(f"✗ Falhas: {len(self.results['failed'])}")
        logger.info(f"⊘ Ignorados: {len(self.results['skipped'])}")
        
        if self.results['success']:
            logger.info("\nItens atualizados com sucesso:")
            for item in self.results['success']:
                logger.info(
                    f"  - {item['title']}: €{item['old_price']} → €{item['new_price']}"
                )
        
        if self.results['failed']:
            logger.info("\nItens com erro:")
            for item in self.results['failed']:
                logger.info(f"  - {item['title']}: {item['error']}")
        
        logger.info("="*60 + "\n")
    
    def save_results(self, filename: str = "vinted_results.json"):
        """Salva resultados em arquivo JSON"""
        try:
            results_with_timestamp = {
                'timestamp': datetime.now().isoformat(),
                'price_decrease': self.price_decrease,
                **self.results
            }
            
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(results_with_timestamp, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Resultados salvos em: {filename}")
        except Exception as e:
            logger.error(f"Erro ao salvar resultados: {e}")


async def main():
    """
    Função principal para executar o updater.
    
    Exemplo de uso:
    """
    
    # CONFIGURAÇÕES
    EMAIL = "seu_email@hotmail.com"
    PASSWORD = "sua_senha"
    LIMIT = 10  # Número de itens a atualizar
    PRICE_DECREASE = 0.10  # Redução em euros
    HEADLESS = False  # True para sem interface gráfica
    
    updater = VintedPriceUpdater(
        email=EMAIL,
        password=PASSWORD,
        headless=HEADLESS,
        price_decrease=PRICE_DECREASE
    )
    
    try:
        # Inicializa navegador
        await updater.init_browser()
        
        # Faz login
        if not await updater.login():
            logger.error("Falha no login. Abortando...")
            return
        
        # Busca itens
        items = await updater.fetch_items(limit=LIMIT)
        
        if items:
            # Atualiza preços
            await updater.update_all_items(items)
            
            # Salva resultados
            updater.save_results()
        else:
            logger.warning("Nenhum item encontrado para atualizar")
    
    except Exception as e:
        logger.error(f"Erro geral: {e}")
    
    finally:
        await updater.close_browser()
        logger.info("Processo finalizado")


if __name__ == "__main__":
    asyncio.run(main())
