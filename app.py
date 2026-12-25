"""Desktop entry point for the packaged Windows build (کیفیت‌پرو).

Starts the local web app and opens the browser. Data lives in a per-user
application folder so the program folder itself stays read-only:
  Windows: %LOCALAPPDATA%\\KeyfiatPro\\quality.db
  Others : ~/.keyfiatpro/quality.db
"""

from __future__ import annotations

import os
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    folder = Path(base) / "KeyfiatPro" if base else Path.home() / ".keyfiatpro"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def main(port: int = 8765) -> None:
    os.environ.setdefault("QUALITY_DB", str(data_dir() / "quality.db"))
    import server  # imported after QUALITY_DB is set

    server.DB_PATH = os.environ["QUALITY_DB"]
    from store import Store

    store = Store(server.DB_PATH)
    try:
        if store.user_count() == 0:
            password = os.environ.get("QUALITY_ADMIN_PASSWORD", "admin1234")
            store.create_user("admin", password, "admin")
            print("کاربر مدیر ساخته شد: admin "
                  "(رمز پیش‌فرض را از مدیریت کاربران عوض کنید)")
    finally:
        store.close()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), server.Handler)
    url = f"http://localhost:{port}"
    print(f"کیفیت‌پرو در حال اجراست: {url}")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
