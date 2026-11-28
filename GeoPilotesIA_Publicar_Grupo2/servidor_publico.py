"""Servidor web de demostración para GeoPilotesIA.
Publica solo una API controlada, sin operaciones sobre archivos ni reentrenamiento remoto.
Cada navegador conserva un escenario independiente en memoria durante la sesión.
"""
import http.cookies
import http.server
import json
import os
import secrets
import threading
from urllib.parse import urlsplit

from api import GeoApi

ROOT = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(ROOT, "ui")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "10000"))
SESSION_COOKIE = "geo_demo_sesion"
SESSION_LOCK = threading.RLock()
SESSIONS = {}
ALLOWED_ACTIONS = frozenset({
    "get_estado_inicial", "evaluar", "simular_onda_sismica",
    "actualizar_proyecto", "restablecer_proyecto", "sensibilidad_2d",
    "superficies_3d", "estado_entrenamiento", "ejecutar_montecarlo",
    "meta_build",
})

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=UI_DIR, **kwargs)

    def _get_session(self):
        cookies = http.cookies.SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except http.cookies.CookieError:
            pass
        m = cookies.get(SESSION_COOKIE)
        token = m.value if m else ""
        with SESSION_LOCK:
            api = SESSIONS.get(token)
            if api is None:
                token = secrets.token_urlsafe(20)
                api = GeoApi()
                SESSIONS[token] = api
        return token, api

    def _send(self, code, content, token=None):
        raw = json.dumps(content, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if token:
            cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax"
            if os.getenv("RENDER"):
                cookie += "; Secure"
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            self._send(200, {"ok": True, "service": "GeoPilotesIA académica"})
            return
        if path.startswith("/api/"):
            self._send(405, {"ok": False, "error": "Usar POST"})
            return
        return super().do_GET()

    def do_POST(self):
        path = urlsplit(self.path).path
        if not path.startswith("/api/"):
            return self._send(404, {"ok": False, "error": "Ruta no encontrada"})
        fn_name = path[5:]
        if fn_name not in ALLOWED_ACTIONS:
            return self._send(403, {"ok": False, "error": "Esta función solo está disponible en la versión local."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1024 * 1024 or length < 0:
                return self._send(413, {"ok": False, "error": "Solicitud demasiado grande."})
            raw = self.rfile.read(length) if length else b"[]"
            args = json.loads(raw.decode("utf-8"))
            token, api = self._get_session()
            method = getattr(api, fn_name)
            if isinstance(args, list):
                result = method(*args)
            elif isinstance(args, dict):
                result = method(**args)
            else:
                return self._send(400, {"ok": False, "error": "Formato inválido"}, token)
            return self._send(200, result, token)
        except Exception as e:
            return self._send(400, {"ok": False, "error": "No se pudo completar la operación."})

    def log_message(self, fmt, *args):
        if os.environ.get("GEO_DEBUG") == "1":
            super().log_message(fmt, *args)

if __name__ == "__main__":
    print(f"GeoPilotesIA público — escuchando en {HOST}:{PORT}", flush=True)
    http.server.ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
