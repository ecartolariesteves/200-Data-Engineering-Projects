"""Comando `edgar-ui`: abre la pantalla en el navegador (con consola, útil para ver errores)."""

import subprocess
import sys
from pathlib import Path

from .config import PROJECT_ROOT


def main() -> int:
    app = Path(__file__).with_name("ui.py")
    # cwd = raíz del proyecto para que Streamlit lea .streamlit/config.toml (tema, puerto…)
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app), *sys.argv[1:]],
                           cwd=PROJECT_ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
