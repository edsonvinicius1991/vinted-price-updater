import asyncio
import json
import logging
import os
import re
import urllib.request
import urllib.error
from datetime import datetime
from typing import List, Optional, Dict, Any
from playwright.async_api import async_playwright, Page, Browser, BrowserContext

from src.core.models import VintedItem
from src.utils.security import SessionManager

class VintedPriceUpdater:
    """
    Classe core para atualização de preços no Vinted.
    Gerencia a automação do browser via Playwright.
    """
    
    def __init__(
        self,
        email: str,
        password: str,
        logger: logging.Logger,
        headless: bool = True,
        price_decrease: float = 0.10,
        stop_event: Optional[asyncio.Event] = None,
        browser_type: str = "chromium",
        executable_path: Optional[str] = None,
        remote_debugging_port: Optional[int] = None,
        active_tab_url: Optional[str] = None,
        artifacts_dir: Optional[str] = None,
        persist_results: bool = True,
        persist_session: bool = True,
    ):
        self.email = email
        self.password = password
        self.logger = logger
        self.headless = headless
        self.price_decrease = price_decrease
        self.stop_event = stop_event or asyncio.Event()
        self.browser_type = browser_type.lower()
        self.executable_path = executable_path
        self.remote_debugging_port = remote_debugging_port
        self.active_tab_url = active_tab_url
        self.artifacts_dir = (artifacts_dir or "").strip() or None
        self.persist_results = bool(persist_results)
        self.persist_session = bool(persist_session) and not bool(self.remote_debugging_port)
        self.session_manager: Optional[SessionManager] = (
            SessionManager(base_dir=self.artifacts_dir) if self.persist_session else None
        )
        
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.items: List[VintedItem] = []
        self.last_results_file: Optional[str] = None
        self._lock_fd: Optional[int] = None
        
        self.results = {
            'success': [],
            'failed': [],
            'skipped': [],
            'audit': [],
        }

    async def _check_stop(self) -> bool:
        """Verifica se a execução deve parar."""
        if self.stop_event.is_set():
            self.logger.warning("Operação interrompida pelo usuário.")
            return True
        return False

    def _parse_price_to_float(self, raw_value: str) -> Optional[float]:
        text = (raw_value or "").strip()
        if not text:
            return None
        text = text.replace("\u202f", " ").replace("\xa0", " ")
        match = re.search(r"(\d+(?:[.,]\d+)?)", text)
        if not match:
            return None
        try:
            return float(match.group(1).replace(",", "."))
        except Exception:
            return None

    async def _confirm_price_saved(
        self,
        item: VintedItem,
        price_input,
        expected_new_price: float,
    ) -> bool:
        if not self.page:
            return False

        page = self.page
        redirected = False

        try:
            current_url = page.url or ""
            # Já voltou pro perfil?
            if "/member/" in current_url and "/items/" not in current_url:
                self.logger.info(f"[CONFIRM] Já na página de perfil: {current_url}")
                redirected = True
            else:
                self.logger.info("[CONFIRM] Aguardando redirecionamento para página de perfil...")
                await page.wait_for_url(
                    lambda url: "/member/" in url and "/items/" not in url,
                    timeout=30000,
                )
                self.logger.info(f"[CONFIRM] Redirecionamento detectado para perfil: {page.url}")
                redirected = True
        except Exception as e:
            self.logger.error(f"[CONFIRM] Falha ao aguardar redirecionamento para perfil: {e}")
            redirected = False

        # Se houve redirecionamento para o perfil e não há alerta de erro, considera sucesso
        try:
            alert = page.locator('div[role="alert"]').first
            if await alert.is_visible():
                text = (await alert.text_content()) or ""
                if re.search(r"(erro|error|invalid|invalide|échec|echec|failed)", text, re.I):
                    self.logger.error(f"[CONFIRM] Erro ao salvar {item.title}: {text.strip()}")
                    return False
        except Exception:
            pass

        if redirected:
            self.logger.info(f"[CONFIRM] Sucesso confirmado por redirecionamento para perfil ({item.title})")
            return True

        # Fallback: ainda na página de edição, valida pelo input
        try:
            current_value = await price_input.input_value()
            parsed = self._parse_price_to_float(current_value)
            if parsed is not None and abs(parsed - expected_new_price) < 0.01:
                self.logger.info(f"[CONFIRM] Sucesso confirmado pelo valor do input para {item.title}")
                return True
        except Exception as e:
            self.logger.warning(f"[CONFIRM] Falha ao ler input de preço para {item.title}: {e}")

        self.logger.error(f"[CONFIRM] Não foi possível confirmar salvamento para {item.title}")
        return False

    def _acquire_run_lock(self) -> bool:
        lock_path = self._artifact_path("vinted_updater.lock")
        try:
            self._lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.write(self._lock_fd, str(os.getpid()).encode("utf-8"))
            return True
        except FileExistsError:
            return False

    def _release_run_lock(self) -> None:
        lock_path = self._artifact_path("vinted_updater.lock")
        try:
            if self._lock_fd is not None:
                os.close(self._lock_fd)
        except Exception:
            pass
        self._lock_fd = None
        try:
            if os.path.exists(lock_path):
                os.remove(lock_path)
        except Exception:
            pass

    def _artifact_path(self, filename: str) -> str:
        if not self.artifacts_dir:
            return filename
        os.makedirs(self.artifacts_dir, exist_ok=True)
        return os.path.join(self.artifacts_dir, filename)

    def _slice_items_by_range(self, items: List[VintedItem], start_index: int, end_index: int) -> List[VintedItem]:
        if start_index < 1 or end_index < 1:
            raise ValueError("Os índices do intervalo devem ser >= 1.")
        if start_index > end_index:
            raise ValueError("O índice inicial deve ser menor ou igual ao índice final.")
        if end_index > len(items):
            raise IndexError("O índice final está fora do tamanho da lista de itens.")
        return items[start_index - 1 : end_index]

    async def handle_initial_modals(self) -> None:
        if not self.page:
            return

        page = self.page

        cookie_selectors = [
            "button#onetrust-accept-btn-handler",
            "button:has-text('Tout accepter')",
            "button:has-text('Accepter')",
            "button:has-text('Accept')",
        ]

        for selector in cookie_selectors:
            locator = page.locator(selector).first
            try:
                await locator.wait_for(state="visible", timeout=5000)
            except Exception:
                continue
            try:
                await locator.click(timeout=5000)
                await page.wait_for_timeout(250)
            except Exception:
                pass
            break

        localization_submit = page.locator('button[data-testid="localization-modal-submit"]').first
        try:
            await localization_submit.wait_for(state="visible", timeout=5000)
        except Exception:
            return

        try:
            if not await localization_submit.is_enabled():
                country_selectors = [
                    'div[data-testid="localization-modal-country-select"]',
                    'button[data-testid="localization-modal-country-select"]',
                    '[data-testid="localization-modal-country-select"]',
                ]
                for selector in country_selectors:
                    country = page.locator(selector).first
                    try:
                        await country.wait_for(state="visible", timeout=5000)
                        await country.click(timeout=5000)
                        option_fr = page.get_by_role("option", name=re.compile(r"^france$", re.I)).first
                        try:
                            await option_fr.wait_for(state="visible", timeout=5000)
                            await option_fr.click(timeout=5000)
                        except Exception:
                            first_opt = page.get_by_role("option").first
                            try:
                                await first_opt.wait_for(state="visible", timeout=5000)
                                await first_opt.click(timeout=5000)
                            except Exception:
                                pass
                        await page.wait_for_timeout(250)
                        break
                    except Exception:
                        continue

            await localization_submit.click(timeout=5000)
            await page.wait_for_timeout(250)
        except Exception:
            pass

    async def init_browser(self):
        """Inicializa o navegador Playwright (Launch ou Connect)."""
        try:
            self.playwright = await async_playwright().start()

            # MODO 1: Conectar a navegador existente (CDP)
            if self.remote_debugging_port:
                cdp_url = f"http://localhost:{self.remote_debugging_port}"
                self.logger.info(f"Conectando a navegador existente em {cdp_url}...")
                
                # Pre-check: Verificar se a porta está acessível
                try:
                    with urllib.request.urlopen(f"{cdp_url}/json/version", timeout=2) as response:
                        if response.status != 200:
                            raise Exception(f"Status HTTP {response.status}")
                except Exception as e:
                    self.logger.error(f"Não foi possível encontrar navegador na porta {self.remote_debugging_port}.")
                    self.logger.error(f"DICA: Inicie o Chrome/Edge com: --remote-debugging-port={self.remote_debugging_port}")
                    self.logger.error(f"Erro de conexão: {e}")
                    raise Exception("Navegador não detectado. Verifique se ele foi iniciado com a porta de debug correta.")

                try:
                    # Tenta conectar via Chromium (funciona para Chrome/Edge/Brave baseados em Chromium)
                    self.browser = await self.playwright.chromium.connect_over_cdp(cdp_url, timeout=30000)
                    
                    # Usa o primeiro contexto disponível ou cria um
                    if self.browser.contexts:
                        self.context = self.browser.contexts[0]
                    else:
                        self.context = await self.browser.new_context()
                    
                    # A página será definida posteriormente via set_active_page ou pega a primeira
                    if self.context.pages:
                        self.page = self.context.pages[0]
                    else:
                        self.page = await self.context.new_page()
                        
                    self.logger.info("Conectado ao navegador com sucesso!")
                    return
                except Exception as e:
                    self.logger.error(f"Falha ao conectar via CDP: {e}")
                    raise

            # MODO 2: Lançar novo navegador
            self.logger.info(f"DEBUG: Iniciando browser {self.browser_type} (headless={self.headless})")
            
            launch_args = {
                "headless": bool(self.headless)
            }
            
            if self.executable_path:
                launch_args["executable_path"] = self.executable_path
                self.logger.info(f"Usando executável customizado: {self.executable_path}")

            if self.browser_type == "firefox":
                self.browser = await self.playwright.firefox.launch(**launch_args)
            elif self.browser_type == "webkit":
                self.browser = await self.playwright.webkit.launch(**launch_args)
            else:
                # Default to chromium
                if self.browser_type == "chrome":
                    launch_args["channel"] = "chrome"
                elif self.browser_type == "edge":
                    launch_args["channel"] = "msedge"
                # Se for "chromium" ou "custom", não precisa de channel se executable_path for passado
                
                self.browser = await self.playwright.chromium.launch(**launch_args)

            self.context = await self.browser.new_context()
            self.page = await self.context.new_page()
            self.logger.info(f"Navegador {self.browser_type} inicializado.")
        except Exception as e:
            self.logger.error(f"Erro ao inicializar navegador: {e}")
            raise

    async def get_open_tabs(self) -> List[Dict[str, Any]]:
        if not self.browser:
            return []

        contexts: List[BrowserContext] = []
        if self.browser.contexts:
            contexts = list(self.browser.contexts)
        elif self.context:
            contexts = [self.context]

        pages: List[Page] = []
        for ctx in contexts:
            try:
                pages.extend(list(ctx.pages))
            except Exception:
                continue

        results: List[Dict[str, Any]] = []
        for idx, page in enumerate(pages):
            url: str = ""
            title: str = ""
            try:
                url = page.url or ""
            except Exception:
                url = ""
            try:
                title = await page.title()
            except Exception:
                title = ""

            results.append({"index": idx, "title": title or "(sem título)", "url": url or ""})

        return results

    async def set_active_page(self, tab_index: int) -> None:
        if not self.browser:
            raise RuntimeError("Browser não inicializado.")

        contexts: List[BrowserContext] = []
        if self.browser.contexts:
            contexts = list(self.browser.contexts)
        elif self.context:
            contexts = [self.context]

        pages: List[Page] = []
        for ctx in contexts:
            pages.extend(list(ctx.pages))

        if tab_index < 0 or tab_index >= len(pages):
            raise IndexError("Índice de aba inválido.")

        self.page = pages[tab_index]
        self.context = self.page.context

    async def set_active_page_by_url(self, url: str) -> bool:
        if not self.browser:
            raise RuntimeError("Browser não inicializado.")

        contexts: List[BrowserContext] = []
        if self.browser.contexts:
            contexts = list(self.browser.contexts)
        elif self.context:
            contexts = [self.context]

        pages: List[Page] = []
        for ctx in contexts:
            pages.extend(list(ctx.pages))

        for page in pages:
            try:
                if (page.url or "") == url:
                    self.page = page
                    self.context = page.context
                    return True
            except Exception:
                continue

        for page in pages:
            try:
                if url and url in (page.url or ""):
                    self.page = page
                    self.context = page.context
                    return True
            except Exception:
                continue

        return False

    async def close_browser(self):
        """Fecha o navegador de forma segura."""
        # Se estiver em modo CDP (navegador existente), apenas desconecta
        if self.remote_debugging_port:
            try:
                if self.browser:
                    await self.browser.close() # No modo CDP, isso apenas desconecta
                if self.playwright:
                    await self.playwright.stop()
                self.logger.info("Desconectado do navegador (sessão mantida).")
            except Exception as e:
                self.logger.error(f"Erro ao desconectar: {e}")
            return

        # Modo Automático (Headless/Novo) - Fecha tudo
        if self.page:
            try:
                await self.page.close()
            except: pass
        if self.context:
            try:
                await self.context.close()
            except: pass
        if self.browser:
            try:
                await self.browser.close()
            except: pass
        if self.playwright:
            try:
                await self.playwright.stop()
            except: pass
        self.logger.info("Navegador fechado.")

    async def login(self) -> bool:
        """Realiza login na conta Vinted."""
        try:
            if await self._check_stop(): return False

            # No modo remoto (CDP), tentamos ser mais inteligentes
            if self.remote_debugging_port and self.page:
                current_url = self.page.url or ""
                self.logger.info(f"Modo remoto: Verificando página atual: {current_url}")
                
                # Verifica se já estamos logados pelo header ou URL de perfil
                is_logged = False
                if "/member/" in current_url or "/items" in current_url:
                    is_logged = True
                else:
                    # Tenta detectar seletor de logado na página atual
                    try:
                        user_menu = self.page.locator('[data-testid="header-user-menu"], a[href="/inbox"]')
                        if await user_menu.count() > 0:
                            is_logged = True
                    except: pass
                
                if is_logged:
                    self.logger.info("Sessão ativa detectada no navegador remoto.")
                    return True

            # --- DETECÇÃO DE SESSÃO (Home + Header) ---
            self.logger.info("Verificando estado da sessão...")
            await self.page.goto("https://www.vinted.fr/", wait_until="domcontentloaded")
            
            # Aceitar cookies e lidar com modais iniciais (imediatamente após domcontentloaded)
            await self.handle_initial_modals()

            # Aguarda carregamento do corpo (tolerante a scripts quebrados)
            try:
                await self.page.wait_for_load_state("load", timeout=10000)
            except Exception:
                pass
                
            # Verifica elemento que só existe logado (Menu do usuário ou Inbox)
            user_menu = self.page.locator('[data-testid="header-user-menu"], a[href="/inbox"]')
            try:
                # Aguarda um pouco para ver se o header carrega
                await user_menu.first.wait_for(state="visible", timeout=5000)
                self.logger.info("Sessão válida encontrada! Login pulado.")
                return True
            except Exception:
                self.logger.info("Sessão expirada ou inexistente. Iniciando fluxo de login...")

            # --- FLUXO DE LOGIN ---
            # Não usamos /login direto (404), usamos a página de seleção de tipo
            login_entry_url = "https://www.vinted.fr/member/signup/select_type?ref_url=%2F"
            await self.page.goto(login_entry_url, wait_until="domcontentloaded")
            
            # Aceitar cookies e lidar com modais (também pode aparecer na página de login)
            await self.handle_initial_modals()

            try:
                await self.page.wait_for_load_state("load", timeout=10000)
            except Exception:
                pass
            
            if await self._check_stop(): return False

            # Clica no link que contém 'e-mail' para abrir o formulário
            try:
                email_login_btn = self.page.get_by_role("button", name=re.compile(r"e-mail", re.I))
                if await email_login_btn.count() == 0:
                    email_login_btn = self.page.locator('button:has-text("e-mail"), a:has-text("e-mail")')
                
                await email_login_btn.first.click()
                self.logger.debug("Botão de login por e-mail clicado.")
            except Exception as e:
                self.logger.error(f"Não foi possível encontrar o botão de login por e-mail: {e}")
                # Tenta prosseguir mesmo assim, talvez o formulário já esteja visível
            
            # Preenche credenciais (Novos seletores: input#username e input#password)
            self.logger.info("Preenchendo credenciais...")
            try:
                # Tenta seletores específicos primeiro, depois fallbacks
                username_input = self.page.locator("input#username, input[name='email'], input[name='login']")
                password_input = self.page.locator("input#password, input[name='password']")
                
                await username_input.first.wait_for(state="visible", timeout=10000)
                await username_input.first.fill(self.email)
                await self.page.wait_for_timeout(300)
                
                await password_input.first.fill(self.password)
                await self.page.wait_for_timeout(300)
                
                # Botão de submit (geralmente dentro do formulário)
                submit_btn = self.page.locator("button[type='submit'], .c-button--primary")
                await submit_btn.first.click()
            except Exception as e:
                self.logger.error(f"Erro ao preencher formulário de login: {e}")
                return False
            
            # Aguarda redirecionamento ou erro
            try:
                # Após login, deve ir para home ou perfil
                await self.page.wait_for_url(lambda url: "/member/" in url or url == "https://www.vinted.fr/", timeout=20000)
                self.logger.info("Login realizado com sucesso!")
                
                if self.session_manager and self.context:
                    storage = await self.context.storage_state()
                    self.session_manager.save_session(storage)
                
                return True
            except Exception:
                # Tenta verificar se houve erro de login visível
                error_msg = self.page.locator('div[role="alert"], .c-alert--error').first
                if await error_msg.is_visible():
                    text = await error_msg.text_content()
                    self.logger.error(f"Erro de login: {text.strip()}")
                else:
                    self.logger.error("Timeout ou falha no login.")
                return False

        except Exception as e:
            self.logger.error(f"Exceção durante login: {e}")
            return False

    async def fetch_items_from_profile_page(self, limit: int = 10) -> List[VintedItem]:
        try:
            if await self._check_stop():
                return []

            if not self.page:
                return []

            locator = self.page.locator('a[href*="/items/"]')
            count = await locator.count()
            if count <= 0:
                self.logger.warning("Nenhum link de item encontrado na página atual.")
                return []

            item_ids: List[str] = []
            urls: List[str] = []
            for i in range(count):
                href = await locator.nth(i).get_attribute("href")
                if not href:
                    continue
                match = re.search(r"/items/(\d+)", href)
                if not match:
                    continue
                item_id = match.group(1)
                if item_id in item_ids:
                    continue
                item_ids.append(item_id)
                urls.append(f"https://www.vinted.fr/items/{item_id}")
                if len(item_ids) >= limit:
                    break

            self.items = [
                VintedItem(item_id=item_id, title=f"Item {item_id}", current_price=0.0, url=url)
                for item_id, url in zip(item_ids, urls)
            ]
            self.logger.info(f"Itens encontrados no perfil atual: {len(self.items)}")
            return self.items
        except Exception:
            self.logger.exception("Erro ao buscar itens a partir do perfil")
            return []

    async def fetch_items(self, limit: int = 10) -> List[VintedItem]:
        """Busca os itens do usuário."""
        try:
            if await self._check_stop(): return []
            
            self.logger.info(f"Buscando últimos {limit} itens...")
            # Atualizado para /member/items pois /member/general retorna 404
            await self.page.goto("https://www.vinted.fr/member/items", wait_until="domcontentloaded")
            await self.handle_initial_modals()
            
            try:
                await self.page.wait_for_load_state("load", timeout=10000)
            except Exception:
                pass

            # Scroll simples
            for _ in range(3):
                if await self._check_stop(): return []
                await self.page.evaluate("window.scrollBy(0, window.innerHeight)")
                await self.page.wait_for_timeout(500)
            
            # Extração via JS robusta
            items_data = await self.page.evaluate(r"""
                () => {
                    // Tenta encontrar itens pelo seletor de grid ou atributo direto
                    const items = document.querySelectorAll('[data-testid="grid-item"], [data-item-id]');
                    return Array.from(items).map(item => {
                        // ID: tenta atributo direto ou extrair do link
                        let itemId = item.getAttribute('data-item-id');
                        const linkEl = item.querySelector('a');
                        
                        if (!itemId && linkEl) {
                             const match = linkEl.href.match(/\/items\/(\d+)/);
                             if (match) itemId = match[1];
                        }
                        
                        if (!itemId) return null;

                        // Title
                        const titleEl = item.querySelector('h2, [data-testid="item-box-title"], .web_ui__ItemBox__title, [title]');
                        const title = titleEl ? (titleEl.getAttribute('title') || titleEl.textContent) : '';

                        // Price
                        const priceEl = item.querySelector('[data-testid="item-price"], .web_ui__ItemBox__price, h3'); 
                        let price = priceEl ? priceEl.textContent : '';
                        
                        // Fallback de preço: busca texto com moeda no container
                        if (!price) {
                            const text = item.innerText || "";
                            const match = text.match(/[0-9]+[.,]?[0-9]*\s?[€]/);
                            if (match) price = match[0];
                        }

                        // URL
                        const url = linkEl ? linkEl.href : '';

                        return { itemId, title, price, url };
                    }).filter(i => i !== null);
                }
            """)
            
            self.items = []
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
                    self.logger.info(f"Item encontrado: {item.title} (€{item.current_price})")
                except Exception as e:
                    self.logger.warning(f"Erro ao parsear item {data.get('title')}: {e}")
            
            return self.items
            
        except Exception as e:
            self.logger.error(f"Erro ao buscar itens: {e}")
            return []

    async def update_item_price(self, item: VintedItem) -> bool:
        try:
            self.logger.info(f"Processando: {item.title}...")
            if not self.page:
                return False

            edit_url = f"https://www.vinted.fr/items/{item.item_id}/edit"
            await self.page.goto(edit_url, wait_until="domcontentloaded")
            await self.handle_initial_modals()

            try:
                await self.page.wait_for_load_state("load", timeout=10000)
            except Exception:
                pass

            current_url = self.page.url or ""
            if re.search(r"/member/signup|/login", current_url, re.I):
                self.logger.error(f"Sem permissão para editar (redirecionado para autenticação): {item.title}")
                return False

            price_input = self.page.locator("input#price")
            await price_input.wait_for(state="visible", timeout=15000)

            current_price_str = await price_input.input_value()
            current_price = self._parse_price_to_float(current_price_str)
            if current_price is None:
                self.logger.warning(f"Preço atual inválido para {item.title}: {current_price_str}")
                return False

            new_price = round(current_price - float(self.price_decrease), 2)
            if new_price <= 0:
                self.logger.warning(f"Novo preço inválido: {new_price}")
                return False

            formatted_price = f"{new_price:.2f}".replace(".", ",")

            await price_input.click()
            try:
                await self.page.keyboard.press("Control+A")
            except Exception:
                try:
                    await self.page.keyboard.press("Meta+A")
                except Exception:
                    pass
            await self.page.keyboard.press("Backspace")
            await price_input.type(formatted_price, delay=50)
            await price_input.press("Tab")

            self.logger.info(f"Alterando preço: €{current_price} -> €{new_price}")

            validate_button = self.page.get_by_role("button", name="Valider")
            await validate_button.wait_for(state="visible", timeout=15000)
            deadline = asyncio.get_running_loop().time() + 15.0
            while True:
                if await validate_button.is_enabled():
                    break
                if asyncio.get_running_loop().time() >= deadline:
                    self.logger.error('Botão "Valider" permaneceu desabilitado após atualizar o preço.')
                    return False
                await self.page.wait_for_timeout(200)
            await validate_button.click(timeout=15000)

            saved = await self._confirm_price_saved(item=item, price_input=price_input, expected_new_price=new_price)
            if saved:
                self.logger.info(f"✓ Salvo com sucesso: {item.title}")
            else:
                self.logger.error(f"✗ Não foi possível confirmar salvamento para {item.title}")
                return False

            self.results["success"].append({"title": item.title, "old": current_price, "new": new_price})
            self.results["audit"].append(
                {
                    "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                    "user": self.email or "remote",
                    "item_id": item.item_id,
                    "title": item.title,
                    "old": current_price,
                    "new": new_price,
                }
            )
            return True
        except Exception as e:
            self.logger.exception(f"✗ Falha crítica em {item.title}")
            self.results["failed"].append({"title": item.title, "error": str(e)})
            return False

    async def run(self, limit: int, start_index: int = 1, end_index: Optional[int] = None):
        """Fluxo principal de execução."""
        try:
            if not self._acquire_run_lock():
                self.logger.error("Já existe uma execução em andamento (lock ativo). Finalize a outra execução e tente novamente.")
                return

            await self.init_browser()
            if self.remote_debugging_port and self.active_tab_url:
                selected = await self.set_active_page_by_url(self.active_tab_url)
                if selected:
                    self.logger.info(f"Aba ativa selecionada: {self.page.url}")
                else:
                    self.logger.warning("Aba selecionada não encontrada. Usando a aba atual.")

            if not self.remote_debugging_port:
                if not await self.login():
                    return

            if self.remote_debugging_port and self.page and "/member/" in (self.page.url or ""):
                fetch_limit = max(limit, end_index or limit)
                items = await self.fetch_items_from_profile_page(fetch_limit)
            else:
                fetch_limit = max(limit, end_index or limit)
                items = await self.fetch_items(fetch_limit)

            if not items:
                self.logger.warning("Nenhum item encontrado.")
                return

            try:
                effective_end = end_index or len(items)
                selected_items = self._slice_items_by_range(items, start_index, effective_end)
            except Exception as e:
                self.logger.error(f"Intervalo inválido: {e}")
                return

            total = len(selected_items)
            self.logger.info(f"Intervalo selecionado: {start_index}..{(end_index or len(items))} ({total} itens)")

            for i, item in enumerate(selected_items, 1):
                if await self._check_stop(): break
                
                self.logger.info(f"--- Item {i}/{total} ---")
                await self.update_item_price(item)
                
                # Delay anti-bot
                if i < total:
                    await self.page.wait_for_timeout(2000)
            
            self.save_results()
            
        except Exception as e:
            self.logger.error(f"Erro crítico no processo: {e}")
        finally:
            await self.close_browser()
            self._release_run_lock()
            self.logger.info("Processo finalizado.")

    def save_results(self):
        """Salva resultados em JSON."""
        if not self.persist_results:
            self.last_results_file = None
            return

        filename = self._artifact_path(f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.results, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Relatório salvo em {filename}")
            self.last_results_file = filename
        except Exception as e:
            self.logger.error(f"Erro ao salvar relatório: {e}")
