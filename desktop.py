"""Desktop-Starter: startet den lokalen Server und oeffnet ein natives Fenster."""
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))

from main import app

HOST = "127.0.0.1"
PORT = 8000
URL = f"http://{HOST}:{PORT}"


def run_server() -> None:
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


def wait_for_server(timeout_seconds: int = 30) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            urllib.request.urlopen(URL + "/api/dashboard", timeout=1)
            return True
        except Exception:
            time.sleep(0.3)
    return False


def main() -> int:
    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()

    if not wait_for_server():
        print("Fehler: Der lokale Server konnte nicht gestartet werden.")
        return 1

    import webview

    webview.create_window(
        "Immobilien-Manager",
        URL,
        width=1280,
        height=860,
        min_size=(960, 640),
        maximized=True,
    )
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
