from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from pocket_id_mcp.config import Settings
from pocket_id_mcp.http_transport import HttpSettings, build, parse_listen

TOKEN = "t" * 40
HOST = "pocket-id-mcp.test:8090"
ACCEPT = "application/json, text/event-stream"


def settings(tmp_path: Path) -> Settings:
    key = tmp_path / "api-key"; key.write_text("token"); key.chmod(0o600)
    out = tmp_path / "runtime"; out.mkdir(mode=0o700)
    s = Settings("https://id.example.test", key, out, 10, None); s.validate()
    return s


def call(tmp_path: Path, requests: list[dict]) -> list[httpx.Response]:
    """Send requests through the gated app with the session manager running."""
    gated, manager = build(settings(tmp_path), object(), HttpSettings(TOKEN, HOST))  # tools/list never touches the service

    async def run() -> list[httpx.Response]:
        async with manager.run():
            transport = httpx.ASGITransport(app=gated)
            async with httpx.AsyncClient(transport=transport, base_url=f"http://{HOST}") as client:
                return [await client.request(**request) for request in requests]

    return asyncio.run(run())


def rpc(method: str, request_id: int = 1, params: dict | None = None, headers: dict | None = None, **extra) -> dict:
    body = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
    base_headers = {"authorization": f"Bearer {TOKEN}", "accept": ACCEPT, "content-type": "application/json"}
    return {"method": "POST", "url": "/mcp", "content": json.dumps(body), "headers": {**base_headers, **(headers or {})}, **extra}


INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}


def test_authorized_request_lists_tools(tmp_path: Path) -> None:
    init, tools = call(tmp_path, [rpc("initialize", 1, INIT), rpc("tools/list", 2)])
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "pocket-id"
    assert tools.status_code == 200
    assert len(tools.json()["result"]["tools"]) == 16


@pytest.mark.parametrize(
    "auth",
    [None, "Bearer wrong", f"bearer {TOKEN}", TOKEN, f"Bearer {TOKEN} "],
)
def test_missing_or_wrong_bearer_is_refused(tmp_path: Path, auth: str | None) -> None:
    request = rpc("tools/list")
    if auth is None:
        del request["headers"]["authorization"]
    else:
        request["headers"]["authorization"] = auth
    (response,) = call(tmp_path, [request])
    assert response.status_code == 401
    assert response.text == "unauthorized"


def test_duplicate_authorization_headers_are_refused(tmp_path: Path) -> None:
    request = rpc("tools/list")
    headers = [(name, value) for name, value in request.pop("headers").items() if name != "authorization"]
    request["headers"] = headers + [("authorization", f"Bearer {TOKEN}"), ("authorization", f"Bearer {TOKEN}")]
    (response,) = call(tmp_path, [request])
    assert response.status_code == 401


def test_wrong_host_is_refused_before_auth(tmp_path: Path) -> None:
    (response,) = call(tmp_path, [rpc("tools/list", headers={"host": "evil.test:8090"})])
    assert response.status_code == 421


def test_healthz_needs_no_credentials_and_other_paths_are_404(tmp_path: Path) -> None:
    health, other = call(
        tmp_path,
        [
            {"method": "GET", "url": "/healthz", "headers": {"host": "10.0.0.5:8090"}},
            {"method": "GET", "url": "/", "headers": {"authorization": f"Bearer {TOKEN}"}},
        ],
    )
    assert (health.status_code, health.text) == (200, "ok")
    assert other.status_code == 404


@pytest.mark.parametrize(
    "env, message",
    [
        ({"MCP_ALLOWED_HOST": HOST}, "MCP_AUTH_TOKEN"),
        ({"MCP_AUTH_TOKEN": "short", "MCP_ALLOWED_HOST": HOST}, "MCP_AUTH_TOKEN"),
        ({"MCP_AUTH_TOKEN": "t" * 20 + " " + "t" * 20, "MCP_ALLOWED_HOST": HOST}, "MCP_AUTH_TOKEN"),
        ({"MCP_AUTH_TOKEN": TOKEN}, "MCP_ALLOWED_HOST"),
    ],
)
def test_http_settings_refuse_weak_or_missing_config(monkeypatch: pytest.MonkeyPatch, env: dict, message: str) -> None:
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("MCP_ALLOWED_HOST", raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=message):
        HttpSettings.from_env()


def test_parse_listen() -> None:
    assert parse_listen(":8090") == ("0.0.0.0", 8090)
    assert parse_listen("127.0.0.1:9000") == ("127.0.0.1", 9000)
    for bad in ("8090", ":0", ":http", "host:"):
        with pytest.raises(ValueError):
            parse_listen(bad)
