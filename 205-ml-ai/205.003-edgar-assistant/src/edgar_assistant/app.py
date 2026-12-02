"""
app.py
Comando `edgar-app`: abre Edgar Assistant como una aplicación de escritorio.

- Si ya está en marcha, solo abre la ventana.
- Si no, arranca el servidor en segundo plano (sin consola) y espera a que responda.
- La ventana es Edge o Chrome en "modo app": sin pestañas ni barra de direcciones.
- Para pararlo del todo: botón "Cerrar Edgar Assistant" en la barra lateral.
El registro queda en data/edgar.log por si algo falla.
"""

import os
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.request
import webbrowser
from pathlib import Path

from .config import PROJECT_ROOT

LOG = PROJECT_ROOT / "data" / "edgar.log"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # solo existe en Windows


def port() -> int:
    cfg = PROJECT_ROOT / ".streamlit" / "config.toml"
    data = tomllib.loads(cfg.read_text(encoding="utf-8")) if cfg.exists() else {}
    return int(data.get("server", {}).get("port", 8501))


def is_running(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/_stcore/health", timeout=1) as r:
            return r.status == 200
    except OSError:
        return False


def start_server() -> None:
    LOG.parent.mkdir(exist_ok=True)
    python = Path(sys.executable)
    # pythonw.exe -> python.exe: Streamlit necesita stdout; la ventana se oculta con CREATE_NO_WINDOW
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    log = LOG.open("a", encoding="utf-8")
    subprocess.Popen(
        [str(python), "-m", "streamlit", "run", str(Path(__file__).with_name("ui.py")),
         "--server.headless", "true"],
        cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
    )


def find_browser() -> str | None:
    """Edge viene con Windows; si no, Chrome. Ambos tienen modo --app."""
    candidates = [
        shutil.which("msedge"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        shutil.which("chrome"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    return next((c for c in candidates if c and Path(c).exists()), None)


def open_window(url: str) -> None:
    browser = find_browser()
    if browser:
        subprocess.Popen([browser, f"--app={url}", "--window-size=1200,900"], creationflags=NO_WINDOW)
    else:
        webbrowser.open(url)


def main() -> int:
    url = f"http://localhost:{port()}"
    if not is_running(url):
        start_server()
        for _ in range(60):  # hasta 30 s
            if is_running(url):
                break
            time.sleep(0.5)
        else:
            webbrowser.open(LOG.as_uri())  # no arrancó: enseña el registro
            return 1
    open_window(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
