import os
import subprocess
import tempfile
import shutil
import sys
from dataclasses import dataclass
from typing import Optional

class BrowserLauncher:
    """Utilitário para detectar e lançar navegadores em modo debug."""
    
    COMMON_BROWSERS = {
        "Chrome": {
            "reg_path": r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
            "executable": "chrome.exe",
            "default_paths": [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
            ]
        },
        "Edge": {
            "reg_path": r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
            "executable": "msedge.exe",
            "default_paths": [
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
            ]
        },
        "Brave": {
            "reg_path": r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\brave.exe",
            "executable": "brave.exe",
            "default_paths": [
                r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe")
            ]
        }
    }

    @dataclass
    class LaunchHandle:
        process: subprocess.Popen
        profile_dir: Optional[str]

    @staticmethod
    def get_installed_browsers():
        """Retorna dicionário com navegadores detectados e seus caminhos."""
        if not sys.platform.startswith("win"):
            return {}

        import winreg

        detected = {}
        
        for name, info in BrowserLauncher.COMMON_BROWSERS.items():
            path = None
            
            # 1. Tenta Registro
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, info["reg_path"]) as key:
                    path, _ = winreg.QueryValueEx(key, "")
            except WindowsError:
                pass
                
            # 2. Tenta Caminhos Padrão
            if not path or not os.path.exists(path):
                for p in info["default_paths"]:
                    if os.path.exists(p):
                        path = p
                        break
            
            if path and os.path.exists(path):
                detected[name] = path
                
        return detected

    @staticmethod
    def launch_browser(browser_name, browser_path, port=9222, use_temp_profile=True):
        """Lança o navegador com remote debugging ativado."""
        if not sys.platform.startswith("win"):
            raise RuntimeError("Lançamento automático suportado apenas no Windows.")

        if not os.path.exists(browser_path):
            raise FileNotFoundError(f"Executável não encontrado: {browser_path}")

        cmd = [browser_path, f"--remote-debugging-port={port}"]
        cmd.append("--remote-allow-origins=*")
        
        # Adiciona flags para evitar erros de automação/CORS se necessário, mas mantendo simples
        # cmd.append("--remote-allow-origins=*") # Útil para CDP
        
        temp_dir: Optional[str] = None
        if use_temp_profile:
            temp_dir = tempfile.mkdtemp(prefix=f"vinted_updater_{browser_name}_profile_")
            cmd.append(f"--user-data-dir={temp_dir}")
            # Flags para primeira execução mais limpa
            cmd.append("--no-first-run")
            cmd.append("--no-default-browser-check")
        
        process = subprocess.Popen(cmd)
        return BrowserLauncher.LaunchHandle(process=process, profile_dir=temp_dir)

    @staticmethod
    def cleanup_launch(handle: Optional["BrowserLauncher.LaunchHandle"]) -> None:
        if not handle:
            return

        try:
            if handle.process and handle.process.poll() is None:
                handle.process.terminate()
                try:
                    handle.process.wait(timeout=5)
                except Exception:
                    handle.process.kill()
        except Exception:
            pass

        if handle.profile_dir and os.path.isdir(handle.profile_dir):
            try:
                shutil.rmtree(handle.profile_dir, ignore_errors=True)
            except Exception:
                pass
