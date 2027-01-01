import os
import sys
import threading
import time
import socket
import webview
import werkzeug.security
from flask import session, redirect, request, send_file

_orig_gen_hash = werkzeug.security.generate_password_hash
def _compat_gen_hash(password, method="pbkdf2:sha256", salt_length=16):
    if not method or "scrypt" in str(method):
        method = "pbkdf2:sha256"
    return _orig_gen_hash(password, method=method, salt_length=salt_length)
werkzeug.security.generate_password_hash = _compat_gen_hash

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
if sys.platform == "win32":
    DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PensionTool")
else:
    DATA_DIR = os.path.expanduser("~/Library/Application Support/PensionTool")
os.makedirs(DATA_DIR, exist_ok=True)
os.environ["PENSION_DB_PATH"] = os.path.join(DATA_DIR, "pension.db")
os.chdir(DATA_DIR)

import app as pension_app

pension_app.app.template_folder = os.path.join(BASE_DIR, "templates")
pension_app.app.static_folder = os.path.join(BASE_DIR, "static")

def clear_seed_scenarios_once():
    marker = os.path.join(DATA_DIR, ".clean_init_done")
    if os.path.exists(marker):
        return
    conn = pension_app.db()
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    for t in tables:
        if t.lower() not in ("users", "sqlite_sequence", "settings", "config"):
            try:
                conn.execute(f"DELETE FROM {t}")
            except Exception:
                pass
    conn.commit()
    conn.close()
    open(marker, "w").write("ok")

def ensure_local_user():
    conn = pension_app.db()
    row = conn.execute("SELECT id, username FROM users ORDER BY id LIMIT 1").fetchone()
    if row:
        uid, uname = row[0], row[1]
        try:
            conn.execute("UPDATE users SET must_change_password = 0 WHERE id = ?", (uid,))
            conn.commit()
        except Exception:
            pass
    else:
        uname = "local"
        try:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, is_admin, must_change_password) VALUES (?, ?, 1, 0)",
                (uname, "disabled"),
            )
            uid = cur.lastrowid
            conn.commit()
        except Exception:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (uname, "disabled"),
            )
            uid = cur.lastrowid
            conn.commit()
    conn.close()
    return uid, uname

clear_seed_scenarios_once()
LOCAL_UID, LOCAL_UNAME = ensure_local_user()

ICON_MAP = {
    "/favicon.png": "favicon.png",
    "/static/favicon.png": "favicon.png",
    "/favicon_small.png": "favicon_small.png",
    "/static/favicon_small.png": "favicon_small.png",
    "/apple-touch-icon.png": "apple-touch-icon.png",
    "/static/apple-touch-icon.png": "apple-touch-icon.png",
}

@pension_app.app.before_request
def desktop_hooks():
    fname = ICON_MAP.get(request.path)
    if fname:
        fpath = os.path.join(BASE_DIR, fname)
        if os.path.exists(fpath):
            return send_file(fpath)
    session["user_id"] = LOCAL_UID
    session["username"] = LOCAL_UNAME
    session["is_admin"] = True
    if request.path in ("/login", "/logout", "/register", "/change_password_forced", "/account", "/users"):
        return redirect("/")

def free_port(preferred=5055):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def run_server(port):
    pension_app.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)

if __name__ == "__main__":
    port = free_port()
    t = threading.Thread(target=run_server, args=(port,), daemon=True)
    t.start()
    time.sleep(0.8)
    webview.create_window("Schweizer Pension Tool", f"http://127.0.0.1:{port}", width=1360, height=900)
    webview.start()
