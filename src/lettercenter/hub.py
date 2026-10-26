"""Letter Center Hub: the phone version of the app, reached privately through Tailscale.

It's the same API as the desktop app (same database, same rules), served by its own always-on process
on 127.0.0.1. `tailscale serve` puts it at https://<this-pc>.ts.net:8443 for your own devices only.
On top of that, each phone is paired once with a 6-digit code shown on the PC and gets its own key;
a lost phone can be unpaired. Actions that only make sense at the PC (open a browser there, show a
file in Explorer) are refused.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlparse

from . import app, db, publishing

log = logging.getLogger(__name__)

PORT = int(os.environ.get("LC_HUB_PORT") or 8765)
HTTPS_PORT = 8443                       # the phone's address: https://<pc>.ts.net:8443
CODE_MINUTES = 10
CODE_TRIES = 5
PC_ONLY = {"open", "studio/reveal", "hub/pair-code", "hub/unpair"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS hub_devices (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_seen TEXT,
    revoked INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS hub_codes (
    id INTEGER PRIMARY KEY,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    tries INTEGER DEFAULT 0
);
"""

FILES = {"/": ("index.html", "text/html"), "/hub.css": ("hub.css", "text/css"), "/hub.js": ("hub.js", "text/javascript"),
         "/sw.js": ("sw.js", "text/javascript"), "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
         "/icon-180.png": ("icon-180.png", "image/png"), "/icon-512.png": ("icon-512.png", "image/png")}


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def ensure(conn) -> None:
    conn.executescript(SCHEMA)


# ---------- pairing ----------

def new_code(conn) -> str:
    """A fresh 6-digit pairing code (replaces any earlier one), valid for CODE_MINUTES."""
    ensure(conn)
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = (datetime.now(timezone.utc) + timedelta(minutes=CODE_MINUTES)).isoformat(timespec="seconds")
    conn.execute("DELETE FROM hub_codes")
    conn.execute("INSERT INTO hub_codes (code_hash, expires_at) VALUES (?,?)", (_hash(code), expires))
    conn.commit()
    return code


def pair(conn, code: str, name: str) -> str | None:
    """Trade a valid code for a device key (the code is used up). None if wrong, expired or tried too often."""
    ensure(conn)
    row = conn.execute("SELECT * FROM hub_codes ORDER BY id DESC LIMIT 1").fetchone()
    if not row or datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc) or row["tries"] >= CODE_TRIES:
        conn.execute("DELETE FROM hub_codes")
        conn.commit()
        return None
    if not secrets.compare_digest(_hash(str(code).strip()), row["code_hash"]):
        conn.execute("UPDATE hub_codes SET tries = tries + 1 WHERE id=?", (row["id"],))
        conn.commit()
        return None
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM hub_codes")
    conn.execute("INSERT INTO hub_devices (name, token_hash, created_at) VALUES (?,?,?)",
                 ((name or "Phone").strip()[:60] or "Phone", _hash(token), db.now()))
    conn.commit()
    return token


def device_for(conn, token: str) -> dict | None:
    if not token:
        return None
    ensure(conn)
    row = conn.execute("SELECT * FROM hub_devices WHERE token_hash=? AND revoked=0", (_hash(token),)).fetchone()
    return dict(row) if row else None


def devices(conn) -> list[dict]:
    ensure(conn)
    return [dict(r) for r in conn.execute(
        "SELECT id, name, created_at, last_seen FROM hub_devices WHERE revoked=0 ORDER BY id")]


def unpair(conn, device_id: int) -> bool:
    ensure(conn)
    cur = conn.execute("UPDATE hub_devices SET revoked=1 WHERE id=? AND revoked=0", (device_id,))
    conn.commit()
    return cur.rowcount > 0


# ---------- where the phone finds it ----------

_address: str | None = None


def tailscale_exe() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    default = r"C:\Program Files\Tailscale\tailscale.exe"
    return default if sys.platform == "win32" and os.path.exists(default) else None


