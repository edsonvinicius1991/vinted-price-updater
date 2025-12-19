import customtkinter as ctk
import threading
import asyncio
import queue
import logging
from typing import Optional
from tkinter import messagebox
from src.core.updater import VintedPriceUpdater
from src.utils.logger import setup_logger

class VintedApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Configurações da Janela
        self.title("Vinted Price Updater")
        self.geometry("800x600")
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        # Variáveis de Controle
        self.running = False
        self.stop_event = asyncio.Event()
        self.log_queue = queue.Queue()
        self.logger = setup_logger(self.log_queue)
        self.remote_tabs = []

        # Layout
        self._create_widgets()
        
        # Iniciar verificação de logs
        self.after(100, self._process_logs)

    def _create_widgets(self):
        # --- Frame de Credenciais ---
        self.frame_auth = ctk.CTkFrame(self)
        self.frame_auth.pack(pady=10, padx=10, fill="x")

        ctk.CTkLabel(self.frame_auth, text="Email:").grid(row=0, column=0, padx=5, pady=5)
        self.entry_email = ctk.CTkEntry(self.frame_auth, width=250)
        self.entry_email.grid(row=0, column=1, padx=5, pady=5)

        ctk.CTkLabel(self.frame_auth, text="Senha:").grid(row=0, column=2, padx=5, pady=5)
        self.entry_pass = ctk.CTkEntry(self.frame_auth, show="*", width=250)
        self.entry_pass.grid(row=0, column=3, padx=5, pady=5)

        # --- Frame de Configurações ---
        self.frame_config = ctk.CTkFrame(self)
        self.frame_config.pack(pady=10, padx=10, fill="x")

        ctk.CTkLabel(self.frame_config, text="Redução (€):").grid(row=0, column=0, padx=5)
        self.entry_decrease = ctk.CTkEntry(self.frame_config, width=100)
        self.entry_decrease.insert(0, "0.10")
        self.entry_decrease.grid(row=0, column=1, padx=5)

        ctk.CTkLabel(self.frame_config, text="Limite Itens:").grid(row=0, column=2, padx=5)
        self.entry_limit = ctk.CTkEntry(self.frame_config, width=100)
        self.entry_limit.insert(0, "10")
        self.entry_limit.grid(row=0, column=3, padx=5)

        self.check_headless = ctk.CTkCheckBox(self.frame_config, text="Modo Oculto (Headless)")
        self.check_headless.grid(row=0, column=4, padx=20)

        self.var_range_start = ctk.StringVar(value="1")
        self.var_range_end = ctk.StringVar(value="10")

        ctk.CTkLabel(self.frame_config, text="Intervalo (ordem: recentes→antigos):").grid(row=2, column=0, padx=5, pady=10, sticky="w")
        ctk.CTkLabel(self.frame_config, text="De:").grid(row=2, column=1, padx=5, pady=10, sticky="e")
        self.entry_range_start = ctk.CTkEntry(self.frame_config, width=80, textvariable=self.var_range_start)
        self.entry_range_start.grid(row=2, column=2, padx=5, pady=10, sticky="w")

        ctk.CTkLabel(self.frame_config, text="Até:").grid(row=2, column=3, padx=5, pady=10, sticky="e")
        self.entry_range_end = ctk.CTkEntry(self.frame_config, width=80, textvariable=self.var_range_end)
        self.entry_range_end.grid(row=2, column=4, padx=5, pady=10, sticky="w")

        self.label_selected_count = ctk.CTkLabel(self.frame_config, text="Selecionados: 10")
        self.label_selected_count.grid(row=3, column=4, padx=5, pady=(0, 10), sticky="w")

        self.var_range_start.trace_add("write", lambda *_: self._update_range_preview())
        self.var_range_end.trace_add("write", lambda *_: self._update_range_preview())
        self._update_range_preview()

        # --- Seleção de Navegador ---
        ctk.CTkLabel(self.frame_config, text="Navegador:").grid(row=1, column=0, padx=5, pady=10)
        self.combo_browser = ctk.CTkComboBox(
            self.frame_config, 
            values=["Chromium (Padrão)", "Google Chrome", "Microsoft Edge", "Firefox", "WebKit", "Customizado"],
            command=self._on_browser_change,
            width=150
        )
        self.combo_browser.set("Chromium (Padrão)")
        self.combo_browser.grid(row=1, column=1, padx=5, pady=10)

        self.entry_custom_path = ctk.CTkEntry(self.frame_config, width=250, placeholder_text="Caminho do executável")
        self.entry_custom_path.grid(row=1, column=2, columnspan=2, padx=5, pady=10)
        self.entry_custom_path.grid_remove() # Inicia oculto

        # --- Frame de Modo de Conexão ---
        self.frame_mode = ctk.CTkFrame(self)
        self.frame_mode.pack(pady=5, padx=10, fill="x")
        
        self.var_mode = ctk.StringVar(value="new")
        
        self.radio_new = ctk.CTkRadioButton(
            self.frame_mode, 
            text="Nova Sessão", 
            variable=self.var_mode, 
            value="new",
            command=self._on_mode_change
        )
        self.radio_new.grid(row=0, column=0, padx=10, pady=5)
        
        self.radio_existing = ctk.CTkRadioButton(
            self.frame_mode, 
            text="Conectar Navegador Aberto", 
            variable=self.var_mode, 
            value="existing",
            command=self._on_mode_change
        )
        self.radio_existing.grid(row=0, column=1, padx=10, pady=5)
        
        # Opções de conexão
        self.frame_connect = ctk.CTkFrame(self.frame_mode, fg_color="transparent")
        self.frame_connect.grid(row=1, column=0, columnspan=2, sticky="ew", padx=5)
        self.frame_connect.grid_remove()
        
        ctk.CTkLabel(self.frame_connect, text="Porta Debug:").pack(side="left", padx=5)
        self.entry_port = ctk.CTkEntry(self.frame_connect, width=60)
        self.entry_port.insert(0, "9222")
        self.entry_port.pack(side="left", padx=5)
        
        self.btn_scan = ctk.CTkButton(self.frame_connect, text="🔍 Buscar Abas", width=100, command=self._scan_tabs)
        self.btn_scan.pack(side="left", padx=10)
        
        self.combo_tabs = ctk.CTkComboBox(self.frame_connect, width=300, values=["Nenhuma aba ativa identificada"])
        self.combo_tabs.set("Nenhuma aba ativa identificada")
        self.combo_tabs.pack(side="left", padx=5, fill="x", expand=True)

        # --- Frame de Ações ---
        self.frame_actions = ctk.CTkFrame(self)
        self.frame_actions.pack(pady=10, padx=10, fill="x")

        self.btn_start = ctk.CTkButton(
            self.frame_actions,
            text="INICIAR AUTOMAÇÃO",
            command=self.start_process,
            fg_color="green",
            hover_color="darkgreen",
        )
        self.btn_start.pack(side="left", padx=10, expand=True, fill="x")

        self.btn_stop = ctk.CTkButton(
            self.frame_actions,
            text="PARAR",
            command=self.stop_process,
            state="disabled",
            fg_color="red",
            hover_color="darkred",
        )
        self.btn_stop.pack(side="right", padx=10, expand=True, fill="x")

        # --- Área de Logs ---
        self.textbox_log = ctk.CTkTextbox(self, width=780, height=350)
        self.textbox_log.pack(pady=10, padx=10, fill="both", expand=True)
        self.textbox_log.configure(state="disabled")

    def _on_mode_change(self):
        """Alterna visibilidade de opções baseada no modo."""
        mode = self.var_mode.get()
        if mode == "existing":
            self.frame_connect.grid()
            self.frame_auth.pack_forget() # Opcional: Esconder auth se já estiver logado
            self.logger.info("Modo Conexão: Certifique-se de iniciar o navegador com '--remote-debugging-port=9222'")
            self.btn_start.configure(state="disabled")
        else:
            self.frame_connect.grid_remove()
            self.frame_auth.pack(pady=10, padx=10, fill="x", before=self.frame_config)
            self.remote_tabs = []
            self.combo_tabs.configure(values=["Nenhuma aba ativa identificada"])
            self.combo_tabs.set("Nenhuma aba ativa identificada")
            self.btn_start.configure(state="normal")

    def _scan_tabs(self):
        """Busca abas abertas no navegador remoto."""
        try:
            port = int(self.entry_port.get())
            self.btn_start.configure(state="disabled")
            
            # Executa busca em thread separada para não travar UI
            def run_scan():
                async def scan():
                    try:
                        updater = VintedPriceUpdater(
                            email="", password="", logger=self.logger, 
                            remote_debugging_port=port
                        )
                        await updater.init_browser() # Conecta
                        tabs = await updater.get_open_tabs()
                        await updater.close_browser() # Desconecta
                        return tabs
                    except Exception as e:
                        self.logger.exception("Erro ao buscar abas")
                        return []

                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                tabs = loop.run_until_complete(scan())
                loop.close()
                
                # Atualiza UI
                if tabs:
                    self.remote_tabs = tabs
                    values = [f"{t['title']} ({t['url']})" for t in tabs]
                    self.after(0, lambda: self.combo_tabs.configure(values=values))
                    self.after(0, lambda: self.combo_tabs.set(values[0]))
                    self.after(0, lambda: self.btn_start.configure(state="normal"))
                    self.logger.info(f"{len(tabs)} abas encontradas.")
                else:
                    self.remote_tabs = []
                    self.after(0, lambda: self.combo_tabs.configure(values=["Nenhuma aba ativa identificada"]))
                    self.after(0, lambda: self.combo_tabs.set("Nenhuma aba ativa identificada"))
                    self.logger.warning("Nenhuma aba encontrada ou erro na conexão.")

            threading.Thread(target=run_scan, daemon=True).start()
            
        except ValueError:
            self.logger.error("Porta inválida.")

    def _on_browser_change(self, choice):
        """Mostra/Oculta campo de caminho customizado."""
        if choice == "Customizado":
            self.entry_custom_path.grid()
        else:
            self.entry_custom_path.grid_remove()

    def _update_range_preview(self):
        try:
            start = int((self.var_range_start.get() or "").strip())
            end = int((self.var_range_end.get() or "").strip())
        except Exception:
            self.label_selected_count.configure(text="Selecionados: -")
            return

        if start < 1 or end < 1 or start > end:
            self.label_selected_count.configure(text="Selecionados: 0")
            return

        self.label_selected_count.configure(text=f"Selecionados: {end - start + 1}")

    def log(self, message: str):
        """Adiciona mensagem à caixa de texto."""
        # Verifica se o widget ainda existe antes de tentar acessar
        if not hasattr(self, 'textbox_log') or not self.textbox_log.winfo_exists():
            return

        self.textbox_log.configure(state="normal")
        self.textbox_log.insert("end", message + "\n")
        self.textbox_log.see("end")
        self.textbox_log.configure(state="disabled")

    def _process_logs(self):
        """Consome a fila de logs e atualiza a UI."""
        # Se a janela foi destruída, para o processamento
        if not self.winfo_exists():
            return

        while not self.log_queue.empty():
            try:
                msg = self.log_queue.get_nowait()
                self.log(msg)
            except queue.Empty:
                break
        
        # Reagendar apenas se a janela ainda existir
        if self.winfo_exists():
            self.after(100, self._process_logs)

    def start_process(self):
        """Inicia a thread de automação."""
        email = self.entry_email.get()
        password = self.entry_pass.get()
        
        mode = self.var_mode.get()
        remote_port = None
        remote_tab_url = None
        
        if mode == "new":
            if not email or not password:
                self.logger.error("Email e Senha são obrigatórios!")
                return
        else:
            # Modo existente
            try:
                remote_port = int(self.entry_port.get())
                self.logger.info(f"Iniciando em modo remoto na porta {remote_port}")
            except ValueError:
                self.logger.error("Porta inválida.")
                return

            selected = self.combo_tabs.get().strip()
            if not self.remote_tabs or not selected:
                self.logger.error("Busque as abas e selecione uma antes de iniciar.")
                return

            for tab in self.remote_tabs:
                label = f"{tab.get('title', '')} ({tab.get('url', '')})"
                if label == selected:
                    remote_tab_url = tab.get("url") or None
                    break

            if not remote_tab_url:
                self.logger.error("Não foi possível resolver a aba selecionada. Faça 'Buscar Abas' novamente.")
                return

        try:
            decrease = float(self.entry_decrease.get().replace(',', '.'))
            limit = int(self.entry_limit.get())
        except ValueError:
            self.logger.error("Valores numéricos inválidos.")
            return

        try:
            start_index = int((self.var_range_start.get() or "").strip())
            end_index = int((self.var_range_end.get() or "").strip())
        except ValueError:
            self.logger.error("Intervalo inválido: use números inteiros.")
            return

        if start_index < 1 or end_index < 1:
            self.logger.error("Intervalo inválido: índices devem ser >= 1.")
            return

        if start_index > end_index:
            self.logger.error("Intervalo inválido: o índice inicial deve ser <= o final.")
            return

        self.running = True
        self.stop_event.clear()
        self._toggle_inputs(False)
        
        # Inicia Thread separada
        raw_headless = self.check_headless.get()
        headless_val = bool(raw_headless)
        self.logger.info(f"DEBUG: Headless Checkbox Raw: {raw_headless} ({type(raw_headless)}) -> Converted: {headless_val} ({type(headless_val)})")
        
        # Mapeamento de escolha para tipo interno
        browser_choice = self.combo_browser.get()
        browser_map = {
            "Chromium (Padrão)": "chromium",
            "Google Chrome": "chrome",
            "Microsoft Edge": "edge",
            "Firefox": "firefox",
            "WebKit": "webkit",
            "Customizado": "chromium" # Assume chromium base para custom
        }
        browser_type = browser_map.get(browser_choice, "chromium")
        
        executable_path = None
        if browser_choice == "Customizado":
            path = self.entry_custom_path.get().strip()
            if path:
                executable_path = path
            else:
                self.logger.warning("Caminho customizado vazio. Usando Chromium padrão.")
        
        thread = threading.Thread(
            target=self._run_async_loop,
            args=(email, password, decrease, limit, start_index, end_index, headless_val, browser_type, executable_path, remote_port, remote_tab_url),
            daemon=True
        )
        thread.start()

    def stop_process(self):
        """Solicita parada da automação."""
        if self.running:
            self.logger.warning("Solicitando parada... aguarde finalizar a ação atual.")
            self.stop_event.set() # Sinaliza para o asyncio parar

    def _toggle_inputs(self, enable: bool):
        state = "normal" if enable else "disabled"
        self.entry_email.configure(state=state)
        self.entry_pass.configure(state=state)
        self.entry_decrease.configure(state=state)
        self.entry_limit.configure(state=state)
        self.entry_range_start.configure(state=state)
        self.entry_range_end.configure(state=state)
        self.check_headless.configure(state=state)
        self.combo_browser.configure(state=state)
        self.entry_custom_path.configure(state=state)
        self.btn_start.configure(state=state)
        self.btn_stop.configure(state="normal" if not enable else "disabled")

    def _run_async_loop(self, email, password, decrease, limit, start_index, end_index, headless, browser_type, executable_path, remote_port=None, remote_tab_url=None):
        """Executa o loop asyncio."""
        updater = None
        try:
            updater = VintedPriceUpdater(
                email=email,
                password=password,
                logger=self.logger,
                headless=headless,
                price_decrease=decrease,
                stop_event=self.stop_event,
                browser_type=browser_type,
                executable_path=executable_path,
                remote_debugging_port=remote_port,
                active_tab_url=remote_tab_url,
            )
            
            asyncio.run(updater.run(limit=limit, start_index=start_index, end_index=end_index))
            
        except Exception as e:
            self.logger.exception("Erro na thread principal")
        finally:
            if updater:
                try:
                    success_count = len(updater.results.get("success", []))
                    failed_count = len(updater.results.get("failed", []))
                    skipped_count = len(updater.results.get("skipped", []))
                    results_file = updater.last_results_file or "N/A"
                    self.after(
                        0,
                        lambda: messagebox.showinfo(
                            "Vinted Price Updater",
                            f"Processo finalizado.\n\nSucesso: {success_count}\nFalhas: {failed_count}\nIgnorados: {skipped_count}\nRelatório: {results_file}",
                        ),
                    )
                except Exception:
                    pass

            # Retorna estado da UI na thread principal
            self.after(0, lambda: self._toggle_inputs(True))
            self.running = False
