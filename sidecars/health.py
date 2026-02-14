from __future__ import annotations

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer


def serve_health(service_name: str, default_port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/health":
                self.send_response(404)
                self.end_headers()
                return

            body = json.dumps(
                {
                    "status": "ok",
                    "service": service_name,
                    "timestamp": int(time.time()),
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    parser = argparse.ArgumentParser(description=f"Health service for {service_name} sidecar")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args()

    server = HTTPServer((args.host, args.port), Handler)
    print(f"{service_name}_health_listening=http://{args.host}:{args.port}/health")
    server.serve_forever()
