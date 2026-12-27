"""
main.py - Starts the dashboard (also the entry point of the .exe).

    python app/main.py            # normal start, opens the browser
    python app/main.py --debug    # with Dash dev tools and auto-reload

The app runs a small local web server on 127.0.0.1 and opens the default
browser. Close the console window (or press Ctrl+C) to stop it.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

# Make "import app.xxx" work both for "python app/main.py" and inside the .exe.
_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import dash  # noqa: E402

from app.layout import layout  # noqa: E402
import app.callbacks  # noqa: E402,F401  (registers the callbacks)

FROZEN = getattr(sys, "frozen", False)
ASSETS = (Path(sys._MEIPASS) / "app" / "assets") if FROZEN else (_HERE / "assets")

app = dash.Dash(
    __name__,
    title="DataCo Supply Chain Dashboard",
    assets_folder=str(ASSETS),
    update_title=None,          # no "Updating..." flicker in the browser tab
    serve_locally=True,         # all JavaScript comes from the package, no CDN needed
)
app.layout = layout
server = app.server


def free_port(preferred: int = 8050) -> int:
    """Use 8050 unless another program is already listening there (e.g. a second copy of the app)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred          # nobody answers -> port is free
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))      # let the OS pick a free port
        return s.getsockname()[1]


if __name__ == "__main__":
    debug = not FROZEN and "--debug" in sys.argv
    port = free_port(int(os.environ.get("PORT", 8050)))
    url = f"http://127.0.0.1:{port}"
    print(f"\nDataCo Supply Chain Dashboard\nOpen {url} in your browser.\n"
          "Close this window or press Ctrl+C to stop.\n")
    if not os.environ.get("WERKZEUG_RUN_MAIN") and not os.environ.get("NO_BROWSER"):
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    app.run(debug=debug, host="127.0.0.1", port=port)
