"""Comando `mail-ui`: abre la pantalla de chat en el navegador."""

import subprocess
import sys
from pathlib import Path


def main() -> int:
    app = Path(__file__).with_name("ui.py")
    opts = [
        "--client.toolbarMode", "minimal",
        "--browser.gatherUsageStats", "false",
        "--server.fileWatcherType", "none",  # evita el error de watchdog en Windows + Python 3.13
    ]
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app), *opts, *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
