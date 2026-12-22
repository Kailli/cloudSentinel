"""Loopback-free canned responses for a private Compose demo network."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import sleep


class Endpoint(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        respond = {
            "/health": 200,
            "/fault/502": 502,
            "/fault/503": 503,
            "/fault/timeout": 200,
        }
        if self.path == "/fault/timeout":
            sleep(4)
        status = respond.get(self.path, 404)
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Endpoint).serve_forever()
