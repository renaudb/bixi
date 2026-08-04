"""A minimal in-process mock GraphQL server for use in tests.

Rather than mocking the HTTP layer, this spins up a real local HTTP server
and lets tests register canned responses per GraphQL operation, matched by a
substring of the incoming query. This exercises the full request/response
path (headers, cookies, JSON encoding) that the real transport relies on.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class MockGraphQLServer:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self._responses: dict[str, dict[str, Any]] = {}
        self._headers: dict[str, str] = {}

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}/graphql"

    def queue_response(self, match: str, body: dict[str, Any]) -> None:
        """Register the JSON body to return for a request whose query contains `match`."""
        self._responses[match] = body

    def set_response_headers(self, headers: dict[str, str]) -> None:
        """Set extra headers (e.g. Set-Cookie) to include on every response."""
        self._headers = headers

    def shutdown(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join()

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                pass

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length))
                server.requests.append(body)

                query = body.get("query", "")
                match = next((m for m in server._responses if m in query), None)

                if match is None:
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(
                        json.dumps(
                            {"errors": [{"message": f"No mock response registered for query: {query!r}"}]}
                        ).encode()
                    )
                    return

                response_body = json.dumps(server._responses[match]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                for name, value in server._headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)

        return Handler
