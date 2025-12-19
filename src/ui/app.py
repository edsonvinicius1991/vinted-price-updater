import customtkinter as ctk
import threading
import asyncio
import queue
import logging
from typing import Optional
import os
import sys
import tempfile
import shutil
import urllib.request
import urllib.error
from tkinter import messagebox
from src.core.updater import VintedPriceUpdater
from src.utils.logger import setup_logger
from src.utils.launcher import BrowserLauncher

class VintedApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Configurações da Janela
        self.title("Vinted Price Updater")
        self.geometry("560x600")
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        # Variáveis de Controle
        self.running = False
        self.stop_event = asyncio.Event()
        self.log_queue = queue.Queue()
        self.logger = setup_logger(self.log_queue)
        self.remote_tabs = []
        self.portable_mode = os.environ.get("VINTED_PORTABLE", "").strip() == "1" or bool(getattr(sys, "frozen", False))
        self.artifacts_dir = tempfile.mkdtemp(prefix="vinted_updater_") if self.portable_mode else None
        self.launch_handle = None
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Layout Moderno
        self._create_widgets()
        
        # Iniciar verificação de logs
        self.after(100, self._process_logs)

    def _on_close(self):
        try:
            self.stop_event.set()
        except Exception:
            pass

        try:
            BrowserLauncher.cleanup_launch(self.launch_handle)
        except Exception:
            pass
        self.launch_handle = None

        if self.artifacts_dir and os.path.isdir(self.artifacts_dir):
            try:
                shutil.rmtree(self.artifacts_dir, ignore_errors=True)
            except Exception:
                pass
        self.artifacts_dir = None

        try:
            self.destroy()
        except Exception:
            pass

    def _create_widgets(self):
        # --- Frame Principal ---
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=20, pady=20)

        # --- Seção 1: Conexão (Topo) ---
        self.frame_connect_section = ctk.CTkFrame(self.main_container)
        self.frame_connect_section.pack(fill="x", pady=(0, 15))
        
        # Título da Seção
        ctk.CTkLabel(
            self.frame_connect_section, 
            text="1. Conexão com Navegador", 
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=15, pady=(10, 5))

        # Grid interno para controles de conexão
        self.grid_connect = ctk.CTkFrame(self.frame_connect_section, fg_color="transparent")
        self.grid_connect.pack(fill="x", padx=10, pady=(0, 10))
        
        # Configurar coluna para expansão (responsividade)
        self.grid_connect.grid_columnconfigure(3, weight=1)

        # Porta Debug
        ctk.CTkLabel(self.grid_connect, text="Porta Debug:").grid(row=0, column=0, padx=5, sticky="w")
        self.entry_port = ctk.CTkEntry(self.grid_connect, width=80)
        self.entry_port.insert(0, "9222")
        self.entry_port.grid(row=0, column=1, padx=5, sticky="w")

        self.btn_self_test = ctk.CTkButton(
            self.grid_connect,
            text="✅ Verificar",
            command=self._run_self_test,
            width=110,
        )
        self.btn_self_test.grid(row=0, column=2, padx=(10, 5), sticky="e")

        # Seleção de Abas (Com botão de busca ao lado)
        ctk.CTkLabel(self.grid_connect, text="Selecione a aba do Vinted:").grid(row=1, column=0, columnspan=4, padx=5, pady=(10,0), sticky="w")
        
        self.btn_scan = ctk.CTkButton(
            self.grid_connect, 
            text="🔍 Buscar", 
            command=self._scan_tabs,
            width=80
        )
        self.btn_scan.grid(row=2, column=0, padx=(5, 5), pady=(5,0), sticky="w")

        self.combo_tabs = ctk.CTkComboBox(
            self.grid_connect, 
            width=300, 
            values=["(Aguardando busca...)"]
        )
        self.combo_tabs.set("(Aguardando busca...)")
        self.combo_tabs.grid(row=2, column=1, columnspan=3, padx=(0, 5), pady=(5,0), sticky="ew")

        # Botão Lançar Navegador (Linha separada ou canto)
        self.btn_launch = ctk.CTkButton(
            self.grid_connect, 
            text="🚀 Abrir Navegador (Debug)", 
            command=self._open_launch_modal,
            width=180,
            fg_color="#3B8ED0", 
            hover_color="#36719F"
        )
        self.btn_launch.grid(row=0, column=3, padx=10, sticky="e")

        # Aviso sobre navegadores
        self.lbl_browser_hint = ctk.CTkLabel(
            self.grid_connect,
            text="ℹ️ Dica: Use 'Abrir Navegador' se o seu Chrome/Edge não aparecer na busca.",
            text_color="gray",
            font=ctk.CTkFont(size=11)
        )
        self.lbl_browser_hint.grid(row=3, column=0, columnspan=4, padx=5, pady=(5,0), sticky="w")

        # --- Seção 2: Configuração (Meio) ---
        self.frame_config_section = ctk.CTkFrame(self.main_container)
        self.frame_config_section.pack(fill="x", pady=(0, 15))

        ctk.CTkLabel(
            self.frame_config_section, 
            text="2. Configuração de Atualização", 
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=15, pady=(10, 5))

        self.grid_config = ctk.CTkFrame(self.frame_config_section, fg_color="transparent")
        self.grid_config.pack(fill="x", padx=10, pady=(0, 10))
        
        # Configurar coluna para expansão (responsividade)
        self.grid_config.grid_columnconfigure(2, weight=1)

        # Redução de Preço
        ctk.CTkLabel(self.grid_config, text="Redução de Preço (€):").grid(row=0, column=0, padx=5, sticky="w")
        self.entry_decrease = ctk.CTkEntry(self.grid_config, width=100)
        self.entry_decrease.insert(0, "0.10")
        self.entry_decrease.grid(row=0, column=1, padx=5, sticky="w")

        # Intervalo de Itens
        self.var_range_start = ctk.StringVar(value="1")
        self.var_range_end = ctk.StringVar(value="10")

        ctk.CTkLabel(self.grid_config, text="Intervalo de Itens:").grid(row=1, column=0, padx=5, pady=(10,0), sticky="w")
        
        self.frame_range_inputs = ctk.CTkFrame(self.grid_config, fg_color="transparent")
        self.frame_range_inputs.grid(row=1, column=1, columnspan=3, pady=(10,0), sticky="w")
        
        ctk.CTkLabel(self.frame_range_inputs, text="De").pack(side="left", padx=(5,2))
        self.entry_range_start = ctk.CTkEntry(self.frame_range_inputs, width=60, textvariable=self.var_range_start)
        self.entry_range_start.pack(side="left", padx=2)
        
        ctk.CTkLabel(self.frame_range_inputs, text="até").pack(side="left", padx=2)
        self.entry_range_end = ctk.CTkEntry(self.frame_range_inputs, width=60, textvariable=self.var_range_end)
        self.entry_range_end.pack(side="left", padx=2)

        self.label_selected_count = ctk.CTkLabel(self.frame_range_inputs, text="(10 itens)")
        self.label_selected_count.pack(side="left", padx=10)

        self.var_range_start.trace_add("write", lambda *_: self._update_range_preview())
        self.var_range_end.trace_add("write", lambda *_: self._update_range_preview())

        # Opções Extras (Oculto / Navegador) - Simplificado
        # Mantemos apenas o checkbox headless visualmente, mas desabilitado se for conexão remota
        # Como o usuário disse que o fluxo é "abrir navegador de preferência", headless não faz sentido no fluxo de conexão.
        # Vamos omitir da UI principal para limpar, já que o foco é conectar em navegador aberto.

        # --- Seção 3: Ações e Logs (Fundo) ---
        self.frame_actions = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.frame_actions.pack(fill="both", expand=True)

        self.btn_start = ctk.CTkButton(
            self.frame_actions,
            text="▶ INICIAR ATUALIZAÇÃO",
            command=self.start_process,
            fg_color="#2CC985", # Vinted green-ish
            hover_color="#25A970",
            height=40,
            font=ctk.CTkFont(size=13, weight="bold")
        )
        self.btn_start.pack(side="top", fill="x", pady=(0, 10))

        self.btn_stop = ctk.CTkButton(
            self.frame_actions,
            text="⏹ PARAR",
            command=self.stop_process,
            state="disabled",
            fg_color="#FF4B4B",
            hover_color="#D43F3F",
            height=30
        )
        self.btn_stop.pack(side="top", fill="x", pady=(0, 10))

        # Área de Logs
        ctk.CTkLabel(self.frame_actions, text="Log de Execução:", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w")
        self.textbox_log = ctk.CTkTextbox(self.frame_actions, height=200)
        self.textbox_log.pack(fill="both", expand=True)
        self.textbox_log.configure(state="disabled")
        
        # Inicializa estado
        self._update_range_preview()

        # Variáveis legadas para compatibilidade (se houver referência)
        self.var_mode = ctk.StringVar(value="existing")
        self.entry_email = ctk.CTkEntry(self) # Dummy hidden
        self.entry_pass = ctk.CTkEntry(self) # Dummy hidden
        self.check_headless = ctk.CTkCheckBox(self) # Dummy hidden
        self.combo_browser = ctk.CTkComboBox(self, values=["Chromium"]) # Dummy hidden
        self.entry_custom_path = ctk.CTkEntry(self) # Dummy hidden


    def _open_launch_modal(self):
        """Abre modal para lançar navegador."""
        browsers = BrowserLauncher.get_installed_browsers()
        
        modal = ctk.CTkToplevel(self)
        modal.title("Abrir Navegador em Modo Debug")
        modal.geometry("450x300")
        modal.transient(self) # Fica sempre acima da janela principal
        modal.grab_set() # Foco no modal
        
        ctk.CTkLabel(modal, text="Escolha um navegador para abrir:", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=15)
        
        if not browsers:
            ctk.CTkLabel(modal, text="Nenhum navegador compatível detectado automaticamente.", text_color="red").pack(pady=5)
            ctk.CTkLabel(modal, text="Instale Chrome, Edge ou Brave.").pack()
            return

        frame_list = ctk.CTkFrame(modal)
        frame_list.pack(fill="both", expand=True, padx=20, pady=5)
        
        self.var_browser_choice = ctk.StringVar(value=list(browsers.keys())[0])
        
        for name in browsers.keys():
            ctk.CTkRadioButton(frame_list, text=name, variable=self.var_browser_choice, value=name).pack(anchor="w", padx=10, pady=5)
            
        self.var_use_temp = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(modal, text="Usar Perfil Temporário (Recomendado)", variable=self.var_use_temp).pack(pady=10)
        ctk.CTkLabel(modal, text="Se desmarcar, feche todas as janelas desse navegador antes de abrir.", font=ctk.CTkFont(size=10), text_color="gray").pack()

        def launch():
            name = self.var_browser_choice.get()
            path = browsers[name]
            use_temp = self.var_use_temp.get()
            port = 9222
            
            try:
                try:
                    BrowserLauncher.cleanup_launch(self.launch_handle)
                except Exception:
                    pass
                self.launch_handle = BrowserLauncher.launch_browser(name, path, port, use_temp)
                self.entry_port.delete(0, "end")
                self.entry_port.insert(0, str(port))
                messagebox.showinfo("Sucesso", f"{name} aberto na porta {port}.\n\nAgora faça login (se necessário) e clique em 'Buscar Abas'.")
                modal.destroy()
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao abrir {name}: {e}")

        ctk.CTkButton(modal, text="Abrir Navegador", command=launch, fg_color="green", hover_color="darkgreen").pack(pady=15)

    def _on_mode_change(self):
        """Alterna visibilidade de opções baseada no modo."""
        mode = self.var_mode.get()
        if mode == "existing":
            self.frame_connect.grid()
            self.frame_auth.pack_forget() # Opcional: Esconder auth se já estiver logado
            self.logger.info("Modo Conexão: Inicie o navegador com '--remote-debugging-port' e use 'Buscar Abas'.")
            self.btn_start.configure(state="disabled")
        else:
            self.frame_connect.grid_remove()
            self.frame_auth.pack(pady=10, padx=10, fill="x", before=self.frame_config)
            self.remote_tabs = []
            self.combo_tabs.configure(values=["Nenhuma aba ativa identificada"])
            self.combo_tabs.set("Nenhuma aba ativa identificada")
            self.btn_start.configure(state="normal")

    def _probe_cdp_port(self, port: int) -> bool:
        url = f"http://localhost:{port}/json/version"
        try:
            with urllib.request.urlopen(url, timeout=1.5) as response:
                return response.status == 200
        except Exception:
            return False

    def _run_self_test(self):
        self.btn_self_test.configure(state="disabled")

        def run_test():
            async def test():
                from playwright.async_api import async_playwright

                port_text = (self.entry_port.get() or "").strip()
                port_val: Optional[int] = None
                try:
                    port_val = int(port_text) if port_text else None
                except Exception:
                    port_val = None

                details = []
                ok = True

                try:
                    pw = await async_playwright().start()
                    await pw.stop()
                    details.append("Playwright: OK")
                except Exception as e:
                    ok = False
                    details.append(f"Playwright: FALHA ({e})")

                if port_val is not None:
                    if self._probe_cdp_port(port_val):
                        updater = None
                        try:
                            updater = VintedPriceUpdater(
                                email="",
                                password="",
                                logger=self.logger,
                                remote_debugging_port=port_val,
                                artifacts_dir=self.artifacts_dir,
                                persist_results=False,
                                persist_session=False,
                            )
                            await updater.init_browser()
                            tabs = await updater.get_open_tabs()
                            details.append(f"CDP {port_val}: OK ({len(tabs)} abas)")
                        except Exception as e:
                            ok = False
                            details.append(f"CDP {port_val}: FALHA ({e})")
                        finally:
                            if updater:
                                try:
                                    await updater.close_browser()
                                except Exception:
                                    pass
                    else:
                        details.append(f"CDP {port_val}: não detectado (abra um navegador em debug)")

                return ok, "\n".join(details)

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                ok, msg = loop.run_until_complete(test())
            finally:
                loop.close()

            def done():
                self.btn_self_test.configure(state="normal")
                if ok:
                    messagebox.showinfo("Verificação", msg)
                else:
                    messagebox.showerror("Verificação", msg)

            self.after(0, done)

        threading.Thread(target=run_test, daemon=True).start()

    def _scan_tabs(self):
        """Busca abas abertas no navegador remoto."""
        try:
            port_str = (self.entry_port.get() or "").strip()
            port: Optional[int] = int(port_str) if port_str else None
            self.btn_start.configure(state="disabled")
            
            # Executa busca em thread separada para não travar UI
            def run_scan():
                async def scan():
                    ports_to_try = []
                    if port is not None:
                        ports_to_try.append(port)
                    ports_to_try.extend([9222, 9223, 9229, 9333, 9221, 9220, 9315])

                    seen = set()
                    unique_ports = []
                    for p in ports_to_try:
                        if p in seen:
                            continue
                        seen.add(p)
                        unique_ports.append(p)

                    last_error: Optional[str] = None
                    probed_any = False

                    for p in unique_ports:
                        if not self._probe_cdp_port(p):
                            continue
                        probed_any = True
                        try:
                            updater = VintedPriceUpdater(
                                email="",
                                password="",
                                logger=self.logger,
                                remote_debugging_port=p,
                                artifacts_dir=self.artifacts_dir,
                                persist_results=False,
                                persist_session=False,
                            )
                            await updater.init_browser()
                            tabs = await updater.get_open_tabs()
                            await updater.close_browser()
                            if tabs:
                                return {"port": p, "tabs": tabs, "reason": None}
                            last_error = f"Porta {p} respondeu, mas não retornou abas."
                        except Exception as e:
                            last_error = f"Falha ao conectar via CDP na porta {p}: {e}"
                            try:
                                await updater.close_browser()
                            except Exception:
                                pass
                            continue

                    if not probed_any:
                        return {"port": None, "tabs": [], "reason": "Nenhuma porta CDP detectada. Abra o navegador com --remote-debugging-port e tente novamente."}

                    return {"port": None, "tabs": [], "reason": last_error or "Nenhuma aba retornada via CDP."}

                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(scan())
                loop.close()
                
                # Atualiza UI
                tabs = result.get("tabs") or []
                used_port = result.get("port")
                reason = result.get("reason")
                if used_port:
                    self.after(0, lambda: self.entry_port.delete(0, "end"))
                    self.after(0, lambda: self.entry_port.insert(0, str(used_port)))

                if tabs:
                    self.remote_tabs = tabs
                    values = [f"{t['title']} ({t['url']})" for t in tabs]
                    self.after(0, lambda: self.combo_tabs.configure(values=values))
                    self.after(0, lambda: self.combo_tabs.set(values[0]))
                    self.after(0, lambda: self.btn_start.configure(state="normal"))
                    if used_port:
                        self.logger.info(f"{len(tabs)} abas encontradas (porta {used_port}).")
                    else:
                        self.logger.info(f"{len(tabs)} abas encontradas.")
                else:
                    self.remote_tabs = []
                    self.after(0, lambda: self.combo_tabs.configure(values=["Nenhuma aba ativa identificada"]))
                    self.after(0, lambda: self.combo_tabs.set("Nenhuma aba ativa identificada"))
                    if reason:
                        self.logger.warning(reason)
                    else:
                        self.logger.warning("Nenhuma aba encontrada. Verifique se o navegador foi iniciado com remote debugging.")

            threading.Thread(target=run_scan, daemon=True).start()
            
        except ValueError:
            self.logger.error("Porta inválida.")

    def _on_browser_change(self, choice):
        """Mostra/Oculta campo de caminho customizado."""
        if self.var_mode.get() == "existing":
            self.entry_custom_path.grid_remove()
            if choice in ("Firefox", "WebKit"):
                self.logger.warning("Conexão com navegador aberto requer navegador baseado em Chromium (Chrome/Edge/Chromium).")
            self.entry_port.delete(0, "end")
            self.entry_port.insert(0, "9222")
            return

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
        email = "" # Não usado no modo remoto
        password = "" # Não usado no modo remoto
        
        # Modo forçado para remoto
        remote_port = None
        remote_tab_url = None
        
        try:
            remote_port = int(self.entry_port.get())
            self.logger.info(f"Iniciando em modo remoto na porta {remote_port}")
        except ValueError:
            self.logger.error("Porta inválida.")
            return

        selected = self.combo_tabs.get().strip()
        if not self.remote_tabs or not selected or selected == "(Aguardando busca...)":
            self.logger.error("Busque as abas e selecione uma antes de iniciar.")
            return

        for tab in self.remote_tabs:
            label = f"{tab.get('title', '')} ({tab.get('url', '')})"
            if label == selected:
                remote_tab_url = tab.get("url") or None
                break

        if not remote_tab_url:
            self.logger.error("Não foi possível resolver a aba selecionada. Faça 'Buscar Abas Ativas' novamente.")
            return

        try:
            decrease = float(self.entry_decrease.get().replace(',', '.'))
        except ValueError:
            self.logger.error("Valor de redução inválido.")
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

        # Define limit baseado no end_index para o updater saber até onde buscar
        limit = end_index 

        self.running = True
        self.stop_event.clear()
        self._toggle_inputs(False)
        
        # Inicia Thread separada
        headless_val = False # Sempre falso para remoto conectado
        browser_type = "chromium" # Padrão para CDP
        executable_path = None
        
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
        # self.entry_email.configure(state=state)
        # self.entry_pass.configure(state=state)
        self.entry_decrease.configure(state=state)
        # self.entry_limit.configure(state=state)
        self.entry_range_start.configure(state=state)
        self.entry_range_end.configure(state=state)
        # self.check_headless.configure(state=state)
        # self.combo_browser.configure(state=state)
        self.entry_port.configure(state=state)
        self.btn_scan.configure(state=state)
        self.combo_tabs.configure(state=state)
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
                artifacts_dir=self.artifacts_dir,
                persist_results=not self.portable_mode,
                persist_session=False,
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
