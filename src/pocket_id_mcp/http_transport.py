"""Streamable HTTP transport, for running behind an MCP gateway inside a private network.

Every request to /mcp must carry exactly one ``Authorization: Bearer <MCP_AUTH_TOKEN>`` header and a ``Host`` header
equal to ``MCP_ALLOWED_HOST``. Both checks run before the request body is read. /healthz answers "ok" without
either check and serves nothing else. Request headers are never logged.
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass
from typing import Any

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings

from .config import Settings
from .server import app, configure
from .service import PocketIdService

MIN_TOKEN_BYTES = 32

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]


@dataclass(frozen=True)
class HttpSettings:
    auth_token: str
    allowed_host: str

    @classmethod
    def from_env(cls) -> "HttpSettings":
        token = os.environ.get("MCP_AUTH_TOKEN", "")
        host = os.environ.get("MCP_ALLOWED_HOST", "").strip()
        if len(token.encode("utf-8")) < MIN_TOKEN_BYTES or any(character.isspace() for character in token):
            raise ValueError(f"MCP_AUTH_TOKEN must be at least {MIN_TOKEN_BYTES} bytes with no whitespace")
        if not host:
            raise ValueError("MCP_ALLOWED_HOST must name the host:port callers use")
        return cls(token, host)


def parse_listen(value: str) -> tuple[str, int]:
    """Parse ``[host]:port``; an empty host listens on every interface."""
    host, separator, port = value.rpartition(":")
    if not separator or not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError(f"Listen address must be [host]:port, got {value!r}")
    return host or "0.0.0.0", int(port)


async def _respond(send: Send, status: int, body: bytes) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


class GatedApp:
    """ASGI app: /healthz, and /mcp behind the Host and bearer checks."""

    def __init__(self, manager: StreamableHTTPSessionManager, settings: HttpSettings) -> None:
        self._manager = manager
        self._host = settings.allowed_host.encode("latin-1")
        self._expected = b"Bearer " + settings.auth_token.encode("utf-8")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        path = scope["path"]
        if path == "/healthz":
            await _respond(send, 200, b"ok")
            return
        if path not in ("/mcp", "/mcp/"):
            await _respond(send, 404, b"not found")
            return
        headers: list[tuple[bytes, bytes]] = scope["headers"]
        hosts = [value for name, value in headers if name == b"host"]
        if len(hosts) != 1 or hosts[0] != self._host:
            await _respond(send, 421, b"misdirected request")
            return
        auths = [value for name, value in headers if name == b"authorization"]
        if len(auths) != 1 or not hmac.compare_digest(auths[0], self._expected):
            await _respond(send, 401, b"unauthorized")
            return
        await self._manager.handle_request(scope, receive, send)


def build(settings: Settings, service: PocketIdService, http_settings: HttpSettings) -> tuple[GatedApp, StreamableHTTPSessionManager]:
    configure(settings, service)
    manager = StreamableHTTPSessionManager(
        app=app,
        stateless=True,
        json_response=True,
        security_settings=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[http_settings.allowed_host],
            allowed_origins=[],
        ),
    )
    return GatedApp(manager, http_settings), manager


async def run_http(settings: Settings, service: PocketIdService, http_settings: HttpSettings, listen: str) -> None:
    import uvicorn

    host, port = parse_listen(listen)
    gated, manager = build(settings, service, http_settings)
    server = uvicorn.Server(uvicorn.Config(gated, host=host, port=port, lifespan="off", access_log=False))
    async with manager.run():
        await server.serve()
