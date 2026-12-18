"""The screen: a small page that only this computer can open."""
import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from sleeperfile import checker


def make_server(root, port=0):
    key = secrets.token_urlsafe(24)       # only our own page knows this key
    page = (checker.HERE / "page.html").read_text(encoding="utf-8")

    def answer(action, data):
        now = checker.look(root)
        if action == "/api/start":
            checker.save(now)
            return {"message": f"Remembered {len(now['files'])} files. Now let the agent work."}
        if action == "/api/accept":
            if not checker.accept(root, data["file"], data["fingerprint"]):
                return {"message": "This file changed again. Please check it once more."}
            now = checker.look(root)
        if action == "/api/scan":
            warnings = checker.compare(None, now)[1]
            return {"message": f"{len(warnings)} things in this project can run by themselves.",
                    "warnings": warnings, "scan": True}
        before = checker.load(root)
        if before is None:
            return {"message": "Press Start first, before the agent works."}
        changed, warnings = checker.compare(before, now)
        return {"message": f"{changed} files changed. {len(warnings)} can run by themselves.",
                "warnings": warnings}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, kind, body):
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; "
                             "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def right_host(self):
            # Stops other websites from reaching this page through a trick address.
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.right_host() or self.path != "/?key=" + key:
                return self.reply(403, "text/plain", b"Open the link printed in the terminal.")
            self.reply(200, "text/html", page.replace(
                "PROJECT_NAME", json.dumps(root).replace("<", "\\u003c")).encode())

        def do_POST(self):
            if not self.right_host() or self.headers.get("X-Key") != key:
                return self.reply(403, "text/plain", b"no")
            if self.path not in ("/api/start", "/api/check", "/api/scan", "/api/accept"):
                return self.reply(404, "text/plain", b"no")
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                body = answer(self.path, data)
            except (OSError, ValueError, KeyError, TypeError) as error:
                body = {"message": f"Something went wrong: {error}"}
            self.reply(200, "application/json", json.dumps(body).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return server, f"http://127.0.0.1:{server.server_port}/?key={key}"


def serve(root):
    server, link = make_server(root)
    print("Open:", link)
    print("Press Ctrl+C to stop.")
    webbrowser.open(link)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