def address() -> str | None:
    """https://<this-pc>.<tailnet>.ts.net:8443, or None when Tailscale isn't set up."""
    global _address
    if _address is None:
        exe = tailscale_exe()
        if not exe:
            return None
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=10, creationflags=flags)
            dns = json.loads(out.stdout or "{}").get("Self", {}).get("DNSName", "").rstrip(".")
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        _address = f"https://{dns}:{HTTPS_PORT}" if dns else None
    return _address


def running(port: int = PORT) -> bool:
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{port}/hub/ping", timeout=2).status == 200
    except OSError:
        return False


def status(conn) -> dict:
    return {"address": address(), "running": running(), "devices": devices(conn)}


# ---------- the server ----------

class HubHandler(app.Handler):
    server_version = "LetterCenterHub"
    token = ""

    def _check(self, token: str) -> bool:
        conn = db.connect(self.db_path)
        try:
            dev = device_for(conn, token)
            if dev:
                conn.execute("UPDATE hub_devices SET last_seen=? WHERE id=?", (db.now(), dev["id"]))
                conn.commit()
                self.token = token          # Studio file links are signed with the phone's own key
                self.device = dev
            return bool(dev)
        finally:
            conn.close()

    def _authorized(self) -> bool:
        return self._check(self.headers.get("X-LC-Token", ""))

    def _studio_file(self, url):
        if not self._check((parse_qs(url.query).get("t") or [""])[0]):
            return self._send(403, b"Not allowed", "text/plain")
        return super()._studio_file(url)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in FILES:
            name, ctype = FILES[url.path]
            data = resources.files("lettercenter").joinpath("hub_ui", name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") else ""))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            if name == "sw.js":
                self.send_header("Service-Worker-Allowed", "/")
            self.end_headers()
            return self.wfile.write(data)
        if url.path == "/hub/ping":
            return self._json({"ok": True})
        if url.path == "/api/hub/me":
            if not self._authorized():
                return self._json({"error": "Not allowed."}, 403)
            return self._json({"name": self.device["name"], "pubs": [{"slug": p.slug, "name": p.name} for p in app.publications()]})
        if url.path.startswith(("/api/", "/files/studio/")):
            return super().do_GET()
        return self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == "/hub/pair":
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2000)) or b"{}")
            except ValueError:
                return self._json({"error": "Bad request."}, 400)
            conn = db.connect(self.db_path)
            try:
                token = pair(conn, str(body.get("code") or ""), str(body.get("name") or "Phone"))
            finally:
                conn.close()
            if not token:
                return self._json({"error": "That code didn't work. Make a new one on the PC and try again."}, 403)
            return self._json({"token": token})
        action = url.path.removeprefix("/api/")
        if action in PC_ONLY:
            return self._json({"error": "That can only be done on the PC."}, 403)
        if action in ("hub/forget", "newsletter"):
            if not self._authorized():
                return self._json({"error": "Not allowed."}, 403)
            conn = db.connect(self.db_path)
            try:
                if action == "hub/forget":
                    unpair(conn, self.device["id"])
                    return self._json({"ok": True})
                length = min(int(self.headers.get("Content-Length") or 0), 2000)
                body = json.loads(self.rfile.read(length) or b"{}")
                return self._json(publishing.send_newsletter(conn, app.get_pub(body.get("pub"))))
            except (LookupError, RuntimeError, ValueError) as exc:
                return self._json({"error": str(exc)}, 409)
            finally:
                conn.close()
        return super().do_POST()


def serve(port: int = PORT, db_path: str | None = None) -> ThreadingHTTPServer:
    """Start the hub on 127.0.0.1:port in a background thread."""
    conn = db.connect(db_path)
    ensure(conn)
    conn.close()
    handler = type("LCHubHandler", (HubHandler,), {"db_path": db_path})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True, name="lc-hub").start()
    app.startup(db_path)
    return server
