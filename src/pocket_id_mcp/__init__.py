from __future__ import annotations

import argparse
import asyncio

from .api import PocketIdClient
from .config import Settings
from .server import run_stdio
from .service import PocketIdService


def main() -> None:
    parser = argparse.ArgumentParser(prog="pocket-id-mcp", description="Bounded Pocket ID administration MCP server")
    parser.add_argument(
        "--http",
        metavar="[HOST]:PORT",
        help="serve streamable HTTP at /mcp instead of stdio; needs MCP_AUTH_TOKEN and MCP_ALLOWED_HOST",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    service = PocketIdService(PocketIdClient(settings), settings)
    if args.http:
        from .http_transport import HttpSettings, run_http

        asyncio.run(run_http(settings, service, HttpSettings.from_env(), args.http))
    else:
        asyncio.run(run_stdio(settings, service))


__all__ = ["main"]
