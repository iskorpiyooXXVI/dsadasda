from http.server import BaseHTTPRequestHandler, HTTPServer
import threading


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Simple health endpoint
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(b'OK')

    def log_message(self, format, *args):
        # Silence default logging to avoid clutter
        return


def _run_server(port: int = 8000):
    server = HTTPServer(('0.0.0.0', port), _Handler)
    try:
        server.serve_forever()
    except Exception:
        pass


def start(port: int = 8000):
    """Start a background HTTP server that returns 200 OK.

    This is intentionally dependency-free so it works on minimal Python installs.
    Call `start()` before launching the bot (from __main__) so hosting platforms
    or uptime monitors can ping the process.
    """
    thread = threading.Thread(target=_run_server, args=(port,), daemon=True)
    thread.start()
